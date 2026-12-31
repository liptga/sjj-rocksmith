"""Mutation-step 208 (part 3): second pass over find_systems / parse_keysig / parse_system / seq with hand-made
glyphs and lines (no PDF). Geometry as in test_mutation_sjj_extract_parse_system.py: size 20 -> sp 5, treble staff
85..105 (clef y 100), bass staff 155..175 (clef y 160), x0 35, x1 400, system band 15..220."""
import math
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X

L = X.Line
HC = 100 + 5.75 * 20 / 17      # stem x of a head at x 100 whose stem is on its left side ('L', stem up)
CAESURA = ''


def G(ch, x, y, font='M'):
    return X.Glyph(ch, x, y, 20, font)


def bar(x, w=1.0, y0=85.5, y1=174.5):
    return L(x, y0, x, y1, w)


def stem(x, y0, y1, w=0.4):
    return L(x, y0, x, y1, w)


def scene(glyphs=(), vlines=(), beams=(), tuplets=(), cx=50):
    page = SimpleNamespace(pno=3, glyphs=list(glyphs), vlines=list(vlines), hlines=[], beams=list(beams),
                           tuplet_nums=list(tuplets))
    t, b = X.Staff(G('&', cx, 100), 0), X.Staff(G('?', cx, 160), 1)
    t.x1 = b.x1 = 400
    return page, X.System(page, t, b, 7)


def run(glyphs=(), vlines=(), beams=(), tuplets=(), bars=(bar(399),), cx=50):
    page, s = scene(glyphs, list(vlines) + list(bars), beams, tuplets, cx)
    log = []
    ms, info = X.parse_system(s, log)
    return page, s, ms, info, log


def events(ms):
    return sorted((e for m in ms for e in m.events), key=lambda e: (e.x, e.staff))


def exact(base, d):
    """A float y near base + d with y - base == d exactly (None if there is none)."""
    y = base + d
    for _ in range(200):
        if y - base == d:
            return y
        y = math.nextafter(y, math.inf)
    y = base + d
    for _ in range(200):
        y = math.nextafter(y, -math.inf)
        if y - base == d:
            return y
    return None


TREBLE = X.Staff(G('&', 50, 100), 0)
BASS = X.Staff(G('?', 50, 160), 1)


def acc(st, ch, x, dia):
    return G(ch, x, st.yref - (dia - st.refnum) * st.sp / 2)


# ------------------------------------------------------------------ find_systems

def page_of(glyphs, hlines=()):
    return SimpleNamespace(glyphs=list(glyphs), hlines=list(hlines))


def test_find_systems_pairing_and_bands():
    # an extra music-font glyph between the clefs ('X' is not a clef) and a stray bass clef before a pair
    assert X.find_systems(page_of([G('&', 50, 100), G('X', 50, 130), G('?', 50, 160)]), 1)[0].id == 1
    ss = X.find_systems(page_of([G('?', 50, 50), G('&', 50, 100), G('?', 50, 160)]), 4)
    assert [s.id for s in ss] == [4]
    # three systems: each band ends in the middle of the gap to the NEXT system (not to the previous / last)
    ss = X.find_systems(page_of([G('&', 50, 100), G('?', 50, 160), G('&', 50, 200), G('?', 50, 260),
                                 G('&', 50, 400), G('?', 50, 460)]), 1)
    assert [(s.top, s.bottom) for s in ss] == [(15, 180), (180, 320), (330, 520)]  # last: its own band
    # staff extents from long hlines at the staff top (distance < 0.6, longer than 60)
    page = page_of([G('&', 50, 100), G('?', 50, 160)])
    page.hlines = [L(40, 85.5, 300, 85.5, 0.5)]
    st = X.find_systems(page, 1)[0].st[0]
    assert (st.x0, st.x1) == (40, 300)


def test_find_systems_hline_exactly_0_6_from_the_staff_top_is_not_a_staff_line():
    page = page_of([G('&', 50, 15), G('?', 50, 75)])            # treble top is exactly 0.0
    page.hlines = [L(40, 0.6, 300, 0.6, 0.5)]
    assert X.find_systems(page, 1)[0].st[0].x1 == 999
    page.hlines = [L(40, 0.59, 300, 0.59, 0.5)]
    assert X.find_systems(page, 1)[0].st[0].x1 == 300


# ------------------------------------------------------------------ parse_keysig

def test_keysig_start_limit_naturals_and_used_list():
    f = X.KS_T_FLAT
    a = acc(TREBLE, 'b', 10.0, f[0])
    assert X.parse_keysig(TREBLE, [a], 10.5)[0] == -1          # x == start_x - 0.5 is still taken
    # bass clef: cancelling naturals sit at flat positions - 14; second natural at the next position
    n1, n2 = acc(BASS, 'n', 70, f[0] - 14), acc(BASS, 'n', 74, f[1] - 14)
    fifths, used, end = X.parse_keysig(BASS, [n1, n2], 67)
    assert fifths == 0
    assert used == [n1, n2]
    assert end == 78
    assert X.parse_keysig(BASS, [acc(BASS, 'n', 70, f[0] + 14)], 67)[1] == []
    # a second natural not at the next flat position ends the run (even if it is a sharp position)
    t1, t2 = acc(TREBLE, 'n', 70, f[0]), acc(TREBLE, 'n', 74, X.KS_T_SHARP[0])
    assert X.parse_keysig(TREBLE, [t1, t2], 67)[1] == [t1]
    # after two matching naturals the third must still be the third flat position (not any key signature position)
    n1, n2, n3 = (acc(TREBLE, 'n', 70, f[0]), acc(TREBLE, 'n', 74, f[1]), acc(TREBLE, 'n', 78, X.KS_T_SHARP[0]))
    assert X.parse_keysig(TREBLE, [n1, n2, n3], 67)[1] == [n1, n2]


def test_time_signature_only_one_row_is_none():
    assert X.parse_timesig(TREBLE, [G('3', 90, 90)]) is None
    assert X.parse_timesig(TREBLE, [G('4', 90, 100)]) is None


# ------------------------------------------------------------------ barlines

def rel(ms):
    return [(m.x0, m.x1, m.left_bar, m.right_bar) for m in ms]


def test_barline_candidate_exact_limits():
    top, bottom = TREBLE.top, TREBLE.bottom
    cases = [
        (L(150, -100, 150, 130, 1.0), True),                       # middle exactly at the system top (15)
        (L(150, 85.0, 150, 355.0, 1.0), False),                    # middle exactly at the system bottom (220)
        (L(150, top + 0.8, 150, 105.0, 1.0), True),                # y0 == top + 0.8
        (L(150, 85.0, 150, bottom - 0.8, 1.0), True),              # y1 == bottom - 0.8
        (L(36.5, 85.5, 36.5, 174.5, 1.0), False),                  # x0 == staff x0 + 1.5
    ]
    for line, ok in cases:
        ms = run(vlines=[line], bars=[])[2]
        assert (len(ms) == 2) is ok, line


def test_barline_group_types_and_dot_windows():
    # widths: 1.5 is thin, 2.0 is thick
    assert [m.right_bar for m in run(vlines=[bar(100, 1.5)], bars=[])[2]][0] == 'regular'
    assert [m.right_bar for m in run(vlines=[bar(100, 1.5), bar(103)], bars=[])[2]][0] == 'double'
    assert [m.right_bar for m in run(vlines=[bar(100, 2.0)], bars=[])[2]][0] == 'final'
    assert [m.right_bar for m in run(vlines=[bar(100, 2.0), bar(103)], bars=[])[2]][0] == 'heavy-light'
    # thin line at the same x as the thick one: not heavy-light
    assert [m.right_bar for m in run(vlines=[bar(100, 3.0), bar(100.0)], bars=[])[2]][0] == 'final'
    # thin lines are told apart after rounding to 0.1
    assert run(vlines=[bar(100), bar(100.4)], bars=[])[2][0].right_bar == 'double'
    assert run(vlines=[bar(100), bar(100.04)], bars=[])[2][0].right_bar == 'regular'
    # a staff-symbol glyph of the S font that is not a repeat dot is not a dot
    ms = run([G('∏', 245, 90, 'S')], [bar(250, 3.0)], bars=[])[2]
    assert ms[0].right_bar == 'final'
    ms = run([G('™', 245, 90, 'M')], [bar(250, 3.0)], bars=[])[2]       # wrong font
    assert ms[0].right_bar == 'final'


def dot_result(x, y, side):
    ms = run([G('™', x, y, 'S')], [bar(250, 3.0)], bars=[])[2]
    return ms[0].right_bar, ms[1].left_bar


def test_repeat_dot_windows():
    end = ('end-repeat', 'none')
    for x, y, ok in [(243.6, 95, True), (243.5, 95, False), (244.4, 95, True), (250 - 6.5, 95, False),
                     (250 - 6.4, 95, True), (250 - 7.0, 95, False), (250 - 0.5, 95, False), (250 - 0.2, 95, False),
                     (250 - 1.0, 95, True), (248.0, 85.0, False), (248.0, 105.0, False), (248.0, 85.1, True),
                     (248.0, 104.9, True)]:
        assert (dot_result(x, y, 'L') == end) is ok, (x, y)
    start = ('regular', 'start-repeat')
    for x, y, ok in [(251.0, 95, True), (250.2, 95, False), (250.5, 95, False), (256.5, 95, False), (256.4, 95, True),
                     (257.0, 95, False), (251.0, 85.0, False), (251.0, 105.0, False), (251.0, 85.1, True),
                     (251.0, 104.9, True)]:
        assert (dot_result(x, y, 'R') == start) is ok, (x, y)


def test_measure_edges_use_the_treble_staff_and_edge_limit():
    page, s = scene([], [], [], [])
    s.st[1].x0, s.st[1].x1 = 40, 390
    ms, _ = X.parse_system(s, [])
    assert [(m.x0, m.x1) for m in ms] == [(35, 400)]
    page, s = scene([], [bar(396.0)], [], [])
    s.st[1].x0, s.st[1].x1 = 40, 390
    ms, _ = X.parse_system(s, [])
    assert [(m.x0, m.x1) for m in ms] == [(35, 396.0)]        # exactly 4 before the end: no extra measure


def test_used_dots_do_not_stop_the_glyph_loop_and_measure_edges():
    dots = [G('™', 251, 90, 'S'), G('™', 251, 100, 'S')]
    gl = dots + [G('w', 34.5, 90), G('w', 150.5, 90), G('w', 20, 90), G('w', 60, 90)]
    page, s, ms, info, log = run(gl, [bar(150), bar(250, 3.0)], bars=[])
    assert [[e.x for e in m.events] for m in ms] == [[34.5, 60], [150.5], []]
    assert ms[2].left_bar == 'start-repeat'
    assert log == ['p3 sys7: event outside measures at x=20.0']
    # x == x1 + 0.5 belongs to the next measure (checked above: 150.5), x1 + 0.4 to this one
    page, s, ms, info, log = run([G('w', 150.4, 90)], [bar(150)], bars=[])
    assert [[e.x for e in m.events] for m in ms] == [[150.4], []]


# ------------------------------------------------------------------ key signatures at the start / after barlines

def flats_both(x0, n, ch='b', first=None):
    tab = {'b': X.KS_T_FLAT, '#': X.KS_T_SHARP}[ch]
    out = []
    for i in range(n):
        out.append(acc(TREBLE, ch, x0 + 4 * i, tab[i]))
        out.append(acc(BASS, ch, x0 + 4 * i, tab[i] - 14))
    return out


def test_key_change_after_a_barline_flats_sharps_and_naturals():
    for gl, want in [(flats_both(205, 2), -2), (flats_both(205, 2, '#'), 2)]:
        page, s, ms, info, log = run(gl, bars=[bar(200)])
        assert info['key'] == {(0, 0): 0, (1, 0): 0, (0, 1): want, (1, 1): want}
    nat = [acc(TREBLE, 'n', 205, X.KS_T_FLAT[0]), acc(BASS, 'n', 205, X.KS_T_FLAT[0] - 14)]
    page, s, ms, info, log = run(nat, bars=[bar(200)])
    assert info['key'][(0, 1)] == 0
    assert info['key'][(1, 1)] == 0
    assert all(g.used for g in nat)


def test_accidentals_just_before_the_barline_are_no_key_change():
    gl = flats_both(199.0, 1)
    page, s, ms, info, log = run(gl, bars=[bar(200)])
    assert (0, 1) not in info['key']
    assert (1, 1) not in info['key']


def key_change_with_head(kind, dx, dy, n_acc=1):
    gl = flats_both(205, n_acc)
    ax = 205 + 4 * (n_acc - 1)
    for st, off in ((TREBLE, 0), (BASS, -14)):
        a = [g for g in gl if abs(g.y - (st.yref - (X.KS_T_FLAT[n_acc - 1] + off - st.refnum) * st.sp / 2)) < 0.01][0]
        gl.append(G(kind, ax + dx, a.y + dy))
    info = run(gl, bars=[bar(200)])[3]
    return (0, 1) in info['key']


def test_key_change_not_when_a_notehead_follows_the_accidental():
    for kind in 'œ˙w':
        assert key_change_with_head(kind, 5, 0) is False, kind       # dx 5 (292: sum of x not difference)
    assert key_change_with_head('˙', 0, 0) is True                    # dx == 0 is not "after" the accidental
    assert key_change_with_head('˙', 0.5, 0) is False
    assert key_change_with_head('˙', 13.9, 0) is False
    assert key_change_with_head('˙', 14.0, 0) is True
    assert key_change_with_head('˙', 14.5, 0) is True
    assert key_change_with_head('˙', 5, 1.4) is False
    assert key_change_with_head('˙', 5, 1.5) is True                  # |dy| == 0.3 sp is not "same height"
    assert key_change_with_head('˙', 5, 3.0) is True
    # two accidentals in a row are a key signature even with a notehead behind them (>= 2, not > 2 / == 2)
    assert key_change_with_head('˙', 5, 0, n_acc=2) is True
    assert key_change_with_head('˙', 5, 0, n_acc=3) is True


def test_start_key_signature_with_naturals_and_shortening():
    f = X.KS_T_FLAT
    # naturals only on both staves: key 0, both glyphs consumed
    gl = [acc(TREBLE, 'n', 70, f[0]), acc(BASS, 'n', 70, f[0] - 14)]
    page, s, ms, info, log = run(gl)
    assert info['key'][(0, 0)] == 0
    assert info['key'][(1, 0)] == 0
    assert all(g.used for g in gl)
    assert log == []
    # treble reads 2 naturals, bass 1: treble is cut to 1 and a key of 0 stays "-1" (flat count rule)
    gl = [acc(TREBLE, 'n', 70, f[0]), acc(TREBLE, 'n', 74, f[1]), acc(BASS, 'n', 70, f[0] - 14)]
    assert run(gl)[3]['key'][(0, 0)] == -1
    # treble [natural, sharp] (key +1, 2 glyphs), bass [natural]: cut to one glyph, key +1
    gl = [acc(TREBLE, 'n', 70, f[0]), acc(TREBLE, '#', 74, X.KS_T_SHARP[0]), acc(BASS, 'n', 70, f[0] - 14)]
    assert run(gl)[3]['key'][(0, 0)] == 1


# ------------------------------------------------------------------ time signatures and stray glyphs

def test_time_signature_clusters_and_unknown_glyphs():
    x = G('X', 60, 70)
    dig = [G('3', 146.5, 90), G('4', 151, 100)]           # one cluster across the barline at 150: first digit's measure
    page, s_, ms, info, log = run([x] + dig, [bar(150)], bars=[])
    assert x.used is False
    assert info['ts'] == {(0, 0): (3, 4)}
    # digits 7 apart (or more) are two clusters, 6.9 apart one
    for dx, want in [(6.9, (3, 4)), (7.0, None), (7.5, None)]:
        page, s, ms, info, log = run([G('3', 200, 90), G('4', 200 + dx, 100)], bars=[bar(150)])
        assert info['ts'].get((0, 1)) == want, dx
        assert list(info['ts'].values()) == ([want] if want else []), dx
    # a cluster outside every measure is ignored (no crash, nothing recorded)
    page, s, ms, info, log = run([G('3', 20, 90), G('4', 22, 100)])
    assert info['ts'] == {}
    # the first digit decides the measure
    page, s, ms, info, log = run([G('3', 146, 90), G('4', 151, 100)], [bar(150)], bars=[])
    assert list(info['ts']) == [(0, 0)]


def test_cut_and_common_time_in_a_system():
    page, s, ms, info, log = run([G('C', 90, 90), G('c', 250, 90)], bars=[bar(200)])
    assert info['ts'] == {(0, 0): (2, 2), (0, 1): (4, 4)}


# ------------------------------------------------------------------ stems

def head_with_stem(sx, y0, y1, hx=100, hy=90, kind='œ', hs=None):
    gl = [G(kind, hx, hy)] + (hs or [])
    return run(gl, [stem(sx, y0, y1)])


def test_stem_search_window_edges():
    # stems at / just outside the staff's x range
    h = 35 - 5.75 * 20 / 17
    for sx, hx, ok in [(35, 35 - 5.75 * 20 / 17 + 0.0, False), (36, 36 - 5.75 * 20 / 17, True),
                       (399, 399 - 5.75 * 20 / 17, True), (402.0, 402.0 - 5.75 * 20 / 17, False),
                       (401.9, 401.9 - 5.75 * 20 / 17, True), (402.5, 402.5 - 5.75 * 20 / 17, False)]:
        page, s, ms, info, log = run([G('œ', hx, 90)], [stem(sx, 60, 90)], bars=[bar(450)])
        stemless = any('stemless' in t for t in log)
        assert stemless is (not ok), sx
    # stem middle exactly at the system top / bottom
    page, s, ms, info, log = run([G('œ', 100, 80)], [stem(HC, -50, 80)])
    assert events(ms)[0].stem is not None
    page, s, ms, info, log = run([G('œ', 100, 175)], [stem(100.1, 175, 265)])
    assert events(ms)[0].stem is None
    # bass-staff stems are found (their middle belongs to the bass staff)
    page, s, ms, info, log = run([G('œ', 100, 165)], [stem(HC, 135, 165)])
    e = events(ms)[0]
    assert e.staff == 1
    assert e.stem is not None
    # stem length: exactly 0.9 sp is too short, 1 sp is enough
    assert events(head_with_stem(HC, 85.5, 90)[2])[0].stem is None
    assert events(head_with_stem(HC, 85.0, 90)[2])[0].stem is not None


def test_stem_neighbours_further_than_0_15_are_separate_stems():
    gl = [G('œ', 100, 90), G('œ', 100.5, 120)]
    page, s, ms, info, log = run(gl, [stem(HC, 60, 90), stem(HC + 0.5, 90.2, 120)])
    assert len(events(ms)) == 2
    a, b = exact(100.0, 0.15), None
    if a is not None:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(100.0 + HC - 100, 60, 90), stem(a + HC - 100, 40, 60)])
        assert len(events(ms)) >= 1


def test_stem_vertical_window_exact_edges():
    # head 90; stem starting 3.75 below... y0 - 3.75 == head y (R side)
    e = events(run([G('œ', 100, 90)], [stem(100.1, 93.75, 150)])[2])[0]
    assert e.stem is not None
    e = events(run([G('œ', 100, 90)], [stem(HC, 40, 86.25)])[2])[0]
    assert e.stem is not None


def test_stem_x_tolerance_exact_and_right_side():
    hc = HC
    sx = exact(hc, 1.0)
    assert sx is not None
    assert events(run([G('œ', 100, 90)], [stem(sx, 60, 90)])[2])[0].stem is None     # |dx| == 1.0 is too far
    hr = 100 + 0.1
    sr = exact(hr, 1.0)
    assert sr is not None
    assert events(run([G('œ', 100, 90)], [stem(sr, 90, 120)])[2])[0].stem is None
    assert events(run([G('œ', 100, 90)], [stem(100.1 + 0.95, 90, 120)])[2])[0].stem is not None
    assert events(run([G('œ', 100, 90)], [stem(100.1 - 0.95, 90, 120)])[2])[0].stem is not None
    assert events(run([G('œ', 100, 90)], [stem(100.1 + 1.05, 90, 120)])[2])[0].stem is None


def two_stems(a, b):
    """a = (dx from HC, y0, y1) is the left-side ('L') stem, b = (dx from 100.1, y0, y1) the right-side one for
    a quarter head at (100, 90) with a flat in front of it. Returns (events, winner 'A'/'B'/None, log)."""
    xa, xb = HC + a[0], 100.1 + b[0]
    gl = [G('œ', 100, 90), G('b', 90, 90)]
    page, s, ms, info, log = run(gl, [stem(xa, a[1], a[2]), stem(xb, b[1], b[2])])
    evs = events(ms)
    win = [('A' if e.stem.x0 == xa else 'B') for e in evs if any(h.acc == -1 for h in e.heads)]
    return evs, (win[0] if win else None), log


def test_stem_choice_between_two_stems_of_one_head():
    cases = [
        ((0.0, 60, 94), (0.5, 90, 120), 'B', 1),        # S1: A ends exactly 4.0 from the head: not "at the head"
        ((0.5, 60, 90), (0.0, 94, 120), 'A', 1),        # S2: B starts exactly 4.0 away
        ((0.5, 60, 91), (0.0, 70, 110), 'A', 1),        # S3: A ends 1 from the head -> normal
        ((0.0, 60, 96), (0.5, 90, 120), 'B', 1),        # S4: A ends 6 away (1.8 sp would be 9)
        ((0.0, 60, 110), (0.5, 91, 120), 'B', 1),       # S5: B starts 1 from the head -> normal
        ((0.5, 60, 110), (0.0, 96, 120), 'A', 1),       # S6: B starts 6 away: not normal, A passes through
        ((0.5, 60, 110), (0.0, 60, 90), 'A', 1),        # S8: R stem that ENDS at the head is not normal
        ((0.0, 90, 120), (0.5, 60, 110), 'B', 1),       # S9: L stem that STARTS at the head is not normal
        ((0.0, 89.9, 120), (0.5, 80, 100), 'B', 1),     # S11: head 0.1 below y0: not inside
        ((0.5, 88.8, 120), (0.0, 95, 120), 'A', 1),     # S12: inside by more than 0.3 (but less than 1.3)
        ((0.5, 60, 110), (0.0, 95, 120), 'A', 1),       # S10: inside beats outside
        ((0.5, 60, 110), (0.0, 60, 89.9), 'A', 1),      # R stem ending 0.1 above the head: head not inside
        ((0.5, 60, 110), (0.0, 60, 90.8), 'B', 1),      # R stem ending 0.8 below the head: inside
    ]
    for a, b, want, _ in cases:
        evs, win, log = two_stems(a, b)
        assert win == want, (a, b)
    # equal class: the nearer stem wins (0.5 vs 0.1), then the left one
    evs, win, log = two_stems((0.5, 60, 90), (0.1, 90, 120))
    assert win == 'B'
    evs, win, log = two_stems((0.05, 60, 90), (0.05, 90, 120))
    assert win == 'A'


def test_stem_without_a_head_gets_a_copy_of_the_head_at_its_end():
    # winner B (left, normal); A (right, normal end) gets a copy -> two events with one head each
    evs, win, log = two_stems((0.5, 60, 91), (0.0, 90, 120))
    assert len(evs) == 2
    assert all(len(e.heads) == 1 for e in evs)
    assert win == 'B'
    for e in evs:
        h = e.heads[0]
        assert (h.kind, h.dia, h.x, h.y) == ('q', 36, 100, 90)
        assert h.g.ch == 'œ'
    # same with the R stem as the loser
    evs, win, log = two_stems((0.0, 60, 90), (0.5, 91, 120))
    assert len(evs) == 2
    assert all(len(e.heads) == 1 for e in evs)
    assert win == 'A'
    # a loser that ends exactly 4.0 away gets no copy (L side and R side)
    assert len(two_stems((0.0, 60, 94), (0.5, 90, 120))[0]) == 1
    assert len(two_stems((0.5, 60, 90), (0.0, 94, 120))[0]) == 1
    # a loser that ends 5 away gets no copy either
    assert len(two_stems((0.5, 60, 95), (0.0, 90, 120))[0]) == 1


def twin_heads(ax, ay, bx, by):
    """Two unison heads (A first in the glyph list), an up stem and a down stem; returns the head of the up event."""
    gl = [G('œ', ax, ay), G('œ', bx, by)]
    up_x, dn_x = (ax + bx) / 2 + 5.75 * 20 / 17, (ax + bx) / 2 + 0.1 + 0.05
    yy = (ay + by) / 2
    page, s, ms, info, log = run(gl, [stem(up_x, 60, yy), stem(dn_x, yy, 120)])
    evs = events(ms)
    assert len(evs) == 2
    up = [e for e in evs if e.up][0]
    return up.heads[0]


def test_unison_twin_heads_are_taken_in_rounded_xy_order():
    h = twin_heads(100.06, 90, 100.04, 90)
    assert h.x == 100.04
    h = twin_heads(100.006, 90, 100.004, 90)
    assert h.x == 100.006
    h = twin_heads(100, 90.06, 100, 90.04)
    assert h.y == 90.04
    h = twin_heads(100, 90.006, 100, 90.004)
    assert h.y == 90.006


def test_close_heads_on_one_stem_are_a_chord_not_unison_twins():
    # x apart 0.8 / y apart 0.8: not twins (limit 0.4) -> both on the same stem
    for gl in ([G('œ', 100, 90), G('œ', 100.8, 90)], [G('œ', 100, 90), G('œ', 100, 90.8)]):
        page, s, ms, info, log = run(gl, [stem(HC + 0.4, 60, 91)])
        evs = events(ms)
        assert len(evs) == 1
        assert len(evs[0].heads) == 2
    # exactly 0.4 apart in x: still not twins
    x2 = exact(100.0, 0.4)
    if x2 is not None:
        page, s, ms, info, log = run([G('œ', 100, 90), G('œ', x2, 90)], [stem(HC + 0.2, 60, 91)])
        assert len(events(ms)) == 1


def test_stemmed_chord_anchor_and_up_flag():
    # stem down, displaced head on the left: the anchor is the right-hand (normal side) head
    gl = [G('œ', 100, 90), G('œ', 100.1 - 5.75 * 20 / 17, 85)]
    e = events(run(gl, [stem(100.1, 85, 115)])[2])[0]
    assert e.up is False
    assert e.x == 100
    # stem up, displaced head on the right: the left-hand head
    gl = [G('œ', 100, 95), G('œ', HC - 0.1, 90)]
    e = events(run(gl, [stem(HC, 60, 95)])[2])[0]
    assert e.up is True
    assert e.x == 100


def test_stem_direction_from_stem_extent():
    ups = [((82, 94), True), ((82, 96), True), ((84.5, 95.5), True), ((84, 95.5), True), ((85, 95), True),
           ((87, 92), True), ((86, 98), False), ((87.5, 93), False), ((84.5, 96), False)]
    for (y0, y1), up in ups:
        e = events(run([G('œ', 100, 90)], [stem(100.1, y0, y1)])[2])[0]
        assert e.up is up, (y0, y1)


# ------------------------------------------------------------------ orphans, flags, beams

def test_stemless_groups_and_half_value():
    gl = [G('˙', 100, 90), G('˙', 107, 95), G('˙', 200, 90)]
    page, s, ms, info, log = run(gl)
    evs = events(ms)
    assert [(e.x, len(e.heads), e.base) for e in evs] == [(100, 2, Fr(2)), (200, 1, Fr(2))]
    assert len(log) == 2


def test_down_flag_beam_and_flag_ties():
    # eighth flag (down) at the stem's bottom end
    c = 4 * 20 / 17
    page, s, ms, info, log = run([G('œ', 100, 90), G('J', 100.1, 120 - c)], [stem(100.1, 90, 120)])
    assert events(ms)[0].base == Fr(1, 2)
    assert log == []
    # flag exactly 1.5 sideways of the stem is still attached
    page, s, ms, info, log = run([G('œ', 100, 90), G('j', HC + 1.5, 60 + c)], [stem(HC, 60, 90)])
    assert events(ms)[0].base == Fr(1, 2)
    # a flag between two stems at equal distance belongs to the first (left) one
    gl = [G('œ', 100, 90), G('œ', 101, 90), G('j', HC + 0.5, 60 + c)]
    page, s, ms, info, log = run(gl, [stem(HC, 60, 90), stem(HC + 1, 60, 90)])
    assert [e.base for e in events(ms)] == [Fr(1, 2), Fr(1)]
    # |dd| exactly 4 is too far
    tip = 60
    gy = None
    for k in range(-300, 300):
        cand = math.nextafter(tip + 4 + c, math.inf if k > 0 else -math.inf)
        y = tip + 4 + c
        for _ in range(abs(k)):
            y = math.nextafter(y, cand)
        if abs(y - tip) - c == 4.0:
            gy = y
            break
    if gy is not None:
        page, s, ms, info, log = run([G('œ', 100, 90), G('j', HC, gy)], [stem(HC, 60, 90)])
        assert events(ms)[0].base == Fr(1)


def test_beams_down_stems_ranges_and_three_beams():
    # down stem: the beam sits at the stem's bottom (y1) end
    gl = [G('œ', 100, 90)]
    st = stem(100.1, 90, 120)
    page, s, ms, info, log = run(gl, [st], beams=[X.Beam(90, 130, 118.0, 118.0)])
    assert events(ms)[0].base == Fr(1, 2)
    # beam starting exactly at the stem x (first 1.0 of the beam), and ending 1.0 before it
    for bx0, bx1, ok in [(HC, HC + 20, True), (HC + 1.0, HC + 20, True), (HC - 20, HC, True), (HC - 21.0, HC - 1.0, True)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=[X.Beam(bx0, bx1, 61, 61)])
        assert (events(ms)[0].base == Fr(1, 2)) is ok, (bx0, bx1)
    # beam y exactly 2 above y0 / 2 below y1; 3 below y1 is outside
    for by, ok in [(58.0, True), (92.0, False), (93.0, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=[X.Beam(HC - 5, HC + 5, by, by)])
        assert (events(ms)[0].beam_key is not None) is ok, by
    for by, ok in [(122.0, True), (123.0, False)]:          # down stem 90..120: y range is 88..122
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(100.1, 90, 120)], beams=[X.Beam(95, 106, by, by)])
        assert (events(ms)[0].beam_key is not None) is ok, by
    # an out-of-range beam first does not hide the valid one after it
    bad, good = X.Beam(HC - 5, HC + 5, 30.0, 30.0), X.Beam(HC - 5, HC + 5, 62.0, 62.0)
    page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=[bad, good])
    assert events(ms)[0].beam_key == id(good)
    # distance to the tip: 2.9 sp = 14.5 exactly is not counted; 3.9 sp likewise
    for by, ok in [(74.5, False), (74.4, True), (78.0, False), (79.5, False)]:
        page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=[X.Beam(HC - 5, HC + 5, by, by)])
        assert (events(ms)[0].beam_key is not None) is ok, by
    # two equally near beams: the first is the beam key
    b1, b2 = X.Beam(HC - 5, HC + 5, 62.0, 62.0), X.Beam(HC - 6, HC + 6, 62.0, 62.0)
    page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=[b1, b2])
    assert events(ms)[0].beam_key == id(b1)
    assert events(ms)[0].base == Fr(1, 4)
    # three beams: 32nd (2 ** 3, not 2 * 3)
    bs = [X.Beam(HC - 5, HC + 5, y, y) for y in (61.0, 64.0, 67.0)]
    page, s, ms, info, log = run([G('œ', 100, 90)], [stem(HC, 60, 90)], beams=bs)
    assert events(ms)[0].base == Fr(1, 8)


# ------------------------------------------------------------------ accidentals, dots

def test_accidental_search_limits():
    # |dy| == 0.3 sp (1.5) is not the same height; 1.4 is
    page, s, ms, info, log = run([G('œ', 100, 90), G('b', 90, 91.5)])
    assert events(ms)[0].heads[0].acc is None
    assert 'unattached accidental b' in log[-1]
    page, s, ms, info, log = run([G('œ', 100, 90), G('b', 90, 91.4)])
    assert events(ms)[0].heads[0].acc == -1
    # two heads at the same distance: the first one (in glyph order) gets it
    page, s, ms, info, log = run([G('œ', 100, 90), G('œ', 100, 91), G('b', 90, 90.5)])
    hs = events(ms)[0].heads
    assert [h.acc for h in hs] == [-1, None]


def dots_case(heads, dots, rests=()):
    gl = list(heads) + [G('.', 0, 0)][:0]
    page, s, ms, info, log = run(gl + list(rests) + list(dots), [])
    return events(ms)


def D(x, y):
    return G('™', x, y, 'S')


def test_dot_rest_and_head_windows():
    # rest dot: |dy| < 1.6 sp = 8.0 exactly is not enough
    for dy, ok in [(8.0, False), (7.9, True)]:
        evs = dots_case([], [D(100 + 6 + 2, 95 + dy)], [G('Œ', 100, 95)])
        assert (evs[0].dots == 1) is ok, dy
    # note dot: |dy| <= 0.85 sp (4.25), x window (right - 0.5, right + 8.5)
    right = 100 + 0.341 * 20
    for dy, ok in [(4.25, True), (4.3, False)]:
        evs = dots_case([G('w', 100, 90)], [D(right + 3, 90 + dy)])
        assert (evs[0].dots == 1) is ok, dy
    for dx, ok in [(0.0, True), (-0.4, True), (-0.5, False), (8.4, True), (8.5, False)]:
        evs = dots_case([G('w', 100, 90)], [D(right + dx, 90)])
        assert (evs[0].dots == 1) is ok, dx


def test_dots_pushed_right_past_another_voice():
    right = 100 + 0.341 * 20
    e1 = G('œ', 100, 90)

    def case(f_x, f_y, dx, rest=False, f_kind='w'):
        gl = [e1, G(f_kind, f_x, f_y), D(right + dx, 90)]
        if rest:
            gl = [G('Œ', 100, 90), G(f_kind, f_x, f_y), D(100 + 6 + dx, 90)]
        evs = dots_case([], gl[:-1], []) if False else events(run(gl[:-1] + [gl[-1]])[2])
        return [e for e in evs if e.x == 100][0].dots

    assert case(110, 95, 10) == 1               # a notehead of the other voice sits between: limit 15
    assert case(110, 95, 9) == 1
    assert case(110, 95, 8.5) == 1
    assert case(110, 95, 8.4) == 1
    assert case(110, 95, 14.9) == 1
    assert case(110, 95, 15.0) == 0
    assert case(110, 95, 15.5) == 0
    assert case(110, 95, 10, rest=True) == 0    # not for rests
    assert case(105.32, 95, 10) == 0             # notehead left of right - 1 (105.82)
    assert case(107.82 - 0.0, 95, 10) == 1
    assert case(106.32, 95, 10) == 1             # right - 0.5: counts
    assert case(105.32, 95, 10) == 0             # right - 1.5: does not
    f_left = exact(right - 1.0, 0.0)
    assert case(right - 1.0, 95, 10) == 0        # exactly right - 1: does not
    assert case(right + 10.0, 95, 10) == 0       # a head exactly at the dot's x: does not (h.x < d.x)
    assert case(110, 102.5, 10) == 0             # |dy| == 12.5 is too far
    assert case(110, 105, 10) == 0               # 15 is too far
    assert case(110, 100, 10) == 1
    assert case(110, 175 - 1, 10) == 0           # other staff / far
    assert f_left is not None


def test_a_twin_dot_never_goes_back_to_an_event_that_already_has_it():
    right2 = 101 + 0.341 * 20
    gl = [G('w', 100, 90), G('˙', 101, 90), D(right2 + 3, 90), D(right2 + 3, 90)]
    evs = events(run(gl)[2])
    assert [e.dots for e in evs] == [1, 1]


def test_dot_goes_to_the_first_of_equal_events_twins_share_dots():
    right = 100 + 0.341 * 20
    up = [G('œ', 100, 90), G('œ', 100, 90)]
    st1, st2 = stem(HC, 60, 90), stem(100.1, 90, 120)
    # one dot, two unison events at the same x: the first (left stem, up) gets it
    page, s, ms, info, log = run(up + [D(right + 3, 90)], [st1, st2])
    evs = sorted(events(ms), key=lambda e: not e.up)
    assert [e.dots for e in evs] == [1, 0]
    # two identical dots: one each
    page, s, ms, info, log = run(up + [D(right + 3, 90), D(right + 3, 90)], [st1, st2])
    assert sorted(e.dots for e in events(ms)) == [1, 1]
    # dots 2 columns apart: both on the first event (two dots), apart in x only: not "identical"
    page, s, ms, info, log = run(up + [D(right + 3, 90), D(right + 5, 90)], [st1, st2])
    assert sorted(e.dots for e in events(ms)) == [0, 2]
    # 0.8 apart in x: not identical either (twins < 0.3); one column (rounded within 1.2): one dot
    page, s, ms, info, log = run(up + [D(right + 3.0, 90), D(right + 3.8, 90)], [st1, st2])
    assert sorted(e.dots for e in events(ms)) == [0, 1]
    page, s, ms, info, log = run(up + [D(right + 3.0, 90), D(right + 3.0, 90.8)], [st1, st2])
    assert sorted(e.dots for e in events(ms)) == [0, 1]
    # columns one apart merge (1 <= 1.2), two apart do not
    for dx2, n in [(1.0, 1), (2.0, 2)]:
        page, s, ms, info, log = run([G('w', 100, 90), D(right + 3.0, 90), D(right + 3.0 + dx2, 90.4)])
        assert events(ms)[0].dots == n, dx2


# ------------------------------------------------------------------ orphan loop, tuplets, marks

def test_orphan_loop_continues_after_a_grouped_head():
    gl = [G('˙', 100, 90), G('˙', 107, 95), G('˙', 200, 90)]
    page, s, ms, info, log = run(gl)
    assert len(events(ms)) == 2
    assert [len(e.heads) for e in events(ms)] == [2, 1]
    # 7 apart groups (< 1.15 * hw = 7.84), 8 apart does not
    assert len(events(run([G('w', 100, 90), G('w', 107.5, 95)])[2])) == 1
    assert len(events(run([G('w', 100, 90), G('w', 108.0, 95)])[2])) == 2


def tw(text, cx, y):
    return X.Word(text, cx - 1, cx + 1, y)


def test_tuplet_words_continue_after_a_miss_and_beam_ties():
    base = 5.75 * 20 / 17
    gl = [G('œ', 100, 90), G('œ', 120, 90), G('œ', 140, 90)]
    vl = [stem(100 + base, 60, 90), stem(120 + base, 60, 90), stem(140 + base, 60, 90)]
    bm = X.Beam(100 + base - 1, 140 + base + 1, 60.5, 60.5)
    # first word has no beam (logged), the second one still counts; so does one after a non-digit
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tw('3', 300, 55), tw('3', 120 + base, 55)])
    assert log == ['p3 sys7: tuplet 3 without beam']
    assert all(e.tuplet == (3, 2) for e in events(ms))
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tw('x', 120, 55), tw('3', 120 + base, 55)])
    assert all(e.tuplet == (3, 2) for e in events(ms))
    # x window of the beam: word centre exactly 2 outside either end counts; 2.5 does not
    for cx, ok in [(bm.x0 - 2, True), (bm.x1 + 2, True), (bm.x1 + 2.5, False), (bm.x0 + 0.5, True)]:
        page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tw('3', cx, 55)])
        assert (log == []) is ok, cx
    # y window: exactly 4 sp (20) is too far
    page, s, ms, info, log = run(gl, vl, beams=[bm], tuplets=[tw('3', 120 + base, 80.5)])
    assert log
    # equally distant beams: the first one; the events belong to the other beam only
    b1 = X.Beam(100 + base - 1, 140 + base + 1, 60.5, 60.5)
    b2 = X.Beam(100 + base + 50, 140 + base + 60, 60.5, 60.5)
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[b1, b2], tuplets=[tw('3', 100 + base + 55, 58)])
    assert events(ms)[0].tuplet is None
    b3 = X.Beam(100 + base + 40, 100 + base + 60, 60.5, 60.5)
    page, s, ms, info, log = run(gl[:1], vl[:1], beams=[b1, b3], tuplets=[tw('3', 100 + base + 41, 58)])
    assert events(ms)[0].tuplet == (3, 2)


def test_fermata_nearest_event_formula_and_stray_glyph():
    evs_gl = [G('œ', 100, 90), G('œ', 110, 90)]
    got = []
    for gx in (99.6, 107.6, 102.4):
        page, s, ms, info, log = run(evs_gl + [G('U', gx, 70)])
        got.append([e.fermata for e in events(ms)])
    assert got == [['above', None], [None, 'above'], ['above', None]]
    page, s, ms, info, log = run(evs_gl + [G('u', 99.6, 70), G('X', 99.6, 70)])
    assert [e.fermata for e in events(ms)] == ['below', None]
    page, s, ms, info, log = run(evs_gl + [G('X', 99.6, 70)])
    assert [e.fermata for e in events(ms)] == [None, None]


def test_arpeggio_caesura_tenuto_selection():
    st = stem(HC, 60, 90)
    # stemmed event at x 110 is listed before the stemless one at x 105: the nearest (105) is picked
    gl = [G('œ', 110, 90), G('w', 105, 95), G('∏', 100, 90, 'S'), G('w', 60, 90)]
    page, s, ms, info, log = run(gl, [stem(110 + 5.75 * 20 / 17, 60, 90)])
    assert [(e.x, e.arpeggio, e.caesura) for e in events(ms)] == [(60, False, False), (105, True, False),
                                                                  (110, False, False)]
    # caesura mark: the nearest event to its left, never one at the same x
    gl = [G('w', 100, 90), G('w', 120, 90), G('w', 140, 90), G(CAESURA, 150, 90, 'S')]
    page, s, ms, info, log = run(gl)
    assert [e.caesura for e in events(ms)] == [False, False, True]
    page, s, ms, info, log = run([G('w', 100, 90), G(CAESURA, 100, 90, 'S')])
    assert events(ms)[0].caesura is False
    # tenuto: nearest in x plus vertical distance; a rest counts as 9 away
    gl = [G('w', 100, 90), G('Œ', 100, 90), G('-', 100, 99.5)]
    page, s, ms, info, log = run(gl)
    assert sorted((e.is_rest, e.tenuto) for e in events(ms)) == [(False, False), (True, True)]
    gl = [G('w', 100, 90), G('Œ', 100, 90), G('-', 100, 91)]
    page, s, ms, info, log = run(gl)
    assert [e.tenuto for e in events(ms) if not e.is_rest] == [True]


def test_events_after_one_outside_the_measures_are_still_placed():
    page, s, ms, info, log = run([G('w', 20, 90), G('w', 60, 90)])
    assert [e.x for e in events(ms)] == [60]
    assert len(log) == 1


# ------------------------------------------------------------------ seq

def ev(x, base=1, width=5.8):
    e = X.Event(0, x, [], base=Fr(base))
    e.width = width
    return e


def test_seq_anchor_column_choice_prefers_the_same_column():
    e = ev(100)
    near = (99.0, Fr(3), 5.8)         # |dx| 1.0: the same column
    far = (98.2, Fr(2), 1.8)          # 1.8 away, reached through the "pushed sideways" clause (e.x - a0 - width == 0)
    out, t, gaps = X.seq([e], [near, far])
    assert out[0][1] == Fr(3)
    assert gaps == 1
    # exactly 1.3 is not the same column
    x13 = exact(100.0, 1.3)
    if x13 is not None:
        a1 = (100.0, Fr(3), 99)
        out, t, gaps = X.seq([ev(x13)], [a1, (x13 - 5, Fr(2), 5.0)])
        assert out[0][1] == Fr(2)


# ------------------------------------------------------------------ exact boundaries near x == 0 (staff at x -65..400)

def run0(glyphs=(), vlines=()):
    return run(glyphs, vlines, bars=[], cx=-50)


def test_exact_x_boundaries_near_zero():
    c = 5.75 * 20 / 17
    # stem x tolerance exactly 1.0: left-side and right-side stems
    assert events(run0([G('œ', -c, 90)], [stem(1.0, 60, 90)])[2])[0].stem is None
    assert events(run0([G('œ', -c, 90)], [stem(0.9, 60, 90)])[2])[0].stem is not None
    assert events(run0([G('œ', -0.1, 90)], [stem(1.0, 90, 120)])[2])[0].stem is None
    assert events(run0([G('œ', -0.1, 90)], [stem(0.9, 90, 120)])[2])[0].stem is not None
    # two heads exactly 0.4 apart in x are no unison twins: one chord on one stem
    evs = events(run0([G('œ', 0.0, 90), G('œ', 0.4, 90)], [stem(c + 0.2, 60, 91)])[2])
    assert len(evs) == 1
    assert len(evs[0].heads) == 2
    # stemless heads grouped only when closer than 1.15 hw
    lim = TREBLE.hw * 1.15
    assert len(events(run0([G('w', 0.0, 90), G('w', lim, 95)])[2])) == 2
    assert len(events(run0([G('w', 0.0, 90), G('w', lim - 0.01, 95)])[2])) == 1
    # two identical-looking dots exactly 0.3 apart are not twins
    gl = [G('œ', -10, 90), G('œ', -10, 90), D(0.0, 90), D(0.3, 90)]
    evs = events(run0(gl, [stem(-10 + c, 60, 90), stem(-9.9 + 0.05, 90, 120)])[2])
    assert sorted(e.dots for e in evs) == [0, 1]
    # stems exactly 0.15 apart are different stems (touching, but not one chord stem)
    gl = [G('œ', -c, 90), G('œ', 0.05, 120)]
    evs = events(run0(gl, [stem(0.0, 60, 90), stem(0.15, 90, 120)])[2])
    assert len(evs) == 2


def test_seq_exact_column_limit():
    # an anchor exactly 1.3 from the event is not "the same column" (|dx| < 1.3)
    out, t, gaps = X.seq([ev(1.3)], [(0.0, Fr(3), 99.0), (-4.0, Fr(2), 5.3)])
    assert out[0][1] == Fr(2)          # via the width clause of the other anchor, not the first one
    out, t, gaps = X.seq([ev(1.3)], [(0.0, Fr(3), 99.0)])
    assert out[0][1] == Fr(0)
    assert gaps == 0
    # the tie-break key: the same-column anchor wins over an earlier onset reached only by the width clause
    out, t, gaps = X.seq([ev(100)], [(99.0, Fr(3), 5.8), (98.2, Fr(2), 1.8)])
    assert out[0][1] == Fr(3)
    # ... also when that other anchor is exactly 1.3 away
    out, t, gaps = X.seq([ev(1.3)], [(0.0, Fr(2), 1.3), (1.2, Fr(3), 99.0)])
    assert out[0][1] == Fr(3)


# ------------------------------------------------------------------ round 2

def nudge(start, ok):
    y = start
    for _ in range(100):
        if ok(y):
            return y
        y = math.nextafter(y, math.inf)
    y = start
    for _ in range(100):
        y = math.nextafter(y, -math.inf)
        if ok(y):
            return y
    raise AssertionError('no float found')


def test_key_change_head_search_ignores_other_glyphs():
    assert key_change_with_head('X', 5, 0) is True


def test_stem_loop_skips_heads_outside_the_stem_window_without_stopping():
    # the first head (glyph order) is far below the stem, the second one belongs to it
    page, s, ms, info, log = run([G('œ', 100, 120), G('œ', 100, 90)], [stem(HC, 60, 90)])
    ups = [e for e in events(ms) if e.stem is not None]
    assert len(ups) == 1
    assert ups[0].heads[0].y == 90


def test_right_stem_starting_4_or_more_above_the_head_is_not_at_its_end():
    for y0 in (86.0, 82.0):         # exactly 4.0 / 8.0 above the head (0.8 sp = 4, 1.8 sp = 9)
        evs, win, log = two_stems((0.5, 60, 90), (0.0, y0, 120))
        assert win == 'A'
        assert len(evs) == 1, y0


def test_left_stem_inside_class_edges():
    assert two_stems((0.0, 89.5, 120), (0.5, 70, 110))[1] == 'A'          # head 0.5 below y0: inside by > 0.3 only
    y0 = nudge(89.7, lambda y: y + 0.3 == 90.0)
    assert two_stems((0.0, y0, 120), (0.5, 70, 110))[1] == 'B'            # exactly 0.3: not inside
    y1 = nudge(90.3, lambda y: y - 0.3 == 90.0)
    assert two_stems((0.5, 70, 110), (0.0, 60, y1))[1] == 'A'             # R stem ending 0.3 below the head: not inside


def test_twin_heads_each_get_their_own_stem():
    gl = [G('œ', 100.06, 90), G('œ', 100.04, 90)]
    yy = 90
    page, s, ms, info, log = run(gl, [stem(100.05 + 5.75 * 20 / 17, 60, yy), stem(100.05 + 0.15, yy, 120)])
    evs = events(ms)
    assert sorted(len(e.heads) for e in evs) == [1, 1]


def test_dots_of_a_bass_event_after_treble_events():
    right = 100 + 0.341 * 20
    gl = [G('w', 100, 90), G('w', 100, 170), D(right + 3, 170)]
    evs = events(run(gl)[2])
    assert [(e.staff, e.dots) for e in evs] == [(0, 0), (1, 1)]
