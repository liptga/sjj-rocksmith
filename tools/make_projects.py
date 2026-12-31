#!/usr/bin/env python3
"""Write a DLC Builder project (.rs2dlc) for every song folder made by sjj_rs.py.

    python tools/make_projects.py [--lang H] [--data data] [songs ...]

One project per package of the package configuration (sjjrs.packages: the user's file or the built-in default) that
the song gets: the package whose folder is '' lands next to the song's files (data/rs/<lang>/NNN/NNN.rs2dlc), every
other one in its folder below (NNN/<folder>/NNN<dlc_suffix>.rs2dlc). A project lists the lead, rhythm and bass slots
of its package (main, then bonus) and its vocals, plus the recording, a 30 s preview and the package's cover. Each
arrangement's base tone is the tone of its slot entry ({"variant", "tone"}); the catalogue tones the package uses are
written into the project (every built-in tone is `in_project`; a tone of a user file with `in_project` false is left
out, and DLC Builder gives a base tone the project lacks its default (distorted) tone at build time). Build the packages with tools/build_dlc.py.

A project with more than packages.MAX_ARRANGEMENTS instrumental arrangements is never written: make_project raises
TooManyArrangements and the command line exits with that message on stderr (the "Max5" crash of the game; resolve()
already caps every package, this is the safety net). Every arrangement ID carries ID_GENERATION (see ids()).
"""
import argparse
import json
import re
import shutil
import subprocess
import unicodedata
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sjjrs import arrange  # noqa: E402
from sjjrs import audio  # noqa: E402
from sjjrs import config  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402

# DLC Builder enums (Rocksmith2014.DLCProject.Arrangement)
LEAD, RHYTHM, BASS = 0, 2, 3
ROUTE_LEAD, ROUTE_RHYTHM, ROUTE_BASS = 1, 2, 4
PRIORITY_MAIN, PRIORITY_ALTERNATIVE, PRIORITY_BONUS = 0, 1, 2
SLOT_PRIORITY = (PRIORITY_MAIN, PRIORITY_BONUS)                  # the first and second slot of an instrument
# DLC Builder's arrangement type and route mask per instrument
INSTRUMENT = {'lead': (LEAD, ROUTE_LEAD), 'rhythm': (RHYTHM, ROUTE_RHYTHM), 'bass': (BASS, ROUTE_BASS)}
DROP_D = [-2, 0, 0, 0, 0, 0]
OLD_PACKAGE_DIRS = ('chords', 'solo')                    # sub-folders of an earlier layout: removed

PREVIEW_SECONDS = 30.0
ID_GENERATION = 3                                       # in every arrangement ID; bump to give all of them new IDs


def ascii_sort(text):
    """Sort field: accents removed (the builder derives package file names from it)."""
    return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()


def ids(lang, n, part, package='blue'):
    """(PersistentID, MasterID) of an arrangement in the package with the id `package`. Rocksmith keys arrangements by
    these across every installed package, so the packages of a song must not share them: the same lead / rhythm /
    vocals of four packages with one ID showed up in only one of them (blue has no package in its key).

    ID_GENERATION goes into every ID. The game remembers arrangements by their IDs (statistics, and apparently what
    once crashed it: the packages with six arrangements), so bumping it gives
    every arrangement of every package new IDs, and the game forgets their statistics. DLC keys and files stay."""
    key = f'{lang}/{n}/{part}' if package == 'blue' else f'{lang}/{n}/{package}/{part}'
    u = uuid.uuid5(uuid.NAMESPACE_URL, f'sjj-rocksmith/g{ID_GENERATION}/{key}')
    return str(u), 1 + int(u.int % 2_000_000_000)


class TooManyArrangements(ValueError):
    """A project would get more than PK.MAX_ARRANGEMENTS playable arrangements (the game's "Max5" crash)."""


def check_arrangements(n, package, arrangements):
    """Raise TooManyArrangements when the project of `package` for song n has more than PK.MAX_ARRANGEMENTS
    instrumental arrangements (the vocals do not count): a safety net behind packages.resolve()'s cap."""
    count = sum(a['Case'] == 'Instrumental' for a in arrangements)
    if count > PK.MAX_ARRANGEMENTS:
        raise TooManyArrangements(
            f'song {n}, package {package["id"]!r}: {count} playable arrangements, Rocksmith allows at most '
            f'{PK.MAX_ARRANGEMENTS} in one package (more crash the game)')


def instrumental(lang, n, part, name, route, priority, base_tone, tuning=None, prefix='', package='blue', id_part=None):
    """An instrumental arrangement of the XML of variant `part`; `id_part` (default `part`) names it for its IDs, so
    the same variant twice in one package (with two tones) gets two arrangement IDs."""
    uid, master = ids(lang, n, id_part or part, package)
    return {'Case': 'Instrumental', 'Fields': [{
        'ID': uid, 'XML': f'{prefix}{n:03d}_{part}.xml', 'Name': name, 'RouteMask': route, 'Priority': priority,
        'ScrollSpeed': 1.3, 'BassPicked': False, 'Tuning': tuning or [0] * 6, 'TuningPitch': 440,
        'BaseTone': base_tone, 'Tones': [], 'MasterID': master, 'PersistentID': uid}]}


def vocals(lang, n, prefix='', package='blue', folder=''):
    """The vocals arrangement of the package with the id `package` and the folder `folder` (its own vocals file)."""
    uid, master = ids(lang, n, 'vocals', package)
    return {'Case': 'Vocals', 'Fields': [{
        'ID': uid, 'XML': prefix + arrange.vocals_file(n, folder), 'Japanese': False, 'MasterID': master,
        'PersistentID': uid}]}


def make_preview(ogg, out, start, seconds=PREVIEW_SECONDS):
    cmd = [audio.ffmpeg_exe(), '-y', '-loglevel', 'error', '-ss', f'{start:.2f}', '-t', f'{seconds}', '-i', str(ogg),
           '-af', f'afade=t=in:d=1,afade=t=out:st={seconds - 1.5}:d=1.5', '-ar', '44100', str(out)]
    subprocess.run(cmd, check=True)


_PACKAGES = None


def package_config():
    """The effective package configuration (sjjrs.packages.load); loaded once per process."""
    global _PACKAGES
    if _PACKAGES is None:
        _PACKAGES = PK.load()
    return _PACKAGES


def package_tones(cfg, slots):
    """The catalogue tones of a package with its resolved `slots` that go into its project (the in_project ones its
    arrangements play), in catalogue order, each stored under its base tone name. `Volume` is written as a string:
    DLC Builder's tone (ToneDto) reads it as one and refuses to load a project whose tone has a numeric Volume (the
    catalogue keeps it as a number)."""
    used = {e['tone'] for entries in slots.values() for e in entries}
    return [_project_tone({**t['gear'], 'Key': t['base_tone']}) for name, t in cfg['tones'].items()
            if name in used and t['in_project']]


def _project_tone(tone):
    if 'Volume' in tone:
        tone['Volume'] = str(tone['Volume'])
    return tone


def package_arrangements(lang, n, cfg, package, slots, made):
    """The arrangements of one package: its lead, rhythm and bass slots (main, then bonus; drop-D tuning from the
    report's parts `made`) and its vocals. Every slot entry is one arrangement with its own tone as the base tone; the
    first entry of a variant keeps the variant's IDs, a later entry of the same variant (both play the same XML) gets
    IDs of its own (the part `<key>#2`, `#3`, ...)."""
    prefix = '../' if package['folder'] else ''
    arrs = []
    count = {}
    for inst in VR.INSTRUMENTS:
        kind, route = INSTRUMENT[inst]
        for priority, e in zip(SLOT_PRIORITY, slots[inst]):
            k = e['variant']
            tuning = DROP_D if made.get(k, {}).get('drop_d') else None
            base_tone = cfg['tones'][e['tone']]['base_tone']
            count[k] = count.get(k, 0) + 1
            id_part = f'{k}#{count[k]}' if count[k] > 1 else k
            arrs.append(instrumental(lang, n, k, kind, route, priority, base_tone, tuning, prefix, package['id'],
                                     id_part))
    return arrs + [vocals(lang, n, prefix, package['id'], package['folder'])]


def _ensure_preview(folder, n, ogg, rep, length):
    """The preview wav of song n, (re)made when missing or older than the ogg; returns its path."""
    first = (rep['timing'].get('verse_spans') or [[20.0]])[0][0]        # the first verse's start (20 s without one)
    start = min(rep['rocksmith_shift_s'] + first, max(0.0, length - PREVIEW_SECONDS))
    preview = folder / f'{n:03d}_preview.wav'
    if not preview.exists() or preview.stat().st_mtime < ogg.stat().st_mtime:
        make_preview(ogg, preview, start)
    return preview


def _remove_stale_packages(folder, n, cfg, written):
    """Remove the package projects of the song folder `folder` that this run did not write: the sub-folders of the
    packages the song no longer gets (a configured package folder, one holding a project, or one of the earlier
    layout's OLD_PACKAGE_DIRS), and a project in the song folder itself that is no longer made."""
    current = {p.parent for p in written}
    known = {p['folder'] for p in cfg['packages']} | set(OLD_PACKAGE_DIRS)
    for sub in folder.iterdir():
        if sub.is_dir() and sub not in current and (sub.name in known or any(sub.glob('*.rs2dlc'))):
            shutil.rmtree(sub, ignore_errors=True)
    for stale in folder.glob(f'{n:03d}*.rs2dlc'):
        if stale not in written:
            stale.unlink()


def make_project(folder, lang, dlc_suffix='', cfg=None):
    """Write the project of every package the song in `folder` gets under the package configuration `cfg` (default
    package_config()); returns the path of the first one (None when the song gets no package)."""
    cfg = package_config() if cfg is None else cfg
    n = int(folder.name)
    rep = json.loads((folder / f'{n:03d}_report.json').read_text(encoding='utf-8'))
    head = ET.parse(folder / f'{n:03d}_lead.xml').getroot()
    ogg = folder / f'{n:03d}.ogg'
    length = audio.duration(ogg)

    preview = _ensure_preview(folder, n, ogg, rep, length)

    title = head.findtext('title')
    made = rep.get('parts') or {}
    resolved = PK.resolve(cfg, PK.available(made, rep.get('dropped')))

    written = []
    for package in cfg['packages']:
        slots = resolved.get(package['id'])
        if slots is None:
            continue
        arrangements = package_arrangements(lang, n, cfg, package, slots, made)
        check_arrangements(n, package, arrangements)
        sub_dir = folder / package['folder']                        # folder '': the song folder itself
        sub_dir.mkdir(exist_ok=True)
        key = package['dlc_suffix']
        written.append(write_project(
            sub_dir, f'{n:03d}{key}.rs2dlc', head, lang, n, dlc_suffix + key, title + package['title_suffix'][lang],
            arrangements, ogg, preview, length,
            '../' if package['folder'] else '', arrange.package_file(n, 'cover', package['folder'], 'png'),
            package_tones(cfg, slots)))
    _remove_stale_packages(folder, n, cfg, written)
    return written[0] if written else None


def write_project(folder, name, head, lang, n, key_suffix, title, arrangements, ogg, preview, length, prefix,
                  cover, tones=()):
    artist = head.findtext('artistName')
    album = head.findtext('albumName')
    project = {
        'Version': '1',
        'DLCKey': f'sjj{lang.lower()}{n:03d}{key_suffix}',
        'ArtistName': {'Value': artist, 'SortValue': ascii_sort(artist)},
        'Title': {'Value': title, 'SortValue': ascii_sort(title)},
        'AlbumName': {'Value': album, 'SortValue': ascii_sort(album)},
        'Year': int(head.findtext('albumYear') or 2016),
        'AlbumArtFile': prefix + cover,
        'AudioFile': {'Path': prefix + ogg.name, 'Volume': -7.0},
        'AudioFileLength': round(length, 3),
        'AudioPreviewFile': {'Path': prefix + preview.name, 'Volume': -7.0},
        'IgnoredIssues': [],
        'Arrangements': arrangements,
        'Tones': tones,
    }
    path = folder / name
    text = json.dumps(project, indent=2, ensure_ascii=False)
    if not path.exists() or path.read_text(encoding='utf-8') != text:   # keep the time stamp of an unchanged project
        path.write_text(text, encoding='utf-8')
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', type=int, help='song numbers (default: all that have output)')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--data', default=None, help='the program\'s generated-files root, not the downloads root '
                    '(default sjjrs.config.gen_dir of the settings file, i.e. data/V<version>)')
    ap.add_argument('--rs-root', default='rs', help='folder under --data holding the song outputs, e.g. rs_v2')
    ap.add_argument('--dlc-suffix', default='', help='appended to the DLC key, so an alternate rs-root does '
                    'not collide with the original packages (e.g. v2)')
    a = ap.parse_args()
    root = Path(a.data or config.gen_dir(config.load())) / a.rs_root / a.lang
    folders = [root / f'{n:03d}' for n in a.songs] if a.songs else sorted(p for p in root.iterdir() if re.fullmatch(r'\d{3}', p.name))
    for f in folders:
        try:
            print(make_project(f, a.lang, a.dlc_suffix))
        except TooManyArrangements as e:
            sys.exit(f'cannot write the DLC Builder project: {e}')     # stderr, exit code 1


if __name__ == '__main__':
    main()
