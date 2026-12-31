#!/usr/bin/env python3
"""
sjj_extract.py - rebuild every song of the "Sing Out Joyfully" songbook PDF (sjjls-E, large
size) as a MusicXML file, without image recognition.

The PDF was exported from Sibelius: every notehead, rest, dot, accidental, flag, clef and
time-signature digit is a character of the Opus music font with exact coordinates, and every
stem, beam, barline, tie and slur is a vector path. This script reads those primitives and
reconstructs the score: both piano staves with voices, rhythm, accidentals, ties, slurs,
chord symbols, all lyric verses, repeats/voltas, fermatas, section labels and titles.

Usage:
    pip install pymupdf music21
    python sjj_extract.py sjjls_E.pdf -o out_dir            # all songs
    python sjj_extract.py sjjls_E.pdf -o out_dir --songs 1-5 12
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction as Fr
from pathlib import Path

import pymupdf
from music21 import (articulations, bar, clef, duration, expressions, harmony, instrument, key,
                     layout, metadata, meter, note, chord as m21chord, spanner, stream, tie)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import songsel  # noqa: E402
from sjjpdf.model import (KS_T_FLAT, KS_T_SHARP, LETTERS, Beam, Curve, Event, Glyph, Head, Line, Measure, Song, Staff,
                          System, Word)  # noqa: E402,F401
from sjjpdf.text import (dedupe_words, fix_accents, fix_lyric_typos, has_german_note_names, merge_text_runs,
                         merge_touching, norm_chord_text, set_german_note_names, split_chord_tokens, split_span_words)  # noqa: E402,F401
from sjjpdf.page import (Page, find_systems, in_sys, parse_keysig, parse_timesig)  # noqa: E402,F401
from sjjpdf.events import parse_system  # noqa: E402,F401
from sjjpdf.rhythm import (_combine, _solve_measure, assign_voices, check_xorder, column_solve, sanitize_voices, seq,
                           solve_measure, solve_staff, voice_split, xmap_solve)  # noqa: E402,F401
from sjjpdf.curves import attach_curves, ev_center  # noqa: E402,F401
from sjjpdf.lyrics import (_lyric_words, _number_lyric_rows, attach_text, onset_at_x, share_refrain_pickup,
                           stack_consensus, takes_hyphen)  # noqa: E402,F401
from sjjpdf.m21out import (FILL, KS_ALTER, build_m21, chord_kind, hidden_rests, m21_duration, m21_pitch_name,
                           make_chord_symbol, set_beams)  # noqa: E402,F401
from sjjpdf.song import build_song, find_songs  # noqa: E402,F401


# ============================================================================ main

def parse_songs_arg(arg, maxn):
    if not arg:
        return list(range(1, maxn + 1))
    return songsel.parse(arg)


def safe_name(t):
    t = re.sub(r'[„“”"’\'!?,.:;]', '', t)
    t = re.sub(r'\s+', '_', t.strip())
    return t[:60]


def extract(doc, out, songs_arg=None):
    """Extracts the songs of `doc` (a PyMuPDF document, or an `svg_score.SvgDoc`) into MusicXML files in `out`."""
    german = has_german_note_names(doc)
    set_german_note_names(german)
    print('chord note names:', 'German/Hungarian (H = B, B = Bb)' if german else 'English')
    songs = find_songs(doc)
    want = set(parse_songs_arg(songs_arg, max(s.number for s in songs)))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cache = {}
    report = []
    for song in songs:
        if song.number not in want:
            continue
        log = []
        measures, info = build_song(doc, song, cache, log)
        if measures is None:
            report.append({'number': song.number, 'title': song.title, 'error': 'no music found'})
            continue
        slurs = []
        for pno in song.pages:
            slurs += cache[pno].__dict__.pop('slurs', [])
        has_repeat = any(m.right_bar == 'end-repeat' for m in measures)
        sc = build_m21(song, measures, {'slurs': slurs, 'repeat_times': max(2, song.max_lines)})
        fn = out / f'{song.number:03d}_{safe_name(song.title)}.musicxml'
        sc.write('musicxml', fp=str(fn), makeNotation=False)
        bad = [i + 1 for i, m in enumerate(measures) if not m.ok]
        report.append({'number': song.number, 'title': song.title, 'file': fn.name,
                       'pages': [p + 1 for p in song.pages], 'measures': len(measures),
                       'time': f'{measures[0].ts[0]}/{measures[0].ts[1]}', 'key': measures[0].key,
                       'lyric_lines': info['verses'], 'max_lines_per_system': song.max_lines,
                       'has_repeat': has_repeat, 'doubtful_measures': bad,
                       'solver': dict(info['labels']), 'log': log})
        print(f"{song.number:3d} {song.title[:40]:40s} m={len(measures):3d} bad={len(bad)} {dict(info['labels'])}")
    (out / 'report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdf')
    ap.add_argument('-o', '--out', default='sjj_musicxml')
    ap.add_argument('--songs', nargs='*')
    a = ap.parse_args()
    try:
        parse_songs_arg(a.songs, 1)
    except ValueError as e:
        ap.error(str(e))
    extract(pymupdf.open(a.pdf), a.out, a.songs)


if __name__ == '__main__':
    main()
