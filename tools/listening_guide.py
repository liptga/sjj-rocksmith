"""A developer tool: where each musical detail of the ornament, ska, bossa and funk variants can be heard in a finished
generation.

    python tools/listening_guide.py [--gen data/V<version>] [--lang H] [--out FILE]     (default <gen>/listening-guide.md)

Reads <gen>/rs/<lang>/NNN/: the arrangement XMLs and NNN_report.json; writes a Markdown list with a few examples per
detail (song number, arrangement, arrangement preview, times). No titles or lyrics. Not shipped in the release.

Time base: an XML time is a recording time plus the report's `rocksmith_shift_s` (the silence in front of the
Rocksmith audio), while the arrangement previews are on the recording's own timeline (audio.check_part), so every time here
is XML time - shift.

How the places are found (the notes and chords of the XML's level):
  harmonics            notes with harmonic="1" (one block per expressive variant, and one for rhythm_arp_expr)
  ska skank            the first strum of rhythm_ska; offbeat / backbeat from the report's info['mode']
  lead_ska staccato    the start of a run of STACCATO_RUN or more notes / chords without sustain
  bossa bass           approach: a note that differs from bass_bossa's at its time, a half step from the next note,
                       which starts a bar; slide: a note with slideTo
  bossa approach chord chords of rhythm_bossa_expr with a sliding chordNote
  bossa colour tones   a chord (not sliding) whose name differs from rhythm_bossa's at the same time and ends in a
                       colour suffix; consecutive strums of one colour count once
  octave bass          ghost: mute="1"; approach: as the bossa one, against bass_octaves; fill: FILL_NOTES or more
                       consecutive sounded notes of one bar that bass_octaves does not have; slide: slideTo
  funk slap            hammer-on fills and third hammer-ons: a hammerOn note two / one semitones above the note before
                       it; line-end fills: FILL_NOTES or more notes and no dead note in the last beat before a phrase
                       (a printed line) starts
  slap / funk patterns plain: the first bar that plays; busy: the earliest of the bars with the most onsets, when it
                       has at least BUSY_MORE more than the plain one
"""
import argparse
import bisect
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from sjjrs import config
from sjjrs import variants as VR

SONGS_PER_DETAIL = 5
TIMES_PER_SONG = 3
CLEAR_GAP = 4.0                 # s: an ornament this far from the next one of its kind is easy to hear
STACCATO_RUN = 4
FILL_NOTES = 3
BUSY_MORE = 2
EPS = 0.002                     # the XML's times have three decimals
BASS_OPEN = (28, 33, 38, 43)
HARMONIC_PARTS = ('lead_expr', 'lead_low_expr', 'bass_high_expr', 'bass_melody_expr', 'bass_arp_high_expr',
                  'rhythm_arp_expr')
COLOURS = (('madd9', '9'), ('add9', '9'), ('maj7', 'maj7'), ('m7', 'm7'), ('6', '6'))

# (id, arrangement key, heading, the arrangement to compare with)
DETAILS = (
    *((f'harmonic_{k}', k, f'Natural harmonics: {k}', None) for k in HARMONIC_PARTS),
    ('ska_offbeat', 'rhythm_ska', 'Ska skank on the offbeats', None),
    ('ska_backbeat', 'rhythm_ska', 'Ska skank on the backbeat', None),
    ('staccato', 'lead_ska', 'Ska horn staccato', 'lead_harmony'),
    ('bossa_approach', 'bass_bossa_expr', 'Bossa bass: chromatic approach note', 'bass_bossa'),
    ('bossa_slide', 'bass_bossa_expr', 'Bossa bass: slide into the next note', 'bass_bossa'),
    ('approach_chord', 'rhythm_bossa_expr', 'Bossa approach chord sliding into the next chord', 'rhythm_bossa'),
    *((f'colour_{k}', 'rhythm_bossa_expr', f'Bossa colour tone: {k}', 'rhythm_bossa') for k in ('6', '9', 'maj7', 'm7')),
    ('oct_ghost', 'bass_octaves_expr', 'Octave bass: ghost octaves', 'bass_octaves'),
    ('oct_approach', 'bass_octaves_expr', 'Octave bass: chromatic approach', 'bass_octaves'),
    ('oct_fill', 'bass_octaves_expr', 'Octave bass: fill', 'bass_octaves'),
    ('oct_slide', 'bass_octaves_expr', 'Octave bass: slide', 'bass_octaves'),
    ('slap_plain', 'bass_slap_expr', 'Funk slap: the plain groove', 'bass_slap'),
    ('slap_busy', 'bass_slap_expr', 'Funk slap: the busy groove', 'bass_slap'),
    ('slap_fill', 'bass_slap_expr', 'Funk slap: fill at a line end', 'bass_slap'),
    ('slap_b7', 'bass_slap_expr', 'Funk slap: hammer-on fill from the flat seventh', 'bass_slap'),
    ('slap_third', 'bass_slap_expr', 'Funk slap: minor to major third hammer-on', 'bass_slap'),
    ('funk_plain', 'rhythm_funk', 'Funk rhythm: the plain pattern', None),
    ('funk_busy', 'rhythm_funk', 'Funk rhythm: the busy pattern', None),
)


class Arrangement:
    """One arrangement XML: `events` [(time, attributes, chord notes' attributes or None for a single note)] in time
    order, the bar start times and the phrase (printed line) start times."""

    def __init__(self, path):
        root = ET.parse(path).getroot()
        names = [t.get('chordName', '') for t in root.findall('chordTemplates/chordTemplate')]
        self.tuning = [int(v) for k, v in sorted(root.find('tuning').attrib.items())] if root.find('tuning') is not None \
            else [0] * 6
        level = root.find('levels/level')
        self.events = [(float(n.get('time')), n.attrib, None) for n in level.findall('notes/note')]
        for c in level.findall('chords/chord'):
            attrs = {**c.attrib, 'name': names[int(c.get('chordId'))] if names else ''}
            self.events.append((float(c.get('time')), attrs, [n.attrib for n in c.findall('chordNote')]))
        self.events.sort(key=lambda e: e[0])
        self.notes = [(t, a) for t, a, cn in self.events if cn is None]
        self.bars = [float(b.get('time')) for b in root.findall('ebeats/ebeat') if b.get('measure') != '-1']
        self.beats = [float(b.get('time')) for b in root.findall('ebeats/ebeat')]
        self.phrases = [float(p.get('time')) for p in root.findall('phraseIterations/phraseIteration')]

    def bar(self, t):
        return bisect.bisect_right(self.bars, t + EPS) - 1

    def starts_bar(self, t):
        i = self.bar(t)
        return i >= 0 and abs(self.bars[i] - t) <= EPS

    def pitch(self, a):
        """The pitch of a bass note."""
        s = int(a['string'])
        return BASS_OPEN[s] + self.tuning[s] + int(a['fret'])


def _on(a, name):
    return a.get(name, '0') == '1'


def _slides(a):
    return int(a.get('slideTo', -1)) >= 0


def _new_notes(arr, plain):
    """The indices of arr.notes that `plain` does not play at that time (same string and fret)."""
    have = {(round(t, 2), a['string'], a['fret']) for t, a in plain.notes}
    return {i for i, (t, a) in enumerate(arr.notes) if (round(t, 2), a['string'], a['fret']) not in have}


def _approaches(arr, plain):
    new = _new_notes(arr, plain)
    out = []
    for i, ((t, a), (u, b)) in enumerate(zip(arr.notes, arr.notes[1:])):
        if i in new and not _on(a, 'mute') and arr.starts_bar(u) and abs(arr.pitch(a) - arr.pitch(b)) == 1:
            out.append(t)
    return out


def _fills(arr, plain):
    """The first time of every run of FILL_NOTES or more new sounded notes within one bar."""
    new = _new_notes(arr, plain)
    out, run = [], []
    for i, (t, a) in enumerate(arr.notes + [(None, None)]):
        if i in new and not _on(a, 'mute') and (not run or arr.bar(run[0]) == arr.bar(t)):
            run.append(t)
            continue
        if len(run) >= FILL_NOTES:
            out.append(run[0])
        run = [t] if i in new and not _on(a, 'mute') else []
    return out


def _colours(arr, plain):
    """{kind: [time]} of the colour chords."""
    names = {round(t, 2): a['name'] for t, a, cn in plain.events if cn is not None}
    out, last = {}, None
    for t, a, cn in arr.events:
        if cn is None:
            continue
        name = a['name']
        kind = next((k for s, k in COLOURS if name.endswith(s)), None)
        was = names.get(round(t, 2))
        if kind and was is not None and was != name and not any(_slides(n) for n in cn):
            if name != last:
                out.setdefault(kind, []).append(t)
            last = name
        else:
            last = None
    return out


def _staccato(arr):
    out, run = [], []
    for t, a, cn in arr.events + [(None, None, None)]:
        short = t is not None and not any(float(n.get('sustain', 0)) > 0 for n in ([a] if cn is None else cn))
        if short:
            run.append(t)
            continue
        if len(run) >= STACCATO_RUN:
            out.append(run[0])
        run = []
    return out


def _patterns(arr):
    """([the plain bar's first onset], [the busy bar's first onset]); empty when there is none."""
    bars = {}
    for t, _, _ in arr.events:
        bars.setdefault(arr.bar(t), []).append(t)
    if not bars:
        return [], []
    plain = bars[min(bars)]
    busy = max((bars[k] for k in sorted(bars)), key=len)
    return [plain[0]], [busy[0]] if len(busy) >= len(plain) + BUSY_MORE else []


def _line_end_fills(arr):
    out = []
    for line_end in arr.phrases[1:]:
        i = bisect.bisect_left(arr.beats, line_end - EPS)
        if i == 0:
            continue
        window = [(t, a) for t, a in arr.notes if arr.beats[i - 1] - EPS <= t < line_end - EPS]
        if len(window) >= FILL_NOTES and not any(_on(a, 'mute') for _, a in window):
            out.append(window[0][0])
    return out


def _hammers(arr, interval):
    return [t for (_, a), (t, b) in zip(arr.notes, arr.notes[1:])
            if _on(b, 'hammerOn') and arr.pitch(b) - arr.pitch(a) == interval]


def _ska_places(load, report, places):
    if arr := load('rhythm_ska'):
        mode = report.get('parts', {}).get('rhythm_ska', {}).get('mode')
        places[f'ska_{mode}'] = [t for t, _, cn in arr.events if cn is not None][:1]
    if arr := load('lead_ska'):
        places['staccato'] = _staccato(arr)


def _bossa_places(load, _report, places):
    if arr := load('bass_bossa_expr'):
        places['bossa_slide'] = [t for t, a in arr.notes if _slides(a)]
        if plain := load('bass_bossa'):
            places['bossa_approach'] = [t for t in _approaches(arr, plain) if t not in places['bossa_slide']]
    if arr := load('rhythm_bossa_expr'):
        places['approach_chord'] = [t for t, _, cn in arr.events if cn is not None and any(map(_slides, cn))]
        if plain := load('rhythm_bossa'):
            places.update({f'colour_{k}': v for k, v in _colours(arr, plain).items()})


def _octave_places(load, _report, places):
    if arr := load('bass_octaves_expr'):
        places['oct_ghost'] = [t for t, a in arr.notes if _on(a, 'mute')]
        places['oct_slide'] = [t for t, a in arr.notes if _slides(a)]
        if plain := load('bass_octaves'):
            places['oct_approach'] = _approaches(arr, plain)
            places['oct_fill'] = _fills(arr, plain)


def _slap_funk_places(load, _report, places):
    if arr := load('bass_slap_expr'):
        places['slap_plain'], places['slap_busy'] = _patterns(arr)
        places['slap_fill'] = _line_end_fills(arr)
        places['slap_b7'] = _hammers(arr, 2)
        places['slap_third'] = _hammers(arr, 1)
    if arr := load('rhythm_funk'):
        places['funk_plain'], places['funk_busy'] = _patterns(arr)


def song_places(folder, n):
    """{detail id: [XML time]} of one song's folder, and the song's shift."""
    report = json.loads((folder / f'{n:03d}_report.json').read_text(encoding='utf-8'))
    loaded = {}

    def load(key):
        if key not in loaded:
            path = folder / f'{n:03d}_{key}.xml'
            loaded[key] = Arrangement(path) if path.exists() else None
        return loaded[key]

    places = {}
    for key in HARMONIC_PARTS:
        if arr := load(key):
            places[f'harmonic_{key}'] = [t for t, a, cn in arr.events
                                         if any(_on(x, 'harmonic') for x in ([a] if cn is None else cn))]
    for fill in (_ska_places, _bossa_places, _octave_places, _slap_funk_places):
        fill(load, report, places)
    return places, float(report.get('rocksmith_shift_s', 0.0))


def gap(times, t):
    """The distance of t from the nearest other time (infinite when it is alone)."""
    return min((abs(t - u) for u in times if u != t), default=float('inf'))


def pick_times(times):
    """Up to TIMES_PER_SONG of the most isolated times, in time order."""
    return sorted(sorted(times, key=lambda t: (-min(gap(times, t), CLEAR_GAP), t))[:TIMES_PER_SONG])


def pick_songs(found, used):
    """Up to SONGS_PER_DETAIL song numbers of `found` {n: times}: songs with a clear place first, then the ones used
    least by the other details, then those with few places."""
    def order(n):
        clear = any(gap(found[n], t) >= CLEAR_GAP for t in found[n])
        return not clear, used.get(n, 0), len(found[n]), n
    return sorted(found, key=order)[:SONGS_PER_DETAIL]


def clock(seconds):
    m, s = divmod(int(max(0.0, seconds)), 60)
    return f'{m}:{s:02d}'


def guide(gen, lang='H'):
    """The guide's Markdown text for the generation folder `gen`."""
    root = Path(gen) / 'rs' / lang
    songs = {int(d.name): song_places(d, int(d.name)) for d in sorted(root.glob('[0-9][0-9][0-9]'))
             if (d / f'{d.name}_report.json').exists()}
    out = [f'# Listening guide ({lang}, {len(songs)} songs)', '',
           'The files are arrangement previews (metronome + the part), relative to the generation folder; the times are in '
           'the arrangement preview. The GUI player and the tap debug page play an arrangement preview together with the recording, '
           'whose volume can be turned down.', '']
    used = {}
    for detail, key, heading, compare in DETAILS:
        found = {n: places[detail] for n, (places, _) in songs.items() if places.get(detail)}
        name = VR.VARIANTS[key].intro.get(lang, key)
        out += [f'## {heading}', '', f'`{key}`: {name}. Found in {len(found)} song(s).', '']
        if not found:
            out += ['No place found.', '']
            continue
        for n in sorted(pick_songs(found, used)):
            used[n] = used.get(n, 0) + 1
            shift = songs[n][1]
            times = ', '.join(clock(t - shift) for t in pick_times(found[n]))
            line = f'- song {n}: {times} - `rs/{lang}/{n:03d}/{n:03d}_check_{key}.mp3`'
            if compare:
                line += f' (compare `{n:03d}_check_{compare}.mp3`)'
            out.append(line)
        out.append('')
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--gen', help='the generation folder (default data/V<version>)')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--out', help='the Markdown file to write (default <gen>/listening-guide.md)')
    a = ap.parse_args(argv)
    gen = Path(a.gen) if a.gen else config.gen_dir(config.load())
    if not (gen / 'rs' / a.lang).is_dir():
        sys.exit(f'no generation in {gen / "rs" / a.lang}')
    out = Path(a.out) if a.out else gen / 'listening-guide.md'
    out.write_text(guide(gen, a.lang), encoding='utf-8')
    print(out)


if __name__ == '__main__':
    main()
