"""List measures where the lowest left-hand note is not even a chord tone of the chord symbol.

Such places are the most likely extraction errors (wrong pitch, missed accidental, wrong chord symbol).

    python tools/find_suspects.py data/musicxml_E [-o suspects.json]
"""
import argparse
import json
from fractions import Fraction as Fr
from pathlib import Path

from music21 import converter, harmony, stream


def frac(x):
    return Fr(x).limit_denominator(96)


def suspects(fn):
    sc = converter.parse(str(fn))
    right, left = sc.parts[0], sc.parts[1]
    lh = [(frac(n.offset), frac(n.offset + n.quarterLength), min(p.midi for p in n.pitches), n.measureNumber)
          for n in left.flatten().notes if not isinstance(n, harmony.ChordSymbol)]
    out = []
    for cs in right.flatten().getElementsByClass(harmony.ChordSymbol):
        t = frac(cs.offset)
        cand = [x for x in lh if x[0] <= t < x[1]]      # everything sounding, incl. sustained notes
        if not cand:
            continue
        low = min(x[2] for x in cand)
        tones = {p.pitchClass for p in cs.pitches} | {cs.root().pitchClass}
        if cs.bass():
            tones.add(cs.bass().pitchClass)
        if low % 12 not in tones:
            from music21 import pitch
            out.append({'measure': cand[0][3], 'chord': cs.figure, 'bass_midi': low,
                        'bass': pitch.Pitch(low).nameWithOctave,
                        'chord_tones': sorted(pitch.Pitch(c).name for c in tones)})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir')
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    res = {}
    for fn in sorted(Path(a.dir).glob('*.musicxml')):
        s = suspects(fn)
        if s:
            res[fn.name[:3]] = s
    n = sum(len(v) for v in res.values())
    print(f'{n} suspicious chord/bass pairs in {len(res)} songs')
    for k, v in res.items():
        print(k, [(x['measure'], x['chord'], x['bass']) for x in v][:8])
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
