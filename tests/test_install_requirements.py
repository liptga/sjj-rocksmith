"""install_requirements.py: what every item downloads from where, and the installs themselves with faked commands and
downloads (nothing is ever installed or downloaded by the tests)."""
import io
from pathlib import Path
from types import SimpleNamespace

import pytest

import install_requirements as IR


@pytest.fixture
def cmds(monkeypatch):
    """Records every command; `codes` maps the first matching word of a command to its exit code (default 0)."""
    calls, codes = [], {}

    def fake(argv, **kw):
        calls.append((list(argv), kw))
        for word, code in codes.items():
            if word in argv:
                return SimpleNamespace(returncode=code)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(IR.subprocess, 'run', fake)
    monkeypatch.setattr(IR.shutil, 'which', lambda name: f'C:/bin/{name}.exe')
    return SimpleNamespace(calls=calls, codes=codes)


def test_describe_lists_every_item_with_its_size_and_source():
    text = IR.describe(['dotnet', 'wwise'])
    assert text.startswith('.NET 10 SDK (about 250 MB):\n    winget install Microsoft.DotNet.SDK.10 (from Microsoft)')
    assert 'Microsoft.VCRedist.2013.x64 Microsoft.VCRedist.2013.x86 Microsoft.VCRedist.2015+.x64' in text
    assert 'Audiokinetic account' in text
    assert set(IR.ITEMS) == {'dotnet', 'git', 'wwise', 'jdk', 'android_sdk', 'demucs'}
    sdk = IR.describe(['android_sdk'])                                       # ticking it accepts the licence: said
    assert 'accept the Android SDK License Agreement: https://developer.android.com/studio/terms' in sdk
    assert 'without Android Studio' in sdk
    assert '%LOCALAPPDATA%\\Android\\Sdk' in sdk


def test_run_logs_the_command_and_reports_a_program_that_cannot_start(monkeypatch):
    def boom(argv, **kw):
        raise OSError('nope')
    monkeypatch.setattr(IR.subprocess, 'run', boom)
    log = []
    assert IR.run(['x', Path('y')], log.append) == 1
    assert log == ['$ x y', 'cannot run: nope']


def test_winget_installs_every_id_with_the_agreements(cmds):
    log = []
    IR.winget(['A', 'B'], log.append)
    assert [c[0][1:4] for c in cmds.calls] == [['install', '--id', 'A'], ['install', '--id', 'B']]
    assert cmds.calls[0][0] == ['C:/bin/winget.exe', 'install', '--id', 'A', '--exact', '--source', 'winget',
                                '--accept-source-agreements', '--accept-package-agreements']


def test_winget_counts_an_already_installed_package_as_done(cmds):
    cmds.codes['install'] = 5
    IR.winget(['A'], lambda t: None)
    assert cmds.calls[1][0][1:4] == ['list', '--id', 'A']
    assert cmds.calls[1][1] == {'capture_output': True}
    cmds.codes['list'] = 1
    with pytest.raises(RuntimeError, match='could not install A .exit code 5'):
        IR.winget(['A'], lambda t: None)


def test_winget_missing_says_how_to_get_it(monkeypatch):
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    with pytest.raises(RuntimeError, match='App Installer'):
        IR.winget(['A'])


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_sends_a_user_agent(monkeypatch, tmp_path):
    seen = []

    def urlopen(req, timeout):
        seen.append((req.full_url, req.get_header('User-agent'), timeout))
        return _Resp(b'payload')
    monkeypatch.setattr(IR.urllib.request, 'urlopen', urlopen)
    log = []
    target = IR.download('https://x/f.exe', tmp_path / 'f.exe', log.append)
    assert target.read_bytes() == b'payload'
    assert seen == [('https://x/f.exe', 'sjj-rocksmith', 600)]
    assert log == ['downloading https://x/f.exe']


def test_install_directx_only_when_its_dll_is_missing(cmds, monkeypatch):
    got, log = [], []
    monkeypatch.setattr(IR, 'download', lambda url, target, log: got.append((url, target.name)) or target)
    monkeypatch.setattr(IR, 'directx_ok', lambda: True)
    IR.install_directx(log.append)
    assert (got, cmds.calls) == ([], [])
    assert log == ['The DirectX 9 runtime (June 2010) is already installed.']
    monkeypatch.setattr(IR, 'directx_ok', lambda: False)
    IR.install_directx(log.append)
    assert got == [(IR.DIRECTX_URL, 'directx_Jun2010_redist.exe')]
    unpack, setup = (c[0] for c in cmds.calls)
    assert unpack[0].endswith('directx_Jun2010_redist.exe')
    assert unpack[1:2] == ['/Q']
    assert unpack[2].startswith('/T:')
    assert setup == [str(Path(unpack[2][3:]) / 'DXSETUP.exe'), '/silent']         # run where it was unpacked
    cmds.codes['/silent'] = 3
    with pytest.raises(RuntimeError, match='DirectX 9 runtime .June 2010. could not be installed'):
        IR.install_directx(log.append)


def test_install_wwise_installs_the_runtimes_and_opens_the_download_page(cmds, monkeypatch):
    opened, log, dx = [], [], []
    monkeypatch.setattr(IR.webbrowser, 'open', opened.append)
    monkeypatch.setattr(IR, 'install_directx', dx.append)
    IR.install_wwise(log.append)
    assert dx == [log.append]
    assert [c[0][3] for c in cmds.calls] == IR.VCREDIST
    assert opened == ['https://www.audiokinetic.com/download/', 'https://ignition4.customsforge.com/tools/wwise']
    assert 'sign in, install Wwise 2021.1' in log[-1]
    assert 'without an account' in log[-1]


def test_py_launcher_on_the_path_then_in_the_user_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(IR.shutil, 'which', lambda name: 'C:/Windows/py.exe')
    assert IR.py_launcher() == 'C:/Windows/py.exe'
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    assert IR.py_launcher() == 'py'
    exe = tmp_path / 'Programs' / 'Python' / 'Launcher' / 'py.exe'
    exe.parent.mkdir(parents=True)
    exe.write_text('')
    assert IR.py_launcher() == str(exe)


def test_has_nvidia_needs_the_tool_and_a_listed_card(cmds, monkeypatch):
    assert IR.has_nvidia()
    assert cmds.calls[0][0] == ['nvidia-smi', '-L']
    cmds.codes['-L'] = 9
    assert not IR.has_nvidia()
    monkeypatch.setattr(IR.shutil, 'which', lambda name: None)
    assert not IR.has_nvidia()


@pytest.mark.parametrize('cuda, index', [(False, 'cpu'), (True, 'cu126')])
def test_venv_commands_are_the_setup_lines_with_absolute_programs(monkeypatch, tmp_path, cuda, index):
    monkeypatch.setattr(IR.config, 'ROOT', tmp_path)
    monkeypatch.setattr(IR, 'py_launcher', lambda: 'C:/py.exe')
    vpy = str(tmp_path / '.venv_demucs' / 'Scripts' / 'python.exe')
    assert IR.venv_commands(cuda) == [
        ['C:/py.exe', '-3.11', '-m', 'venv', '.venv_demucs'],
        [vpy, '-m', 'pip', 'install', 'torch', 'torchaudio', '--index-url', f'https://download.pytorch.org/whl/{index}'],
        [vpy, '-m', 'pip', 'install', 'demucs', 'librosa', 'soundfile']]


def test_install_demucs_gets_python_311_only_when_missing(cmds, monkeypatch, tmp_path):
    monkeypatch.setattr(IR.config, 'ROOT', tmp_path)
    monkeypatch.setattr(IR, 'has_nvidia', lambda: False)
    log = []
    IR.install_demucs(log.append)
    assert cmds.calls[0][0][1:] == ['-3.11', '--version']
    assert not any('Python.Python.3.11' in c[0] for c in cmds.calls)
    assert all(c[1] == {'cwd': tmp_path} for c in cmds.calls[1:])
    assert 'no NVIDIA driver: the CPU build of PyTorch' in log
    cmds.calls.clear()
    cmds.codes['--version'] = 1
    monkeypatch.setattr(IR, 'has_nvidia', lambda: True)
    IR.install_demucs(log.append)
    assert cmds.calls[1][0][3] == 'Python.Python.3.11'
    assert cmds.calls[1][0][-4:] == ['--scope', 'user', '--override', IR.PYTHON_OPTIONS]
    assert 'InstallLauncherAllUsers=0' in IR.PYTHON_OPTIONS
    assert '/quiet' in IR.PYTHON_OPTIONS
    assert 'NVIDIA driver found: the CUDA build of PyTorch' in log
    cmds.codes['venv'] = 1
    with pytest.raises(RuntimeError, match='Demucs venv could not be set up'):
        IR.install_demucs(log.append)


def test_install_dispatches_to_the_installer_or_winget(monkeypatch):
    got = []
    monkeypatch.setattr(IR, 'INSTALLERS', {'wwise': lambda log: got.append('wwise')})
    monkeypatch.setattr(IR, 'winget', lambda ids, log: got.append(ids))
    IR.install('wwise')
    IR.install('git')
    assert got == ['wwise', ['Git.Git']]


def test_main_lists_without_items_or_with_list(capsys):
    assert IR.main([]) == 0
    assert capsys.readouterr().out.strip() == IR.describe(list(IR.ITEMS))
    assert IR.main(['--list', 'git']) == 0
    assert capsys.readouterr().out.strip() == IR.describe(['git'])


def test_main_refuses_unknown_items(capsys):
    with pytest.raises(SystemExit):
        IR.main(['git', 'android_studio'])
    assert 'unknown item(s) android_studio' in capsys.readouterr().err


def test_main_goes_on_after_a_failure_and_reports_it(monkeypatch, capsys):
    def fake(key, log=print):
        if key == 'git':
            raise RuntimeError('broken')
    monkeypatch.setattr(IR, 'install', fake)
    assert IR.main(['git', 'jdk']) == 1
    out = capsys.readouterr().out
    assert '=== Git' in out
    assert '=== Java JDK 17' in out
    assert 'FAILED: broken' in out
    assert out.rstrip().endswith('Failed: Git')
    assert IR.main(['jdk']) == 0
    assert capsys.readouterr().out.rstrip().endswith('Done.')


def _fake_android_download(monkeypatch):
    import zipfile

    def fake(url, target, log=print):
        assert url == IR.ANDROID_TOOLS_URL
        with zipfile.ZipFile(target, 'w') as z:
            z.writestr('cmdline-tools/bin/android.exe', 'x')
        return target
    monkeypatch.setattr(IR, 'download', fake)


def test_android_sdk_installs_the_two_packages_with_the_unpacked_tool(monkeypatch, tmp_path):
    _fake_android_download(monkeypatch)
    monkeypatch.delenv('ANDROID_HOME', raising=False)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    sdk = tmp_path / 'Android' / 'Sdk'
    calls = []

    def fake_run(argv, log=print, **kw):
        assert Path(argv[0]).is_file()                      # unpacked before it runs
        calls.append((argv[1:], kw))
        (sdk / 'platforms' / 'android-36').mkdir(parents=True)
        (sdk / 'platforms' / 'android-36' / 'android.jar').write_text('x')
        return 0
    monkeypatch.setattr(IR, 'run', fake_run)
    IR.install('android_sdk', lambda t: None)
    assert calls == [(['--no-metrics', f'--sdk={sdk}', 'sdk', 'install', 'platforms;android-36', 'build-tools;36.0.0'],
                      {'stdin': IR.subprocess.DEVNULL})]


@pytest.mark.parametrize('rc', [0, 1])
def test_android_sdk_that_is_not_there_afterwards_fails(monkeypatch, tmp_path, rc):
    _fake_android_download(monkeypatch)
    monkeypatch.setenv('ANDROID_HOME', str(tmp_path / 'sdk'))
    monkeypatch.setattr(IR, 'run', lambda argv, log=print, **kw: rc)
    with pytest.raises(RuntimeError, match='Android SDK could not be installed'):
        IR.install('android_sdk', lambda t: None)


def _urlopen_raising(monkeypatch, reason):
    def boom(*a, **kw):
        raise IR.urllib.error.URLError(reason)
    monkeypatch.setattr(IR.urllib.request, 'urlopen', boom)


@pytest.mark.parametrize('rc', [0, 22])
def test_download_goes_to_curl_when_python_cannot_verify_the_certificate(monkeypatch, tmp_path, rc):
    _urlopen_raising(monkeypatch, IR.ssl.SSLCertVerificationError('unable to get local issuer certificate'))
    calls = []
    monkeypatch.setattr(IR, 'run', lambda argv, log=print, **kw: calls.append(argv) or rc)
    target = tmp_path / 'f.zip'
    if rc:
        with pytest.raises(RuntimeError, match='could not download https://x/f.zip'):
            IR.download('https://x/f.zip', target, lambda t: None)
    else:
        assert IR.download('https://x/f.zip', target, lambda t: None) == target
    argv = calls[0]
    assert Path(argv[0]).name == 'curl.exe'
    assert argv[-1] == 'https://x/f.zip'
    assert argv[-2] == target
    assert '--insecure' not in argv
    assert '-k' not in argv          # the certificate is still verified


def test_download_does_not_retry_other_errors(monkeypatch, tmp_path):
    _urlopen_raising(monkeypatch, OSError('no network'))
    monkeypatch.setattr(IR, 'run', lambda *a, **kw: pytest.fail('curl must not run'))
    with pytest.raises(IR.urllib.error.URLError):
        IR.download('https://x/f.zip', tmp_path / 'f.zip', lambda t: None)
