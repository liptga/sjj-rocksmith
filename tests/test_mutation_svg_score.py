"""Mutation step 75: exact values and untaken branches of the small parsers in svg_score."""
import xml.etree.ElementTree as ET

import pytest

import svg_score as V

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def svg(body, defs='', css=''):
    return f'<svg {NS} viewBox="0 0 10 10"><style>{css}</style><defs>{defs}</defs>{body}</svg>'


def test_shape_hash_is_the_first_twelve_hex_digits_of_md5():
    assert V.shape_hash('abc') == '900150983cd2'


def test_parse_path_repeated_pairs_and_error_message():
    assert V.parse_path('M1,2 3,4 5,6') == [('M', (1, 2)), ('L', (3, 4)), ('L', (5, 6))]
    assert V.parse_path('C1,2 3,4 5,6 7,8 9,10 11,12') == [('C', (1, 2), (3, 4), (5, 6)), ('C', (7, 8), (9, 10), (11, 12))]
    with pytest.raises(ValueError, match="unsupported path command 'H'"):
        V.parse_path('M0,0H5')
    with pytest.raises(ValueError, match="unsupported transform 'rotate"):
        V.parse_matrix('rotate(3)')


def test_apply_uses_every_matrix_term():
    assert V.apply((2, 3, 5, 7, 11, 13), (1, 10)) == (2 + 50 + 11, 3 + 70 + 13)


def test_parse_styles_reads_only_style_elements_and_keeps_colons_in_values():
    root = ET.fromstring(f'<svg {NS}><title>.zz' + '{fill:none}</title>'
                         '<style>.a{fill:url(http://x);stroke:red}</style></svg>')
    assert V.parse_styles(root) == {'a': {'fill': 'url(http://x)', 'stroke': 'red'}}


def test_parse_svg_use_defaults_and_non_symbol_ids():
    defs = '<symbol id="XXX"><path d="M0,0L1,1"/></symbol><symbol id="s1"><path d="M0,0L2,2"/></symbol>'
    body = ('<g id="g1"><path d="M0,0L3,3"/></g><use xlink:href="#g1" x="1" y="1"/>'
            '<use x="5" y="5"/><use xlink:href="#s1"/>')
    out = V.parse_svg(svg(body, defs))
    assert out['glyphs'] == [(V.shape_hash('M0,0L2,2'), 0.0, 0.0)]


def test_parse_svg_inline_style_with_colons():
    body = '<path d="M0,0L1,1" style="stroke:url(http://a);fill:none"/>'
    p = V.parse_svg(svg(body))['paths'][0]
    assert p['stroke']
    assert not p['fill']


def test_parse_svg_scale_correction_needs_both_terms():
    def at(m):
        return V.parse_svg(svg(f'<path d="M10,10" transform="matrix({m})"/>'))['paths'][0]['cmds'][0][1]
    x, y = at('.998,0.1,0.2,-.998,0,0')                                        # corrected, m[1] and m[2] kept
    assert x == pytest.approx(V.SX * 10 + 2.0)
    assert y == pytest.approx(1.0 - V.SY * 10)
    x, y = at('.998,0,0,.998,0,0')                                             # only m[0] fits
    assert x == pytest.approx(9.98)
    assert y == pytest.approx(9.98)
    x, y = at('1,0,0,-.998,0,0')                                               # only m[3] fits
    assert x == pytest.approx(10)
    assert y == pytest.approx(-9.98)
    x, y = at('.998,0,0,-.5,0,0')                                              # m[3] far off
    assert x == pytest.approx(9.98)
    assert y == pytest.approx(-5)


def test_parse_svg_stroke_width_only_for_stroked_paths():
    css = '.w{stroke:red}.v{stroke:red;stroke-width:2}'
    body = ('<path class="w" d="M0,0L1,1"/><path class="v" d="M0,0L1,1"/>'
            '<path style="fill:red;stroke-width:2" d="M0,0L1,1"/>')
    a, b, c = V.parse_svg(svg(body, css=css))['paths']
    assert a['width'] == 0.0
    assert b['width'] == 2.0
    assert c['width'] == 0.0
    assert not c['stroke']
