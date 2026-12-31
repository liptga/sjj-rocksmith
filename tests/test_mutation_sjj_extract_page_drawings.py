"""Mutation-killing tests for the beam / line thresholds and fields of sjj_extract.Page.__init__."""
import pymupdf

import sjj_extract as SX
from test_mutation_sjj_extract_page_init import FakePage

P = pymupdf.Point


def box(x0, x1, a, b, c, d, extra=()):
    """closed polygon: left edge ys a..b at x0, right edge ys c..d at x1 (+ extra single-point line items)"""
    items = [('l', P(x0, a), P(x1, c)), ('l', P(x1, c), P(x1, d)), ('l', P(x1, d), P(x0, b)),
             ('l', P(x0, b), P(x0, a))]
    items += [('l', P(x, y), P(x, y)) for x, y in extra]
    return {'type': 'f', 'items': items}


def beams(*drawings):
    return [(b.x0, b.x1, b.ya, b.yb) for b in SX.Page(FakePage(drawings=list(drawings)), 1).beams]


def test_beam_width_threshold():
    assert beams(box(0, 2.5, 0, 2, 0, 2)) == []                 # exactly 2.5: too short
    assert beams(box(10, 11, 0, 2, 0, 2)) == []                 # width 1 (x1 + x0 would pass)
    assert beams(box(0, 3, 0, 2, 0, 2)) == [(0, 3, 1, 1)]


def test_beam_edge_tolerance_and_thickness_limits():
    assert beams(box(0, 20, 10, 12, 13, 14)) == [(0, 20, 11, 13.5)]
    # a point exactly 0.05 / 0.5 from the left edge is not on that edge
    assert beams(box(0, 20, 10, 12, 10, 12, extra=[(0.05, 30)])) == [(0, 20, 11, 11)]
    assert beams(box(0, 20, 10, 12, 10, 12, extra=[(0.5, 30)])) == [(0, 20, 11, 11)]
    # same on the right edge (x1 = 0.05, the stray point sits at x = 0, exactly 0.05 away)
    assert beams(box(-3, 0.05, 10, 12, 10, 12, extra=[(0, 30)])) == [(-3, 0.05, 11, 11)]
    assert beams(box(-3, 20, 10, 12, 10, 12, extra=[(19.5, 30)])) == [(-3, 20, 11, 11)]
    # thickness: 0.8 and 3.5 are excluded, 1 and 3 included
    assert beams(box(0, 20, 0, 0.8, 0, 0.8)) == []
    assert beams(box(0, 20, 0, 1, 0, 1)) == [(0, 20, 0.5, 0.5)]
    assert beams(box(0, 20, 0, 3, 0, 3)) == [(0, 20, 1.5, 1.5)]
    assert beams(box(0, 20, 0, 3.5, 0, 3.5)) == []
    assert beams(box(0, 20, 0, 4, 0, 4)) == []


def test_drawings_after_beam_and_after_non_line_items_are_processed():
    vline = {'type': 's', 'items': [('l', P(4, 0), P(4, 9))], 'width': 0.5}
    pg = SX.Page(FakePage(drawings=[box(0, 20, 10, 12, 10, 12), vline]), 1)
    assert len(pg.beams) == 1
    assert len(pg.vlines) == 1
    mixed = {'type': 's', 'items': [('re', pymupdf.Rect(0, 0, 5, 5)), ('l', P(4, 0), P(4, 9))]}
    assert len(SX.Page(FakePage(drawings=[mixed]), 1).vlines) == 1


def test_line_fields_and_thresholds():
    d = {'type': 's', 'width': 0.7, 'items': [('l', P(4, 9), P(4, 2)), ('l', P(8, 5), P(2, 5))]}
    pg = SX.Page(FakePage(drawings=[d]), 1)
    assert [(l.x0, l.y0, l.x1, l.y1, l.w) for l in pg.vlines] == [(4, 2, 4, 9, 0.7)]
    assert [(l.x0, l.y0, l.x1, l.y1, l.w) for l in pg.hlines] == [(2, 5, 8, 5, 0.7)]
    # exactly 0.02 and 0.5 apart: neither vertical nor horizontal; a tiny difference still is
    slanted = {'type': 's', 'items': [('l', P(0.02, 5), P(0, 9)), ('l', P(0.5, 5), P(0, 9)),
                                      ('l', P(5, 0.02), P(9, 0)), ('l', P(5, 0.5), P(9, 0)),
                                      ('l', P(0, 5), P(9, -5))]}
    pg = SX.Page(FakePage(drawings=[slanted]), 1)
    assert pg.vlines == []
    assert pg.hlines == []
    near = {'type': 's', 'items': [('l', P(0.01, 5), P(0, 9)), ('l', P(5, 0.01), P(9, 0))]}
    pg = SX.Page(FakePage(drawings=[near]), 1)
    assert len(pg.vlines) == 1
    assert len(pg.hlines) == 1
