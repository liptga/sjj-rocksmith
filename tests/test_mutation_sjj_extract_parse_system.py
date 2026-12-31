"""Mutation-step 208 (part 2): sjj_extract.parse_system on hand-made glyphs / vector lines (no PDF).
Geometry: size 20 -> sp 5, treble staff 85..105 (clef y 100), bass staff 155..175 (clef y 160), x0 35, x1 400."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X

L = X.Line


def G(ch, x, y, font='M'):
    return X.Glyph(ch, x, y, 20, font)


def scene(glyphs=(), vlines=(), beams=(), tuplets=()):
    page = SimpleNamespace(pno=3, glyphs=list(glyphs), vlines=list(vlines), hlines=[], beams=list(beams),
                           tuplet_nums=list(tuplets))
    t, b = X.Staff(G('&', 50, 100), 0), X.Staff(G('?', 50, 160), 1)
    t.x1 = b.x1 = 400
    return page, X.System(page, t, b, 7)


def bar(x, w=1.0, y0=85.5, y1=174.5):
    return L(x, y0, x, y1, w)


def run(glyphs=(), vlines=(), beams=(), tuplets=(), bars=(bar(399),)):
    page, s = scene(glyphs, list(vlines) + list(bars), beams, tuplets)
    log = []
    ms, info = X.parse_system(s, log)
    return page, s, ms, info, log


# ------------------------------------------------------------------ barlines

def test_barline_types_and_measure_edges():
    dots = [G('™', 243, 90, 'S'), G('™', 243, 100, 'S'),           # left of the thick line: end repeat
            G('™', 330, 90, 'S'), G('™', 330, 100, 'S')]           # too far right of the last group
    vl = [bar(150), bar(247), bar(250, 3.0),                        # regular, then thin+thick with dots left
          bar(300, 3.0), bar(303)]                                  # thick then thin: heavy-light
    page, s, ms, info, log = run(dots, vl, bars=[])
    assert [(m.x0, m.x1, m.left_bar, m.right_bar) for m in ms] == [
        (35, 150, 'none', 'regular'), (150, 247, 'none', 'end-repeat'), (250, 300, 'none', 'heavy-light'),
        (303, 400, 'none', 'none')]
    assert all(m.sys_id == 7 for m in ms)
    assert [d.used for d in dots] == [True, True, False, False]


def test_barline_start_repeat_final_double_regular():
    dots = [G('™', 156, 90, 'S'), G('™', 156, 160, 'S')]
    vl = [bar(150, 3.0), bar(153), bar(250), bar(253), bar(300), bar(300.0, 0.6), bar(340, 3.0)]
    page, s, ms, info, log = run(dots, vl, bars=[])
    # 150(thick)+153(thin) group = heavy-light? the thin one is right of the thick one and the dots are on its right
    # -> the dots are 3 right of x1=153 -> start-repeat
    assert [(m.x0, m.x1, m.left_bar, m.right_bar) for m in ms] == [
        (35, 150, 'none', 'regular'), (153, 250, 'start-repeat', 'double'), (253, 300, 'none', 'regular'),
        (300, 340, 'none', 'final'), (340, 400, 'none', 'none')]
    assert all(d.used for d in dots)


def test_barline_candidate_filters():
    vl = [bar(150, 0.54),                       # too thin (a stem)
          L(155, 100, 155, 150, 1.0),           # reaches neither staff's top and bottom
          L(150.5, 85.9, 150.5, 105.5, 1.0),    # starts below the treble top + 0.8
          L(151.5, 85.5, 151.5, 104.1, 1.0),    # ends above the treble bottom - 0.8
          L(36.4, 85.5, 36.4, 174.5, 1.0),      # too close to the staff start (35 + 1.5)
          L(36.6, 85.5, 36.6, 174.5, 1.0),      # just far enough
          L(160, 85.7, 160, 105.5, 1.0),        # treble only, top within 0.8
          L(170, 85.5, 170, 104.3, 1.0),        # treble only, bottom within 0.8
          L(180, 85.5, 180, 174.5, 0.55),       # exactly 0.55 is accepted
          L(190, 10, 190, 20, 1.0),             # outside the staff
          L(195, 0, 195, 500, 1.0),             # spans the staff but its middle (250) is below the system
          L(196, -500, 196, 200, 1.0),          # ... or above it
          L(200, 85.5, 200, 105.5, 1.0),
          L(210, 156, 210, 174.5, 1.0),         # bass only, starts below its top + 0.8: rejected
          L(220, 155.5, 220, 174.5, 1.0)]       # bass only: accepted
    page, s, ms, info, log = run(vlines=vl, bars=[])
    assert [m.x0 for m in ms] == [35, 36.6, 160, 170, 180, 200, 220]
    assert [m.x1 for m in ms] == [36.6, 160, 170, 180, 200, 220, 400]


def test_barline_grouping_distance_and_end():
    # 4.4 apart: one group (double); 4.5 apart: two bars
    page, s, ms, info, log = run(vlines=[bar(100), bar(104.4), bar(200), bar(204.5)], bars=[])
    assert [m.right_bar for m in ms] == ['double', 'regular', 'regular', 'none']
    # a last barline within 4 of the staff end: no extra 'none' measure; 4 or more away: one more
    page, s, ms, info, log = run(bars=[bar(396.1)])
    assert [(m.x0, m.x1) for m in ms] == [(35, 396.1)]
    page, s, ms, info, log = run(bars=[bar(395.9)])
    assert [(m.x0, m.x1) for m in ms] == [(35, 395.9), (395.9, 400)]
    # no barline at all: one measure over the whole staff
    page, s, ms, info, log = run(bars=[])
    assert [(m.x0, m.x1, m.right_bar) for m in ms] == [(35, 400, 'none')]


# ------------------------------------------------------------------ key / time signatures

def test_key_and_time_signature_per_staff():
    t, b = X.Staff(G('&', 50, 100), 0), X.Staff(G('?', 50, 160), 1)

    def a(st, ch, x, dia):
        return G(ch, x, st.yref - (dia - st.refnum) * st.sp / 2)

    gl = [a(t, 'b', 70, X.KS_T_FLAT[0]), a(t, 'b', 74, X.KS_T_FLAT[1]),                   # treble: 2 flats
          a(b, 'b', 70, X.KS_T_FLAT[0] - 14), a(b, 'b', 74, X.KS_T_FLAT[1] - 14),         # bass: 2 flats
          G('3', 90, 90), G('4', 90, 100), G('3', 90, 150), G('4', 90, 170),              # 3/4 on both staves
          G('2', 250, 90), G('2', 250, 100), G('2', 250, 150), G('2', 250, 170)]          # 2/2 in measure 1
    page, s, ms, info, log = run(gl, bars=[bar(200)])
    assert info['key'] == {(0, 0): -2, (1, 0): -2}
    assert info['ts'] == {(0, 0): (3, 4), (1, 0): (3, 4), (0, 1): (2, 2), (1, 1): (2, 2)}
    assert all(g.used for g in gl)


def test_key_signature_extra_accidental_on_one_staff_is_shortened():
    t, b = X.Staff(G('&', 50, 100), 0), X.Staff(G('?', 50, 160), 1)

    def a(st, ch, x, dia):
        return G(ch, x, st.yref - (dia - st.refnum) * st.sp / 2)

    # the treble staff reads a third flat (really an accidental of the first note), the bass one two: both get 2
    gl = [a(t, 'b', 70, X.KS_T_FLAT[0]), a(t, 'b', 74, X.KS_T_FLAT[1]), a(t, 'b', 78, X.KS_T_FLAT[2]),
          a(b, 'b', 70, X.KS_T_FLAT[0] - 14), a(b, 'b', 74, X.KS_T_FLAT[1] - 14)]
    page, s, ms, info, log = run(gl)
    assert info['key'] == {(0, 0): -2, (1, 0): -2}
    assert [g.used for g in gl] == [True, True, False, True, True]
    # the same with sharps
    gl = [a(t, '#', 70, X.KS_T_SHARP[0]), a(t, '#', 74, X.KS_T_SHARP[1]), a(t, '#', 78, X.KS_T_SHARP[2]),
          a(b, '#', 70, X.KS_T_SHARP[0] - 14)]
    page, s, ms, info, log = run(gl)
    assert info['key'] == {(0, 0): 1, (1, 0): 1}


def test_key_change_after_barline_needs_both_staves():
    t, b = X.Staff(G('&', 50, 100), 0), X.Staff(G('?', 50, 160), 1)

    def a(st, ch, x, dia):
        return G(ch, x, st.yref - (dia - st.refnum) * st.sp / 2)

    both = [a(t, '#', 202, X.KS_T_SHARP[0]), a(b, '#', 202, X.KS_T_SHARP[0] - 14)]
    page, s, ms, info, log = run(both, bars=[bar(200)])
    assert info['key'] == {(0, 0): 0, (1, 0): 0, (0, 1): 1, (1, 1): 1}
    assert all(g.used for g in both)
    one = [a(t, '#', 202, X.KS_T_SHARP[0])]
    page, s, ms, info, log = run(one, bars=[bar(200)])
    assert info['key'] == {(0, 0): 0, (1, 0): 0}
    assert log == ['p3 sys7 staff0: unattached accidental # x=202.0']
    assert not one[0].used
    # the two staves disagree on the number of accidentals
    two = [a(t, '#', 202, X.KS_T_SHARP[0]), a(t, '#', 206, X.KS_T_SHARP[1]), a(b, '#', 202, X.KS_T_SHARP[0] - 14)]
    page, s, ms, info, log = run(two, bars=[bar(200)])
    assert (0, 1) not in info['key']


def test_accidental_before_a_note_is_not_a_key_change():
    t = X.Staff(G('&', 50, 100), 0)
    y = t.yref - (X.KS_T_SHARP[0] - t.refnum) * t.sp / 2
    gl = [G('#', 202, y), G('œ', 210, y)]                 # a note right behind it at the same height
    page, s, ms, info, log = run(gl, bars=[bar(200)])
    assert info['key'] == {(0, 0): 0, (1, 0): 0}
    assert gl[0].used is True                              # taken as the accidental of the note
    heads = [h for m in ms for e in m.events for h in e.heads]
    assert [h.acc for h in heads] == [1]


# ------------------------------------------------------------------ noteheads, stems, flags, rests

def stem(x, y0, y1, w=0.4):
    return L(x, y0, x, y1, w)


def events(ms):
    return [e for m in ms for e in m.events]


def test_stem_up_stem_down_whole_and_orphans():
    gl = [G('œ', 100, 90),                       # quarter, stem up on the right side
          G('˙', 150, 100),                      # half, stem down on the left side... (right of head x+0.1)
          G('w', 200, 95),                       # whole note: no stem
          G('œ', 250, 95)]                       # stemless quarter: logged
    vl = [stem(100 + 5.75 * 20 / 17, 60, 90), stem(150.1, 100, 130)]
    page, s, ms, info, log = run(gl, vl)
    evs = sorted(events(ms), key=lambda e: e.x)
    assert [(e.staff, e.x, e.up, e.base) for e in evs] == [
        (0, 100, True, Fr(1)), (0, 150, False, Fr(2)), (0, 200, None, Fr(4)), (0, 250, None, Fr(1))]
    assert [e.stem is not None for e in evs] == [True, True, False, False]
    assert [(h.kind, h.dia) for e in evs for h in e.heads] == [('q', 36), ('h', 32), ('w', 34), ('q', 34)]
    assert log == ['p3 sys7 staff0: stemless q head at x=250.0']
    assert all(e.sys_id == 7 and e.measure == -1 for e in evs)
    assert all(e.width == pytest.approx(0.341 * 20) or e.width == pytest.approx(0.49 * 20) for e in evs)
    assert evs[2].width == pytest.approx(9.8)


def test_stem_matching_tolerance_and_vertical_window():
    base = 100 + 5.75 * 20 / 17
    gl = [G('œ', 100, 90)]
    for dx, ok in [(0.9, True), (-0.9, True), (1.1, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(base + dx, 60, 90)])
        assert (events(ms)[0].stem is not None) is ok, dx
    # head y must be within 0.75 sp (3.75) of the stem's ends
    for y1, ok in [(86.4, True), (85.8, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(base, 40, y1)])
        assert (events(ms)[0].stem is not None) is ok, y1
    for y0, ok in [(93.4, True), (94.2, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(base, y0, 130)])
        assert (events(ms)[0].stem is not None) is ok, y0
    # too short a stem (<= 0.9 sp = 4.5) and a thick line (a barline-like width) are no stems
    page, s, ms, info, log = run([G('œ', 100, 90)], [stem(base, 86, 90.4)])
    assert events(ms)[0].stem is None
    page, s, ms, info, log = run([G('œ', 100, 90)], [stem(base, 60, 90, w=0.55)])
    assert events(ms)[0].stem is None
    # a whole note never takes a stem
    page, s, ms, info, log = run([G('w', 100, 90)], [stem(base, 60, 90)])
    assert events(ms)[0].stem is None


def test_chord_stem_segments_are_merged_and_chord_heads_share_an_event():
    base = 100 + 5.75 * 20 / 17
    gl = [G('œ', 100, 90), G('œ', 100, 80)]
    vl = [stem(base, 60, 85), stem(base, 85.6, 90)]          # touching segments (gap 0.6)
    page, s, ms, info, log = run(gl, vl)
    (e,) = events(ms)
    assert (e.stem.y0, e.stem.y1) == (60, 90)
    assert len(e.heads) == 2
    assert e.up is True
    assert e.x == 100
    vl = [stem(base, 60, 85), stem(base, 85.7, 90)]          # a gap of 0.7: two stems
    page, s, ms, info, log = run(gl, vl)
    assert len(events(ms)) == 2


def test_half_chord_base_by_majority_and_flags():
    base = 100 + 5.75 * 20 / 17
    tip = 60
    # eighth flag (up) at the stem's top; double flag; down flag at the stem's bottom
    gl = [G('œ', 100, 90), G('j', base, tip + 4 * 20 / 17),
          G('œ', 150, 90), G('r', base + 50, tip + 4 * 20 / 17),
          G('œ', 200, 90), G('J', base + 100 + 0, 90 - 4 * 20 / 17 + 4 * 20 / 17)]
    vl = [stem(base, 60, 90), stem(base + 50, 60, 90), stem(base + 100, 60, 90)]
    page, s, ms, info, log = run(gl, vl)
    evs = sorted(events(ms), key=lambda e: e.x)
    assert [e.base for e in evs][:2] == [Fr(1, 2), Fr(1, 4)]
    assert evs[0].up is True
    assert gl[1].used
    assert gl[3].used
    # flag too far from the stem (1.5 sideways) or from the tip: unattached, logged
    gl = [G('œ', 100, 90), G('j', base + 1.6, tip + 4 * 20 / 17), G('J', base, 20)]
    page, s, ms, info, log = run(gl, [stem(base, 60, 90)])
    assert events(ms)[0].base == Fr(1)
    assert log == [f'p3 sys7: unattached flag j at x={base + 1.6:.1f}', f'p3 sys7: unattached flag J at x={base:.1f}']
    # the flag tolerance: |g.y - tip| - 4*size/17 within 4
    gl = [G('œ', 100, 90), G('j', base, tip + 4 * 20 / 17 + 3.9)]
    page, s, ms, info, log = run(gl, [stem(base, 60, 90)])
    assert events(ms)[0].base == Fr(1, 2)
    gl = [G('œ', 100, 90), G('j', base, tip + 4 * 20 / 17 + 4.1)]
    page, s, ms, info, log = run(gl, [stem(base, 60, 90)])
    assert events(ms)[0].base == Fr(1)
    # two half heads in a chord: base 2; a half + two quarters: base 1
    gl = [G('˙', 100, 90), G('˙', 100, 80)]
    page, s, ms, info, log = run(gl, [stem(base - 0.0, 60, 90)])
    assert events(ms)[0].base == Fr(2)


def test_beams_set_duration_and_beam_key():
    base = 100 + 5.75 * 20 / 17
    gl = [G('œ', 100, 90), G('œ', 130, 90), G('˙', 160, 90)]
    vl = [stem(base, 60, 90), stem(base + 30, 60, 90), stem(base + 60, 60, 90)]
    bm1 = X.Beam(base - 1, base + 31, 60.5, 60.5)
    bm2 = X.Beam(base - 1, base + 31, 64.5, 64.5)           # a second beam (sixteenths)
    page, s, ms, info, log = run(gl, vl, beams=[bm1, bm2, X.Beam(base + 59, base + 70, 60, 60)])
    evs = sorted(events(ms), key=lambda e: e.x)
    assert evs[0].base == Fr(1, 4)
    assert evs[1].base == Fr(1, 4)
    assert evs[0].beam_key == id(bm1) == evs[1].beam_key           # the nearer beam to the stem tip
    assert evs[2].base == Fr(2)
    assert evs[2].beam_key is not None
    # beam far from the stem tip (>= 2.9 sp = 14.5) or not covering the stem: nothing
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[X.Beam(base - 1, base + 5, 40, 40)])
    assert events(ms)[0].base == Fr(1)
    assert events(ms)[0].beam_key is None
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[X.Beam(base + 1.1, base + 5, 60, 60)])
    assert events(ms)[0].beam_key is None
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[X.Beam(base + 1.0 - 6, base - 1.1, 60, 60)])
    assert events(ms)[0].beam_key is None
    # beam y outside the stem's extent (+- 2)
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[X.Beam(base - 1, base + 1, 57.9, 57.9)])
    assert events(ms)[0].beam_key is None
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[X.Beam(base - 1, base + 1, 58.1, 58.1)])
    assert events(ms)[0].base == Fr(1, 2)


def test_rests():
    gl = [G('Œ', 100, 90), G('Ó', 140, 100), G('‰', 180, 90), G('≈', 220, 95), G('∑', 260, 95),
          G('Œ', 300, 150), G('Œ', 340, 170)]
    page, s, ms, info, log = run(gl)
    evs = sorted(events(ms), key=lambda e: e.x)
    assert [(e.staff, e.rest, e.base, e.whole_measure) for e in evs] == [
        (0, 'Œ', Fr(1), False), (0, 'Ó', Fr(2), False), (0, '‰', Fr(1, 2), False), (0, '≈', Fr(1, 4), False),
        (0, '∑', Fr(4), True), (1, 'Œ', Fr(1), False), (1, 'Œ', Fr(1), False)]
    assert [e.rest_y for e in evs] == [-1.0, 1.0, -1.0, 0.0, 0.0, -3.0, 1.0]
    assert [e.width for e in evs] == [6.0] * 7                 # 0.3 * size
    assert all(e.x == g.x for e, g in zip(evs, sorted(gl, key=lambda g: g.x)))


# ------------------------------------------------------------------ accidentals, dots

def test_accidental_boundaries_and_first_wins():
    def acc_of(ax, hx, hy=90.0):
        page, s, ms, info, log = run([G('b', ax, 90), G('œ', hx, hy)])
        return [h.acc for e in events(ms) for h in e.heads][0], [x for x in log if 'accidental' in x]

    assert acc_of(100, 101.6)[0] == -1
    assert acc_of(100, 101.5)[0] is None
    assert acc_of(100, 125.9)[0] == -1
    assert acc_of(100, 126)[0] is None
    assert acc_of(100, 110, 91.4)[0] == -1
    assert acc_of(100, 110, 91.6)[0] is None
    assert acc_of(100, 126)[1] == ['p3 sys7 staff0: unattached accidental b x=100.0']
    # a head that already has an explicit accidental keeps it, the second glyph is still consumed
    gl = [G('#', 80, 90), G('b', 90, 90), G('œ', 100, 90)]
    page, s, ms, info, log = run(gl)
    assert [h.acc for e in events(ms) for h in e.heads] == [-1]      # the flat comes first in the scan
    assert gl[0].used
    assert gl[1].used
    assert not [x for x in log if 'accidental' in x]
    # the accidental goes to the nearer of two heads
    gl = [G('n', 80, 90), G('œ', 100, 90), G('œ', 90, 90)]
    page, s, ms, info, log = run(gl)
    assert {h.x: h.acc for e in events(ms) for h in e.heads} == {90: 0, 100: None}


def head_event(ms, x):
    return next(e for e in events(ms) if e.x == x)


def test_dots_special_font_dots_attach_to_events():
    def d(x, y):
        return G('™', x, y, 'S')

    # the dot glyph is the same one used for repeat signs; here no barline is near, so it is an augmentation dot
    gl = [G('œ', 100, 90), d(100 + 6.82 + 3, 90),                         # one dot
          G('Œ', 200, 90), d(200 + 6 + 3, 90),                            # a rest's dot
          G('œ', 300, 90), d(300 + 6.82 + 3, 90), d(300 + 6.82 + 8, 90),   # two dots (columns 1.2 apart or more)
          G('œ', 350, 90), d(350 + 6.82 + 3, 90), d(350 + 6.82 + 3.5, 90)]  # the same column: one dot
    page, s, ms, info, log = run(gl)
    assert [(e.x, e.dots) for e in sorted(events(ms), key=lambda e: e.x)] == [(100, 1), (200, 1), (300, 2), (350, 1)]
    # too far (>= 8.5 right of the head's right edge), too far vertically, behind (dx <= -0.5)
    gl = [G('œ', 100, 90), d(100 + 6.82 + 8.6, 90)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 0
    gl = [G('œ', 100, 90), d(100 + 6.82 + 8.4, 90)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 1
    gl = [G('œ', 100, 90), d(100 + 6.82 + 3, 90 + 4.3)]                  # 0.85 sp = 4.25
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 0
    gl = [G('œ', 100, 90), d(100 + 6.82 + 3, 90 + 4.2)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 1
    gl = [G('œ', 100, 90), d(100 + 6.82 - 0.6, 90)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 0
    # a rest: right edge x + 0.3 size = +6, y within 1.6 sp (8)
    gl = [G('Œ', 100, 90), d(100 + 6 + 3, 90 + 12.9)]                     # rest centre 90 -> |dy| 12.9 > 8 -> not
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 0
    gl = [G('Œ', 100, 90), d(100 + 6 + 3, 90 + 7.9)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 1
    gl = [G('Œ', 100, 90), d(100 + 6 + 3, 90 + 8.1)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 0
    # a dot goes to the nearest of two events on its staff only; a bass dot never to a treble note
    gl = [G('œ', 100, 90), G('œ', 100, 150), d(100 + 6.82 + 3, 150)]
    page, s, ms, info, log = run(gl)
    assert sorted((e.staff, e.dots) for e in events(ms)) == [(0, 0), (1, 1)]
    # the closer of two events wins
    gl = [G('œ', 100, 90), G('˙', 104, 90), d(104 + 6.82 + 3, 90)]
    page, s, ms, info, log = run(gl)
    assert sorted((e.x, e.dots) for e in events(ms)) == [(100, 0), (104, 1)]
    # more than two columns: at most two dots
    gl = [G('œ', 100, 90)] + [d(100 + 6.82 + 1 + 2.5 * k, 90) for k in range(3)]
    page, s, ms, info, log = run(gl)
    assert events(ms)[0].dots == 2


# ------------------------------------------------------------------ tuplets, fermatas, arpeggios, caesuras, tenuti

def tuplet_word(text, cx, y):
    return X.Word(text, cx - 2, cx + 2, y)


def test_tuplet_ratio_over_a_beam():
    base = 5.75 * 20 / 17
    gl = [G('œ', 100, 90), G('œ', 120, 90), G('œ', 140, 90)]
    vl = [stem(100 + base, 60, 90), stem(120 + base, 60, 90), stem(140 + base, 60, 90)]
    bm = X.Beam(100 + base - 1, 140 + base + 1, 60.5, 60.5)
    for n, ratio in [(3, (3, 2)), (2, (2, 3)), (5, (5, 4)), (6, (6, 4)), (7, (7, 4)), (9, (9, 8))]:
        page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word(str(n), 120 + base, 55)])
        assert [e.tuplet for e in sorted(events(ms), key=lambda e: e.x)] == [ratio] * 3, n
    # a number without a beam under it: logged; a non-digit text and a word outside the system are ignored
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('3', 300, 55)])
    assert log == ['p3 sys7: tuplet 3 without beam']
    assert all(e.tuplet is None for e in events(ms))
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('x', 120, 55), tuplet_word('3', 120, 500)])
    assert log == []
    assert all(e.tuplet is None for e in events(ms))
    # the beam must be within 4 sp = 20 vertically and horizontally within 2
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('3', 120 + base, 80.6)])
    assert log == ['p3 sys7: tuplet 3 without beam']
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('3', 120 + base, 79.6)])
    assert all(e.tuplet == (3, 2) for e in events(ms))
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('3', 100 + base - 1 - 2.1 + 0, 55)])
    assert log
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tuplet_word('3', 140 + base + 1 + 1.9, 55)])
    assert not log
    # two beams: the nearer one is taken
    far = X.Beam(100 + base - 1, 140 + base + 1, 70.5, 70.5)
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[far, X.Beam(100 + base - 1, 140 + base + 1, 60.5, 60.5)],
                                 tuplets=[tuplet_word('3', 120, 58)])
    assert events(ms)[0].tuplet == (3, 2)


def test_fermata_arpeggio_caesura_tenuto():
    gl = [G('œ', 100, 90), G('œ', 200, 90), G('œ', 300, 90),
          G('U', 100 - 6.82 / 2 + 0.27 * 20 - 5, 60, 'M'),            # fermata above the first note
          G('u', 300 - 6.82 / 2 + 0.27 * 20 - 5, 120, 'M'),           # fermata below the third one
          G('∏', 90, 90, 'S'),                                         # arpeggio 10 left of the first note
          G('', 150, 90, 'S'),                                        # caesura after the first note
          G('-', 202, 80)]                                             # tenuto at the 2nd
    page, s, ms, info, log = run(gl)
    evs = sorted(events(ms), key=lambda e: e.x)
    assert [e.fermata for e in evs] == ['above', None, 'below']
    assert [e.arpeggio for e in evs] == [True, False, False]
    assert [e.caesura for e in evs] == [True, False, False]
    assert [e.tenuto for e in evs] == [False, True, False]
    # arpeggio: needs 2 < dx < 16 to a note (not a rest)
    for gx, ok in [(97.9, True), (98.0, False), (84.1, True), (84.0, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90), G('∏', gx, 90, 'S')])
        assert events(ms)[0].arpeggio is ok, gx
    page, s, ms, info, log = run([G('Œ', 100, 90), G('∏', 90, 90, 'S')])
    assert events(ms)[0].arpeggio is False
    # the arpeggio's staff: a bass one goes to the bass note only
    page, s, ms, info, log = run([G('œ', 100, 90), G('œ', 100, 150), G('∏', 90, 150, 'S')])
    assert sorted((e.staff, e.arpeggio) for e in events(ms)) == [(0, False), (1, True)]
    # caesura: the last event left of it; none left of it -> nothing
    page, s, ms, info, log = run([G('œ', 100, 90), G('œ', 200, 90), G('', 150, 90, 'S'), G('', 50, 90, 'S')])
    assert [e.caesura for e in sorted(events(ms), key=lambda e: e.x)] == [True, False]
    # tenuto: nearest by x plus the head distance
    page, s, ms, info, log = run([G('œ', 100, 90), G('œ', 110, 70), G('-', 105, 70)])
    assert sorted((e.x, e.tenuto) for e in events(ms)) == [(100, False), (110, True)]
    page, s, ms, info, log = run([G('Œ', 100, 90), G('-', 100, 90)])
    assert events(ms)[0].tenuto is True


# ------------------------------------------------------------------ distribution into measures

def test_events_go_to_their_measure_or_are_logged():
    # measures: 35..200 and 200..400; an event belongs to a measure if x0 - 0.5 <= x < x1 + 0.5 (first match)
    for x, mi in [(34.4, None), (34.6, 0), (200.4, 0), (200.6, 1), (400.4, 1), (400.6, None)]:
        page, s, ms, info, log = run([G('œ', x, 90)], bars=[bar(200)])
        got = [i for i, m in enumerate(ms) if m.events]
        assert got == ([] if mi is None else [mi]), x
        outside = [f'p3 sys7: event outside measures at x={x:.1f}']
        assert [l for l in log if 'outside' in l] == (outside if mi is None else []), x
    # event widths: a note 0.341 size, a whole note 0.49 size, a rest 0.3 size
    page, s, ms, info, log = run([G('œ', 100, 90), G('w', 150, 90), G('Œ', 200, 90)], bars=[])
    assert [e.width for e in sorted(events(ms), key=lambda e: e.x)] == pytest.approx([6.82, 9.8, 6.0])
