"""Mutation-testing step 119: exact messages, commands and paths of make_all.step_setup."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import make_all as MA

REL = Path('RsBuild') / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll'


@pytest.fixture
def cfg():
    return {'rocksmith': {'rocksmith2014net_repo': 'https://git/repo', 'rocksmith2014net_dir': 'clone'}}


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Everything present; subprocess.run is recorded in env.calls."""
    clone = tmp_path / 'clone'
    (clone / 'samples' / 'DLCBuilder.Domain').mkdir(parents=True)
    (tmp_path / REL).parent.mkdir(parents=True)
    (tmp_path / REL).write_text('dll')
    monkeypatch.setattr(MA, 'find_dotnet', lambda: 'dotnet')
    monkeypatch.setattr(MA, 'HERE', tmp_path)
    monkeypatch.setattr(MA.rsbuild, 'PROJ', tmp_path / 'RsBuild')
    monkeypatch.setattr(MA.rsbuild, 'DLL', tmp_path / REL)
    monkeypatch.setenv('RS2014NET', str(clone))
    monkeypatch.setenv('WWISEROOT', 'C:/Wwise')
    st = SimpleNamespace(calls=[], stdout='10.0.100 [x]\n', build_rc=0, clone=clone)

    def fake(cmd, **kw):
        st.calls.append((list(cmd), kw))
        return SimpleNamespace(stdout=st.stdout, returncode=st.build_rc if cmd[1] == 'build' else 0)
    monkeypatch.setattr(MA.subprocess, 'run', fake)
    ran = []
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: ran.append([str(c) for c in cmd]) or SimpleNamespace(returncode=0))
    st.ran = ran
    return st


def test_all_present_runs_only_the_sdk_query(cfg, env, tmp_path):
    ctx = {}
    MA.step_setup(cfg, ctx)
    # right clone sample dir and builder dll found: no git clone, no dotnet build
    assert env.ran == []
    assert len(env.calls) == 1
    cmd, kw = env.calls[0]
    assert cmd == ['dotnet', '--list-sdks']
    assert kw.get('capture_output') is True
    assert kw.get('text') is True
    assert ctx['rsbuild'] == tmp_path / REL


def test_sdk_list_is_matched_per_line(cfg, env):
    env.stdout = '8.0.100 [x]\n10.0.100 [y]\n'
    MA.step_setup(cfg, {})


def test_missing_python_packages_message(cfg, monkeypatch):
    real = __import__
    names = {'pymupdf', 'music21', 'librosa', 'numpy', 'imageio_ffmpeg', 'matplotlib'}

    def fake(name, *a, **k):
        if name in names:
            raise ImportError(name)
        return real(name, *a, **k)
    monkeypatch.setattr('builtins.__import__', fake)
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, {})
    assert str(e.value) == ('missing Python packages: pymupdf, music21, librosa, numpy, imageio-ffmpeg, '
                            'matplotlib\n  run: pip install -r requirements.txt')


def test_dotnet_messages(cfg, env, monkeypatch):
    monkeypatch.setattr(MA, 'find_dotnet', lambda: None)
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, {})
    assert str(e.value) == ('the .NET 10 SDK is missing (needed to build the packages).\n'
                            '  run: winget install Microsoft.DotNet.SDK.10   (or https://dotnet.microsoft.com/download)')
    monkeypatch.setattr(MA, 'find_dotnet', lambda: 'dotnet')
    env.stdout = '8.0.100 [x]\n'
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, {})
    assert str(e.value) == 'the installed .NET SDKs are too old (8.0.100 [x]); the .NET 10 SDK is needed.'
    env.stdout = ''
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, {})
    assert str(e.value) == 'the installed .NET SDKs are too old (none); the .NET 10 SDK is needed.'


def test_clone_dir_resolution(cfg, env, monkeypatch, tmp_path):
    # relative: resolved against ROOT
    monkeypatch.delenv('RS2014NET')
    monkeypatch.setattr(MA.config, 'ROOT', tmp_path)
    ctx = {}
    MA.step_setup(cfg, ctx)
    assert ctx['env']['RS2014NET'] == str((tmp_path / 'clone').resolve())
    # absolute: kept as written (not resolved)
    (tmp_path / 'a').mkdir()
    odd = tmp_path / 'a' / '..' / 'clone'
    monkeypatch.setenv('RS2014NET', str(odd))
    monkeypatch.setattr(MA.config, 'ROOT', tmp_path / 'a')
    ctx = {}
    MA.step_setup(cfg, ctx)
    assert ctx['env']['RS2014NET'] == str(odd)


def test_clone_creates_parents_and_announces(cfg, env, monkeypatch, tmp_path, capsys):
    deep = tmp_path / 'deep' / 'er' / 'clone'
    monkeypatch.setenv('RS2014NET', str(deep))
    MA.step_setup(cfg, {})
    assert deep.parent.is_dir()
    assert env.ran[0][:5] == ['git', 'clone', '--depth', '1', 'https://git/repo']
    assert env.ran[0][5] == str(deep)
    assert f'  cloning https://git/repo into {deep}\n' in capsys.readouterr().out


def test_wwise_lookup_and_warning(cfg, env, monkeypatch, capsys):
    monkeypatch.delenv('WWISEROOT')
    seen = []
    monkeypatch.setattr(MA.glob, 'glob', lambda p: seen.append(p) or ['X:/Wwise 2022'])
    MA.step_setup(cfg, {})
    assert seen == [r'C:\Program Files*\Audiokinetic\Wwise*']
    assert '  Wwise: X:/Wwise 2022\n' in capsys.readouterr().out
    monkeypatch.setattr(MA.glob, 'glob', lambda p: [])
    MA.step_setup(cfg, {})
    assert capsys.readouterr().out == (
        '  WARNING: Wwise (2019-2023) not found; the audio conversion in the build step will fail.\n'
        '           Install Wwise (as for DLC Builder) or set WWISEROOT.\n')


def test_builder_build_command_and_failure(cfg, env, tmp_path):
    (tmp_path / REL).unlink()
    ctx = {}
    MA.step_setup(cfg, ctx)
    cmd, kw = env.calls[1]
    assert cmd == ['dotnet', 'build', '-c', 'Release', MA.rsbuild.NUGET_SOURCE, str(tmp_path / 'RsBuild')]
    assert kw['env'] == ctx['env']
    assert ctx['env']['RS2014NET'] == str(env.clone)
    env.build_rc = 1
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, {})
    assert str(e.value) == 'building tools/RsBuild failed (see the messages above)'
