"""Songs 152-164 (the lead sheets) from the jwpub SVGs to MusicXML: one treble staff per system, one voice, chord rows above the
staff, lyric verses below it. The glyphs are read through the catalogue `data/svg_glyphs_lead.json` (tools/svg_lead.py), the text
rows through tools/svg_lead_text.py; this module reads the music: key and time signatures, bar lines, heads, rests, dots,
accidentals, stems, flags, beams, triplets, ties, and puts the lyric syllables and chord symbols on the notes.

    python tools/leadsheet.py -o data/musicxml_H --lang H [--songs 152 155]

The sounding chord row (the lower one when a capo row exists) becomes the harmony; the capo words and the capo shapes stay as
text directions. A row of rhythm slashes (diamond heads) is written as rests below a 'slashes' direction.
"""
import argparse
import json
import re
import sys
import unicodedata
from fractions import Fraction as Fr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import svg_lead  # noqa: E402
import svg_lead_text as lt  # noqa: E402
import svg_score as ss  # noqa: E402
import sjj_extract as sx  # noqa: E402
from music21 import bar, clef, duration, expressions, key, layout, metadata, meter, note, spanner, stream, tie  # noqa: E402
from music21 import beam as m21beam  # noqa: E402

HEADS = {'œ': Fr(1), '˙': Fr(2), 'w': Fr(4)}
SLASHES = {'◆': Fr(1), '◇': Fr(2)}
RESTS = {'Ó': Fr(2), 'Œ': Fr(1), '‰': Fr(1, 2), '≈': Fr(1, 4)}
FLAGS = {'j': 1, 'J': 1, 'r': 2, 'R': 2}
E4 = 4 * 7 + 2                 # diatonic number of the bottom line of the treble staff
STEM_W = 0.5                   # a stem is a vertical line thinner than this
STEM_TOL = 0.8                 # the stem sits this close to the edge of its head
TUPLET_NUMBERS = '3'
VERSE_START_TOL = 25.0         # the verse rows of a system start at about the same x
FAR_SYLLABLE = 12.0            # a syllable further from its note than this is logged

# ------------------------------------------------------------------------------------------------ the geometry of a system


class Ev:
    """One event of a measure: a note, a rest or a slash, with its x and, for notes, the diatonic number."""

    def __init__(self, kind, x, y, char, ext=None):
        self.kind, self.x, self.y, self.char = kind, x, y, char
        self.right = x + (ext or 0)        # the right edge of the head
        self.dia = None
        self.acc = None                    # an accidental printed before the note: -1, 0, 1
        self.alter = 0
        self.stem = None                   # (x, y_far_end, up)
        self.flags = 0
        self.beams = 0
        self.dots = 0
        self.tuplet = None
        self.base = None
        self.tie_start = self.tie_stop = False
        self.lyrics = {}
        self.fermata = False
        self.group = None                  # the beam polygons that the stem hangs on (neighbours that share one are beamed together)


class Measure:
    def __init__(self, x0, x1, system):
        self.x0, self.x1, self.system = x0, x1, system
        self.events = []
        self.ts = None
        self.key = None
        self.chords = []                   # [(x, text)]
        self.texts = []                    # [(x, text)]
        self.right_bar = None
        self.left_bar = None
        self.volta = None
        self.length = None
        self.ok = True


def vlines(parsed):
    """[(x, y0, y1, width)] of the vertical lines of the SVG."""
    out = []
    for p in parsed['paths']:
        pts = [c[1] for c in p['cmds'] if c[0] in 'ML']
        if len(pts) == 2 and abs(pts[0][0] - pts[1][0]) < 0.01 and p['stroke']:
            out.append((pts[0][0], min(pts[0][1], pts[1][1]), max(pts[0][1], pts[1][1]), p['width']))
    return out


def quads(parsed):
    """[(x0, x1, ya, yb)] of the filled polygons that are beams: the centre line at both ends."""
    out = []
    for p in parsed['paths']:
        pts = [c[1] for c in p['cmds'] if c[0] in 'ML']
        if p['fill'] and not p['stroke'] and 4 <= len(pts) <= 5:
            xs = sorted({round(q[0], 2) for q in pts})
            if len(xs) != 2 or xs[1] - xs[0] < 3:
                continue
            left = [q[1] for q in pts if abs(q[0] - xs[0]) < 0.01]
            right = [q[1] for q in pts if abs(q[0] - xs[1]) < 0.01]
            out.append((xs[0], xs[1], sum(left) / len(left), sum(right) / len(right)))
    return out


def curves(parsed):
    """[(x0, y0, x1, y1)] ends of the ties and slurs (closed paths of two curves)."""
    out, seen = [], set()
    for p in parsed['paths']:
        cs = [c for c in p['cmds'] if c[0] == 'C']
        if len(cs) >= 2 and all(c[0] in 'MCZ' for c in p['cmds']):
            start = next(c[1] for c in p['cmds'] if c[0] == 'M')
            end = cs[0][3]
            key_ = (round(start[0], 1), round(end[0], 1), round(start[1], 0))
            if key_ in seen:
                continue
            seen.add(key_)
            out.append((start[0], start[1], end[0], end[1]))
    return out


def horizontals(parsed):
    """[(x0, x1, y)] of the horizontal single lines of the SVG (volta brackets, staff lines, ledger lines)."""
    out = []
    for p in parsed['paths']:
        pts = [c[1] for c in p['cmds'] if c[0] in 'ML']
        if len(pts) == 2 and abs(pts[0][1] - pts[1][1]) < 0.01 and p['stroke']:
            out.append((min(pts[0][0], pts[1][0]), max(pts[0][0], pts[1][0]), pts[0][1]))
    return out


def staff_vlines(lines, band):
    """The bar lines of a staff: [(x, width)] of every vertical line that spans from the top line to the bottom one."""
    return sorted((x, w) for x, y0, y1, w in lines if abs(y0 - band[0]) < 0.4 and abs(y1 - band[1]) < 0.4 and w > 0.5)


def dedupe_bars(bars, gap=9.0):
    """Bar lines closer than `gap` are one (a double bar, a final bar, a repeat sign): [(first x, last x, thick)]."""
    out = []
    for x, w in bars:
        thick = w > 1.2
        if out and x - out[-1][1] < gap:
            out[-1] = (out[-1][0], x, out[-1][2] or thick)
        else:
            out.append((x, x, thick))
    return out


def dia_of(y, band):
    """The diatonic number of a head at y (the bottom line is E4)."""
    sp = (band[1] - band[0]) / 4
    return E4 + round((band[1] - y) / (sp / 2))


def _keysig_ends(run, kind, ch, x, dia, clef_x):
    """True when the accidental `ch` at x (diatonic number `dia`) does not continue the key signature `run` of `kind`."""
    order = sx.KS_T_SHARP if ch == '#' else sx.KS_T_FLAT
    if kind not in (None, ch) or len(run) >= 7 or dia != order[len(run)] or (run and x - run[-1][0] > 8):
        return True
    return not run and x - clef_x > 20


def read_keysig(accs, band, clef_x):
    """(fifths, last x) of the key signature that starts after `clef_x`: the accidentals [(x, y, char)] that sit on the places of
    the sharps (or flats) in their order and at most 8 apart; (0, clef_x) if there is none."""
    run = []
    kind = None
    for x, y, ch in sorted(accs):
        if x < clef_x:
            continue
        if ch not in '#b':
            break
        if _keysig_ends(run, kind, ch, x, dia_of(y, band), clef_x):
            break
        kind = ch
        run.append((x, y, ch))
    if not run:
        return 0, clef_x
    return (len(run) if kind == '#' else -len(run)), run[-1][0]


def _time_sigs(mus):
    """The time signatures of a staff: two stacked digits at one x give (numerator, denominator), else `ts` is None."""
    digits = sorted((x, y, e['char']) for x, y, e in mus if e['kind'] == 'time')
    tsigs = []
    for x, y, ch in digits:
        if tsigs and abs(tsigs[-1]['x'] - x) < 1.0:
            tsigs[-1]['d'].append((y, ch))
        else:
            tsigs.append({'x': x, 'd': [(y, ch)]})
    for t in tsigs:
        t['d'].sort()
        t['ts'] = (int(t['d'][0][1]), int(t['d'][-1][1])) if len(t['d']) == 2 else None
    return tsigs


def _triplet_xs(texts, band, sp):
    """A triplet number is a lone digit set above or below the beam (a digit of the capo words or of a verse number has text next to it)."""
    top, bottom = band[0], band[1]
    return [x + e['box'][2] / 2 for x, y, e in texts
            if e['char'].isdigit() and 'BoldItalic' in (e['font'] or '') and top - 4 * sp < y < bottom + 5 * sp
            and not any(0 < abs(ox - x) < 9 and abs(oy - y) < 3 for ox, oy, o in texts if o['char'].isdigit() is False)]


def _event_of(x, y, e, band, sp):
    """The head / slash / rest event of one music glyph (or None when it is none of them or a cue note)."""
    top, bottom = band[0], band[1]
    c = e['char']
    if e['kind'] != 'music' or not (top - 6 * sp < y < bottom + 6 * sp):
        return None
    ext = e['box'][2] if e['box'] else 0
    if c in HEADS and ext < 1.15 * sp:         # a small head is a cue note of a second voice
        return None
    if c in HEADS or c in SLASHES:
        ev = Ev('note' if c in HEADS else 'slash', x, y, c, ext)
        ev.dia = dia_of(y, band)
        return ev
    if c in RESTS or c == '∑':
        return Ev('rest', x, y, c, e['box'][2])
    return None


def _read_events(mus, band, sp):
    """The heads, slashes and rests of a staff, sorted by x."""
    evs = [ev for ev in (_event_of(x, y, e, band, sp) for x, y, e in mus) if ev is not None]
    evs.sort(key=lambda v: v.x)
    # a slash diamond set on the head of a sung note is that note's chord mark, not a second event
    return [e for e in evs if not (e.kind == 'slash' and any(o.kind == 'note' and abs(o.x - e.x) < 3.5 for o in evs))]


def _make_measures(sx0, bar_edges, number):
    xs = [sx0 + 1] + [b[1] for b in bar_edges]
    ms = []
    for i in range(len(xs) - 1):
        m = Measure(xs[i], xs[i + 1], number)
        first, last, thick = bar_edges[i]
        if thick:
            m.right_bar = 'final'
        elif first != last:
            m.right_bar = 'double'
        else:
            m.right_bar = None
        ms.append(m)
    return ms


def _courtesy_key(i, ms, accs, evs, band, now):
    """The new key printed at the end of the measure before the bar line (before a repeat sign): accidentals on the places of the
    sharps / flats that come after the last head of that measure. (new fifths, accidental positions) or None."""
    top, bottom = band[0], band[1]
    before = ms[i - 1]
    last_head = max((e.x + 5 for e in evs if before.x0 <= e.x < before.x1), default=before.x0)
    courtesy = sorted((x, y, c) for x, y, c in accs if max(last_head + 3, before.x1 - 28) < x < before.x1 and top - 3 < y < bottom + 3)
    if not courtesy:
        return None     # (a leading natural gives fifths 0 below: no new key)
    new_c, _ = read_keysig(courtesy, band, courtesy[0][0] - 1)
    if new_c and new_c != now:
        return new_c, {(x, y) for x, y, c in courtesy[:abs(new_c)]}
    return None


def _read_naturals(m, near):
    """Pops the naturals (that cancel the old key) off the front of `near` and returns them: the first within 12 of the bar line,
    each next one within 8 of the one before."""
    naturals = []
    while near and near[0][2] == 'n' and (near[0][0] - naturals[-1][0] < 8 if naturals else near[0][0] - m.x0 < 12):
        naturals.append(near.pop(0))
    return naturals


def _is_note_accidental(near, evs, sp):
    """A single accidental right before a head is that note's, not a key signature."""
    return any(0 < ev.x - near[0][0] < 8 and abs(ev.y - near[0][1]) < sp * 0.6 for ev in evs)


def _near_key(m, near, evs, band, sp, now):
    """The key change printed after the bar line of `m` (accidentals in `near`, naturals that cancel the old key)."""
    naturals = _read_naturals(m, near)
    first = near[0][0] if near else None
    prev_x = naturals[-1][0] if naturals else m.x0
    if first is not None and first - prev_x < 12:
        new, _ = read_keysig(near, band, m.x0)
    else:
        new = None
    if new is not None and abs(new) == 1 and _is_note_accidental(near, evs, sp):
        new = None
    if naturals and new in (None, 0) and now != 0:
        new = 0
    if new is not None and (new != now or naturals):
        return new, {(x, y) for x, y, c in naturals} | {(x, y) for x, y, c in near[:abs(new)]}
    return None


def _key_changes(ms, accs, evs, band, sp, fifths):
    """A key change inside the system: after a bar line the accidentals of the new key, or naturals that cancel the old one.
    ({measure index: fifths}, set of the key accidental positions)."""
    top, bottom = band[0], band[1]
    key_changes, key_acc, now = {}, set(), fifths
    for i, m in enumerate(ms):
        if i == 0:
            continue
        near = sorted((x, y, c) for x, y, c in accs if m.x0 < x < m.x0 + 30 and top - 3 < y < bottom + 3)
        found = None
        if not near:
            found = _courtesy_key(i, ms, accs, evs, band, now)
        if found is None:
            found = _near_key(m, near, evs, band, sp, now)
        if found is not None:
            key_changes[i] = now = found[0]
            key_acc |= found[1]
    return key_changes, key_acc


def _attach_accidentals(evs, accs, sp, ks_end, key_acc):
    """Note accidentals sit left of a head, within a space of its y."""
    for ev in evs:
        if ev.kind != 'note':
            continue
        cand = [(ev.x - x, x, y, c) for x, y, c in accs
                if 0 < ev.x - x < 9 and abs(y - ev.y) < sp * 0.6 and x > ks_end + 0.5 and (x, y) not in key_acc]
        if cand:
            ev.acc = {'#': 1, 'b': -1, 'n': 0}[min(cand)[3]]


def _stem_of(ev, vert, sp):
    """The stem (x, far end y, up) of one head, or None: the nearest vertical line at the head's stem side."""
    for sxx, up in ((ev.right - 0.2, True), (ev.x + 0.2, False)):
        hit = [(abs(x - sxx), x, y0, y1) for x, y0, y1 in vert
               if abs(x - sxx) < STEM_TOL and (abs(y1 - ev.y) < 1.2 if up else abs(y0 - ev.y) < 1.2)]
        if not hit:
            continue
        _, xx, y0, y1 = min(hit)
        far = y0 if up else y1
        if (up and far < ev.y - sp) or (not up and far > ev.y + sp):
            return xx, far, up
    return None


def _attach_stems(evs, lines, sp):
    vert = [(x, y0, y1) for x, y0, y1, w in lines if w < STEM_W and (y1 - y0) < 9 * sp and (y1 - y0) > 1.5 * sp]
    for ev in evs:
        if ev.kind == 'rest' or ev.char == 'w':
            continue
        stem = _stem_of(ev, vert, sp)
        if stem is not None:
            ev.stem = stem


def _attach_flags(evs, mus, sp, log, number):
    flag_g = [(x, y, e['char']) for x, y, e in mus if e['char'] in FLAGS]
    for fx, fy, ch in flag_g:
        best = None
        for ev in evs:
            if ev.stem and abs(ev.stem[0] - fx) < 1.5 and abs(ev.stem[1] - fy) < 3.5 * sp:
                d = abs(ev.stem[0] - fx) + abs(ev.stem[1] - fy) / 4
                if best is None or d < best[0]:
                    best = (d, ev)
        if best:
            best[1].flags = max(best[1].flags, FLAGS[ch])
        else:
            log.append(f'song {number}: flag {ch} at x={fx:.1f} has no stem')


def _count_beams(evs, beam_quads, band, sp):
    """The number of beam polygons that cover the stem x near the far end of the stem."""
    top, bottom = band[0], band[1]
    for ev in evs:
        if not ev.stem:
            continue
        sxx, far, _ = ev.stem
        n = 0
        for qi, (x0, x1, ya, yb) in enumerate(beam_quads):
            if x0 - 0.5 <= sxx <= x1 + 0.5:
                yy = ya + (yb - ya) * (sxx - x0) / max(x1 - x0, 1e-6)
                if abs(yy - far) < 7 and (top - 5 * sp < yy < bottom + 5 * sp):
                    n += 1
                    ev.group = (ev.group or frozenset()) | {qi}
        ev.beams = n


def _mark_fermatas(evs, mus):
    """Fermatas sit above or below the nearest event."""
    for fx, fy, e in [(x, y, e) for x, y, e in mus if e['char'] == 'fermata']:
        near = min(evs, key=lambda v, fx=fx: abs(v.x - fx), default=None)
        if near is not None and abs(near.x - fx) < 10:
            near.fermata = True


def _repeat_dots(mus, texts, band, sp):
    """Repeat signs: two dots one space apart at one x next to a bar line. (all dots, the repeat dots)."""
    top, bottom = band[0], band[1]
    dots = [(x, y) for x, y, e in mus if e['char'] == '™']
    dots += [(x, y) for x, y, e in texts if e['char'] == '.' and top - 3 < y < bottom + 4]      # the dots of the rhythm slashes are text
    repeat_dots = set()
    for dx, dy in dots:
        mate = [q for q in dots if q != (dx, dy) and abs(q[0] - dx) < 0.3 and abs(abs(q[1] - dy) - sp) < 0.4 * sp]
        if mate and min(abs(dy - (top + 1.5 * sp)), abs(dy - (top + 2.5 * sp))) < 0.3 * sp:
            repeat_dots.add((dx, dy))
    return dots, repeat_dots


def _mark_repeat_bars(ms, bar_edges, repeat_dots):
    for i, m in enumerate(ms):
        first, last, _ = bar_edges[i]
        if any(0 < first - x < 9 for x, y in repeat_dots):
            m.right_bar = 'end-repeat'
        if i + 1 < len(ms) and any(0 < x - last < 9 for x, y in repeat_dots):
            ms[i + 1].left_bar = 'start-repeat'


def _attach_dots(evs, dots, repeat_dots, sp):
    """A dot belongs to the head or rest that ends closest on its left; a second dot follows the first."""
    owner = {}
    for dx, dy in sorted(d for d in dots if d not in repeat_dots):
        cands = [(dx - o.right, o) for o in evs if 0 < dx - o.right < 9 and abs(dy - o.y) < sp * 0.8]
        if cands:
            o = min(cands, key=lambda t: t[0])[1]
        else:
            o = next((q for q, (qx, qy) in owner.items() if 0 < dx - qx < 5 and abs(dy - qy) < 0.5), None)
        if o is not None:
            o.dots += 1
            owner[o] = (dx, dy)


def parse_system(parsed, glyphs, band, lines, beam_quads, log, number):
    """The measures of one staff: (list of Measure, info dict). `glyphs` are the catalogue-read glyphs [(x, y, entry)]."""
    top, bottom, sx0, _ = band
    sp = (bottom - top) / 4
    mus = [(x, y, e) for x, y, e in glyphs if e['kind'] in ('music', 'time') and top - 7 * sp < y < bottom + 7 * sp]
    clefs = [x for x, y, e in mus if e['char'] == '&' and top - 1 < y < bottom + 1]
    clef_x = clefs[0] if clefs else sx0
    bar_edges = [b for b in dedupe_bars(staff_vlines(lines, band)) if b[0] > sx0 + 1]
    tsigs = _time_sigs(mus)
    texts = [(x, y, e) for x, y, e in glyphs if e['kind'] == 'text' and e['char'] not in lt.ACCENT_MARKS]
    triplets = _triplet_xs(texts, band, sp)
    tsigs = [t for t in tsigs if t['ts'] is not None]
    evs = _read_events(mus, band, sp)
    accs = [(x, y, e['char']) for x, y, e in mus if e['char'] in ('#', 'b', 'n')]
    fifths, ks_end = read_keysig(accs, band, clef_x)
    ms = _make_measures(sx0, bar_edges, number)
    if not ms:
        return [], {}
    key_changes, key_acc = _key_changes(ms, accs, evs, band, sp, fifths)
    _attach_accidentals(evs, accs, sp, ks_end, key_acc)
    _attach_stems(evs, lines, sp)
    _attach_flags(evs, mus, sp, log, number)
    _count_beams(evs, beam_quads, band, sp)
    _mark_fermatas(evs, mus)
    dots, repeat_dots = _repeat_dots(mus, texts, band, sp)
    _mark_repeat_bars(ms, bar_edges, repeat_dots)
    _attach_dots(evs, dots, repeat_dots, sp)
    # volta brackets: one chord row puts them about 17 above the staff, two rows (capo shapes above the sounding chords) about 27
    hbars = [(x0, x1, y) for x0, x1, y in horizontals(parsed) if top - VOLTA_ABOVE < y < top - 5 and x1 - x0 > 15]
    return ms, {'evs': evs, 'tsigs': tsigs, 'triplets': triplets, 'fifths': fifths, 'ks_end': ks_end, 'key_changes': key_changes, 'sp': sp, 'bars': bar_edges, 'hbars': hbars}


# ------------------------------------------------------------------------------------------------ rhythm

BASES = {0: Fr(1), 1: Fr(1, 2), 2: Fr(1, 4), 3: Fr(1, 8)}


def bar_length(ts):
    return Fr(4 * ts[0], ts[1])


def event_base(ev):
    """The written value of an event without its dots and tuplet."""
    if ev.kind == 'rest':
        return RESTS.get(ev.char)
    if ev.char in ('˙', '◇'):
        return Fr(2)
    if ev.char == 'w':
        return Fr(4)
    return BASES[min(3, max(ev.flags, ev.beams))]


def event_length(ev, bar_len):
    """The sounding length of an event in quarter notes."""
    if ev.kind == 'rest' and ev.char == '∑':
        return bar_len
    d = ev.base
    d = d * (2 - Fr(1, 2 ** ev.dots))
    return d * Fr(2, 3) if ev.tuplet else d


def _nearest_triple(evs, measures, tx):
    """(distance, three consecutive events of one measure) whose middle is nearest to x `tx`, or None."""
    best = None
    for m in measures:
        me = [e for e in evs if m.x0 <= e.x < m.x1]
        for i in range(len(me) - 2):
            d = abs((me[i].x + me[i + 2].right) / 2 - tx)
            if best is None or d < best[0]:
                best = (d, me[i:i + 3])
    return best


def assign_tuplets(evs, triplets, measures, log, number):
    """Marks the three events that each triplet number sits over: the consecutive triple (inside one measure) whose middle is
    nearest to the number."""
    for tx in triplets:
        best = _nearest_triple(evs, measures, tx)
        if best is None or best[0] > 12:
            log.append(f'song {number}: triplet number at x={tx:.1f} has no notes')
            continue
        for e in best[1]:
            e.tuplet = (3, 2)


def solve_system(ms, info, log, number):
    """Distributes the events of a system over its measures and gives them lengths."""
    evs = info['evs']
    assign_tuplets(evs, info['triplets'], ms, log, number)
    for m in ms:
        m.events = [e for e in evs if m.x0 <= e.x < m.x1]
        m.all_events = list(m.events)
    for t in info['tsigs']:
        m = next((m for m in ms if m.x0 <= t['x'] < m.x1), None)
        if m is not None:
            m.ts = t['ts']
    return ms


# ------------------------------------------------------------------------------------------------ the text


def _row_syllables(row):
    """The syllables [(text, x0, x1, joined)] of one fused text row: split at hyphens and at gaps wider than a word gap."""
    syls, cur, last = [], None, None
    for x, e in row:
        ch = 'i' if e['char'] == 'ı' else e['char']
        left, right = x + e['box'][0], x + e['box'][2]
        if ch == '-':
            if cur:
                cur[3] = True
                syls.append(tuple(cur))
                cur = None
            continue
        if cur is not None and left - last > lt.word_gap(ch):
            syls.append(tuple(cur))
            cur = None
        if cur is None:
            cur = [ch, left, right, False]
        else:
            cur[0] += ch
            cur[2] = right
        last = right
    if cur:
        syls.append(tuple(cur))
    return syls


def _merge_lone_dashes(syls):
    """A dash that stands alone belongs to the syllable before it."""
    merged = []
    for syl in syls:
        if merged and not any(c.isalnum() for c in syl[0]):
            prev = merged[-1]
            merged[-1] = (prev[0] + ' ' + syl[0], prev[1], syl[2], prev[3])
        else:
            merged.append(syl)
    return merged


def _is_lyric_text(row):
    """False for the periods of the slashes, a section label and the reference line."""
    letters_ = [e for _, e in row if e['char'].isalpha()]
    if not letters_ or row[0][1]['char'] == '(':
        return False
    return not (len(letters_) <= 14 and sum('BoldItalic' in (e['font'] or '') for e in letters_) >= 0.6 * len(letters_))


def lyric_lines(svg_glyphs, bands):
    """[(y, [(text, x0, x1, joined)])]: the lyric rows of a song in print order, as syllables with their x range. `joined` is True
    if a hyphen follows the syllable (the word goes on)."""
    text = [(x, y, e) for x, y, e in svg_glyphs if e['kind'] == 'text']
    accents = [(x, y, e['char']) for x, y, e in text if e['char'] in lt.ACCENT_MARKS]
    body = [(x, y, e) for x, y, e in text if e['char'] not in lt.ACCENT_MARKS]
    out = []
    for y, row in lt.text_rows(body).items():
        above = [b for b in bands if b[1] < y]
        below = [b for b in bands if b[0] > y]
        if not above or (below and below[0][0] - y < lt.LYRIC_ROOM) or y - above[-1][1] > 60:
            continue
        near = [(x, m) for x, ay, m in accents if 0 < y - ay < 12]
        row = lt.fuse_accents(row, near)
        if not _is_lyric_text(row):
            continue
        merged = _merge_lone_dashes(_row_syllables(row))
        if merged:
            out.append((y, merged))
    return sorted(out)


def place_syllables(syls, notes):
    """Order-preserving assignment of the syllables [(text, x0, x1, joined)] to notes (events with an x): the list of the note
    index of every syllable, minimising the distance between the syllable (its middle, or its left edge for a syllable set flush
    left) and the head. None if there are more syllables than notes."""
    S, N = len(syls), len(notes)
    if S > N:
        return None
    INF = float('inf')
    cost = [[min(abs((s[1] + s[2]) / 2 - (n.x + n.right) / 2), abs(s[1] - n.x)) for n in notes] for s in syls]
    best = [[INF] * (N + 1) for _ in range(S + 1)]
    best[0] = [0.0] * (N + 1)
    for i in range(1, S + 1):
        for j in range(i, N + 1):
            best[i][j] = min(best[i][j - 1], best[i - 1][j - 1] + cost[i - 1][j - 1])
    out, j = [], N
    for i in range(S, 0, -1):
        while best[i][j] == best[i][j - 1] and j > i:
            j -= 1
        out.append(j - 1)
        j -= 1
    return out[::-1]


# ------------------------------------------------------------------------------------------------ the song

class Song:
    def __init__(self, number, title, scripture):
        self.number, self.title, self.scripture = number, title, scripture
        self.measures = []
        self.log = []
        self.verses = 0
        self.german = False
        self.bands = []                    # the staves of the SVG
        self.system_bands = []             # the staff (index into bands) of every system that has measures, in print order


def title_rows(svg_glyphs, bands):
    """(title, scripture reference) of a song: the first text rows above the first staff (the number and the title in large
    letters, then the reference in brackets)."""
    text = [(x, y, e) for x, y, e in svg_glyphs if e['kind'] == 'text' and y < bands[0][0] - lt.LYRIC_ROOM]
    accents = [(x, y, e['char']) for x, y, e in text if e['char'] in lt.ACCENT_MARKS]
    rows = lt.text_rows([t for t in text if t[2]['char'] not in lt.ACCENT_MARKS])
    out = []
    for y in sorted(rows):
        row = lt.fuse_accents(rows[y], [(x, m) for x, ay, m in accents if 0 < y - ay < 12])
        s, last = '', None
        for x, e in row:
            if last is not None and x + e['box'][0] - last > 3.0:
                s += ' '
            s += e['char']
            last = x + e['box'][2]
        out.append(s)
    title = re.sub(r'^\d+\s*', '', out[0]).strip() if out else ''
    title = re.sub(r'(?<=\w)[ÁÉÍÓÖŐÚÜŰ]', lambda m_: m_.group(0).lower(), title)
    scripture = next((r for r in out[1:] if r.startswith('(')), '')
    return title, scripture


def german_names(rows):
    """True if a chord row prints the letter H (B natural), as the Hungarian edition does."""
    return any(re.search(r'(^|/)H', sym) for _, symbols, _ in rows for sym, _ in symbols)


def norm_chord(text, german):
    t = text
    if german:
        t = re.sub(r'B(?![b#])', 'Bb', t).replace('H', 'B')
    return t.replace('Œ„', 'ma').replace('°', 'dim')


def pitch_alter(measures):
    """Gives every note its alter from the key signature and the accidentals printed in its measure."""
    key_now = 0
    for m in measures:
        if m.key is not None:
            key_now = m.key
        memo = {}
        for e in m.events:
            if e.kind != 'note':
                continue
            if e.acc is not None:
                memo[e.dia] = e.acc
                e.alter = e.acc
            elif e.dia in memo:
                e.alter = memo[e.dia]
            else:
                e.alter = sx.KS_ALTER[key_now][e.dia % 7]


def _tie_across_break(carry, notes, mine, sp):
    """Ties the head `carry` that left the previous system to the first head of this one when a curve arrives there."""
    if carry is None or not notes or carry.dia != notes[0].dia:
        return
    first = notes[0]
    if any(c[0] < first.x - 1 and abs(c[2] - first.x) < 6 and abs(c[3] - first.y) < 2.5 * sp for c in mine):
        carry.tie_start, first.tie_stop = True, True


def _tie_neighbours(notes, mine, sp):
    """Ties every pair of neighbouring heads of the same pitch that a curve connects."""
    for a, b in zip(notes, notes[1:]):
        if a.dia == b.dia and any(abs(c[0] - a.right) < 6 and abs(c[2] - b.x) < 6 and abs(c[1] - a.y) < 2.5 * sp for c in mine):
            a.tie_start, b.tie_stop = True, True


def _leaves_system(notes, mine, sp):
    """The last head of the system when a curve leaves it towards the right end, else None."""
    if not notes:
        return None
    last = notes[-1]
    if any(abs(c[0] - last.right) < 6 and c[2] > last.right + 15 and abs(c[1] - last.y) < 2.5 * sp for c in mine):
        return last
    return None


def tie_notes(systems, crv):
    """Marks the tied pairs: a curve that starts at one head and ends at the next head of the same pitch. A curve that leaves the
    last note of a system towards the right end (and a curve that arrives at the first note of the next system) ties across the
    system break."""
    carry = None
    for ms, info, band in systems:
        sp = info['sp']
        notes = [e for m in ms for e in m.events if e.kind == 'note']
        mine = [c for c in crv if band[0] - 5 * sp < min(c[1], c[3]) and max(c[1], c[3]) < band[1] + 5 * sp]
        _tie_across_break(carry, notes, mine, sp)
        _tie_neighbours(notes, mine, sp)
        carry = _leaves_system(notes, mine, sp)


def _set_keys(systems):
    """Puts the key signature on the first measure of the song, of each system with a new key, and on the key-change measures."""
    key_now = None
    for ms, info, band in systems:
        if info['fifths'] != key_now:
            ms[0].key = info['fifths']
            key_now = info['fifths']
        for i, fifths in sorted(info['key_changes'].items()):
            ms[i].key = fifths
            key_now = fifths


def _voice_events(m, full):
    """The events of a measure with rhythm slashes: the voice that makes a full bar (the sung notes before the slashes), else the
    slashes with the rests."""
    options = [m.all_events, [e for e in m.all_events if e.kind != 'rest'], [e for e in m.all_events if e.kind != 'slash'],
               [e for e in m.all_events if e.kind != 'note']]
    return next((o for o in options if sum((event_length(e, full) for e in o), Fr(0)) == full), options[3])


def _set_lengths(measures):
    """Sets the effective time signature, the event bases, the voice and the length of every measure."""
    now = None
    for m in measures:
        now = m.ts or now
        m.ts_eff = now
        full = bar_length(now)
        for e in m.all_events:
            e.base = event_base(e)
        m.events = m.all_events
        if any(e.kind == 'slash' for e in m.events):
            # rhythm slashes sit in a measure with a second voice (a held note, rests)
            m.events = _voice_events(m, full)
        m.length = full if any(e.char == '∑' for e in m.events) else sum((event_length(e, full) for e in m.events), Fr(0))


def build_song(svg, dic, number, labels=()):
    """The `Song` of one SVG with measures, notes, lyrics and chords."""
    parsed = ss.parse_svg(svg)
    bands = svg_lead.staff_bands(parsed)
    gl = lt.glyphs(svg, dic)
    title, scripture = title_rows(gl, bands)
    song = Song(number, title, scripture)
    lines, bq, crv = vlines(parsed), quads(parsed), curves(parsed)
    chord_data = lt.chord_rows(svg, dic, with_x=True)
    song.german = german_names(chord_data)
    systems = []
    for bi, band in enumerate(bands):
        ms, info = parse_system(parsed, gl, band, lines, bq, song.log, number)
        if not ms:
            continue
        for m in ms:
            m.system = bi
        solve_system(ms, info, song.log, number)
        systems.append((ms, info, band))
    _set_keys(systems)
    tie_notes(systems, crv)
    song.bands = bands
    song.system_bands = [ms[0].system for ms, _, _ in systems]
    song.measures = [m for ms, _, _ in systems for m in ms]
    ts = next((m.ts for m in song.measures if m.ts), None)
    if ts is None:
        ts = (4, 4)
        song.log.append(f'song {number}: no time signature found, assuming 4/4')
    song.measures[0].ts = song.measures[0].ts or ts
    _set_lengths(song.measures)
    for i, m in enumerate(song.measures):
        repair_tied(song, i, m)
    pitch_alter(song.measures)
    attach_text(song, systems, bands, gl, chord_data, labels)
    check_lengths(song)
    return song


def repair_tied(song, i, m):
    """A head that only continues a tie is printed without its flag (a tied sixteenth that goes on as an eighth): if the measure is
    too long by what the head's value is too large, the head takes the smaller value."""
    full = bar_length(m.ts_eff)
    excess = m.length - full
    if excess <= 0:
        return
    for e in m.events:
        if e.kind == 'note' and e.tie_stop and not e.dots and not e.tuplet and e.base - excess in TYPES:
            e.base -= excess
            m.length = full
            song.log.append(f'song {song.number}: measure {i + 1}: the tied note at x={e.x:.0f} is a {TYPES[e.base]} (printed without flag)')
            return


def check_lengths(song):
    """A measure is right if it is a full bar; a short one must pair with the next or the previous one (a measure cut by a
    system break, a pickup measure and its end); the first and the last may be short."""
    ms = song.measures
    for i, m in enumerate(ms):
        full = bar_length(m.ts_eff)
        if m.length == full or i == 0 or i == len(ms) - 1:
            continue
        prev_ok = ms[i - 1].length + m.length == full
        next_ok = m.length + ms[i + 1].length == full
        pickup_ok = m.length + ms[0].length == full and ms[0].length < full     # the end of a repeated section completes the pickup
        if not (prev_ok or next_ok or pickup_ok):
            m.ok = False
            song.log.append(f'song {song.number}: measure {i + 1} (system {m.system + 1}) has {m.length} quarters, a bar has {full}')


VOLTA = re.compile(r'^\d+\.([\s,]*\d+\.)*$')
VOLTA_ABOVE = 35.0         # a volta bracket lies at most this far above the top line of its staff
VOLTA_TEXT_DY = (2.0, 14.0)   # the baseline of a volta's number lies this far below its bracket
VOLTA_TEXT_DX = 4.0        # ... and its first glyph at most this far right of the bracket's left end
VOLTA_GAP = 3.0            # glyphs of a volta number further apart than this end it (the chord symbol that follows)


def _volta_text(near, x0):
    """The number text ('1.', '1.2.') of the glyphs `near` [(x, glyph)] under a bracket starting at `x0`; it ends at the first glyph
    that is too far from the bracket or the previous glyph, or is not part of a number."""
    text, last = '', None
    for x, g in near:
        first_too_far = last is None and x > x0 + VOLTA_TEXT_DX
        if first_too_far or (last is not None and x - last > VOLTA_GAP) or g['char'] not in '0123456789.,':
            break
        text += g['char']
        last = x + g['box'][2]
    return text


def volta_marks(gl, hbars):
    """[(numbers, x0, x1)] of the volta brackets `hbars` [(x0, x1, y)] that have their number ('1.', '2.', '1.2.') under their
    left end. The number is found by its position, not by the chord rows: it can stand inside a row of capo shapes (song 153),
    and a bracket without a number under it (a lyric extender, a line of something else) is no volta."""
    out = []
    for x0, x1, y in hbars:
        near = sorted(((x, g) for x, gy, g in gl if g['kind'] == 'text' and VOLTA_TEXT_DY[0] < gy - y < VOLTA_TEXT_DY[1]
                       and x0 - 1 <= x <= x1), key=lambda t: t[0])
        text = _volta_text(near, x0)
        nums = [int(v) for v in re.findall(r'\d+', text)]
        if nums:
            out.append((nums, x0, x1))
    return out


def skeleton(text):
    """Letters of a text without accents and case (what a bold italic row is matched to its label by)."""
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if c.isalpha() and not unicodedata.combining(c))


def section_labels(paragraphs):
    """The section words of a song's jwpub paragraphs ('(REFRÉN)' -> 'Refrén'), without repeats, in order."""
    out = []
    for pid, text in (paragraphs or {}).items():
        t = text.replace(' ', ' ').strip()
        m = re.fullmatch(r'\(([^()]*)\)', t)
        if pid > 3 and m and not re.match(r'(Lásd|See|Siehe|Vgl)', m.group(1)) and len(m.group(1)) < 20:
            label = m.group(1).capitalize()
            if label not in out:
                out.append(label)
    return out


def is_subsequence(small, big):
    it = iter(big)
    return all(c in it for c in small)


def _spaced_text(row):
    """The characters of a glyph row [(x, e)] as text, a space where the gap between two glyphs is wide."""
    s, last = '', None
    for x, e in row:
        if last is not None and x + e['box'][0] - last > 1.6:
            s += ' '
        s += e['char']
        last = x + e['box'][2]
    return s


def _direction_label(row, letters, labels):
    """The text of a direction row: the section label its letters are a subsequence of, else the row's own text."""
    sk = skeleton(''.join(e['char'] for _, e in letters))
    label = next((l for l in labels if is_subsequence(sk, skeleton(l)) and len(sk) >= 0.6 * len(skeleton(l))), None)
    return _spaced_text(row) if label is None else label


def direction_rows(svg_glyphs, bands, labels):
    """[(band index, x, text)] of the bold italic words above the staves (a section label such as 'Refrén', '1. versszak'). The
    glyphs of this font are labelled by a guess, so a row that is a section label (its letters a subsequence of the label's) is
    written as the label itself, taken from the jwpub."""
    text = [(x, y, e) for x, y, e in svg_glyphs if e['kind'] == 'text' and 'BoldItalic' in (e['font'] or '')
            and e['char'] not in lt.ACCENT_MARKS and any(b[0] - 25 < y < b[0] for b in bands)]
    out = []
    for y, row in lt.text_rows(text).items():
        letters = [(x, e) for x, e in row if e['char'].isalpha()]
        if len(letters) < 3:
            continue
        bi = next(i for i, b in enumerate(bands) if b[0] > y)
        out.append((bi, row[0][0], _direction_label(row, letters, labels)))
    return out


def measure_at(ms, x):
    return next((m for m in ms if m.x0 <= x + 1 < m.x1), ms[-1])


def start_groups(lines):
    """The lyric rows [(y, syllables)] of a system grouped by their start x: rows that start within `VERSE_START_TOL` of each other."""
    groups = []
    for row in sorted(lines, key=lambda r: r[1][0][1]):
        if groups and row[1][0][1] - groups[-1][-1][1][0][1] < VERSE_START_TOL:
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def assign_verses(lines, nverses):
    """[(y, syllables, [verse numbers])] of the lyric rows [(y, syllables)] of one system. A system with the verse rows (one per
    verse, the same start on the left) numbers them 1..n by their order; a row that starts far from them is a refrain printed once
    (it belongs to all verses), and so is every row of a system with fewer rows than verses."""
    allv = list(range(1, nverses + 1))
    if len(lines) < nverses or nverses < 2:
        return [(y, syls, allv) for y, syls in lines]
    groups = start_groups(lines)
    verse_rows = next((g for g in groups if len(g) == nverses), sorted(lines)[:nverses])
    out = []
    for row in sorted(lines):
        k = next((i for i, v in enumerate(sorted(verse_rows)) if v is row), None)
        out.append((row[0], row[1], [k + 1] if k is not None else allv))
    return out


def _syllable_position(prev_joined, joined):
    """The MusicXML syllabic value from whether the previous and this syllable are joined to their neighbour."""
    if prev_joined:
        return 'middle' if joined else 'end'
    return 'begin' if joined else 'single'


def _place_lyric_row(song, bi, notes, y, syls, verses):
    """Put one lyric row's syllables on the notes of a system (for each verse number); log a row that does not fit."""
    put = place_syllables(syls, notes)
    if put is None:
        song.log.append(f'song {song.number}: system {bi + 1} row at y={y:.0f}: {len(syls)} syllables for {len(notes)} notes')
        return
    prev_joined = False
    for (text, x0, x1, joined), j in zip(syls, put):
        dx = min(abs((x0 + x1) / 2 - (notes[j].x + notes[j].right) / 2), abs(x0 - notes[j].x))
        if dx > FAR_SYLLABLE:
            song.log.append(f'song {song.number}: system {bi + 1} row at y={y:.0f}: {text!r} is {dx:.0f} away from its note')
        syl = _syllable_position(prev_joined, joined)
        prev_joined = joined
        for v in verses:
            notes[j].lyrics[v] = (text, syl)


def _place_chord_rows(song, ms, rows_):
    """Chord symbols (the last row sounds, the others are shapes) and the capo words of a system's chord rows onto its measures."""
    for r, (y, symbols, words) in enumerate(rows_):
        sounding = r == len(rows_) - 1
        for sym, x in symbols:
            m = next((m for m in ms if m.x0 <= x + 1 < m.x1), ms[-1])
            (m.chords if sounding else m.texts).append((x, norm_chord(sym, song.german) if sounding
                                                        else 'shape ' + norm_chord(sym, song.german)))
        if words and not VOLTA.match(words.replace(' ', '')):    # a volta number is read with its bracket (volta_marks)
            fret = re.search(r'\d+', words)              # 'Kápó a 3. érintőn' / 'Capo fret 3' / 'Capo 3. Bund'
            measure_at(ms, symbols[0][1]).texts.append((symbols[0][1] - 1, f'Capo {fret.group(0)}' if fret else words))


def _rows_by_system(gl, bands):
    """{system index: [(y, syllables)]} of the lyric rows of a page."""
    per_system = {}
    for y, syls in lyric_lines(gl, bands):
        bi = max(i for i, b in enumerate(bands) if b[1] < y)
        per_system.setdefault(bi, []).append((y, syls))
    return per_system


def _chords_by_system(chord_data, bands):
    """{system index (None below the last band): [chord row]} of the chord rows of a page."""
    by_system = {}
    for row in chord_data:
        by_system.setdefault(next((i for i, b in enumerate(bands) if b[0] > row[0]), None), []).append(row)
    return by_system


def _attach_directions(systems, gl, bands, labels):
    """The direction labels (D.C., Fine, ...) onto the measures of their systems."""
    for bi, x, label in direction_rows(gl, bands, labels):
        ms = next((ms for ms, info, band in systems if ms[0].system == bi), None)
        if ms:
            measure_at(ms, x).texts.append((x, label))


def attach_text(song, systems, bands, gl, chord_data, labels):
    """Lyric syllables and chord symbols onto the events."""
    per_system = _rows_by_system(gl, bands)
    # the verses are the most rows that start together in one system; a refrain is printed once (one row) and belongs to all of them,
    # a system where the refrain starts has the verse rows and the first line of the refrain below them
    song.verses = max((max(len(g) for g in start_groups(rows)) for rows in per_system.values()), default=0)
    by_system = _chords_by_system(chord_data, bands)
    for ms, info, band in systems:
        bi = ms[0].system
        notes = [e for m in ms for e in m.events if e.kind == 'note']
        for y, syls, verses in assign_verses(per_system.get(bi, []), song.verses):
            _place_lyric_row(song, bi, notes, y, syls, verses)
        _place_chord_rows(song, ms, sorted(by_system.get(bi, [])))
        for nums, x0, x1 in volta_marks(gl, info['hbars']):
            measure_at(ms, x0 + 2).volta = (nums, x1)
    _attach_directions(systems, gl, bands, labels)


# ------------------------------------------------------------------------------------------------ MusicXML

TYPES = {Fr(4): 'whole', Fr(2): 'half', Fr(1): 'quarter', Fr(1, 2): 'eighth', Fr(1, 4): '16th', Fr(1, 8): '32nd'}


def m21_duration(e, full=None):
    """The music21 duration of an event; `full` (the bar length) is only needed for a whole-measure rest."""
    if e.kind == 'rest' and e.char == '∑':
        d = duration.Duration(quarterLength=float(full))
        return d
    d = duration.Duration(TYPES[e.base])
    d.dots = e.dots
    if e.tuplet:
        d.appendTuplet(duration.Tuplet(e.tuplet[0], e.tuplet[1], durationNormal=TYPES[e.base]))
    return d


def _beamable(e):
    """Whether an event hangs on a beam: a stemmed note shorter than a quarter (a rest never does)."""
    return e.kind != 'rest' and e.group and e.base < 1


def _beam_groups(events):
    """The runs [events] of neighbouring beamable events that share a beam polygon, two or more long."""
    groups, cur = [], []
    for e in events:
        if _beamable(e) and (not cur or cur[-1].group & e.group):
            cur.append(e)
            continue
        if len(cur) > 1:
            groups.append(cur)
        cur = [e] if _beamable(e) else []
    if len(cur) > 1:
        groups.append(cur)
    return groups


def _second_beam(g, i):
    """The second beam entry of the sixteenth (or shorter) at index i of a beam group."""
    prev16 = i > 0 and g[i - 1].base <= Fr(1, 4)
    next16 = i < len(g) - 1 and g[i + 1].base <= Fr(1, 4)
    if prev16 and next16:
        return ('continue', None)
    if next16:
        return ('start', None)
    if prev16:
        return ('stop', None)
    return ('partial', 'right' if i == 0 else 'left')


def set_beams(events):
    """Beams on the music21 notes of a measure: neighbouring stemmed notes that hang on one beam polygon are a group (a second beam
    for the sixteenths)."""
    for g in _beam_groups(events):
        for i, e in enumerate(g):
            e.m21.beams = m21beam.Beams()
            if i == 0:
                beam_type = 'start'
            elif i == len(g) - 1:
                beam_type = 'stop'
            else:
                beam_type = 'continue'
            e.m21.beams.append(beam_type)
            if e.base <= Fr(1, 4):
                e.m21.beams.append(*_second_beam(g, i))


def _m21_head(m, i, prev_system):
    """The first-measure / system-break / key / time signature objects at the start of a measure (i = its index)."""
    out = []
    if i == 0 or m.system != prev_system:
        out.append(layout.SystemLayout(isNew=True))
    if i == 0:
        out.append(clef.TrebleClef())
    if m.key is not None:
        out.append(key.KeySignature(m.key))
    if m.ts is not None:
        out.append(meter.TimeSignature(f'{m.ts[0]}/{m.ts[1]}'))
    return out


def _m21_barlines(mm, m, verses):
    """The repeat / double / final barlines of a measure."""
    if m.left_bar == 'start-repeat':
        mm.leftBarline = bar.Repeat(direction='start')
    if m.right_bar == 'end-repeat':
        mm.rightBarline = bar.Repeat(direction='end', times=max(2, verses))
    elif m.right_bar == 'double':
        mm.rightBarline = bar.Barline('double')
    elif m.right_bar == 'final':
        mm.rightBarline = bar.Barline('final')


def _m21_note(e):
    """The music21 note of a pitched event: pitch with its shown accidental, duration, tie, stem and lyrics."""
    el = note.Note(sx.m21_pitch_name(e.dia, e.alter))
    if e.acc is not None:
        el.pitch.accidental = {-1: 'flat', 0: 'natural', 1: 'sharp'}[e.acc]
        el.pitch.accidental.displayStatus = True
    elif el.pitch.accidental is not None:
        el.pitch.accidental.displayStatus = False
    el.duration = m21_duration(e)
    if e.tie_start or e.tie_stop:
        if e.tie_start and e.tie_stop:
            tie_type = 'continue'
        elif e.tie_start:
            tie_type = 'start'
        else:
            tie_type = 'stop'
        el.tie = tie.Tie(tie_type)
    if e.stem:
        el.stemDirection = 'up' if e.stem[2] else 'down'
    for v in sorted(e.lyrics):
        text, syl = e.lyrics[v]
        el.lyrics.append(note.Lyric(text=text, number=v, syllabic=syl, applyRaw=True))
    return el


def _m21_element(mm, e, t, full, slash_run):
    """The music21 element of an event placed at offset t of measure mm (the slash marks go into mm too)."""
    if e.kind == 'rest':
        el = note.Rest()
        el.duration = m21_duration(e, full)
        if e.char == '∑':
            el.fullMeasure = True
    elif e.kind == 'slash':
        el = note.Rest()
        el.duration = m21_duration(e)
        if not slash_run:
            mm.insert(float(t), expressions.TextExpression('slashes'))
        mm.insert(float(t), expressions.TextExpression('slash'))          # one per slash: the strum of the rhythm part
    else:
        el = _m21_note(e)
    if e.fermata:
        el.expressions.append(expressions.Fermata())
    return el


def _m21_events(mm, m, full):
    """Put the events of a measure into mm as music21 elements (setting `onset` and `m21` of each event)."""
    t = Fr(0)
    slash_run = False
    for e in m.events:
        el = _m21_element(mm, e, t, full, slash_run)
        slash_run = e.kind == 'slash'
        e.onset, e.m21 = t, el
        mm.insert(t, el)        # music21 keeps a triplet offset as a Fraction and turns the others into floats
        t += event_length(e, full)


def _m21_texts(mm, m):
    """The chord symbols and the text expressions of a measure, each at the onset of the nearest event."""
    def onset_at(x):
        ev = min(m.events, key=lambda e: abs(e.x - x), default=None)
        return float(ev.onset) if ev is not None else 0.0
    for x, text in m.chords:
        cs = sx.make_chord_symbol(text)
        if cs is None or isinstance(cs, tuple):
            continue
        cs.writeAsChord = False
        mm.insert(onset_at(x), cs)
    for x, text in m.texts:
        te = expressions.TextExpression(text)
        te.placement = 'above'
        mm.insert(onset_at(x), te)


def _m21_measure(song, i):
    """The music21 measure of song.measures[i]."""
    m = song.measures[i]
    mm = stream.Measure(number=i + 1)
    for obj in _m21_head(m, i, song.measures[i - 1].system if i else None):
        mm.insert(0, obj)
    full = bar_length(m.ts_eff)
    _m21_barlines(mm, m, song.verses)
    _m21_events(mm, m, full)
    _m21_texts(mm, m)
    set_beams(m.events)
    if m.events and i == 0 and m.length < full:
        mm.paddingLeft = float(full - m.length)
    return mm


def _volta_span(measures, i, m):
    """The indices of the measures under the volta bracket that starts at measures[i]: up to the next volta, the end of the
    system or the bracket's end x."""
    x_end = m.volta[1]
    j = i + 1
    while j < len(measures) and measures[j].system == m.system and measures[j].x0 < x_end - 3 and not measures[j].volta:
        j += 1
    return list(range(i, j))


def _m21_voltas(song, part, measures21):
    """The repeat brackets of the voltas onto the part."""
    i = 0
    while i < len(song.measures):
        m = song.measures[i]
        if not m.volta:
            i += 1
            continue
        span = _volta_span(song.measures, i, m)
        part.insert(0, spanner.RepeatBracket([measures21[k] for k in span], number=','.join(str(n) for n in m.volta[0])))
        i = span[-1] + 1


def build_m21(song):
    sc = stream.Score()
    md = metadata.Metadata()
    md.title = song.title
    md.number = str(song.number)
    md.movementName = f'{song.number}. {song.title}'
    sc.metadata = md
    part = stream.Part(id='Melody')
    measures21 = []
    for i in range(len(song.measures)):
        mm = _m21_measure(song, i)
        part.append(mm)
        measures21.append(mm)
    _m21_voltas(song, part, measures21)
    sc.insert(0, part)
    return sc


def reconcile_chords(song, ref):
    """Takes the chord symbols of the English edition `ref` (a `Song` with the same measures) where this Hungarian song prints another
    note name: the Hungarian jwpub is not consistent with its German names (a `B` that stands for B natural, a `G/B` where the English
    edition has `G/B` natural), the English one is. The number of changes is logged, and so is every measure where the two editions
    have a different number of chords, capo shapes or volta brackets: the same music printed twice, so a difference is a misread
    row (song 153: a volta number inside the row of capo shapes dropped the whole row)."""
    changed = 0
    for i, (m, r) in enumerate(zip(song.measures, ref.measures)):
        counts = [(len(x.chords), sum(t.startswith('shape ') for _, t in x.texts), bool(x.volta)) for x in (m, r)]
        if counts[0] != counts[1]:
            song.log.append(f'song {song.number}: measure {i + 1}: (chords, capo shapes, volta) {counts[0]}, the English edition '
                            f'{counts[1]}')
        if len(m.chords) == len(r.chords):
            for k, ((x, a), (_, b)) in enumerate(zip(m.chords, r.chords)):
                if a != b:
                    m.chords[k] = (x, b)
                    changed += 1
                    song.log.append(f'song {song.number}: measure {i + 1}: chord {a} read as {b} (the English edition)')
    return changed


def extract(lang, out, songs=None, data=None, review=None):
    """Writes the lead sheets of the jwpub of `lang` as MusicXML into `out` and returns the report. With `review` (a folder) the
    pictures of tools/leadsheet_review.py are written there as well."""
    data = Path(data) if data else Path(__file__).resolve().parent.parent / 'data'
    dic = json.loads(svg_lead.catalogue_path(data).read_text(encoding='utf-8'))
    jw = data / 'jwpub' / f'sjj_{lang}.jwpub'
    svgs = ss.jwpub_svgs(jw)
    from sjjrs import webtext
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    english_jwpub = data / 'jwpub' / 'sjj_E.jwpub'
    english = ss.jwpub_svgs(english_jwpub) if lang == 'H' and english_jwpub.exists() else None
    report, shown = [], []
    for n in sorted(svgs):
        if n < 152 or (songs and n not in songs):
            continue
        labels = section_labels(webtext.load(data, lang, n))
        song = build_song(svgs[n], dic, n, labels)
        if lang == 'H' and english is not None:
            reconcile_chords(song, build_song(english[n], dic, n))
        fn = out / f'{n:03d}_{sx.safe_name(song.title)}.musicxml'
        build_m21(song).write('musicxml', fp=str(fn), makeNotation=False)
        bad = [i + 1 for i, m in enumerate(song.measures) if not m.ok]
        report.append({'number': n, 'title': song.title, 'file': fn.name, 'measures': len(song.measures), 'verses': song.verses,
                       'doubtful_measures': bad, 'log': song.log})
        if review:
            import leadsheet_review
            shown.append((song, leadsheet_review.render_song(svgs[n], song, Path(review) / f'{n:03d}')))
        print(f'{n} {song.title[:40]:40s} m={len(song.measures):3d} bad={bad} verses={song.verses}')
    if review:
        leadsheet_review.write_index(review, shown)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--lang', default='H')
    ap.add_argument('--songs', nargs='*', type=int)
    ap.add_argument('--review', help='folder for the pictures of what was read (tools/leadsheet_review.py)')
    a = ap.parse_args(argv)
    report = extract(a.lang, a.out, a.songs, review=a.review)
    (Path(a.out) / 'report_lead.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
