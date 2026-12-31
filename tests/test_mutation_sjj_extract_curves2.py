"""Mutation-step 209 (second round): attach_curves of tools/sjj_extract.py - exact window edges for the ends of a
tie, which head wins among several, curves that follow other curves, the bass staff and the slur's nearest events."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X


def mk_system():
    st0 = X.Staff(X.Glyph('&', 50, 100, 20, 'M'), 0)
    st1 = X.Staff(X.Glyph('?', 50, 160, 20, 'M'), 1)
    page = SimpleNamespace(curves=[], lyrics=[])
    return X.System(page, st0, st1, 0), page


def head(x, y, dia, kind='q'):
    return SimpleNamespace(x=x, y=y, dia=dia, kind=kind, tie_start=False, tie_stop=False, ev=None)


def note(x, hs, onset=0, staff=0):
    e = X.Event(staff, x, onset=Fr(onset))
    e.heads = hs
    for h in hs:
        h.ev = e
    return e


def run(s, page, curves, measures):
    page.curves = curves
    X.attach_curves([(s, measures)])


def tie_flags(dxa=0.0, dya=0.0, dxb=0.0, dyb=0.0, kind_b='q'):
    """Two notes of one pitch; the curve starts dxa right of the first head's right edge (+ half width) and
    ends dxb left of the second head's x, dya / dyb off the heads' height."""
    s, page = mk_system()
    st = s.st[0]
    ha, hb = head(100.0, 100.0, 10), head(140.0, 100.0, 10, kind=kind_b)
    m = X.Measure(0, 0, 300, events=[note(100.0, [ha]), note(140.0, [hb], onset=1)])
    run(s, page, [X.Curve(100 + st.hw + dxa, 100.0 + dya, 140.0 - dxb, 100.0 + dyb, True)], [m])
    return ha.tie_start, hb.tie_stop


@pytest.mark.parametrize('kw,tie', [
    (dict(dxa=-3.5), False), (dict(dxa=-3.4), True), (dict(dxa=2.4), True), (dict(dxa=2.5), False),
    (dict(dya=8.0), False), (dict(dya=7.9), True), (dict(dya=10.0), False),
    (dict(dxb=-3.0), False), (dict(dxb=-2.5), False), (dict(dxb=-2.4), True),
    (dict(dxb=3.9), True), (dict(dxb=4.0), False), (dict(dxb=4.5), False),
    (dict(dyb=8.0), False), (dict(dyb=7.9), True), (dict(dyb=10.0), False),
    (dict(dxb=-4.5, kind_b='w'), False), (dict(dxb=-4.4, kind_b='w'), True), (dict(dxb=-5.0, kind_b='w'), False),
    (dict(dxb=4.0, kind_b='w'), False),
])
def test_tie_window_edges(kw, tie):
    start, stop = tie_flags(**kw)
    assert (start, stop) == (tie, tie), kw


def test_tie_on_the_bass_staff():
    s, page = mk_system()
    ha, hb = head(100.0, 170.0, 3), head(140.0, 170.0, 3)
    m = X.Measure(0, 0, 300, events=[note(100.0, [ha], staff=1), note(140.0, [hb], onset=1, staff=1)])
    run(s, page, [X.Curve(100 + s.st[1].hw, 170.0, 140.0, 170.0, True)], [m])
    assert ha.tie_start
    assert hb.tie_stop
    # a curve whose ends differ in height is placed by the middle of it
    ha.tie_start = hb.tie_stop = False
    run(s, page, [X.Curve(100 + s.st[1].hw, 172.0, 140.0, 168.0, True)], [m])
    assert ha.tie_start
    assert hb.tie_stop


def test_curves_after_a_curve_are_still_handled():
    s, page = mk_system()
    st = s.st[0]
    st.x1 = 300
    hw = st.hw
    # n1 is a chord (two heads), so the head nearest to the curve end has to be chosen each time
    n1h10, n1h12 = head(100.0, 100.0, 10), head(100.0, 94.0, 12)
    n1 = note(100.0, [n1h10, n1h12])
    n2h = head(140.0, 100.0, 10)
    n2 = note(140.0, [n2h], onset=1)
    n3h20, n3h21 = head(180.0, 100.0, 20), head(180.0, 94.0, 21)
    n3 = note(180.0, [n3h20, n3h21], onset=2)
    n5h10, n5h12 = head(220.0, 100.0, 10), head(220.0, 94.0, 12)
    n5 = note(220.0, [n5h10, n5h12], onset=3)
    n6h, n7h = head(240.0, 100.0, 3), head(270.0, 100.0, 4)
    n6, n7 = note(240.0, [n6h], onset=4), note(270.0, [n7h], onset=5)
    m1 = X.Measure(0, 0, 200, events=[n1, n2, n3])
    m2 = X.Measure(0, 215, 400, events=[n5, n6, n7])
    curves = [
        X.Curve(100 + hw, 5000.0, 140.0, 5000.0, True),         # another system: ignored
        X.Curve(100 + hw, 100.0, 140.0, 100.0, True),           # tie n1 -> n2
        X.Curve(180 + hw, 100.0, 290.0, 100.0, True),           # tie running off the end of the system
        X.Curve(101.0, 100.0, 100.5, 100.0, True),              # tie coming in from before the first note
        X.Curve(212.0, 100.0, 220.0, 100.0, True),              # tie from a barline into a volta
        X.Curve(100.0, 170.0, 140.0, 170.0, True),              # bass-staff curve, no bass events at all
        X.Curve(245.0, 100.0, 270.0, 100.0, True),              # slur n6 -> n7
    ]
    run(s, page, curves, [m1, m2])
    assert n1h10.tie_start
    assert n2h.tie_stop
    assert not n1h12.tie_start
    assert n3h20.tie_start
    assert not n3h21.tie_start
    assert n1h10.tie_stop
    assert not n1h12.tie_stop  # the head nearest to the curve end
    assert n5h10.tie_stop
    assert not n5h12.tie_stop
    assert page.slurs == [(n6, n7)]


def test_tie_pairs_the_nearest_heads_first():
    s, page = mk_system()
    st = s.st[0]
    # two chords: the head nearest to each end of the curve is paired first
    a10, a12 = head(100.0, 100.0, 10), head(100.0, 94.0, 12)
    b10, b12 = head(140.0, 100.0, 10), head(140.0, 94.0, 12)
    m = X.Measure(0, 0, 300, events=[note(100.0, [a10, a12]), note(140.0, [b10, b12], onset=1)])
    run(s, page, [X.Curve(100 + st.hw, 100.0, 140.0, 100.0, True)], [m])
    assert a10.tie_start
    assert b10.tie_stop
    assert not a12.tie_start
    assert not b12.tie_stop
    # two candidates of the right pitch at the end: the nearer one is the partner
    s, page = mk_system()
    a = head(100.0, 100.0, 10)
    b1, b2 = head(140.0, 100.0, 10), head(140.0, 94.0, 10)
    m = X.Measure(0, 0, 300, events=[note(100.0, [a]), note(140.0, [b1], onset=1), note(140.0, [b2], onset=1)])
    run(s, page, [X.Curve(100 + st.hw, 100.0, 140.0, 100.0, True)], [m])
    assert a.tie_start
    assert b1.tie_stop
    assert not b2.tie_stop


def test_volta_tie_and_first_note_limits():
    def tie_stop(xa, x0, first=100.0):
        s, page = mk_system()
        hb = head(140.0, 100.0, 10)
        m = X.Measure(0, x0, 300, events=[note(first, [head(first, 100.0, 5)], onset=0), note(140.0, [hb], onset=1)])
        run(s, page, [X.Curve(xa, 100.0, 140.0, 100.0, True)], [m])
        return hb.tie_stop
    assert tie_stop(xa=101.0, x0=0.0) is True            # before the first note + 2
    assert tie_stop(xa=102.0, x0=0.0) is False
    assert tie_stop(xa=110.0, x0=104.5) is True          # 5.5 from the barline: tie stop only
    assert tie_stop(xa=110.0, x0=110.0 - 5.9) is True
    assert tie_stop(xa=110.0, x0=110.0 - 6.0) is False
    assert tie_stop(xa=110.0, x0=110.0 - 6.5) is False


@pytest.mark.parametrize('d1,y1,d2,y2,pick', [
    (2, 110.0, 6, 100.0, 0),        # 2 + 0.3 * 10 = 5 beats 6
    (4, 90.0, 6, 100.0, 1),         # 4 + 0.3 * 10 = 7 loses to 6
    (6, 100.0, 2, 100.0, 1),        # by x alone
])
def test_slur_picks_the_event_nearest_to_each_end(d1, y1, d2, y2, pick):
    s, page = mk_system()
    c = s.st[0].hw / 2
    xa, xb = 120.0, 300.0

    def ev_at(center, y, dia, onset):
        return note(center - c, [head(center - c, y, dia)], onset=onset)

    ea = [ev_at(xa - d1, y1, 1, 0), ev_at(xa - d2, y2, 2, 1)]
    eb = [ev_at(xb - d1, y1, 3, 2), ev_at(xb - d2, y2, 4, 3)]
    run(s, page, [X.Curve(xa, 100.0, xb, 100.0, True)], [X.Measure(0, 0, 400, events=ea + eb)])
    assert page.slurs == [(ea[pick], eb[pick])]


def test_curve_in_the_system_is_judged_by_its_middle():
    # above the staff, at the top edge of the system: two thirds of that height would already be outside it
    s, page = mk_system()
    ha, hb = head(100.0, 20.0, 10), head(140.0, 20.0, 10)
    m = X.Measure(0, 0, 300, events=[note(100.0, [ha]), note(140.0, [hb], onset=1)])
    run(s, page, [X.Curve(100 + s.st[0].hw, 20.0, 140.0, 20.0, True)], [m])
    assert ha.tie_start
    assert hb.tie_stop
