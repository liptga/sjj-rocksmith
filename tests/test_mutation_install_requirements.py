"""Mutation tests of install_requirements.py: exact texts, command lines and the log being passed on."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import install_requirements as IR


@pytest.fixture
def cmds(monkeypatch):
    calls = []

    def fake(argv, **kw):
        calls.append((list(argv), kw))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(IR.subprocess, 'run', fake)
    monkeypatch.setattr(IR.shutil, 'which', lambda name: f'C:/bin/{name}.exe')
    return calls


def test_describe_separates_items_with_one_blank_line(monkeypatch):
    items = {'a': {'name': 'A', 'size': '1 MB', 'what': 'x'}, 'b': {'name': 'B', 'size': '2 MB', 'what': 'y'}}
    monkeypatch.setattr(IR, 'ITEMS', items)
    assert IR.describe(['a', 'b']) == 'A (1 MB):\n    x\n\nB (2 MB):\n    y'


def test_winget_missing_message_is_exact(monkeypatch):
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    with pytest.raises(RuntimeError) as e:
        IR.winget_exe()
    assert str(e.value) == 'winget is missing: install "App Installer" from the Microsoft Store, then try again'


def test_winget_logs_both_commands_and_the_list_line_is_exact(cmds, monkeypatch):
    rcs = iter([5, 0])
    monkeypatch.setattr(IR.subprocess, 'run', lambda argv, **kw: cmds.append((list(argv), kw))
                        or SimpleNamespace(returncode=next(rcs)))
    log = []
    IR.winget(['A'], log.append)
    assert len(log) == 2
    assert log[0].startswith('$ C:/bin/winget.exe install --id A')
    assert log[1] == '$ C:/bin/winget.exe list --id A --exact --accept-source-agreements'
    assert cmds[1][0] == ['C:/bin/winget.exe', 'list', '--id', 'A', '--exact', '--accept-source-agreements']


def test_download_curl_fallback_command_log_and_default_path(monkeypatch, tmp_path):
    def boom(*a, **kw):
        raise IR.urllib.error.URLError(IR.ssl.SSLCertVerificationError('x'))
    monkeypatch.setattr(IR.urllib.request, 'urlopen', boom)
    seen = []
    monkeypatch.setattr(IR.subprocess, 'run',
                        lambda argv, **kw: seen.append(list(argv)) or SimpleNamespace(returncode=0))
    target = tmp_path / 'f.zip'
    for env, root in ((str(tmp_path / 'win'), tmp_path / 'win'), (None, Path(r'C:\Windows'))):
        if env is None:
            monkeypatch.delenv('SystemRoot', raising=False)
        else:
            monkeypatch.setenv('SystemRoot', env)
        seen.clear()
        log = []
        IR.download('https://x/f.zip', target, log.append)
        assert seen == [[str(root / 'System32' / 'curl.exe'), '--fail', '--location', '--silent', '--show-error',
                         '--user-agent', 'sjj-rocksmith', '--output', str(target), 'https://x/f.zip']]
        assert log[1] == "Python cannot verify the certificate yet; downloading with Windows' curl.exe instead"
        assert log[2].startswith('$ ')
        assert len(log) == 3


def test_install_directx_passes_the_log_and_unpacks_into_dx(cmds, monkeypatch):
    got = []
    monkeypatch.setattr(IR, 'directx_ok', lambda: False)
    monkeypatch.setattr(IR, 'download', lambda url, target, log=None: got.append(log) or target)
    log = []
    IR.install_directx(log.append)
    assert len(got) == 1
    assert callable(got[0])
    got[0]('probe')
    assert log[-1] == 'probe'                                                   # the same log function
    log.remove('probe')
    assert len(log) == 2
    assert all(line.startswith('$ ') for line in log)
    unpack, setup = (c[0] for c in cmds)
    assert Path(unpack[2][3:]).name == 'dx'
    assert Path(setup[0]).parent.name == 'dx'


def test_install_directx_failure_message_is_exact(cmds, monkeypatch):
    monkeypatch.setattr(IR, 'directx_ok', lambda: False)
    monkeypatch.setattr(IR, 'download', lambda url, target, log=None: target)
    monkeypatch.setattr(IR, 'run', lambda argv, log=print, **kw: 1)
    with pytest.raises(RuntimeError) as e:
        IR.install_directx(lambda t: None)
    assert str(e.value) == 'the DirectX 9 runtime (June 2010) could not be installed'


def test_install_wwise_passes_the_log_and_opens_both_pages_with_exact_text(monkeypatch):
    seen = []
    monkeypatch.setattr(IR, 'winget', lambda ids, log=print, extra=(): seen.append(('winget', list(ids), log)))
    monkeypatch.setattr(IR, 'install_directx', lambda log=print: seen.append(('dx', log)))
    opened = []
    monkeypatch.setattr(IR.webbrowser, 'open', opened.append)
    log = []
    IR.install_wwise(log.append)
    assert seen[0][1] == IR.VCREDIST
    assert seen[0][2] == log.append
    assert seen[1] == ('dx', log.append)
    assert opened == IR.WWISE_PAGES
    assert len(log) == 1
    assert log[0].startswith(f'Opening {IR.WWISE_PAGES[0]} (the Audiokinetic Launcher')
    assert f'and {IR.WWISE_PAGES[1]} (its "DLC Builder bundle"' in log[0]
    assert log[0].endswith('Install one of them, start Wwise once, then press "Check again".')


def test_py_launcher_asks_for_py_and_falls_back_to_the_local_launcher(monkeypatch, tmp_path):
    asked = []

    def which(name):
        asked.append(name)
        return 'C:/bin/py.exe' if name == 'py' else None
    monkeypatch.setattr(IR.shutil, 'which', which)
    assert IR.py_launcher() == 'C:/bin/py.exe'
    assert asked == ['py']
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    # LOCALAPPDATA set: the launcher below it
    local = tmp_path / 'Programs' / 'Python' / 'Launcher'
    local.mkdir(parents=True)
    (local / 'py.exe').write_text('')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    assert IR.py_launcher() == str(local / 'py.exe')
    # unset: the relative path (empty default) is looked up in the current folder
    monkeypatch.delenv('LOCALAPPDATA', raising=False)
    monkeypatch.chdir(tmp_path)
    assert IR.py_launcher() == str(Path('Programs') / 'Python' / 'Launcher' / 'py.exe')
    monkeypatch.chdir(tmp_path / 'Programs')
    assert IR.py_launcher() == 'py'


@pytest.mark.parametrize('rc, expected', [(0, True), (1, False)])
def test_has_nvidia_asks_nvidia_smi_quietly(monkeypatch, rc, expected):
    asked, calls = [], []
    monkeypatch.setattr(IR.shutil, 'which', lambda name: asked.append(name) or 'C:/x/nvidia-smi.exe')

    def fake_run(argv, log=print, **kw):
        calls.append((list(argv), log, kw))
        return rc
    monkeypatch.setattr(IR, 'run', fake_run)
    assert IR.has_nvidia() is expected
    assert asked == ['nvidia-smi']
    argv, log, kw = calls[0]
    assert argv == ['nvidia-smi', '-L']
    assert kw == {'capture_output': True}
    assert log is not print
    assert log('anything') is None
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    assert IR.has_nvidia() is False
    assert len(calls) == 1


def test_venv_commands_accepts_backslash_python_paths(monkeypatch):
    monkeypatch.setattr(IR.beat_tightness, 'VENV_SETUP', ('.venv_demucs\\Scripts\\python -m pip x',))
    monkeypatch.setattr(IR.beat_tightness, 'VENV_SETUP_CUDA', ('.venv_demucs\\Scripts\\python -m pip y',))
    vpy = str(IR.config.ROOT / IR.DEMUCS_VENV / 'Scripts' / 'python.exe')
    assert IR.venv_commands(False) == [[vpy, '-m', 'pip', 'x']]
    assert IR.venv_commands(True) == [[vpy, '-m', 'pip', 'y']]


def test_install_demucs_passes_log_cuda_flag_and_exact_failure(monkeypatch):
    calls = []

    def fake_run(argv, log=print, **kw):
        calls.append((list(argv), log, kw))
        return 0
    monkeypatch.setattr(IR, 'run', fake_run)
    monkeypatch.setattr(IR, 'py_launcher', lambda: 'PY')
    monkeypatch.setattr(IR, 'has_nvidia', lambda: True)
    got = []
    monkeypatch.setattr(IR, 'venv_commands', lambda cuda: got.append(cuda) or [['a'], ['b']])
    log = []
    IR.install_demucs(log.append)
    assert got == [True]
    assert [c[0] for c in calls] == [['PY', '-3.11', '--version'], ['a'], ['b']]
    assert all(c[1] == log.append for c in calls)
    assert calls[1][2] == {'cwd': IR.config.ROOT}
    monkeypatch.setattr(IR, 'run', lambda argv, log=print, **kw: 1 if argv == ['b'] else 0)
    with pytest.raises(RuntimeError) as e:
        IR.install_demucs(log.append)
    assert str(e.value) == 'the Demucs venv could not be set up (see above)'


def test_install_android_sdk_arguments_log_and_temp_folder(monkeypatch, tmp_path):
    import tempfile
    import zipfile
    sdk = tmp_path / 'sdk'
    (sdk / 'platforms' / IR.ANDROID_PLATFORM).mkdir(parents=True)
    (sdk / 'platforms' / IR.ANDROID_PLATFORM / 'android.jar').write_text('')
    monkeypatch.setenv('ANDROID_HOME', str(sdk))
    tmp_kw = []
    real = tempfile.TemporaryDirectory
    monkeypatch.setattr(IR.tempfile, 'TemporaryDirectory', lambda **kw: tmp_kw.append(kw) or real(**kw))
    dl = []

    def fake_download(url, target, log=print):
        dl.append((url, Path(target).name, log))
        with zipfile.ZipFile(target, 'w') as z:
            z.writestr('cmdline-tools/bin/android.exe', 'x')
        return target
    monkeypatch.setattr(IR, 'download', fake_download)
    runs = []
    monkeypatch.setattr(IR, 'run', lambda argv, log=print, **kw: runs.append((argv, log, kw)) or 0)
    log = []
    IR.install_android_sdk(log.append)
    assert tmp_kw == [{'ignore_cleanup_errors': True}]
    assert dl == [(IR.ANDROID_TOOLS_URL, 'commandlinetools.zip', log.append)]
    assert runs[0][1] == log.append
    assert runs[0][2] == {'stdin': IR.subprocess.DEVNULL}
    assert log == [f'The Android SDK is in {sdk}.']


def test_install_passes_the_log_to_winget_items(monkeypatch):
    seen = []
    monkeypatch.setattr(IR, 'winget', lambda ids, log=print, extra=(): seen.append((list(ids), log)))
    log = []
    IR.install('git', log.append)
    assert seen == [(['Git.Git'], log.append)]


def test_main_help_text(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '2000')
    with pytest.raises(SystemExit) as ex:
        IR.main(['--help'])
    assert ex.value.code == 0
    out = capsys.readouterr().out
    assert '[item ...]' in out
    assert 'any of: ' + ', '.join(IR.ITEMS) in out
    # the whole help column, so a prefix or suffix around the text is noticed
    assert any(ln.split(None, 1)[1:] == ['only print what every item downloads, from where']
               for ln in out.splitlines() if ln.strip().startswith('--list'))
    doc_lines = [ln.strip() for ln in IR.__doc__.strip().splitlines() if ln.strip()]
    assert doc_lines[0] in out
    # RawDescriptionHelpFormatter keeps the docstring's own line breaks
    assert any(ln.strip() == doc_lines[1] for ln in out.splitlines())


def test_main_unknown_items_message_joins_with_comma_space(capsys):
    with pytest.raises(SystemExit):
        IR.main(['git', 'nope1', 'nope2'])
    err = capsys.readouterr().err
    assert 'unknown item(s) nope1, nope2; any of: ' + ', '.join(IR.ITEMS) in err


def test_main_flushes_every_progress_line(monkeypatch):
    calls = []
    monkeypatch.setattr(IR, 'print', lambda *a, **kw: calls.append((a, kw)), raising=False)

    def fake(key, log=print):
        raise RuntimeError('broken')
    monkeypatch.setattr(IR, 'install', fake)
    assert IR.main(['git', 'jdk']) == 1
    assert all(kw == {'flush': True} for _, kw in calls)
    texts = [a[0] for a, _ in calls]
    jdk = IR.ITEMS['jdk']['name']
    assert texts == ['\n=== Git', 'FAILED: broken', f'\n=== {jdk}', 'FAILED: broken',
                     f'\nFailed: Git, {jdk}']
