import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import build_dlc as BD

VER = BD.config.version()        # the real VERSION file: the move step tags every package's file name with it


def project(folder, n, suffix='', title=None, prefix=''):
    """Write a DLC Builder project of song n (package `suffix`) in `folder` with its referenced files; returns its path."""
    folder.mkdir(parents=True, exist_ok=True)
    base = folder.parent if prefix else folder
    refs = [f'{n:03d}_lead.xml', f'{n:03d}_vocals{suffix}.xml', f'{n:03d}.ogg', f'{n:03d}_preview.wav',
            f'{n:03d}_cover{suffix}.png']
    for name in refs:
        (base / name).write_text('x')
    data = {
        'Version': '1', 'DLCKey': f'sjjh{n:03d}{suffix}',
        'ArtistName': {'Value': 'Dal', 'SortValue': 'Dal'},
        'Title': {'Value': title or f'{n:03d} - Song{suffix}', 'SortValue': title or f'{n:03d} - Song{suffix}'},
        'AlbumArtFile': prefix + refs[4],
        'AudioFile': {'Path': prefix + refs[2], 'Volume': -7.0},
        'AudioPreviewFile': {'Path': prefix + refs[3], 'Volume': -7.0},
        'Arrangements': [{'Case': 'Instrumental', 'Fields': [{'XML': prefix + refs[0]}]},
                         {'Case': 'Vocals', 'Fields': [{'XML': prefix + refs[1]}]}],
    }
    path = folder / f'{n:03d}{suffix}.rs2dlc'
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def package_name(path, sfx='p', ver=None):
    stem = BD.package_stem(json.loads(Path(path).read_text(encoding='utf-8')))
    return f'{stem}_V{ver}_{sfx}.psarc' if ver else f'{stem}_{sfx}.psarc'


def fake_rsbuild(files, sfxs=('p',)):
    for f in files:                                      # RsBuild leaves the packages next to every project file
        for sfx in sfxs:
            Path(f).parent.joinpath(package_name(f, sfx)).write_text('pkg')


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    root = data / 'rs' / 'H'
    for n in (1, 2, 3):
        d = root / f'{n:03d}'
        project(d, n)
        for name in ('auto_showlights.xml', f'{n:03d}_report.json'):
            (d / name).write_text('x')
    cfg = {'data_dir': str(data), 'rocksmith': {'dlc_dir': 'dlc'}}
    monkeypatch.setattr(BD.config, 'load', lambda: cfg)
    dll = tmp_path / 'RsBuild.dll'
    dll.write_text('dll')
    monkeypatch.setattr(BD, 'DLL', dll)
    monkeypatch.setattr(BD.rsbuild, 'DLL', dll)
    monkeypatch.setattr(BD, 'dotnet', lambda: 'dotnet')
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == 'dotnet' and cmd[1] == str(dll):
            fake_rsbuild(cmd[4:])
        return SimpleNamespace(returncode=fake_run.rc)
    fake_run.rc = 0
    monkeypatch.setattr(subprocess, 'run', fake_run)
    projects = []
    monkeypatch.setattr(BD.make_projects, 'make_project', lambda *args: projects.append(args))
    return SimpleNamespace(data=data, root=root, out=BD.config.gen_dir(cfg) / 'dlc' / 'H', calls=calls, run=fake_run, dll=dll,
                           projects=projects)


def run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['build_dlc.py', *args])
    with pytest.raises(SystemExit) as e:
        BD.main()
    return e.value.code


def _stamp(path, t):
    os.utime(path, (t, t))


def _built_package(env, n, t, sfx='p', suffix=''):
    env.out.mkdir(parents=True, exist_ok=True)
    pkg = env.out / package_name(env.root / f'{n:03d}' / f'{n:03d}{suffix}.rs2dlc', sfx, VER)
    pkg.write_text('pkg')
    _stamp(pkg, t)
    return pkg


def _build_call(env):
    return next((c for c in env.calls if c[:2] == ['dotnet', str(env.dll)]), None)


def test_dotnet_lookup(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(BD.shutil, 'which', lambda n: None)
    monkeypatch.setattr(BD.Path, 'exists', lambda self: False)
    with pytest.raises(SystemExit) as e:
        BD.dotnet()
    assert 'dotnet not found' in str(e.value)
    monkeypatch.setattr(BD.shutil, 'which', lambda n: 'C:/dn/dotnet.exe')
    assert BD.dotnet() == 'C:/dn/dotnet.exe'
    monkeypatch.setattr(BD.shutil, 'which', lambda n: None)
    monkeypatch.setattr(BD.Path, 'exists', lambda self: True)
    assert BD.dotnet().endswith('dotnet.exe')


def test_package_stem_follows_dlc_builders_file_name_rule():
    data = {'Version': '1', 'ArtistName': {'SortValue': 'Enekeljunk orommel'},
            'Title': {'SortValue': '003 - Adj erot, adj remenyt! [drop D]'}}
    assert BD.package_stem(data) == 'Enekeljunk-orommel_003---Adj-erot-adj-remenyt-drop-D_v1'


def test_project_inputs_are_resolved_against_the_project_folder(tmp_path):
    path = project(tmp_path / '001' / 'g', 1, 'g', prefix='../')
    inputs = BD.project_inputs(path, json.loads(path.read_text(encoding='utf-8')))
    assert inputs[0] == path
    assert sorted(p.name for p in inputs[1:]) == ['001.ogg', '001_coverg.png', '001_lead.xml', '001_preview.wav',
                                                  '001_vocalsg.xml']
    assert all(p.parent == path.parent / '..' for p in inputs[1:])
    assert BD.project_inputs(path, {}) == [path]


def test_builds_every_project_and_collects_the_packages(env, monkeypatch, capsys):
    code = run_main(monkeypatch, '--data', str(env.data))
    assert code == 0
    assert sorted(p.name for p in env.out.glob(f'*_V{VER}_p.psarc')) == [
        f'Dal_00{n}---Song_v1_V{VER}_p.psarc' for n in (1, 2, 3)]
    assert not list(env.root.glob('*/*_p.psarc'))                     # moved, not copied
    out = capsys.readouterr().out
    assert '0 packages already built' in out
    assert '3 to build' in out
    assert [p[0].name for p in env.projects] == ['001', '002', '003']
    assert not any('make_projects.py' in ' '.join(map(str, c)) for c in env.calls)     # in-process, no interpreter per song
    build = _build_call(env)
    assert build[2] == '--jobs'
    assert int(build[3]) >= 1
    assert build[4:] == [str(env.root / f'00{n}' / f'00{n}.rs2dlc') for n in (1, 2, 3)]      # project files


def test_jobs_flag_overrides_the_settings_file_default(env, monkeypatch):
    run_main(monkeypatch, '--data', str(env.data), '--jobs', '2')
    assert _build_call(env)[2:4] == ['--jobs', '2']


def test_jobs_defaults_to_the_settings_file_value(env, monkeypatch):
    BD.config.load().setdefault('rocksmith', {})['jobs'] = 7
    run_main(monkeypatch, '--data', str(env.data))
    assert _build_call(env)[2:4] == ['--jobs', '7']


def test_up_to_date_projects_are_skipped(env, monkeypatch, capsys):
    _built_package(env, 1, time.time() + 1000)                         # newer than every input of song 1
    _built_package(env, 2, 1000)                                       # older than the inputs of song 2
    run_main(monkeypatch, '--data', str(env.data), '--no-projects')
    assert '1 packages already built' in capsys.readouterr().out
    assert [os.path.basename(f) for f in _build_call(env)[4:]] == ['002.rs2dlc', '003.rs2dlc']
    assert not env.projects


def test_only_the_outdated_package_of_a_song_is_rebuilt(env, monkeypatch, capsys):
    green = project(env.root / '001' / 'g', 1, 'g', prefix='../')
    for n in (1, 2, 3):
        _built_package(env, n, 5000)
    blue_pkg = env.out / package_name(env.root / '001' / '001.rs2dlc', ver=VER)
    green_pkg = env.out / package_name(green, ver=VER)
    green_pkg.write_text('old green')
    _stamp(green_pkg, 5000)
    for f in env.root.rglob('*'):
        if f.is_file():
            _stamp(f, 1000)
    _stamp(env.root / '001' / '001_vocalsg.xml', 6000)                # only the green package's vocals changed
    stale_blue = env.root / '001' / 'Dal_001---Song_v1_p.psarc'       # a blue leftover next to its project: kept
    stale_blue.write_text('leftover')
    stale_green = green.parent / 'Old_g_p.psarc'
    stale_green.write_text('stale')
    seen = []
    real = env.run

    def spying(cmd, **kw):
        if cmd[:2] == ['dotnet', str(env.dll)]:
            seen.append(stale_green.exists())
        return real(cmd, **kw)
    spying.rc = 0
    monkeypatch.setattr(subprocess, 'run', spying)
    assert run_main(monkeypatch, '--data', str(env.data), '--no-projects') == 0
    out = capsys.readouterr().out
    assert '3 packages already built' in out
    assert '1 to build' in out
    assert _build_call(env)[4:] == [str(green)]
    assert seen == [False]
    assert green_pkg.read_text() == 'pkg'                              # the new build replaced it
    assert blue_pkg.read_text() == 'pkg'
    assert blue_pkg.stat().st_mtime == 5000
    assert stale_blue.exists()                                         # not a project that was built: left alone


@pytest.mark.parametrize('name', ['001.rs2dlc', '001_lead.xml', '001_vocals.xml', '001.ogg', '001_preview.wav',
                                  '001_cover.png'])
def test_every_referenced_file_makes_the_package_outdated(env, monkeypatch, name):
    for f in (env.root / '001').iterdir():
        _stamp(f, 1000)
    _stamp(env.root / '001' / name, 3000)
    _built_package(env, 1, 2000)
    run_main(monkeypatch, '--data', str(env.data), '--no-projects', '1')
    assert _build_call(env)


def test_files_the_project_does_not_reference_are_ignored(env, monkeypatch):
    for f in (env.root / '001').iterdir():
        _stamp(f, 1000)
    _stamp(env.root / '001' / 'auto_showlights.xml', 5000)
    _stamp(env.root / '001' / '001_report.json', 5000)
    _built_package(env, 1, 2000)
    run_main(monkeypatch, '--data', str(env.data), '--no-projects', '1')
    assert not _build_call(env)


def test_package_as_old_as_the_newest_input_is_outdated(env, monkeypatch):
    for f in (env.root / '001').iterdir():
        _stamp(f, 1000)
    _built_package(env, 1, 1000)
    run_main(monkeypatch, '--data', str(env.data), '--no-projects', '1')
    assert _build_call(env)


def test_missing_input_or_unreadable_project_is_outdated(env, monkeypatch):
    _built_package(env, 1, 9e9)
    _built_package(env, 2, 9e9)
    (env.root / '001' / '001.ogg').unlink()
    (env.root / '002' / '002.rs2dlc').write_text('not json')
    assert not BD._up_to_date(env.root / '001' / '001.rs2dlc', env.out, VER)
    assert not BD._up_to_date(env.root / '002' / '002.rs2dlc', env.out, VER)
    (env.root / '002' / '002.rs2dlc').write_text('{"Version": "1"}')                    # no artist / title
    assert not BD._up_to_date(env.root / '002' / '002.rs2dlc', env.out, VER)


def test_failing_project_stops_the_build_naming_the_song(env, monkeypatch):
    def boom(folder, lang, suffix):
        raise ValueError('bad score')
    monkeypatch.setattr(BD.make_projects, 'make_project', boom)
    monkeypatch.setattr(sys, 'argv', ['build_dlc.py', '--data', str(env.data), '2'])
    with pytest.raises(SystemExit) as e:
        BD.main()
    assert str(e.value) == 'cannot write the project of song 2: bad score'
    assert not _build_call(env)


def test_stale_packages_next_to_the_project_are_deleted_first(env, monkeypatch):
    stale = env.root / '001' / 'Old_001-x_p.psarc'
    stale.write_text('stale')
    other = env.root / '001' / 'notes.psarc'                           # not a platform package: kept
    other.write_text('x')
    seen = []
    real = env.run

    def spying(cmd, **kw):
        if cmd[:2] == ['dotnet', str(env.dll)]:
            seen.append(stale.exists())
        return real(cmd, **kw)
    spying.rc = 0
    monkeypatch.setattr(subprocess, 'run', spying)
    run_main(monkeypatch, '--data', str(env.data), '1')
    assert seen == [False]
    assert other.exists()


def test_nothing_to_do_does_not_call_the_builder(env, monkeypatch, capsys):
    for n in (1, 2, 3):
        _built_package(env, n, time.time() + 1000)
    code = run_main(monkeypatch, '--data', str(env.data), '--no-projects')
    assert code == 0
    assert not env.calls
    assert '3 packages already built' in capsys.readouterr().out


def test_failing_builder_sets_the_exit_code(env, monkeypatch):
    env.run.rc = 3
    assert run_main(monkeypatch, '--data', str(env.data), '--no-projects', '2') == 3


def test_missing_builder_is_compiled_first(env, monkeypatch):
    env.dll.unlink()
    env.dll.parent.mkdir(exist_ok=True)

    def compile_then_run(cmd, **kw):
        env.calls.append(cmd)
        if cmd[1:3] == ['build', '-c']:
            env.dll.write_text('dll')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', compile_then_run)
    run_main(monkeypatch, '--data', str(env.data), '--no-projects', '1')
    assert env.calls[0][:4] == ['dotnet', 'build', '-c', 'Release']


def test_alternate_rs_root_defaults_to_its_own_dlc_subdir(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    root = data / 'rs_v2' / 'H'
    proj = project(root / '001', 1)
    cfg = {'data_dir': str(data), 'rocksmith': {'dlc_dir': 'dlc'}}
    monkeypatch.setattr(BD.config, 'load', lambda: cfg)
    dll = tmp_path / 'RsBuild.dll'
    dll.write_text('dll')
    monkeypatch.setattr(BD, 'DLL', dll)
    monkeypatch.setattr(BD.rsbuild, 'DLL', dll)
    monkeypatch.setattr(BD, 'dotnet', lambda: 'dotnet')

    def fake_run(cmd, **kw):
        if cmd[0] == 'dotnet' and cmd[1] == str(dll):
            fake_rsbuild(cmd[4:])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    projects = []
    monkeypatch.setattr(BD.make_projects, 'make_project', lambda *args: projects.append(args))
    code = run_main(monkeypatch, '--data', str(data), '--rs-root', 'rs_v2', '--dlc-suffix', 'v2')
    assert code == 0
    out = BD.config.gen_dir(cfg) / 'dlc' / 'rs_v2' / 'H'                  # not data/dlc/H: no collision
    assert (out / package_name(proj, ver=VER)).exists()
    assert projects == [(data / 'rs_v2' / 'H' / '001', 'H', 'v2')]


def test_song_folder_without_projects_has_nothing_to_build(env, monkeypatch, capsys):
    (env.root / '004').mkdir()
    code = run_main(monkeypatch, '--data', str(env.data), '--no-projects', '4')
    assert code == 0
    assert not _build_call(env)
    assert '0 packages already built' in capsys.readouterr().out


def test_parse_platforms():
    assert BD.parse_platforms('pc') == ['pc']
    assert BD.parse_platforms(' Mac , pc,mac') == ['mac', 'pc']
    for bad in ('', 'linux', 'pc,,mac'):
        with pytest.raises(ValueError):
            BD.parse_platforms(bad)


def test_builds_pc_and_mac_packages(env, monkeypatch, capsys):
    def fake_run(cmd, **kw):
        assert cmd[4:6] == ['--platforms', 'pc,mac']
        fake_rsbuild(cmd[6:], 'pm')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    assert run_main(monkeypatch, '--data', str(env.data), '--platforms', 'pc,mac') == 0
    names = sorted(p.name for p in env.out.glob('*.psarc'))
    assert names == [f'Dal_00{n}---Song_v1_V{VER}_{s}.psarc' for n in (1, 2, 3) for s in 'mp']
    assert '6 packages in' in capsys.readouterr().out


def test_missing_mac_package_is_not_up_to_date(env, monkeypatch):
    for n in (1, 2, 3):
        _built_package(env, n, 9e9)
    assert run_main(monkeypatch, '--data', str(env.data), '--platforms', 'pc') == 0
    assert not _build_call(env)                                                    # PC only: nothing to build
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: (env.calls.append(cmd), SimpleNamespace(returncode=0))[1])
    run_main(monkeypatch, '--data', str(env.data), '--platforms', 'pc,mac')
    assert env.calls[-1][4:6] == ['--platforms', 'pc,mac']                        # the Mac ones are still to build
    assert len(env.calls[-1]) == 9


def test_unknown_platform_is_an_error(env, monkeypatch):
    assert 'unknown platform' in str(run_main(monkeypatch, '--data', str(env.data), '--platforms', 'linux'))


def test_many_projects_go_to_rsbuild_in_a_list_file(env, monkeypatch, capsys):
    # a full run passes > 1000 project paths: over Windows' command-line limit (WinError 206), so a list file
    monkeypatch.setattr(BD, 'MAX_ARGS_CHARS', 10)
    seen = {}

    def fake_run(cmd, **kw):
        if cmd[:2] == ['dotnet', str(env.dll)]:
            arg, = cmd[4:]
            assert arg.startswith('@')
            listing = Path(arg[1:])
            assert listing.parent == env.out
            seen['files'] = listing.read_text(encoding='utf-8').splitlines()
            fake_rsbuild(seen['files'])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    assert run_main(monkeypatch, '--data', str(env.data), '--no-projects') == 0
    assert seen['files'] == [str(env.root / f'00{n}' / f'00{n}.rs2dlc') for n in (1, 2, 3)]
    assert not (env.out / 'rsbuild_projects.txt').exists()            # removed after the build
    assert len(list(env.out.glob(f'*_V{VER}_p.psarc'))) == 3


def test_the_list_file_is_removed_when_rsbuild_cannot_start(env, monkeypatch):
    monkeypatch.setattr(BD, 'MAX_ARGS_CHARS', 10)

    def failing(cmd, **kw):
        if cmd[:2] == ['dotnet', str(env.dll)]:
            raise FileNotFoundError(cmd[0])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', failing)
    monkeypatch.setattr(sys, 'argv', ['build_dlc.py', '--data', str(env.data), '--no-projects'])
    with pytest.raises(FileNotFoundError):
        BD.main()
    assert not (env.out / 'rsbuild_projects.txt').exists()


def test_a_short_project_list_stays_on_the_command_line():
    with BD._project_args(['a.rs2dlc', 'b.rs2dlc'], '.') as files:
        assert files == ['a.rs2dlc', 'b.rs2dlc']
