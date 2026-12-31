import pytest

import jwpub_paragraph_notes as JPN

MARKERS = [(1, 1.0, 1.0), (2, 2.0, 1.0)]
CFG = {'recordings': {'api': 'http://x', 'language': 'H', 'dir': 'mp3'}}


def _media(monkeypatch, info, calls=None):
    def fake(api, lang):
        if calls is not None:
            calls.append((api, lang))
        assert api == 'http://x'
        return {10: info[lang]} if lang in info else {}
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_media_info', fake)


def test_fallback_markers_duration_boundary_and_missing_reference(monkeypatch, tmp_path):
    calls = []
    # exactly DURATION_TOL_S (0.5 s) apart still counts as the same recording
    _media(monkeypatch, {'H': (10.0, []), 'E': (10.5, MARKERS)}, calls)
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == ('E', MARKERS)
    assert ('http://x', 'H') in calls
    assert ('http://x', 'E') in calls
    # song missing from the reference info: its duration counts as 0.0, not 1.0
    _media(monkeypatch, {'E': (1.0, MARKERS)})
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == (None, [])
    _media(monkeypatch, {'E': (0.4, MARKERS)})
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == ('E', MARKERS)


def test_fallback_markers_single_candidate_skips_the_tap_comparison(monkeypatch, tmp_path):
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'sjjm_H_010_marks.txt').write_text('1  00:01.000  (1.000 s)\n', encoding='utf-8')
    _media(monkeypatch, {'H': (9.0, []), 'E': (9.0, MARKERS)})

    def boom(*a, **k):
        raise AssertionError('paragraph_notes must not be called for a single candidate')
    monkeypatch.setattr(JPN, 'paragraph_notes', boom)
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == ('E', MARKERS)


def test_fallback_markers_later_language_wins_when_it_fits_the_taps_better(monkeypatch, tmp_path):
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'sjjm_H_010_marks.txt').write_text('1  00:01.000  (1.000 s)\n', encoding='utf-8')
    _media(monkeypatch, {'H': (9.0, []), 'E': (9.0, [(1, 2.0, 1.0)]), 'X': (9.0, [(2, 1.0, 1.0)])})
    calls = []

    def fake_notes(*a, **k):
        calls.append((a, k))
        return {'lines': [{'notes': [{'q': 0.0}], 'marker_start_s': k['markers'][0][1]}]}
    monkeypatch.setattr(JPN, 'paragraph_notes', fake_notes)
    gen = tmp_path / 'gen'
    # the tap at 1.0 s is inside X's window (0.6 s on) but not E's (1.6 s on)
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG, gen) == ('X', [(2, 1.0, 1.0)])
    assert len(calls) == 2
    for a, k in calls:
        assert a == (10, 'H', tmp_path)
        assert k['gen'] == gen


def test_window_misfit_sums_the_count_differences():
    lines = [{'notes': [{'q': 0.0}, {'q': 1.0}], 'marker_start_s': 1.0},
             {'notes': [{'q': 2.0}], 'marker_start_s': 5.0}]
    assert JPN.window_misfit(lines, [1.0, 2.0, 3.0, 5.0]) == 1
    assert JPN.window_misfit(lines, [1.0, 2.0, 5.0]) == 0
    assert JPN.window_misfit(lines, []) == 3


def test_retimed_own_markers_passes_api_language_and_song(monkeypatch):
    seen = []

    def fake_fetch(api, lang, n):
        seen.append((api, lang, n))
        return [(10, 5.0, 0.5)]
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_api_markers', fake_fetch)
    out = JPN.retimed_own_markers(7, 'E', [(10, 5.0, 0.5)], {'recordings': {'api': 'http://x'}})
    assert out == [(10, 5.0, 0.5)]
    assert seen == [('http://x', 'E', 7)]
