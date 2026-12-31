"""Mutation step 61: sjjgui.requirements (vtuple's non-digit text, find_demucs, directx_ok)."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import make_all  # noqa: E402
import sjjgui.requirements as R  # noqa: E402


def test_vtuple_text_before_a_dot_is_not_a_group():
    assert R.vtuple('a.1') == ()
    assert R.vtuple('a.1.2') == (1, 2)


def _py(tmp_path, name):
    p = tmp_path / name
    p.write_text('')
    return str(p)


def test_find_demucs_takes_the_beat_python_and_probes_it_exactly(tmp_path, monkeypatch):
    beat = Path(_py(tmp_path, 'beat.exe'))
    monkeypatch.setattr(make_all, 'beat_python', lambda cfg: beat)      # a Path: it is str()-ed
    monkeypatch.setattr(R, 'NOWIN', 4242)
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, stdout='demucs 4.0.1', stderr='')
    monkeypatch.setattr(subprocess, 'run', run)
    assert R.find_demucs() == (str(beat), (4, 0, 1))
    cmd, kw = calls[0]
    assert cmd == [str(beat), '-c', R.DEMUCS_PROBE]
    assert kw == {'capture_output': True, 'text': True, 'timeout': 120, 'creationflags': 4242}


def test_find_demucs_skips_missing_files_and_tries_the_next_after_an_error(tmp_path, monkeypatch):
    user = _py(tmp_path, 'user.exe')
    beat = _py(tmp_path, 'beat.exe')
    monkeypatch.setattr(make_all, 'beat_python', lambda cfg: beat)
    ran = []

    def run(cmd, **kw):
        ran.append(cmd[0])
        if cmd[0] == user:
            raise OSError('cannot start')
        return subprocess.CompletedProcess(cmd, 0, stdout='4.1', stderr='')
    monkeypatch.setattr(subprocess, 'run', run)
    assert R.find_demucs(user) == (beat, (4, 1))                         # the error does not stop the search
    ran.clear()
    assert R.find_demucs(str(tmp_path / 'missing.exe')) == (beat, (4, 1))
    assert ran == [beat]                                                 # a missing file is never run


def test_find_demucs_without_any_python(tmp_path, monkeypatch):
    monkeypatch.setattr(make_all, 'beat_python', lambda cfg: str(tmp_path / 'none.exe'))
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: (_ for _ in ()).throw(AssertionError('run')))
    assert R.find_demucs() == (None, None)


def test_directx_ok_looks_in_system32_of_systemroot_default_c_windows(monkeypatch):
    seen = []

    class FakePath:
        def __init__(self, p):
            seen.append(p)
            self.parts = [p]

        def __truediv__(self, other):
            self.parts.append(other)
            return self

        def is_file(self):
            seen.append(tuple(self.parts))
            return True
    monkeypatch.setattr(R, 'Path', FakePath)
    monkeypatch.delenv('SystemRoot', raising=False)
    assert R.directx_ok() is True
    assert seen[0] == r'C:\Windows'
    assert seen[1] == (r'C:\Windows', 'System32', 'd3dx9_43.dll')
    seen.clear()
    monkeypatch.setenv('SystemRoot', 'X:/root')
    R.directx_ok()
    assert seen[0] == 'X:/root'
