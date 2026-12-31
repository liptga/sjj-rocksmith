"""Independent checks of the extracted MusicXML files against musical invariants and the PDF.

1. barring: every measure is a full bar, except a pickup, the last bar, or two partial bars
   that together make one full bar (the book splits bars at line ends).
2. both staves have the same length in every measure.
3. chord symbols vs left hand: the bass note (slash note or root) should usually be the
   lowest left-hand note sounding at that moment.
4. counts: chord symbols and lyric syllables in the file vs. in the PDF.
"""
import json
import sys
from collections import Counter
from fractions import Fraction as Fr
from pathlib import Path

import pymupdf
from music21 import converter, harmony, meter, note, chord, stream

sys.path.insert(0, str(Path(__file__).parent))
import sjj_extract as X


def frac(x):
    return Fr(x).limit_denominator(96)


def _measure_lengths_and_bars(parts):
    lens = []
    for p in parts:
        ms = list(p.getElementsByClass(stream.Measure))
        lens.append([frac(m.duration.quarterLength) for m in ms])
    ts_list = []
    ts = None
    for m in parts[0].getElementsByClass(stream.Measure):
        t = m.getElementsByClass(meter.TimeSignature)
        if t:
            ts = frac(t[0].barDuration.quarterLength)
        ts_list.append(ts)
    return lens, ts_list


def _bar_issue(lens, ts_list, i, n):
    """(issue or None, bars consumed) for bar i (not the first one, which may be a pickup)."""
    if lens[i] == ts_list[i] or i == n - 1:
        return None, 1
    if lens[i] + lens[i + 1] == ts_list[i]:
        return None, 2
    if lens[i] > ts_list[i]:
        return f'm{i + 1}: too long {lens[i]} > {ts_list[i]}', 1
    # short bar right before a repeat/volta/section change is tolerated but listed
    return f'm{i + 1}: short {lens[i]} < {ts_list[i]}', 1


def _barring_issues(lens, ts_list):
    issues = []
    n = len(lens[0])
    for i, (a, b) in enumerate(zip(lens[0], lens[-1])):         # the two staves (one staff: nothing to compare)
        if a != b:
            issues.append(f'm{i + 1}: staves differ {a} vs {b}')
    i = 1                                                       # the first bar may be a pickup
    while i < n:
        issue, step = _bar_issue(lens[0], ts_list, i, n)
        if issue:
            issues.append(issue)
        i += step
    return issues


def _chord_bass_agreement(parts):
    lh = parts[1].flatten()
    lh_notes = [(frac(n.offset), frac(n.offset + n.quarterLength), min(p.midi for p in n.pitches))
                for n in lh.notes if not isinstance(n, harmony.ChordSymbol)]
    agree = tot = 0
    bad = []
    for cs in parts[0].flatten().getElementsByClass(harmony.ChordSymbol):
        t = frac(cs.offset)
        bassp = cs.bass() or cs.root()
        if bassp is None:
            continue
        starting = [mi for s, e, mi in lh_notes if s == t]
        sounding = [mi for s, e, mi in lh_notes if s <= t < e]
        cand = starting or sounding
        if not cand:
            continue
        tot += 1
        if min(cand) % 12 == bassp.pitchClass:
            agree += 1
        else:
            bad.append((float(t), cs.figure))
    return agree, tot, bad


def _count_file_lyrics(part):
    lyr = tokens = 0
    for n_ in part.flatten().notes:
        lyr += len([l for l in n_.lyrics if l.text])
        tokens += sum(len(l.text.split()) for l in n_.lyrics if l.text)     # an elided "s ne" is two printed words
    return lyr, tokens


def _count_pdf_page(page, systems):
    pdf_ch = pdf_ly = 0
    for s in systems:
        st0, st1 = s.st
        pdf_ch += len([w for w in page.chords if X.in_sys(s, w.y) and w.y < st0.top])
        pdf_ly += len([w for w in page.lyrics if X.in_sys(s, w.y) and st0.bottom < w.y < st1.top
                       and w.text not in ('-', '–') and any(ch.isalnum() for ch in w.text)])      # "–," is the rest of "ten –,"
    return pdf_ch, pdf_ly


def check_file(fn, pdf_pages, doc, cache):
    sc = converter.parse(str(fn))
    parts = list(sc.parts)
    res = {'file': fn.name}
    lens, ts_list = _measure_lengths_and_bars(parts)
    res['barring_issues'] = _barring_issues(lens, ts_list)
    # chord symbol vs left-hand bass
    agree, tot, bad = _chord_bass_agreement(parts)
    res['chord_bass_agree'] = (agree, tot)
    res['chord_bass_mismatch'] = bad[:12]
    # counts
    n_harm = len(list(parts[0].flatten().getElementsByClass(harmony.ChordSymbol)))
    lyr, tokens = _count_file_lyrics(parts[0])
    pdf_ch = pdf_ly = 0
    for pno in pdf_pages:
        P = cache.setdefault(pno, X.Page(doc[pno], pno + 1))
        ch, ly = _count_pdf_page(P, X.find_systems(P, 0))
        pdf_ch += ch
        pdf_ly += ly
    res['chords'] = (n_harm, pdf_ch)
    res['lyrics'] = (lyr, pdf_ly)
    res['lyric_tokens'] = tokens
    return res


def main():
    pdf, d = sys.argv[1], Path(sys.argv[2])
    rep = {r['number']: r for r in json.loads((d / 'report.json').read_text(encoding='utf-8'))}
    doc = pymupdf.open(pdf)
    X.set_german_note_names(X.has_german_note_names(doc))
    cache = {}
    out = []
    for num in sorted(rep):
        r = rep[num]
        if 'file' not in r:
            continue
        res = check_file(d / r['file'], [p - 1 for p in r['pages']], doc, cache)
        res['number'] = num
        res['doubtful'] = r['doubtful_measures']
        out.append(res)
        a, t = res['chord_bass_agree']
        flag = '' if not res['barring_issues'] and (t == 0 or a / t > 0.8) else '  <--'
        print(f"{num:3d} bars:{len(res['barring_issues'])} chord-bass {a}/{t} "
              f"harm {res['chords'][0]}/{res['chords'][1]} lyr {res['lyrics'][0]}/{res['lyrics'][1]} "
              f"doubt {r['doubtful_measures']}{flag}")
    (d / 'validation.json').write_text(json.dumps(out, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
