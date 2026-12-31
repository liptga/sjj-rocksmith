"""Regression check of the Rocksmith output against a frozen baseline.

    python tests/regress_rs.py              # regenerate the five songs, then compare
    python tests/regress_rs.py --compare    # compare only (data/plan-check must exist)

Regenerates songs 17, 24, 136, 155, 160 (four-part songs, an interlude, lead sheets) into data/plan-check/
(tools/sjj_rs.py --out data/plan-check/rs --no-check-audio --force, then tools/make_projects.py --data
data/plan-check) and compares the files under data/plan-baseline/rs/H/ (generated from commit bd4c9ac, before the
package system existed, gitignored, never regenerated) with their twins under data/plan-check/rs/H/.

Compared (`kept()`): the files that hold the music and must not change when only the packages and their tones do:
    NNN_<variant>.xml   the arrangement XML of every variant (not the vocals): text equal once the
                        lastConversionDateTime element is blanked (it holds the generation time)
    NNN.ogg             the audio, byte-wise once every page's stream serial number and checksum are blanked (ffmpeg
                        picks a random serial on every encode)
    NNN_preview.wav     the preview audio, byte-wise
    NNN_beatmap.csv     the beat map, byte-wise
    NNN_cover*.png      the covers (the seven default packages keep the old palette colours), byte-wise
A changed or missing compared file fails (exit 1); a new one (a variant or a package cover the baseline did not have)
is allowed and listed.

Changed on purpose (package editor v2: named packages, a tone per arrangement, seven default packages): the
projects (*.rs2dlc, they list the tones and the new package folders), the vocals (NNN_vocals*.xml, their intro lines
name the arrangements and tones), and every other file (paragraph notes, RESULTS.md). They are not compared for
equality; the ones that differ, are missing or are new are only listed.
Skipped altogether: *_report.json, summary.*, index.html (they hold run times and measured onsets).

The run always uses the built-in default package configuration, never the user's data/packages.json: the
generators are started with the environment variable PACKAGES_DEFAULT_ENV set to 1, which the package-configuration
loader (step 3 of the plan) must honour."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONGS = (17, 24, 136, 155, 160)
LANG = 'H'
BASELINE = ROOT / 'data' / 'plan-baseline'
CHECK = ROOT / 'data' / 'plan-check'
PACKAGES_DEFAULT_ENV = 'SJJ_PACKAGES_DEFAULT'
SKIPPED = re.compile(r'(.*_report\.json|summary\..*|index\.html)')
KEPT = re.compile(r'\d{3}(_(?!vocals)[a-z0-9_]+\.xml|\.ogg|_preview\.wav|_beatmap\.csv|_cover(_[a-z0-9_]+)?\.png)')
_DATE = re.compile(r'<lastConversionDateTime>[^<]*</lastConversionDateTime>')


def skipped(name):
    """True for the files whose content changes from run to run (reports, summaries)."""
    return bool(SKIPPED.fullmatch(name))


def kept(name):
    """True for the files that must stay equal to the baseline (variant XMLs, audio, beat map, covers)."""
    return bool(KEPT.fullmatch(name))


def ogg_masked(data):
    """The Ogg stream `data` with the serial number and the CRC of every page zeroed; a broken page structure is
    returned unchanged from that point on (the byte compare then fails on it)."""
    d, i = bytearray(data), 0
    while i + 27 <= len(d) and d[i:i + 4] == b'OggS':
        segs = d[i + 26]
        d[i + 14:i + 18] = d[i + 22:i + 26] = bytes(4)
        i += 27 + segs + sum(d[i + 27:i + 27 + segs])
    return bytes(d)


def same_file(a, b):
    """True when the two files are equal under the rule of their type (see the module docstring)."""
    if a.suffix == '.xml':
        def text(p):
            return _DATE.sub('<lastConversionDateTime/>', p.read_text(encoding='utf-8'))
        return text(a) == text(b)
    if a.suffix == '.rs2dlc':
        return json.loads(a.read_text(encoding='utf-8')) == json.loads(b.read_text(encoding='utf-8'))
    if a.suffix == '.ogg':
        return ogg_masked(a.read_bytes()) == ogg_masked(b.read_bytes())
    return a.read_bytes() == b.read_bytes()


def _files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not skipped(p.name)}


def compare(base, check):
    """(changed, missing, new, on_purpose) relative paths of `check` against `base` (two folders): the first three
    over the compared files (`kept`), `on_purpose` the other files that differ, are missing or are new."""
    old, cur = _files(base), _files(check) if check.exists() else set()
    differ = {r for r in old & cur if not same_file(base / r, check / r)}

    def ours(paths):
        return sorted(r for r in paths if kept(Path(r).name))

    on_purpose = sorted(r for r in differ | (old ^ cur) if not kept(Path(r).name))
    return ours(differ), ours(old - cur), ours(cur - old), on_purpose


def regenerate(check=CHECK, songs=SONGS, run=subprocess.run):
    """Rebuilds the songs' arrangements and projects into `check` with the default package configuration."""
    env = {**os.environ, PACKAGES_DEFAULT_ENV: '1'}
    nums = [str(n) for n in songs]
    tools = ROOT / 'tools'
    run([sys.executable, str(tools / 'sjj_rs.py'), *nums, '--lang', LANG, '--out', str(check / 'rs'),
         '--no-check-audio', '--force'], check=True, cwd=ROOT, env=env)
    run([sys.executable, str(tools / 'make_projects.py'), *nums, '--lang', LANG, '--data', str(check)],
        check=True, cwd=ROOT, env=env)


def report(changed, missing, new, on_purpose=(), out=print):
    """Prints the four lists; returns the exit code (1 on a changed or missing compared file)."""
    for label, items in (('changed', changed), ('missing', missing), ('new', new),
                         ('changed on purpose (not compared)', on_purpose)):
        out(f'{label}: {len(items)}')
        for r in items:
            out(f'  {r}')
    bad = bool(changed or missing)
    out('REGRESSION' if bad else 'OK: the compared baseline files are unchanged')
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--compare', action='store_true', help='skip the regeneration, compare only')
    a = ap.parse_args(argv)
    base = BASELINE / 'rs' / LANG
    if not base.exists():
        print(f'no baseline at {base}')
        return 2
    if not a.compare:
        regenerate()
    return report(*compare(base, CHECK / 'rs' / LANG))


if __name__ == '__main__':
    sys.exit(main())
