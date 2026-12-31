"""Counts the techniques of the `_expr` arrangements and of the styles that carry techniques per song and prints the
example-song table.

Builds `lead_expr`, `lead_low_expr`, `bass_melody_expr`, `bass_expr`, `bass_high_expr`, `rhythm_bassline_expr`,
`bass_walk_expr`, `rhythm_walk_expr`, `rhythm_arp_expr`, `bass_bossa_expr` and `rhythm_bossa_expr` (`EXPR_VARIANTS`), and the styles of `STYLE_VARIANTS`
(`lead_tremolo`, `lead_fills`, `rhythm_chug`, `rhythm_harmonics`, `bass_slap`, `rhythm_funk`: tremolo, slurred fills, palm mutes,
harmonics, slap and pop, fret-hand-muted scratches) for every song of a MusicXML folder (default: `musicxml_H` of the version's
generated directory, plus its sibling `musicxml_lead_H` with the lead sheets; or `--xml DIR`; not the stem arpeggios
`bass_arp_expr` / `bass_arp_high_expr`: they need the recording's bass stem, which a MusicXML folder does not give), counts hammer-ons, pull-offs, slides and fall-offs per song as
rsxml writes them, and the palm mutes, harmonics, tremolo notes, slaps, pops and fret-hand mutes of the flags of `arrange.Note` /
`arrange.Strum` (`count_techniques`: a hammer-on / pull-off / slide pair only where its first note is the score
predecessor of the second on the same string at another fret; a fall-off only on a note fretted at 3 or higher and
never right before a slide into the next note - the phrase-start and sustain exceptions of rsxml are not modelled), and
prints a Markdown table: per variant and technique the number of songs and the (up to) five songs with the most of
it. Song numbers only - these are the example songs of the READMEs and of the arrangement descriptions.

Usage:
    python tools/technique_songs.py [--xml DIR] [--lang H] [--config FILE] [--top 5]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import config  # noqa: E402
from sjjrs import rsxml  # noqa: E402
from sjjrs import variants as VR  # noqa: E402

EXPR_VARIANTS = ('lead_expr', 'lead_low_expr', 'bass_melody_expr', 'bass_expr', 'bass_high_expr', 'rhythm_bassline_expr',
                 'bass_walk_expr', 'rhythm_walk_expr', 'rhythm_arp_expr', 'bass_bossa_expr', 'rhythm_bossa_expr',
                 'bass_octaves_expr', 'bass_slap_expr', 'bass_melody_octaves_expr',
                 'bass_melody_slap_expr')
STYLE_VARIANTS = ('lead_tremolo', 'lead_fills', 'rhythm_chug', 'rhythm_harmonics', 'bass_slap', 'rhythm_funk',
                  'bass_melody_slap')   # not `_expr`, but techniques
VARIANTS = EXPR_VARIANTS + STYLE_VARIANTS
TECHNIQUES = ('hammer-on', 'pull-off', 'slide', 'fall-off', 'palm mute', 'harmonic', 'tremolo', 'slap', 'pop',
              'fret-hand mute')
FLAGS = (('palm mute', 'palm_mute'), ('harmonic', 'harmonic'), ('tremolo', 'tremolo'), ('slap', 'slap'), ('pop', 'pop'),
         ('fret-hand mute', 'mute'))


def _count_note_techniques(part, out):
    """Add the legato / slide / fall-off counts of the part's notes (in time order) to `out`."""
    prev, prev_fall = None, False
    for n in sorted(part.notes or [], key=lambda n: n.start):
        paired = rsxml._hopo_from(prev, 0, n)
        if n.legato and paired:
            out['hammer-on' if n.fret > prev[1].fret else 'pull-off'] += 1
        if n.slide and paired and not prev_fall and prev[1].fret > 0 and n.fret > 0:
            out['slide'] += 1
        prev_fall = bool(n.fall_off and n.fret >= rsxml.FALL_OFF_MIN_FRET)
        out['fall-off'] += prev_fall
        prev = (0, n)


def count_techniques(part):
    """{technique: count} of a built part, following `rsxml._note_events` on one segment: a `legato` note after its
    score predecessor (`rsxml._hopo_from`) is a hammer-on when its fret is higher, else a pull-off; a `slide` note
    likewise is a slide (not into the note after a fall-off, whose slide part gets no linkNext, and not from or to an
    open string); a `fall_off` note at
    fret >= `rsxml.FALL_OFF_MIN_FRET` is a fall-off. The palm mutes (notes and strums), harmonics, tremolo notes,
    slaps, pops and fret-hand mutes (dead notes and scratch strums) are their flags, counted as rsxml writes them; a
    sliding strum (never a scratch, rsxml writes no slide on it) (`Strum.slide_to`, the approach
    chords of rhythm_bossa_expr) is a slide too."""
    out = dict.fromkeys(TECHNIQUES, 0)
    flagged = [*(part.notes or []), *(getattr(part, 'strums', None) or [])]
    for tech, flag in FLAGS:
        out[tech] = sum(bool(getattr(x, flag, False)) for x in flagged)
    _count_note_techniques(part, out)
    out['slide'] += sum(bool(getattr(st, 'slide_to', None)) and not getattr(st, 'mute', False)
                        for st in getattr(part, 'strums', None) or [])
    return out


def song_counts(song, variants=VARIANTS):
    """{variant: {technique: count}} of one song; a variant the song cannot have (or whose builder returns None) is left out."""
    out = {}
    for key in variants:
        v = VR.VARIANTS[key]
        if not v.available(song):
            continue
        part = v.build(song)
        if part is not None:
            out[key] = count_techniques(part)
    return out


def tally(counts, top=5):
    """[(variant, technique, number of songs, [up to `top` songs with the most])] from {song: {variant: {technique: n}}}."""
    rows = []
    for key in VARIANTS:
        for tech in TECHNIQUES:
            per_song = {s: c[key][tech] for s, c in counts.items() if key in c and c[key][tech] > 0}
            best = sorted(per_song, key=lambda s, ps=per_song: (-ps[s], s))[:top]
            rows.append((key, tech, len(per_song), best))
    return rows


def table(rows):
    """The Markdown table of `tally`."""
    lines = ['| variant | technique | songs | most in songs |', '|---|---|---|---|']
    lines += [f"| {k} | {t} | {n} | {', '.join(map(str, best)) or '-'} |" for k, t, n, best in rows]
    return '\n'.join(lines)


def load_songs(folder, lead_sheets=True):
    """The SongScore objects of `folder` and, with `lead_sheets`, of its sibling `musicxml_lead_<lang>`."""
    from inner_voices_eval import load_songs as load
    return load(folder, lead_sheets)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--xml', help='MusicXML folder (default: musicxml_<lang> of the generated directory)')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--config', help='settings file (default sjj_config.json)')
    ap.add_argument('--top', type=int, default=5)
    ap.add_argument('--no-lead-sheets', action='store_true')
    a = ap.parse_args(argv)
    folder = Path(a.xml) if a.xml else config.gen_dir(config.load(a.config)) / f'musicxml_{a.lang}'
    counts = {s.number: song_counts(s) for s in load_songs(folder, not a.no_lead_sheets)}
    print(table(tally(counts, a.top)))


if __name__ == '__main__':
    main()
