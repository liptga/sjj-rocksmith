"""Mutation step 38: sjjrs.audio (_numba_warm_up, warm_numba, _tone glide, _click, _beat_seconds, _strum_tone)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import audio as A  # noqa: E402


# ---------------------------------------------------------------- warm-up

def test_warm_up_noise_is_the_seeded_gaussian_at_a_tenth(monkeypatch):
    seen = []
    monkeypatch.setattr(A.librosa.onset, 'onset_detect', lambda **kw: seen.append(kw['y']))
    monkeypatch.setattr(A.librosa, 'pyin', lambda y, **kw: None)
    A._numba_warm_up()
    want = (np.random.default_rng(0).standard_normal(22050) * 0.1).astype(np.float32)
    assert np.array_equal(seen[0], want)


def test_broken_cache_files_are_unlinked_with_missing_ok_and_the_notice_is_flushed(monkeypatch):
    unlinks, prints = [], []

    class F:
        def unlink(self, **kw):
            unlinks.append(kw)

    monkeypatch.setattr(A, 'numba_cache_files', lambda: [F(), F()])
    codes = iter([1, 0])
    monkeypatch.setattr(A.subprocess, 'run', lambda cmd, check=False: NS(returncode=next(codes)))
    monkeypatch.setattr(A, 'print', lambda *a, **kw: prints.append((a, kw)), raising=False)
    A.warm_numba()
    assert unlinks == [{'missing_ok': True}] * 2
    assert prints == [(('librosa numba cache was broken: deleted and rebuilt',), {'flush': True})]


# ---------------------------------------------------------------- _tone glide

def _glide_reference(sr, n, dur, midi, amp, decay, harm, release, glide):
    k = np.arange(n) / sr
    env = np.minimum(1, k / 0.006) * np.exp(-k * decay)
    env = env * np.clip((dur + release - k) / release, 0, 1)
    span = min(dur * A.GLIDE_SHARE, A.GLIDE_MAX)
    pitch = midi + glide * np.clip((k - (dur - span)) / span, 0, 1)
    inc = A._hz(pitch) / sr
    phase = 2 * np.pi * np.concatenate(([0.0], np.cumsum(inc)[:-1]))
    w = sum(a * np.sin((j + 1) * phase) for j, a in enumerate(harm))
    return amp * env * w


def test_glide_tone_matches_the_reference_waveform():
    sr, dur, release = 8000, 0.5, 0.06
    out = np.zeros(sr)
    A._tone(out, sr, 0.0, dur, 50, 0.7, 2.0, harm=(1.0, 0.4), release=release, glide=2)
    n = int((dur + release) * sr)
    want = _glide_reference(sr, n, dur, 50, 0.7, 2.0, (1.0, 0.4), release, 2)
    assert np.allclose(out[:n], want, atol=1e-9)
    assert np.all(out[n:] == 0)


# ---------------------------------------------------------------- _click

def _click_reference(sr, amp):
    n = int(A.MUTE_CLICK * sr)
    noise = np.random.default_rng(7).uniform(-1, 1, n + A.MUTE_SMOOTH - 1)
    noise = np.convolve(noise, np.ones(A.MUTE_SMOOTH) / A.MUTE_SMOOTH, mode='valid')
    k = np.arange(n) / sr
    w = np.minimum(1, k / 0.002) * np.exp(-k * A.MUTE_DECAY) * noise
    return amp * A.MUTE_AMP * w / np.abs(w).max()


def test_click_is_the_seeded_filtered_noise_added_on_top_of_the_output():
    sr = 8000
    out = np.ones(sr)
    A._click(out, sr, 0.25, 0.5)
    n = int(A.MUTE_CLICK * sr)
    i0 = int(0.25 * sr)
    assert np.allclose(out[i0:i0 + n] - 1, _click_reference(sr, 0.5), atol=1e-9)
    assert np.all(out[:i0] == 1)
    assert np.all(out[i0 + n:] == 1)
    assert np.abs(out[i0:i0 + n] - 1).max() == pytest.approx(0.5 * A.MUTE_AMP)


def test_click_at_the_very_start_sounds():
    sr = 8000
    out = np.zeros(sr)
    A._click(out, sr, 0.0, 1.0)
    assert np.abs(out).max() > 0.1


def test_click_length_boundaries():
    # n = 8 samples is too short, n = 9 is the shortest that sounds
    out = np.zeros(1000)
    A._click(out, 200, 0.0, 1.0)
    assert int(A.MUTE_CLICK * 200) == 8
    assert not out.any()
    out = np.zeros(1000)
    A._click(out, 225, 0.0, 1.0)
    assert int(A.MUTE_CLICK * 225) == 9
    assert out.any()


def test_click_that_ends_exactly_at_the_buffer_end_is_dropped():
    sr = 8000
    n = int(A.MUTE_CLICK * sr)
    out = np.zeros(10 + n)
    A._click(out, sr, 10 / sr, 1.0)
    assert not out.any()
    out = np.zeros(11 + n)
    A._click(out, sr, 10 / sr, 1.0)
    assert out.any()


# ---------------------------------------------------------------- _beat_seconds / _strum_tone

def test_beat_seconds_needs_three_times():
    assert A._beat_seconds(NS(times=[0.0, 1.0, 3.0])) == 1.5
    assert A._beat_seconds(NS(times=[0.0, 1.0])) == 0.75
    assert A._beat_seconds(NS()) == 0.75


def test_strum_tone_passes_no_glide_by_default(monkeypatch):
    calls = []
    monkeypatch.setattr(A, '_tone', lambda *a, **kw: calls.append(kw))
    A._strum_tone(np.zeros(10), 100, 0.0, 1.0, 40, 1.0, 1.0, (1.0,), NS())
    assert calls == [{'harm': (1.0,), 'glide': 0}]
