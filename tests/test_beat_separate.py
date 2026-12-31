"""beat_tightness.separate_drums / _hpss_only with a fake torch + demucs (no model, no CPU time)."""
import sys
import types

import numpy as np
import pytest
import soundfile as sf

import beat_tightness as B


class _T(np.ndarray):
    def numpy(self):
        return np.asarray(self)


class _FakeModel:
    sources = ['bass', 'other', 'drums', 'vocals']

    def __init__(self, samplerate):
        self.samplerate = samplerate
        self.eval_calls = 0

    def eval(self):
        self.eval_calls += 1


def _fake_demucs(monkeypatch, samplerate):
    state = {'entered': 0, 'inside': None, 'inputs': [], 'kwargs': [], 'models': [], 'get': []}
    model = _FakeModel(samplerate)

    class NoGrad:
        def __enter__(self):
            state['entered'] += 1

        def __exit__(self, *a):
            state['entered'] -= 1

    torch = types.ModuleType('torch')
    torch.tensor = lambda a: np.array(a).view(_T)
    torch.no_grad = NoGrad
    torch.cuda = types.SimpleNamespace(is_available=lambda: False)     # no GPU: the CPU
    apply_mod = types.ModuleType('demucs.apply')

    def apply_model(m, x, **kw):
        state['inside'] = state['entered']
        state['inputs'].append(np.array(x))
        state['kwargs'].append(kw)
        state['models'].append(m)
        x = np.asarray(x)
        # source k is (k + 1) times the input: 'drums' (index 2) is 3x
        return np.stack([(k + 1) * x[0] for k in range(4)])[None].view(_T)

    apply_mod.apply_model = apply_model
    pre = types.ModuleType('demucs.pretrained')

    def get_model(name):
        state['get'].append(name)
        return model

    pre.get_model = get_model
    for k, v in (('torch', torch), ('demucs', types.ModuleType('demucs')), ('demucs.apply', apply_mod),
                 ('demucs.pretrained', pre)):
        monkeypatch.setitem(sys.modules, k, v)
    monkeypatch.setattr(B, '_MODELS', {})
    return state, model


def _expected(path, samplerate):
    import librosa
    y, _ = librosa.load(str(path), sr=samplerate, mono=False)
    y = np.atleast_2d(y)
    if y.shape[0] == 1:
        y = np.repeat(y, 2, axis=0)
    wav = y.astype(np.float32)
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + np.float32(1e-8)
    norm = (wav - mean) / std
    drums = (3 * norm * std + mean).mean(0)
    return y, norm, librosa.resample(drums, orig_sr=samplerate, target_sr=B.SR)


def test_separate_drums_mono_input_duplicated_normalised_and_resampled(tmp_path, monkeypatch):
    state, model = _fake_demucs(monkeypatch, 11025)
    rng = np.random.default_rng(3)
    p = tmp_path / 'a.wav'
    sf.write(str(p), (0.3 * rng.standard_normal(B.SR)).astype(np.float32), B.SR, subtype='FLOAT')
    out = B.separate_drums(p)
    y, norm, want = _expected(p, 11025)
    assert state['get'] == [B.DEMUCS_MODEL]
    assert model.eval_calls == 1
    x = state['inputs'][0]
    assert x.shape == (1, 2, y.shape[1])                         # mono -> 2 channels, batch axis in front
    assert np.allclose(x[0, 0], x[0, 1])
    assert np.allclose(x[0], norm, atol=1e-4)
    assert state['kwargs'] == [{'device': 'cpu', 'shifts': 0, 'progress': False}]
    assert state['inside'] == 1
    assert state['entered'] == 0       # inside torch.no_grad only
    assert state['models'] == [model]
    assert out.shape == want.shape
    assert abs(len(out) - B.SR) <= 2   # back at SR, not halved / doubled
    assert np.allclose(out, want, atol=1e-4)
    assert float(np.abs(out).max()) > 0.1


def test_separate_drums_caches_model_and_keeps_stereo_channels(tmp_path, monkeypatch):
    state, model = _fake_demucs(monkeypatch, B.SR)
    rng = np.random.default_rng(4)
    p = tmp_path / 's.wav'
    sf.write(str(p), (0.3 * rng.standard_normal((B.SR // 2, 2))).astype(np.float32), B.SR, subtype='FLOAT')
    out = B.separate_drums(p, 'mymodel')
    B.separate_drums(p, 'mymodel')
    assert state['get'] == ['mymodel']
    assert model.eval_calls == 1
    assert B._MODELS == {'mymodel': model}
    _, norm, want = _expected(p, B.SR)
    x = state['inputs'][0]
    assert x.shape == (1, 2, B.SR // 2)
    assert not np.allclose(x[0, 0], x[0, 1])
    assert np.allclose(x[0], norm, atol=1e-4)
    assert np.allclose(out, want, atol=1e-4)


def test_separate_drums_std_epsilon_matters_for_a_quiet_signal(tmp_path, monkeypatch):
    state, _ = _fake_demucs(monkeypatch, B.SR)
    rng = np.random.default_rng(5)
    p = tmp_path / 'q.wav'
    sf.write(str(p), (1e-8 * rng.standard_normal(B.SR // 2)).astype(np.float32), B.SR, subtype='FLOAT')
    out = B.separate_drums(p)
    _, norm, want = _expected(p, B.SR)
    assert np.allclose(state['inputs'][0][0], norm, rtol=1e-3, atol=1e-6)
    assert np.allclose(out, want, rtol=1e-3, atol=1e-12)


def test_separate_drums_without_demucs_exits_with_hint(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, 'demucs.apply', None)
    monkeypatch.setitem(sys.modules, 'demucs.pretrained', None)
    with pytest.raises(SystemExit) as e:
        B.separate_drums(tmp_path / 'x.wav')
    assert str(e.value).startswith('demucs is not installed in this Python (')
    assert '.venv_demucs' in str(e.value)


def test_hpss_only_runs_hpss_alone(monkeypatch):
    calls = []
    monkeypatch.setattr(B, 'analyze', lambda *a, **k: (calls.append((a, k)), 'R')[1])
    assert B._hpss_only('song.mp3') == 'R'
    assert calls == [(('song.mp3', ('hpss',)), {})]
