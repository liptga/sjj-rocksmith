"""Repair of stray hand-tapped onsets (sjjrs/tap_fix.py)."""
import numpy as np
import pytest

from sjjrs import tap_fix


def line(qs, pid=1, verse=1):
    return {'mepsParagraphId': pid, 'verse': verse,
            'notes': [{'q': q, 'pitches': [60], 'text': f'n{i}'} for i, q in enumerate(qs)]}


QS = [0, 1, 2, 3, 4, 6, 7, 8]


def clean(qs=QS, start=10.0, spq=0.5):
    return [start + spq * q for q in qs]


def test_theil_sen_exact_line():
    slope, icpt = tap_fix.theil_sen([0, 1, 2, 3], [1.0, 1.5, 2.0, 2.5])
    assert slope == 0.5
    assert icpt == 1.0


def test_theil_sen_without_spread_is_none():
    assert tap_fix.theil_sen([2, 2, 2], [1, 2, 3]) is None
    assert tap_fix.fit_paragraph([2, 2, 2, 2], [1, 2, 3, 4]) is None


def test_clean_taps_are_untouched():
    taps = clean()
    fixed, fixes = tap_fix.fix_taps(taps, [line(QS)])
    assert fixed == taps
    assert fixes == []


def test_small_jitter_is_untouched():
    rng = np.random.default_rng(1)
    taps = list(np.array(clean()) + rng.uniform(-0.03, 0.03, len(QS)))
    fixed, fixes = tap_fix.fix_taps(taps, [line(QS)])
    assert fixed == taps
    assert fixes == []


def test_stray_tap_is_pulled_onto_the_line():
    taps = clean()
    taps[3] += 0.35
    fixed, fixes = tap_fix.fix_taps(taps, [line(QS)])
    assert abs(fixed[3] - clean()[3]) < 0.01
    assert [f['kind'] for f in fixes] == ['corrected']
    f = fixes[0]
    assert f['note_index'] == 3
    assert f['text'] == 'n3'
    assert abs(f['diff_s'] + 0.35) < 0.01
    assert fixed[:3] == taps[:3]
    assert fixed[4:] == taps[4:]


def test_late_last_note_is_only_reported():
    taps = clean()
    taps[-1] += 0.4
    fixed, fixes = tap_fix.fix_taps(taps, [line(QS)])
    assert fixed == taps
    assert [(f['kind'], f['note_index']) for f in fixes] == [('ritardando?', len(QS) - 1)]


def test_early_last_note_is_corrected():
    taps = clean()
    taps[-1] -= 0.4
    fixed, fixes = tap_fix.fix_taps(taps, [line(QS)])
    assert abs(fixed[-1] - clean()[-1]) < 0.01
    assert fixes[0]['kind'] == 'corrected'


def test_short_paragraph_is_skipped():
    fixed, fixes = tap_fix.fix_taps([1.0, 1.5, 9.0], [line([0, 1, 2])])
    assert fixed == [1.0, 1.5, 9.0]
    assert [f['kind'] for f in fixes] == ['skipped']


def test_correction_that_would_break_the_order_is_kept_as_is():
    qs = [0, 1, 2, 3, 4, 5, 6, 7]
    taps = [10.0 + 0.5 * q for q in qs]
    taps[2], taps[3] = 12.0, 10.2     # two swapped strays: moving either onto the line crosses the other
    fixed, fixes = tap_fix.fix_taps(taps, [line(qs)])
    assert fixed == taps
    assert [f['kind'] for f in fixes] == ['kept', 'kept']


def test_every_paragraph_is_judged_on_its_own():
    a, b = clean(), clean(start=30.0, spq=0.8)
    b[2] += 0.5
    fixed, fixes = tap_fix.fix_taps(a + b, [line(QS, pid=1), line(QS, pid=2)])
    assert fixed[:len(QS)] == a
    assert [f['mepsParagraphId'] for f in fixes] == [2]
    assert abs(fixed[len(QS) + 2] - clean(start=30.0, spq=0.8)[2]) < 0.01


def test_onset_notes_merge_same_position():
    notes = line([0, 1, 1, 2, 2, 3])['notes']
    assert [n['q'] for n in tap_fix.onset_notes(notes)] == [0, 1, 2, 3]
    ulines = tap_fix.onset_lines([line([0, 0, 1])])
    assert len(ulines[0]['notes']) == 2


def test_expand_times_gives_shared_onsets_the_same_time():
    notes = line([0, 1, 1, 2])['notes']
    onsets = tap_fix.onset_notes(notes)
    assert tap_fix.expand_times(notes, onsets, [5.0, 6.0, 7.0]) == [5.0, 6.0, 6.0, 7.0]


def test_stray_tap_before_a_ritardando_is_found():
    """Song 3, the last line of a verse: the line slows down at its end, which bends one global line and
    hid the late tap of "Is" (279 ms from it, below 3.5 robust sigmas); against its neighbours it stands out."""
    qs = [88.5, 89.0, 90.0, 90.5, 91.0, 93.0, 94.0, 95.0]
    taps = [182.857, 183.261, 184.063, 184.518, 184.953, 187.076, 187.653, 188.648]
    fixed, fixes = tap_fix.fix_taps(taps, [line(qs)])
    assert [(f['note_index'], f['kind']) for f in fixes] == [(5, 'corrected')]
    assert 186.6 < fixed[5] < 187.0
    assert fixed[:5] == taps[:5]
    assert fixed[6:] == taps[6:]


def test_local_predictions_need_three_neighbours():
    pred = tap_fix.local_predictions(np.array([0.0, 1.0]), np.array([0.0, 1.0]), np.ones(2, bool))
    assert np.isnan(pred).all()


def marked(qs, start, pid=1, verse=1):
    ln = line(qs, pid=pid, verse=verse)
    ln['marker_start_s'] = start
    ln['jwpub_text'] = f'line {pid}'
    return ln


SHAPE_QS = [0, 0.25, 0.5, 1.5, 2.0, 2.5, 3.0]


def shape_taps(start, extra=None):
    taps = [start + x for x in (0.0, 0.2, 0.4, 1.4, 1.9, 2.4, 2.9)]
    if extra is not None:
        taps.insert(extra[0], start + extra[1])
    return taps


def test_window_counts_follow_the_marker_times():
    lines = [marked(SHAPE_QS, 10.0, pid=1), marked(SHAPE_QS, 20.0, pid=2)]
    assert tap_fix.window_counts(shape_taps(10.0) + shape_taps(20.0), lines) == [7, 7]
    assert tap_fix.window_counts(shape_taps(10.0, (3, 0.9)) + shape_taps(20.0), lines) == [8, 7]


def test_repair_count_drops_the_extra_tap_that_breaks_the_shape():
    lines = [marked(SHAPE_QS, 10.0, pid=1), marked(SHAPE_QS, 20.0, pid=2), marked(SHAPE_QS, 30.0, pid=3)]
    taps = shape_taps(10.0, (3, 0.9)) + shape_taps(20.0) + shape_taps(30.0)
    fixed, removed = tap_fix.repair_count(taps, lines)
    assert fixed == shape_taps(10.0) + shape_taps(20.0) + shape_taps(30.0)
    assert [(r['kind'], r['note_index'], r['mepsParagraphId']) for r in removed] == [('removed', 3, 1)]


def test_repair_count_without_sibling_lines_uses_the_local_fit():
    lines = [marked(SHAPE_QS, 10.0)]
    fixed, removed = tap_fix.repair_count(shape_taps(10.0, (3, 0.9)), lines)
    assert len(fixed) == len(SHAPE_QS)
    assert removed[0]['note_index'] == 3


def test_repair_count_refuses_a_missing_tap_and_names_the_paragraph():
    import pytest
    lines = [marked(SHAPE_QS, 10.0, pid=7), marked(SHAPE_QS, 20.0, pid=8)]
    taps = shape_taps(10.0)[:-1] + shape_taps(20.0)
    with pytest.raises(ValueError, match='paragraph 7'):
        tap_fix.repair_count(taps, lines)


def test_repair_count_refuses_several_extra_taps_and_taps_outside_every_window():
    import pytest
    lines = [marked(SHAPE_QS, 10.0)]
    two_extra = shape_taps(10.0) + [99.0, 98.0]
    with pytest.raises(ValueError, match='not one extra tap'):
        tap_fix.repair_count(two_extra, lines)
    outside = [1.0] + shape_taps(10.0)
    with pytest.raises(ValueError, match='none found'):
        tap_fix.repair_count(outside, lines)


# ------------------------------------------------------------------------------------------- exact values

def test_theil_sen_ignores_pairs_with_the_same_position():
    slope, icpt = tap_fix.theil_sen([0, 0, 1, 2], [5.0, 9.0, 6.0, 7.0])
    assert slope == pytest.approx(1.0)
    assert icpt == pytest.approx(5.0)
    assert tap_fix.theil_sen([0, 5e-10, 1], [0.0, 3.0, 1.0])[0] == pytest.approx(-0.5, abs=1e-6)      # a 5e-10 step is not a pair


def test_fit_paragraph_returns_the_line_the_mask_and_the_residuals():
    qs = list(range(8))
    taps = [10.0 + 0.5 * q for q in qs]
    taps[3] += 0.35
    slope, icpt, out, resid = tap_fix.fit_paragraph(qs, taps)
    assert slope == pytest.approx(0.5)
    assert icpt == pytest.approx(10.0)
    assert list(out) == [False, False, False, True, False, False, False, False]
    assert resid[3] == pytest.approx(0.35)
    assert np.abs(np.delete(resid, 3)).max() < 1e-9


def test_fit_paragraph_limits_are_strict_and_it_needs_spread():
    qs = list(range(6))
    taps = [10.0 + 0.5 * q for q in qs]
    below, above = list(taps), list(taps)
    below[2] += 0.09                                                   # under MAD_K * MIN_SIGMA_S = 105 ms
    above[2] += 0.12
    assert not tap_fix.fit_paragraph(qs, below)[2].any()
    assert list(np.flatnonzero(tap_fix.fit_paragraph(qs, above)[2])) == [2]
    assert tap_fix.fit_paragraph([1, 1, 1], [1.0, 2.0, 3.0]) is None


def test_the_first_and_the_last_note_are_judged_more_leniently():
    qs = list(range(10))
    taps = [10.0 + 0.5 * q for q in qs]
    mid, edge = list(taps), list(taps)
    mid[4] += 0.14
    edge[0] -= 0.14
    assert [f['note_index'] for f in tap_fix.fix_taps(mid, [line(qs)])[1]] == [4]          # 140 ms: corrected inside
    assert tap_fix.fix_taps(edge, [line(qs)])[1] == []                                      # ... but not at the end
    edge[0] -= 0.2
    assert [f['note_index'] for f in tap_fix.fix_taps(edge, [line(qs)])[1]] == [0]
    last = list(taps)
    last[-1] -= 0.34
    assert [f['note_index'] for f in tap_fix.fix_taps(last, [line(qs)])[1]] == [9]


def test_find_outliers_skips_inactive_notes_and_stops_without_enough_data():
    qs = np.arange(8.0)
    taps = 10.0 + 0.5 * qs
    taps[3] += 0.4
    inactive = np.zeros(8, bool)
    inactive[3] = True                                                  # a note that is left out is never judged
    out, pred, resid = tap_fix.find_outliers(qs, taps, inactive)
    assert not out.any()
    out, pred, resid = tap_fix.find_outliers(qs, taps)
    assert list(np.flatnonzero(out)) == [3]
    assert pred[3] == pytest.approx(10.0 + 0.5 * 3)
    out, _, _ = tap_fix.find_outliers(np.arange(3.0), np.array([0.0, 1.0, 9.0]))
    assert not out.any()                                                # fewer than three neighbours: nothing to judge


def test_find_outliers_needs_more_than_a_third_of_the_iterations_for_three_strays():
    qs = np.arange(8.0)
    taps = 10.0 + 0.5 * qs
    taps[0] -= 1.0
    taps[1] += 1.2
    taps[2] -= 0.9
    out, pred, resid = tap_fix.find_outliers(qs, taps)
    assert out.sum() == 3                                                    # needs 3 passes; len(q)//3 would allow only 2


def test_find_outliers_boundary_at_exactly_the_robust_limit(monkeypatch):
    # with the sigma floor (MIN_SIGMA_S) the limit is exactly MAD_K * MIN_SIGMA_S; a residual AT that limit
    # must not be flagged ('>' is strict)
    target = tap_fix.MAD_K * tap_fix.MIN_SIGMA_S
    monkeypatch.setattr(tap_fix, 'local_predictions', lambda q, t, active: np.zeros(len(q)))
    q = np.array([0.0, 1.0, 2.0, 3.0])
    t = np.array([0.0, target, 0.0, 0.0])
    out, pred, resid = tap_fix.find_outliers(q, t)
    assert not out.any()


def test_local_predictions_skip_notes_without_spread():
    pred = tap_fix.local_predictions(np.array([0.0, 0.0, 0.0, 0.0]), np.array([1.0, 2.0, 3.0, 4.0]), np.ones(4, bool))
    assert np.isnan(pred).all()
    pred = tap_fix.local_predictions(np.array([0.0, 1.0, 2.0, 3.0]), np.array([0.0, 1.0, 2.0, 3.0]), np.ones(4, bool))
    assert pred == pytest.approx([0.0, 1.0, 2.0, 3.0])


def test_the_most_deviant_tap_of_several_is_taken_first():
    qs = list(range(12))
    taps = [10.0 + 0.5 * q for q in qs]
    taps[4] += 0.3
    taps[8] += 0.6
    fixed, fixes = tap_fix.fix_taps(taps, [line(qs)])
    assert [f['note_index'] for f in fixes] == [4, 8]
    assert fixed[4] == pytest.approx(12.0)
    assert fixed[8] == pytest.approx(14.0)


def test_fix_taps_keeps_judging_later_notes_after_an_unpredictable_one(monkeypatch):
    # note 0 has no usable prediction (NaN) and must be skipped, not abort the whole paragraph: note 2
    # further along still gets its real correction.
    def fake_find_outliers(q, t, inactive=None):
        out = np.array([True, False, True, False])
        pred = np.array([np.nan, 10.5, 11.2, 11.5])
        return out, pred, t - pred
    monkeypatch.setattr(tap_fix, 'find_outliers', fake_find_outliers)
    fixed, fixes = tap_fix.fix_taps([10.0, 10.5, 11.0, 11.5], [line([0, 1, 2, 3])])
    assert [f['note_index'] for f in fixes] == [2]
    assert fixed[2] == pytest.approx(11.2)


def test_fix_taps_before_bound_uses_the_previous_tap_from_the_second_note_on(monkeypatch):
    # note index 1's "before" neighbour is note 0 (fixed[0]); a correction that would land closer to note 0
    # than MIN_GAP_S is rejected ('kept'), even though note 1 is not the very first note of the paragraph.
    def fake_find_outliers(q, t, inactive=None):
        out = np.array([False, True, False, False])
        pred = np.array([np.nan, 11.5, np.nan, np.nan])
        return out, pred, t - pred
    monkeypatch.setattr(tap_fix, 'find_outliers', fake_find_outliers)
    fixed, fixes = tap_fix.fix_taps([12.0, 12.5, 13.0, 15.0], [line([0, 1, 2, 3])])
    assert fixes[0]['kind'] == 'kept'
    assert fixed[1] == 12.5


def test_fix_taps_gap_bounds_are_strict(monkeypatch):
    def fake_find_outliers_lower(q, t, inactive=None):
        out = np.array([False, False, True, False])
        new = t[1] + tap_fix.MIN_GAP_S                                       # exactly at the lower gap bound
        pred = np.array([np.nan, np.nan, new, np.nan])
        return out, pred, t - pred
    monkeypatch.setattr(tap_fix, 'find_outliers', fake_find_outliers_lower)
    fixed, fixes = tap_fix.fix_taps([10.0, 10.5, 15.0, 20.0], [line([0, 1, 2, 3])])
    assert fixes[0]['kind'] == 'kept'
    assert fixed[2] == 15.0

    def fake_find_outliers_upper(q, t, inactive=None):
        out = np.array([False, False, True, False])
        new = t[3] - tap_fix.MIN_GAP_S                                       # exactly at the upper gap bound
        pred = np.array([np.nan, np.nan, new, np.nan])
        return out, pred, t - pred
    monkeypatch.setattr(tap_fix, 'find_outliers', fake_find_outliers_upper)
    fixed, fixes = tap_fix.fix_taps([10.0, 10.5, 15.0, 20.0], [line([0, 1, 2, 3])])
    assert fixes[0]['kind'] == 'kept'
    assert fixed[2] == 15.0


def test_fix_taps_last_note_needs_a_strictly_positive_residual_for_ritardando(monkeypatch):
    def fake_find_outliers(q, t, inactive=None):
        out = np.array([False, False, False, True])
        pred = np.array([np.nan, np.nan, np.nan, t[3]])                      # prediction equals the raw tap: res == 0
        return out, pred, t - pred
    monkeypatch.setattr(tap_fix, 'find_outliers', fake_find_outliers)
    fixed, fixes = tap_fix.fix_taps([10.0, 10.5, 11.0, 11.5], [line([0, 1, 2, 3])])
    assert fixes[0]['kind'] == 'corrected'                                   # not 'ritardando?': res is 0, not > 0


def test_fix_dicts_are_complete():
    skipped = tap_fix.fix_taps([1.0, 2.0], [line([0, 1], pid=7, verse=2)])[1][0]
    assert skipped == {'mepsParagraphId': 7, 'verse': 2, 'note_index': None, 'text': '', 'raw_s': None,
                       'fixed_s': None, 'diff_s': None, 'kind': 'skipped'}
    taps = clean()
    taps[3] += 0.35
    fix = tap_fix.fix_taps(taps, [line(QS, pid=9, verse=3)])[1][0]
    assert set(fix) == {'mepsParagraphId', 'verse', 'note_index', 'text', 'raw_s', 'fixed_s', 'diff_s', 'kind'}
    assert fix['mepsParagraphId'] == 9
    assert fix['verse'] == 3
    assert fix['raw_s'] == taps[3]
    assert fix['diff_s'] == pytest.approx(fix['fixed_s'] - fix['raw_s'])


def test_a_paragraph_of_exactly_the_minimum_length_is_judged_not_skipped():
    qs = list(range(tap_fix.MIN_NOTES))
    taps = [10.0 + 0.5 * q for q in qs]
    assert tap_fix.fix_taps(taps, [line(qs)])[1] == []
    assert [f['kind'] for f in tap_fix.fix_taps(taps[:-1], [line(qs[:-1])])[1]] == ['skipped']


def test_window_counts_include_the_start_of_a_window_but_not_its_end():
    lines = [marked(SHAPE_QS, 10.0, pid=1), marked(SHAPE_QS, 20.0, pid=2)]
    edge = 20.0 - tap_fix.MARKER_LEAD_S
    assert tap_fix.window_counts([edge - 1e-6, edge, edge + 1e-6], lines) == [1, 2]
    assert tap_fix.window_counts([9.6], lines) == [1, 0]
    assert tap_fix.window_counts([9.59], lines) == [0, 0]


def test_the_relative_timing_picks_the_tap_that_does_not_belong():
    qs = [0, 0.25, 0.5, 1.5, 2.0, 2.5, 3.0, 3.25]
    base = (0.0, 0.2, 0.4, 1.4, 1.9, 2.4, 2.9)
    sib = [20.0 + x for x in base]
    mine = [10.0 + x for x in base]
    mine.insert(3, 10.9)                                                # an extra tap between the notes
    assert tap_fix.drop_extra_tap(qs[:7], mine, [sib]) == 3
    assert tap_fix.drop_extra_tap(qs[:7], mine, [sib, sib]) == 3


def test_repair_count_reports_the_removed_tap_and_names_the_paragraphs():
    lines = [marked(SHAPE_QS, 10.0, pid=1), marked(SHAPE_QS, 20.0, pid=2), marked(SHAPE_QS, 30.0, pid=3)]
    taps = shape_taps(10.0, extra=(3, 0.9)) + shape_taps(20.0) + shape_taps(30.0)
    fixed, removed = tap_fix.repair_count(taps, lines)
    assert fixed == shape_taps(10.0) + shape_taps(20.0) + shape_taps(30.0)
    assert removed == [{'mepsParagraphId': 1, 'verse': 1, 'note_index': 3, 'text': 'felesleges tap', 'raw_s': 10.9,
                        'fixed_s': None, 'diff_s': None, 'kind': 'removed'}]
    short = shape_taps(10.0)[:-1] + shape_taps(20.0) + shape_taps(30.0)
    with pytest.raises(ValueError) as e:
        tap_fix.repair_count(short, lines)
    assert 'verse 1 paragraph 1 "line 1": 7 onsets, 6 taps' in str(e.value)
    long = marked(SHAPE_QS, 40.0, pid=4)
    long['jwpub_text'] = 'x' * 60
    long_taps = shape_taps(40.0)[:-1]
    long_lines = [long]
    with pytest.raises(ValueError) as e:
        tap_fix.repair_count(long_taps, long_lines)
    assert '"' + 'x' * 40 + '"' in str(e.value)
    assert 'x' * 41 not in str(e.value)
    stray_first = [1.0] + shape_taps(10.0) + shape_taps(20.0) + shape_taps(30.0)
    with pytest.raises(ValueError, match='none found'):
        tap_fix.repair_count(stray_first, lines)
    # the "none found" fallback text is exact, not just a substring somewhere in a longer message
    stray_taps = [1.0] + shape_taps(10.0)
    single = [marked(SHAPE_QS, 10.0)]
    with pytest.raises(ValueError) as e:
        tap_fix.repair_count(stray_taps, single)
    assert str(e.value).endswith(': none found')


def test_repair_count_names_every_mismatched_paragraph_separated_by_a_semicolon():
    lines = [marked(SHAPE_QS, 10.0, pid=1), marked(SHAPE_QS, 20.0, pid=2)]
    taps = shape_taps(10.0, extra=(3, 0.9)) + shape_taps(20.0)[:-1]            # one line has an extra tap, the other one short
    with pytest.raises(ValueError) as e:
        tap_fix.repair_count(taps, lines)
    msg = str(e.value)
    assert 'paragraph 1 "line 1": 7 onsets, 8 taps; verse 1 paragraph 2 "line 2": 7 onsets, 6 taps' in msg


def test_repair_count_ignores_a_sibling_whose_shape_does_not_match():
    # the second line has a DIFFERENT number of notes than the first (so a different shape); the sibling
    # filter must exclude it, or drop_extra_tap would try to compare taps of two different lengths and crash
    target = marked(SHAPE_QS, 10.0, pid=1, verse=1)
    decoy = marked([0, 1, 2, 3], 20.0, pid=2, verse=1)
    taps = shape_taps(10.0, extra=(3, 0.9)) + [20.0, 21.0, 22.0, 23.0]
    fixed, removed = tap_fix.repair_count(taps, [target, decoy])
    assert fixed == shape_taps(10.0) + [20.0, 21.0, 22.0, 23.0]
    assert removed[0]['note_index'] == 3


def test_repair_count_uses_a_real_sibling_to_pick_the_right_extra_tap():
    # without the matching sibling, the local fit alone picks the WRONG tap to drop (index 0); the sibling
    # of identical shape must be consulted to recover the right one (index 1)
    qs7 = [0, 0.25, 0.5, 1.5, 2.0, 2.5, 3.0]
    base = (0.0, 0.2, 0.4, 1.4, 1.9, 2.4, 2.9)
    noise = [0.02, -0.04, 0.0, 0.015, -0.025, -0.02, 0.02]
    target_clean = [10.0 + b + n for b, n in zip(base, noise)]
    target_taps = list(target_clean)
    target_taps.insert(1, 9.9)
    assert tap_fix.drop_extra_tap(qs7, target_taps, []) == 0                  # confirms the local fit alone is fooled
    sib_taps = [20.0 + b for b in base]
    lines = [marked(qs7, 10.0, pid=1), marked(qs7, 20.0, pid=2)]
    fixed, removed = tap_fix.repair_count(target_taps + sib_taps, lines)
    assert removed[0]['note_index'] == 1
    assert fixed[:7] == target_clean
