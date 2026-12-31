"""Mutation step 10: sjjpdf.events helpers on hand-made stems, heads, flags, accidentals and dots (no PDF)."""
from types import SimpleNamespace

import pytest

from sjjpdf import events as E
from sjjpdf.model import Event, Glyph, Head, Line


def staff(**kw):
    st = SimpleNamespace(idx=0, sp=1.0, size=17, hw=1.0, mid=0.0, x0=0, x1=100)
    st.__dict__.update(kw)
    return st


def system(st):
    return SimpleNamespace(id=7, top=-50, bottom=150, staff_of=lambda y: st)


def head(x, y, kind='q'):
    return Head(None, kind, 0, x, y)


def glyph(ch, x, y):
    return Glyph(ch, x, y, 17, 'M')


def test_stem_lines_merges_touching_segments_into_a_copy():
    st = staff()
    a, b = Line(10, 0, 10.2, 5, 0.5), Line(10.05, 5.3, 10.1, 9, 0.4)
    stems = E._stem_lines(system(st), SimpleNamespace(vlines=[b, a]), st)
    assert len(stems) == 1
    l = stems[0]
    assert (l.x0, l.y0, l.x1, l.y1, l.w) == (10, 0, 10.2, 9, 0.5)
    assert l is not a
    assert (a.y1, b.y1) == (5, 9)        # the input lines stay untouched


@pytest.mark.parametrize('dy, second', [(0.4, 'l1'), (0.39, 'l2')])
def test_unison_twin_head_goes_to_the_other_stem_only_closer_than_0_4(dy, second):
    st = staff()
    l1, l2 = Line(15, -5, 15, 0.2, 0.5), Line(15, -5, 15, 0.2, 0.5)
    h1, h2 = head(10, 0.0), head(10, dy)
    stem_heads = E._assign_heads_to_stems(st, [l1, l2], {h1: [(0.0, l1, 'L')],
                                                         h2: [(0.0, l1, 'L'), (0.0, l2, 'L')]})
    stems = {'l1': l1, 'l2': l2}
    assert stem_heads[l1][0] == (h1, 'L')
    assert (h2, 'L') in stem_heads[stems[second]]
    assert (h2, 'L') not in stem_heads[stems['l2' if second == 'l1' else 'l1']]


@pytest.mark.parametrize('y0, up', [(9.0, False), (8.9, True)])
def test_stem_direction_needs_the_top_strictly_a_space_above_the_highest_head(y0, up):
    # heads at 10 and 20, the stem 3 short of the lower head: up only if its top is clear of the upper head
    st = staff()
    l = Line(10, y0, 10, 17, 0.5)
    ev, = E._stem_events(system(st), st, {l: [(head(5, 10), 'L'), (head(5, 20), 'L')]})
    assert ev.up is up


def test_stem_event_anchor_is_the_normal_side_head():
    st = staff()
    l = Line(10, 0, 10, 10, 0.5)
    hl, hr = head(5, 10, 'h'), head(3, 9, 'h')
    ev, = E._stem_events(system(st), st, {l: [(hl, 'L'), (hr, 'R')]})
    assert ev.up is True
    assert ev.x == 5
    assert ev.heads == [hl, hr]
    assert ev.base == 2
    assert ev.sys_id == 7
    assert hl.ev is ev
    assert hr.ev is ev


@pytest.mark.parametrize('gy, hit', [(0.0, False), (0.1, True), (7.9, True), (8.0, False)])
def test_flag_attaches_only_within_4_of_the_expected_tip_offset(gy, hit):
    st = staff()      # size 17: the flag is expected 4 below the stem tip
    e = Event(0, 5, stem=Line(10, 0, 10, 20, 0.5))
    assert (E._flag_event(st, [e], glyph('j', 10, gy), 'up') is e) is hit


def test_flag_base_halves_per_flag():
    st = staff()
    e8, e16 = Event(0, 5, stem=Line(10, 0, 10, 20, 0.5)), Event(0, 50, stem=Line(60, 0, 60, 20, 0.5))
    gm = {'j': [glyph('j', 10, 4)], 'J': [], 'r': [glyph('r', 60, 4)], 'R': [glyph('R', 200, 4)]}
    log = []
    E._attach_flags(system(st), SimpleNamespace(pno=3), st, gm, [e8, e16], log)
    assert (e8.base, e16.base) == (0.5, 0.25)
    assert log == ['p3 sys7: unattached flag R at x=200.0']


def test_accidentals_skip_used_and_unattached_ones_and_keep_going():
    st = staff()
    used, lost, ok = glyph('b', 0, 0), glyph('#', 300, 0), glyph('n', 50, 0)
    used.used = True
    h0, h1 = head(5, 0), head(55, 0)
    log = []
    E._attach_accidentals(SimpleNamespace(pno=3), system(st), st, [used, lost, ok], [h0, h1], log)
    assert (h0.acc, h1.acc) == (None, 0)
    assert ok.used
    assert not lost.used
    assert log == ['p3 sys7 staff0: unattached accidental # x=300.0']


@pytest.mark.parametrize('dx, attached', [(25.9, True), (26.0, False)])
def test_accidental_reach_is_26(dx, attached):
    st = staff()
    h = head(dx, 0)
    E._attach_accidentals(SimpleNamespace(pno=3), system(st), st, [glyph('#', 0, 0)], [h], [])
    assert (h.acc == 1) is attached


@pytest.mark.parametrize('dx, other, limit', [(8.4, True, 8.5), (8.5, True, 15), (15.5, True, 15),
                                              (8.5, False, 8.5)])
def test_dot_limit_widens_past_a_notehead_of_the_other_voice(dx, other, limit):
    st = staff()
    e = Event(0, 0, [head(0, 0)])
    f = Event(0, 5, [head(5 if other else 50, 0)])
    d = glyph('.', 1 + dx, 0)
    assert E._dot_limit(e, d, dx, 1, st, [e, f]) == limit


def test_dot_limit_is_narrow_for_rests():
    st = staff()
    e, f = Event(0, 0, rest='Œ'), Event(0, 5, [head(5, 0)])
    assert E._dot_limit(e, glyph('.', 10, 0), 9, 1, st, [e, f]) == 8.5


@pytest.mark.parametrize('oy, owner', [(0.3, 'near'), (0.29, 'far')])
def test_dot_already_claimed_by_a_twin_goes_elsewhere(oy, owner):
    st = staff()
    near, far = Event(0, 10, [head(10, 0)]), Event(0, 9, [head(9, 0)])
    got = E._dot_event(glyph('.', 12, 0), st, [near, far], {near: [glyph('.', 12, oy)]})
    assert got is {'near': near, 'far': far}[owner]


def test_dot_goes_to_the_nearest_event_and_twins_only_as_last_resort():
    st = staff()
    a, b = Event(0, 0, [head(9, 0)]), Event(0, 0, [head(9.5, 0)])      # dx 2 and 1.5
    other = Event(1, 0, [head(11, 0)])
    d = glyph('.', 12, 0)
    assert E._dot_event(d, st, [other, a, b], {}) is b
    assert E._dot_event(d, st, [a, b], {b: [d]}) is a
    assert E._dot_event(d, st, [b, a], {a: [d], b: [d]}) is b                # both twins: the nearest
    assert E._dot_event(d, st, [a, b], {a: [d], b: [d]}) is b
    assert E._dot_event(glyph('.', 30, 0), st, [a, b], {}) is None


@pytest.mark.parametrize('xs, dots', [((20.0, 21.0), 1), ((20.0, 22.0), 2), ((20.0, 22.0, 24.0), 2)])
def test_dots_in_neighbouring_columns_count_once(xs, dots):
    st = staff()
    e = Event(0, 0, [head(18, 0)])       # right edge 19
    E._assign_dots(system(st), [glyph('.', x, 0) for x in xs], [e])
    assert e.dots == dots


@pytest.mark.parametrize('n, ratio', [(2, (2, 3)), (3, (3, 2)), (4, (4, 4)), (5, (5, 4)), (6, (6, 4)), (7, (7, 4))])
def test_tuplet_ratio(n, ratio):
    assert E._tuplet_ratio(n) == ratio
