"""Compare the extracted scores of two editions of the songbook (e.g. English and Hungarian).

Both editions contain the same music, so any difference in pitches, durations, ties, voices or measure
structure points to an extraction error in one of them. Every measure of both staves is compared as a
list of (onset, pitches, duration, tie, voice) events; differences are reported per song and measure.

    python tools/compare_editions.py data/musicxml_E data/musicxml_H [-o differences.json]
"""
import argparse
import json
import sys
from fractions import Fraction as Fr
from pathlib import Path

from music21 import chord, converter, note, stream


def frac(x):
    return Fr(x).limit_denominator(96)


def _pitches(el):
    if isinstance(el, note.Rest):
        midis = []
    elif isinstance(el, chord.Chord):
        midis = [p.midi for p in el.pitches]
    else:
        midis = [el.pitch.midi]
    return tuple(sorted(midis))


def measure_events(m, with_voice=False):
    """Events of one measure as sorted tuples; rests are kept (they carry the rhythm)."""
    evs = []
    voices = list(m.getElementsByClass(stream.Voice)) or [m]
    for vi, v in enumerate(voices, 1):
        for el in v.getElementsByClass((note.Note, chord.Chord, note.Rest)):
            pitches = _pitches(el)
            tie = el.tie.type if el.tie else ''
            # hidden rests only pad a voice and are not part of the printed score
            if isinstance(el, note.Rest) and el.style.hideObjectOnPrint:
                continue
            evs.append((frac(el.offset), pitches, frac(el.quarterLength), tie, vi if with_voice else 0))
    return sorted(evs)


def load(fn):
    sc = converter.parse(str(fn))
    return [list(p.getElementsByClass(stream.Measure)) for p in sc.parts]


def _compare_measure(si, i, ma, mb):
    """Differences of one measure pair as a list of (staff, measure number, kind, detail)."""
    diffs = []
    if frac(ma.duration.quarterLength) != frac(mb.duration.quarterLength):
        diffs.append((si, i, 'length', f'{ma.duration.quarterLength} vs {mb.duration.quarterLength}'))
    ea, eb = measure_events(ma), measure_events(mb)
    if ea != eb:
        only_a = [e for e in ea if e not in eb]
        only_b = [e for e in eb if e not in ea]
        diffs.append((si, i, 'notes', {'a': [(str(e[0]), e[1], str(e[2]), e[3]) for e in only_a][:6],
                                       'b': [(str(e[0]), e[1], str(e[2]), e[3]) for e in only_b][:6]}))
    elif measure_events(ma, True) != measure_events(mb, True):
        diffs.append((si, i, 'voices', 'same notes, different voice assignment'))
    return diffs


def compare_song(fa, fb):
    """Returns a list of (staff, measure number, kind, detail) differences."""
    A, B = load(fa), load(fb)
    diffs = []
    if len(A) != len(B):
        return [(0, 0, 'parts', f'{len(A)} vs {len(B)} parts')]
    for si, (pa, pb) in enumerate(zip(A, B)):
        if len(pa) != len(pb):
            diffs.append((si, 0, 'measures', f'{len(pa)} vs {len(pb)} measures'))
        for i, (ma, mb) in enumerate(zip(pa, pb), 1):
            diffs.extend(_compare_measure(si, i, ma, mb))
    return diffs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir_a')
    ap.add_argument('dir_b')
    ap.add_argument('-o', '--out', help='write all differences to this JSON file')
    a = ap.parse_args()
    fa = {p.name[:3]: p for p in Path(a.dir_a).glob('*.musicxml')}
    fb = {p.name[:3]: p for p in Path(a.dir_b).glob('*.musicxml')}
    report, nbars, nbad = {}, 0, 0
    for k in sorted(set(fa) & set(fb)):
        d = compare_song(fa[k], fb[k])
        nbars += sum(len(p) for p in load(fa[k])[:1])
        nbad += len({(x[0], x[1]) for x in d})
        if d:
            report[k] = d
        print(f'{k} {"ok" if not d else str(len(d)) + " differences"}', flush=True)
    print(f'\n{len(report)} of {len(set(fa) & set(fb))} songs differ, {nbad} measure-staves differ '
          f'(of about {2 * nbars} measure-staves)')
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding='utf-8')


if __name__ == '__main__':
    sys.exit(main())
