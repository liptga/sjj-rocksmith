"""The performance plan from tapped note times (sjjrs/tapsync.py)."""
import copy
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import synthetic_taps

from sjjrs import tapsync as TS
from sjjrs.tap_fix import onset_lines


def with_onsets(pn):
    pn = copy.deepcopy(pn)
    for ln, ul in zip(pn['lines'], onset_lines(pn['lines'])):
        ln['onsets'] = ul['notes']
    return pn


def build(song, **kw):
    pn, taps = synthetic_taps(song, **kw.pop('tap_kw', {}))
    pn = with_onsets(pn)
    return pn, taps, TS.plan_from_taps(song, pn, taps, kw.pop('duration', 60.0), kw.pop('audio_start', 0.0))


def test_line_tempo():
    assert TS.line_tempo([(0, 1.0), (2, 2.0)]) == 0.5
    assert TS.line_tempo([(0, 1.0)]) is None
    assert TS.line_tempo([(1, 1.0), (1, 2.0)]) is None
    assert TS.line_tempo([(0, 0.0), (1, 9.0)]) is None                # 9 s per quarter is not a tempo


def test_line_tempo_checks_the_spread_between_the_first_and_the_last_knot():
    # a middle knot (index 1) that would wrongly look like "no spread" must not short-circuit the real check
    assert TS.line_tempo([(5, 0.0), (1, 9.0), (10, 1.0)]) == pytest.approx(0.2)


def test_the_grid_passes_through_every_tap(song):
    pn, taps, plan = build(song)
    verse_segs = [s for s in plan.segments if s.kind == 'verse']
    assert [s.verse for s in verse_segs] == [1, 2]
    got = []
    for ln in pn['lines']:
        seg = verse_segs[ln['verse'] - 1]
        got += [float(plan.time_at(seg.pos + o['q'])) for o in ln['onsets']]
    assert got == pytest.approx(taps, abs=1e-6)
    assert np.all(np.diff(plan.times) > 0)


def test_the_gap_between_verses_runs_linearly_to_the_next_first_note(song):
    pn, taps, plan = build(song, tap_kw={'gap': 6.0})
    v1, v2 = [s for s in plan.segments if s.kind == 'verse']
    t_end = float(plan.time_at(v2.pos))
    t_first_of_v2 = float(plan.time_at(v2.pos))                       # the first note of verse 2 sits at q 0
    assert t_first_of_v2 == pytest.approx(3.0 + 16 * 0.5 + 6.0)
    assert plan.report['gaps']
    assert plan.report['gaps'][0] > 5.0
    assert t_end > float(plan.time_at(v1.pos + 15))


def test_a_long_gap_is_reported_as_a_possible_interlude(song):
    _, _, plan = build(song, tap_kw={'gap': 20.0})
    assert any('interlude' in m for m in plan.report['log'])
    _, _, short = build(song, tap_kw={'gap': 1.0})
    assert short.report['log'] == []


def test_an_intro_is_added_when_the_recording_starts_with_music(song):
    _, _, plan = build(song, tap_kw={'t0': 12.0}, audio_start=0.5)
    intro = plan.segments[0]
    assert intro.kind == 'intro'
    assert intro.muted
    assert intro.b == song.length
    assert intro.length >= 4
    assert intro.pos == 0.0
    assert plan.segments[1].pos == pytest.approx(intro.length)
    assert float(plan.time_at(intro.length)) == pytest.approx(12.0)   # the verse starts where the first tap is
    assert float(plan.time_at(0.0)) >= 0.5 - 0.5 * 0.5 - 1e-6          # the intro does not start before the music


def test_no_intro_when_the_first_note_comes_right_away(song):
    _, _, plan = build(song, tap_kw={'t0': 1.0}, audio_start=0.5)
    assert [s.kind for s in plan.segments] == ['verse', 'verse']


def test_the_intro_ends_with_the_pickup_of_the_verse(pickup_song):
    _, _, plan = build(pickup_song, tap_kw={'t0': 14.0}, audio_start=0.0)
    assert plan.segments[0].kind == 'intro'
    assert plan.segments[0].b == pickup_song.length


def test_a_song_with_repeat_signs_is_one_verse_segment(repeat_song):
    pn, taps, plan = build(repeat_song, tap_kw={'verses': 1, 't0': 0.5})
    assert [s.kind for s in plan.segments] == ['verse']
    assert plan.report['n_verses'] == 1
    assert plan.segments[0].b == repeat_song.length
    assert plan.segments[0].verse == 1                                # the one group's own number, not some other one


def test_a_repeat_song_merges_every_real_verse_into_the_one_group(repeat_song):
    # synthesize taps for BOTH real verses (not forced to verses=1): their lines carry different ln['verse']
    # numbers, but a repeat song must still collapse them all into a single group keyed 1
    pn, taps = synthetic_taps(repeat_song)
    assert {ln['verse'] for ln in pn['lines']} == {1, 2}               # the source data really is mixed
    pn = with_onsets(pn)
    groups = TS.collect_knots(repeat_song, pn, taps)
    assert [g for g, _ in groups] == [1]
    assert sum(len(ln['knots']) for _, lines in groups for ln in lines) == len(taps)


def test_report_summarises_the_taps_and_the_tempo(song):
    pn, taps = synthetic_taps(song, spq=0.5)
    fixes = [{'kind': 'corrected'}, {'kind': 'corrected'}, {'kind': 'ritardando?'}]
    plan = TS.plan_from_taps(song, with_onsets(pn), taps, 60.0, 0.0, fixes)
    r = plan.report
    assert r['source'] == 'taps'
    assert r['n_taps'] == len(taps)
    assert r['n_verses'] == 2
    assert r['tap_fixes'] == {'corrected': 2, 'removed': 0, 'ritardando?': 1, 'kept': 0, 'skipped': 0}
    assert r['bpm_median'] == 120.0
    assert r['bpm_p10_p90'] == (120.0, 120.0)
    assert len(r['verse_spans']) == 2
    assert r['verse_spans'][0][0] == 3.0


def test_wrong_tap_count_is_an_error(song):
    pn, taps = synthetic_taps(song)
    onsets = with_onsets(pn)
    with pytest.raises(ValueError, match='taps for'):
        TS.plan_from_taps(song, onsets, taps[:-1], 60.0)


def test_no_taps_is_an_error(song):
    with pytest.raises(ValueError, match='no tapped'):
        TS.plan_from_taps(song, {'lines': []}, [], 60.0)


def test_taps_that_go_backwards_are_an_error(song):
    pn, taps = synthetic_taps(song)
    taps = list(taps)
    taps[5], taps[6] = taps[6], taps[5]
    onsets = with_onsets(pn)
    with pytest.raises(ValueError, match='do not increase'):
        TS.plan_from_taps(song, onsets, taps, 60.0)


# ------------------------------------------------------------------------------------------- exact values

def scale_lines(pn, taps, factors):
    """taps with line k stretched by factors[k] around its own first tap (a different tempo per line)."""
    out, k = [], 0
    for ln, f in zip(pn['lines'], factors):
        n = len(ln['onsets'])
        seg = taps[k:k + n]
        out += [seg[0] + (t - seg[0]) * f for t in seg]
        k += n
    return out


def test_line_tempo_accepts_exactly_the_limits():
    assert TS.line_tempo([(0, 0.0), (1, TS.MIN_SPQ)]) == pytest.approx(TS.MIN_SPQ)
    assert TS.line_tempo([(0, 0.0), (1, TS.MAX_SPQ)]) == pytest.approx(TS.MAX_SPQ)


def test_knot_times_extrapolate_with_the_given_tempi():
    f = TS._knot_times([(0.0, 10.0), (2.0, 11.0), (4.0, 13.0)], 0.25, 2.0)
    assert list(f([-4.0, 0.0, 1.0, 4.0, 6.0])) == pytest.approx([9.0, 10.0, 10.5, 13.0, 17.0])


def test_a_line_without_onsets_is_skipped(song):
    pn, taps = synthetic_taps(song)
    pn = with_onsets(pn)
    pn['lines'].insert(1, {'verse': 1, 'q1': 3.0})                    # no 'onsets' key at all
    pn['lines'].insert(2, {'verse': 1, 'q1': 3.0, 'onsets': []})
    groups = TS.collect_knots(song, pn, taps)
    assert [g for g, _ in groups] == [1, 2]
    assert sum(len(ln['knots']) for _, ls in groups for ln in ls) == len(taps)


def fake_song(length, starts, ts=(4, 4)):
    from fractions import Fraction as Fr
    return SimpleNamespace(length=Fr(length), measures=[SimpleNamespace(start=Fr(s), ts=ts) for s in starts])


def test_the_intro_is_the_longest_stretch_that_fits_before_the_first_note():
    song = fake_song(16, [0, 4, 8, 12])
    # 5.75 s before the verse at 0.5 s per quarter: 12 quarters would start at -0.25 s, exactly half a quarter
    # before the audible start - still allowed; 16 quarters would not
    seg = TS.intro_segment(song, 5.75, 0.5, 0.0)
    assert (seg.kind, seg.a, seg.b, seg.verse, seg.muted) == ('intro', 4, 16, 0, True)
    assert TS.intro_segment(song, 5.7, 0.5, 0.0).a == 8
    assert TS.intro_segment(song, 100.0, 0.5, 0.0).a == 0


def test_a_short_lead_in_gets_no_intro_but_three_quarters_of_a_bar_does():
    assert TS.intro_segment(fake_song(16, [0, 4, 8, 12]), 1.0, 0.5, 0.0) is None
    assert TS.intro_segment(fake_song(16, [13]), 50.0, 0.5, 0.0).a == 13           # 3 quarters = 0.75 of a 4/4 bar
    assert TS.intro_segment(fake_song(16, [14]), 50.0, 0.5, 0.0) is None
    assert TS.intro_segment(fake_song(16, [16]), 50.0, 0.5, 0.0) is None           # a measure that starts at the end


def onsets(qs):
    return [{'q': q, 'pitches': [60], 'text': 'x'} for q in qs]


def test_verse_zero_time_subtracts_the_first_notes_own_score_offset(song):
    # the first sung note sits at q=5, not q=0: t_verse0 must be computed back from THAT offset, which is
    # only observable through where the automatic intro is allowed to start
    pn = {'lines': [{'verse': 1, 'mepsParagraphId': 1, 'q1': 8.0, 'onsets': onsets([5, 6, 7, 8])}]}
    taps = [10.0, 10.5, 11.0, 11.5]                                   # spq = 0.5, so t_verse0 = 10.0 - 5*0.5 = 7.5
    plan = TS.plan_from_taps(song, pn, taps, 60.0, 0.0)
    assert plan.segments[0].kind == 'intro'
    assert plan.segments[0].a == 4


def test_verse_span_start_time_rounds_to_two_decimals(song):
    pn = {'lines': [{'verse': 1, 'mepsParagraphId': 1, 'q1': 2.0, 'onsets': onsets([0, 1, 2])}]}
    taps = [3.006, 3.506, 4.006]
    plan = TS.plan_from_taps(song, pn, taps, 60.0, 0.0)
    assert plan.report['verse_spans'][0][0] == 3.01


def test_the_gap_uses_the_next_groups_own_first_tap(song):
    lines = [{'verse': 1, 'mepsParagraphId': 1, 'q1': 3.0, 'onsets': onsets([0, 1, 2, 3])},
              {'verse': 2, 'mepsParagraphId': 2, 'q1': 8.0, 'onsets': onsets([5, 6, 7, 8])},
              {'verse': 3, 'mepsParagraphId': 3, 'q1': 3.0, 'onsets': onsets([0, 1, 2, 3])}]
    taps = [100.0, 100.5, 101.0, 101.5, 200.0, 200.5, 201.0, 201.5, 300.0, 300.5, 301.0, 301.5]
    plan = TS.plan_from_taps(song, {'lines': lines}, taps, 400.0, 0.0)
    # the gap after verse 1 must be measured against verse 2's first tap (200.0), not verse 3's (300.0)
    assert plan.report['gaps'] == [98.5, 98.5]


def test_the_hold_guard_uses_the_next_verses_own_position_and_offset(song):
    lines = [{'verse': 1, 'mepsParagraphId': 1, 'q1': 16.0, 'onsets': onsets([12, 13, 14, 15])},
              {'verse': 2, 'mepsParagraphId': 2, 'q1': 5.0, 'onsets': onsets([2, 3, 4, 5])},
              {'verse': 3, 'mepsParagraphId': 3, 'q1': 3.0, 'onsets': onsets([0, 1, 2, 3])}]
    taps = [1.0, 1.5, 2.0, 2.5, 30.0, 30.5, 31.0, 31.5, 60.0, 60.5, 61.0, 61.5]
    plan = TS.plan_from_taps(song, {'lines': lines}, taps, 400.0, 0.5)
    assert plan.report['gaps'] == [27.0, 28.5]


def test_the_hold_guard_uses_the_next_verses_own_group_not_the_last_one(song):
    lines = [{'verse': 1, 'mepsParagraphId': 1, 'q1': 16.0, 'onsets': onsets([12, 13, 14, 15])},
              {'verse': 2, 'mepsParagraphId': 2, 'q1': 3.0, 'onsets': onsets([0, 1, 2, 3])},
              {'verse': 3, 'mepsParagraphId': 3, 'q1': 3.0, 'onsets': onsets([0, 1, 2, 3])}]
    taps = [1.0, 1.5, 2.0, 2.5, 30.0, 30.5, 31.0, 31.5, 60.0, 60.5, 61.0, 61.5]
    plan = TS.plan_from_taps(song, {'lines': lines}, taps, 400.0, 0.5)
    assert plan.report['gaps'] == [27.5, 28.5]


def test_the_hold_time_fails_short_without_the_right_lines_index(song):
    # exactly one line per verse: a hold that reaches for a SECOND line of the verse must not exist to reach for
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=6.0, lines_per_verse=1)
    pn = with_onsets(pn)
    plan = TS.plan_from_taps(song, pn, taps, 60.0)
    assert plan.report['gaps'] == [6.5]


def test_the_hold_uses_the_tempo_of_the_verses_own_last_line(song):
    lines = [{'verse': 1, 'mepsParagraphId': 1, 'q1': 4.0, 'onsets': onsets([0, 1, 2, 3])},
              {'verse': 1, 'mepsParagraphId': 2, 'q1': 9.0, 'onsets': onsets([4, 5, 6, 7])},
              {'verse': 2, 'mepsParagraphId': 3, 'q1': 9.0, 'onsets': onsets([5, 6, 7, 8])}]
    taps = [10.0, 10.5, 11.0, 11.5, 12.0, 12.3, 12.6, 12.9, 50.0, 50.5, 51.0, 51.5]
    plan = TS.plan_from_taps(song, {'lines': lines}, taps, 200.0, 0.0)
    assert plan.report['gaps'] == [36.5]


def test_exact_gap_and_report_values(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=6.0)
    pn = with_onsets(pn)
    plan = TS.plan_from_taps(song, pn, taps, 60.0, 0.123)
    v1, v2 = [s for s in plan.segments if s.kind == 'verse']
    assert float(plan.time_at(v1.pos + 15)) == pytest.approx(10.5)
    assert float(plan.time_at(v2.pos)) == pytest.approx(17.0)
    r = plan.report
    # the last note ends where the verse ends: nothing is held, the gap runs from the last tap (10.5) to 17.0;
    # 6.5 s is exactly the limit (one quarter + three bars at 0.5 s): not an interlude
    assert r['gaps'] == [6.5]
    assert r['log'] == []
    assert r['verse_spans'] == [(3.0, 10.5), (17.0, 24.5)]
    assert r['audio_start'] == 0.12
    assert r['bpm_median'] == 120.0
    assert TS.plan_from_taps(song, pn, taps, 60.0).report['audio_start'] == 0.0


def test_the_last_note_of_a_verse_is_held_when_the_verse_has_room_after_it(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=6.0)
    pn = with_onsets(pn)
    pn['lines'][1]['q1'] = 15.5                                       # the last note of verse 1 lasts half a quarter
    plan = TS.plan_from_taps(song, pn, taps, 60.0)
    v1, v2 = [s for s in plan.segments if s.kind == 'verse']
    assert float(plan.time_at(v1.pos + 15.5)) == pytest.approx(10.75)
    assert plan.report['gaps'] == [6.25]
    assert plan.report['log'] == []


def test_a_gap_just_over_the_limit_is_reported(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=6.2)
    plan = TS.plan_from_taps(song, with_onsets(pn), taps, 60.0)
    assert plan.report['gaps'] == [6.7]
    assert 'after verse 1' in plan.report['log'][0]


def test_the_tempo_percentiles_come_from_the_tempo_of_every_line(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=3.0)
    pn = with_onsets(pn)
    taps = scale_lines(pn, taps, [1.0, 1.2, 0.8, 0.9])
    plan = TS.plan_from_taps(song, pn, taps, 60.0)
    bpm = np.array([60 / s for s in (0.5, 0.6, 0.4, 0.45)])
    assert plan.report['bpm_p10_p90'] == (round(float(np.percentile(bpm, 10)), 1), round(float(np.percentile(bpm, 90)), 1))
    assert plan.report['bpm_median'] == round(60 / float(np.median([0.5, 0.6, 0.4, 0.45])), 1)


def test_the_ends_use_the_tempo_of_the_first_and_of_the_last_line(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=3.0)
    pn = with_onsets(pn)
    taps = scale_lines(pn, taps, [0.8, 1.0, 1.0, 1.25])
    plan = TS.plan_from_taps(song, pn, taps, 60.0, 5.0)                  # no intro: 3 s lead-in is short for a bar
    v1, v2 = [s for s in plan.segments if s.kind == 'verse']
    assert float(plan.time_at(v1.pos - 2)) == pytest.approx(3.0 - 2 * 0.4)
    last = pn['lines'][-1]['onsets'][-1]['q']
    assert float(plan.time_at(v2.pos + last + 2)) == pytest.approx(taps[-1] + 2 * 0.625)


def test_lines_with_a_single_onset_fall_back_to_half_a_second_per_quarter(song):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=3.0, lines_per_verse=16)
    plan = TS.plan_from_taps(song, with_onsets(pn), taps, 60.0, 0.0)
    assert plan.report['bpm_median'] == 120.0
    assert plan.report['bpm_p10_p90'] == (0.0, 0.0)


def test_the_error_messages_name_the_problem(song):
    with pytest.raises(ValueError, match='^no tapped note onsets: nothing to build the plan from$'):
        TS.plan_from_taps(song, {'lines': []}, [], 60.0)
    pn, taps = synthetic_taps(song)
    onsets = with_onsets(pn)
    bad_taps = [taps[0]] + [taps[0]] + taps[2:]
    with pytest.raises(ValueError, match='tapped times do not increase with the score position near position'):
        TS.plan_from_taps(song, onsets, bad_taps, 60.0)
