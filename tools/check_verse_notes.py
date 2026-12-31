"""Check that the verses of a song sit on the same notes.

All verses of a hymn are sung to the same melody, so a syllable of verse 2 normally stands on the same
note as the syllable of verse 1 at that place (a verse with a different syllable count can legitimately
join or split a note: a slur). A syllable that lands on a note of ANOTHER VOICE (accompaniment) or on a
note that carries no syllable in the other verses is the typical sign of a wrong lyric placement
(`sjj_extract.py`, lyric DP): the song 2 "gyunk;" of verse 2, printed under the same note as verse 1's
"tes,", was put on a lower-voice note half a quarter later.

For every measure where at least two verses have lyrics, the notes (onset inside the measure, voice,
pitch) that carry a syllable of one verse but not of another are listed, and each such note is classed:
  other-voice  - the note is not in voice 1, while the other verse's note at that place is
  other-onset  - the other verse has a syllable within `NEAR` quarters, but on a different onset
  extra        - the other verse has no syllable anywhere near (a split / slur or a missing syllable)
A finding in a measure where both verses have the SAME NUMBER of syllables is marked `same-count`: a
slur or split changes the count, so a verse that merely moved a syllable to another note (the song 2 case)
is the likelier real error. `--same-count` lists only those.

    python tools/check_verse_notes.py data/musicxml_H               # all songs, summary + details
    python tools/check_verse_notes.py data/musicxml_H -s 2 73       # some songs
    python tools/check_verse_notes.py data/musicxml_H --kinds other-voice other-onset
"""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HYPHEN = re.compile(r'\w-\w')   # a token with a hyphen INSIDE: two syllables printed tight, placed on one note
NEAR = 1.0        # quarters
STEP = 'CDEFGAB'


def midi(pitch):
    if pitch is None:
        return None
    alter = pitch.find('alter')
    return 12 * (int(pitch.find('octave').text) + 1) + [0, 2, 4, 5, 7, 9, 11][STEP.index(pitch.find('step').text)] \
        + (int(float(alter.text)) if alter is not None else 0)


def _note_lyrics(el):
    """{verse number: text} of the lyrics of a note element."""
    lyrics = {}
    for ly in el.findall('lyric'):
        txt = ly.find('text')
        if txt is not None and ly.get('number', '1').isdigit():
            lyrics[int(ly.get('number', '1'))] = txt.text
    return lyrics


def _pitched_note(el, start, divisions):
    """(onset in quarters, voice, midi, {verse: text}) of a pitched note element."""
    voice = el.find('voice')
    return (start / divisions, int(voice.text) if voice is not None else 1,
            midi(el.find('pitch')), _note_lyrics(el))


def _note_start(el, t, last_start):
    """(start, t, last_start) after a note element: a chord note starts with the previous note."""
    if el.find('chord') is not None:
        return last_start, t, last_start
    dur = int(el.find('duration').text) if el.find('duration') is not None else 0
    return t, t + dur, t


def measure_notes(measure, divisions):
    """[(onset in quarters, voice, midi, {verse: text})] of the pitched notes of a measure."""
    t, last_start, out = 0, 0, []
    for el in measure:
        if el.tag == 'note':
            start, t, last_start = _note_start(el, t, last_start)
            if el.find('rest') is None:
                out.append(_pitched_note(el, start, divisions))
        elif el.tag == 'backup':
            t -= int(el.find('duration').text)
            last_start = t
        elif el.tag == 'forward':
            t += int(el.find('duration').text)
    return out


def _add_lines(lines, system, measure_no, notes):
    """Add the lyrics of a measure's notes, in time order, to the per-(system, verse) line lists."""
    for on, vo, _, lyr in sorted(notes, key=lambda n: (n[0], n[1])):
        for v, txt in lyr.items():
            lines.setdefault((system, v), []).append((measure_no, on, vo, txt))


def _kind(on, vo, others):
    """(kind, near) of a syllable at `on` in voice `vo` that has no counterpart in the `others` of another verse."""
    same_onset = [x for x in others if abs(x[0] - on) < 1e-6]
    near = [x for x in others if abs(x[0] - on) <= NEAR]
    if same_onset:
        return 'other-voice', near
    if near:
        return ('other-voice' if vo != 1 and any(x[1] == 1 for x in near) else 'other-onset'), near
    return 'extra', near


def _verse_pair_findings(measure_no, system, v, w, by_verse):
    """Findings of the syllables of verse `v` that verse `w` does not have on the same note."""
    others = by_verse[w]
    out = []
    for on, vo, p, txt in by_verse[v]:
        if any(abs(o - on) < 1e-6 and ov == vo for o, ov, _, _ in others):
            continue
        kind, near = _kind(on, vo, others)
        out.append({'measure': measure_no, 'system': system, 'verse': v, 'ref_verse': w, 'onset': on,
                    'voice': vo, 'pitch': p, 'text': txt, 'kind': kind,
                    'same_count': len(others) == len(by_verse[v]),
                    'hyphen': any(HYPHEN.search(t) for t in [txt] + [x[3] for x in near]),
                    'near': [(x[0], x[1], x[3]) for x in near]})
    return out


def _measure_findings(measure_no, system, notes):
    """Findings of one measure whose notes carry the lyrics of at least two verses."""
    verses = sorted({v for n in notes for v in n[3]})
    if len(verses) < 2:
        return []
    by_verse = {v: [(on, vo, p, n[3][v]) for n in notes for (on, vo, p) in [n[:3]] if v in n[3]]
                for v in verses}
    return [f for v in verses for w in verses if w != v
            for f in _verse_pair_findings(measure_no, system, v, w, by_verse)]


def check_song(path, lines=None):
    """List of findings: dicts with measure, system, verse, ref_verse, onset, voice, pitch, text, kind.
    If `lines` is a dict it is filled with {(system, verse): [(measure, onset, voice, text), ...]}: the
    lyrics of each printed system line, in order."""
    root = ET.parse(path).getroot()
    findings = []
    divisions = 1
    system = 0
    for part in root.findall('part'):
        for m in part.findall('measure'):
            d = m.find('attributes/divisions')
            if d is not None:
                divisions = int(d.text)
            pr = m.find('print')
            if pr is not None and pr.get('new-system') == 'yes':
                system += 1
            notes = measure_notes(m, divisions)
            if lines is not None:
                _add_lines(lines, system, m.get('number'), notes)
            findings += _measure_findings(m.get('number'), system, notes)
    return findings


def _load_pages(xml_dir):
    """{file name: PDF pages} from the report.json next to the MusicXML files (empty when there is none)."""
    rp = Path(xml_dir) / 'report.json'
    if not rp.exists():
        return {}
    import json
    return {r['file']: r['pages'] for r in json.loads(rp.read_text(encoding='utf-8'))}


def _print_group(system, measure, xs, lines):
    """Print the questioned syllables of one printed line / measure with the verses' context."""
    flagged = {(x['verse'], x['measure'], x['onset'], x['voice']) for x in xs}
    print(f'  printed line #{system}, measure {measure}  ([..] = the questioned syllable):')
    for v in sorted({x['verse'] for x in xs} | {x['ref_verse'] for x in xs}):
        words = [f'[{txt}]' if (v, m_no, on, vo) in flagged else txt
                 for (m_no, on, vo, txt) in lines[(system, v)]]
        print(f'    verse {v}: ' + ' '.join(words))
    for x in xs:
        near = ', '.join(f'"{t}" ({o:g}q' + ('' if vo == 1 else f', voice {vo}') + ')'
                         for o, vo, t in x['near']) or '-'
        print(f"      -> verse {x['verse']} \"{x['text']}\" stands on the note at {x['onset']:g}q "
              f"(voice {x['voice']}, pitch {x['pitch']}); in verse {x['ref_verse']} the syllables "
              f"nearby are: {near}   [{x['kind']}]")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('xml_dir')
    ap.add_argument('-s', '--songs', nargs='*', type=int)
    ap.add_argument('--skip-hyphen', action='store_true',
                    help='leave out findings that involve a token with an inner hyphen ("szol-gal")')
    ap.add_argument('--same-count', action='store_true', help='only measures with equal syllable counts')
    ap.add_argument('--kinds', nargs='*', default=['other-voice', 'other-onset'],
                    help='default: the two kinds that contradict "stacked verses sit on the same note"; add extra')
    a = ap.parse_args()
    files = sorted(Path(a.xml_dir).glob('*.musicxml'))
    if a.songs:
        files = [f for f in files if int(re.match(r'\d+', f.name).group()) in a.songs]
    pages = _load_pages(a.xml_dir)
    total = {}
    for f in files:
        lines = {}
        found = [x for x in check_song(f, lines)
                 if x['kind'] in a.kinds and (x['same_count'] or not a.same_count)
                 and not (a.skip_hyphen and x['hyphen'])]
        if not found:
            continue
        print(f'\n=== {f.name}   (PDF page {", ".join(map(str, pages.get(f.name, ["?"])))})')
        groups = {}
        for x in found:
            groups.setdefault((x['system'], x['measure']), []).append(x)
            total[x['kind']] = total.get(x['kind'], 0) + 1
        for (system, measure), xs in groups.items():
            _print_group(system, measure, xs, lines)
    print('\nTOTAL', total or 'no findings')
    return 0


if __name__ == '__main__':
    sys.exit(main())
