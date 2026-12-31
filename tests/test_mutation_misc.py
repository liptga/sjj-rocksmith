"""Boundary and exact-value tests that the mutation run showed missing (chords, tap_fix, plan, textmatch, tapcheck).
Each one pins a comparison, an index or a constant that a mutant could change."""
from fractions import Fraction as Fr

import numpy as np
import pytest

from sjjrs import chords as CH
from sjjrs import plan as P
from sjjrs import tap_fix
from sjjrs import tapcheck as TC
from sjjrs import textmatch as TM


# ----------------------------------------------------------------------------------------------- chords

def test_minor_major_seventh_keeps_the_capital_m():
    minor, tones = CH.parse_suffix('mM7')
    assert minor
    assert tones[11] == 'seventh'
    assert tones[3] == 'third'
    assert 10 not in tones
    assert CH.parse_suffix('m7')[1][10] == 'seventh'


def test_a_flat_six_is_not_a_sixth_chord():
    assert 9 not in CH.parse_suffix('b6')[1]
    assert CH.parse_suffix('6')[1][9] == 'color'


def test_make_spec_compares_pitch_classes_modulo_twelve():
    assert len(CH.make_spec(1, 13, '').levels) == 3
    assert len(CH.make_spec(13, 1, '').levels) == 3
    assert len(CH.make_spec(0, 7, '').levels) == 6


def test_best_capo_with_a_gain_equal_to_the_bias_keeps_the_capo():
    hard = [(CH.make_spec(r, r, s), 3.0) for r, s in ((6, ''), (11, ''), (1, 'm'), (8, 'm'))]
    capo, costs = CH.best_capo(hard)
    assert capo > 0
    assert CH.best_capo(hard, bias=costs[0] - costs[capo])[0] == capo


# ---------------------------------------------------------------------------------------------- tap_fix

def test_theil_sen_ignores_a_spread_of_exactly_the_epsilon():
    assert tap_fix.theil_sen([0.0, 1e-9], [0.0, 1.0]) is None


def test_shape_runs_from_zero_to_one():
    assert list(tap_fix._shape([1, 2, 4])) == pytest.approx([0, 1 / 3, 1])
    assert list(tap_fix._shape([10.0, 11.0])) == [0.0, 1.0]


def test_onsets_closer_than_the_epsilon_are_one_onset():
    notes = [{'q': 0.0}, {'q': tap_fix.Q_EPS}, {'q': 1.0}]
    assert [nt['q'] for nt in tap_fix.onset_notes(notes)] == [0.0, 1.0]
    assert tap_fix.expand_times([{'q': tap_fix.Q_EPS}], [{'q': 0.0}, {'q': 5.0}], [10.0, 20.0]) == [10.0]


def test_expand_times_stops_at_the_last_onset():
    assert tap_fix.expand_times([{'q': 5.0}], [{'q': 0.0}, {'q': 1.0}], [1.0, 2.0]) == [2.0]
    assert tap_fix.expand_times([{'q': 0.0}, {'q': 0.0}, {'q': 1.0}], [{'q': 0.0}, {'q': 1.0}], [1.0, 2.0]) == [1.0, 1.0, 2.0]


def test_drop_extra_tap_takes_the_first_of_two_equal_candidates():
    # two identical taps: removing either leaves the same line; the first index wins
    assert tap_fix.drop_extra_tap([0, 1, 2, 3], [0.0, 1.0, 1.0, 2.0, 3.0], []) == 1


def test_drop_extra_tap_follows_the_timing_of_the_sibling_lines():
    qs = [0, 1, 2, 3]
    sib = [20.0, 20.2, 20.6, 21.0]                                 # a line that is not played evenly
    mine = [10.0, 10.2, 10.25, 10.6, 11.0]
    assert tap_fix.drop_extra_tap(qs, mine, [sib]) == 2


def _para(pid, qs, with_text=True):
    return {'mepsParagraphId': pid, 'verse': 1, 'notes': [{'q': q, 'text': f'n{q}'} if with_text else {'q': q} for q in qs]}


def test_a_correction_reports_the_raw_and_the_fixed_tap():
    qs = [0, 1, 2, 3, 4, 5, 6, 7]
    taps = [10.0 + 0.5 * q for q in qs]
    taps[3] += 0.6
    fixed, fixes = tap_fix.fix_taps(taps, [_para(1, qs)])
    assert len(fixes) == 1
    assert fixes[0]['note_index'] == 3
    assert fixes[0]['kind'] == 'corrected'
    assert fixed[3] == pytest.approx(11.5)
    assert fixes[0]['text'] == 'n3'
    assert fixes[0]['raw_s'] == taps[3]
    assert fixes[0]['diff_s'] == pytest.approx(fixed[3] - taps[3])


def test_a_note_without_text_is_reported_with_an_empty_text():
    qs = [0, 1, 2, 3, 4, 5, 6, 7]
    taps = [10.0 + 0.5 * q for q in qs]
    taps[3] += 0.6
    _, fixes = tap_fix.fix_taps(taps, [_para(1, qs, with_text=False)])
    assert fixes[0]['text'] == ''


def test_taps_of_later_paragraphs_are_counted_from_the_end_of_the_earlier_ones():
    qs = [0, 1, 2, 3, 4, 5, 6, 7]
    first = [10.0 + 0.5 * q for q in qs]
    second = [30.0 + 0.5 * q for q in qs]
    second[4] += 0.7
    fixed, fixes = tap_fix.fix_taps(first + second, [_para(1, qs), _para(2, qs)])
    assert [(f['mepsParagraphId'], f['note_index']) for f in fixes] == [(2, 4)]
    assert fixed[:8] == first
    assert fixed[12] == pytest.approx(32.0)


# ------------------------------------------------------------------------------------------------- plan

def test_time_at_extrapolates_with_the_first_and_the_last_beat_interval():
    plan = P.Plan([], np.array([0.0, 2.0, 4.0]), np.array([1.0, 5.0, 9.0]), 20.0)
    assert float(plan.time_at(-1.0)) == pytest.approx(-1.0)
    assert float(plan.time_at(5.0)) == pytest.approx(11.0)
    assert float(plan.time_at(1.0)) == pytest.approx(3.0)
    skew = P.Plan([], np.array([1.0, 3.0, 4.0]), np.array([2.0, 4.0, 9.0]), 20.0)       # slopes 1 then 5
    assert float(skew.time_at(0.0)) == pytest.approx(1.0)
    assert float(skew.time_at(5.0)) == pytest.approx(14.0)


def test_perf_pos_counts_from_the_segment_start():
    seg = P.Segment('verse', Fr(4), Fr(8), 1, pos=10.0)
    plan = P.Plan([seg], np.array([0.0, 1.0]), np.array([0.0, 1.0]), 5.0)
    assert plan.perf_pos(0, Fr(6)) == 12.0
    assert plan.perf_pos(0, 4) == 10.0


# --------------------------------------------------------------------------------------------- textmatch

def test_normalize_words_only_strips_a_leading_verse_number():
    assert TM.normalize_words('12. Xerxes') == ['xerxes']
    assert TM.normalize_words('1) Oh, hand—good') == ['oh', 'hand', 'good']
    assert TM.normalize_words('"Xavier!"') == ['xavier']


# ----------------------------------------------------------------------------------------------- tapcheck

def clicks(times, sr=22050, dur=6.0):
    y = np.zeros(int(sr * dur), np.float32)
    for t in times:
        i = int(t * sr)
        y[i:i + 200] = np.hanning(200).astype(np.float32) * np.sin(np.arange(200) * 0.5)
    return y


def test_onset_peaks_find_the_clicks():
    times = [0.5, 1.0, 2.0, 2.5, 4.0]
    pk = TC.onset_peaks(clicks(times))
    assert len(pk) == len(times)
    assert np.allclose(pk, times, atol=0.06)


def test_onset_hits_edges():
    pk = np.array([0.0, 1.0, 2.0])
    assert TC.onset_hits(pk, [0.0, 1.0, 2.0])[0] == 100
    assert TC.onset_hits(pk, [0.05])[0] == 0                         # exactly tol away is a miss
    assert TC.onset_hits(np.array([1.0]), [1.0]) == (0, 0)
    assert TC.onset_hits(pk, []) == (0, 0)
    assert TC.onset_hits(np.array([0.0, 1.0]), [0.0, 1.0])[0] == 100     # two peaks are enough


def test_best_shift_edges():
    pk = np.array([0.0, 1.0, 2.0, 3.0])
    assert TC.best_shift(np.array([1.0]), [1.0]) is None
    assert TC.best_shift(pk, []) is None
    assert TC.best_shift(np.array([0.0, 1.0]), [0.0, 1.0])[1:] == (100, 100)          # two peaks are enough
    assert TC.best_shift(pk, [0.03, 1.03])[2] == 0                 # exactly tol away at zero shift is no hit
    shift, hit, zero = TC.best_shift(pk, [0.1, 1.1, 2.1, 3.1])
    assert hit == 100
    assert zero == 0
    assert -0.13 <= shift <= -0.07


def test_active_start_is_the_first_loud_frame():
    sr = TC.SR
    y = np.zeros(sr * 3, np.float32)
    y[sr:] = 0.5 * np.sin(np.arange(2 * sr) * 0.1)
    assert 0.9 <= TC.active_start(y) <= 1.0
    assert TC.active_start(np.zeros(sr, np.float32)) == 0.0
