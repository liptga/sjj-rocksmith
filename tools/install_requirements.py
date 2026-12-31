"""Installs the requirements of the window (sjjgui/requirements.py) by itself, for a user who trusts the program and does
not want to install them one by one. The window's "Install missing..." button lists exactly what would be downloaded
and from where (`describe`), and runs this script with the items the user ticked; it can also run on its own:

    python tools/install_requirements.py --list               # what every item downloads, from where, how
    python tools/install_requirements.py dotnet git wwise     # install these

Items (the keys of the requirement rows):
* dotnet, git, jdk: winget packages (Microsoft's package manager of Windows 10 / 11);
* wwise: only what may be installed without the user: the Visual C++ runtimes Wwise needs (winget; the Wwise Launcher
  does not install them) and the DirectX 9 runtime of June 2010 (its d3dx9_43.dll: Microsoft's redist, unpacked and
  run silently; skipped when the DLL is there), then the two download pages open in the browser: Audiokinetic's (its launcher needs the
  user's own free account) and CustomsForge's Ignition (Wwise 2021.1 without an account). Wwise itself is never
  downloaded here: the user accepts its licence, and it may not be redistributed on its own;
* demucs: Python 3.11 (winget, when `py -3.11` does not run), then the `.venv_demucs` venv with the lines of
  beat_tightness.VENV_SETUP, or VENV_SETUP_CUDA when an NVIDIA driver (nvidia-smi) is there.
* android_sdk: without Android Studio: Google's command line tools (unpacked into a temporary folder), whose
  `android.exe sdk install` puts the platform and the build-tools the app needs into the SDK folder (ANDROID_HOME, else
  %LOCALAPPDATA%\\Android\\Sdk) without asking and writes the accepted licence there. Installing it therefore accepts
  the Android SDK licence: the item's text says so, and it is only ticked by the user. Usage data is not sent
  (--no-metrics). No Java is needed for this (the app's build needs the jdk item).

winget accepts the packages' licences on the user's behalf (--accept-package-agreements): the window says so before
the user agrees. A failed item is reported and the next one goes on; the exit code is 1 when any failed."""
import argparse
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import beat_tightness  # noqa: E402
from sjjgui.requirements import (ANDROID_PLATFORM, DIRECTX_URL, MIN_ANDROID_BUILD_TOOLS,  # noqa: E402
                                 directx_ok)
from sjjrs import config  # noqa: E402

WWISE_PAGES = ['https://www.audiokinetic.com/download/', 'https://ignition4.customsforge.com/tools/wwise']
VCREDIST = ['Microsoft.VCRedist.2013.x64', 'Microsoft.VCRedist.2013.x86', 'Microsoft.VCRedist.2015+.x64']
PYTHON_311 = 'Python.Python.3.11'
# the python.org installer quiet and for this user only, the py launcher too: no window, no administrator prompt
PYTHON_OPTIONS = '/quiet InstallAllUsers=0 InstallLauncherAllUsers=0 Include_launcher=1 PrependPath=1'
DEMUCS_VENV = '.venv_demucs'
ANDROID_TOOLS_URL = 'https://dl.google.com/android/repository/commandlinetools-win_latest.zip'
ANDROID_LICENCE_URL = 'https://developer.android.com/studio/terms'
ANDROID_PACKAGES = [f'platforms;{ANDROID_PLATFORM}', 'build-tools;' + '.'.join(map(str, MIN_ANDROID_BUILD_TOOLS))]

ITEMS = {
    'dotnet': {
        'name': '.NET 10 SDK', 'size': 'about 250 MB',
        'what': 'winget install Microsoft.DotNet.SDK.10 (from Microsoft)', 'winget': ['Microsoft.DotNet.SDK.10']},
    'git': {
        'name': 'Git', 'size': 'about 70 MB',
        'what': 'winget install Git.Git (from git-scm.com)', 'winget': ['Git.Git']},
    'wwise': {
        'name': 'Wwise: its Visual C++ and DirectX runtimes', 'size': 'about 140 MB',
        'what': 'winget install ' + ' '.join(VCREDIST) + ' (from Microsoft); the DirectX 9 runtime of June 2010 '
                '(directx_Jun2010_redist.exe from download.microsoft.com, installed silently); then two download pages open in the '
                'browser, where you install Wwise 2021.1 (up to 2023) yourself and accept its licence: the Audiokinetic '
                'Launcher (your own free Audiokinetic account) or the "DLC Builder bundle" of CustomsForge\'s Ignition '
                '(no account; not from Audiokinetic); then start Wwise once'},
    'jdk': {
        'name': 'Java JDK 17 (optional, Android app)', 'size': 'about 180 MB',
        'what': 'winget install Microsoft.OpenJDK.17 (from Microsoft)', 'winget': ['Microsoft.OpenJDK.17']},
    'android_sdk': {
        'name': 'Android SDK (optional, Android app)', 'size': 'about 300 MB',
        'what': "Google's command line tools, without Android Studio (commandlinetools-win_latest.zip from "
                f'dl.google.com), then {" and ".join(ANDROID_PACKAGES)} into %LOCALAPPDATA%\\Android\\Sdk (or '
                'ANDROID_HOME). By ticking it you accept the Android SDK License Agreement: '
                f'{ANDROID_LICENCE_URL}'},
    'demucs': {
        'name': 'Demucs venv (optional, bass stems)', 'size': 'about 1 GB (3 GB with an NVIDIA card)',
        'what': 'Python 3.11 (winget install Python.Python.3.11, from python.org, if missing), then the venv '
                f'{DEMUCS_VENV} in the program folder with PyTorch (download.pytorch.org; the CUDA build when an NVIDIA '
                'driver is found) and demucs, librosa, soundfile (pypi.org)'},
}
ADMIN = 'Some installers ask for administrator rights (a Windows prompt you confirm).'


def describe(keys):
    """The text the window shows before installing: every item, what it downloads and from where."""
    lines = []
    for k in keys:
        it = ITEMS[k]
        lines.append(f'{it["name"]} ({it["size"]}):\n    {it["what"]}')
    return '\n\n'.join(lines)


def run(argv, log=print, **kw):
    """Runs a command, its output to the console; returns the exit code (1 when it cannot be started)."""
    log('$ ' + ' '.join(map(str, argv)))
    try:
        return subprocess.run([str(a) for a in argv], **kw).returncode
    except OSError as e:
        log(f'cannot run: {e}')
        return 1


def winget_exe():
    exe = shutil.which('winget')
    if not exe:
        raise RuntimeError('winget is missing: install "App Installer" from the Microsoft Store, then try again')
    return exe


def winget(ids, log=print, extra=()):
    """Installs winget packages (`extra`: more winget arguments); one that is already installed counts as done
    (`winget list` finds it)."""
    exe = winget_exe()
    for pid in ids:
        rc = run([exe, 'install', '--id', pid, '--exact', '--source', 'winget', '--accept-source-agreements',
                  '--accept-package-agreements', *extra], log)
        if rc and run([exe, 'list', '--id', pid, '--exact', '--accept-source-agreements'], log,
                      capture_output=True) != 0:
            raise RuntimeError(f'winget could not install {pid} (exit code {rc})')


def download(url, target, log=print):
    """Downloads `url` into the file `target`. A fresh Windows has not fetched every root certificate yet (seen with
    dl.google.com in Windows Sandbox): Windows gets one when a program using its own TLS asks, which Python does not, so
    a certificate Python cannot verify goes to Windows' curl.exe, which verifies it that way."""
    log(f'downloading {url}')
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'sjj-rocksmith'}),
                                    timeout=600) as r, open(target, 'wb') as f:
            shutil.copyfileobj(r, f)
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
        log("Python cannot verify the certificate yet; downloading with Windows' curl.exe instead")
        curl = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'curl.exe'
        if run([curl, '--fail', '--location', '--silent', '--show-error', '--user-agent', 'sjj-rocksmith',
                '--output', target, url], log):
            raise RuntimeError(f'could not download {url}') from e
    return target


def install_directx(log=print):
    """The DirectX 9 runtime of June 2010 (d3dx9_43.dll) when it is missing: Microsoft's redist unpacked quietly into
    a temporary folder, then its DXSETUP.exe /silent (asks for administrator rights)."""
    if directx_ok():
        log('The DirectX 9 runtime (June 2010) is already installed.')
        return
    with tempfile.TemporaryDirectory() as tmp:
        exe = download(DIRECTX_URL, Path(tmp) / 'directx_Jun2010_redist.exe', log)
        unpacked = Path(tmp) / 'dx'
        if run([exe, '/Q', f'/T:{unpacked}'], log) or run([unpacked / 'DXSETUP.exe', '/silent'], log):
            raise RuntimeError('the DirectX 9 runtime (June 2010) could not be installed')


def install_wwise(log=print):
    winget(VCREDIST, log)
    install_directx(log)
    log(f'Opening {WWISE_PAGES[0]} (the Audiokinetic Launcher: sign in, install Wwise 2021.1, up to 2023, in it) and '
        f'{WWISE_PAGES[1]} (its "DLC Builder bundle", Wwise 2021.1.0.7575 without an account). Install one of them, '
        'start Wwise once, then press "Check again".')
    for page in WWISE_PAGES:
        webbrowser.open(page)


def py_launcher():
    exe = shutil.which('py')
    if exe:
        return exe
    local = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Python' / 'Launcher' / 'py.exe'
    return str(local) if local.is_file() else 'py'


def has_nvidia():
    return bool(shutil.which('nvidia-smi')) and run(['nvidia-smi', '-L'], lambda _t: None, capture_output=True) == 0


def venv_commands(cuda):
    """The setup lines of beat_tightness as argv lists, run in the program folder: `py` is the found launcher, the
    venv's python its absolute path."""
    lines = beat_tightness.VENV_SETUP_CUDA if cuda else beat_tightness.VENV_SETUP
    vpy = config.ROOT / DEMUCS_VENV / 'Scripts' / 'python.exe'
    out = []
    for line in lines:
        argv = line.split()
        if argv[0] == 'py':
            argv[0] = py_launcher()
        elif argv[0].replace('\\', '/') == f'{DEMUCS_VENV}/Scripts/python':
            argv[0] = str(vpy)
        out.append(argv)
    return out


def install_demucs(log=print):
    if run([py_launcher(), '-3.11', '--version'], log) != 0:
        winget([PYTHON_311], log, ['--scope', 'user', '--override', PYTHON_OPTIONS])
    cuda = has_nvidia()
    log('NVIDIA driver found: the CUDA build of PyTorch' if cuda else 'no NVIDIA driver: the CPU build of PyTorch')
    for argv in venv_commands(cuda):
        if run(argv, log, cwd=config.ROOT):
            raise RuntimeError('the Demucs venv could not be set up (see above)')


def android_sdk_dir():
    """Where the SDK goes: ANDROID_HOME, else the default folder the window looks in."""
    home = os.environ.get('ANDROID_HOME')
    return Path(home) if home else Path(os.environ['LOCALAPPDATA']) / 'Android' / 'Sdk'


def install_android_sdk(log=print):
    sdk = android_sdk_dir()
    # the tools are only needed for this installation; android.exe may still hold a file when the folder goes
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        archive = download(ANDROID_TOOLS_URL, Path(tmp) / 'commandlinetools.zip', log)
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        exe = Path(tmp) / 'cmdline-tools' / 'bin' / 'android.exe'
        # stdin closed: a question could not be answered in the window's console
        rc = run([exe, '--no-metrics', f'--sdk={sdk}', 'sdk', 'install', *ANDROID_PACKAGES], log,
                 stdin=subprocess.DEVNULL)
    if rc or not (sdk / 'platforms' / ANDROID_PLATFORM / 'android.jar').is_file():
        raise RuntimeError(f'the Android SDK could not be installed into {sdk} (see above)')
    log(f'The Android SDK is in {sdk}.')


INSTALLERS = {'wwise': install_wwise, 'demucs': install_demucs, 'android_sdk': install_android_sdk}


def install(key, log=print):
    if key in INSTALLERS:
        INSTALLERS[key](log)
    else:
        winget(ITEMS[key]['winget'], log)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('items', nargs='*', metavar='item', help='any of: ' + ', '.join(ITEMS))
    ap.add_argument('--list', action='store_true', help='only print what every item downloads, from where')
    a = ap.parse_args(argv)
    unknown = [k for k in a.items if k not in ITEMS]
    if unknown:
        ap.error(f'unknown item(s) {", ".join(unknown)}; any of: {", ".join(ITEMS)}')
    if a.list or not a.items:
        print(describe(a.items or list(ITEMS)))
        return 0
    failed = []
    for key in a.items:
        print(f'\n=== {ITEMS[key]["name"]}', flush=True)
        try:
            install(key)
        except (RuntimeError, OSError) as e:
            print(f'FAILED: {e}', flush=True)
            failed.append(ITEMS[key]['name'])
    print('\nFailed: ' + ', '.join(failed) if failed else '\nDone.', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
