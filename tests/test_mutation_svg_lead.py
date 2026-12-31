"""Mutation-killing tests of svg_lead: exact values, boundaries and branches of read_shapes, normalise, same_shape,
staff_bands (synthetic data only)."""
import pytest

import svg_lead as L
import svg_score as V

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
SQ = 'M0,0L4,0L4,-6L0,-6Z'


def test_read_shapes_only_reads_symbols_and_uses():
    svg = (f'<svg {NS}><defs><symbol id="s0"><path d="{SQ}"/></symbol>'
           f'<g id="g0"><path d="M0,0L1,1"/></g></defs>'
           '<use xlink:href="#s0" x="3" y="4"/>'
           '<use xlink:href="#g0" x="1" y="1"/>'                      # a group is no symbol
           '<image xlink:href="#s0" x="9" y="9"/></svg>')              # no use
    shapes, uses = L.read_shapes(svg)
    assert list(shapes.values()) == [SQ]
    assert uses == [(V.shape_hash(SQ), 3.0, 4.0)]


def test_read_shapes_defaults_of_a_use_without_href_and_position():
    # no href: looks up the symbol with the empty id; no x / y: position 0
    svg = f'<svg {NS}><defs><symbol id=""><path d="{SQ}"/></symbol></defs><use/></svg>'
    shapes, uses = L.read_shapes(svg)
    assert uses == [(V.shape_hash(SQ), 0.0, 0.0)]
    svg = f'<svg {NS}><defs><symbol id="XXX"><path d="{SQ}"/></symbol></defs><use/></svg>'
    assert L.read_shapes(svg)[1] == []


def test_normalise_exact_numbers_with_an_origin_away_from_zero():
    sig, pts, box, ext = L.normalise('M2,3L6,3L6,-3Z')
    assert sig == 'MLLZ'
    assert box == (2, -3, 6, 3)
    assert ext == 6
    assert pts[:3] == [(0.0, 1.0), (4 / 6, 1.0), (4 / 6, 0.0)]


def test_normalise_a_point_has_extent_one():
    assert L.normalise('M5,5')[3] == 1.0
    assert L.normalise('M5,5')[1] == [(0.0, 0.0)]


def test_same_shape_boundaries(monkeypatch):
    def n(pts, box=(0, 0, 1, 1), ext=1.0, sig='ML'):
        return sig, pts, box, ext
    base = n([(0, 0), (1, 1)])
    # a point differing in one coordinate only is another shape (x, then y)
    assert not L.same_shape(base, n([(0, 0), (1, 1.5)]), tol=0.4)
    assert not L.same_shape(base, n([(0.5, 0), (1, 1)]), tol=0.4)
    # exactly the tolerance is not inside it
    assert not L.same_shape(base, n([(0.5, 0), (1, 1)]), tol=0.5)
    assert not L.same_shape(base, n([(0, 0.5), (1, 1)]), tol=0.5)
    assert L.same_shape(base, n([(0.25, 0.25), (1, 1)]), tol=0.5)
    # the box: exactly TOL_BOX apart is still the same shape
    monkeypatch.setattr(L, 'TOL_BOX', 0.5)
    assert L.same_shape(base, n([(0, 0), (1, 1)], box=(0.5, 0, 1, 1)))
    assert not L.same_shape(base, n([(0, 0), (1, 1)], box=(0.75, 0, 1, 1)))


def parsed_of(lines):
    """lines [(xa, ya, xb, yb)] as the paths of a parsed SVG, plus a curve path that is no line."""
    paths = [{'cmds': [('M', (xa, ya)), ('L', (xb, yb))]} for xa, ya, xb, yb in lines]
    paths.append({'cmds': [('M', (0, 0)), ('C', (1, 1), (2, 2), (3, 3))]})
    return {'paths': paths}


def five(ys, x0=150, x1=400):
    return [(x0, y, x1, y) for y in ys]


def test_staff_bands_basic_five():
    assert L.staff_bands(parsed_of(five([100, 104, 108, 112, 116]))) == [(100, 116, 150, 400)]


@pytest.mark.parametrize('k,line', [
    (2, (150, 108, 400, 109)),          # slanted
    (0, (150, 0.01, 400, 0)),  # (the other lines sit at 4, 8, 12, 16)           # exactly 0.01 slanted
    (2, (150, 108, 160, 108)),            # short, but the sum of the x is > 100
    (2, (150, 108, 250, 108)),            # exactly 100 long
])
def test_staff_bands_rejects_a_bad_line(k, line):
    lines = five([100, 104, 108, 112, 116]) if k else five([0, 4, 8, 12, 16])
    lines[k] = line
    assert L.staff_bands(parsed_of(lines)) == []


def test_staff_bands_accepts_a_line_just_over_100_long():
    lines = five([100, 104, 108, 112, 116], 150, 250.5)
    assert L.staff_bands(parsed_of(lines)) == [(100, 116, 150, 250.5)]


def test_staff_bands_takes_the_coordinates_of_the_first_line_and_the_run_of_five():
    lines = [(400, 500, 150, 500.004), (151, 504, 401, 504), (150, 508, 400, 508), (150, 512, 400, 512),
             (150, 516, 400, 516), (140, 520, 400, 520)]
    assert L.staff_bands(parsed_of(lines)) == [(500, 516, 150, 400)]


@pytest.mark.parametrize('sp,ok', [(3.0, True), (2.5, False), (6.0, False), (5.5, True), (6.5, False), (2.4, False)])
def test_staff_bands_spacing_range(sp, ok):
    ys = [100 + k * sp for k in range(5)]
    assert bool(L.staff_bands(parsed_of(five(ys)))) is ok


def test_staff_bands_range_is_checked_on_the_first_spacing():
    ys = [0, 2.45, 5.05, 7.65, 10.25]
    assert L.staff_bands(parsed_of(five(ys))) == []


def test_staff_bands_spacing_is_compared_with_the_first_spacing():
    ys = [100, 104, 108.2, 112.6, 116.8]     # spacings 4, 4.2, 4.4, 4.2
    assert L.staff_bands(parsed_of(five(ys))) == []


@pytest.mark.parametrize('xs,ok', [
    ([150, 151.5, 153, 151.5, 150], False),   # drifts more than 2 from the first line
    ([150, 152, 150, 150, 150], False),       # exactly 2
    ([150, 150, 152.5, 150, 150], False),
    ([150, 151, 150, 151.9, 150], True),
])
def test_staff_bands_left_edges_match_the_first_line(xs, ok):
    lines = [(x, 100 + 4 * k, 400, 100 + 4 * k) for k, x in enumerate(xs)]
    assert bool(L.staff_bands(parsed_of(lines))) is ok


# ------------------------------------------------------------------------------------------------ raster_outline

def _ref(polys, x0, y0, k, res):
    """Independent reference: xor of the PIL-filled polygons, in the box's frame with a 4 px margin."""
    import numpy as np
    from PIL import Image, ImageDraw
    out = np.zeros((res, res), bool)
    for poly in polys:
        im = Image.new('1', (res, res), 0)
        ImageDraw.Draw(im).polygon([(4 + (x - x0) * k, 4 + (y - y0) * k) for x, y in poly], fill=1)
        out ^= np.asarray(im, bool)
    return out


def test_raster_outline_scale_and_offset_of_a_wide_shape_away_from_the_origin():
    # wide box (width 10 > height 4) at (3, 5): the scale comes from the larger side, the origin from the box corner
    import numpy as np
    bm, asp = L.raster_outline('M3,5L13,5L13,9L3,9Z', res=40)
    exp = _ref([[(3, 5), (13, 5), (13, 9), (3, 9)]], 3, 5, 32 / 10, 40)
    assert np.array_equal(bm, exp)
    assert asp == 2.5
    # tall box: the height decides
    bm, asp = L.raster_outline('M3,5L7,5L7,15L3,15Z', res=40)
    assert np.array_equal(bm, _ref([[(3, 5), (7, 5), (7, 15), (3, 15)]], 3, 5, 32 / 10, 40))
    assert asp == 0.4


def test_raster_outline_aspect_of_a_flat_outline_divides_by_one():
    bm, asp = L.raster_outline('M2,3L8,3', res=16)
    assert asp == 6.0
    assert not bm.any()


def test_raster_outline_keeps_three_point_subpaths_and_drops_two_point_ones():
    import numpy as np
    tri = [(0, 0), (10, 0), (0, 10)]
    # a triangle (3 points) before an M is kept; a two-point subpath before an M or at the end is dropped
    d = 'M0,0L10,0L0,10ZM2,2L8,8M0,0L10,0L0,10Z'
    bm, _ = L.raster_outline(d, res=32)
    assert np.array_equal(bm, _ref([tri, tri], 0, 0, 24 / 10, 32))
    assert not bm.any()
    bm, _ = L.raster_outline('M0,0L10,0L0,10ZM2,2L8,8', res=32)
    assert np.array_equal(bm, _ref([tri], 0, 0, 24 / 10, 32))
    assert bm.any()
    # a trailing triangle is kept
    bm, _ = L.raster_outline('M2,2L8,8M0,0L10,0L0,10Z', res=32)
    assert np.array_equal(bm, _ref([tri], 0, 0, 24 / 10, 32))
    # exactly two points at the very end make no polygon
    bm, _ = L.raster_outline('M0,0L10,0L10,10L0,10ZM0,0L10,10', res=32)
    assert np.array_equal(bm, _ref([[(0, 0), (10, 0), (10, 10), (0, 10)]], 0, 0, 24 / 10, 32))


def _bez(p0, p1, p2, p3):
    import numpy as np
    out = []
    for i in range(1, 9):
        t = i / 8
        out.append(tuple((1 - t) ** 3 * np.array(p0) + 3 * (1 - t) ** 2 * t * np.array(p1)
                         + 3 * (1 - t) * t ** 2 * np.array(p2) + t ** 3 * np.array(p3)))
    return out


def test_raster_outline_flattens_curves_in_eight_steps_from_the_current_point():
    import numpy as np
    # two chained curves with asymmetric control points: the second one starts at the first one's end
    a, b, c, d3 = (1, 2), (3, 14), (9, 11), (12, 3)
    e, f, g = (14, -6), (20, 2), (22, 9)
    d = 'M1,2C3,14 9,11 12,3C14,-6 20,2 22,9L22,12L1,12Z'
    bm, asp = L.raster_outline(d, res=64)
    poly = [(1, 2)] + _bez(a, b, c, d3) + _bez(d3, e, f, g) + [(22, 12), (1, 12)]
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    # the box is that of the control points
    pts = [a, b, c, d3, e, f, g, (22, 12), (1, 12)]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    ext = max(max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0)
    assert np.array_equal(bm, _ref([poly], x0, y0, 56 / ext, 64))
    assert asp == pytest.approx((22 - 1) / (14 - -6))
    assert xs
    assert ys


def test_raster_outline_curve_directly_after_a_move_uses_the_move_point():
    import numpy as np
    bm, _ = L.raster_outline('M0,0C0,-8 10,-8 10,0Z', res=64)
    poly = [(0, 0)] + _bez((0, 0), (0, -8), (10, -8), (10, 0))
    assert np.array_equal(bm, _ref([poly], 0, -8, 56 / 10, 64))


def test_raster_outline_curve_after_a_line_starts_at_the_line_end():
    import numpy as np
    bm, _ = L.raster_outline('M0,0L10,0C14,-8 20,-8 24,0L24,6L0,6Z', res=64)
    poly = [(0, 0), (10, 0)] + _bez((10, 0), (14, -8), (20, -8), (24, 0)) + [(24, 6), (0, 6)]
    assert np.array_equal(bm, _ref([poly], 0, -8, 56 / 24, 64))
