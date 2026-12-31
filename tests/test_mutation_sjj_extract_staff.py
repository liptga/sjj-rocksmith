"""Mutation-step 208 (part 1): the small geometry / rhythm helpers of tools/sjj_extract.py on hand-made glyphs
(Beam.y_at, has_german_note_names, Staff, System, find_systems, in_sys, parse_keysig, parse_timesig,
voice_split, seq)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X


def treble(y=100, x=50, size=20, idx=0):
    return X.Staff(X.Glyph('&', x, y, size, 'M'), idx)


def bass(y=160, x=50, size=20, idx=1):
    return X.Staff(X.Glyph('?', x, y, size, 'M'), idx)


# ------------------------------------------------------------------ Beam.y_at

def test_beam_y_at_interpolates_and_clamps():
    b = X.Beam(0, 10, 0, 10)
    assert b.y_at(5) == 5
    assert b.y_at(2.5) == 2.5
    assert b.y_at(-5) == 0          # clamped at the left end
    assert b.y_at(15) == 10         # clamped at the right end
    assert X.Beam(10, 20, 4, 8).y_at(15) == 6
    assert X.Beam(10, 20, 8, 4).y_at(15) == 6


def test_beam_y_at_degenerate_width():
    assert X.Beam(3, 3, 7, 9).y_at(3) == 7
    assert X.Beam(3, 3 + 5e-7, 7, 9).y_at(100) == 7          # narrower than 1e-6: the left height
    b = X.Beam(0, 1e-6, 7, 9)                                  # exactly 1e-6 is already a real beam
    assert b.y_at(1e-6) == 9


# ------------------------------------------------------------------ has_german_note_names

class FakeDoc(list):
    pass


def fake_page(*blocks):
    return SimpleNamespace(get_text=lambda kind: {'blocks': list(blocks)} if kind == 'dict' else None)


def blk(*lines):
    return {'lines': [{'spans': [{'font': f, 'text': t} for f, t in spans]} for spans in lines]}


@pytest.mark.parametrize('text,expected', [
    ('H', True), ('H7', True), ('C H', True), ('C/H', True), ('C\tH', True), ('Am/H', True),
    ('CH', False), ('Bb', False), ('C', False), ('', False), ('h', False), ('Ch', False),
])
def test_has_german_note_names_text(text, expected):
    doc = FakeDoc([fake_page(blk([('OpusPlainChords', text)]))])
    assert X.has_german_note_names(doc) is expected


def test_has_german_note_names_font_and_structure():
    # another font never counts
    assert X.has_german_note_names([fake_page(blk([('OpusText', 'H')]))]) is False
    assert X.has_german_note_names([]) is False
    assert X.has_german_note_names([fake_page()]) is False
    # a block without lines (an image block) is skipped
    assert X.has_german_note_names([fake_page({'type': 1}, blk([('OpusPlainChords', 'H')]))]) is True
    # the match in the 2nd span of the 2nd line of the 2nd block of the 2nd page
    pg1 = fake_page(blk([('OpusPlainChords', 'C')]))
    pg2 = fake_page(blk([('OpusPlainChords', 'C')]),
                    blk([('OpusPlainChords', 'C')], [('OpusText', 'x'), ('OpusPlainChords', 'H')]))
    assert X.has_german_note_names([pg1, pg2]) is True
    assert X.has_german_note_names([pg1, fake_page(blk([('OpusPlainChords', 'C'), ('OpusPlainChords', 'D')]))]) is False
    assert X.has_german_note_names([fake_page(blk([('XOpusPlainChordsX', 'H')]))]) is True      # substring match


# ------------------------------------------------------------------ Staff

def test_staff_treble_attributes():
    st = treble(idx=1)          # idx is just stored
    assert (st.idx, st.cl, st.size, st.sp) == (1, 'G', 20, 5)
    assert st.hw == pytest.approx(6.82)
    assert (st.yref, st.clef_x) == (100, 50)
    assert (st.top, st.bottom, st.refnum, st.mid) == (85, 105, 32, 95)
    assert (st.x0, st.x1) == (35, 999)


def test_staff_bass_attributes():
    st = bass(idx=0)
    assert (st.idx, st.cl, st.size, st.sp) == (0, 'F', 20, 5)
    assert (st.yref, st.clef_x) == (160, 50)
    assert (st.top, st.bottom, st.refnum, st.mid) == (155, 175, 24, 165)
    assert (st.x0, st.x1) == (35, 999)
    other = X.Staff(X.Glyph('x', 10, 40, 8, 'M'), 0)          # anything but '&' is a bass clef
    assert (other.cl, other.sp, other.top, other.bottom) == ('F', 2, 38, 46)
    assert other.hw == pytest.approx(2.728)


def test_staff_pos_dia_dist():
    st = treble()
    assert st.pos(100) == 0
    assert st.pos(97.5) == 1
    assert st.pos(90) == 4
    assert st.pos(110) == -4
    assert st.pos(98.5) == 1
    assert st.pos(101) == 0       # rounded, not truncated
    assert st.dia(100) == 32
    assert st.dia(90) == 36
    assert st.dia(110) == 28
    b = bass()
    assert b.dia(160) == 24
    assert b.dia(150) == 28
    assert st.dist(90) == 0
    assert st.dist(85) == 0
    assert st.dist(105) == 0
    assert st.dist(80) == 5
    assert st.dist(112) == 7
    assert st.dist(70) == 15


# ------------------------------------------------------------------ System

def test_system_init_and_staff_of():
    t, b = treble(), bass()
    s = X.System('PAGE', t, b, 9)
    assert (s.page, s.st, s.id) == ('PAGE', [t, b], 9)
    assert s.top == 85 - 14 * 5
    assert s.bottom == 175 + 9 * 5
    assert s.staff_of(90) is t
    assert s.staff_of(165) is b
    assert s.staff_of(120) is t
    assert s.staff_of(140) is b       # nearer one
    assert s.staff_of(130) is t                                # a tie: the first (treble)


def test_in_sys_boundaries():
    s = SimpleNamespace(top=10, bottom=20)
    assert X.in_sys(s, 10)
    assert X.in_sys(s, 19.9)
    assert not X.in_sys(s, 20)
    assert not X.in_sys(s, 9.9)


# ------------------------------------------------------------------ find_systems

def G(ch, x, y, font='M', size=20):
    return X.Glyph(ch, x, y, size, font)


def test_find_systems_pairs_bands_and_staff_extent():
    L = X.Line
    glyphs = [G('&', 50, 400), G('?', 53, 460),
              G('?', 52.9, 310), G('&', 50, 250), G('?', 50, 160), G('&', 50, 100),
              G('&', 300, 20), G('&', 50, 130, font='S'), G('?', 90, 10)]
    page = SimpleNamespace(glyphs=glyphs, hlines=[
        L(40, 85, 300, 85, 1), L(30, 85.5, 250, 85.5, 1),       # the treble top line of system 1 -> x 30..300
        L(10, 85, 70, 85, 1), L(5, 85.65, 290, 85.65, 1), L(0, 85, 50, 85, 1),    # 60 long / off by 0.65 / short
        L(20, 235, 81, 235, 1),                                  # 61 long: system 2 treble
    ])
    systems = X.find_systems(page, 7)
    assert [s.id for s in systems] == [7, 8]
    s1, s2 = systems
    assert s1.page is page
    assert (s1.st[0].yref, s1.st[1].yref, s2.st[0].yref, s2.st[1].yref) == (100, 160, 250, 310)
    assert (s1.st[0].idx, s1.st[1].idx) == (0, 1)
    assert s1.top == 15                                       # the first system keeps its own top
    assert s1.bottom == 205
    assert s2.top == 205                 # the middle between the staves
    assert s2.bottom == 325 + 45                              # the last one keeps its own bottom
    assert (s1.st[0].x0, s1.st[0].x1) == (30, 300)
    assert (s1.st[1].x0, s1.st[1].x1) == (35, 999)
    assert (s2.st[0].x0, s2.st[0].x1) == (20, 81)


def test_find_systems_keeps_nearer_own_band_and_no_clefs():
    page = SimpleNamespace(glyphs=[], hlines=[])
    assert X.find_systems(page, 0) == []
    # two systems very close: the own band (top = treble.top - 14 sp) is the larger/smaller one
    page = SimpleNamespace(glyphs=[G('&', 50, 100), G('?', 50, 160), G('&', 50, 400), G('?', 50, 460)], hlines=[])
    s1, s2 = X.find_systems(page, 0)
    assert s1.bottom == 175 + 45
    assert s2.top == 385 - 70       # own bands are inside the middle already


# ------------------------------------------------------------------ parse_keysig

def acc(st, ch, x, dia):
    return G(ch, x, st.yref - (dia - st.refnum) * st.sp / 2)


FLAT = X.KS_T_FLAT
SHARP = X.KS_T_SHARP


def test_keysig_flats_and_sharps():
    st = treble()
    f, used, end = X.parse_keysig(st, [acc(st, 'b', 105, FLAT[1]), acc(st, 'b', 101, FLAT[0])], 100)
    assert f == -2
    assert [a.x for a in used] == [101, 105]
    assert end == 109
    f, used, end = X.parse_keysig(st, [acc(st, '#', 101 + 4 * i, SHARP[i]) for i in range(3)], 100)
    assert f == 3
    assert len(used) == 3
    assert end == 113
    assert X.parse_keysig(st, [], 100) == (0, [], 100)
    # all seven flats, and an eighth one is not part of it
    accs = [acc(st, 'b', 101 + 4 * i, FLAT[i]) for i in range(7)] + [acc(st, 'b', 130, FLAT[0])]
    f, used, end = X.parse_keysig(st, accs, 100)
    assert f == -7
    assert len(used) == 7
    assert end == 129
    accs = [acc(st, '#', 101 + 4 * i, SHARP[i]) for i in range(7)] + [acc(st, '#', 130, SHARP[0])]
    assert X.parse_keysig(st, accs, 100)[0] == 7


def test_keysig_position_and_distance_limits():
    st = treble()
    # start window: the first accidental at most 9 right of start_x; to the left of start_x - 0.5 it is dropped
    assert X.parse_keysig(st, [acc(st, 'b', 109, FLAT[0])], 100)[0] == -1
    assert X.parse_keysig(st, [acc(st, 'b', 109.1, FLAT[0])], 100) == (0, [], 100)
    assert X.parse_keysig(st, [acc(st, 'b', 99.6, FLAT[0])], 100)[0] == -1
    assert X.parse_keysig(st, [acc(st, 'b', 99.4, FLAT[0])], 100) == (0, [], 100)
    # gap to the previous one at most 8.5
    two = lambda gap: [acc(st, 'b', 101, FLAT[0]), acc(st, 'b', 101 + gap, FLAT[1])]
    assert X.parse_keysig(st, two(8.5), 100)[0] == -2
    assert X.parse_keysig(st, two(8.6), 100)[0] == -1
    # the wrong staff position, the wrong order, a mixture, an unknown glyph
    assert X.parse_keysig(st, [acc(st, 'b', 101, FLAT[1])], 100)[0] == 0
    assert X.parse_keysig(st, [acc(st, 'b', 101, FLAT[0]), acc(st, 'b', 105, FLAT[0])], 100)[0] == -1
    assert X.parse_keysig(st, [acc(st, 'b', 101, FLAT[0]), acc(st, '#', 105, SHARP[1])], 100)[0] == -1
    assert X.parse_keysig(st, [acc(st, '#', 101, SHARP[0]), acc(st, 'b', 105, FLAT[1])], 100)[0] == 1
    assert X.parse_keysig(st, [acc(st, 'x', 101, FLAT[0])], 100)[0] == 0
    # a sharp where a flat belongs and vice versa
    assert X.parse_keysig(st, [acc(st, '#', 101, FLAT[0])], 100)[0] == 0
    assert X.parse_keysig(st, [acc(st, 'b', 101, SHARP[0])], 100)[0] == 0


def test_keysig_bass_clef_is_shifted_by_two_octaves():
    st = bass()
    assert X.parse_keysig(st, [acc(st, 'b', 101, FLAT[0] - 14), acc(st, 'b', 105, FLAT[1] - 14)], 100)[0] == -2
    assert X.parse_keysig(st, [acc(st, 'b', 101, FLAT[0])], 100)[0] == 0
    assert X.parse_keysig(st, [acc(st, '#', 101, SHARP[0] - 14)], 100)[0] == 1


def test_keysig_cancelling_naturals():
    st = treble()
    n = lambda xs, tab, idx: [acc(st, 'n', x, tab[i]) for x, i in zip(xs, idx)]
    f, used, end = X.parse_keysig(st, n([101, 105], FLAT, [0, 1]), 100)
    assert (f, len(used), end) == (0, 2, 109)
    f, used, end = X.parse_keysig(st, n([101, 105], SHARP, [0, 1]), 100)
    assert (f, len(used), end) == (0, 2, 109)
    # not at a flat/sharp position: no key signature
    assert X.parse_keysig(st, [acc(st, 'n', 101, 40)], 100) == (0, [], 100)
    # the second natural is not the next position
    f, used, end = X.parse_keysig(st, n([101, 105], FLAT, [0, 2]), 100)
    assert len(used) == 1
    assert end == 105
    # seven naturals, the eighth is not taken
    accs = n([101 + 4 * i for i in range(7)], FLAT, range(7)) + [acc(st, 'n', 130, FLAT[6])]
    assert len(X.parse_keysig(st, accs, 100)[1]) == 7
    # a natural after flats is a notehead's natural
    accs = [acc(st, 'b', 101, FLAT[0]), acc(st, 'n', 105, FLAT[1])]
    f, used, end = X.parse_keysig(st, accs, 100)
    assert (f, len(used)) == (-1, 1)
    # cancelling naturals followed by the new flats
    accs = [acc(st, 'n', 101, FLAT[0]), acc(st, 'b', 105, FLAT[0])]
    f, used, end = X.parse_keysig(st, accs, 100)
    assert (f, len(used), end) == (-1, 2, 109)
    accs = [acc(st, 'n', 101, FLAT[0]), acc(st, '#', 105, SHARP[0])]
    assert X.parse_keysig(st, accs, 100)[0] == 1


# ------------------------------------------------------------------ parse_timesig

def test_parse_timesig():
    st = treble()           # mid = 95
    d = lambda ch, x, y: G(ch, x, y)
    assert X.parse_timesig(st, [d('3', 100, 90), d('4', 100, 100)]) == (3, 4)
    assert X.parse_timesig(st, [d('2', 100, 94.9), d('2', 100, 95)]) == (2, 2)      # y == mid is the lower row
    assert X.parse_timesig(st, [d('8', 108, 100), d('1', 100, 90), d('2', 108, 90), d('6', 100, 100)]) == (12, 68)
    assert X.parse_timesig(st, [d('c', 100, 95)]) == (4, 4)
    assert X.parse_timesig(st, [d('C', 100, 95)]) == (2, 2)
    assert X.parse_timesig(st, [d('C', 100, 95), d('c', 100, 95)]) == (4, 4)
    assert X.parse_timesig(st, [d('3', 100, 90), d('C', 100, 100)]) == (2, 2)
    assert X.parse_timesig(st, [d('3', 100, 90)]) is None
    assert X.parse_timesig(st, [d('4', 100, 100)]) is None
    assert X.parse_timesig(st, []) is None
    assert X.parse_timesig(st, [d('x', 100, 90), d('4', 100, 100)]) is None


# ------------------------------------------------------------------ voice_split / seq

def ev(x=0.0, up=None, rest_y=None, base=Fr(1), **kw):
    e = X.Event(0, x, base=base, **kw)
    if rest_y is not None:
        e.rest = 'Œ'
        e.rest_y = rest_y
    e.up = up
    return e


def test_voice_split_by_stem_and_rest_height():
    r_hi, r_lo, r_mid1, r_mid2 = ev(rest_y=-1.25), ev(rest_y=1.25), ev(rest_y=-1.24), ev(rest_y=1.24)
    up, down, unk = ev(up=True), ev(up=False), ev(up=None)
    v1, v2, amb = X.voice_split([r_hi, down, r_lo, r_mid1, up, unk, r_mid2])
    assert v1 == [r_hi, up]
    assert v2 == [down, r_lo]
    assert amb == [r_mid1, unk, r_mid2]
    assert X.voice_split([]) == ([], [], [])
    # a rest's own (meaningless) stem direction is ignored
    rest = ev(rest_y=0, up=True)
    assert X.voice_split([rest]) == ([], [], [rest])


def test_seq_sequential_onsets():
    a, b, c = ev(30, base=Fr(1)), ev(10, base=Fr(2)), ev(20, base=Fr(1), dots=1)
    out, t, gaps = X.seq([a, b, c])
    assert out == [(b, Fr(0)), (c, Fr(2)), (a, Fr(7, 2))]
    assert t == Fr(9, 2)
    assert gaps == 0
    assert X.seq([]) == ([], Fr(0), 0)
    w = ev(10, base=Fr(4), whole_measure=True)
    out, t, gaps = X.seq([w, ev(20)])
    assert out[1][1] == 0
    assert t == 1            # a whole-measure rest takes no time here
    assert X.seq([a], anchors=[])[0] == [(a, Fr(0))]


def test_seq_anchor_jumps():
    first = lambda: ev(10, base=Fr(1))
    far = 100                                    # third value: far away, so only the first column test counts
    # same column
    for dx, jump in [(0, True), (1.2, True), (-1.2, True), (1.4, False), (-1.4, False), (3, False)]:
        e2 = ev(50 + dx, base=Fr(1))
        e2.width = 6.0
        out, t, gaps = X.seq([first(), e2], anchors=[(50, Fr(5), far)])
        assert (out[1][1], gaps) == ((Fr(5), 1) if jump else (Fr(1), 0)), dx
    # the anchor must be strictly later than the running time
    out, t, gaps = X.seq([first(), ev(50)], anchors=[(50, Fr(1), far)])
    assert (out[1][1], gaps) == (Fr(1), 0)
    out, t, gaps = X.seq([first(), ev(50)], anchors=[(50, Fr(2), far)])
    assert (out[1][1], gaps) == (Fr(2), 1)
    assert t == 3
    # pushed sideways: e.x - a.x == shift (within 1.5)
    e2 = ev(60)
    e2.width = 1.0
    assert X.seq([first(), e2], anchors=[(50, Fr(5), 10)])[0][1][1] == 5
    e2 = ev(61.4)
    e2.width = 1.0
    assert X.seq([first(), e2], anchors=[(50, Fr(5), 10)])[0][1][1] == 5
    e2 = ev(61.5)
    e2.width = 1.0
    assert X.seq([first(), e2], anchors=[(50, Fr(5), 10)])[0][1][1] == 1
    e2 = ev(58.6)
    e2.width = 1.0
    assert X.seq([first(), e2], anchors=[(50, Fr(5), 10)])[0][1][1] == 5
    e2 = ev(58.5)
    e2.width = 1.0
    assert X.seq([first(), e2], anchors=[(50, Fr(5), 10)])[0][1][1] == 1
    # pushed the other way: a.x - e.x == e.width (within 1.5)
    for ex, jump in [(44, True), (45.4, True), (42.6, True), (45.5, False), (42.5, False)]:
        e2 = ev(ex)
        e2.width = 6.0
        out = X.seq([first(), e2], anchors=[(50, Fr(5), far)])[0]
        assert (out[1][1] == 5) is jump, ex


def test_seq_anchor_choice_prefers_same_column_then_earliest():
    e1 = ev(50)
    e1.width = 6.0
    # two candidates: one in the same column (later onset), one only sideways (earlier onset): same column wins
    out, t, gaps = X.seq([e1], anchors=[(56, Fr(2), 100), (50, Fr(7), 100)])
    assert out[0][1] == 7
    assert gaps == 1
    # both in the same column: the earlier onset
    out, t, gaps = X.seq([e1], anchors=[(50, Fr(7), 100), (50.5, Fr(3), 100)])
    assert out[0][1] == 3
    # both only sideways: the earlier onset
    out, t, gaps = X.seq([e1], anchors=[(56, Fr(7), 100), (56.5, Fr(3), 100)])
    assert out[0][1] == 3
    # several events: a jump moves the running time on, gaps are counted per jump
    a, b = ev(10), ev(30)
    out, t, gaps = X.seq([a, b], anchors=[(10, Fr(2), 100), (30, Fr(5), 100)])
    assert [o[1] for o in out] == [2, 5]
    assert gaps == 2
    assert t == 6
