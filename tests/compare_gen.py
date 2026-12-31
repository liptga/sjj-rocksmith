"""Compare two folders of NNN_paragraph_notes.json files (e.g. the old jwpub text vs the EPUB text).

    python tests/compare_gen.py <dir_a> <dir_b>

Per differing song it prints WHICH fields differ (line count, paragraph id, q0/q1, notes, text fields ...) and,
for text fields, only the lengths and a short hash - never the lyric text itself (copyrighted).
Last line: `compared N songs: M identical, K different`. Exit code 0 when identical, 1 otherwise.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

NAME = re.compile(r'^(\d{3})_paragraph_notes\.json$')


def _short(v):
    """A printable stand-in for a value: strings become length + hash, containers their length."""
    if isinstance(v, str):
        return f'text(len={len(v)}, sha={hashlib.sha256(v.encode("utf-8")).hexdigest()[:8]})'
    if isinstance(v, (list, dict)):
        return f'{type(v).__name__}(len={len(v)})'
    return repr(v)


def diff_song(a, b):
    """The list of difference descriptions between two paragraph-notes dicts (empty = identical)."""
    out = []
    for k in sorted((set(a) | set(b)) - {'lines'}):
        if a.get(k) != b.get(k):
            out.append(f'{k}: {_short(a.get(k))} -> {_short(b.get(k))}')
    la, lb = a.get('lines') or [], b.get('lines') or []
    if len(la) != len(lb):
        out.append(f'line count: {len(la)} -> {len(lb)}')
    for i, (x, y) in enumerate(zip(la, lb)):
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                out.append(f'line {i} field {k}: {_short(x.get(k))} -> {_short(y.get(k))}')
    return out


def songs_in(d):
    return {int(m.group(1)): p for p in Path(d).iterdir() if (m := NAME.match(p.name))}


def compare(dir_a, dir_b, log=print):
    """Compare the two folders, log the differences and return (compared, identical, different)."""
    sa, sb = songs_in(dir_a), songs_in(dir_b)
    identical = different = 0
    for n in sorted(set(sa) | set(sb)):
        if n not in sa or n not in sb:
            log(f'song {n}: only in the {"first" if n in sa else "second"} folder')
            different += 1
            continue
        d = diff_song(json.loads(sa[n].read_text(encoding='utf-8')), json.loads(sb[n].read_text(encoding='utf-8')))
        if d:
            different += 1
            log(f'song {n}:')
            for line in d:
                log('  ' + line)
        else:
            identical += 1
    return identical + different, identical, different


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dir_a')
    ap.add_argument('dir_b')
    args = ap.parse_args(argv)
    total, same, diff = compare(args.dir_a, args.dir_b)
    print(f'compared {total} songs: {same} identical, {diff} different')
    return 0 if diff == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
