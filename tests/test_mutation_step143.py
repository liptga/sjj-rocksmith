"""Mutation step 143: audio.synth_vocals, audio.check_vocals, audio.click_track."""
from types import SimpleNamespace

import numpy as np
import pytest

from sjjrs import audio as AU


def test_synth_vocals_tone_arguments(monkeypatch):
    calls = []
    monkeypatch.setattr(AU, '_tone', lambda out, sr, t0, dur, midi, amp, decay, harm=None:
                        calls.append((len(out), sr, t0, dur, midi, amp, decay, harm)))
    plan = SimpleNamespace(duration=3.0, time_at=lambda p: float(p) + 1.0)
    items = [(1.0, 1.3, 'la+'), (2.0, 5.0, 'la'), (3.0, 3.01, 'x+')]
    out = AU.synth_vocals(items, plan, 100)
    assert len(out) == 500
    assert not out.any()
    assert len(calls) == 3
    n, sr, t0, dur, midi, amp, decay, harm = calls[0]
    assert (n, sr, t0, midi, amp, decay, harm) == (500, 100, 2.0, 76, 0.16, 4.0, (1.0, 0.3))
    assert dur == pytest.approx(0.3)                      # end - start
    assert calls[1][2:5] == (3.0, 0.5, 72)                # long syllable capped at 0.5 s, no '+' -> 72
    assert calls[2][2] == 4.0
    assert calls[2][3] == 0.08
    assert calls[2][4] == 76
    assert calls[2][5:] == (0.16, 4.0, (1.0, 0.3))


def test_check_vocals_exact_sum_and_normalisation(monkeypatch):
    monkeypatch.setattr(AU, 'synth_vocals', lambda items, plan, sr: np.array([0.5, -2.0, 9.0]))
    monkeypatch.setattr(AU, 'click_track', lambda tl, sr, n: np.array([0.25, 0.0, 9.0]))
    tl = SimpleNamespace(plan=None)
    loud = AU.check_vocals(100, tl, [], 2)
    assert len(loud) == 2
    assert loud[0] == pytest.approx(0.75 / 2.0 * 0.98)
    assert loud[1] == pytest.approx(-0.98)
    monkeypatch.setattr(AU, 'synth_vocals', lambda items, plan, sr: np.array([0.1]))
    monkeypatch.setattr(AU, 'click_track', lambda tl, sr, n: np.array([0.05, 0.04]))
    quiet = AU.check_vocals(100, tl, [], 2)
    assert quiet[0] == pytest.approx(0.15)
    assert quiet[1] == pytest.approx(0.04)                     # the short part is padded


def test_click_track_exact_samples():
    sr, n, m = 8000, 56240, 240        # not sr=1000: the 1000 Hz click would be sampled only at zero crossings
    plan = SimpleNamespace(time_at=lambda p: float(p) * 0.5)
    bars = [
        {'ts': (4, 4), 'pos': -1, 'len': 2},      # first click before the start is skipped, the next one still written
        {'ts': (4, 4), 'pos': 1, 'len': 3},
        {'ts': (4, 4), 'pos': 1.02, 'len': 1},    # overlaps the click above: the clicks add up
        {'ts': (6, 8), 'pos': 10, 'len': 3},      # compound meter: 2 dotted-quarter pulses
        {'ts': (4, 4), 'pos': 14, 'len': 1},      # i0 + m == n: dropped
    ]
    c = AU.click_track(SimpleNamespace(plan=plan, bars=bars), sr, n)
    exp = np.zeros(n)
    kk = np.arange(m) / sr
    for pos, j in ((0, 1), (1, 0), (2, 1), (3, 1), (1.02, 0), (10, 0), (11.5, 1)):
        i0 = int(pos * 0.5 * sr)
        f, a = (1600, 0.30) if j == 0 else (1000, 0.18)
        exp[i0:i0 + m] += a * np.sin(2 * np.pi * f * kk) * np.exp(-kk * 120)
    assert len(c) == n
    assert np.allclose(c, exp, atol=1e-12)
    assert not c[56000:].any()
    assert c[:m].any()                                   # a click at sample 0 is written
