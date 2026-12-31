"""Settings of the whole pipeline: sjj_config.json in the repository root."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / 'sjj_config.json'
VERSION_PATH = ROOT / 'VERSION'
SCORE_SONGS = range(1, 152)        # the songs of the score pages
LEAD_SHEETS = range(152, 165)      # songs after the 151 of the score pages: one-staff lead sheets, only in the jwpub
ALL_SONGS = range(1, max(LEAD_SHEETS) + 1)
ENV_VAR = 'SJJ_CONFIG'


def path():
    """The settings file in use: $SJJ_CONFIG when set (make_all.py --config sets it for its sub-scripts), else PATH."""
    return Path(os.environ.get(ENV_VAR) or PATH)


_settings_path = path      # load()'s parameter shadows path()


def load(path=None):
    path = Path(path) if path else _settings_path()
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        sys.exit(f'cannot read the settings file {path}: {e}')


def data_dir(cfg):
    d = Path(cfg.get('data_dir', 'data'))
    return d if d.is_absolute() else ROOT / d


def version(path=None):
    """The program version (VERSION file at the repo root): every file the program generates, as opposed to what
    it downloads or what the user hand-makes, is written under data_dir/V<version> (gen_dir below), so a version
    bump regenerates everything fresh while the previous version's files stay untouched on disk."""
    path = Path(path) if path else VERSION_PATH
    try:
        text = path.read_text(encoding='utf-8').strip()
    except OSError as e:
        sys.exit(f'cannot read the version file {path}: {e}')
    if not text:
        sys.exit(f'the version file {path} is empty')
    return text


def gen_dir(cfg):
    """Where the program's own generated files of the current version live (data_dir/V<version>); downloaded
    files (the PDFs, the jwpub files, the recordings) and the hand-tapped mark files stay directly under
    data_dir, shared by every version."""
    return data_dir(cfg) / f'V{version()}'


MB_PER_JOB = 1000      # a worker process (numpy/scipy/librosa + audio) can commit about this much memory


def _meminfo_mb(key):
    """One value of /proc/meminfo in MB (Linux, WSL); None when it is not there."""
    try:
        for line in Path('/proc/meminfo').read_text(encoding='ascii').splitlines():
            if line.startswith(key + ':'):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def free_commit_mb():
    """Memory the OS can still promise to new processes, in MB; None when unknown (macOS). Windows: free RAM + page
    file ("commit"); running out of it makes DLL loads fail with "the paging file is too small" (WinError 1455).
    Linux / WSL: the available RAM + the free swap."""
    if sys.platform == 'win32':
        return _windows_free_commit_mb()
    ram = _meminfo_mb('MemAvailable')
    return None if ram is None else ram + (_meminfo_mb('SwapFree') or 0)


def _windows_free_commit_mb():
    import ctypes

    class MemStatus(ctypes.Structure):
        _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong)] + \
                   [(n, ctypes.c_ulonglong) for n in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile',
                                                      'ullAvailPageFile', 'ullTotalVirtual', 'ullAvailVirtual',
                                                      'ullAvailExtendedVirtual')]
    st = MemStatus()
    st.dwLength = ctypes.sizeof(st)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return st.ullAvailPageFile // (1024 * 1024)


def configured_jobs(cfg=None):
    """`rocksmith.jobs` of the settings (cfg, or the settings file when none is given); None when it is not set."""
    if cfg is None:
        try:
            cfg = json.loads(_settings_path().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
    jobs = (cfg.get('rocksmith') or {}).get('jobs')
    return max(1, int(jobs)) if jobs else None


def default_jobs(cfg=None):
    """How many processes / songs run at the same time, for every tool (--jobs, ProcessPoolExecutor, RsBuild): the
    setting `rocksmith.jobs` when there is one, else the logical core count + 50 %, but no more than the free commit
    memory allows (MB_PER_JOB each), at least 1. A `--jobs` on the command line overrides it."""
    jobs = configured_jobs(cfg)
    if jobs:
        return jobs
    jobs = round((os.cpu_count() or 1) * 1.5)       # at least 2: round(1.5) = 2
    free = free_commit_mb()
    if free is not None:
        jobs = min(jobs, max(1, free // MB_PER_JOB))
    return jobs
