import subprocess
from types import SimpleNamespace

import pytest

import build_apk as BA

VER = BA.config.version()


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = {'data_dir': str(tmp_path / 'data')}
    monkeypatch.setattr(BA.config, 'load', lambda: cfg)
    android = tmp_path / 'android'
    android.mkdir()
    monkeypatch.setattr(BA, 'ANDROID', android)
    monkeypatch.setenv('JAVA_HOME', str(tmp_path / 'jdk'))
    monkeypatch.setenv('ANDROID_HOME', str(tmp_path / 'sdk'))
    built = android / BA.BUILT_APK
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        if fake_run.writes:                                   # Gradle leaves the debug APK behind
            built.parent.mkdir(parents=True, exist_ok=True)
            built.write_bytes(b'apk ' + cmd[-1].encode())
        return SimpleNamespace(returncode=fake_run.rc)
    fake_run.rc, fake_run.writes = 0, True
    monkeypatch.setattr(subprocess, 'run', fake_run)
    return SimpleNamespace(cfg=cfg, android=android, built=built, calls=calls, run=fake_run,
                           out=tmp_path / 'data' / f'V{VER}' / 'apk' / f'sjj_tap_marker_V{VER}.apk')


def test_apk_path_is_versioned_under_the_generated_folder(env):
    assert BA.apk_path(env.cfg) == env.out


def test_gradlew_matches_the_platform(env, monkeypatch):
    monkeypatch.setattr(BA.os, 'name', 'nt')
    assert BA.gradlew() == env.android / 'gradlew.bat'
    monkeypatch.setattr(BA.os, 'name', 'posix')
    assert BA.gradlew() == env.android / 'gradlew'


def test_success_copies_the_apk_to_the_versioned_path(env, capsys):
    assert BA.main([]) == 0
    (cmd, kw), = env.calls
    assert cmd[1:] == ['--no-daemon', 'assembleDebug', f'-PsjjVersion={VER}']
    assert cmd[0] == str(BA.gradlew())
    assert kw['cwd'] == env.android
    assert env.out.read_bytes() == f'apk -PsjjVersion={VER}'.encode()
    assert not env.out.with_name(env.out.name + '.part').exists()
    assert f'built: {env.out}' in capsys.readouterr().out


def test_an_existing_apk_is_not_rebuilt_unless_forced(env, capsys):
    env.out.parent.mkdir(parents=True)
    env.out.write_bytes(b'old')
    assert BA.main([]) == 0
    assert env.calls == []
    assert env.out.read_bytes() == b'old'
    assert f'already built: {env.out}' in capsys.readouterr().out
    assert BA.main(['--force']) == 0
    assert len(env.calls) == 1
    assert env.out.read_bytes() != b'old'


@pytest.mark.parametrize('unset, text', [(('JAVA_HOME',), 'JAVA_HOME not set'),
                                         (('ANDROID_HOME',), 'ANDROID_HOME not set'),
                                         (('JAVA_HOME', 'ANDROID_HOME'), 'JAVA_HOME and ANDROID_HOME not set')])
def test_missing_environment_variables_stop_before_gradle(env, monkeypatch, unset, text):
    for var in unset:
        monkeypatch.delenv(var)
    with pytest.raises(SystemExit) as e:
        BA.main([])
    assert str(e.value).startswith(text)
    assert env.calls == []


def test_gradle_failure(env):
    env.run.rc = 3
    with pytest.raises(SystemExit) as e:
        BA.main([])
    assert 'exit code 3' in str(e.value)
    assert not env.out.exists()


def test_gradle_that_cannot_be_started(env, monkeypatch):
    def broken(cmd, **kw):
        raise FileNotFoundError('no gradlew')
    monkeypatch.setattr(subprocess, 'run', broken)
    with pytest.raises(SystemExit) as e:
        BA.main([])
    assert 'cannot run the Gradle wrapper' in str(e.value)


def test_help_shows_the_module_doc_verbatim_and_the_force_help(capsys):
    with pytest.raises(SystemExit) as e:
        BA.main(['--help'])
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert '    python tools/build_apk.py --force    # rebuild it' in out      # RawDescription keeps the spacing
    assert 'Builds the Android tap-marker app' in out
    assert ' '.join(out.split()).endswith('--force rebuild even if the APK of this version exists')   # no extra text


def test_the_command_line_is_printed_flushed_before_running(env, monkeypatch):
    printed = []
    monkeypatch.setattr(BA, 'print', lambda *a, **kw: printed.append((a, kw)), raising=False)
    assert BA.main([]) == 0
    cmd = env.calls[0][0]
    assert printed[0] == (('running: ' + ' '.join(cmd),), {'flush': True})


def test_the_apk_is_copied_through_a_part_file_and_renamed(env, monkeypatch):
    copied, replaced = [], []
    real_copy = BA.shutil.copyfile
    monkeypatch.setattr(BA.shutil, 'copyfile', lambda s, d: (copied.append(d), real_copy(s, d))[1])
    monkeypatch.setattr(BA.os, 'replace', lambda s, d: replaced.append((s, d)))
    assert BA.main([]) == 0
    part = env.out.with_name(env.out.name + '.part')
    assert copied == [part]
    assert replaced == [(part, env.out)]
    assert str(part).endswith('.apk.part')


def test_a_stale_apk_of_an_earlier_build_does_not_count(env):
    env.built.parent.mkdir(parents=True)
    env.built.write_bytes(b'stale')
    env.run.writes = False                                    # "successful" Gradle run that produced nothing
    with pytest.raises(SystemExit) as e:
        BA.main([])
    assert 'left no APK' in str(e.value)
    assert not env.out.exists()
    assert not env.built.exists()
