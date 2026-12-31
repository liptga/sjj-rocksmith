"""Events of one system: stems, noteheads, flags, beams, rests, accidentals, dots, tuplets and marks
(fermatas, tenuti, arpeggios, caesuras), distributed into measures by `parse_system`."""
from collections import Counter, defaultdict
from dataclasses import replace
from fractions import Fraction as Fr

from sjjpdf.model import ACC, FLAGS, HEAD_KIND, REST_DUR, Event, Head
from sjjpdf.page import (_apply_key_info, _apply_time_sigs, _bar_groups, _bar_of_group, _key_info, _measure_at,
                         _measures_of_bars, in_sys)


def _stem_lines(s, page, st):
    """The stems of one staff: thin vertical lines, touching segments of a chord stem merged."""
    raw_st = sorted([l for l in page.vlines if l.w < 0.55 and st.x0 < l.x0 < st.x1 + 2
                     and s.top <= (l.y0 + l.y1) / 2 < s.bottom], key=lambda l: l.x0)
    xgroups = []
    for l in raw_st:
        if xgroups and l.x0 - xgroups[-1][-1].x0 < 0.15:
            xgroups[-1].append(l)
        else:
            xgroups.append([l])
    merged = []                      # chord stems are sometimes drawn as touching segments
    for grp in xgroups:
        cur = None
        for l in sorted(grp, key=lambda l: l.y0):
            if cur is not None and l.y0 <= cur.y1 + 0.6:
                cur.y1 = max(cur.y1, l.y1)
            else:
                cur = replace(l)         # a copy: its y1 grows below
                merged.append(cur)
    return [l for l in merged if l.y1 - l.y0 > 0.9 * st.sp and s.staff_of((l.y0 + l.y1) / 2) is st]


def _stem_head_matches(st, stems, heads):
    """head -> [(cost, stem, side)] for every stem a notehead could belong to."""
    tol = 1.0
    matches = defaultdict(list)
    for l in stems:
        for h in heads:
            if h.kind == 'w' or not (l.y0 - 0.75 * st.sp <= h.y <= l.y1 + 0.75 * st.sp):
                continue
            dl = abs(h.x + 5.75 * st.size / 17 - l.x0)   # head left of stem (stem up side)
            dr = abs(h.x + 0.1 - l.x0)                    # head right of stem (stem down side)
            if dl < tol:
                matches[h].append((dl, l, 'L'))
            if dr < tol:
                matches[h].append((dr, l, 'R'))
    return matches


def _stem_cost(h, st):
    """Sort key preferring a stem whose end is at this head (normal side), else the nearest."""
    def cost(mt):
        d, l, side = mt
        end_up = abs(l.y1 - h.y) < 0.8 * st.sp     # head at bottom end -> stem up
        end_dn = abs(l.y0 - h.y) < 0.8 * st.sp
        normal = (side == 'L' and end_up) or (side == 'R' and end_dn)
        inner = l.y0 + 0.3 < h.y < l.y1 - 0.3
        # the distances are quantised: a notehead shared by two voices (unison) is within a few hundredths of
        # a point of both stems, and which one wins must not depend on the last digit of a coordinate (the up
        # stem wins a tie, so the PDF and the jwpub SVG of the same page give the same notes)
        if normal:
            rank = 0
        elif inner:
            rank = 1
        else:
            rank = 2
        return (rank, round(d / 0.05), 0 if side == 'L' else 1)
    return cost


def _assign_heads_to_stems(st, stems, matches):
    """stem -> [(head, side)]."""
    stem_heads = defaultdict(list)
    for h, ms in sorted(matches.items(), key=lambda kv: (round(kv[0].x, 1), round(kv[0].y, 1))):
        for d, l, side in sorted(ms, key=_stem_cost(h, st)):
            # unison of two voices: the twin notehead belongs to the other stem
            if any(abs(o.x - h.x) < 0.4 and abs(o.y - h.y) < 0.4 for o, _ in stem_heads[l]):
                continue
            stem_heads[l].append((h, side))
            break
    # a notehead shared by two voices (unison, different stems): give the stem that got no
    # head a copy of the head sitting at its end
    for l in stems:
        if stem_heads.get(l):
            continue
        att = _heads_at_stem_end(st, l, matches)
        if att:
            stem_heads[l] = [(Head(h.g, h.kind, h.dia, h.x, h.y), side) for h, side in att]
    return stem_heads


def _heads_at_stem_end(st, l, matches):
    att = []
    for h, ms in matches.items():
        for d, l2, side in ms:
            if l2 is l and ((side == 'L' and abs(l.y1 - h.y) < 0.8 * st.sp) or
                            (side == 'R' and abs(l.y0 - h.y) < 0.8 * st.sp)):
                att.append((h, side))
    return att


def _stem_events(s, st, stem_heads):
    events = []
    for l, hs in stem_heads.items():
        ys = [h.y for h, _ in hs]
        up_score = abs(l.y1 - max(ys)) + (0 if l.y0 < min(ys) - st.sp else 5)
        dn_score = abs(l.y0 - min(ys)) + (0 if l.y1 > max(ys) + st.sp else 5)
        up = up_score <= dn_score
        normal_side = 'L' if up else 'R'
        nx = [h.x for h, side in hs if side == normal_side] or [h.x for h, _ in hs]
        anchor = min(nx)
        kinds = Counter(h.kind for h, _ in hs)
        ev = Event(st.idx, anchor, [h for h, _ in hs], up=up, stem=l,
                   base=Fr(2) if kinds.most_common(1)[0][0] == 'h' else Fr(1), sys_id=s.id)
        for h, _ in hs:
            h.ev = ev
        events.append(ev)
    return events


def _orphan_events(s, page, st, heads, log):
    """Stemless heads (whole notes, or orphan heads)."""
    events = []
    orphans = sorted([h for h in heads if h.ev is None], key=lambda h: h.x)
    for h in orphans:
        if h.ev is not None:
            continue
        grp = [o for o in orphans if o.ev is None and abs(o.x - h.x) < st.hw * 1.15 and o.kind == h.kind]
        ev = Event(st.idx, min(o.x for o in grp), grp,
                   base={'w': Fr(4), 'h': Fr(2), 'q': Fr(1)}[h.kind], sys_id=s.id)
        if h.kind != 'w':
            log.append(f'p{page.pno} sys{s.id} staff{st.idx}: stemless {h.kind} head at x={h.x:.1f}')
        for o in grp:
            o.ev = ev
        events.append(ev)
    return events


def _flag_event(st, st_events, g, dirn):
    best, bd = None, 4
    for e in st_events:
        l = e.stem
        if abs(l.x0 - g.x) > 1.5:
            continue
        tip = l.y0 if dirn == 'up' else l.y1
        dd = abs(g.y - tip) - 4 * st.size / 17
        if abs(dd) < bd:
            best, bd = e, abs(dd)
    return best


def _attach_flags(s, page, st, glyph_map, st_events, log):
    for ch in 'jJrR':
        for g in glyph_map[ch]:
            dirn, n = FLAGS[ch]
            best = _flag_event(st, st_events, g, dirn)
            if best is not None:
                best.base = best.base / (2 ** n)
                g.used = True
            else:
                log.append(f'p{page.pno} sys{s.id}: unattached flag {ch} at x={g.x:.1f}')


def _stem_beams(page, st, e):
    """(number of beams on the stem of e, (distance, id) of the nearest one)."""
    l = e.stem
    tip = l.y0 if e.up else l.y1
    nb, keyb = 0, None
    for bm in page.beams:
        if not (bm.x0 - 1.0 <= l.x0 <= bm.x1 + 1.0):
            continue
        by = bm.y_at(l.x0)
        if not (l.y0 - 2.0 <= by <= l.y1 + 2.0):
            continue
        if abs(by - tip) < 2.9 * st.sp:
            nb += 1
            if keyb is None or abs(by - tip) < keyb[0]:
                keyb = (abs(by - tip), id(bm))
    return nb, keyb


def _attach_beams(page, st, st_events):
    for e in st_events:
        nb, keyb = _stem_beams(page, st, e)
        if nb and e.base == 1:
            e.base = Fr(1, 2 ** nb)
            e.beam_key = keyb[1]
        elif nb:
            e.beam_key = keyb[1]


def _rest_events(s, st, glyph_map):
    events = []
    for ch, d in REST_DUR.items():
        for g in glyph_map[ch]:
            events.append(Event(st.idx, g.x, rest=ch, rest_y=(g.y - st.mid) / st.sp,
                                base=d if d is not None else Fr(4), whole_measure=(d is None), sys_id=s.id))
    return events


def _attach_accidentals(page, s, st, accs, heads, log):
    """Accidentals on notes: each goes to the nearest notehead right of it at the same height."""
    for a in accs:
        if a.used:
            continue
        best, bd = None, 26
        for h in heads:
            dx = h.x - a.x
            if 1.5 < dx < bd and abs(h.y - a.y) < st.sp * 0.3:
                best, bd = h, dx
        if best is None:
            log.append(f'p{page.pno} sys{s.id} staff{st.idx}: unattached accidental {a.ch} x={a.x:.1f}')
            continue
        if best.acc is None:
            best.acc = ACC[a.ch]
        a.used = True


def _parse_staff_events(s, page, st, glyph_map, accs, log):
    """Noteheads, stems, flags, beams, rests and accidentals of one staff -> its events."""
    heads = [Head(g, HEAD_KIND[ch], st.dia(g.y), g.x, g.y) for ch in 'œ˙w' for g in glyph_map[ch]]
    stems = _stem_lines(s, page, st)
    matches = _stem_head_matches(st, stems, heads)
    stem_heads = _assign_heads_to_stems(st, stems, matches)
    events = _stem_events(s, st, stem_heads)
    events += _orphan_events(s, page, st, heads, log)
    st_events = [e for e in events if e.stem is not None]
    _attach_flags(s, page, st, glyph_map, st_events, log)
    _attach_beams(page, st, st_events)
    events += _rest_events(s, st, glyph_map)
    _attach_accidentals(page, s, st, accs, heads, log)
    return events


def _dot_reach(e, d, st):
    """(right edge of the event where a dot may start, whether d is at a fitting height)."""
    if e.is_rest:
        return e.x + 0.30 * st.size, abs(d.y - (st.mid + e.rest_y * st.sp)) < 1.6 * st.sp
    right = max(h.x for h in e.heads) + st.hw
    return right, any(abs(d.y - h.y) <= 0.85 * st.sp for h in e.heads)   # voice-2 dots go below


def _dot_limit(e, d, dx, right, st, sys_events):
    if not e.is_rest and dx >= 8.5:     # (a dot 15 or more right of the event fails the limit anyway)
        # dots pushed right past a notehead of the other voice
        if any(f is not e and f.staff == e.staff and any(right - 1 < h.x < d.x and abs(h.y - d.y) < 2.5 * st.sp
                                                        for h in f.heads) for f in sys_events):
            return 15
    return 8.5


def _dot_event(d, st, sys_events, claims):
    best, bd = None, None                     # key (twin, dx): an untwinned event wins, then the nearest
    for e in sys_events:
        if e.staff != st.idx:
            continue
        right, ok_y = _dot_reach(e, d, st)
        dx = d.x - right
        # an identical dot already claimed by this event belongs to its unison twin
        twin = any(abs(o.x - d.x) < 0.3 and abs(o.y - d.y) < 0.3 for o in claims.get(e, []))
        limit = _dot_limit(e, d, dx, right, st, sys_events)
        if ok_y and -0.5 < dx < limit and (bd is None or (twin, dx) < bd):
            best, bd = e, (twin, dx)
    return best


def _assign_dots(s, dots, sys_events):
    """Augmentation dots - global nearest assignment."""
    claims = defaultdict(list)
    for d in [d for d in dots if not d.used]:
        best = _dot_event(d, s.staff_of(d.y), sys_events, claims)
        if best is not None:
            claims[best].append(d)
    for e, ds in claims.items():
        cols = sorted({round(d.x) for d in ds})
        merged = []
        for c in cols:
            if not merged or c - merged[-1] > 1:     # whole-point columns: neighbours are one dot
                merged.append(c)
        e.dots = min(2, len(merged))


def _tuplet_beam(page, w, st):
    best, bd = None, 4 * st.sp
    for bm in page.beams:
        if bm.x0 - 2 <= w.cx <= bm.x1 + 2:
            dd = abs(bm.y_at(w.cx) - w.y)
            if dd < bd:
                best, bd = bm, dd
    return best


def _tuplet_ratio(n):
    if n == 2:
        return (2, 3)
    return (n, 2 ** (n.bit_length() - 1))


def _attach_tuplets(s, page, sys_events, log):
    """Tuplets (OpusText digits over beams)."""
    for w in page.tuplet_nums:
        if not in_sys(s, w.y) or not w.text.isdigit():
            continue
        n = int(w.text)
        best = _tuplet_beam(page, w, s.staff_of(w.y))
        if best is None:
            log.append(f'p{page.pno} sys{s.id}: tuplet {n} without beam')
            continue
        ratio = _tuplet_ratio(n)
        for e in sys_events:
            if e.beam_key == id(best):
                e.tuplet = ratio


def _staff_marks(s, st, glyph_map, gl, se):
    """Fermatas, arpeggios, caesuras and tenuti of one staff, attached to the nearest event."""
    if se:
        _fermatas(st, glyph_map, se)
    _arpeggios_caesuras(s, st, gl, se)
    if se:
        _tenuti(glyph_map, se)


def _fermatas(st, glyph_map, se):
    for ch in 'Uu':
        for g in glyph_map[ch]:
            e = min(se, key=lambda e, g=g: abs((e.x + st.hw / 2) - (g.x + 0.27 * st.size)))
            e.fermata = 'above' if ch == 'U' else 'below'


def _tenuti(glyph_map, se):
    for g in glyph_map['-']:
        e = min(se, key=lambda e, g=g: abs(e.x - g.x) + abs(min(abs(h.y - g.y) for h in e.heads) if e.heads else 9))
        e.tenuto = True


def _arpeggios_caesuras(s, st, gl, se):
    arps = [g for g in gl if g.font == 'S' and g.ch == '∏' and s.staff_of(g.y) is st]
    for g in arps:
        cand = [e for e in se if not e.is_rest and 2 < e.x - g.x < 16]
        if cand:
            min(cand, key=lambda e: e.x).arpeggio = True
    for g in [g for g in gl if g.font == 'S' and g.ch == '' and s.staff_of(g.y) is st]:
        cand = [e for e in se if e.x < g.x]
        if cand:
            max(cand, key=lambda e: e.x).caesura = True


def _distribute_events(s, page, measures, sys_events, log):
    for e in sys_events:
        size = s.st[e.staff].size
        if not e.heads:
            e.width = 0.3 * size
        elif any(h.kind == 'w' for h in e.heads):
            e.width = 0.49 * size
        else:
            e.width = 0.341 * size
        m = _measure_at(measures, e.x)
        if m is None:
            log.append(f'p{page.pno} sys{s.id}: event outside measures at x={e.x:.1f}')
            continue
        m.events.append(e)


def parse_system(s, log):
    """One system's barlines, key/time signatures, noteheads, accidentals, ties/slurs and rhythm (via
    column_solve/assign_voices) into Measure objects. Key signatures: see the inline comments of
    `_key_info` for the two subtle cases found by cross-checking the two editions (songs 7, 10, 22, 47, 136) - an
    accidental right after the key signature mistaken for part of it, and cancelling naturals matched to
    the positions of the flats/sharps they cancel rather than by order alone."""
    P = s.page
    gl = [g for g in P.glyphs if in_sys(s, g.y)]
    dots = [g for g in gl if g.font == 'S' and g.ch == '™']
    bars = [_bar_of_group(s, grp, dots) for grp in _bar_groups(s, P)]
    measures = _measures_of_bars(s, bars)
    if not measures:
        return [], {}

    # per staff glyph sets
    per = {0: defaultdict(list), 1: defaultdict(list)}
    for g in gl:
        if g.used:
            continue
        per[s.staff_of(g.y).idx][g.ch].append(g)

    sysinfo = {'key': {}, 'ts': {}}
    events = []
    ks, n_ks, key_changes = _key_info(s, per, measures)
    for st in s.st:
        G = per[st.idx]
        accs = G['b'] + G['#'] + G['n']
        _apply_key_info(st, ks, n_ks, key_changes, sysinfo)
        _apply_time_sigs(st, G, measures, sysinfo)
        events += _parse_staff_events(s, P, st, G, accs, log)

    sys_events = [e for e in events if e.sys_id == s.id]
    _assign_dots(s, dots, sys_events)
    _attach_tuplets(s, P, sys_events, log)
    for st in s.st:
        _staff_marks(s, st, per[st.idx], gl, [e for e in sys_events if e.staff == st.idx])
    _distribute_events(s, P, measures, sys_events, log)
    return measures, sysinfo
