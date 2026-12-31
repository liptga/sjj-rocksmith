"""Mutation-killing tests of tools/build_dlc.py main(): help texts, subprocess arguments, output folder, up-to-date rule."""
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

import build_dlc as BD
from test_build_dlc import fake_rsbuild, package_name, project

VER = BD.config.version()
PKG = f'Dal_001---Song_v1_V{VER}_p.psarc'           # the package name of the world's project


@pytest.fixture
def world(tmp_path, monkeypatch):
    cfg = {'data_dir': str(tmp_path / 'data'), 'rocksmith': {}}
    monkeypatch.setattr(BD.config, 'load', lambda: cfg)
    gen = BD.config.gen_dir(cfg)
    folder = gen / 'rs' / 'H' / '001'
    proj = project(folder, 1)
    dll = tmp_path / 'RsBuild.dll'
    dll.write_text('dll')
    monkeypatch.setattr(BD, 'DLL', dll)
    monkeypatch.setattr(BD.rsbuild, 'DLL', dll)
    monkeypatch.setattr(BD, 'dotnet', lambda: 'dotnet')
    calls = []

    def fake_run(cmd, **kw):
        calls.append((list(cmd), kw))
        if cmd[0] == 'dotnet' and cmd[1] == str(BD.DLL):
            fake_rsbuild(cmd[4:])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', fake_run)
    projects = []
    monkeypatch.setattr(BD.make_projects, 'make_project', lambda *args: projects.append(args))
    return SimpleNamespace(cfg=cfg, gen=gen, folder=folder, proj=proj, dll=dll, calls=calls, projects=projects)


def run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['build_dlc.py', *args])
    with pytest.raises(SystemExit) as e:
        BD.main()
    return e.value.code


def test_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '2000')
    code = run_main(monkeypatch, '--help')
    assert code == 0
    out = capsys.readouterr().out
    assert '\n    python tools/build_dlc.py [--lang H]' in out          # RawDescriptionHelpFormatter keeps the layout
    flat = ' '.join(out.split())
    for text in (
            'song numbers (default: all)',
            "the program's generated-files root, not the downloads root (default sjjrs.config.gen_dir of the settings "
            'file, i.e. data/V<version>)',
            'folder under --data holding the song outputs, e.g. rs_v2',
            'passed to make_projects.py, see its --dlc-suffix',
            'folder under rocksmith.dlc_dir for the built packages (default: none for the original --rs-root rs, else '
            '--rs-root, so an alternate rs-root lands in its own packages folder without changing where the original '
            'ones go)',
            'keep the existing .rs2dlc files (default: rewrite them)',
            'songs built at once by RsBuild (default: rocksmith.jobs in the settings file, else logical processors + '
            '50%; pass 1 if concurrent builds misbehave)'):
        assert f' {text} ' in f' {flat} '                       # whole words: no XX glued to the ends


def test_subprocess_arguments_and_default_data(world, monkeypatch, capsys):
    world.dll.unlink()

    def compile_then_run(cmd, **kw):
        world.calls.append((list(cmd), kw))
        if cmd[1] == 'build':
            world.dll.write_text('dll')
        elif cmd[0] == 'dotnet':
            fake_rsbuild(cmd[-1:])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', compile_then_run)
    assert run_main(monkeypatch, '1') == 0                        # no --data: the generated-files root of the settings
    (build, bkw), (run, rkw) = world.calls
    assert build == ['dotnet', 'build', '-c', 'Release', BD.rsbuild.NUGET_SOURCE, str(BD.PROJ)]
    assert bkw == {'env': None}
    assert world.projects == [(world.gen / 'rs' / 'H' / '001', 'H', '')]
    assert rkw['env']['PYTHONUTF8'] == '1'
    assert rkw['env']['PATH'] == os.environ['PATH']
    assert run[4:] == [str(world.proj)]
    out = world.gen / 'dlc' / 'H'
    printed = capsys.readouterr().out
    assert f'0 packages already built in {out}, 1 to build\n' in printed
    assert f'1 packages in {out}' in printed


def test_dlc_dir_setting_and_subdir_override(world, monkeypatch):
    world.cfg['rocksmith']['dlc_dir'] = 'pk'
    run_main(monkeypatch, '--no-projects', '--dlc-subdir', 'sub', '1')
    assert (world.gen / 'pk' / 'sub' / 'H' / PKG).exists()


def test_dlc_dir_defaults_to_dlc(world, monkeypatch):
    run_main(monkeypatch, '--no-projects', '1')
    assert (world.gen / 'dlc' / 'H' / PKG).exists()


def _stamp(path, t):
    os.utime(path, (t, t))


def _stamp_all(world, t):
    for f in world.folder.iterdir():
        _stamp(f, t)


def _pkg(world, t, name=PKG):
    out = world.gen / 'dlc' / 'H'
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text('pkg')
    _stamp(out / name, t)


def _built(world):
    return any(c[0][:2] == ['dotnet', str(world.dll)] for c in world.calls)


def test_up_to_date_package_is_not_built(world, monkeypatch, capsys):
    _stamp_all(world, 1000)
    (world.folder / 'auto_showlights.xml').write_text('x')      # not referenced by the project
    _stamp(world.folder / 'auto_showlights.xml', 5000)
    _pkg(world, 2000)
    assert run_main(monkeypatch, '--no-projects', '1') == 0
    assert not _built(world)
    assert '1 packages already built in ' in capsys.readouterr().out


@pytest.mark.parametrize('name', ['001.rs2dlc', '001_lead.xml', '001_vocals.xml', '001.ogg', '001_preview.wav',
                                  '001_cover.png'])
def test_every_input_kind_makes_the_package_outdated(world, monkeypatch, name):
    _stamp_all(world, 1000)
    _stamp(world.folder / name, 3000)
    _pkg(world, 2000)
    run_main(monkeypatch, '--no-projects', '1')
    assert _built(world)


def test_package_as_old_as_the_newest_input_is_outdated(world, monkeypatch):
    _stamp_all(world, 1000)
    _pkg(world, 1000)
    run_main(monkeypatch, '--no-projects', '1')
    assert _built(world)


def test_a_package_of_another_name_does_not_count(world, monkeypatch):
    _stamp_all(world, 1000)
    _pkg(world, 2000, f'Dal_001---Song-szolo_v1_V{VER}_p.psarc')
    _pkg(world, 2000, f'Dal_001---Song_v1_V0.0.1_p.psarc')                   # another program version
    _pkg(world, 2000, f'Dal_001---Song_v1_V{VER}_m.psarc')                   # another platform
    run_main(monkeypatch, '--no-projects', '1')
    assert _built(world)


def test_one_package_is_not_enough_for_two_projects(world, monkeypatch):
    green = project(world.folder / 'g', 1, 'g', prefix='../')
    _stamp_all(world, 1000)
    _stamp(green, 1000)
    _pkg(world, 2000)
    run_main(monkeypatch, '--no-projects', '1')
    run = next(c for c, _ in world.calls if c[:2] == ['dotnet', str(world.dll)])
    assert run[4:] == [str(green)]
    assert (world.gen / 'dlc' / 'H' / package_name(green, ver=VER)).exists()


def test_up_to_date_drops_other_characters_and_checks_each_platform(tmp_path):
    proj = project(tmp_path / '001', 1, title='001 - Éne')
    out = tmp_path / 'out'
    out.mkdir()
    pkg = out / f'Dal_001---ne_v1_V{VER}_p.psarc'
    pkg.write_text('pkg')
    _stamp(pkg, 9e9)
    assert BD._up_to_date(proj, out, VER)
    assert BD._up_to_date(proj, out, VER, ['pc'])
    assert not BD._up_to_date(proj, out, VER, ['pc', 'mac'])


def test_platforms_help_text(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '2000')
    run_main(monkeypatch, '--help')
    flat = ' '.join(capsys.readouterr().out.split())
    assert (' --platforms PLATFORMS comma-separated: pc and/or mac (default: rocksmith.platforms in the settings file, '
            'else pc); a package is built per platform (_p.psarc / _m.psarc) ') in f' {flat} '


def test_jobs_must_be_a_number(world, monkeypatch, capsys):
    assert run_main(monkeypatch, '--jobs', 'x', '1') == 2               # argparse rejects it, nothing is built
    assert "invalid int value: 'x'" in capsys.readouterr().err
    assert world.calls == []


def test_platforms_default_from_the_settings_file(world, monkeypatch):
    world.cfg['rocksmith']['platforms'] = ['pc', 'mac']
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: world.calls.append(cmd) or SimpleNamespace(returncode=0))
    run_main(monkeypatch, '--no-projects', '1')
    cmd, = world.calls
    assert cmd[4:] == ['--platforms', 'pc,mac', str(world.proj)]


def test_builder_is_ensured_with_the_clone_of_the_environment(world, monkeypatch):
    monkeypatch.setenv('RS2014NET', 'C:/clone')
    seen = []

    def ensure(*args):
        seen.append(args)
        return 1
    monkeypatch.setattr(BD.rsbuild, 'ensure', ensure)
    assert run_main(monkeypatch, '1') == 'building tools/RsBuild failed (see the messages above)'
    assert seen == [('dotnet', None, 'C:/clone')]
    assert world.calls == []
    assert world.projects == []


def test_move_packages_skips_other_psarc_files_and_goes_on(tmp_path, monkeypatch):
    song, out = tmp_path / 'song', tmp_path / 'out'
    song.mkdir()
    out.mkdir()
    stray, good = song / 'old.psarc', song / 'Dal_001-key_m.psarc'
    stray.write_text('s')
    good.write_text('g')
    listing = SimpleNamespace(glob=lambda pat: [stray, good] if pat == '*.psarc' else [])   # stray first
    monkeypatch.setattr(BD, 'Path', lambda f: SimpleNamespace(parent=listing) if f == str(song / '001.rs2dlc') else None)
    BD._move_packages([str(song / '001.rs2dlc')], out, '9.9')
    assert sorted(p.name for p in out.iterdir()) == ['Dal_001-key_V9.9_m.psarc']
    assert stray.exists()


def test_move_and_remove_stay_in_the_projects_own_folder(tmp_path):
    song, out = tmp_path / '001', tmp_path / 'out'
    sub = song / 'g'
    sub.mkdir(parents=True)
    out.mkdir()
    own, other = song / 'A_p.psarc', sub / 'B_p.psarc'
    own.write_text('a')
    other.write_text('b')
    BD._remove_stale([str(song / '001.rs2dlc')])
    assert not own.exists()
    assert other.exists()
    own.write_text('a')
    BD._move_packages([str(song / '001.rs2dlc')], out, '9.9')
    assert [p.name for p in out.iterdir()] == ['A_V9.9_p.psarc']
    assert other.exists()
