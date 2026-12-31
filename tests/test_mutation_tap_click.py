"""Mutation tests for tap_check._click (synthetic click synthesis); own file so other steps cannot overwrite it."""
import numpy as np

import tap_check as TCK


def expected(sr, i0, m, freq, amp, decay, n):
    out = np.zeros(n)
    k = np.arange(m) / sr
    out[i0:i0 + m] = amp * np.sin(2 * np.pi * freq * k) * np.exp(-k * decay)
    return out


def test_click_exact_waveform_defaults():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, 0.02, 100, 0.5)            # dur 0.03 -> 30 samples at 20, decay 120
    assert np.allclose(out, expected(sr, 20, 30, 100, 0.5, 120, 100))
    assert not out[:20].any()
    assert not out[50:].any()


def test_click_explicit_params_and_accumulation():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, 0.01, 60, 0.8, dur=0.02, decay=50)
    TCK._click(out, sr, 0.01, 60, 0.8, dur=0.02, decay=50)      # adds up
    assert np.allclose(out, 2 * expected(sr, 10, 20, 60, 0.8, 50, 100))
    assert out[10] == 0
    assert out[12] > 0


def test_click_bounds():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, -0.001, 100, 1.0)                        # negative start: skipped
    TCK._click(out, sr, 0.07, 100, 1.0)                          # i0+m == 100 == len: skipped
    TCK._click(out, sr, 0.5, 100, 1.0)                           # far outside
    assert not out.any()
    TCK._click(out, sr, 0.0, 100, 1.0)                           # i0 == 0 is allowed
    assert out[1:30].any()
    out2 = np.zeros(101)
    TCK._click(out2, sr, 0.07, 100, 1.0)                         # i0+m == 100 < 101: drawn
    assert out2[70:100].any()
