"""audio.warm_numba: librosa's numba kernels are compiled once before the worker pools start, and a broken numba
cache (left by workers that compiled the same kernel at once) is deleted and rebuilt."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sjjrs import audio as AU


def _fake_run(monkeypatch, codes):
    calls = []

    def run(cmd, check=False):
        calls.append((cmd, check))
        code = codes[len(calls) - 1]
        if check and code:
            raise subprocess.CalledProcessError(code, cmd)
        return SimpleNamespace(returncode=code)
    monkeypatch.setattr(AU.subprocess, 'run', run)
    return calls


def _cache(monkeypatch, tmp_path):
    pkg = tmp_path / 'librosa'
    (pkg / 'util' / '__pycache__').mkdir(parents=True)
    files = [pkg / 'util' / '__pycache__' / 'utils._localmin-1.py315.nbi',
             pkg / 'util' / '__pycache__' / 'utils._localmin-1.py315.1.nbc']
    for f in files:
        f.write_bytes(b'x')
    keep = pkg / 'util' / '__pycache__' / 'utils.cpython-315.pyc'
    keep.write_bytes(b'x')
    monkeypatch.setattr(AU.librosa, '__file__', str(pkg / '__init__.py'))
    return files, keep


def test_the_cache_files_are_the_nbi_and_nbc_files_under_librosa(monkeypatch, tmp_path):
    files, _ = _cache(monkeypatch, tmp_path)
    assert sorted(AU.numba_cache_files()) == sorted(files)


def test_a_good_cache_is_warmed_up_by_one_child_and_kept(monkeypatch, tmp_path, capsys):
    files, _ = _cache(monkeypatch, tmp_path)
    calls = _fake_run(monkeypatch, [0])
    AU.warm_numba()
    tools = str(Path(AU.__file__).resolve().parents[1])
    assert calls == [([sys.executable, '-c', AU.WARM_UP_CODE, tools], False)]
    assert all(f.exists() for f in files)
    assert capsys.readouterr().out == ''


def test_a_crashing_child_deletes_the_cache_and_warms_up_again(monkeypatch, tmp_path, capsys):
    files, keep = _cache(monkeypatch, tmp_path)
    calls = _fake_run(monkeypatch, [3221225477, 0])
    AU.warm_numba()
    assert [c[1] for c in calls] == [False, True]
    assert calls[0][0] == calls[1][0]
    assert not any(f.exists() for f in files)
    assert keep.exists()
    assert capsys.readouterr().out == 'librosa numba cache was broken: deleted and rebuilt\n'


def test_a_second_crash_stops(monkeypatch, tmp_path):
    _cache(monkeypatch, tmp_path)
    _fake_run(monkeypatch, [1, 1])
    with pytest.raises(subprocess.CalledProcessError):
        AU.warm_numba()


def test_the_warm_up_runs_onset_detection_and_pyin(monkeypatch):
    seen = []
    monkeypatch.setattr(AU.librosa.onset, 'onset_detect', lambda **kw: seen.append(('onset', kw)))
    monkeypatch.setattr(AU.librosa, 'pyin', lambda y, **kw: seen.append(('pyin', len(y), str(y.dtype), kw)))
    AU._numba_warm_up()
    onset = seen[0][1]
    assert seen[0][0] == 'onset'
    assert len(onset.pop('y')) == 22050
    assert onset == {'sr': 22050, 'units': 'time', 'backtrack': True}
    assert seen[1] == ('pyin', 22050, 'float32', {'fmin': 40, 'fmax': 400, 'sr': 22050, 'frame_length': 2048})


def test_the_child_command_really_warms_up():
    tools = str(Path(AU.__file__).resolve().parents[1])
    r = subprocess.run([sys.executable, '-c', AU.WARM_UP_CODE, tools], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
