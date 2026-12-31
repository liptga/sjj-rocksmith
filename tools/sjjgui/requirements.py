"""Requirement checks of the window: version parsing and the finders (.NET, Git, Wwise, JDK, Android SDK, Demucs)
behind the `Requirement` rows of the requirements screen, and the Smart App Control row (it must not be on). No Tk."""
import os
import re
import shutil
import subprocess
from pathlib import Path

from sjjrs import rsbuild
from sjjgui.settings import NOWIN

# Minimum versions: the ones the pipeline was developed and tested with.
MIN_DOTNET = (10, 0, 402)
MIN_WWISE = (2021, 1, 0, 7575)
MIN_GIT = (2, 0, 0)          # only clones Rocksmith2014.NET (make_all.py's setup step), any 2.x does that
# Optional, only for building the Android tap app: AGP 9.5 needs JDK >= 17, Gradle 9.9 runs on <= 25; the app
# compiles against API 36. The upper bounds are exclusive.
MIN_JDK, MAX_JDK = (17,), (22,)
MIN_ANDROID_BUILD_TOOLS, MAX_ANDROID_BUILD_TOOLS = (36, 0, 0), (37,)
ANDROID_PLATFORM = 'android-36'
# Optional, only for the recording's bass stems (the beat step): any Demucs 4 venv
MIN_DEMUCS = (4, 0)
DEMUCS_PROBE = 'import demucs, librosa, soundfile; print(demucs.__version__)'
JDK_GLOB = 'jdk-*'
# (base folder, glob) of the usual JDK install locations; a module-level tuple so tests can replace it
JDK_ROOTS = (
    (r'C:\Program Files\Eclipse Adoptium', JDK_GLOB),
    (r'C:\Program Files\Microsoft', JDK_GLOB),
    (r'C:\Program Files\Java', JDK_GLOB),
    (r'C:\Program Files\Zulu', 'zulu-*'),
    (r'C:\Program Files\Android\Android Studio', 'jbr'),
)


# ---------------------------------------------------------------------------------------------- requirements
def _vtuple_step(tok, groups, dot):
    """One token of vtuple: the new (groups, dot), or None when the run of at least two groups in `groups` has ended.
    dot: the last token was a single dot after a digit group."""
    if tok == '.':
        if not dot:
            return groups, True
        if len(groups) > 1:
            return None                     # '..' ends the run
        return [], False
    if dot and tok.isdigit():
        return groups + [tok], False
    if len(groups) > 1:
        return None
    return ([tok] if tok.isdigit() else []), False


def vtuple(text):
    # first run of digit groups joined by single dots, with at least two groups (a token scan, no nested regex)
    groups, dot = [], False
    for tok in re.findall(r'\d+|\.|[^\d.]+', text):
        step = _vtuple_step(tok, groups, dot)
        if step is None:
            break
        groups, dot = step
    return tuple(int(x) for x in groups[:4]) if len(groups) > 1 else ()


def vtext(v):
    return '.'.join(str(x) for x in v)


def find_dotnet(user_path=None):
    """(path, newest SDK version) of dotnet.exe; user_path is a dotnet.exe chosen by the user."""
    cands = [user_path, shutil.which('dotnet'), *rsbuild.DOTNET_CANDIDATES]
    for c in cands:
        if c and Path(c).is_file():
            try:
                out = subprocess.run([c, '--list-sdks'], capture_output=True, text=True, timeout=30,
                                     creationflags=NOWIN).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            vs = [vtuple(m) for m in re.findall(r'^\d+\.\d+\.\d+', out, re.M)]
            return c, max(vs, default=None)
    return None, None


def find_git(user_path=None):
    """(path, version) of git.exe; user_path is a git.exe chosen by the user."""
    cands = [user_path, shutil.which('git'), r'C:\Program Files\Git\cmd\git.exe']
    for c in cands:
        if c and Path(c).is_file():
            try:
                out = subprocess.run([c, '--version'], capture_output=True, text=True, timeout=30,
                                     creationflags=NOWIN).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            return c, vtuple(out) or None
    return None, None


def wwise_dirs(user_path=None):
    out = [user_path, os.environ.get('WWISEROOT')]
    for base in (r'C:\Program Files (x86)\Audiokinetic', r'C:\Program Files\Audiokinetic'):
        b = Path(base)
        if b.is_dir():
            out += sorted(str(p) for p in b.glob('Wwise*') if p.is_dir())
    return [d for d in out if d and Path(d).is_dir()]


def find_wwise(user_path=None):
    """(folder, version) of the newest Wwise; the version comes from the folder name ('Wwise 2021.1.0.7575')."""
    best = (None, None)
    for d in wwise_dirs(user_path):
        v = vtuple(Path(d).name) or None
        if v and (best[1] is None or v > best[1]):
            best = (d, v)
    if best[0] is None and wwise_dirs(user_path):
        return wwise_dirs(user_path)[0], None            # a folder without a version in its name
    return best


def java_release_version(home):
    """JAVA_VERSION of a JDK folder's `release` file ('17.0.12' -> (17, 0, 12)), or None."""
    try:
        m = re.search(r'^JAVA_VERSION="(\d+(?:\.\d+)*)', (Path(home) / 'release').read_text(encoding='utf-8',
                                                                                         errors='replace'), re.M)
    except OSError:
        return None
    return tuple(int(x) for x in m.group(1).split('.')) if m else None


def find_jdk(user_path=None):
    """(JDK folder, version): the newest valid one inside [MIN_JDK, MAX_JDK), else the first valid one. A folder
    is valid when it has bin/java.exe; user_path is a JDK folder chosen by the user."""
    cands = [user_path, os.environ.get('JAVA_HOME')]
    java = shutil.which('java')
    if java:
        cands.append(str(Path(java).resolve().parent.parent))
    for base, pattern in JDK_ROOTS:
        if Path(base).is_dir():
            cands += sorted(str(p) for p in Path(base).glob(pattern))
    valid, seen = [], set()
    for c in cands:
        if c and c not in seen and (Path(c) / 'bin' / 'java.exe').is_file():
            seen.add(c)
            valid.append((c, java_release_version(c)))
    fitting = [(v, c) for c, v in valid if v and MIN_JDK <= v < MAX_JDK]
    if fitting:
        v, c = max(fitting)
        return c, v
    return valid[0] if valid else (None, None)


def find_android_sdk(user_path=None):
    """(SDK folder, newest build-tools 36.x version) of the first SDK that has the API 36 platform; the version
    is None when it has no 36.x build-tools. user_path is an SDK folder chosen by the user."""
    local = os.environ.get('LOCALAPPDATA')
    cands = [user_path, os.environ.get('ANDROID_HOME'), os.environ.get('ANDROID_SDK_ROOT'),
             str(Path(local) / 'Android' / 'Sdk') if local else None]
    for c in cands:
        if c and (Path(c) / 'platforms' / ANDROID_PLATFORM / 'android.jar').is_file():
            tools = [vtuple(p.name) for p in (Path(c) / 'build-tools').glob(f'{MIN_ANDROID_BUILD_TOOLS[0]}.*')
                     if p.is_dir()]
            return c, max((v for v in tools if v), default=None)
    return None, None


def find_demucs(user_path=None):
    """(python.exe, Demucs version) of the Demucs venv: the python.exe chosen by the user, else the Python of the
    pipeline's `beat.python` setting. A Python that cannot import demucs, librosa and soundfile counts as not found."""
    import make_all                                  # lazy: a big module the other finders do not need
    from sjjrs import config
    cands = [user_path]
    try:
        cands.append(str(make_all.beat_python(config.load())))
    except (OSError, ValueError, KeyError):
        pass
    for c in cands:
        if c and Path(c).is_file():
            try:
                r = subprocess.run([c, '-c', DEMUCS_PROBE], capture_output=True, text=True, timeout=120,
                                   creationflags=NOWIN)
            except (OSError, subprocess.SubprocessError):
                continue
            if r.returncode == 0:
                return c, vtuple(r.stdout) or None
    return None, None


def demucs_info():
    """The info text of the Demucs row; the setup lines come from beat_tightness."""
    import beat_tightness
    return (
        'Demucs (https://github.com/adefossez/demucs) separates a recording into drums, bass, vocals and the '
        'rest. It is optional.\n\n'
        'What the program uses it for (the "beat" step): the bass stem of every recording, the source of the bass '
        'arrangements "bass_stem" and its guitar copy "rhythm_stembass" (the rhythm the recording\'s own bass plays); '
        'and the beat tightness file of a recording that has none or whose recording changed (the shipped files '
        'cover the songbook\'s recordings).\n\n'
        'Without it: the two stem arrangements are missing on every song that has no stem; every other arrangement '
        'and package is built, and the packages fall back to their other arrangements. The stems are made from the '
        'recordings, so they are never shipped: you make them yourself.\n\n'
        'Installation: Python 3.11, then these lines in a command prompt in the program folder (about 1 GB '
        'download):\n    ' + '\n    '.join(beat_tightness.VENV_SETUP) + '\n\n'
        'The first run separates every recording: a few hours on the CPU, once. With an NVIDIA card the CUDA build of '
        'PyTorch is about five times faster; use these lines instead:\n    '
        + '\n    '.join(beat_tightness.VENV_SETUP_CUDA) + '\n\n'
        'The program finds .venv_demucs\\Scripts\\python.exe by itself; if the venv is elsewhere, choose its '
        'python.exe with the button below.')


WWISE_NO_ACCOUNT = 'https://ignition4.customsforge.com/tools/wwise'
# Wwise's authoring tool loads d3dx9_43.dll of the DirectX 9 runtime of June 2010, which is not part of Windows; its
# winget package (Microsoft.DirectX) is only a framework package for Store apps, so the redist comes from Microsoft
DIRECTX_URL = ('https://download.microsoft.com/download/8/4/A/84A35BF1-DAFE-4AE8-82AF-AD2AE20B6B14/'
               'directx_Jun2010_redist.exe')
DIRECTX_DLL = 'd3dx9_43.dll'


def directx_ok():
    """The 64-bit DLL of the DirectX 9 runtime (June 2010) Wwise needs is installed."""
    return (Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / DIRECTX_DLL).is_file()


SAC_KEY = r'SYSTEM\CurrentControlSet\Control\CI\Policy'
SAC_STATES = {0: 'off', 1: 'on', 2: 'evaluation'}         # VerifiedAndReputablePolicyState
SAC_URL = 'https://support.microsoft.com/en-us/topic/what-is-smart-app-control-285ea03d-fa88-4d56-882e-6698afdb7003'


def find_smart_app_control(user_path=None):
    """(state, None): 'off', 'on' or 'evaluation' (Windows 11's VerifiedAndReputablePolicyState), None when this
    Windows has no Smart App Control (Windows 10, no such value). user_path is not used."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SAC_KEY) as k:
            value = winreg.QueryValueEx(k, 'VerifiedAndReputablePolicyState')[0]
    except (ImportError, OSError):
        return None, None
    return SAC_STATES.get(value, 'on'), None


class Requirement:
    def __init__(self, key, name, minimum, finder, choose, hint, info, required=True, maximum=None,
                 optional_text='optional, only for the Android app', group='android'):
        self.key, self.name, self.minimum, self.finder = key, name, minimum, finder
        self.choose, self.hint, self.info = choose, hint, info    # choose: 'file' | 'dir', hint: file dialog title
        self.required, self.maximum = required, maximum           # maximum: exclusive upper bound, or None
        self.optional_text, self.group = optional_text, group    # group of an optional row: 'android' | 'demucs'
        self.path = self.version = None
        self.ok = False

    def check(self, user_path):
        self.path, self.version = self.finder(user_path)
        self.ok = bool(self.path and self.version and self.minimum <= self.version
                       and (self.maximum is None or self.version < self.maximum))

    def needs_text(self):
        return (f'needs {vtext(self.minimum)} or newer' if self.maximum is None
                else f'needs {vtext(self.minimum)} or newer, below {vtext(self.maximum)}')

    def status_text(self):
        if not self.path:
            text = f'{self.name}: not found ({self.needs_text()})'
        elif self.version is None:
            text = f'{self.name}: {self.path} (version unknown, {self.needs_text()})'
        elif self.version < self.minimum:
            text = f'{self.name} {vtext(self.version)}: too old ({self.needs_text()})'
        elif not self.ok:
            text = f'{self.name} {vtext(self.version)}: too new ({self.needs_text()})'
        else:
            return f'{self.name} {vtext(self.version)}'
        return text if self.required else f'{text} - {self.optional_text}'


class SmartAppControl(Requirement):
    """Not a program but a Windows setting that must not be on: the finder gives its state as the path; no version and
    nothing to choose. Not there or not on is met."""

    TEXTS = {None: 'not on this Windows', 'off': 'off', 'evaluation': 'evaluation mode (blocks nothing)',
             'on': 'on - it blocks the package builder, turn it off (see the info icon)'}

    def __init__(self, finder=find_smart_app_control):
        super().__init__(
            'smart_app_control', 'Smart App Control', None, finder, None, None,
            "Smart App Control (Windows 11) blocks every program and DLL that is neither signed nor known to Microsoft's "
            'cloud, and the pipeline runs such programs: the package builder (tools\\RsBuild) is compiled on this '
            'computer by the first START, so nobody else runs that exact file and it is never "known"; Wwise is not '
            'signed either. With Smart App Control on, the build fails.\n\n'
            'Turn it off: Windows Security > App & browser control > Smart App Control settings > Off. In evaluation '
            'mode it blocks nothing yet, but Windows may later turn it on by itself.\n\n'
            'On older Windows 11 versions it can only be turned on again by reinstalling Windows; recent updates allow '
            "it in the same settings. Microsoft's questions and answers:\n" + SAC_URL)

    def check(self, user_path):
        self.path, self.version = self.finder(user_path)
        self.ok = self.path != 'on'

    def status_text(self):
        return f'{self.name}: {self.TEXTS.get(self.path, self.path)}'


class WwiseRequirement(Requirement):
    """The Wwise row: a Wwise of a good version and the DirectX 9 runtime (June 2010) it needs (`directx`)."""

    def __init__(self, *args, directx=directx_ok, **kw):
        super().__init__(*args, **kw)
        self.directx, self.directx_ok, self.wwise_ok = directx, None, False

    def check(self, user_path):
        super().check(user_path)
        self.wwise_ok, self.directx_ok = self.ok, self.directx()
        self.ok = self.wwise_ok and self.directx_ok

    def status_text(self):
        if self.wwise_ok and not self.directx_ok:
            return f'{self.name} {vtext(self.version)}: the DirectX 9 runtime (June 2010) is missing'
        return super().status_text()


def requirements():
    return [
        WwiseRequirement(
            'wwise', 'Audiokinetic Wwise', MIN_WWISE, find_wwise, 'dir', 'Select the Wwise folder (Wwise 20xx...)',
            'Wwise converts the audio to the Rocksmith format (the same installation DLC Builder uses). Neither the '
            'launcher nor Wwise has a winget package.\n\n'
            '1. Install the Visual C++ runtimes Wwise needs (the launcher does not install them). In a command prompt:\n'
            '    winget install Microsoft.VCRedist.2013.x64 Microsoft.VCRedist.2013.x86 Microsoft.VCRedist.2015+.x64\n'
            f'   and the DirectX 9 runtime of June 2010 (Wwise needs its {DIRECTX_DLL}, which Windows does not have; the '
            'winget package Microsoft.DirectX does not install it): download\n'
            '   ' + DIRECTX_URL + '\n'
            '   run it, unpack it into an empty folder and run DXSETUP.exe there.\n'
            '2. Install the Audiokinetic Launcher from https://www.audiokinetic.com/download/ (a free account is needed).\n'
            f'3. In the launcher install Wwise {vtext(MIN_WWISE[:3])} or newer, up to 2023 (the versions DLC Builder '
            'supports; the Windows authoring tool).\n'
            '4. Start Wwise once.\n\n'
            "Without an Audiokinetic account: CustomsForge's Ignition offers Wwise 2021.1.0.7575 as its \"DLC Builder "
            "bundle\" (not from Audiokinetic; you accept Audiokinetic's licence on the page) instead of steps 2 and 3:\n"
            '    ' + WWISE_NO_ACCOUNT + '\n\n'
            'If it is installed in an unusual place, choose its folder (e.g. "Wwise 2021.1.0.7575") with the button below.'),
        Requirement(
            'dotnet', '.NET SDK', MIN_DOTNET, find_dotnet, 'file', 'Select dotnet.exe',
            'The .NET 10 SDK builds the Rocksmith packages.\n\n'
            'In a command prompt:\n    winget install Microsoft.DotNet.SDK.10\n\n'
            'or download the installer from https://dotnet.microsoft.com/download/dotnet/10.0\n\n'
            f'Version {vtext(MIN_DOTNET)} or newer is needed. If dotnet.exe is somewhere else, choose it with the '
            'button below.'),
        Requirement(
            'git', 'Git', MIN_GIT, find_git, 'file', 'Select git.exe',
            'Git downloads the Rocksmith2014.NET sources once, at the first START; the package builder is made '
            'from them.\n\n'
            'In a command prompt:\n    winget install Git.Git\n\n'
            'or download the installer from https://git-scm.com/download/win\n\n'
            'If git.exe is somewhere else, choose it with the button below.'),
        SmartAppControl(),
        Requirement(
            'jdk', 'Java JDK', MIN_JDK, find_jdk, 'dir', 'Select the JDK folder (the one containing bin\\java.exe)',
            'The Android app is built with a Java 17-21 JDK. In a command prompt:\n'
            '    winget install Microsoft.OpenJDK.17\n\n'
            'or install Eclipse Temurin 17 from https://adoptium.net\n\n'
            'If it is installed elsewhere, choose its folder (the one containing bin\\java.exe) with the button below.',
            required=False, maximum=MAX_JDK),
        Requirement(
            'android_sdk', 'Android SDK (build-tools)', MIN_ANDROID_BUILD_TOOLS, find_android_sdk, 'dir',
            'Select the Android SDK folder',
            '"Install missing..." installs it without Android Studio (ticking it accepts the Android SDK licence).\n\n'
            'By hand: install Android Studio (https://developer.android.com/studio), start it once and let it install the SDK '
            '(default folder %LOCALAPPDATA%\\Android\\Sdk); then in More Actions > SDK Manager tick '
            '"Android 16.0 (API 36)" (SDK Platforms) and "Android SDK Build-Tools 36" (SDK Tools).\n\n'
            'Without Android Studio:\n'
            '1. Download the command line tools from\n'
            '   https://developer.android.com/studio#command-line-tools-only\n'
            '2. Unzip it.\n'
            '3. Run the command:\n'
            '    android.exe sdk install "platforms;android-36" "build-tools;36.0.0"\n\n'
            'The first build also downloads Gradle (internet needed). If the SDK is elsewhere, choose its folder with '
            'the button below.',
            required=False, maximum=MAX_ANDROID_BUILD_TOOLS),
        Requirement(
            'demucs', 'Demucs (Python venv)', MIN_DEMUCS, find_demucs, 'file', 'Select the python.exe of the Demucs venv',
            demucs_info(), required=False, optional_text='optional, for the recording\'s bass arrangements',
            group='demucs'),
    ]
