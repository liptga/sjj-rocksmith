"""Mutation step 144: sjj_gui.vtuple / find_dotnet."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_gui as g  # noqa: E402
import sjjgui.requirements  # noqa: E402

PF = r'C:\Program Files\dotnet\dotnet.exe'


def test_vtuple_keeps_at_most_four_components():
    assert g.vtuple('1.2.3.4.5.6') == (1, 2, 3, 4)


def test_find_dotnet_probes_user_path_then_which_then_program_files(monkeypatch):
    asked, seen = [], []
    monkeypatch.setattr(g.shutil, 'which', lambda n: asked.append(n) or 'W:/dotnet')

    class FakePath:
        def __init__(self, p):
            self.p = p

        def is_file(self):
            seen.append(self.p)
            return False
    monkeypatch.setattr(sjjgui.requirements, 'Path', FakePath)
    assert g.find_dotnet('U:/dotnet') == (None, None)
    assert asked == ['dotnet']
    assert seen == ['U:/dotnet', 'W:/dotnet', *g.rsbuild.DOTNET_CANDIDATES]


def test_find_dotnet_runs_list_sdks_and_takes_the_newest(tmp_path, monkeypatch):
    exe = tmp_path / 'dotnet.exe'
    exe.write_text('x')
    calls = []

    def fake_run(*a, **kw):
        calls.append((a, kw))
        return SimpleNamespace(stdout='6.0.9 [x]\n8.0.100 [y]\n7.0.400 [z]\nnote 9.9.9\n')
    monkeypatch.setattr(g.subprocess, 'run', fake_run)
    assert g.find_dotnet(str(exe)) == (str(exe), (8, 0, 100))
    assert calls == [(([str(exe), '--list-sdks'],),
                      dict(capture_output=True, text=True, timeout=30, creationflags=g.NOWIN))]


def test_find_dotnet_no_sdks_gives_none_and_failed_probe_tries_next(tmp_path, monkeypatch):
    a, b = tmp_path / 'a.exe', tmp_path / 'b.exe'
    a.write_text('x')
    b.write_text('x')
    monkeypatch.setattr(g.shutil, 'which', lambda n: str(b))

    def fake_run(cmd, **kw):
        if cmd[0] == str(a):
            raise OSError('boom')
        return SimpleNamespace(stdout='')
    monkeypatch.setattr(g.subprocess, 'run', fake_run)
    assert g.find_dotnet(str(a)) == (str(b), None)
    monkeypatch.setattr(g.subprocess, 'run',
                        lambda cmd, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 1)))
    assert g.find_dotnet(str(a))[0] != str(a)
