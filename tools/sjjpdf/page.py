"""The page and its systems: `Page` (glyphs, lines, beams and curves of one PDF page), the staves of a system
(`find_systems`), the key and time signatures and the bar lines / measures of a system."""
from collections import defaultdict

import pymupdf

from sjjpdf.model import KS_T_FLAT, KS_T_SHARP, Beam, Curve, Glyph, Line, Measure, Staff, System, Word
from sjjpdf.text import (dedupe_words, fix_accents, fix_lyric_typos, merge_text_runs, merge_touching,
                         split_chord_tokens, split_span_words)


class Page:
    def __init__(self, page, pno):
        self.pno = pno
        self.glyphs, self.chords, self.lyrics, self.texts, self.tuplet_nums = [], [], [], [], []
        raw = fix_accents(page.get_text('rawdict'))
        for b in raw['blocks']:
            for l in b.get('lines', []):
                for s in l['spans']:
                    self._read_span(s)
        self.texts = merge_text_runs(self.texts)
        self.lyrics = fix_lyric_typos(merge_touching(self.lyrics), self.pno, getattr(page, 'song', None))
        self.chords = dedupe_words(self.chords)
        self.hlines, self.vlines, self.beams, self.curves = [], [], [], []
        for d in page.get_drawings():
            self._read_drawing(d)

    def _read_span(self, s):
        f = s['font']
        if f.startswith(('OpusStd', 'OpusSpecial')):
            self._read_opus_glyphs(s, f)
        elif f.startswith('OpusText'):
            for w in split_span_words(s):
                self.tuplet_nums.append(w)
        elif 'PlainChords' in f:      # plain 'OpusChords' spans are overlay duplicates
            for w in split_span_words(s):
                self.chords += split_chord_tokens(w)
        elif f.startswith('WtKnollTextMedium'):
            self.lyrics += split_span_words(s, split_gap=0.85)
        else:
            self._read_plain_text(s, f)

    def _read_opus_glyphs(self, s, f):
        for c in s['chars']:
            if not c['c'].isspace():
                self.glyphs.append(Glyph(c['c'], c['origin'][0], c['origin'][1],
                                         s['size'], 'S' if 'Special' in f else 'M'))

    def _read_plain_text(self, s, f):
        txt = ''.join(c['c'] for c in s['chars']).strip()
        if txt:
            self.texts.append(Word(txt, s['bbox'][0], s['bbox'][2], s['origin'][1],
                                   f, s['size']))

    def _read_drawing(self, d):
        items, w, typ = d['items'], d.get('width') or 0, d['type']
        if typ == 'fs' and all(it[0] == 'c' for it in items) and len(items) >= 2:
            c0 = items[0]
            p0, p3 = c0[1], c0[4]
            ctrl = (c0[2].y + c0[3].y) / 2
            xa, ya, xb, yb = (p0.x, p0.y, p3.x, p3.y) if p0.x <= p3.x else (p3.x, p3.y, p0.x, p0.y)
            self.curves.append(Curve(xa, ya, xb, yb, ctrl < (ya + yb) / 2))
            return
        if typ == 'f':
            self._read_filled(items)
            return
        for it in items:
            if it[0] != 'l':
                continue
            p, q = it[1], it[2]
            if abs(p.x - q.x) < 0.02:
                self.vlines.append(Line(p.x, min(p.y, q.y), p.x, max(p.y, q.y), w))
            elif abs(p.y - q.y) < 0.02:
                self.hlines.append(Line(min(p.x, q.x), p.y, max(p.x, q.x), p.y, w))

    def _read_filled(self, items):
        """A filled shape: a beam when it is a thin parallelogram wider than 2.5 pt."""
        pts = []
        for it in items:
            if it[0] == 'l':
                pts += [it[1], it[2]]
            elif it[0] == 're':
                r = it[1]
                pts += [pymupdf.Point(r.x0, r.y0), pymupdf.Point(r.x1, r.y0),
                        pymupdf.Point(r.x1, r.y1), pymupdf.Point(r.x0, r.y1)]
        if not pts:
            return
        xs = [p.x for p in pts]
        x0, x1 = min(xs), max(xs)
        if x1 - x0 <= 2.5:
            return
        left = [p.y for p in pts if abs(p.x - x0) < 0.05]
        right = [p.y for p in pts if abs(p.x - x1) < 0.05]
        if left and right and 0.8 < max(left) - min(left) < 3.5:
            self.beams.append(Beam(x0, x1, (min(left) + max(left)) / 2,
                                   (min(right) + max(right)) / 2))




def _clef_systems(page, first_id):
    clefs = sorted([g for g in page.glyphs if g.font == 'M' and g.ch in '&?'], key=lambda g: g.y)
    systems, i = [], 0
    while i < len(clefs) - 1:
        a, b = clefs[i], clefs[i + 1]
        if a.ch == '&' and b.ch == '?' and abs(a.x - b.x) < 3:
            systems.append(System(page, Staff(a, 0), Staff(b, 1), first_id + len(systems)))
            i += 2
        else:
            i += 1
    return systems


def _staff_extent(page, st):
    """Horizontal extent of a staff from its staff lines (left unchanged when none is found)."""
    ls = [l for l in page.hlines if abs(l.y0 - st.top) < 0.6 and l.x1 - l.x0 > 60]
    if ls:
        st.x0 = min(l.x0 for l in ls)
        st.x1 = max(l.x1 for l in ls)


def find_systems(page, first_id):
    systems = _clef_systems(page, first_id)
    # vertical bands between systems
    for k, s in enumerate(systems):
        if k > 0:
            s.top = max(s.top, (systems[k - 1].st[1].bottom + s.st[0].top) / 2)
        if k + 1 < len(systems):
            s.bottom = min(s.bottom, (s.st[1].bottom + systems[k + 1].st[0].top) / 2)
    for s in systems:
        for st in s.st:
            _staff_extent(page, st)
    return systems


# ============================================================================ per-system parsing

def in_sys(s, y):
    return s.top <= y < s.bottom


def _keysig_next_natural(nat, d, off):
    """Cancelling naturals sit at the staff positions of the flats (or sharps) they cancel, in key signature order;
    a natural belonging to a notehead right behind them does not.  nat = (table, index) of the previous natural or
    None for the first one -> the (table, index) of this one, or None when it does not belong to the signature."""
    if nat is None:
        return next(((tab, i) for tab in (KS_T_FLAT, KS_T_SHARP) for i in range(7)
                     if d == tab[i] + off), None)
    tab, i = nat
    if i + 1 >= 7 or d != tab[i + 1] + off:
        return None
    return (tab, i + 1)


def _keysig_next_accidental(ch, d, off, mode, idx):
    """The (mode, idx) after one more flat / sharp of the signature, or None when this glyph is not the next one."""
    if ch == 'b' and mode in (None, 'b') and idx < 7 and d == KS_T_FLAT[idx] + off:
        return 'b', idx + 1
    if ch == '#' and mode in (None, '#') and idx < 7 and d == KS_T_SHARP[idx] + off:
        return '#', idx + 1
    return None


def _keysig_too_far(prev_x, x, start_x):
    """True when glyph x is too far from the previous signature glyph (or from start_x for the first one)."""
    if prev_x is not None:
        return x - prev_x > 8.5
    return x - start_x > 9


def _keysig_step(a, d, off, mode, idx, nat):
    """One glyph of the signature -> the new (mode, idx, nat), or None when it does not belong to it."""
    if a.ch == 'n':
        if mode is not None:
            return None
        nat = _keysig_next_natural(nat, d, off)
        return None if nat is None else (mode, idx, nat)
    step = _keysig_next_accidental(a.ch, d, off, mode, idx)
    return None if step is None else (step[0], step[1], nat)


def parse_keysig(st, accs, start_x):
    """Accidentals in canonical key-signature order starting near start_x -> (fifths, used, end_x)."""
    accs = sorted([a for a in accs if a.x >= start_x - 0.5], key=lambda a: a.x)
    used, prev_x, mode, idx, nat = [], None, None, 0, None
    off = 0 if st.cl == 'G' else -14
    for a in accs:
        if _keysig_too_far(prev_x, a.x, start_x):
            break
        state = _keysig_step(a, st.dia(a.y), off, mode, idx, nat)
        if state is None:
            break
        mode, idx, nat = state
        used.append(a)
        prev_x = a.x
    fifths = {'b': -idx, '#': idx}.get(mode, 0)
    return fifths, used, (prev_x + 4 if prev_x else start_x)


def parse_timesig(st, digits):
    """digits: glyphs of one time signature cluster -> (num, den)."""
    if any(g.ch == 'c' for g in digits):
        return (4, 4)
    if any(g.ch == 'C' for g in digits):
        return (2, 2)
    upper = sorted([g for g in digits if g.y < st.mid], key=lambda g: g.x)
    lower = sorted([g for g in digits if g.y >= st.mid], key=lambda g: g.x)
    if not upper or not lower:
        return None
    try:
        return (int(''.join(g.ch for g in upper)), int(''.join(g.ch for g in lower)))
    except ValueError:
        return None


def _bar_groups(s, page):
    """Barline segments spanning a staff, grouped into the barlines they form (a thick+thin final bar etc.)."""
    cands = []
    for l in page.vlines:
        if l.w < 0.55 or not (s.top <= (l.y0 + l.y1) / 2 < s.bottom):
            continue
        if any(l.y0 <= st.top + 0.8 and l.y1 >= st.bottom - 0.8 and l.x0 > st.x0 + 1.5 for st in s.st):
            cands.append(l)
    groups = []
    for l in sorted(cands, key=lambda l: l.x0):
        if groups and l.x0 - groups[-1][-1].x0 < 4.5:
            groups[-1].append(l)
        else:
            groups.append([l])
    return groups


def _bar_kind(thick, thin, thin_x, dl, dr):
    if thick and dl:
        return 'end-repeat'
    if thick and dr:
        return 'start-repeat'
    if thick:
        return 'heavy-light' if thin and min(l.x0 for l in thin) > thick[0].x0 else 'final'
    if len(thin_x) >= 2:
        return 'double'
    return 'regular'


def _bar_of_group(s, grp, dots):
    """(x0, x1, type) of one barline group; the repeat dots next to it are marked used."""
    x0 = min(l.x0 for l in grp)
    x1 = max(l.x0 for l in grp)
    thick = [l for l in grp if l.w > 1.5]
    thin = [l for l in grp if l.w <= 1.5]
    thin_x = sorted({round(l.x0, 1) for l in thin})
    dl = [d for d in dots if x0 - 6.5 < d.x < x0 - 0.5 and any(st.top < d.y < st.bottom for st in s.st)]
    dr = [d for d in dots if x1 + 0.5 < d.x < x1 + 6.5 and any(st.top < d.y < st.bottom for st in s.st)]
    for d in dl + dr:
        d.used = True
    return x0, x1, _bar_kind(thick, thin, thin_x, dl, dr)


def _measures_of_bars(s, bars):
    st0 = s.st[0]
    bounds = [(st0.x0, st0.x0, 'start')] + bars
    if not bars or bars[-1][1] < st0.x1 - 4:
        bounds.append((st0.x1, st0.x1, 'none'))
    measures = []
    for k in range(len(bounds) - 1):
        m = Measure(s.id, bounds[k][1], bounds[k + 1][0])
        if bounds[k][2] == 'start-repeat':
            m.left_bar = 'start-repeat'
        m.right_bar = bounds[k + 1][2] if bounds[k + 1][2] != 'start-repeat' else 'regular'
        measures.append(m)
    return measures


def _measure_at(measures, x):
    for m in measures:
        if m.x0 - 0.5 <= x < m.x1 + 0.5:
            return m
    return None


def _key_change_candidates(s, per, measures, start_used):
    """(staff idx, measure idx) -> (fifths, accidentals) of a key signature printed after a barline."""
    cand = {}
    for st in s.st:
        G = per[st.idx]
        accs = [a for a in G['b'] + G['#'] + G['n'] if id(a) not in start_used[st.idx]]
        for mi, m in enumerate(measures[1:], start=1):
            f2, used2, _ = parse_keysig(st, accs, m.x0 + 1.0)
            if not used2:
                continue
            heads_near = [h for ch in 'œ˙w' for h in G[ch] if 0 < h.x - used2[-1].x < 14]
            # only treat as key change if no notehead sits right after it at the same height
            if not any(abs(h.y - a.y) < st.sp * 0.3 for a in used2 for h in heads_near) or len(used2) >= 2:
                cand[(st.idx, mi)] = (f2, used2)
    return cand


def _key_info(s, per, measures):
    """Key signatures of the system start (ks, n_ks) and the key changes after barlines that both staves agree on."""
    # the key signature at the system start is the same on both staves; an accidental printed right
    # after it can be mistaken for one more key-signature accidental on one staff, so a staff that
    # reads more accidentals than the other one gets the smaller key signature
    ks = {st.idx: parse_keysig(st, per[st.idx]['b'] + per[st.idx]['#'] + per[st.idx]['n'],
                               st.clef_x + 0.85 * st.size) for st in s.st}
    n_ks = min(len(u) for _, u, _ in ks.values())
    start_used = {}
    for st in s.st:
        _, used, _ = ks[st.idx]
        start_used[st.idx] = {id(a) for a in used[:n_ks]}
    cand = _key_change_candidates(s, per, measures, start_used)
    key_changes = defaultdict(dict)
    for (si, mi), (f2, used2) in cand.items():
        if all((o.idx, mi) in cand and cand[(o.idx, mi)][0] == f2 and len(cand[(o.idx, mi)][1]) == len(used2)
               for o in s.st):
            key_changes[si][mi] = (f2, used2)
    return ks, n_ks, key_changes


def _apply_key_info(st, ks, n_ks, key_changes, sysinfo):
    # key signature at system start (after clef) and after barlines
    fifths, used, _ = ks[st.idx]
    if len(used) > n_ks:
        fifths, used = (n_ks if fifths > 0 else -n_ks), used[:n_ks]
    sysinfo['key'][(st.idx, 0)] = fifths
    for a in used:
        a.used = True
    for mi, (f2, used2) in key_changes.get(st.idx, {}).items():
        sysinfo['key'][(st.idx, mi)] = f2
        for a in used2:
            a.used = True


def _apply_time_sigs(st, glyph_map, measures, sysinfo):
    dig = [g for ch in '0123456789cC' for g in glyph_map[ch]]
    clusters = []
    for g in sorted(dig, key=lambda g: g.x):
        if clusters and g.x - clusters[-1][-1].x < 7:
            clusters[-1].append(g)
        else:
            clusters.append([g])
    for c in clusters:
        ts = parse_timesig(st, c)
        m = _measure_at(measures, c[0].x)
        if ts and m is not None:
            sysinfo['ts'][(st.idx, measures.index(m))] = ts
        for g in c:
            g.used = True
