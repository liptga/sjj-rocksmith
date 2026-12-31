"""Mutation step 191: boundaries and exact values of sjjrs/tapsync.py (synthetic songs, no data/)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import numpy as np
import pytest

from sjjrs import tapsync as TS


def plan_song(length, starts, tss):
    return SimpleNamespace(length=Fr(length), has_repeat=False,
                           measures=[SimpleNamespace(start=Fr(s), ts=ts) for s, ts in zip(starts, tss)])


def onsets(qs):
    return [{'q': q, 'pitches': [60], 'text': 'x'} for q in qs]


def two_verses(q_last, q1, first_taps, t_next):
    """Two verses with onsets 0..q_last (q1 = end of the last note); verse 2 starts at t_next."""
    lines = [{'verse': v, 'mepsParagraphId': v, 'q1': q1, 'onsets': onsets(range(q_last + 1))} for v in (1, 2)]
    return {'lines': lines}, first_taps + [t_next + (t - first_taps[0]) for t in first_taps]


T4 = [1.0, 1.5, 2.0, 2.5]


def test_a_later_measure_can_still_be_the_intro_after_a_too_short_one():
    # the first measure has a 24-quarter "bar": 16 quarters are less than 0.75 of it, the next one is fine
    song = SimpleNamespace(length=Fr(16), measures=[SimpleNamespace(start=Fr(0), ts=(24, 4)),
                                                    SimpleNamespace(start=Fr(12), ts=(4, 4))])
    assert TS.intro_segment(song, 50.0, 0.5, 0.0).a == 12


def test_knot_times_return_floats_for_exact_fractions():
    out = TS._knot_times([(0.0, 10.0), (2.0, 11.0)], 0.25, 2.0)([Fr(-4), Fr(1), Fr(3)])
    assert out.dtype == np.float64
    assert [float(x) for x in out] == pytest.approx([9.0, 10.5, 13.0])


def test_the_interlude_limit_uses_the_bar_of_the_first_measure():
    # 7 s gap over 5 quarters: the limit is (5 + 3 bars) * 0.5 s = 5.5 s for a 2/4 first bar, 8.5 s for 4/4
    pn, taps = two_verses(3, 3, T4, 9.5)
    short_bar = plan_song(8, [0, 4], [(2, 4), (4, 4)])
    assert any('interlude' in m for m in TS.plan_from_taps(short_bar, pn, taps, 60.0).report['log'])
    long_bar = plan_song(8, [0, 4], [(4, 4), (2, 4)])
    assert TS.plan_from_taps(long_bar, pn, taps, 60.0).report['log'] == []


def test_the_held_note_counts_towards_the_interlude_limit_and_gaps_round_to_hundredths():
    # the last note (q 3..4) is held one quarter: t_end 3.0 s, gap 8.504 s over 4 quarters, limit (4 + 12) * 0.5
    song = plan_song(8, [0, 4], [(4, 4), (4, 4)])
    pn, taps = two_verses(3, 4, T4, 11.504)
    r = TS.plan_from_taps(song, pn, taps, 60.0).report
    assert r['gaps'] == [8.5]
    assert r['log'] == ['gap of 8.5 s after verse 1: an instrumental interlude?']


def test_the_hold_needs_fifty_milliseconds_of_room_before_the_next_verse():
    song = plan_song(8, [0, 4], [(4, 4), (4, 4)])           # the held note would end at t = 3.0 s
    gaps = {}
    for t_next in (3.05, 3.02, 3.5):                        # 3.05 - 0.05 == 3.0 exactly
        pn, taps = two_verses(3, 4, T4, t_next)
        gaps[t_next] = TS.plan_from_taps(song, pn, taps, 60.0).report['gaps']
    assert gaps == {3.05: [0.55], 3.02: [0.52], 3.5: [0.5]}


def test_a_hold_that_would_end_at_the_next_verse_position_is_dropped():
    song = plan_song(8, [0, 4], [(4, 4), (4, 4)])
    pn, taps = two_verses(4, 8 - 1e-6, T4 + [3.0], 20.0)    # 4 + 3.999999 == 8 - 1e-6 exactly
    assert TS.plan_from_taps(song, pn, taps, 60.0).report['gaps'] == [17.0]


def test_equal_or_almost_equal_score_positions_are_an_error():
    song = plan_song(8, [0, 4], [(4, 4), (4, 4)])
    pn = {'lines': [{'verse': 1, 'mepsParagraphId': 1, 'q1': 3.0, 'onsets': onsets([0, 1, 1, 2])}]}
    with pytest.raises(ValueError, match=r'near position 1\.00 \(2\.000 s -> 3\.000 s\); check the tap file'):
        TS.plan_from_taps(song, pn, [1.0, 2.0, 3.0, 4.0], 60.0)
    pn = {'lines': [{'verse': 1, 'mepsParagraphId': 1, 'q1': 3.0, 'onsets': onsets([0, 1, 1 + 1e-9, 2])}]}
    with pytest.raises(ValueError, match='do not increase'):
        TS.plan_from_taps(song, pn, [1.0, 2.0, 3.0, 4.0], 60.0)


def test_positions_are_rounded_to_six_digits_and_segment_starts_to_three():
    song = plan_song(Fr(80004, 10000), [0], [(4, 4)])
    lines = [{'verse': v, 'mepsParagraphId': v, 'q1': 3.0, 'onsets': onsets([0, 0.1234567, 1, 2, 3])}
             for v in (1, 2)]
    taps = [1.0, 1.06, 1.5, 2.0, 2.5, 20.0, 20.06, 20.5, 21.0, 21.5]
    plan = TS.plan_from_taps(song, {'lines': lines}, taps, 60.0)
    assert np.any(plan.pos == 0.123457)
    assert not np.any(plan.pos == 0.1234567)
    assert float(plan.time_at(0.123457)) == pytest.approx(1.06)
    # the rounded knot position keeps its tap time exactly (interpolation at 0.123457 would be 1.06 + ~1e-7)
    assert float(plan.times[plan.pos == 0.123457][0]) == 1.06
    assert plan.report['segments'] == [('verse', 0.0, 8.0004, 1, 0.0), ('verse', 0.0, 8.0004, 2, 8.0)]
    assert np.isclose(plan.pos, 9.0004).any()
