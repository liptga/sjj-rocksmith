"""Rhythm solving of one measure: voice splitting and the staff, x-map and column solvers
(`solve_staff`, `xmap_solve`, `column_solve`, `solve_measure`)."""
from collections import defaultdict
from fractions import Fraction as Fr


def voice_split(evs):
    """Hypothesis B: voice 1 = stems up + raised rests, voice 2 = stems down + lowered rests."""
    v1, v2, amb = [], [], []
    for e in evs:
        if e.is_rest:
            if e.rest_y <= -1.25:
                v1.append(e)
            elif e.rest_y >= 1.25:
                v2.append(e)
            else:
                amb.append(e)
        elif e.up is None:
            amb.append(e)
        elif e.up:
            v1.append(e)
        else:
            v2.append(e)
    return v1, v2, amb


def seq(evs, anchors=None):
    """Sequential onsets in x order. With anchors [(x, onset)], an event that sits in the same
    column as an anchor with a later onset jumps there (a hidden rest / gap in this voice)."""
    t, out, gaps = Fr(0), [], 0
    for e in sorted(evs, key=lambda e: e.x):
        if anchors:
            # same column, or the column next to it when the notehead was pushed sideways by a
            # second/unison collision with the other voice
            same = [a for a in anchors if a[1] > t and
                    (abs(a[0] - e.x) < 1.3 or abs((e.x - a[0]) - a[2]) < 1.5 or abs((a[0] - e.x) - e.width) < 1.5)]
            if same:
                t = min(same, key=lambda a, e=e: (abs(a[0] - e.x) >= 1.3, a[1]))[1]
                gaps += 1
        out.append((e, t))
        t += e.dur if not e.whole_measure else Fr(0)
    return out, t, gaps


def check_xorder(assign):
    """assign: list of (event, onset). Count inconsistencies between x order and time order."""
    bad = 0
    items = sorted(assign, key=lambda p: p[0].x)
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (a, ta), (b, tb) = items[i], items[j]
            dx = b.x - a.x
            if ta == tb:
                if dx > a.width + 3.0:
                    bad += 1
            elif ta > tb and dx > a.width + 0.6:
                bad += 1
            elif ta < tb and dx < 0.6 and a.staff == b.staff:
                bad += 1
    return bad


def _staff_candidate_b(v1, v2, amb, ext_anchors, mask):
    """One candidate of hypothesis B for one assignment `mask` of the ambiguous events (None when a voice is
    empty): (cost, 'B', assign, L)."""
    w1 = v1 + [e for e, mk in zip(amb, mask) if mk == 1]
    w2 = v2 + [e for e, mk in zip(amb, mask) if mk == 2] + amb[6:]
    if not w1 or not w2:
        return None
    p1, L1, _ = seq(w1)
    p2, L2, _ = seq(w2)
    # the longer voice is the reference; the other may contain hidden rests
    if L1 >= L2:
        ref, oth, refv, othv = p1, w2, 1, 2
    else:
        ref, oth, refv, othv = p2, w1, 2, 1
    anchors = [(e.x, t, e.width) for e, t in ref] + (ext_anchors or [])
    po, len_oth, gaps = seq(oth, anchors)
    len_ref = max(L1, L2)
    assign = {e: (refv, t) for e, t in ref}
    assign.update({e: (othv, t) for e, t in po})
    bad = check_xorder([(e, t) for e, (v, t) in assign.items()])
    cost = bad * 10 + gaps * 2 + (0 if len_oth == len_ref else 4) + 1
    if len_oth > len_ref:
        cost += 20
    return (cost, 'B', assign, max(len_ref, len_oth))


def _staff_solution_b(evs, distinct, ext_anchors):
    """B: two voices by stem direction / rest height; ambiguous items tried both ways. The cheapest
    candidate or None."""
    import itertools
    v1, v2, amb = voice_split(evs)
    if distinct and not (v1 or v2):
        return None         # only ambiguous items, well apart: one voice (A); a single stem direction gives no candidate
    best = None
    amb = sorted(amb, key=lambda e: e.x)
    for mask in itertools.product((1, 2), repeat=min(len(amb), 6)):
        cand = _staff_candidate_b(v1, v2, amb, ext_anchors, mask)
        if cand is not None and (best is None or cand[0] < best[0]):
            best = cand
    return best


def solve_staff(evs, hw, ext_anchors=None):
    """Candidate solutions for one staff of one measure: (cost, label, {event: (voice, onset)}, L)."""
    sols = []
    if not evs:
        return [(0, 'empty', {}, None)]
    xs = sorted(e.x for e in evs)
    distinct = all(xs[i + 1] - xs[i] > 0.6 * hw for i in range(len(xs) - 1))
    wm = [e for e in evs if e.whole_measure]
    if wm and len(evs) == 1:
        return [(0, 'W', {wm[0]: (1, Fr(0))}, None)]
    # A: one voice
    if distinct:
        a, L, gaps = seq(evs, ext_anchors)
        sols.append((check_xorder(a) * 10 + gaps * 2, 'A', {e: (1, t) for e, t in a}, L))
    best = _staff_solution_b(evs, distinct, ext_anchors)
    if best:
        sols.append(best)
    return sols or [(99, 'none', {}, None)]


def _x_columns(evs, gap):
    """Events (in x order) grouped into columns [x of the first, [events]]; a new column starts when the x
    distance to the column's first event is `gap` or more."""
    cols = []
    for e in sorted(evs, key=lambda e: e.x):
        if cols and e.x - cols[-1][0] < gap:
            cols[-1][1].append(e)
        else:
            cols.append([e.x, [e]])
    return cols


def xmap_solve(evs_all):
    """Hypothesis C: timing from x-alignment across both staves (min-end simulation)."""
    cols = _x_columns(evs_all, 1.2)
    t = Fr(0)
    active = []
    assign = {}
    for i, (x, ces) in enumerate(cols):
        if i > 0:
            ends = [en for en in active if en > t]
            if not ends:
                return None
            t = min(ends)
        for e in ces:
            v1 = 1 if (e.up or (e.is_rest and e.rest_y < 1.25) or e.up is None) else 2
            assign[e] = (v1, t)
            active.append(t + e.dur)
    L = max(active) if active else Fr(0)
    return assign, L


def _x_groups(norm):
    """Group events into x-columns: [x of the first event, [events]]."""
    cols = []
    for e in sorted(norm, key=lambda e: e.x):
        if cols and e.x - cols[-1][0] < 1.3:
            cols[-1][1].append(e)
        else:
            cols.append([e.x, [e]])
    return cols


def _is_sideways_collision(cur, prev):
    """Evidence of a sideways collision: same staff, opposite stems, a 2nd/unison apart."""
    return any(
        e.staff == f.staff and e.heads and f.heads and e.up is not None and f.up is not None
        and e.up != f.up and min(abs(a.dia - b.dia) for a in e.heads for b in f.heads) <= 1
        for e in cur for f in prev)


def _column_options(cols, k, ts):
    """The (onset, penalty) options for column k given the onsets ts of the earlier columns."""
    tk = ts[-1]
    wl = max(e.width for e in cols[k - 1][1])
    ends = sorted({ts[i] + e.dur for i in range(k) for e in cols[i][1]})
    cands = [en for en in ends if en > tk][:5]
    opts = []
    gapx = cols[k][0] - cols[k - 1][0]
    coll = gapx < wl + 3.0 and _is_sideways_collision(cols[k][1], cols[k - 1][1])
    extra = 1.5 if coll else 0
    if gapx < wl + 3.0:
        opts.append((tk, 0.0 if coll else 0.6))
    elif gapx < wl + 7.5 and any(e.dots for e in cols[k - 1][1]):
        opts.append((tk, 1.2))          # pushed right past an augmentation dot
    for en in cands:
        pen = 2 * sum(1 for i in range(k) for e in cols[i][1] if tk < ts[i] + e.dur < en)
        opts.append((en, pen + extra))
    # a voice may also enter after a hidden rest at a beat where nothing ends
    first_end = cands[0]            # never empty: the previous column's events end after tk
    for q in (Fr(1, 2), Fr(1)):
        t2 = (tk // q + 1) * q
        if t2 < first_end:                # t2 > tk: the next multiple of q
            opts.append((t2, 2.5 + extra))
    return opts


def _beam_total(cost, ts, cols, ts_len, edge):
    """Final cost and end time L of one finished beam."""
    ends = [ts[i] + e.dur for i in range(len(cols)) for e in cols[i][1]]
    L = max(ends)
    c = cost + 2 * sum(1 for en in ends if ts[-1] < en < L)
    if L > ts_len:
        c += 12
    elif L < ts_len:
        c += 0.5 if edge else 12
    return c, L


def column_solve(evs, ts_len, edge):
    """Hypothesis D: onsets for x-columns by beam search. Each new column starts when some
    earlier note/rest ends; skipping an end (a hidden rest) costs 1; a column may share the
    previous column's time when it is a sideways-displaced collision (cost 0.6)."""
    norm = [e for e in evs if not e.whole_measure]
    if not norm:
        return None
    cols = _x_groups(norm)
    K = len(cols)
    beams = [(0.0, [Fr(0)])]
    for k in range(1, K):
        new = []
        for cost, ts in beams:
            for t, pen in _column_options(cols, k, ts):
                new.append((cost + pen, ts + [t]))
        new.sort(key=lambda b: b[0])
        beams = new[:80]
    best = None
    for cost, ts in beams:
        c, L = _beam_total(cost, ts, cols, ts_len, edge)
        if best is None or c < best[0]:
            best = (c, ts, L)
    c, ts, L = best
    onsets = {}
    for (x, ces), t in zip(cols, ts):
        for e in ces:
            onsets[e] = t
    return c, onsets, L


_VOICE_PREFS = ((1, 2, 3, 4), (2, 3, 1, 4), (3, 4, 2, 1))      # voice preference of the 1st, 2nd, 3rd+ event of an onset


def assign_voices(evs):
    """Voices by continuity: at each onset the highest event prefers voice 1; an event continues
    a voice that ends exactly at its onset when possible, otherwise it takes a free voice."""
    out = {}
    for stf in (0, 1):
        se = [e for e in evs if e.staff == stf]
        last = {}
        by_on = defaultdict(list)
        for e in se:
            by_on[e.onset].append(e)
        for on in sorted(by_on):
            grp = sorted(by_on[on], key=lambda e: -_pitch_rank(e))
            for i, e in enumerate(grp):
                # from the 4th event on at most one of the voices 1-4 is left, so the order no longer matters
                pref = _VOICE_PREFS[min(i, len(_VOICE_PREFS) - 1)]
                # a voice taken by an earlier event of this group has last > on, so it is not free
                free = [v for v in pref if last.get(v, Fr(0)) <= on]
                v = next((u for u in free if last.get(u) == on), free[0] if free else 5)     # exact continuation first
                last[v] = on + e.dur
                out[e] = v
    return out


def _place_event(m, e, ends):
    """Put event e into its own voice or the first free one (or merge it into an identical
    note); returns False when no voice takes it."""
    v = e.voice
    for vv in [v] + [x for x in (1, 2, 3, 4) if x != v]:
        lst = ends[vv]
        clash = [p for p in lst if p[0] < e.onset + e.dur and e.onset < p[1]]
        if not clash:
            e.voice = vv
            lst.append((e.onset, e.onset + e.dur, e))
            return True
        if vv == v and len(clash) == 1:
            k = clash[0][2]
            if (not k.is_rest and not e.is_rest and k.onset == e.onset and k.dur == e.dur):
                k.heads += e.heads
                for h in e.heads:
                    h.ev = k
                m.events.remove(e)
                return True
    return False


def sanitize_voices(m):
    """Within each staff/voice: merge same-onset same-length notes into chords, move overlapping
    events to a free voice so every voice is a clean sequence."""
    for stf in (0, 1):
        evs = sorted([e for e in m.events if e.staff == stf and e.onset is not None],
                     key=lambda e: (e.voice, e.onset, e.x))
        ends = defaultdict(list)            # voice -> [(onset, end, event)]
        for e in evs:
            if not _place_event(m, e, ends):
                e.onset = None


def solve_measure(m, ts_len, hw, log, tag):
    lab = _solve_measure(m, ts_len, hw, log, tag)
    sanitize_voices(m)
    return lab


def _pair_cost(s0, s1, ts_len, edge):
    """Cost of combining the staff solutions s0 and s1; returns (cost, length)."""
    L0, L1 = s0[3], s1[3]
    lens = [L for L in (L0, L1) if L is not None]
    L = max(lens) if lens else ts_len
    cost = s0[0] + s1[0]
    if L0 is not None and L1 is not None and L0 != L1:
        cost += 30
    if L > ts_len:
        cost += 12
    elif L < ts_len:
        cost += 0.5 if edge else 12
    allas = [(e, t) for e, (v, t) in list(s0[2].items()) + list(s1[2].items())]
    return cost + check_xorder(allas) * 3, L


def _combine(sols0, sols1, ts_len, edge):
    best = None
    for s0 in sols0:
        for s1 in sols1:
            cost, L = _pair_cost(s0, s1, ts_len, edge)
            if best is None or cost < best[0]:
                best = (cost, s0, s1, L)
    return best


def _second_pass(best, by, sols, ts_len, hw, edge):
    """Second pass: each staff may use the other staff's columns as time anchors; the cheaper combination wins."""
    _, s0, s1, _ = best
    a0 = [(e.x, t, e.width) for e, (v, t) in s0[2].items()]
    a1 = [(e.x, t, e.width) for e, (v, t) in s1[2].items()]
    sols2 = {0: solve_staff(by[0], hw, a1) + sols[0], 1: solve_staff(by[1], hw, a0) + sols[1]}
    b2 = _combine(sols2[0], sols2[1], ts_len, edge)
    return b2 if b2[0] < best[0] else best


def _apply_column_solution(m, d, log, tag):
    """Apply the column solver's result d = (cost, onsets, length) to the measure."""
    dc, onsets, len_d = d
    for e, t in onsets.items():
        e.onset = t
    vv = assign_voices([e for e in m.events if e.onset is not None and not e.whole_measure])
    for e, v in vv.items():
        e.voice = v
    for e in m.events:
        if e.whole_measure:
            e.base, e.onset, e.voice = len_d, Fr(0), 1
    m.length = len_d
    m.ok = dc < 3
    if not m.ok:
        log.append(f'{tag}: rhythm doubtful (D cost {dc}, L={len_d})')


def _rest_rank(rest_y):
    if rest_y < -1.2:
        return 40
    return 0 if rest_y > 1.2 else 20


def _pitch_rank(e):
    """Sort key of an event within its onset: highest head, or a rank derived from the rest's height."""
    return max(h.dia for h in e.heads) if e.heads else _rest_rank(e.rest_y)


def _xmap_cost(assign, len_c, ts_len, edge):
    """Cost of an x-map assignment: x-order violations, length mismatch and same-voice overlaps."""
    allas = [(e, t) for e, (v, t) in assign.items()]
    if len_c == ts_len:
        len_cost = 0
    elif edge and len_c < ts_len:
        len_cost = 2
    else:
        len_cost = 12
    c2 = check_xorder(allas) * 3 + len_cost
    by_voice = defaultdict(list)                    # (staff, voice) -> [(onset, event)]
    for e, (v, t) in assign.items():
        by_voice[e.staff, v].append((t, e))
    for seqv in by_voice.values():
        seqv.sort(key=lambda p: p[0])
        for (ta, ea), (tb, eb) in zip(seqv, seqv[1:]):
            if ta + ea.dur > tb:
                c2 += 5
    return c2


def _try_xmap(m, ts_len, edge, cost, log, tag):
    """Apply the x-map solution when it is cheaper than cost; True when it was applied."""
    r = xmap_solve(m.events)
    if not r:
        return False
    assign, len_c = r
    c2 = _xmap_cost(assign, len_c, ts_len, edge)
    if c2 >= cost:
        return False
    for e, (v, t) in assign.items():
        e.voice, e.onset = v, t
    m.length = len_c
    m.ok = c2 < 10
    if not m.ok:
        log.append(f'{tag}: rhythm unresolved (C cost {c2}, L={len_c})')
    return True


def _apply_staff_solutions(m, s0, s1, length, cost, label, log, tag):
    """Apply the per-staff solutions (s0, s1) of the best combination to the measure."""
    for s_ in (s0, s1):
        for e, (v, t) in s_[2].items():
            e.voice, e.onset = v, t
    for e in m.events:
        if e.whole_measure:
            e.base = length
            e.onset = Fr(0)
    m.length = length
    m.ok = cost < 5
    if not m.ok:
        log.append(f'{tag}: rhythm doubtful (cost {cost}, {label}, L={length})')


def _solve_measure(m, ts_len, hw, log, tag):
    edge = getattr(m, 'edge', True)
    by = {0: [e for e in m.events if e.staff == 0], 1: [e for e in m.events if e.staff == 1]}
    sols = {k: solve_staff(v, hw) for k, v in by.items()}
    best = _combine(sols[0], sols[1], ts_len, edge)
    if best[0] >= 10:
        best = _second_pass(best, by, sols, ts_len, hw, edge)
    cost, s0, s1, L = best
    label = s0[1] + s1[1]
    d = column_solve(m.events, ts_len, edge)
    if d is not None and (d[0] < cost or (cost >= 3 and d[0] <= cost)):
        _apply_column_solution(m, d, log, tag)
        return 'D'
    if cost >= 10 and _try_xmap(m, ts_len, edge, cost, log, tag):
        return 'C'
    _apply_staff_solutions(m, s0, s1, L, cost, label, log, tag)
    return label
