"""Report the equivalent (duplicate) arrangements of a generated rs/<lang> directory.

    python tools/duplicate_arrangements.py data/V<version>/rs/H [-o report.md]
    python tools/duplicate_arrangements.py data/V<version>/all-variants/H --json -o tests/fixtures/equivalence_H.json

Reads the instrument XMLs NNN/NNN_<variant>.xml of every song folder and groups each song's arrangements by their
equivalence key (sjjrs.equivalence: same instrument class, score and look in Rocksmith; the tone does not count).
Of every class the first in registry order is kept, the others are dropped. The Markdown report lists
- per song the classes with more than one member (kept -> dropped),
- per variant pair (kept, dropped) in how many songs and which,
- per variant the number of songs where it is unique (built and kept), dropped, not built.
With --json the output is the equivalence fixture instead (json_text(): per song its classes, keys and song numbers
only), which drives the package tests (tests/test_default_packages.py); a step that adds or changes a variant
regenerates it. Song numbers and variant keys only, no song text. Build every variant first with `tools/sjj_rs.py --all-variants`
for a full picture (a normal run writes only the variants the packages list).
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sjjrs import equivalence as EQ                 # noqa: E402
from sjjrs import variants as VR                    # noqa: E402


def song_folders(rs_dir):
    """{song number: folder} of the NNN folders of `rs_dir`."""
    return {int(d.name): d for d in sorted(Path(rs_dir).iterdir()) if d.is_dir() and d.name.isdigit()}


def analyse(rs_dir):
    """{song: [[kept, dropped...], ...]} (every class, singletons included) of the songs of `rs_dir`."""
    return {n: EQ.classes(EQ.song_keys(folder, n)) for n, folder in song_folders(rs_dir).items()}


def _songs(ns):
    return ', '.join(str(n) for n in ns)


def report(per_song):
    """The Markdown report of analyse()'s result."""
    lines = ['# Duplicate arrangements', '',
             f'{len(per_song)} songs. Equivalent: same instrument class (guitar / bass), tuning, capo, notes, chords, '
             'techniques, fingers, chord templates and hand shapes (sjjrs.equivalence); the first in registry order is '
             'kept.', '', '## Per song', '']
    pairs = defaultdict(list)
    counts = {k: {'unique': 0, 'dropped': 0} for k in VR.VARIANTS}
    for n, classes in sorted(per_song.items()):
        multi = [c for c in classes if len(c) > 1]
        for c in classes:
            counts[c[0]]['unique'] += 1
            for d in c[1:]:
                counts[d]['dropped'] += 1
                pairs[(c[0], d)].append(n)
        if multi:
            lines.append(f'- {n:03d}: ' + '; '.join(f"{c[0]} -> {', '.join(c[1:])}" for c in multi))
    if not any(len(c) > 1 for cs in per_song.values() for c in cs):
        lines.append('No equivalent arrangements.')
    lines += ['', '## Variant pairs', '', '| Kept | Dropped | Songs | Which |', '|---|---|---|---|']
    for (kept, drop), ns in sorted(pairs.items(), key=lambda kv: (-len(kv[1]), EQ.registry_order([kv[0][0]]), kv[0])):
        lines.append(f'| {kept} | {drop} | {len(ns)} | {_songs(ns)} |')
    lines += ['', '## Per variant', '', '| Variant | Unique | Dropped | Not built |', '|---|---|---|---|']
    for k, c in counts.items():
        lines.append(f"| {k} | {c['unique']} | {c['dropped']} | {len(per_song) - c['unique'] - c['dropped']} |")
    return '\n'.join(lines) + '\n'


def json_text(per_song):
    """The equivalence fixture of analyse()'s result: {"songs": {"NNN": [[kept, dropped...], ...]}} (every class,
    singletons included, so the built variants are the union), one song per line."""
    rows = [f'    {json.dumps(f"{n:03d}")}: {json.dumps(classes)}' for n, classes in sorted(per_song.items())]
    return '{\n  "songs": {\n' + ',\n'.join(rows) + '\n  }\n}\n'


def fixture_dropped(classes):
    """(built variant keys, {dropped: kept}) of one song's classes of the fixture."""
    return {k for c in classes for k in c}, {d: c[0] for c in classes for d in c[1:]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rs_dir', help='a generated rs/<lang> directory (song folders NNN/)')
    ap.add_argument('-o', '--out', help='write the report here (default: print it)')
    ap.add_argument('--json', action='store_true', help='write the equivalence fixture (JSON) instead of the report')
    a = ap.parse_args(argv)
    if not Path(a.rs_dir).is_dir():
        ap.error(f'not a directory: {a.rs_dir}')
    per_song = analyse(a.rs_dir)
    text = json_text(per_song) if a.json else report(per_song)
    if a.out:
        Path(a.out).write_text(text, encoding='utf-8')
        print(f'report written to {a.out}')
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
