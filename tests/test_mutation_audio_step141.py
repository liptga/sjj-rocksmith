"""Mutation step 141: sjjrs.audio (encode, load_stereo, rocksmith_ogg, _hz, _tone)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import audio as A  # noqa: E402


# ------------------------------------------------------------------ encode

def _fake_run(calls):
    def run(cmd, **kw):
        calls.append((cmd, kw))
        Path(cmd[-1]).write_bytes(b'x')
    return run


def test_encode_command_and_check(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(A.subprocess, 'run', _fake_run(calls))
    monkeypatch.setattr(A, 'ffmpeg_exe', lambda: 'ff')
    A.encode(tmp_path / 'a.mp3', np.zeros((4, 2)), 8000, 'mp3')
    cmd, kw = calls[0]
    assert cmd[:9] == ['ff', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', '8000', '-ac']
    assert cmd[cmd.index('-b:a') + 1] == '64k'          # default bit rate
    assert kw['check'] is True
    assert (tmp_path / 'a.mp3').read_bytes() == b'x'


def test_encode_square_data_is_not_transposed(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(A.subprocess, 'run', _fake_run(calls))
    d = np.arange(9, dtype='<f4').reshape(3, 3)
    A.encode(tmp_path / 'a.ogg', d, 8000, 'ogg')
    assert calls[0][1]['input'] == d.tobytes()
    # a wide (channels, samples) array is transposed
    calls.clear()
    w = np.arange(6, dtype='<f4').reshape(2, 3)
    A.encode(tmp_path / 'b.ogg', w, 8000, 'ogg')
    assert calls[0][1]['input'] == w.T.copy().tobytes()
    assert calls[0][0][calls[0][0].index('-ac') + 1] == '2'


# ------------------------------------------------------------------ load_stereo

def test_load_stereo_args(monkeypatch):
    seen = {}

    def load(path, **kw):
        seen.update(kw)
        return np.array([1.0, 2.0]), 0
    monkeypatch.setattr(A.librosa, 'load', load)
    y = A.load_stereo('x')
    assert seen == {'sr': 44100, 'mono': False}
    assert y.shape == (2, 2)


# ------------------------------------------------------------------ rocksmith_ogg

def _patch_ogg(monkeypatch, got, rec):
    monkeypatch.setattr(A, 'load_stereo', lambda p, sr: (rec.append(('load', sr)), np.ones((2, 8)))[1])
    monkeypatch.setattr(A, 'encode', lambda path, data, sr, kind: rec.append(('enc', sr, data.shape[0])))
    monkeypatch.setattr(A, 'duration', lambda p: got)


def test_rocksmith_ogg_default_sr_and_retries(monkeypatch):
    rec = []
    _patch_ogg(monkeypatch, 100.0, rec)
    with pytest.raises(RuntimeError):
        A.rocksmith_ogg('o', 'm', 0)
    assert rec[0] == ('load', 44100)
    encs = [r for r in rec if r[0] == 'enc']
    assert len(encs) == 3
    assert encs[0][1] == 44100


def test_rocksmith_ogg_shift_branches(monkeypatch):
    rec = []
    _patch_ogg(monkeypatch, 0.0, rec)
    # got far from expected -> raise, but take expected from the message via a matching duration instead
    for shift, n in ((0.5, 10), (-0.5, 6), (2.0, 16)):
        rec.clear()
        monkeypatch.setattr(A, 'duration', lambda p, n=n: n / 4)
        assert A.rocksmith_ogg('o', 'm', shift, sr=4) == n / 4
        assert [r for r in rec if r[0] == 'enc'][0][2] == n


def test_rocksmith_ogg_tolerance_boundary(monkeypatch):
    rec = []
    _patch_ogg(monkeypatch, 3.0, rec)                    # expected 2.0 (8 samples at sr 4), off by exactly 1.0
    assert A.rocksmith_ogg('o', 'm', 0, sr=4) == 2.0
    monkeypatch.setattr(A, 'duration', lambda p: 3.5)    # off by 1.5 -> bad
    with pytest.raises(RuntimeError):
        A.rocksmith_ogg('o', 'm', 0, sr=4, retries=2)


# ------------------------------------------------------------------ _hz

def test_hz_unsigned_input_does_not_wrap():
    r = A._hz(np.array([57, 69, 81], dtype=np.uint8))
    assert r[0] == pytest.approx(220.0)
    assert r[1] == pytest.approx(440.0)
    assert r[2] == pytest.approx(880.0)


# ------------------------------------------------------------------ _tone

def _ref(out_len, sr, t0, dur, midi, amp, decay, harm=(1.0, 0.5, 0.33, 0.2), release=0.06):
    out = np.zeros(out_len)
    i0 = int(t0 * sr)
    n = int(min(dur + release, 6.0) * sr)
    k = np.arange(n) / sr
    f = 440.0 * 2 ** ((midi - 69) / 12)
    env = np.minimum(1, k / 0.006) * np.exp(-k * decay)
    if dur < 6.0:
        env = env * np.clip((dur + release - k) / release, 0, 1)
    w = np.zeros(n)
    for j, a in enumerate(harm):
        w += a * np.sin(2 * np.pi * (j + 1) * f * k)
    out[i0:i0 + n] = amp * env * w
    return out


@pytest.mark.parametrize('dur,decay', [(0.1, 2.0), (0.5, 0.5), (3.0, 1.0), (8.0, 0.2)])
def test_tone_matches_reference(dur, decay):
    sr = 2000
    out = np.zeros(sr * 12)
    A._tone(out, sr, 0.25, dur, 62.3, 0.4, decay)
    ref = _ref(len(out), sr, 0.25, dur, 62.3, 0.4, decay)
    assert np.allclose(out, ref, atol=1e-9)
    assert np.abs(out).max() > 0.01
    assert np.count_nonzero(out) <= int(min(dur + 0.06, 6.0) * sr)     # cap at 6 s


def test_tone_adds_to_existing_signal():
    sr = 1000
    out = np.full(2000, 0.25)
    A._tone(out, sr, 0.0, 0.2, 60, 0.5, 1.0)
    ref = _ref(2000, sr, 0.0, 0.2, 60, 0.5, 1.0)
    assert np.allclose(out, 0.25 + ref, atol=1e-9)


def test_tone_length_limits():
    sr = 16
    # n == 8 samples is skipped, n == 9 is written
    out = np.zeros(100)
    A._tone(out, sr, 0.0, 0.0, 60, 1.0, 1.0, release=0.5)
    assert not out.any()
    A._tone(out, sr, 0.0, 0.0, 60, 1.0, 1.0, release=0.5625)
    assert np.allclose(out, _ref(100, sr, 0.0, 0.0, 60, 1.0, 1.0, release=0.5625), atol=1e-9)
    assert out.any()
    # i0 + n == len(out) is skipped, one sample less is written
    out = np.zeros(10 + 9)
    A._tone(out, sr, 10 / sr, 0.0, 60, 1.0, 1.0, release=0.5625)
    assert not out.any()
    out = np.zeros(10 + 10)
    A._tone(out, sr, 10 / sr, 0.0, 60, 1.0, 1.0, release=0.5625)
    assert out.any()
    # negative start is skipped
    out = np.zeros(100)
    A._tone(out, sr, -1.0, 0.5, 60, 1.0, 1.0)
    assert not out.any()
