"""Ties and slurs: attach the curves of a page to the note heads (`attach_curves`)."""
from sjjpdf.page import in_sys


def ev_center(e, hw):
    return e.x + hw / 2


def _try_tie_pair(ends_a, ends_b, c):
    """Tie the nearest same-pitch head pair of two different events; True when one was found."""
    for ha, ea in sorted(ends_a, key=lambda p: abs(p[0].y - c.ya)):
        for hb, eb in sorted(ends_b, key=lambda p: abs(p[0].y - c.yb)):
            if ha.dia == hb.dia and eb is not ea:
                ha.tie_start = True
                hb.tie_stop = True
                return True
    return False


def _half_tie(ends_a, ends_b, c, st, first_x, ms):
    """A tie with only one end on a note (line start / end, volta); True when handled."""
    if ends_a and not ends_b and c.xb > st.x1 - 12:
        min(ends_a, key=lambda p: abs(p[0].y - c.ya))[0].tie_start = True
        return True
    if ends_b and not ends_a and c.xa < first_x + 2:
        min(ends_b, key=lambda p: abs(p[0].y - c.yb))[0].tie_stop = True
        return True
    if ends_b and not ends_a:
        # tie into a volta from a barline: tie stop only
        hb = min(ends_b, key=lambda p: abs(p[0].y - c.yb))[0]
        if any(abs(c.xa - m.x0) < 6 for m in ms):
            hb.tie_stop = True
            return True
    return False


def _add_slur(s, evs, c, st, hw):
    """Slur: nearest events to both ends."""
    se = [e for e in evs if e.staff == st.idx]
    if not se:
        return
    ea = min(se, key=lambda e: abs(ev_center(e, hw) - c.xa) + 0.3 * min(abs(h.y - c.ya) for h in e.heads))
    eb = min(se, key=lambda e: abs(ev_center(e, hw) - c.xb) + 0.3 * min(abs(h.y - c.yb) for h in e.heads))
    if ea is not eb and (ea.onset is not None and eb.onset is not None):
        s.page.__dict__.setdefault('slurs', []).append((ea, eb))


def _attach_curve(s, ms, c, evs, heads, first_x):
    st = s.staff_of((c.ya + c.yb) / 2)
    hw = st.hw
    sh = [(h, e) for h, e in heads if e.staff == st.idx]

    def near_start(x, y):
        return [(h, e) for h, e in sh if -3.5 < x - (h.x + hw) < 2.5 and abs(h.y - y) < 1.6 * st.sp]

    def near_end(x, y):
        # a tie into a whole note ends under/over its (wider) head, up to ~3.5 pt past its left edge
        # (song 137 "kép": 3.5 pt) - with the narrow limit it became a slur and two separate notes
        return [(h, e) for h, e in sh if (-4.5 if h.kind == 'w' else -2.5) < h.x - x < 4.0
                and abs(h.y - y) < 1.6 * st.sp]

    A = near_start(c.xa, c.ya)
    B = near_end(c.xb, c.yb)
    if A and B and _try_tie_pair(A, B, c):
        return
    if _half_tie(A, B, c, st, first_x, ms):
        return
    _add_slur(s, evs, c, st, hw)


def attach_curves(sys_meta):
    for s, ms in sys_meta:
        P = s.page
        evs = [e for m in ms for e in m.events if not e.is_rest]
        heads = [(h, e) for e in evs for h in e.heads]
        first_x = min((e.x for e in evs), default=0)
        for c in P.curves:
            if in_sys(s, (c.ya + c.yb) / 2):
                _attach_curve(s, ms, c, evs, heads, first_x)
