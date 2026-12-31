"""Regenerates tests/fixtures/variant_availability_<lang>.json from a generation.

The fixture is {song number: [variant keys]}: the `parts` keys of every song report
(`<gen>/rs/<lang>/NNN/NNN_report.json`, the arrangements the song really got), in registry order
(`sjjrs.variants.VARIANTS`). It is regenerated, never edited by hand. When: after a change that makes a variant
available on other songs (an `available=` of the registry) or adds a variant, once the H edition has been generated
up to the arrangements (`python tools/make_all.py --lang H --from-step align --to-step align`, with the built-in
default packages: only variants some package lists are built). Then:

    python tools/variant_availability.py [--lang H] [--gen DIR] [--out FILE]   # write the fixture
    python tools/variant_availability.py --check                               # compare with the committed one

`--check` prints per variant the songs added / removed and exits 1 on a difference. A song folder without a report
and a registry variant that no song has (it may not have been built) are reported on stderr.
"""
import argparse
import json
import sys
from pathlib import Path

from sjjrs import config
from sjjrs.variants import VARIANTS

FIXTURES = Path(__file__).resolve().parent.parent / 'tests' / 'fixtures'


def fixture_path(lang):
    return FIXTURES / f'variant_availability_{lang}.json'


def collect(gen, lang):
    """-> ({song number: [variant keys in registry order]}, [song numbers without a report])."""
    root = Path(gen) / 'rs' / lang
    order = {k: i for i, k in enumerate(VARIANTS)}
    avail, missing = {}, []
    folders = []
    if root.is_dir():
        folders = sorted((d for d in root.iterdir() if d.is_dir() and d.name.isdigit()), key=lambda d: int(d.name))
    for d in folders:
        n = int(d.name)
        rep = d / f'{n:03d}_report.json'
        if not rep.exists():
            missing.append(n)
            continue
        parts = json.loads(rep.read_text(encoding='utf-8')).get('parts') or {}
        avail[n] = sorted(parts, key=lambda k: (order.get(k, len(order)), k))
    return avail, missing


def render(avail):
    """The fixture text: one line per song, as the committed file has it."""
    rows = [f'  "{n}": {json.dumps(keys)}' for n, keys in sorted(avail.items())]
    return '{\n' + ',\n'.join(rows) + '\n}\n'


def unused_variants(avail):
    used = {k for keys in avail.values() for k in keys}
    return [k for k in VARIANTS if k not in used]


def differences(new, old):
    """-> {variant: (songs added, songs removed)} of the new availability against the old one (song keys as int)."""
    order = list(VARIANTS)
    keys = {k for v in (*new.values(), *old.values()) for k in v}
    out = {}
    for k in sorted(keys, key=lambda k: order.index(k) if k in order else len(order)):
        added = sorted(n for n, v in new.items() if k in v and k not in old.get(n, ()))
        removed = sorted(n for n, v in old.items() if k in v and k not in new.get(n, ()))
        if added or removed:
            out[k] = (added, removed)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--lang', default='H')
    ap.add_argument('--gen', help="generated directory (default: the version's, data/V<version>)")
    ap.add_argument('--out', help='fixture file (default tests/fixtures/variant_availability_<lang>.json)')
    ap.add_argument('--check', action='store_true', help='compare with the committed fixture, exit 1 on a difference')
    a = ap.parse_args(argv)
    gen = Path(a.gen) if a.gen else config.gen_dir(config.load())
    avail, missing = collect(gen, a.lang)
    if missing:
        print(f'WARNING: no report for songs {missing}', file=sys.stderr)
    if not avail:
        print(f'no song reports under {gen / "rs" / a.lang}', file=sys.stderr)
        return 1
    unused = unused_variants(avail)
    if unused:
        print(f'WARNING: no song has the variants {unused} (not built?)', file=sys.stderr)
    target = Path(a.out) if a.out else fixture_path(a.lang)
    if a.check:
        old = {int(n): v for n, v in json.loads(target.read_text(encoding='utf-8')).items()}
        diff = differences(avail, old)
        for k, (added, removed) in diff.items():
            print(f'{k}: +{len(added)} {added}  -{len(removed)} {removed}')
        print('the fixture is up to date' if not diff else f'{len(diff)} variants differ')
        return 1 if diff else 0
    target.write_text(render(avail), encoding='utf-8', newline='\n')
    print(f'{target}: {len(avail)} songs')
    return 0


if __name__ == '__main__':
    sys.exit(main())
