"""The tools that count their songs tell the window how far they are (sjjrs/progress.py): sjj_rs and tap_check per
finished song, build_dlc per package of RsBuild."""
import io
import subprocess
from types import SimpleNamespace

import pytest

import build_dlc as BD
import sjj_rs as SR
import tap_check as TC
from sjjrs import progress


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setenv(progress.ENV_VAR, '0.25:0.75')


def lines(capsys):
    return [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith(progress.PREFIX)]


def test_sjj_rs_reports_every_finished_song(window, monkeypatch, capsys):
    monkeypatch.setattr(SR, '_worker', lambda arg: {'number': arg[0]})
    monkeypatch.setattr(SR, '_line', lambda r: f"line {r['number']}")
    assert SR._run_songs([5, 9], {}, 1) == [{'number': 5}, {'number': 9}]
    assert lines(capsys) == ['##PROGRESS 0.5000 song 5 (1/2)', '##PROGRESS 0.7500 song 9 (2/2)']


def test_sjj_rs_in_a_pool_reports_too(window, monkeypatch, capsys):
    class Pool:
        def __init__(self, jobs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, items):
            return [fn(i) for i in items]
    monkeypatch.setattr(SR, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(SR.AU, 'warm_numba', lambda: None)
    monkeypatch.setattr(SR, '_worker', lambda arg: {'number': arg[0]})
    monkeypatch.setattr(SR, '_line', lambda r: 'x')
    SR._run_songs([1, 2, 3, 4], {}, 2)
    assert lines(capsys)[-1] == '##PROGRESS 0.7500 song 4 (4/4)'


def test_tap_check_reports_every_checked_song(window, monkeypatch, capsys):
    monkeypatch.setattr(TC, '_worker', lambda arg: {'number': arg[0]})
    monkeypatch.setattr(TC, '_line', lambda r: 'x')
    TC._run_songs([3, 4], {}, 1)
    assert lines(capsys) == ['##PROGRESS 0.5000 tap check 1/2', '##PROGRESS 0.7500 tap check 2/2']


def test_tap_check_in_a_pool_reports_too(window, monkeypatch, capsys):
    class Pool:
        def __init__(self, jobs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, items):
            return [fn(i) for i in items]
    monkeypatch.setattr(TC, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(TC.AUD, 'warm_numba', lambda: None)
    monkeypatch.setattr(TC, '_worker', lambda arg: {'number': arg[0]})
    monkeypatch.setattr(TC, '_line', lambda r: 'x')
    TC._run_songs([3, 4, 5], {}, 2)
    assert lines(capsys)[-1] == '##PROGRESS 0.7500 tap check 3/3'


def test_rsbuild_runs_unchanged_without_a_window(monkeypatch):
    monkeypatch.delenv(progress.ENV_VAR, raising=False)
    seen = []
    monkeypatch.setattr(BD.subprocess, 'run', lambda argv, **kw: seen.append((argv, kw)) or SimpleNamespace(returncode=0))
    assert BD._run_rsbuild(['dotnet', 'x']).returncode == 0
    assert seen[0][0] == ['dotnet', 'x'] and 'stdout' not in seen[0][1]
    assert seen[0][1]['env']['PYTHONUTF8'] == '1'


def test_rsbuild_output_is_passed_on_and_counts_the_packages(window, capsys):
    code = ('import sys\n'
            'print("[1/2] a.rs2dlc"); sys.stdout.flush()\n'
            'print("   -> out.psarc"); sys.stdout.flush()\n'
            'print("[2/2] b.rs2dlc"); print("done, 0 failed")\n')
    r = BD._run_rsbuild([__import__('sys').executable, '-c', code])
    assert r.returncode == 0
    out = capsys.readouterr().out
    assert '   -> out.psarc' in out and 'done, 0 failed' in out
    assert [ln for ln in out.splitlines() if ln.startswith('##PROGRESS')] == [
        '##PROGRESS 0.5000 package 1/2', '##PROGRESS 0.7500 package 2/2']


def test_rsbuild_pipe_closes_even_when_the_run_fails(window, monkeypatch):
    def boom(argv, **kw):
        raise OSError('no dotnet')
    monkeypatch.setattr(BD.subprocess, 'run', boom)
    with pytest.raises(OSError):
        BD._run_rsbuild(['dotnet'])
