"""Mutation tests of beat_tightness: hpss margin, file_hash, drums_stem cache, analyze trimming."""
import numpy as np
import pytest

import beat_tightness as B


def test_hpss_margin_is_one_and_three(monkeypatch):
    import librosa
    seen = {}

    def fake(S, **kw):
        seen.update(kw)
        return S, S
    monkeypatch.setattr(librosa.decompose, 'hpss', fake)
    B.hpss(np.sin(np.arange(4096) / 7.0).astype(np.float32))
    assert seen == {'margin': (1.0, 3.0)}


def test_file_hash_is_eight_chars(monkeypatch):
    monkeypatch.setattr(B, 'mp3_sha256', lambda p: 'abcdefghijklmnop')
    assert B.file_hash('x.mp3') == 'abcdefgh'


def _stem_y():
    return np.array([0.25, -0.5, 1.5, -1.5, 0.0], dtype=np.float64)


def test_drums_stem_without_cache_is_float32():
    y = B.drums_stem('a.mp3', None, lambda p: _stem_y())
    assert y.dtype == np.float32
    assert list(y) == [0.25, -0.5, 1.5, -1.5, 0.0]


def test_drums_stem_cache_write_and_hit(tmp_path, monkeypatch):
    import soundfile as sf
    monkeypatch.setattr(B, 'file_hash', lambda p: 'h')
    cache = tmp_path / 'deep' / 'er'
    y = B.drums_stem('a.mp3', cache, lambda p: _stem_y())
    f = cache / f'a.h.s{B.DEMUCS_SHIFTS}.drums.flac'
    assert sf.info(str(f)).subtype == 'PCM_24'
    assert y.dtype == np.float32
    assert float(y.max()) <= 1.0
    assert float(y.min()) >= -1.0
    assert abs(y[0] - 0.25) < 1e-6
    assert abs(y[1] + 0.5) < 1e-6
    assert y[2] > 0.999
    assert y[3] < -0.999
    y2 = B.drums_stem('a.mp3', cache, lambda p: pytest.fail('separated again'))
    assert y2.dtype == np.float32
    assert np.array_equal(y, y2)
    f.unlink()
    B.drums_stem('a.mp3', cache, lambda p: _stem_y())   # folder already there
    assert f.exists()


def test_analyze_trims_both_to_the_shorter(monkeypatch):
    lens = []
    monkeypatch.setattr(B, 'load_mono', lambda p: np.zeros(100, np.float32))
    monkeypatch.setattr(B, 'drums_stem', lambda p, c, s: np.zeros(70, np.float32))
    monkeypatch.setattr(B, 'spectrum', lambda y: lens.append(len(y)) or y)
    monkeypatch.setattr(B, 'features', lambda P, S: {})
    monkeypatch.setattr(B, 'evaluate', lambda f, m: {'score': 1.0})
    B.analyze('x', methods=('demucs',))
    assert lens == [70, 70]
    lens.clear()
    monkeypatch.setattr(B, 'drums_stem', lambda p, c, s: np.zeros(130, np.float32))
    B.analyze('x', methods=('demucs',))
    assert lens == [100, 100]
