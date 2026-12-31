#!/usr/bin/env python3
"""Build the Rocksmith packages (.psarc) of many songs in one go, without the DLC Builder window.

    python tools/build_dlc.py [--lang H] [--data data/V<version>] [--platforms pc,mac] [--no-projects] [songs ...]

For every song folder in <data>/rs/<lang>/ this writes the DLC Builder project (tools/make_projects.py), runs
tools/RsBuild (a console program on top of Rocksmith2014.NET: Wwise audio conversion, DD levels, packaging,
the same as DLC Builder's Release Build; PC and/or Mac, see --platforms) and moves the packages to <data>/dlc/<lang>/ (config
rocksmith.dlc_dir), their file names tagged with the program version (e.g. foo_V1.0.0_p.psarc for PC and
foo_V1.0.0_m.psarc for Mac; the name must still end in "_p.psarc" / "_m.psarc" or Rocksmith does not list the package).
The decision is made per project (one per package a song gets): a project is up to date when the package of every
platform for it (named the way DLC Builder names it, see package_stem) is in that folder and newer than the project and
every file it references (arrangement XMLs, vocals, cover, audio, preview). Only the projects that are not up to date
are passed to RsBuild (project files, not song folders; in a list file when there are too many for one command
line), only their stale packages next to them are removed and only
their new packages are moved, so an interrupted run can be repeated and a changed package rebuilds only itself.

One-time setup (see README): .NET 10 SDK, a clone of https://github.com/iminashi/Rocksmith2014.NET
(path in the RS2014NET environment variable, default data/rs2014net/Rocksmith2014.NET) and Wwise 2019-2023.
"""
import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).parent
SUFFIX = {'pc': '_p', 'mac': '_m'}    # the package file name endings Rocksmith requires per platform
sys.path.insert(0, str(HERE))
import make_projects  # noqa: E402
from sjjrs import config, progress, rsbuild  # noqa: E402
PROJ = HERE / 'RsBuild'    # the literal also makes make_release.py ship the project (same folder as rsbuild.PROJ)
DLL = rsbuild.DLL


def dotnet():
    exe = rsbuild.find_dotnet()
    if not exe:
        sys.exit('dotnet not found: install the .NET 10 SDK (winget install Microsoft.DotNet.SDK.10)')
    return exe


def parse_platforms(text):
    """'pc,mac' -> ['pc', 'mac'] (lowercase, no repeats, order kept); an unknown name or none at all is an error."""
    names = []
    for part in str(text).split(','):
        name = part.strip().lower()
        if name not in SUFFIX:
            raise ValueError(f'unknown platform {part.strip()!r}: use pc and/or mac')
        if name not in names:
            names.append(name)
    return names


def _name_part(text):
    # DLC Builder's file-name rule: spaces become '-', every other character but ASCII letters, digits and '-' goes
    return re.sub(r'[^A-Za-z0-9-]', '', text.replace(' ', '-'))


def package_stem(project):
    """The file name DLC Builder gives the package of the project dict `project`, without the platform ending and
    extension: '<artist sort>_<title sort>_v<version>' (e.g. 'Enekeljunk-orommel_001---Cim-szolo_v1'; checked against
    every package of a full build)."""
    return f"{_name_part(project['ArtistName']['SortValue'])}_{_name_part(project['Title']['SortValue'])}_v{project['Version']}"


def project_inputs(path, project):
    """The files the project at `path` (its dict `project`) builds from: the project itself, the cover, the audio,
    the preview and every arrangement XML (the vocals included), resolved against the project's folder."""
    refs = [project.get('AlbumArtFile'), (project.get('AudioFile') or {}).get('Path'),
            (project.get('AudioPreviewFile') or {}).get('Path')]
    # DLC Builder's form of an arrangement: {'Case': 'Instrumental' / 'Vocals', 'Fields': [{'XML': ...}]}
    refs += [f.get('XML') for a in project.get('Arrangements') or [] for f in a.get('Fields') or []]
    return [path] + [path.parent / r for r in refs if r]


def _up_to_date(path, out, ver, platforms=('pc',)):
    """True when the output folder `out` holds the package of every platform of the project at `path`, each newer
    than the project and every file it references; an unreadable project or a missing input is never up to date."""
    try:
        project = json.loads(path.read_text(encoding='utf-8'))
        stem = package_stem(project)
        newest = max(f.stat().st_mtime for f in project_inputs(path, project))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    for pf in platforms:
        pkg = out / f'{stem}_V{ver}{SUFFIX[pf]}.psarc'
        if not pkg.exists() or pkg.stat().st_mtime <= newest:
            return False
    return True


def _remove_stale(todo):
    for f in todo:
        for stale in Path(f).parent.glob('*.psarc'):    # left over from an older build: RsBuild would skip the project
            if stale.stem.endswith(tuple(SUFFIX.values())):
                stale.unlink()


def _move_packages(todo, out, ver):
    for f in todo:
        for p in Path(f).parent.glob('*.psarc'):     # RsBuild writes a project's packages next to it
            # must still end in "_p.psarc" / "_m.psarc" (Rocksmith's own naming rule), so the version goes before that suffix
            if not p.stem.endswith(tuple(SUFFIX.values())):
                continue
            new_name = re.sub(r'_([pm])$', lambda m: f'_V{ver}_{m.group(1)}', p.stem) + p.suffix
            shutil.move(str(p), out / new_name)     # one folder with all the packages, ready to copy


def _write_projects(a, data, nums):
    for n in nums:
        try:
            make_projects.make_project(Path(data) / a.rs_root / a.lang / f'{n:03d}', a.lang, a.dlc_suffix)
        except Exception as e:
            sys.exit(f'cannot write the project of song {n}: {e}')


def _dlc_subdir(a):
    if a.dlc_subdir is not None:
        return a.dlc_subdir
    return '' if a.rs_root == 'rs' else a.rs_root


def _parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', type=int, help='song numbers (default: all)')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--data', help='the program\'s generated-files root, not the downloads root '
                    '(default sjjrs.config.gen_dir of the settings file, i.e. data/V<version>)')
    ap.add_argument('--rs-root', default='rs', help='folder under --data holding the song outputs, e.g. rs_v2')
    ap.add_argument('--dlc-suffix', default='', help='passed to make_projects.py, see its --dlc-suffix')
    ap.add_argument('--dlc-subdir', help='folder under rocksmith.dlc_dir for the built packages '
                    '(default: none for the original --rs-root rs, else --rs-root, so an alternate rs-root '
                    'lands in its own packages folder without changing where the original ones go)')
    ap.add_argument('--platforms', help='comma-separated: pc and/or mac (default: rocksmith.platforms '
                    'in the settings file, else pc); a package is built per platform (_p.psarc / _m.psarc)')
    ap.add_argument('--no-projects', action='store_true', help='keep the existing .rs2dlc files (default: rewrite them)')
    ap.add_argument('--jobs', type=int, help='songs built at once by RsBuild (default: rocksmith.jobs '
                    'in the settings file, else logical processors + 50%%; pass 1 if concurrent builds misbehave)')
    return ap.parse_args()


# Windows refuses a command line over 32767 characters (WinError 206); a full run of all songs and packages passes
# more than a thousand project paths, so beyond this many characters they go to RsBuild in a list file ("@file").
MAX_ARGS_CHARS = 24000


@contextlib.contextmanager
def _project_args(todo, folder):
    """The project arguments of the RsBuild call: the paths themselves, or `@<list file>` (one path per line, written
    into `folder` and removed afterwards) when they would make the command line too long."""
    if sum(len(t) + 3 for t in todo) <= MAX_ARGS_CHARS:
        yield list(todo)
        return
    listing = Path(folder) / 'rsbuild_projects.txt'
    listing.write_text(''.join(t + '\n' for t in todo), encoding='utf-8')
    try:
        yield ['@' + str(listing)]
    finally:
        listing.unlink(missing_ok=True)


RSBUILD_COUNT = re.compile(r'^\[(\d+)/(\d+)\] ')       # RsBuild's "[3/120] <project>" line of every package


def _pump_rsbuild_output(fd):
    """Passes RsBuild's output on line by line; the "[i/N]" lines also move the window's progress bar."""
    with open(fd, encoding='utf-8', errors='replace', closefd=True) as lines:
        for line in lines:
            print(line, end='', flush=True)
            m = RSBUILD_COUNT.match(line)
            if m:
                progress.report(int(m.group(1)) / int(m.group(2)), f'package {m.group(1)}/{m.group(2)}')


def _run_rsbuild(argv):
    """Runs RsBuild. Under the window (a progress bar listens) its output goes through a pipe that is read line by
    line; otherwise it simply goes to the console."""
    env = {**os.environ, 'PYTHONUTF8': '1'}
    if not progress.enabled():
        return subprocess.run(argv, env=env)
    read_fd, write_fd = os.pipe()
    reader = threading.Thread(target=_pump_rsbuild_output, args=(read_fd,), daemon=True)
    reader.start()
    try:
        return subprocess.run(argv, env=env, stdout=write_fd, stderr=subprocess.STDOUT)
    finally:
        os.close(write_fd)
        reader.join()


def main():
    a = _parse_args()
    cfg = config.load()
    try:
        platforms = parse_platforms(a.platforms if a.platforms is not None else ','.join(cfg['rocksmith'].get('platforms', ['pc'])))
    except ValueError as e:
        sys.exit(str(e))
    data = a.data or str(config.gen_dir(cfg))
    root = Path(data) / a.rs_root / a.lang
    nums = a.songs or sorted(int(p.name) for p in root.iterdir() if re.fullmatch(r'\d{3}', p.name))
    dn = dotnet()
    if rsbuild.ensure(dn, None, os.environ.get('RS2014NET')):
        sys.exit('building tools/RsBuild failed (see the messages above)')
    if not a.no_projects:
        _write_projects(a, data, nums)
    dlc_subdir = _dlc_subdir(a)
    ver = config.version()
    out = config.gen_dir(cfg) / cfg['rocksmith'].get('dlc_dir', 'dlc') / dlc_subdir / a.lang
    out.mkdir(parents=True, exist_ok=True)
    projects = [p for n in nums for p in sorted((root / f'{n:03d}').rglob('*.rs2dlc'))]
    todo = [str(p) for p in projects if not _up_to_date(p, out, ver, platforms)]
    print(f'{len(projects) - len(todo)} packages already built in {out}, {len(todo)} to build')
    _remove_stale(todo)
    jobs = a.jobs if a.jobs is not None else config.default_jobs(cfg)
    r = None
    if todo:
        with _project_args(todo, out) as files:
            r = _run_rsbuild([dn, str(DLL), '--jobs', str(jobs),
                              *(['--platforms', ','.join(platforms)] if platforms != ['pc'] else []), *files])
    _move_packages(todo, out, ver)
    built = [p for pf in platforms for p in out.glob(f'*_V{ver}{SUFFIX[pf]}.psarc')]
    print(f'{len(built)} packages in {out}')
    sys.exit(r.returncode if r else 0)


if __name__ == '__main__':
    main()
