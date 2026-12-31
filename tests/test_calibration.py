"""The tap calibration computation (tools/sjjrs/calibration.py) and the vectors it shares with the Android twin."""
import json
import math

import pytest

from sjjrs import calibration as C
from sjjrs import config

VECTORS = config.ROOT / 'calibration' / 'test_vectors.json'
REF = [1.0, 1.6, 2.2, 2.8, 3.4, 4.0, 4.6, 5.2, 5.8, 6.4]


def test_splitmix64_known_values():
    # reference values of SplitMix64 with seed 0 (Vigna's splitmix64.c)
    rng = C.SplitMix64(0)
    assert [rng.next() for _ in range(3)] == [0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4, 0x06C45D188009454F]
    rng = C.SplitMix64(1)
    assert all(0 <= rng.below(7) < 7 for _ in range(100))


def test_median_and_sd():
    assert C.median([3, 1, 2]) == 2
    assert C.median([4, 1, 2, 3]) == 2.5
    assert C._sd([5.0]) == 0.0
    assert C._sd([1.0, 3.0]) == pytest.approx(math.sqrt(2))


def test_nearest():
    assert C._nearest(0.0, [1.0, 2.0]) == -1.0
    assert C._nearest(1.4, [1.0, 2.0]) == pytest.approx(0.4)
    assert C._nearest(1.6, [1.0, 2.0]) == pytest.approx(-0.4)
    assert C._nearest(9.0, [1.0, 2.0]) == 7.0


def test_match_constant_offset_unsorted_input():
    taps = [r + 0.05 for r in reversed(REF)]
    pairs = C.match(taps, REF)
    assert [(i, j) for i, j, _ in pairs] == [(k, k) for k in range(10)]
    assert all(d == pytest.approx(0.05) for _, _, d in pairs)


def test_match_uses_every_reference_once_and_drops_strays():
    taps = [1.05, 1.06, 1.55, 3.0]
    assert [(i, j) for i, j, _ in C.match(taps, [1.0, 1.5, 2.0])] == [(0, 0), (2, 1)]


def test_match_follows_a_large_offset_and_ignores_far_taps():
    taps = [r + 0.2 for r in REF] + [20.0]
    pairs = C.match(taps, REF)
    assert len(pairs) == 10
    assert all(d == pytest.approx(0.2) for _, _, d in pairs)


def test_match_empty_cases():
    assert C.match([], REF) == []
    assert C.match([1.0], []) == []
    assert C.match([9.0], [1.0, 2.0]) == []          # nothing within SEARCH_S


def test_match_round_without_pairs(monkeypatch):
    monkeypatch.setattr(C, '_greedy', lambda *a: [])
    assert C.match([1.0], [1.0]) == []


def test_piece_result_numbers_and_validity():
    devs = [0.04, 0.05, 0.06, 0.05, 0.05, 0.04, 0.06, 0.05]
    r = C.piece_result([x + d for x, d in zip(REF, devs)], REF, beat=30.0)
    assert r['n_ref'] == 10
    assert r['n_taps'] == 8
    assert r['n_matched'] == 8
    assert r['coverage'] == 0.8
    assert r['valid']
    assert r['median_ms'] == pytest.approx(50)
    assert r['mad_ms'] == pytest.approx(5)
    assert r['mean_ms'] == pytest.approx(50)
    assert r['sd_ms'] == pytest.approx(7.559, abs=1e-3)
    assert r['beat'] == 30.0
    assert len(r['dev_ms']) == 8
    assert not C.piece_result([x + 0.05 for x in REF[:7]], REF)['valid']        # coverage 0.7
    wide = C.piece_result([x + (0.0, 0.1)[k % 2] for k, x in enumerate(REF)], REF)
    assert wide['coverage'] == 1.0
    assert wide['mad_ms'] == pytest.approx(50)
    assert not wide['valid']
    none = C.piece_result([], REF)
    assert none['median_ms'] is None
    assert none['coverage'] == 0
    assert not none['valid']
    assert C.piece_result([1.0], [])['coverage'] == 0.0


def _piece(offset_s, beat, jitter=(0.0, 0.004, -0.004, 0.002, -0.002)):
    return C.piece_result([x + offset_s + jitter[k % len(jitter)] for k, x in enumerate(REF * 4)], REF * 4, beat)


def test_overall_ok_offset_and_no_fit():
    res = C.overall({'a': _piece(0.050, 0.0), 'b': _piece(0.052, 100.0)})
    assert res['ok']
    assert res['failing'] == []
    assert res['fit'] is None
    assert res['offset_ms'] == pytest.approx(50, abs=2.5)
    assert res['se_ms'] <= C.MAX_SE_MS
    assert set(res['pieces']['a']) >= {'median_ms', 'se_ms', 'valid', 'beat'}
    assert 'dev_ms' not in res['pieces']['a']
    assert res['n_matched'] == 80


def test_overall_failing_piece_and_none_valid():
    res = C.overall({'a': _piece(0.05, 0.0), 'b': C.piece_result([], REF)})
    assert not res['ok']
    assert res['failing'] == ['b']
    assert res['pieces']['b']['se_ms'] is None
    assert res['offset_ms'] == pytest.approx(50, abs=2.5)
    res = C.overall({'b': C.piece_result([], REF)})
    assert res['offset_ms'] is None
    assert res['se_ms'] is None
    assert not res['ok']
    assert not C.overall({})['ok']


def test_overall_se_too_large_is_not_ok(monkeypatch):
    monkeypatch.setattr(C, 'MAX_SE_MS', 0.0)
    res = C.overall({'a': _piece(0.05, 0.0, jitter=(0.0, 0.03, -0.03))})
    assert res['failing'] == []
    assert res['se_ms'] > 0
    assert not res['ok']


def test_beat_fit_when_soft_and_snappy_differ_clearly():
    res = C.overall({'soft': _piece(0.080, 0.0), 'mid': _piece(0.060, 50.0), 'snappy': _piece(0.040, 100.0)})
    assert res['fit']['a'] == pytest.approx(80, abs=1)
    assert res['fit']['b'] == pytest.approx(-0.4, abs=0.02)


def test_beat_fit_needs_a_clear_difference():
    small = {'soft': _piece(0.058, 0.0), 'snappy': _piece(0.050, 100.0)}             # 8 ms < FIT_MIN_MS
    assert C.overall(small)['fit'] is None
    same = {'a': _piece(0.08, 50.0), 'b': _piece(0.04, 50.0)}
    assert C.overall(same)['fit'] is None
    one = {'a': _piece(0.08, 0.0), 'b': _piece(0.04, None)}
    assert C.overall(one)['fit'] is None


def test_beat_fit_rejects_a_noisy_difference():
    pieces = {'soft': {'valid': True, 'beat': 0.0, 'median_ms': 80.0, 'se_ms': 12.0},
              'snappy': {'valid': True, 'beat': 100.0, 'median_ms': 50.0, 'se_ms': 12.0}}
    assert C.beat_fit(pieces) is None                       # 30 ms < 2 * 17 ms
    pieces['soft']['se_ms'] = pieces['snappy']['se_ms'] = 3.0
    assert C.beat_fit(pieces) == pytest.approx({'a': 80.0, 'b': -0.3})


def test_linear_fit():
    assert C.linear_fit([1.0, 1.0], [2.0, 3.0]) is None
    assert C.linear_fit([0.0, 1.0, 2.0], [1.0, 3.0, 5.0]) == pytest.approx({'a': 1.0, 'b': 2.0})


def test_entry_format():
    res = C.overall({'a': _piece(0.05, 0.0)})
    e = C.entry(res, '2026-11-08T12:00:00', '1.0.3', 'Dell Latitude 5410')
    assert set(e) == {'offset_ms', 'se_ms', 'pieces', 'fit', 'date', 'app_version', 'device'}
    assert e['offset_ms'] == res['offset_ms']
    assert e['device'] == 'Dell Latitude 5410'
    json.dumps(e)                                           # serialisable as it is


def _close(expected, got, tol, where):
    if isinstance(expected, dict):
        assert set(expected) == set(got), where
        for k in expected:
            _close(expected[k], got[k], tol, f'{where}.{k}')
    elif isinstance(expected, list):
        assert len(expected) == len(got), where
        for k, (e, g) in enumerate(zip(expected, got)):
            _close(e, g, tol, f'{where}[{k}]')
    elif isinstance(expected, float) or isinstance(got, float):
        assert got == pytest.approx(expected, abs=tol), where
    else:
        assert expected == got, where


def test_the_shared_vectors():
    doc = json.loads(VECTORS.read_text(encoding='utf-8'))
    assert {c['name'] for c in doc['cases']} == {'steady', 'beat_dependent', 'failing', 'edges'}
    for case in doc['cases']:
        results = {}
        for p in case['pieces']:
            got = [[i, j] for i, j, _ in C.match(p['taps'], p['ref'])]
            assert got == case['pairs'][p['stem']], (case['name'], p['stem'])
            results[p['stem']] = C.piece_result(p['taps'], p['ref'], p['beat'])
        _close(case['overall'], json.loads(json.dumps(C.overall(results))), doc['tolerance'], case['name'])
    assert len(doc['tap_offsets']) == 10
    for o in doc['tap_offsets']:
        _close(o['residual_ms'], C.fit_residual_ms(o['entry']), doc['tolerance'], o['name'])
        for score, expected in o['offsets']:
            _close(expected, C.tap_offset_ms(o['entry'], score), doc['tolerance'], o['name'])


def entry_with(pieces, fit, offset=-30.0):
    return {'offset_ms': offset, 'fit': fit,
            'pieces': {f'p{i}': {'valid': v, 'beat': b, 'median_ms': m} for i, (b, m, v) in enumerate(pieces)}}


def test_tap_offset_uses_the_fit_only_when_it_follows_the_pieces():
    good = entry_with([(0.0, -25.4, True), (49.4, -56.6, True), (85.3, -78.3, True), (100.0, -75.9, True)],
                      {'a': -27.41, 'b': -0.539})                                        # the S22 calibration
    assert C.fit_residual_ms(good) == pytest.approx(5.41, abs=0.01)
    assert C.tap_offset_ms(good, 0.0) == pytest.approx(-27.41)
    assert C.tap_offset_ms(good, 100.0) == pytest.approx(-81.31)
    assert C.tap_offset_ms(good, None) == -30.0                     # the song's score is unknown
    bad = entry_with([(85.3, -43.6, True), (0.0, 17.4, True), (100.0, -8.7, True), (49.4, -38.1, True)],
                     {'a': 3.32, 'b': -0.368}, offset=-17.7)           # the Dell calibration
    assert C.fit_residual_ms(bad) > C.FIT_MAX_RESID_MS
    assert C.tap_offset_ms(bad, 50.0) == -17.7
    # an invalid piece far off the line does not count; without a fit or valid pieces: the single offset
    good['pieces']['x'] = {'valid': False, 'beat': 50.0, 'median_ms': 100.0}
    assert C.tap_offset_ms(good, 0.0) == pytest.approx(-27.41)
    assert C.fit_residual_ms(entry_with([(0.0, 1.0, False)], {'a': 0, 'b': 0})) is None
    assert C.tap_offset_ms(entry_with([], None), 20.0) == -30.0
    assert C.tap_offset_ms(entry_with([], None, offset=None), 20.0) == 0.0
    assert C.tap_offset_ms(None, 20.0) == 0.0
