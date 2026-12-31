"""Mutation-killing tests for the small helpers of tools/beat_tightness.py (spectrum, band_rows, peaks)."""
from pathlib import Path

import numpy as np
import pytest

import beat_tightness as B


def test_spectrum_is_float32_magnitude_with_hop():
    y = np.sin(np.arange(4096) * 0.1)  # float64 input
    S = B.spectrum(y)
    assert S.dtype == np.float32
    assert S.shape[0] == B.NFFT // 2 + 1
    assert S.shape[1] == 1 + len(y) // B.HOP


def test_band_rows_edges():
    m = B.band_rows()
    idx = np.flatnonzero(m)
    assert len(m) == B.NFFT // 2 + 1
    assert idx[0] == 93
    assert idx[-1] == 417
    assert len(idx) == 417 - 93 + 1


def test_peaks_flat_signal_spacing():
    assert list(B.peaks(np.ones(30))) == list(range(0, 30, 3))


def test_peaks_empty_is_int_array():
    r = B.peaks(np.zeros(20))
    assert len(r) == 0
    assert r.dtype.kind == 'i'


def test_peaks_max_window_is_three_each_side():
    x = np.zeros(20)
    x[0], x[4] = 10, 5            # x[0] is outside the window of 4 (1..7)
    assert list(B.peaks(x)) == [0, 4]
    y = np.zeros(20)
    y[4], y[8] = 5, 10            # y[8] is outside the window of 4
    assert 4 in list(B.peaks(y))


def test_peaks_edge_start_window():
    x = np.zeros(20)
    x[0], x[2] = 5, 1
    assert list(B.peaks(x)) == [0]


def test_peaks_mean_window_is_ten_each_side():
    x = np.zeros(30)
    x[0], x[5] = 100, 1           # x[0] in the mean window of 5 -> 5 is no peak
    assert list(B.peaks(x)) == [0]
    y = np.zeros(30)
    y[5], y[16] = 1, 100          # y[16] is just outside the mean window of 5
    assert list(B.peaks(y)) == [5, 16]


# ---- features() ------------------------------------------------------------------------------------------------

NB = 513                      # STFT bins of NFFT 1024
BAND_ROW = 100                # inside the 2-9 kHz band (bins 93..417)


def _const_S(frames, value):
    return np.full((NB, frames), float(value))


def sc_scaled(b):
    """Small-valued (99th percentile < 1) noisy recording with quiet frames: pins exponents, the percentile, the
    constants of the log-flux, the loudness mask and the early-return limit (about 0.9 s of activity)."""
    rng = np.random.default_rng(1)
    S = np.abs(rng.normal(size=(NB, 80))) * 0.05
    S[:, 10:14] *= 0.12       # quiet, still above 10 % of the median loudness
    S[:, 30:34] *= 0.03       # below it
    P = S * (np.arange(80) % 5 == 0)       # sparse bursts: the flux between them is zero
    return b.features(P, S)


def sc_mostly_silent(b):
    """More than half of the frames are digital silence: they are not part of the median the activity is judged by."""
    rng = np.random.default_rng(2)
    S = np.zeros((NB, 100))
    S[:, 0:40] = np.abs(rng.normal(size=(NB, 40))) * 3
    S[:, 40:46] = np.abs(rng.normal(size=(NB, 6))) * 0.05
    P = S * (np.arange(100) % 5 == 0)
    return b.features(P, S)


def sc_boundary_loudness(b):
    """Frames whose loudness is exactly 10 % of the median are not active."""
    S = np.zeros((NB, 100))
    S[:, :50] = 5.0
    S[:, 50:60] = 0.5
    P = np.zeros((NB, 100))
    P[BAND_ROW, :] = 5.0 * (np.arange(100) % 7 == 0)
    return b.features(P, S)


def sc_regular(b, frames=300, tiny=1.0):
    """Active frames with a noisy flux: the autocorrelation is long enough for the regularity."""
    rng = np.random.default_rng(3)
    S = _const_S(frames, 100.0)
    P = np.zeros((NB, frames))
    P[BAND_ROW:BAND_ROW + 20] = (rng.random(size=(20, frames)) * (np.arange(frames) % 17 == 0) * 50 + 1) * tiny
    return b.features(P, S)


def sc_regular_tiny(b):
    return sc_regular(b, 300, 1e-6)


def sc_regular_exact_lag(b):
    return sc_regular(b, 129)          # as many frames as the longest lag: not enough


def sc_alternating(b):
    """Flux alternating 0 / 1: negative autocorrelation at lag 1."""
    S = _const_S(200, 100.0)
    P = np.zeros((NB, 200))
    P[BAND_ROW, 1::2] = 1.0
    return b.features(P, S)


def sc_tiny_energy(b):
    """The whole recording's energy is below 1: presence is still the energy ratio."""
    S = _const_S(80, 1e-3)
    return b.features(S * (np.arange(80) % 5 == 0), S)


EXPECTED = {
    'sc_scaled': (0.12235081627120623, 15.86657072368421, 1013.2540234298094, 0.0),
    'sc_mostly_silent': (0.13259589568707067, 19.3798828125, 1039.4877565047739, 0.0),
    'sc_boundary_loudness': (0.0005836280655064141, 24.1171875, 4.61512051684126, 0.0),
    'sc_regular': (0.00022124557076987615, 4.880859375, 49.38419912083549, 0.8725481254361066),
    'sc_regular_tiny': (2.2124557076987608e-16, 0.0, 0.0, 0.8599693593068963),
    'sc_regular_exact_lag': (0.0001964042669948391, 4.6738735465116275, 46.140073563838136, 0.0),
    'sc_alternating': (9.746588693957116e-08, 0.0, 0.0, 0.8899999999999997),
    'sc_flat_flux': (0.0, 0.0, 0.0, 0.0),
    'sc_tiny_energy': (0.12670565302144246, 16.14990234375, 1499.9141679734012, 0.0),
    'sc_ramp_thresholds': (0.0021007309941520466, 1.07666015625, 4.5, 0.0),
}


@pytest.mark.parametrize('name', sorted(EXPECTED))
def test_features_exact_values(name):
    got = globals()[name](B)
    assert list(got) == list(B.FEATURES)
    for key, want in zip(B.FEATURES, EXPECTED[name]):
        assert got[key] == pytest.approx(want, rel=1e-6, abs=1e-12), (name, key)


def test_features_empty_spectrogram_is_all_zero():
    e = np.zeros((NB, 0))
    assert B.features(e, e) == {'presence': 0.0, 'rate': 0.0, 'stick': 0.0, 'regularity': 0.0}


def test_load_mono_asks_librosa_for_mono_at_sr(monkeypatch):
    import sys
    import types
    calls = []

    def fake_load(path, **kw):
        calls.append((path, kw))
        return np.arange(3.0), B.SR

    monkeypatch.setitem(sys.modules, 'librosa', types.SimpleNamespace(load=fake_load))
    y = B.load_mono(Path('some') / 'x.mp3')
    assert list(y) == [0.0, 1.0, 2.0]
    assert calls == [(str(Path('some') / 'x.mp3'), {'sr': B.SR, 'mono': True})]


def sc_ramp_thresholds(b):
    """Flux that is exactly known (log1p replaced by the identity, ref = 100): a steady rise of 2 per frame (median
    flux 2) with jumps of exactly 8 (= STRONG * median: not strong), 9 (strong) and 5 (strong only if the threshold
    were STRONG / median)."""
    inc = np.full(80, 2.0)
    inc[[20, 40, 60]] = [8.0, 9.0, 5.0]
    lp = np.cumsum(inc)
    P = np.zeros((NB, 80))
    P[BAND_ROW] = lp
    orig = np.log1p
    np.log1p = lambda x: x
    try:
        return b.features(P, _const_S(80, 100.0))
    finally:
        np.log1p = orig


def sc_flat_flux(b):
    return b.features(np.zeros((NB, 200)), _const_S(200, 100.0))


def test_peaks_mean_window_starts_exactly_ten_back():
    x = np.zeros(40)
    x[0], x[11] = 100, 1          # x[0] is 11 back: outside the mean window of 11
    assert list(B.peaks(x)) == [0, 11]
