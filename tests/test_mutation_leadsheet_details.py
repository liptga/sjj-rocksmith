"""Mutation tests of leadsheet.parse_system, second half: accidentals of heads, stems, flags, beams, fermatas, repeat signs,
augmentation dots, volta brackets and the info dict (synthetic glyphs and lines)."""
import leadsheet as LS

PBAND = (100.0, 140.0, 50.0, 500.0)          # sp = 10
BAND0 = (0.0, 40.0, 50.0, 500.0)             # top at 0: exact float comparisons
BAND3 = (100.0, 108.0, 50.0, 500.0)          # sp = 2: a stem must be longer than 3
KEY1 = [('music', '&', 60.0, 120.0), ('music', '#', 75.0, 100.0)]    # ks_end = 75


def g(kind, ch, x, y, box=(0.0, 0.0, 12.0, 0.0)):
    return (x, y, {'kind': kind, 'char': ch, 'box': box, 'font': None})


def G(*spec):
    return [g(*s) for s in spec]


def head(x, y, ch='œ'):
    return g('music', ch, x, y)


def run2(glyphs, lines=(), quads=(), band=PBAND, bars=((300.0, 1.0),), paths=()):
    vl = [(x, band[0], band[1], w) for x, w in bars] + list(lines)
    log = []
    ms, info = LS.parse_system({'paths': list(paths)}, glyphs, band, vl, list(quads), log, 7)
    return ms, info, log


def evs2(glyphs, **kw):
    return run2(glyphs, **kw)[1]['evs']


def hpath(x0, x1, y):
    return {'cmds': [('M', (x0, y)), ('L', (x1, y))], 'stroke': True, 'fill': False, 'width': 1.0}


# ------------------------------------------------------------------------------------------ accidentals of heads

def acc_of(*glyphs, hx=200.0, hy=120.0):
    h, = [e for e in evs2(list(glyphs) + [head(hx, hy)]) if e.kind == 'note']
    return h.acc


def test_accidental_signs_and_attach_window():
    for ch, val in (('#', 1), ('b', -1), ('n', 0)):
        assert acc_of(g('music', ch, 195.0, 120.0)) == val
    assert acc_of(g('music', '#', 199.5, 120.0)) == 1             # 0.5 left of the head is still left of it
    assert acc_of(g('music', '#', 200.0, 120.0)) is None
    assert acc_of(g('music', '#', 191.0, 120.0)) is None              # 9 is too far, 8.5 is not
    assert acc_of(g('music', '#', 191.5, 120.0)) == 1
    assert acc_of(g('music', '#', 190.5, 120.0)) is None
    assert acc_of(g('music', '#', 195.0, 125.0)) == 1                 # within 0.6 * sp in y
    for dy in (6.0, 7.0):
        assert acc_of(g('music', '#', 195.0, 120.0 + dy)) is None
    # the nearest accidental wins
    assert acc_of(g('music', 'b', 192.0, 120.0), g('music', '#', 197.0, 120.0)) == 1


def test_accidental_must_be_right_of_the_key_signature():
    def acc_after_key(x):
        glyphs = G(*KEY1, ('music', 'n', x, 100.0), ('music', 'œ', 80.0, 100.0))
        h, = [e for e in evs2(glyphs) if e.kind == 'note']
        return h.acc
    assert acc_after_key(75.2) is None                                # 0.5 after the last key sign x
    assert acc_after_key(75.5) is None
    assert acc_after_key(76.0) == 0


def test_a_rest_before_a_note_does_not_stop_the_accidentals():
    rest = g('music', 'Œ', 100.0, 120.0, box=(0.0, 0.0, 6.0, 8.0))
    evs = evs2([rest, g('music', '#', 195.0, 120.0), head(200.0, 120.0)])
    assert [e.kind for e in evs] == ['rest', 'note']
    assert evs[1].acc == 1


def test_key_signature_accidentals_survive_later_key_changes():
    glyphs = [g('music', '#', 305.0, 100.0), g('music', '#', 313.0, 115.0), head(320.0, 115.0),
              g('music', 'b', 455.0, 120.0), g('music', 'b', 463.0, 105.0)]
    ms, info, _ = run2(glyphs, bars=((300.0, 1.0), (450.0, 1.0), (600.0, 1.0)))
    assert info['key_changes'] == {1: 2, 2: -2}
    h, = [e for e in info['evs'] if e.kind == 'note']
    assert h.acc is None


def test_single_accidental_before_a_head_needs_dx_below_8_and_dy_below_6():
    sharp = g('music', '#', 305.0, 100.0)

    def kc(hx, hy):
        return run2([sharp, head(hx, hy)], bars=((300.0, 1.0), (450.0, 1.0)))[1]['key_changes']
    assert kc(313.0, 100.0) == {1: 1}
    assert kc(313.5, 100.0) == {1: 1}
    assert kc(310.0, 106.0) == {1: 1}
    assert kc(310.0, 107.0) == {1: 1}
    assert kc(312.9, 100.0) == {}
    assert kc(310.0, 105.0) == {}
    # a natural before the new signature keeps the key even if it is the same as the current one
    glyphs = G(*KEY1, ('music', 'n', 305.0, 120.0), ('music', '#', 315.0, 100.0))
    assert run2(glyphs, bars=((300.0, 1.0), (450.0, 1.0)))[1]['key_changes'] == {1: 1}


# ------------------------------------------------------------------------------------------ stems

def stem_of(*lines, band=PBAND, hx=200.0, hy=120.0, ch='œ', box=(0.0, 0.0, 12.0, 0.0)):
    h, = evs2([g('music', ch, hx, hy, box=box)], lines=lines, band=band)
    return h.stem


def test_up_and_down_stems():
    assert stem_of((211.8, 85.0, 120.0, 0.3)) == (211.8, 85.0, True)
    assert stem_of((200.2, 120.0, 155.0, 0.3)) == (200.2, 155.0, False)
    assert stem_of((211.8, 100.0, 120.0, 0.3)) == (211.8, 100.0, True)         # 20 long
    assert stem_of((211.8, 30.0, 120.0, 0.3)) is None                          # exactly 9 * sp: not a stem
    assert stem_of((211.8, 25.0, 120.0, 0.3)) is None
    assert stem_of((211.8, 20.0, 120.0, 0.3)) is None
    assert stem_of((211.8, 105.0, 120.0, 0.3)) is None                         # exactly 1.5 * sp
    assert stem_of((211.8, 108.0, 120.0, 0.3)) is None
    assert stem_of((211.8, 85.0, 120.0, 0.5)) is None                          # w must be below STEM_W
    assert stem_of((211.8, 85.0, 120.0, 1.0)) is None
    assert stem_of((250.0, 85.0, 120.0, 0.3)) is None                          # too far in x, right in y
    assert stem_of((212.7, 85.0, 120.0, 0.3)) is None                          # 0.9 from the stem place
    assert stem_of((199.2, 120.0, 155.0, 0.3)) is None
    assert stem_of((201.9, 120.0, 155.0, 0.3)) is None
    assert stem_of((211.2, 80.0, 120.0, 0.3), (211.8, 90.0, 120.0, 0.3)) == (211.8, 90.0, True)     # the nearest line wins
    assert stem_of((200.2, 120.0, 155.0, 0.3), (211.8, 85.0, 120.0, 0.3))[2] is True   # the up stem is tried first
    assert stem_of((211.8, 85.0, 120.0, 0.3), box=(0.0, 0.0, 12.0, 0.0), ch='w') is None   # a whole note has no stem
    assert stem_of((211.8, 85.0, 123.0, 0.3)) is None


def test_stem_exact_limits():
    kw = dict(band=BAND0, hx=0.0, hy=0.0)
    assert stem_of((11.8, -35.0, 0.0, 0.3), **kw) == (11.8, -35.0, True)
    assert stem_of((11.8, -35.0, 1.2, 0.3), **kw) is None                       # |y1 - y| must be below 1.2
    assert stem_of((11.8, -35.0, 2.0, 0.3), **kw) is None
    assert stem_of((0.2, 0.0, 35.0, 0.3), **kw) == (0.2, 35.0, False)
    assert stem_of((0.2, 1.2, 36.2, 0.3), **kw) is None
    assert stem_of((0.2, 2.0, 37.0, 0.3), **kw) is None
    assert stem_of((1.0, 0.0, 35.0, 0.3), **kw) is None                          # 0.8 from the place of the stem
    assert stem_of((12.7, -35.0, 0.0, 0.3), **kw) is None
    assert stem_of((-0.9, 0.0, 35.0, 0.3), **kw) is None
    assert stem_of((1.9, 0.0, 35.0, 0.3), **kw) is None


def test_stem_must_reach_a_space_beyond_the_head_even_in_a_small_staff():
    kw = dict(band=BAND3, hx=200.0, hy=104.0)
    assert stem_of((211.8, 100.0, 105.1, 0.3), **kw) == (211.8, 100.0, True)
    assert stem_of((211.8, 102.0, 105.1, 0.3), **kw) is None                    # far end exactly 1 sp above the head
    assert stem_of((200.2, 102.9, 108.0, 0.3), **kw) == (200.2, 108.0, False)
    assert stem_of((200.2, 102.9, 106.0, 0.3), **kw) is None                    # exactly 1 sp below


def test_rests_have_no_stems():
    rest = g('music', 'Œ', 100.0, 120.0, box=(0.0, 0.0, 6.0, 8.0))
    r, = evs2([rest], lines=[(105.8, 85.0, 120.0, 0.3)])
    assert r.kind == 'rest'
    assert r.stem is None


# ------------------------------------------------------------------------------------------ flags

def flag_run(a, b, fx, fy, hb=(200.0, 130.0)):
    glyphs = [head(200.0, 120.0), head(hb[0], hb[1]), g('music', 'j', fx, fy)]
    lines = [(a[0], a[1], 120.0, 0.3), (b[0], b[1], hb[1], 0.3)]
    ms, info, log = run2(glyphs, lines=lines)
    ha, hb_ = info['evs']
    return ha.flags, hb_.flags, log


def test_flag_goes_to_the_stem_with_the_smallest_distance():
    for a, b, fx, fy, who in (((211.7, 50), (212.0, 70), 212.7, 75, 'B'), ((211.8, 80), (212.0, 80), 212.7, 100, 'B'),
                              ((212.0, 95), (211.9, 80), 212.4, 70, 'B'), ((211.2, 50), (212.3, 75), 212.4, 60, 'A'),
                              ((212.0, 80), (212.0, 99), 212.0, 88, 'A')):
        fa, fb, log = flag_run(a, b, fx, fy)
        assert (fa, fb) == ((1, 0) if who == 'A' else (0, 1)), (a, b, fx, fy)
        assert log == []
    # dx counts 1:1, dy a quarter: 1.4 + 1 loses against 0 + 2 only if dy is not weighted more
    fa, fb, _ = flag_run((212.0, 80), (213.4, 84), 212.0, 88, hb=(201.5, 130.0))
    assert (fa, fb) == (1, 0)
    # equal distance: the first event
    glyphs = [head(200.0, 120.0), head(200.5, 130.0), g('music', 'r', 212.0, 85.0)]
    ms, info, log = run2(glyphs, lines=[(212.0, 85.0, 120.0, 0.3), (212.0, 85.0, 130.0, 0.3)])
    assert [e.flags for e in info['evs']] == [2, 0]


def test_flag_limits_and_log():
    def flag_at(fx, fy):
        glyphs = [head(200.0, 120.0), g('music', 'j', fx, fy)]
        _, info, log = run2(glyphs, lines=[(212.0, 85.0, 120.0, 0.3)])
        return info['evs'][0].flags, log
    assert flag_at(213.5, 85.0) == (0, ['song 7: flag j at x=213.5 has no stem'])        # exactly 1.5 away
    assert flag_at(213.4, 85.0) == (1, [])
    assert flag_at(214.0, 85.0)[0] == 0
    assert flag_at(212.0, 120.0)[0] == 0                                                 # exactly 3.5 * sp away
    assert flag_at(212.0, 119.0)[0] == 1
    assert flag_at(212.0, 90.0)[0] == 1
    assert flag_at(212.0, 125.0)[0] == 0
    assert flag_at(212.0, 55.0)[0] == 1


# ------------------------------------------------------------------------------------------ beams

def beam_run(quads, stem=(212.0, 88.0, 120.0), hy=120.0, down=False):
    line = (stem[0], stem[1], stem[2], 0.3)
    ms, info, log = run2([head(200.0, hy)], lines=[line], quads=quads)
    h, = info['evs']
    return h.beams, h.group


def test_beam_counts_and_groups():
    assert beam_run([(100.0, 300.0, 88.0, 88.0)]) == (1, frozenset({0}))
    assert beam_run([(100.0, 300.0, 88.0, 88.0), (150.0, 250.0, 88.0, 88.0)]) == (2, frozenset({0, 1}))
    assert beam_run([]) == (0, None)


def test_beam_must_cover_the_stem_x_with_half_a_unit_of_slack():
    assert beam_run([(212.5, 300.0, 88.0, 88.0)])[0] == 1       # the stem is exactly 0.5 left of the beam
    assert beam_run([(213.5, 300.0, 88.0, 88.0)])[0] == 0
    assert beam_run([(100.0, 211.5, 88.0, 88.0)])[0] == 1       # exactly 0.5 right of it
    assert beam_run([(100.0, 210.5, 88.0, 88.0)])[0] == 0


def test_beam_height_at_the_stem_is_interpolated():
    assert beam_run([(200.0, 300.0, 80.0, 90.0)])[0] == 1       # 81.2 at the stem, 6.8 from the stem end
    assert beam_run([(200.0, 300.0, 80.0, 90.0)], stem=(212.0, 92.0, 120.0))[0] == 0   # 10.8 away
    assert beam_run([(211.9, 211.9, 80.0, 82.0)], stem=(212.0, 85.0, 120.0))[0] == 0   # a zero-width beam is not a slope
    assert beam_run([(100.0, 300.0, 150.0, 150.0)])[0] == 0
    assert beam_run([(100.0, 300.0, 95.0, 95.0)])[0] == 0       # exactly 7 away
    assert beam_run([(100.0, 300.0, 95.5, 95.5)])[0] == 0
    assert beam_run([(100.0, 300.0, 94.9, 94.9)])[0] == 1


def test_beam_must_lie_within_5_staff_spaces_of_the_staff():
    assert beam_run([(100.0, 300.0, 45.0, 45.0)], stem=(212.0, 47.0, 70.0), hy=70.0)[0] == 0      # above top - 5 * sp = 50
    assert beam_run([(100.0, 300.0, 50.0, 50.0)], stem=(212.0, 52.0, 75.0), hy=75.0)[0] == 0      # exactly on it
    assert beam_run([(100.0, 300.0, 51.0, 51.0)], stem=(212.0, 52.0, 75.0), hy=75.0)[0] == 1

    def down(yy, y0, y1, hy):
        glyphs = [head(200.0, hy)]
        _, info, _ = run2(glyphs, lines=[(200.2, y0, y1, 0.3)], quads=[(100.0, 300.0, yy, yy)])
        return info['evs'][0].beams
    assert down(190.0, 170.0, 188.0, 170.0) == 0                 # exactly bottom + 5 * sp
    assert down(189.0, 170.0, 188.0, 170.0) == 1
    assert down(150.0, 130.0, 150.0, 130.0) == 1                 # far below the staff bottom, within 5 * sp
    assert down(195.0, 175.0, 193.0, 175.0) == 0


# ------------------------------------------------------------------------------------------ fermatas

def test_fermata_goes_to_the_nearest_event_within_10():
    def flags(fx, ch='fermata', extra_heads=(200.0, 230.0)):
        glyphs = [head(x, 120.0) for x in extra_heads] + [g('music', ch, fx, 80.0)]
        return [e.fermata for e in evs2(glyphs)]
    assert flags(205.0) == [True, False]
    assert flags(228.0) == [False, True]
    assert flags(209.9) == [True, False]
    assert flags(210.0) == [False, False]                        # exactly 10 away
    assert flags(210.5) == [False, False]
    assert flags(205.0, ch='?') == [False, False]
    assert flags(205.0, extra_heads=()) == []
    assert evs2([g('music', 'fermata', 100.0, 80.0)]) == []


# ------------------------------------------------------------------------------------------ repeat signs

def pair(x, y1, y2, kind='music', ch='™'):
    return [g(kind, ch, x, y1), g(kind, ch, x, y2)]


def bars_of(glyphs, **kw):
    ms, _, _ = run2(glyphs, bars=((300.0, 1.0), (450.0, 1.0)), **kw)
    return [(m.left_bar, m.right_bar) for m in ms]


def test_repeat_signs_next_to_bar_lines():
    assert bars_of(pair(295.0, 115.0, 125.0)) == [(None, 'end-repeat'), (None, None)]
    assert bars_of(pair(295.0, 115.0, 125.0, kind='text', ch='.')) == [(None, 'end-repeat'), (None, None)]
    assert bars_of(pair(305.0, 115.0, 125.0)) == [(None, None), ('start-repeat', None)]
    assert bars_of(pair(445.0, 115.0, 125.0)) == [(None, None), (None, 'end-repeat')]
    assert bars_of(pair(455.0, 115.0, 125.0)) == [(None, None), (None, None)]            # after the last bar: nothing to start
    assert bars_of(pair(295.0, 115.0, 125.0, kind='text', ch='a')) == [(None, None), (None, None)]
    plain = [(None, None), (None, None)]
    assert bars_of(pair(299.5, 115.0, 125.0)) == [(None, 'end-repeat'), (None, None)]
    assert bars_of(pair(300.5, 115.0, 125.0)) == [(None, None), ('start-repeat', None)]
    assert bars_of(pair(300.0, 115.0, 125.0)) == plain
    assert bars_of(pair(291.0, 115.0, 125.0)) == plain                                   # 9 before the bar
    assert bars_of(pair(290.5, 115.0, 125.0)) == plain
    assert bars_of(pair(309.0, 115.0, 125.0)) == plain
    assert bars_of(pair(309.5, 115.0, 125.0)) == plain
    assert bars_of(pair(298.0, 115.0, 125.0)) == [(None, 'end-repeat'), (None, None)]


def test_repeat_dots_must_be_a_pair_at_the_right_height():
    plain = [(None, None), (None, None)]
    end = [(None, 'end-repeat'), (None, None)]
    assert bars_of([g('music', '™', 295.0, 115.0)]) == plain                              # one dot alone
    assert bars_of([g('music', '™', 295.0, 115.0), g('music', '™', 290.0, 125.0)]) == plain   # not at one x
    assert bars_of([g('music', '™', 295.0, 115.0), g('music', '™', 150.0, 115.0)]) == plain
    assert bars_of(pair(295.0, 115.0, 129.0)) == plain                                   # 4 off the space distance
    assert bars_of(pair(295.0, 115.0, 125.5)) == end
    assert bars_of(pair(295.0, 115.0, 135.0)) == plain
    assert bars_of(pair(295.0, 115.0, 105.0)) == end                                     # only the upper dot is at a place
    assert bars_of(pair(295.0, 125.0, 135.0)) == end                                     # only the upper dot is at the lower place
    assert bars_of(pair(295.0, 118.0, 128.0)) == plain                                   # exactly 0.3 * sp off the place
    assert bars_of(pair(295.0, 115.5, 125.5)) == end
    assert bars_of(pair(295.0, 120.0, 130.0)) == plain
    assert bars_of(pair(295.0, 85.0, 95.0)) == plain
    assert bars_of(pair(295.0, 105.0, 95.0)) == plain
    assert bars_of(pair(295.0, 145.0, 155.0)) == plain
    # the dots of a repeat sign are no augmentation dots, the others are: the head at 135 gets the dot at 135 only
    glyphs = pair(295.0, 125.0, 135.0) + [head(280.0, 135.0)]
    ms, info, _ = run2(glyphs, bars=((300.0, 1.0), (450.0, 1.0)))
    assert info['evs'][0].dots == 1
    assert ms[0].right_bar == 'end-repeat'


def test_repeat_dots_x_tolerance_exactly_0_3():
    band = (100.0, 140.0, -50.0, 500.0)
    glyphs_end = [g('music', '™', 0.0, 115.0), g('music', '™', 0.2, 125.0)]
    glyphs_no = [g('music', '™', 0.0, 115.0), g('music', '™', 0.3, 125.0)]
    assert run2(glyphs_end, band=band, bars=((5.0, 1.0), (450.0, 1.0)))[0][0].right_bar == 'end-repeat'
    assert run2(glyphs_no, band=band, bars=((5.0, 1.0), (450.0, 1.0)))[0][0].right_bar is None


def test_repeat_left_bar_goes_to_the_next_measure_only():
    ms, _, _ = run2(pair(305.0, 115.0, 125.0), bars=((300.0, 1.0), (450.0, 1.0), (600.0, 1.0)))
    assert [m.left_bar for m in ms] == [None, 'start-repeat', None]


# ------------------------------------------------------------------------------------------ augmentation dots

def dots_of(heads, dots, **kw):
    glyphs = [head(x, y) for x, y in heads] + [g('text', '.', x, y) for x, y in dots]
    return [e.dots for e in evs2(glyphs, **kw)]


def test_dot_belongs_to_the_head_that_ends_closest_on_its_left():
    assert dots_of([(195.0, 120.0), (200.0, 120.0)], [(215.0, 120.0)]) == [0, 1]
    assert dots_of([(200.0, 116.0), (200.0, 124.0)], [(215.0, 120.0)]) == [1, 0]        # a tie: the first
    assert dots_of([(200.0, 120.0)], [(215.0, 127.0)]) == [1]
    assert dots_of([(200.0, 120.0)], [(212.5, 120.0)]) == [1]
    assert dots_of([(200.0, 120.0)], [(212.0, 120.0)]) == [0]                          # on the right edge: not after it
    assert dots_of([(200.0, 120.0)], [(220.5, 120.0)]) == [1]
    assert dots_of([(200.0, 120.0)], [(221.0, 120.0)]) == [0]                          # 9 away
    assert dots_of([(200.0, 120.0)], [(221.5, 120.0)]) == [0]
    for dy in (8.0, 9.0):
        assert dots_of([(200.0, 120.0)], [(215.0, 120.0 + dy)]) == [0]


def test_second_dot_follows_the_first():
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (222.5, 120.0)]) == [2]
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (222.5, 120.0), (400.0, 120.0)]) == [2]     # a stray dot
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (222.5, 120.0), (222.5, 120.0)]) == [2]    # not a third
    assert dots_of([(200.0, 120.0)], [(220.9, 120.0), (221.4, 120.0)]) == [2]
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (223.0, 120.0)]) == [1]                    # exactly 5 after
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (223.5, 120.0)]) == [1]
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (222.5, 120.5)]) == [1]                    # exactly 0.5 off
    assert dots_of([(200.0, 120.0)], [(218.0, 120.0), (222.5, 121.0)]) == [1]
    assert dots_of([(200.0, 120.0)], [(400.0, 120.0)]) == [0]
    assert dots_of([(200.0, 120.0)], []) == [0]


def test_dot_window_in_y():
    def near_top(y):
        return dots_of([(200.0, y)], [(215.0, y)])
    assert near_top(100.0) == [1]
    assert near_top(97.5) == [1]
    assert near_top(97.0) == [0]
    assert near_top(96.5) == [0]
    assert near_top(140.0) == [1]
    assert near_top(143.5) == [1]
    assert near_top(144.0) == [0]
    assert near_top(144.5) == [0]
    assert dots_of([(200.0, 120.0)], [(215.0, 120.0)], paths=[]) == [1]


# ------------------------------------------------------------------------------------------ volta brackets and info

def test_volta_bracket_window_and_info_keys():
    def hb(x0, x1, y):
        return run2([], paths=[hpath(x0, x1, y)])[1]['hbars']
    assert hb(200.0, 230.0, 70.0) == [(200.0, 230.0, 70.0)]
    assert hb(200.0, 230.0, 94.5) == [(200.0, 230.0, 94.5)]
    assert hb(200.0, 230.0, 65.5) == [(200.0, 230.0, 65.5)]
    for y in (50.0, 65.0, 95.0, 100.0, 120.0):
        assert hb(200.0, 230.0, y) == [], y
    assert hb(200.0, 205.0, 70.0) == []
    assert hb(200.0, 215.0, 70.0) == []
    assert hb(200.0, 215.5, 70.0) == [(200.0, 215.5, 70.0)]
    assert hb(200.0, 250.0, 70.0) == [(200.0, 250.0, 70.0)]
    ms, info, _ = run2(G(*KEY1))
    assert info['ks_end'] == 75.0
    assert info['bars'] == [(300.0, 300.0, False)]
    assert info['sp'] == 10.0
