"""tools/sjjrs/rsbuild.py: finding dotnet and rebuilding RsBuild only when it is stale."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from sjjrs import rsbuild


def set_times(p, dll, t):
    """Sources at t, the dll (built) at t + 10."""
    for f in (p / 'Program.fs', p / 'RsBuild.fsproj'):
        os.utime(f, (t, t))
    os.utime(dll, (t + 10, t + 10))


@pytest.fixture
def proj(tmp_path, monkeypatch):
    p = tmp_path / 'RsBuild'
    dll = p / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll'
    dll.parent.mkdir(parents=True)
    (p / 'Program.fs').write_text('fs')
    (p / 'RsBuild.fsproj').write_text('proj')
    dll.write_text('dll')
    monkeypatch.setattr(rsbuild, 'PROJ', p)
    monkeypatch.setattr(rsbuild, 'DLL', dll)
    set_times(p, dll, 100)
    return p


def make_clone(tmp_path, **times):
    clone = tmp_path / 'clone'
    (clone / '.git').mkdir(parents=True, exist_ok=True)
    for n, t in times.items():
        f = clone / '.git' / n
        f.write_text('x')
        os.utime(f, (t, t))
    return clone


def test_constants():
    assert rsbuild.DLL == rsbuild.PROJ / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll'
    assert rsbuild.PROJ.name == 'RsBuild'
    assert len(rsbuild.DOTNET_CANDIDATES) == 3


def test_missing_dll_is_stale(proj):
    rsbuild.DLL.unlink()
    assert rsbuild.stale()


def test_up_to_date_is_not_stale(proj):
    assert not rsbuild.stale()


@pytest.mark.parametrize('name', ['Program.fs', 'RsBuild.fsproj'])
def test_dll_older_than_source_is_stale(proj, name):
    os.utime(proj / name, (500, 500))
    assert rsbuild.stale()


def test_dll_older_than_clone_head_is_stale(proj, tmp_path):
    assert not rsbuild.stale(make_clone(tmp_path, HEAD=50))
    assert rsbuild.stale(make_clone(tmp_path, HEAD=500))


@pytest.mark.parametrize('name', ['FETCH_HEAD', 'ORIG_HEAD'])
def test_other_git_files_count(proj, tmp_path, name):
    assert rsbuild.stale(make_clone(tmp_path, HEAD=50, **{name: 500}))


def test_clone_without_git_is_ignored(proj, tmp_path):
    (tmp_path / 'clone').mkdir()
    assert not rsbuild.stale(tmp_path / 'clone')


def test_ensure_builds_only_when_stale(proj, monkeypatch):
    calls = []
    monkeypatch.setattr(rsbuild.subprocess, 'run',
                        lambda cmd, **kw: calls.append((cmd, kw)) or SimpleNamespace(returncode=7))
    assert rsbuild.ensure('dotnet', {'a': '1'}) == 0
    assert calls == []
    os.utime(proj / 'Program.fs', (500, 500))
    assert rsbuild.ensure('dotnet', {'a': '1'}) == 7
    assert calls == [(['dotnet', 'build', '-c', 'Release', rsbuild.NUGET_SOURCE, str(proj)], {'env': {'a': '1'}})]
    assert rsbuild.NUGET_SOURCE == '-p:RestoreAdditionalProjectSources=https://api.nuget.org/v3/index.json'


def test_sources_still_count_with_a_clone(proj, tmp_path):
    clone = make_clone(tmp_path, HEAD=50)
    os.utime(proj / 'Program.fs', (500, 500))
    assert rsbuild.stale(clone)                       # the clone's files are added to the sources, not instead of them


def test_a_source_as_old_as_the_dll_is_not_stale(proj):
    os.utime(proj / 'Program.fs', (110, 110))         # same mtime as the dll: built from it
    assert not rsbuild.stale()


def test_ensure_checks_the_clone(proj, tmp_path, monkeypatch):
    monkeypatch.setattr(rsbuild.subprocess, 'run', lambda cmd, **kw: SimpleNamespace(returncode=7))
    assert rsbuild.ensure('dotnet', {}, make_clone(tmp_path, HEAD=500)) == 7


def test_find_dotnet(monkeypatch):
    monkeypatch.setattr(rsbuild.shutil, 'which', lambda n: 'found')
    assert rsbuild.find_dotnet() == 'found'
    monkeypatch.setattr(rsbuild.shutil, 'which', lambda n: None)
    last = rsbuild.DOTNET_CANDIDATES[-1]
    monkeypatch.setattr(rsbuild.Path, 'exists', lambda self: self == Path(last))
    assert rsbuild.find_dotnet() == last
    monkeypatch.setattr(rsbuild.Path, 'exists', lambda self: False)
    assert rsbuild.find_dotnet() is None
