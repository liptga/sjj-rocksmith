"""Measure the three inner-voice rhythm arrangements (rhythm_voices_simple, rhythm_voices, rhythm_voices_bass) on the
songs of a MusicXML folder (a developer tool, not shipped with the program): the four-part songs (their printed voices)
and the lead sheets (152-164, read from the sibling folder musicxml_lead_<lang>; the voices generated from the melody
and the chords, arrange.hymn_voice_lines), each
group reported separately (`--four-part-only` leaves the lead sheets out).

For every variant it prints: songs, events, templates, the highest fret, the share of the played events per fret
position (by the highest fret of the event's shape: 0-4, 5-8, 9-12, above 12), the notes dropped because no shape
holds them (`dropped_notes`) and, for rhythm_voices_bass, the three-note events and how many of them got their bass
moved up an octave (`bass_moved`) or lost it (`bass_dropped`); then the worst five songs of each count. It warns when
more than 5 % of the three-note events lose their bass or more than 5 % of a variant's events need frets above 12
(per group).

    python tools/inner_voices_eval.py                        # musicxml_H of the current generated directory
    python tools/inner_voices_eval.py data/V1.1.0/musicxml_H
    python tools/inner_voices_eval.py data/V1.1.0/musicxml_H --four-part-only
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import arrange as AR  # noqa: E402
from sjjrs import config  # noqa: E402
from sjjrs.score import SongScore  # noqa: E402

VARIANTS = (('rhythm_voices_simple', AR.build_rhythm_voices_simple), ('rhythm_voices', AR.build_rhythm_voices),
            ('rhythm_voices_bass', AR.build_rhythm_voices_bass))
POSITIONS = (('0-4', 0, 4), ('5-8', 5, 8), ('9-12', 9, 12), ('>12', 13, None))
COUNTS = ('events', 'templates', 'highest_fret', 'dropped_notes')
BASS_COUNTS = ('bass_moved', 'bass_dropped')
LIMIT = 0.05                                             # the share above which the plan asks for a change


def position(fret):
    """The fret-position label of a shape whose highest fret is `fret`."""
    return next(name for name, lo, hi in POSITIONS if fret >= lo and (hi is None or fret <= hi))


def event_frets(part):
    """The highest fret of every played event of a voice part: its strums (two-note shapes) and its single notes."""
    return [max(part.templates[st.chord].frets) for st in part.strums] + [n.fret for n in part.notes]


def part_stats(part):
    """The counts of one built voice part (see the module docstring); `positions` counts the played events."""
    stats = {k: part.info[k] for k in COUNTS}
    stats['positions'] = Counter(position(f) for f in event_frets(part))
    for k in BASS_COUNTS:
        if k in part.info:
            stats[k] = part.info[k]
    return stats


def three_note_events(song, max_fret=12):
    """The number of events of rhythm_voices_bass where the alto, tenor and bass sound three distinct pitches (before
    any bass is moved or dropped): the base of the bass_dropped share. The voices are the ones the variant plays:
    printed on a four-part song, generated on a lead sheet (arrange._voice_lines)."""
    lines, _generated = AR._voice_lines(song)
    if not lines:
        return 0
    events, _moved, dropped = AR.bass_voice_events(lines, max_fret)
    return sum(len(p) == 3 for _s, _e, p in events) + dropped


def song_stats(song, max_fret=12):
    """{variant key: part_stats} of one song; rhythm_voices_bass also gets `three_note`."""
    out = {key: part_stats(build(song, max_fret)) for key, build in VARIANTS}
    out['rhythm_voices_bass']['three_note'] = three_note_events(song, max_fret)
    return out


def _pct(a, b):
    return 100.0 * a / b if b else 0.0


def totals(rows, key):
    """The summed counts of variant `key` over rows [(song number, song_stats)]."""
    stats = [s[key] for _n, s in rows]
    out = {k: sum(s.get(k, 0) for s in stats) for k in COUNTS + BASS_COUNTS + ('three_note',)}
    out['highest_fret'] = max((s['highest_fret'] for s in stats), default=0)
    out['positions'] = sum((s['positions'] for s in stats), Counter())
    out['songs'] = len(stats)
    return out


def worst(rows, key, count, k=5):
    """The `k` songs with the highest `count` of variant `key` (non-zero only): [(song number, value)]."""
    ranked = sorted(((s[key].get(count, 0), n) for n, s in rows), key=lambda x: (-x[0], x[1]))
    return [(n, v) for v, n in ranked[:k] if v]


def warnings(rows):
    """The plan's stop conditions that hold: more than LIMIT of the three-note events of rhythm_voices_bass lose
    their bass, or a variant plays more than LIMIT of its events above fret 12."""
    out = []
    t = totals(rows, 'rhythm_voices_bass')
    if t['three_note'] and t['bass_dropped'] / t['three_note'] > LIMIT:
        out.append(f"rhythm_voices_bass drops the bass in {_pct(t['bass_dropped'], t['three_note']):.1f} % "
                   f"of its {t['three_note']} three-note events")
    for key, _build in VARIANTS:
        t = totals(rows, key)
        played = sum(t['positions'].values())
        if played and t['positions']['>12'] / played > LIMIT:
            out.append(f"{key} plays {_pct(t['positions']['>12'], played):.1f} % of its events above fret 12")
    return out


def report(rows):
    """The printed summary of rows [(song number, song_stats)]."""
    lines = []
    for key, _build in VARIANTS:
        t = totals(rows, key)
        played = sum(t['positions'].values())
        shares = '  '.join(f"{name} {_pct(t['positions'][name], played):.1f} %" for name, _lo, _hi in POSITIONS)
        lines.append(f"{key}: songs {t['songs']}, events {t['events']}, templates {t['templates']}, "
                     f"highest fret {t['highest_fret']}, dropped_notes {t['dropped_notes']}")
        lines.append(f'  positions: {shares}')
        counts = ('events', 'templates', 'highest_fret', 'dropped_notes')
        if key == 'rhythm_voices_bass':
            lines.append(f"  three-note events {t['three_note']}, bass_moved {t['bass_moved']} "
                         f"({_pct(t['bass_moved'], t['three_note']):.1f} %), bass_dropped {t['bass_dropped']} "
                         f"({_pct(t['bass_dropped'], t['three_note']):.1f} %)")
            counts += BASS_COUNTS
        for c in counts:
            lines.append(f'  worst {c}: ' + (', '.join(f'{n} ({v})' for n, v in worst(rows, key, c)) or '-'))
    lines += [f'WARNING: {w}' for w in warnings(rows)]
    return '\n'.join(lines)


def group_report(groups):
    """The printed summary of groups [(title, rows)]: a header line per group, then its report."""
    return '\n'.join(f'== {title} ({len(rows)} songs)\n{report(rows)}' for title, rows in groups)


def split(songs, max_fret=12):
    """The groups [(title, rows)] of group_report: the four-part songs and the lead sheets of `songs` (a group without
    songs is left out, except the four-part one)."""
    four = [(s.number, song_stats(s, max_fret)) for s in songs if not s.is_lead_sheet]
    lead = [(s.number, song_stats(s, max_fret)) for s in songs if s.is_lead_sheet]
    return [('four-part songs', four)] + ([('lead sheets', lead)] if lead else [])


def load_songs(folder, lead_sheets=True):
    """The songs (SongScore) of a MusicXML folder `musicxml_<lang>` and, with `lead_sheets`, of its sibling
    `musicxml_lead_<lang>` (where leadsheet.py writes songs 152-164, as score.locate_song reads them); a lead sheet
    inside the folder itself counts too. The report.json / report_lead.json of each folder gives the song data where
    it exists."""
    folder = Path(folder)
    sources = [(folder, 'report.json')]
    if lead_sheets and folder.name.startswith('musicxml_'):
        sources.append((folder.with_name(folder.name.replace('musicxml_', 'musicxml_lead_', 1)), 'report_lead.json'))
    songs = []
    for src, report_name in sources:
        report_file = src / report_name
        reports = ({r['number']: r for r in json.loads(report_file.read_text(encoding='utf-8'))}
                   if report_file.exists() else {})
        for path in sorted(src.glob('[0-9][0-9][0-9]_*.musicxml')):
            song = SongScore(path, reports.get(int(path.name[:3])))
            if lead_sheets or not song.is_lead_sheet:
                songs.append(song)
    return songs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder', nargs='?', help='MusicXML folder (default: musicxml_H of the generated directory)')
    ap.add_argument('--config', help='settings file (default sjj_config.json)')
    ap.add_argument('--max-fret', type=int, default=12)
    ap.add_argument('--four-part-only', action='store_true', help='leave the lead sheets out')
    a = ap.parse_args(argv)
    folder = Path(a.folder) if a.folder else config.gen_dir(config.load(a.config)) / 'musicxml_H'
    print(group_report(split(load_songs(folder, not a.four_part_only), a.max_fret)))


if __name__ == '__main__':
    main()
