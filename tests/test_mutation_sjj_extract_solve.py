"""Mutation-step 209: the rhythm solver, song finder and curve attachment of tools/sjj_extract.py on hand-made
events (check_xorder, solve_staff, xmap_solve, column_solve, assign_voices, sanitize_voices, _combine,
solve_measure, Song, find_songs, attach_curves, _lyric_words, _number_lyric_rows)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X
import sjjpdf.rhythm


def ev(x=0.0, up=None, rest_y=None, base=Fr(1), staff=0, width=5.0, dia=None, **kw):
    e = X.Event(staff, x, base=base, width=width, **kw)
    if rest_y is not None:
        e.rest = 'Œ'
        e.rest_y = rest_y
    elif dia is not None:
        e.heads = [SimpleNamespace(dia=dia, ev=e)]
    e.up = up
    return e


# ------------------------------------------------------------------ check_xorder

def test_check_xorder_same_time_distance():
    a, b = ev(0), ev(8.0)
    assert X.check_xorder([(a, Fr(0)), (b, Fr(0))]) == 0         # dx == width + 3: still one column
    assert X.check_xorder([(a, Fr(0)), (ev(8.1), Fr(0))]) == 1
    assert X.check_xorder([(ev(8.1), Fr(0)), (a, Fr(0))]) == 1    # input order does not matter


def test_check_xorder_later_note_to_the_left_and_earlier_to_the_right():
    a, b = ev(0), ev(5.6)
    assert X.check_xorder([(a, Fr(1)), (b, Fr(0))]) == 0         # dx == width + 0.6
    assert X.check_xorder([(a, Fr(1)), (ev(5.7), Fr(0))]) == 1
    assert X.check_xorder([(a, Fr(0)), (ev(5.7), Fr(1))]) == 0    # ordered correctly


def test_check_xorder_time_ahead_but_same_x():
    a = ev(0)
    assert X.check_xorder([(a, Fr(0)), (ev(0.5), Fr(1))]) == 1    # later note left of 0.6 on the same staff
    assert X.check_xorder([(a, Fr(0)), (ev(0.6), Fr(1))]) == 0
    assert X.check_xorder([(a, Fr(0)), (ev(0.5, staff=1), Fr(1))]) == 0   # other staff: a different column
    # all pairs are counted, once each
    evs = [(ev(0), Fr(0)), (ev(0.1), Fr(1)), (ev(0.2), Fr(2))]
    assert X.check_xorder(evs) == 3
    assert X.check_xorder([]) == 0


# ------------------------------------------------------------------ solve_staff

def test_solve_staff_empty_and_whole_measure():
    assert X.solve_staff([], 5) == [(0, 'empty', {}, None)]
    w = ev(3, base=Fr(4), whole_measure=True)
    assert X.solve_staff([w], 5) == [(0, 'W', {w: (1, Fr(0))}, None)]
    # a whole-measure rest together with other events is not the single-rest case
    sols = X.solve_staff([w, ev(20)], 5)
    assert sols[0][1] == 'A'


def test_solve_staff_one_voice_distinct():
    a, b, c = ev(0), ev(10), ev(20)
    sols = X.solve_staff([c, a, b], 5)
    assert sols == [(0, 'A', {a: (1, Fr(0)), b: (1, Fr(1)), c: (1, Fr(2))}, Fr(3))]


def test_solve_staff_distinct_threshold():
    # hw = 5: columns must be more than 3.0 apart
    a, b = ev(0, up=True), ev(3.0, up=True)
    assert X.solve_staff([a, b], 5) == [(99, 'none', {}, None)]
    a, b = ev(0, up=True), ev(3.1, up=True)
    assert [s[1] for s in X.solve_staff([a, b], 5)] == ['A']


def test_solve_staff_ext_anchors_cost_gaps():
    a = ev(0)
    sols = X.solve_staff([a], 5, [(0, Fr(5), 5)])
    assert sols == [(2, 'A', {a: (1, Fr(5))}, Fr(6))]


def test_solve_staff_two_voices_same_column():
    a, b = ev(0, up=True), ev(0, up=False)
    sols = X.solve_staff([a, b], 5)
    assert sols == [(1, 'B', {a: (1, Fr(0)), b: (2, Fr(0))}, Fr(1))]


def test_solve_staff_two_voices_different_lengths():
    a = ev(0, up=True, base=Fr(1))
    b, c = ev(0, up=False, base=Fr(1, 2)), ev(10, up=False, base=Fr(1, 2))
    sols = X.solve_staff([a, b, c], 5)
    assert [x[1] for x in sols] == ['B']
    best = sols[0]
    assert best[0] == 1
    assert best[3] == Fr(1)
    assert best[2] == {a: (1, Fr(0)), b: (2, Fr(0)), c: (2, Fr(1, 2))}
    # the longer voice is the reference even when it is voice 2
    a2 = ev(0, up=True, base=Fr(1, 2))
    b2 = ev(0, up=False, base=Fr(1))
    best = X.solve_staff([a2, b2], 5)[0]
    assert best[1] == 'B'
    assert best[3] == Fr(1)
    assert best[0] == 1 + 4                               # the shorter voice is shorter than the reference
    assert best[2] == {b2: (2, Fr(0)), a2: (1, Fr(0))}


def test_solve_staff_ambiguous_masks():
    a, b = ev(0), ev(0)                                   # no stem direction known, same column
    sols = X.solve_staff([a, b], 5)
    assert len(sols) == 1
    assert sols[0][1] == 'B'
    assert sols[0][2] == {a: (1, Fr(0)), b: (2, Fr(0))}   # first mask wins ties
    # one stem-known event plus an ambiguous one, in different columns: A and B are both candidates
    u, m = ev(0, up=True), ev(10)
    assert [s[1] for s in X.solve_staff([u, m], 5)] == ['A', 'B']
    # an ambiguous event alone is not a two-voice case
    assert [s[1] for s in X.solve_staff([ev(0), ev(10)], 5)] == ['A']


def test_solve_staff_many_ambiguous_overflow_goes_to_voice_two():
    evs = [ev(float(i) * 0.1) for i in range(8)]
    sols = X.solve_staff(evs, 5)
    assign = sols[0][2]
    assert sols[0][1] == 'B'
    assert len(assign) == 8
    assert {assign[e][0] for e in evs[6:]} == {2}         # amb[6:] is always voice 2


# ------------------------------------------------------------------ xmap_solve

def test_xmap_solve_columns_and_voices():
    a, b, c = ev(0), ev(10, up=False), ev(20, up=True)
    assign, L = X.xmap_solve([c, a, b])
    assert assign == {a: (1, Fr(0)), b: (2, Fr(1)), c: (1, Fr(2))}
    assert L == Fr(3)
    r1, r2 = ev(0, rest_y=1.24, up=False), ev(10, rest_y=1.25, up=False)
    r3, r4 = ev(20, rest_y=-3, up=False), ev(30, rest_y=3, up=False)
    assign, _ = X.xmap_solve([r1, r2, r3, r4])
    assert [assign[r][0] for r in (r1, r2, r3, r4)] == [1, 2, 1, 2]


def test_xmap_solve_column_merge_threshold_and_min_end():
    a, b, c = ev(0, base=Fr(2)), ev(1.1, base=Fr(1)), ev(10)
    assign, L = X.xmap_solve([a, b, c])                # 1.1 apart: one column
    assert assign[a][1] == assign[b][1] == 0
    assert assign[c][1] == 1
    assert L == Fr(2)
    assign, L = X.xmap_solve([ev(0), ev(1.2)])         # 1.2 apart: two columns
    assert sorted(t for _, t in assign.values()) == [0, 1]


def test_xmap_solve_empty_and_dead_end():
    assert X.xmap_solve([]) == ({}, Fr(0))
    z = ev(0, base=Fr(0))                                 # a zero length: nothing ends after t
    assert X.xmap_solve([z, ev(10)]) is None


# ------------------------------------------------------------------ column_solve

def test_column_solve_simple_sequence():
    a, b, c = ev(0), ev(10), ev(20)
    cost, on, L = X.column_solve([a, b, c], Fr(3), True)
    assert (cost, L) == (0, Fr(3))
    assert on == {a: Fr(0), b: Fr(1), c: Fr(2)}
    assert X.column_solve([ev(0, whole_measure=True)], Fr(4), True) is None
    assert X.column_solve([], Fr(4), True) is None


def test_column_solve_length_penalties():
    evs = lambda: [ev(0), ev(10)]
    assert X.column_solve(evs(), Fr(3), True)[0] == 0.5       # short, at the edge of a system
    assert X.column_solve(evs(), Fr(3), False)[0] == 12       # short, in the middle
    assert X.column_solve(evs(), Fr(1), True)[0] == 12        # too long
    assert X.column_solve(evs(), Fr(2), False)[0] == 0


def test_column_solve_single_column():
    a, b = ev(0), ev(1.0, base=Fr(2))        # one column
    cost, on, L = X.column_solve([a, b], Fr(2), False)
    assert on == {a: Fr(0), b: Fr(0)}
    assert L == Fr(2)
    assert cost == 2     # b is still sounding when the last column starts


def test_column_solve_hidden_rest_and_gap_cost():
    # voice 1: a dotted-half note at 0, voice 2: a quarter in the same column, then a note at x=20 when it ends
    h = ev(0, base=Fr(3), up=True)
    q = ev(0.5, base=Fr(1), up=False)
    n = ev(20, base=Fr(1))
    cost, on, L = X.column_solve([h, q, n], Fr(3), False)
    assert on[h] == on[q] == Fr(0)
    assert on[n] == Fr(1)
    assert L == Fr(3)
    assert cost == 2                                        # the last note ends before the bar does: 2 per such end
    cost, on, L = X.column_solve([ev(0, base=Fr(2)), ev(0.5, up=False), ev(20)], Fr(2), False)
    assert cost == 0


def test_column_solve_sideways_collision_shares_time():
    # opposite stems, a second apart, close: the second column starts at the same time, at no cost
    a = ev(0, up=True, dia=10, base=Fr(1))
    b = ev(6, up=False, dia=11, base=Fr(1))
    cost, on, L = X.column_solve([a, b], Fr(1), False)
    assert on[a] == on[b] == Fr(0)
    assert L == Fr(1)
    assert cost == 0
    # not a collision (same stem direction): the shared time costs 0.6
    a = ev(0, up=True, dia=10)
    b = ev(6, up=True, dia=11)
    cost, on, L = X.column_solve([a, b], Fr(1), False)
    assert on[b] == Fr(0)
    assert cost == 0.6
    # more than a second apart: no collision
    a = ev(0, up=True, dia=10)
    b = ev(6, up=False, dia=12)
    assert X.column_solve([a, b], Fr(1), False)[0] == 0.6


def test_column_solve_dot_pushes_next_column():
    def cs(dots, x):
        a = ev(0, base=Fr(1), dots=dots)
        b = ev(x, base=Fr(1), dots=1)
        return X.column_solve([a, b], Fr(3, 2), False), a, b
    (cost, on, L), a, b = cs(1, 8.5)        # right past the dot of the left column: shared onset
    assert on[b] == Fr(0)
    assert cost == 1.2
    assert L == Fr(3, 2)
    (cost, on, L), a, b = cs(1, 12.4)       # still within width + 7.5
    assert on[b] == Fr(0)
    assert cost == 1.2
    assert cs(1, 12.6)[0][0] >= 12          # too far
    assert cs(0, 8.5)[0][0] >= 12           # no dot to blame
    # a close column (< width + 3) shares the onset as a sideways collision at 0.6 (no evidence of a collision)
    (cost, on, L), a, b = cs(0, 7.9)
    assert on[b] == Fr(0)
    assert cost == 2.6      # 0.6 + 2 for the first note's end inside the bar
    assert cs(0, 8.1)[0][0] >= 12


def test_column_solve_hidden_rest_at_a_beat():
    # first column holds a long note, the second starts on a beat where nothing ends
    a = ev(0, base=Fr(4))
    b = ev(10, base=Fr(1))
    cost, on, L = X.column_solve([a, b], Fr(4), False)
    # options: share-time not possible (gap large); end of a at 4; hidden-rest starts at 1/2 or 1 (cost 2.5)
    assert on[b] in (Fr(1, 2), Fr(1), Fr(4))
    assert cost >= 0


# ------------------------------------------------------------------ assign_voices

def test_assign_voices_single_and_stacked():
    a = ev(0, dia=10, onset=Fr(0), staff=0)
    assert X.assign_voices([a]) == {a: 1}
    hi, lo = ev(0, dia=12, onset=Fr(0)), ev(0, dia=5, onset=Fr(0))
    assert X.assign_voices([lo, hi]) == {hi: 1, lo: 2}
    t, b = ev(0, dia=10, onset=Fr(0), staff=0), ev(0, dia=3, onset=Fr(0), staff=1)
    assert X.assign_voices([t, b]) == {t: 1, b: 1}            # staves are independent


def test_assign_voices_continuity_and_free_voice():
    h1, l1 = ev(0, dia=12, onset=Fr(0), base=Fr(2)), ev(0, dia=5, onset=Fr(0), base=Fr(1))
    l2 = ev(10, dia=6, onset=Fr(1), base=Fr(1))               # continues voice 2
    h2 = ev(20, dia=14, onset=Fr(2), base=Fr(1))               # voice 1 ended at 2
    out = X.assign_voices([h1, l1, l2, h2])
    assert out == {h1: 1, l1: 2, l2: 2, h2: 1}
    # a single event while voice 1 is busy takes the first free voice (pref order 1,2,3,4)
    x, y = ev(0, dia=12, onset=Fr(0), base=Fr(4)), ev(5, dia=2, onset=Fr(1), base=Fr(1))
    assert X.assign_voices([x, y])[y] == 2


def test_assign_voices_rest_ordering_and_fifth_voice():
    top, mid, low = ev(0, rest_y=-1.3, onset=Fr(0)), ev(0, rest_y=0, onset=Fr(0)), ev(0, rest_y=1.3, onset=Fr(0))
    assert X.assign_voices([low, mid, top]) == {top: 1, mid: 2, low: 3}
    # |1.2| is still the middle (value 20): between a high and a low note
    for ry in (-1.2, 1.2):
        n_hi, n_lo, r = ev(0, dia=25, onset=Fr(0)), ev(0, dia=15, onset=Fr(0)), ev(0, rest_y=ry, onset=Fr(0))
        assert X.assign_voices([n_lo, r, n_hi]) == {n_hi: 1, r: 2, n_lo: 3}
    # a high rest (40) beats the highest note, a low rest (0) any note
    n39, rh = ev(0, dia=39, onset=Fr(0)), ev(0, rest_y=-1.3, onset=Fr(0))
    assert X.assign_voices([n39, rh]) == {rh: 1, n39: 2}
    n1_, rl = ev(0, dia=1, onset=Fr(0)), ev(0, rest_y=1.3, onset=Fr(0))
    assert X.assign_voices([rl, n1_]) == {n1_: 1, rl: 2}
    five = [ev(0, dia=20 - i, onset=Fr(0)) for i in range(5)]
    out = X.assign_voices(five)
    assert [out[e] for e in five] == [1, 2, 3, 4, 5]


def test_assign_voices_preference_lists():
    es = [ev(0, dia=20 - i, onset=Fr(0)) for i in range(3)]
    assert [X.assign_voices(es)[e] for e in es] == [1, 2, 3]
    # a rest higher than any note sits on top; a note ending a voice is continued even against preference
    n1 = ev(0, dia=10, onset=Fr(0), base=Fr(1))
    n2 = ev(5, dia=10, onset=Fr(1), base=Fr(1))
    r = ev(5, rest_y=1.3, onset=Fr(1))
    out = X.assign_voices([n1, n2, r])
    assert out[n1] == 1
    assert out[n2] == 1
    assert out[r] == 2     # n2 continues voice 1, the low rest takes voice 2


# ------------------------------------------------------------------ sanitize_voices

def meas(*events):
    return SimpleNamespace(events=list(events))


def pe(onset, base=Fr(1), voice=1, staff=0, x=0.0, rest=False, dia=1):
    e = ev(x, base=base, staff=staff, dia=None if rest else dia, rest_y=0 if rest else None)
    e.onset, e.voice = Fr(onset), voice
    return e


def test_sanitize_merges_chord_notes():
    a, b = pe(0, dia=1), pe(0, dia=3, x=1)
    m = meas(a, b)
    X.sanitize_voices(m)
    assert m.events == [a]
    assert [h.dia for h in a.heads] == [1, 3]
    assert all(h.ev is a for h in a.heads)


def test_sanitize_moves_overlap_and_rests_to_free_voice():
    a, b = pe(0, base=Fr(2)), pe(1, base=Fr(1), x=5)
    m = meas(a, b)
    X.sanitize_voices(m)
    assert (a.voice, b.voice) == (1, 2)
    assert m.events == [a, b]
    # same onset and length but one is a rest: no merge
    n, r = pe(0), pe(0, rest=True, x=1)
    m = meas(n, r)
    X.sanitize_voices(m)
    assert m.events == [n, r]
    assert r.voice == 2
    # different length: no merge
    n, k = pe(0), pe(0, base=Fr(2), x=1)
    m = meas(n, k)
    X.sanitize_voices(m)
    assert len(m.events) == 2
    assert {n.voice, k.voice} == {1, 2}
    # sequential events stay in their voice
    n1, n2 = pe(0, voice=2), pe(1, voice=2, x=5)
    X.sanitize_voices(meas(n1, n2))
    assert (n1.voice, n2.voice) == (2, 2)


def test_sanitize_two_clashes_prevent_merge_and_full_voices_drop_onset():
    longn = pe(0, base=Fr(4))
    s1, s2 = pe(0, base=Fr(2), x=1), pe(2, base=Fr(2), x=2)
    m = meas(longn, s1, s2)
    X.sanitize_voices(m)
    assert longn.voice == 1
    assert s1.voice == 2
    assert s2.voice == 2
    # five simultaneous different-length notes: the fifth finds no voice
    evs = [pe(0, base=Fr(i + 1), x=i) for i in range(5)]
    m = meas(*evs)
    X.sanitize_voices(m)
    assert [e.voice for e in evs[:4]] == [1, 2, 3, 4]
    assert evs[4].onset is None


def test_sanitize_only_same_staff_and_ignores_unplaced():
    t, b = pe(0, staff=0), pe(0, staff=1)
    un = pe(0, x=3)
    un.onset = None
    m = meas(t, b, un)
    X.sanitize_voices(m)
    assert (t.voice, b.voice) == (1, 1)
    assert un.onset is None
    assert len(m.events) == 3
    # sorted by (voice, onset, x): the lower voice is placed first
    a2, a1 = pe(0, voice=2, base=Fr(2)), pe(0, voice=1, base=Fr(2), x=5)
    X.sanitize_voices(meas(a2, a1))
    assert (a1.voice, a2.voice) == (1, 2)


# ------------------------------------------------------------------ _combine

def sol(cost, L, label='A', assign=None):
    return (cost, label, assign or {}, L)


def test_combine_costs():
    r = X._combine([sol(1, Fr(2))], [sol(2, Fr(2))], Fr(2), True)
    assert r[0] == 3
    assert r[3] == Fr(2)
    r = X._combine([sol(1, Fr(2))], [sol(2, Fr(3))], Fr(3), True)
    assert r[0] == 33
    assert r[3] == Fr(3)                     # different lengths: +30
    r = X._combine([sol(0, Fr(5))], [sol(0, Fr(5))], Fr(4), True)
    assert r[0] == 12                                       # too long
    r = X._combine([sol(0, Fr(3))], [sol(0, Fr(3))], Fr(4), True)
    assert r[0] == 0.5                                      # short at an edge
    r = X._combine([sol(0, Fr(3))], [sol(0, Fr(3))], Fr(4), False)
    assert r[0] == 12                                       # short in the middle
    r = X._combine([sol(0, None)], [sol(0, Fr(4))], Fr(4), False)
    assert r[0] == 0
    assert r[3] == Fr(4)                      # an empty staff does not count
    r = X._combine([sol(0, None)], [sol(0, None)], Fr(4), False)
    assert r[0] == 0
    assert r[3] == Fr(4)                      # both empty: the bar length


def test_combine_picks_cheapest_first_and_counts_xorder():
    s0a, s0b = sol(5, Fr(2), 'x'), sol(1, Fr(2), 'y')
    s1 = sol(0, Fr(2), 'z')
    r = X._combine([s0a, s0b], [s1], Fr(2), True)
    assert r[1] is s0b
    assert r[0] == 1
    # equal costs: the first one stays
    r = X._combine([sol(1, Fr(2), 'p'), sol(1, Fr(2), 'q')], [s1], Fr(2), True)
    assert r[1][1] == 'p'
    # an x-order inconsistency between the staves costs 3 each
    a, b = ev(0), ev(0.1)
    r = X._combine([sol(0, Fr(2), 'A', {a: (1, Fr(0))})], [sol(0, Fr(2), 'A', {b: (1, Fr(1))})], Fr(2), True)
    assert r[0] == 3
    r = X._combine([sol(0, Fr(2), 'A', {a: (1, Fr(0))})], [sol(0, Fr(2), 'A', {ev(10): (1, Fr(1))})], Fr(2), True)
    assert r[0] == 0
    assert X._combine([], [s1], Fr(2), True) is None


# ------------------------------------------------------------------ solve_measure / _solve_measure

def mk_measure(events, edge=True):
    m = X.Measure(0, 0, 100, events=events)
    m.edge = edge
    return m


def test_solve_measure_two_staves_one_voice():
    t = [ev(10, up=True, dia=10), ev(30, up=True, dia=11)]
    b = [ev(10, up=False, dia=3, staff=1), ev(30, up=False, dia=4, staff=1)]
    m = mk_measure(t + b)
    log = []
    lab = X.solve_measure(m, Fr(2), 5, log, 'tag')
    assert lab == 'AA'
    assert log == []
    assert m.ok
    assert m.length == Fr(2)
    assert [e.onset for e in t + b] == [0, 1, 0, 1]
    assert all(e.voice == 1 for e in t + b)


def test_solve_measure_whole_measure_rest_takes_bar_length():
    w = ev(10, rest_y=0, base=Fr(1), whole_measure=True)
    n = ev(10, up=False, dia=3, staff=1, base=Fr(4))
    m = mk_measure([w, n])
    lab = X.solve_measure(m, Fr(4), 5, [], 't')
    assert lab == 'WA'
    assert m.length == Fr(4)
    assert w.base == Fr(4)
    assert w.onset == 0
    assert m.ok


def test_solve_measure_doubtful_logs_and_uses_column_solution():
    # 3 quarters in a 1-beat bar in the middle of a system: too long, the column search keeps its reading
    evs = [ev(10), ev(30), ev(50)]
    m = mk_measure(evs, edge=False)
    log = []
    lab = X.solve_measure(m, Fr(1), 5, log, 'song 1 m1')
    assert lab == 'D'
    assert not m.ok
    assert m.length == Fr(3)
    assert [e.onset for e in evs] == [0, 1, 2]
    assert log == ['song 1 m1: rhythm doubtful (D cost 12.0, L=3)']
    assert all(e.voice == 1 for e in evs)


def test_solve_measure_column_solution_sets_whole_measure_rest():
    w = ev(10, rest_y=0, whole_measure=True, base=Fr(4))
    t = [ev(10, up=True, dia=10), ev(40, up=True, dia=10), ev(70, up=True, dia=10)]
    m = mk_measure([w] + t, edge=False)
    X.solve_measure(m, Fr(1), 5, [], 't')
    assert m.length == Fr(3)
    assert w.base == Fr(3)
    assert w.onset == Fr(0)
    assert w.voice == 1


def test_solve_measure_edge_default_and_doubtful_single_voice():
    # a measure without an 'edge' attribute is treated as a system-edge bar (short costs only 0.5)
    m = X.Measure(0, 0, 100, events=[ev(10), ev(30)])
    log = []
    assert X.solve_measure(m, Fr(3), 5, log, 't') == 'Aempty'
    assert m.length == Fr(2)
    assert m.ok
    assert log == []
    m = X.Measure(0, 0, 100, events=[ev(10), ev(30)])
    m.edge = False
    log = []
    assert X.solve_measure(m, Fr(3), 5, log, 't') == 'D'
    assert m.length == Fr(2)
    assert not m.ok
    assert log == ['t: rhythm doubtful (D cost 12.0, L=2)']


def test_solve_measure_empty_bar():
    m = mk_measure([])
    assert X.solve_measure(m, Fr(4), 5, [], 't') == 'emptyempty'
    assert m.length == Fr(4)
    assert m.ok


def test_solve_measure_two_voices_label_and_onsets():
    evs = [ev(10, up=True), ev(11.5, up=False), ev(40, up=True), ev(41.5, up=False)]
    m = mk_measure(evs, edge=False)
    log = []
    assert X.solve_measure(m, Fr(2), 5, log, 't') == 'Bempty'
    assert m.length == Fr(2)
    assert m.ok
    assert log == []
    assert [(e.voice, e.onset) for e in evs] == [(1, 0), (2, 0), (1, 1), (2, 1)]


def test_solve_measure_second_pass_and_doubtful_single_voice_without_column_search(monkeypatch):
    monkeypatch.setattr(sjjpdf.rhythm, 'column_solve', lambda *a: None)
    evs = [ev(10, up=True), ev(30, up=True)]
    m = mk_measure(evs, edge=False)
    log = []
    assert X.solve_measure(m, Fr(3), 5, log, 't') == 'Aempty'
    assert not m.ok
    assert m.length == Fr(2)
    assert log == ['t: rhythm doubtful (cost 12, Aempty, L=2)']
    # the other staff's columns serve as anchors in the second pass
    evs = [ev(10, up=True), ev(11, up=True, staff=1), ev(30, up=True), ev(40, up=True, staff=1)]
    m = mk_measure(evs, edge=False)
    assert X.solve_measure(m, Fr(2), 5, [], 't') == 'AA'
    assert [e.onset for e in evs] == [0, 0, 1, 1]


def test_solve_measure_xmap_hypothesis(monkeypatch):
    monkeypatch.setattr(sjjpdf.rhythm, 'column_solve', lambda *a: None)
    # staves of different length: single-voice reading costs 12 + 30; the x map is no better than 12 but
    # when it beats it the bar is taken from it
    evs = [ev(10), ev(30), ev(10, staff=1, base=Fr(4))]
    m = mk_measure(evs, edge=False)
    log = []
    assert X.solve_measure(m, Fr(2), 5, log, 't') == 'C'
    assert m.length == Fr(4)
    assert not m.ok
    assert log == ['t: rhythm unresolved (C cost 12, L=4)']
    assert [(e.voice, e.onset) for e in evs] == [(1, 0), (1, 1), (1, 0)]
    # overlapping notes of one voice in the x map cost 5 each
    evs = [ev(10, up=True), ev(10.0, up=True, base=Fr(2)), ev(30, up=True)]
    m = mk_measure(evs, edge=False)
    log = []
    assert X.solve_measure(m, Fr(2), 5, log, 't') == 'C'
    assert log == ['t: rhythm unresolved (C cost 10, L=2)']
    assert m.length == Fr(2)
    assert not m.ok


# ------------------------------------------------------------------ Song

def test_song_init():
    s = X.Song(7, 'Title', [3])
    assert (s.number, s.title, s.pages) == (7, 'Title', [3])
    assert s.scripture == ''
    assert s.footer == ''


# ------------------------------------------------------------------ find_songs

def span(font, size, text, x=10.0, y=100.0):
    chars = []
    cx = x
    for ch in text:
        chars.append({'c': ch, 'origin': (cx, y), 'bbox': (cx, y - size, cx + size / 2, y)})
        cx += size / 2
    return {'font': font, 'size': size, 'text': text, 'chars': chars, 'origin': (x, y),
            'bbox': (x, y - size, cx, y)}


def raw_page(*spans, opus=False):
    blocks = [{'lines': [{'spans': [s]} for s in spans]}]
    dict_blocks = [{'lines': [{'spans': [{'font': 'OpusStd' if opus else 'Other'}]}]}]

    def get_text(kind):
        return {'rawdict': {'blocks': blocks}, 'dict': {'blocks': dict_blocks}}[kind] if kind != 'rawdict' \
            else {'blocks': blocks}
    return SimpleNamespace(get_text=get_text)


def test_find_songs_title_number_scripture_footer():
    p0 = raw_page(
        span('MulberryTextDemiItalic', 22, '5', y=50),
        span('MulberryTextDemi', 20, 'Praise', x=10, y=50),
        span('MulberryTextDemi', 20, 'Him', x=80, y=50),
        span('MulberryTextDemi', 20, 'Second', x=10, y=75),
        span('MulberryTextRegular', 10.2, '(Rev. 4:11)', y=90),
        span('MulberryTextRegular', 8, '(See also Ps 1)', y=700),
    )
    p1 = raw_page(span('MulberryTextRegular', 8, '(See also Ps 2)', y=700), opus=True)
    p2 = raw_page(opus=False)
    p3 = raw_page(span('MulberryTextDemiItalic', 22, '6', y=50), span('MulberryTextDemi', 18.6, 'Next', y=50))
    p4 = raw_page(opus=True)
    songs = X.find_songs([p0, p1, p2, p3, p4])
    assert [(s.number, s.title, s.pages) for s in songs] == [(5, 'PraiseHim Second', [0, 1]), (6, 'Next', [3, 4])]
    assert songs[0].scripture == '(Rev. 4:11)'
    assert songs[0].footer == '(See also Ps 2)'
    assert songs[1].scripture == ''
    assert songs[1].footer == ''


def test_find_songs_size_limits_and_skips():
    # title size window is 18.5 < size < 21 and the number needs a size above 19 and only digits
    pg = raw_page(
        span('MulberryTextDemiItalic', 19.0, '8', y=50),                 # too small: not a number
        span('MulberryTextDemi', 18.5, 'Edge', y=50),
        span('MulberryTextDemi', 21, 'Edge2', y=60),
    )
    assert X.find_songs([pg]) == []
    pg = raw_page(span('MulberryTextDemiItalic', 19.1, '8', y=50), span('MulberryTextDemi', 18.51, 'A', y=50),
                  span('MulberryTextDemi', 20.9, 'B', x=40, y=50), span('MulberryTextDemiItalic', 20, 'x', y=50))
    s = X.find_songs([pg])
    assert len(s) == 1
    assert s[0].number == 8
    assert s[0].title == '8AxB'
    # a scripture size window is 10 < size < 10.4; the line must start with '('
    pg = raw_page(span('MulberryTextDemiItalic', 22, '9', y=50),
                  span('MulberryTextRegular', 10, '(no)', y=60), span('MulberryTextRegular', 10.4, '(no)', y=70),
                  span('MulberryTextRegular', 10.2, 'plain', y=80), span('MulberryTextRegular', 10.3, '(yes)', y=90),
                  span('MulberryTextRegular', 10.3, '(later)', y=95))
    assert X.find_songs([pg])[0].scripture == '(yes)'
    # a foot note needs size < 8.5 and the exact beginning
    pg = raw_page(span('MulberryTextDemiItalic', 22, '9', y=50),
                  span('MulberryTextRegular', 8.5, '(See also A)', y=60),
                  span('MulberryTextRegular', 8.4, 'See also B', y=60),
                  span('MulberryTextRegular', 8.4, '   ', y=60))
    assert X.find_songs([pg])[0].footer == ''
    # blank spans are ignored; the first page without a title before any song is skipped
    assert X.find_songs([raw_page(opus=True)]) == []


def test_find_songs_title_lines_sorted_by_baseline():
    pg = raw_page(span('MulberryTextDemiItalic', 22, '3', y=40),
                  span('MulberryTextDemi', 20, 'Lower  line', y=80),
                  span('MulberryTextDemi', 20, 'Upper', y=40))
    assert X.find_songs([pg])[0].title == 'Upper Lower line'


# ------------------------------------------------------------------ attach_curves

def mk_system(treble_y=100):
    st0 = X.Staff(X.Glyph('&', 50, treble_y, 20, 'M'), 0)
    st1 = X.Staff(X.Glyph('?', 50, treble_y + 60, 20, 'M'), 1)
    page = SimpleNamespace(curves=[], lyrics=[])
    s = X.System(page, st0, st1, 0)
    return s, page


def head(x, y, dia, kind='q'):
    return SimpleNamespace(x=x, y=y, dia=dia, kind=kind, tie_start=False, tie_stop=False, ev=None)


def note(x, hs, onset=0, staff=0):
    e = X.Event(staff, x, onset=Fr(onset))
    e.heads = hs
    for h in hs:
        h.ev = e
    return e


def test_attach_curves_tie_between_notes():
    s, page = mk_system()
    st = s.st[0]
    ha, hb = head(100, 100, 10), head(140, 100, 10)
    ea, eb = note(100, [ha]), note(140, [hb], onset=1)
    m = X.Measure(0, 0, 300, events=[ea, eb])
    page.curves = [X.Curve(100 + st.hw, 96, 140, 96, True)]
    X.attach_curves([(s, [m])])
    assert ha.tie_start
    assert hb.tie_stop
    assert 'slurs' not in page.__dict__


def test_attach_curves_different_pitch_is_slur():
    s, page = mk_system()
    st = s.st[0]
    ha, hb = head(100, 100, 10), head(140, 100, 11)
    ea, eb = note(100, [ha]), note(140, [hb], onset=1)
    m = X.Measure(0, 0, 300, events=[ea, eb])
    page.curves = [X.Curve(100 + st.hw, 96, 140, 96, True)]
    X.attach_curves([(s, [m])])
    assert not ha.tie_start
    assert not hb.tie_stop
    assert page.slurs == [(ea, eb)]


def test_attach_curves_tie_over_system_end_and_into_start():
    s, page = mk_system()
    st = s.st[0]
    st.x1 = 300
    ha = head(100, 100, 10)
    ea = note(100, [ha])
    hb = head(40, 100, 10)
    eb = note(40, [hb], onset=0)
    m = X.Measure(0, 0, 400, events=[ea, eb])
    # starts at ha and ends beyond the staff end minus 12
    page.curves = [X.Curve(100 + st.hw, 96, 289, 96, True)]
    X.attach_curves([(s, [m])])
    assert ha.tie_start
    assert not hb.tie_stop
    # ends at hb, starting before the first note + 2
    ha.tie_start = False
    page.curves = [X.Curve(30, 96, 40, 96, True)]
    X.attach_curves([(s, [m])])
    assert hb.tie_stop
    assert not ha.tie_start


def test_attach_curves_edge_limits():
    s, page = mk_system()
    st = s.st[0]
    st.x1 = 300
    ha, hb = head(100, 100, 10), head(200, 100, 10)
    ea, eb = note(100, [ha]), note(200, [hb], onset=1)
    m = X.Measure(0, 0, 400, events=[ea, eb])
    # the curve ends exactly 12 before the staff end: not a tie over the system end -> slur
    page.curves = [X.Curve(100 + st.hw, 96, 288, 96, True)]
    X.attach_curves([(s, [m])])
    assert not ha.tie_start
    # the start x is exactly first_x + 2: no tie-stop from the left
    page.curves = [X.Curve(102, 96, 200, 96, True)]
    X.attach_curves([(s, [m])])
    assert not hb.tie_stop


def test_attach_curves_near_start_window_and_vertical_tolerance():
    s, page = mk_system()
    st = s.st[0]
    ha, hb = head(100, 100, 10), head(140, 100, 10)
    ea, eb = note(100, [ha]), note(140, [hb], onset=1)
    m = X.Measure(0, 0, 300, events=[ea, eb])
    xa = 100 + st.hw
    for dx, tie in [(-3.4, True), (2.4, True), (-3.6, False), (2.6, False)]:
        ha.tie_start = hb.tie_stop = False
        page.__dict__.pop('slurs', None)
        page.curves = [X.Curve(xa + dx, 100, 140, 100, True)]
        X.attach_curves([(s, [m])])
        assert ha.tie_start is tie, dx
    # vertical tolerance 1.6 * sp
    ha.tie_start = hb.tie_stop = False
    page.curves = [X.Curve(xa, 100 + 1.7 * st.sp, 140, 100, True)]
    X.attach_curves([(s, [m])])
    assert not ha.tie_start


def test_attach_curves_near_end_window_whole_note_and_other_systems():
    s, page = mk_system()
    st = s.st[0]
    ha = head(100, 100, 10)
    hw_ = head(140, 100, 10, kind='w')
    ea, eb = note(100, [ha]), note(140, [hw_], onset=1)
    m = X.Measure(0, 0, 300, events=[ea, eb])
    xa = 100 + st.hw
    page.curves = [X.Curve(xa, 100, 144.4, 100, True)]        # 4.4 left of the whole note's head
    X.attach_curves([(s, [m])])
    assert ha.tie_start
    assert hw_.tie_stop
    hw_.kind = 'q'
    ha.tie_start = hw_.tie_stop = False
    page.curves = [X.Curve(xa, 100, 144.4, 100, True)]
    X.attach_curves([(s, [m])])
    assert not hw_.tie_stop                                    # a quarter's window is only 2.5 wide
    # a curve outside the system is ignored
    page.curves = [X.Curve(xa, 5000, 140, 5000, True)]
    page.__dict__.pop('slurs', None)
    X.attach_curves([(s, [m])])
    assert 'slurs' not in page.__dict__


def test_attach_curves_tie_from_barline_into_volta_and_no_events():
    s, page = mk_system()
    hb = head(140, 100, 10)
    eb = note(140, [hb], onset=0)
    ex = note(50, [head(50, 100, 5)], onset=0)
    m = X.Measure(0, 100, 300, events=[ex, eb])
    page.curves = [X.Curve(104, 96, 140, 96, True)]            # starts 4 from the barline: tie stop only
    X.attach_curves([(s, [m, X.Measure(0, 300, 400)])])
    assert hb.tie_stop
    hb.tie_stop = False
    page.curves = [X.Curve(107, 96, 140, 96, True)]            # 7 from the barline: a slur candidate
    page.__dict__.pop('slurs', None)
    X.attach_curves([(s, [X.Measure(0, 100, 300, events=[ex, eb])])])
    assert not hb.tie_stop
    # no events at all: nothing happens
    s2, page2 = mk_system()
    page2.curves = [X.Curve(0, 96, 10, 96, True)]
    X.attach_curves([(s2, [X.Measure(0, 0, 10)])])
    assert 'slurs' not in page2.__dict__


def test_attach_curves_slur_picks_nearest_events_and_needs_onsets():
    s, page = mk_system()
    st = s.st[0]
    hs = [head(100, 100, 10), head(140, 90, 11), head(180, 100, 12)]
    es = [note(100, [hs[0]], 0), note(140, [hs[1]], 1), note(180, [hs[2]], 2)]
    bs = note(100, [head(100, 220, 3)], 0, staff=1)
    m = X.Measure(0, 0, 300, events=es + [bs])
    page.curves = [X.Curve(105, 100, 183, 100, True)]
    X.attach_curves([(s, [m])])
    assert page.slurs == [(es[0], es[2])]
    # a slur whose ends have no onset is dropped; the same event at both ends too
    es[2].onset = None
    page.slurs.clear()
    X.attach_curves([(s, [m])])
    assert page.slurs == []
    es[2].onset = Fr(2)
    page.curves = [X.Curve(100, 100, 101, 100, True)]
    X.attach_curves([(s, [m])])
    assert page.slurs == []
    # a pending slur is a bass-staff one: found by the staff of its middle
    page.curves = [X.Curve(100, 220, 120, 220, True)]
    X.attach_curves([(s, [m])])
    assert page.slurs == []


def test_attach_curves_tie_prefers_same_pitch_and_different_events():
    s, page = mk_system()
    st = s.st[0]
    xa = 100 + st.hw
    h1, h2 = head(100, 100, 10), head(100, 100 - st.sp / 2, 11)
    hb1, hb2 = head(140, 100, 10), head(140, 100 - st.sp / 2, 11)
    ea, eb = note(100, [h1, h2]), note(140, [hb1, hb2], onset=1)
    m = X.Measure(0, 0, 300, events=[ea, eb])
    page.curves = [X.Curve(xa, 100 - st.sp / 2, 140, 100 - st.sp / 2, True)]
    X.attach_curves([(s, [m])])
    assert h2.tie_start
    assert hb2.tie_stop
    assert not h1.tie_start
    assert not hb1.tie_stop
    # a tie to a head of the same event does not count
    h2.tie_start = hb2.tie_stop = False
    page2_s, page2 = mk_system()
    single = note(100, [head(100, 100, 10), head(103, 100, 10)])
    page2.curves = [X.Curve(xa, 100, 103, 100, True)]
    X.attach_curves([(page2_s, [X.Measure(0, 0, 300, events=[single])])])
    assert not any(h.tie_start for h in single.heads)


# ------------------------------------------------------------------ _lyric_words

def word(y, size=10.0):
    return SimpleNamespace(y=y, size=size)


def test_lyric_words_between_staves_and_in_system():
    s, page = mk_system()
    st0, st1 = s.st
    lo, hi = st0.bottom, st1.top
    inside = word((lo + hi) / 2)
    page.lyrics = [inside, word(lo), word(hi), word(lo - 1), word(hi + 1), word(lo + 0.01), word(hi - 0.01)]
    got = X._lyric_words(s)
    assert got == [inside, page.lyrics[5], page.lyrics[6]]
    # outside the system's own extent
    s.top, s.bottom = lo + 5, hi - 5
    assert X._lyric_words(s) == [inside]
    s.top, s.bottom = lo - 5, (lo + hi) / 2
    assert X._lyric_words(s) == [page.lyrics[5]]               # in_sys is half open: y < bottom


# ------------------------------------------------------------------ _number_lyric_rows

def test_number_lyric_rows_separate_rows():
    ws = [word(100), word(111.5), word(123)]
    ys, number, k = X._number_lyric_rows(ws)
    assert ys == [[100], [111.5], [123]]
    assert number == {0: 1, 1: 2, 2: 3}
    assert k == 3


def test_number_lyric_rows_shared_middle_row():
    ws = [word(100), word(106), word(112)]
    ys, number, k = X._number_lyric_rows(ws)
    assert number == {0: 1, 1: 0, 2: 2}
    assert k == 2
    # gaps of exactly 0.75 * 1.15 * fsz are not "close"
    g = 0.75 * 1.15 * 10.0
    ws = [word(100), word(100 + g + 0.2), word(100 + 2 * g + 0.4)]
    assert X._number_lyric_rows(ws)[1] == {0: 1, 1: 1 + 1, 2: 3}
    # only one gap close: both rows get their own numbers
    ws = [word(100), word(106), word(130)]
    assert X._number_lyric_rows(ws)[1] == {0: 1, 1: 2, 2: 3}
    ws = [word(100), word(124), word(130)]
    assert X._number_lyric_rows(ws)[1] == {0: 1, 1: 2, 2: 3}


def test_number_lyric_rows_clustering_uses_font_size_and_chain():
    ws = [word(100), word(103.4)]
    assert X._number_lyric_rows(ws)[0] == [[100.0, 103.4]]
    ws = [word(100), word(103.6)]
    assert len(X._number_lyric_rows(ws)[0]) == 2
    # a bigger font widens the tolerance: 0.35 * 20 = 7
    assert len(X._number_lyric_rows([word(100, 20), word(106.5, 20)])[0]) == 1
    # chained: each word is within the limit of the previous one
    ys, number, k = X._number_lyric_rows([word(100), word(103), word(106)])
    assert ys == [[100.0, 103.0, 106.0]]
    assert number == {0: 1}
    assert k == 1
    # the font size is the largest one
    assert len(X._number_lyric_rows([word(100, 5), word(106.5, 20)])[0]) == 1
    # rounding to 0.1 merges identical rows
    assert X._number_lyric_rows([word(100.01), word(100.04)])[0] == [[100.0]]
    # no words
    assert X._number_lyric_rows([]) == ([], {}, 0)
    # default font size 9.7 when there are no words, rows from a single word
    assert X._number_lyric_rows([word(50)]) == ([[50]], {0: 1}, 1)
