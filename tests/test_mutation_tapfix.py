"""Pinned behaviour of the tap repair (sjjrs/tap_fix.py) that the mutation run showed missing."""
import numpy as np
import pytest

from sjjrs import tap_fix as F


def line(qs, pid=1, verse=1):
    return {'mepsParagraphId': pid, 'verse': verse, 'notes': [{'q': q, 'text': f'n{i}'} for i, q in enumerate(qs)]}


def straight(qs, start=10.0, spq=0.5):
    return [start + spq * q for q in qs]


QS8 = [0, 1, 2, 3, 4, 5, 6, 7]


def test_fit_paragraph_uses_the_robust_sigma_and_refits_on_the_inliers():
    q = np.arange(10.0)
    noise = np.array([0.05, -0.05, 0.04, -0.06, 0.05, -0.05, 0.04, -0.06, 0.05, -0.05])
    t = 0.5 * q + noise
    slope, icpt, out, _ = F.fit_paragraph(q, t)
    assert F.theil_sen(q, t) == pytest.approx((slope, icpt))
    assert not out.any()
    t[5] += 0.35                                                                      # beyond 3.5 robust sigmas
    slope, icpt, out, _ = F.fit_paragraph(q, t)
    assert list(np.flatnonzero(out)) == [5]
    assert (slope, icpt) == pytest.approx((0.49727027027027015, 0.013243243243244116))


def test_a_single_outlier_triggers_the_least_squares_refit():
    q = np.arange(10.0)
    t = 0.5 * q
    t[5] += 1.0
    slope, icpt, out, _ = F.fit_paragraph(q, t)
    assert list(np.flatnonzero(out)) == [5]
    assert slope == pytest.approx(0.5)
    assert icpt == pytest.approx(0.0, abs=1e-9)


def test_local_predictions_accept_a_narrow_spread_and_go_on_after_a_gap():
    pred = F.local_predictions(np.array([0.0, 0.25, 0.5, 0.75]), np.array([0.0, 0.125, 0.25, 0.375]), np.ones(4, bool))
    assert pred == pytest.approx([0.0, 0.125, 0.25, 0.375], abs=1e-9)
    pred = F.local_predictions(np.arange(5.0), np.arange(5.0), np.array([1, 1, 0, 0, 1], bool))
    assert np.isnan(pred[0])
    assert np.isnan(pred[1])
    assert pred[2] == pytest.approx(2.0)
    assert pred[3] == pytest.approx(3.0)


def test_the_first_and_the_last_note_are_judged_more_leniently():
    q = np.arange(8.0)
    t = 0.5 * q
    for index, dev, found in ((7, 0.12, []), (0, 0.12, []), (3, 0.12, [3]), (3, 0.05, []), (0, 0.2, [1]), (7, 0.2, [6])):
        tt = t.copy()
        tt[index] += dev
        assert list(np.flatnonzero(F.find_outliers(q, tt)[0])) == found, (index, dev)


def test_inactive_notes_do_not_predict():
    q = np.arange(8.0)
    t = 0.5 * q
    t[2] += 1.0
    inactive = np.zeros(8, bool)
    inactive[2] = True
    out, pred, _ = F.find_outliers(q, t, inactive=inactive)
    assert not out.any()
    assert pred[2] == pytest.approx(1.0)


def test_three_strays_in_a_long_line_are_all_found():
    q = np.arange(12.0)
    t = 0.5 * q
    t[[2, 5, 8]] += [0.5, -0.6, 0.7]
    assert list(np.flatnonzero(F.find_outliers(q, t)[0])) == [2, 5, 8]


def test_a_stray_first_tap_is_corrected_against_the_line():
    taps = straight(QS8)
    taps[0] += 1.0
    fixed, fixes = F.fix_taps(taps, [line(QS8)])
    assert [(f['note_index'], f['kind']) for f in fixes] == [(0, 'corrected')]
    assert fixed[0] == pytest.approx(10.0)


def test_a_correction_too_close_to_a_neighbour_is_kept():
    qs = [0, 1, 2, 3, 4, 5, 6, 6.01]
    taps = straight(qs)
    taps[6] += 1.0                                                      # the line puts it 5 ms before the last note
    fixed, fixes = F.fix_taps(taps, [line(qs)])
    assert [(f['note_index'], f['kind']) for f in fixes] == [(6, 'kept')]
    assert fixed == taps
    qs = [0, 1, 2, 2.01, 4, 5, 6, 7]
    taps = straight(qs)
    taps[3] += 1.0                                                      # 5 ms after the previous note
    fixed, fixes = F.fix_taps(taps, [line(qs)])
    assert [(f['note_index'], f['kind']) for f in fixes] == [(3, 'kept')]
    assert fixed == taps


def test_the_third_paragraph_is_found_after_two_earlier_ones():
    lines = [line(QS8, 1), line(QS8, 2), line(QS8, 3)]
    taps = straight(QS8, 10.0) + straight(QS8, 30.0) + straight(QS8, 50.0)
    taps[16 + 3] += 0.6
    fixed, fixes = F.fix_taps(taps, lines)
    assert [(f['mepsParagraphId'], f['note_index']) for f in fixes] == [(3, 3)]
    assert fixed[19] == pytest.approx(51.5)


def test_a_short_paragraph_is_skipped_and_the_next_one_still_repaired():
    lines = [line([0, 1], 1), line(QS8, 2)]
    taps = straight([0, 1]) + straight(QS8, 30.0)
    taps[2 + 3] += 0.6
    fixed, fixes = F.fix_taps(taps, lines)
    assert [(f['mepsParagraphId'], f['kind']) for f in fixes] == [(1, 'skipped'), (2, 'corrected')]
    assert fixes[0]['note_index'] is None
    assert fixes[0]['text'] == ''
    assert fixes[0]['raw_s'] is None


def test_dtype_is_forced_to_float_for_unsigned_inputs():
    s, i = F.theil_sen(np.array([1, 2, 3], np.uint8), np.array([30, 20, 10], np.uint8))
    assert (s, i) == pytest.approx((-10.0, 40.0))
    assert F.theil_sen(np.array([3, 2, 1], np.uint8), np.array([1, 2, 3], np.uint8)) is None
    assert F._shape(np.array([5, 3, 1], np.uint8)).tolist() == [0.0, 0.5, 1.0]


def test_fit_paragraph_refit_conditions():
    # exactly two inliers still refit; the refit needs a spread in q (> 0, not > 1)
    s, i, out, _ = F.fit_paragraph([0, 0.5, 2, 3, 4], [0.5, 3.25, 1.0, 6.5, 2.0])
    assert (s, i) == pytest.approx((0.375, 0.416667), abs=1e-5)
    assert out.tolist() == [False, True, False, True, False]
    s, i, out, _ = F.fit_paragraph([0, 0.25, 0.5, 2], [3.0, 3.12, 3.25, 6.0])
    assert (s, i) == pytest.approx((0.5, 2.998333), abs=1e-5)
    assert out.tolist() == [False, False, False, True]
    # all inliers at one position: no refit (polyfit would be degenerate)
    q, t = [3, 3, 3, 2, 3], [9, 9, 9, -4, 0.5]
    s, i, _, _ = F.fit_paragraph(q, t)
    assert F.theil_sen(q, t) == pytest.approx((s, i))


def test_fit_paragraph_boundary_is_not_an_outlier(monkeypatch):
    d = F.MAD_K * F.MIN_SIGMA_S
    q = [0, 1, 2, 3, 4, 5]
    t = [0, 0, d, 0, 0, 10]
    s, i, out, _ = F.fit_paragraph(q, t)
    assert out.tolist() == [False] * 5 + [True]
    assert i == pytest.approx(d / 5)            # the tap exactly at the limit is an inlier of the refit
    monkeypatch.setattr(F.np, 'polyfit', lambda x, y, deg: (0.0, 0.0))
    out = F.fit_paragraph(q, t)[2]
    assert out.tolist() == [False] * 5 + [True]  # the re-judgement keeps it too


def test_find_outliers_three_usable_notes_and_dtypes():
    q, t = [0, 1, 1, 1, 3], [0.5, 1.0, 1.0, 0.5, 5.5]
    out, _, _ = F.find_outliers(q, t)
    assert out.dtype == bool
    assert out.tolist() == [False, False, False, True, False]
    out2, _, _ = F.find_outliers(q, t, [0, 0, 0, 1, 0])   # integer flags count as booleans
    assert out2.dtype == bool
    assert not out2[3]


def test_find_outliers_integer_inactive_flags_are_booleans():
    q = list(range(7))
    t = [0.0, 1.5, 4.0, 2.5, 5.0, 1.0, 3.0]
    out, _, _ = F.find_outliers(q, t, [0, 0, 1, 1, 1, 0, 0])
    assert out.tolist() == [False] * 7
