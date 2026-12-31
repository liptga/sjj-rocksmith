"""svg_lead (the glyph catalogue of the lead sheets) on synthetic SVGs: the outlines of a few letters of a real font (if it is
installed) are placed in a row and the catalogue has to read them back from the text of a fake jwpub."""
import json

import pytest

import svg_lead as L
import svg_score as V

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
FONT = L.FONT_DIR / 'Carlito-Regular.ttf'
needs_font = pytest.mark.skipif(not FONT.exists(), reason='Carlito is not installed')


def square(x0, y0, x1, y1):
    return f'M{x0},{y0}L{x1},{y0}L{x1},{y1}L{x0},{y1}Z'


def outline(ch, size):
    """The outline of a character of Carlito as an SVG path of M, L, C, Z (quadratic curves raised to cubic ones), y down."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont
    font = TTFont(str(FONT))
    gs = font.getGlyphSet()
    pen = DecomposingRecordingPen(gs)
    gs[font.getBestCmap()[ord(ch)]].draw(pen)
    k = size / font['head'].unitsPerEm
    f = lambda p: f'{p[0] * k:.3f},{-p[1] * k:.3f}'
    out, cur = [], None
    for op, args in pen.value:
        if op == 'moveTo':
            out.append('M' + f(args[0]))
            cur = args[0]
        elif op == 'lineTo':
            out.append('L' + f(args[0]))
            cur = args[0]
        elif op == 'qCurveTo':
            offs, end = list(args[:-1]), args[-1]
            for i, a in enumerate(offs):            # between two off-curve points the on-curve point is implied
                b = end if i == len(offs) - 1 else ((a[0] + offs[i + 1][0]) / 2, (a[1] + offs[i + 1][1]) / 2)
                c1 = (cur[0] + 2 / 3 * (a[0] - cur[0]), cur[1] + 2 / 3 * (a[1] - cur[1]))
                c2 = (b[0] + 2 / 3 * (a[0] - b[0]), b[1] + 2 / 3 * (a[1] - b[1]))
                out.append(f'C{f(c1)} {f(c2)} {f(b)}')
                cur = b
        elif op == 'closePath':
            out.append('Z')
    return ''.join(out)


def svg_of(glyphs, lines=()):
    """An SVG with a symbol for every distinct path of `glyphs` [(d, x, y)] and the horizontal `lines` [(y, x0, x1)]."""
    ids = {}
    for d, x, y in glyphs:
        ids.setdefault(d, f's{len(ids)}')
    syms = ''.join(f'<symbol id="{i}"><path d="{d}"/></symbol>' for d, i in ids.items())
    uses = ''.join(f'<use xlink:href="#{ids[d]}" x="{x}" y="{y}"/>' for d, x, y in glyphs)
    paths = ''.join(f'<path d="M{x0},{y}L{x1},{y}" class="c1"/>' for y, x0, x1 in lines)
    return (f'<svg {NS} width="100%" viewBox="0 0 400 300"><style type="text/css">'
            f'.c1{{fill:none;stroke-width:.4;stroke:#000}}</style><defs>{syms}</defs>{uses}{paths}</svg>')


# --------------------------------------------------------------------------------------------- shapes and clusters

def test_read_shapes_gives_the_outline_hash_and_every_use():
    a, b = square(0, 0, 4, -6), square(0, 0, 2, -2)
    shapes, uses = L.read_shapes(svg_of([(a, 10, 20), (a, 30, 20), (b, 50, 21)]))
    assert set(shapes.values()) == {a, b}
    assert [(h, x, y) for h, x, y in uses] == [(V.shape_hash(a), 10, 20), (V.shape_hash(a), 30, 20), (V.shape_hash(b), 50, 21)]


def test_a_symbol_without_outline_is_a_space_and_has_no_use():
    svg = (f'<svg {NS} viewBox="0 0 10 10"><defs><symbol id="sp"><path d=""/></symbol></defs><use xlink:href="#sp" x="1" y="1"/></svg>')
    assert L.read_shapes(svg) == ({}, [])


def test_normalise_gives_the_same_numbers_at_every_size():
    a, b = L.normalise(square(0, 0, 4, -6)), L.normalise(square(0, 0, 2, -3))
    assert a[0] == b[0] == 'MLLLZ'
    assert a[1] == b[1]
    assert a[3] == 6
    assert b[3] == 3
    assert L.same_shape(a, b)


def test_same_shape_tells_other_outlines_other_positions_and_other_commands_apart():
    base = L.normalise(square(0, 0, 4, -6))
    assert not L.same_shape(base, L.normalise(square(0, 0, 6, -6)))                      # another aspect
    assert not L.same_shape(base, L.normalise(square(0, 0, 4, -6) + 'M0,0L1,1'))         # another command sequence
    # the same rectangle sitting on the other side of the origin (a half rest above a line, a whole rest below it)
    assert not L.same_shape(L.normalise(square(0, -2, 4, 0)), L.normalise(square(0, -4.3, 4, -2.3)))
    assert L.same_shape(L.normalise(square(0, -2, 4, 0)), L.normalise(square(0, -1, 2, 0)))


def test_cluster_groups_the_sizes_of_one_shape_and_puts_the_largest_first():
    big, small, other = square(0, 0, 4, -6), square(0, 0, 2, -3), square(0, 0, 6, -6)
    hs = {V.shape_hash(d): d for d in (small, big, other)}
    groups = L.cluster(hs)
    assert sorted(len(g) for g in groups) == [1, 2]
    pair = next(g for g in groups if len(g) == 2)
    assert pair == [V.shape_hash(big), V.shape_hash(small)]


# ---------------------------------------------------------------------------------------------------------- staves

LINES = [(10, 5, 300), (14, 5, 300), (18, 5, 300), (22, 5, 300), (26, 5, 300)]


def test_staff_bands_finds_a_run_of_five_equal_lines_and_ignores_the_rest():
    parsed = V.parse_svg(svg_of([(square(0, 0, 1, -1), 5, 5)], LINES + [(100, 5, 300), (104, 5, 300), (140, 5, 50)]))
    assert L.staff_bands(parsed) == [(10, 26, 5, 300)]


def test_staff_bands_wants_equal_spacing():
    parsed = V.parse_svg(svg_of([(square(0, 0, 1, -1), 5, 5)], [(10, 5, 300), (14, 5, 300), (19, 5, 300), (22, 5, 300), (26, 5, 300)]))
    assert L.staff_bands(parsed) == []


def test_in_staff_allows_half_a_space_around_the_lines():
    bands = [(10, 26, 5, 300)]
    assert L.in_staff(bands, 100, 18)
    assert L.in_staff(bands, 100, 8.5)
    assert L.in_staff(bands, 100, 27.5)
    assert not L.in_staff(bands, 100, 40)
    assert not L.in_staff(bands, 350, 18)


# ----------------------------------------------------------------------------------------------- the text alignment

def test_align_pairs_glyphs_with_the_letters_and_skips_a_glyph_without_letter():
    text = 'xxhelloxx'
    seq = ['h', 'e', 'l', 'l', 'o']
    cost = lambda g: [0.0 if g == c else 1.0 for c in text]
    import numpy as np
    total, pairs = L.align(seq, text, lambda g: np.array(cost(g)))
    assert total == 0
    assert pairs == [(0, 2), (1, 3), (2, 4), (3, 5), (4, 6)]
    total, pairs = L.align(['h', 'e', '-', 'l', 'l', 'o'], text, lambda g: np.array(cost(g) if g != '-' else [1.0] * len(text)))
    assert total == pytest.approx(L.SKIP_GLYPH)
    assert [p[1] for p in pairs] == [2, 3, 4, 5, 6]


def test_align_may_leave_out_a_letter_of_the_text():
    import numpy as np
    text = 'abXcd'
    cost = lambda g: np.array([0.0 if g == c else 1.0 for c in text])
    total, pairs = L.align(['a', 'b', 'c', 'd'], text, cost)
    assert total == pytest.approx(L.SKIP_LETTER)
    assert [p[1] for p in pairs] == [0, 1, 3, 4]


# -------------------------------------------------------------------------------------------------------- rasters

def test_raster_outline_keeps_holes_and_reports_the_aspect():
    ring = square(0, 0, 10, -10) + square(3, -3, 7, -7)
    bm, aspect = L.raster_outline(ring)
    assert aspect == 1.0
    assert bm.shape == (L.RES, L.RES)
    assert not bm[L.RES // 2, L.RES // 2]
    assert bm[L.RES // 2, 6]
    assert L.components(bm) == 1
    assert L.components(L.raster_outline(square(0, 0, 3, -3) + square(6, 0, 9, -3))[0]) == 2


def test_raster_outline_draws_curves():
    d = 'M0,0C0,-4 4,-4 4,0Z'
    bm, _ = L.raster_outline(d)
    assert bm.sum() > 100


def test_iou_of_equal_and_empty_bitmaps():
    import numpy as np
    a = np.zeros((4, 4), bool)
    a[1:3, 1:3] = True
    assert L.iou(a, a) == 1.0
    assert L.iou(a, np.zeros((4, 4), bool)) == 0.0
    assert L.iou(a * 0, a * 0) == 0.0


@needs_font
def test_raster_char_and_an_outline_of_the_same_letter_match():
    bm, asp = L.raster_outline(outline('g', 40))
    got = L.raster_char(FONT, 'g')
    assert got[1] == pytest.approx(asp, rel=0.1)
    assert L.iou(bm, got[0]) > 0.8
    assert L.raster_char(FONT, ' ') is None
    assert got[3][1] < 0 < got[3][3]                       # the descender goes below the baseline


@needs_font
def test_guess_clusters_names_the_letter(monkeypatch):
    cat = {'shapes': {'h1': outline('k', 30)}, 'clusters': [{'members': ['h1'], 'uses': 1}]}
    cands = L.candidates({'Carlito': 'Carlito-Regular.ttf'}, 'kxe!')
    guess = L.guess_clusters(cat, cands)
    assert guess[0][0][1:] == ('Carlito', 'k')
    assert guess[0][0][0] > 0.9


def test_is_mark_wants_a_punctuation_mark_that_fits_well():
    assert L.is_mark([(0.95, 'Carlito', '.')])
    assert not L.is_mark([(0.8, 'Carlito', '.')])
    assert not L.is_mark([(0.99, 'Carlito', 'a')])
    assert not L.is_mark([])


def test_family_of_a_font_name():
    assert L.family('Carlito-Bold') == 'sans'
    assert L.family('Caladea') == 'serif'
    assert L.family('Serif-Italic') == 'serif'


# -------------------------------------------------------------------------------------- hand labels and corrections

def cat_of(uses, bands=None):
    return {'uses': uses, 'bands': bands or {}}


def test_resolve_hand_splits_the_round_dot_by_where_it_is_used():
    bands = {('H', 152): [(10, 26, 5, 300)]}
    inside = cat_of({'d': [['H', 152, 50, 18], ['H', 152, 60, 14]]}, bands)
    outside = cat_of({'d': [['H', 152, 50, 80], ['H', 152, 60, 90], ['H', 152, 70, 14]]}, bands)
    entry = {'kind': 'music', 'char': '™'}
    assert L.resolve_hand(inside, 'd', entry, (0, -1, 1, 1)) == {}
    assert L.resolve_hand(outside, 'd', entry, (0, -1, 1, 1)) == {'kind': 'text', 'char': '.'}


def test_resolve_hand_tells_the_low_quote_from_the_high_one_by_the_box():
    entry = {'kind': 'text', 'char': '„'}
    assert L.resolve_hand(None, 'q', entry, (0, -1, 3, 2)) == {'char': '„'}      # reaches below the baseline
    assert L.resolve_hand(None, 'q', entry, (0, -7, 3, -4)) == {'char': '”'}
    assert L.resolve_hand(None, 'q', {'kind': 'text', 'char': 'a'}, (0, 0, 1, 1)) == {}


def test_fix_case_makes_a_tall_small_letter_a_capital():
    cat = cat_of({'x': [['H', 152, 10, 50.0]], 'o_big': [['H', 152, 20, 50.0]], 'o_small': [['H', 152, 30, 50.0]]})
    dic = {'x': {'src': 'text', 'kind': 'text', 'char': 'h', 'size': 10.0, 'box': [0, -6.4, 4, 0], 'ext': 6.4},
           'o_big': {'src': 'text', 'kind': 'text', 'char': 'o', 'size': None, 'box': [0, -6.5, 4, 0], 'ext': 6.5},
           'o_small': {'src': 'text', 'kind': 'text', 'char': 'O', 'size': None, 'box': [0, -4.7, 4, 0], 'ext': 4.7}}
    L.fix_case(cat, dic)
    assert dic['o_big']['char'] == 'O'
    assert dic['o_small']['char'] == 'o'


def test_fix_case_leaves_hand_labels_and_other_letters_alone():
    cat = cat_of({'a': [['H', 152, 10, 50.0]], 'b': [['H', 152, 20, 50.0]], 'c': [['H', 152, 30, 50.0]]})
    dic = {'a': {'src': 'text', 'kind': 'text', 'char': 'h', 'size': 10.0, 'box': [0, -6.4, 4, 0], 'ext': 6.4},
           'b': {'src': 'hand', 'kind': 'text', 'char': 'o', 'size': None, 'box': [0, -6.5, 4, 0], 'ext': 6.5},
           'c': {'src': 'text', 'kind': 'text', 'char': 'e', 'size': None, 'box': [0, -6.5, 4, 0], 'ext': 6.5}}
    L.fix_case(cat, dic)
    assert dic['b']['char'] == 'o'
    assert dic['c']['char'] == 'e'


def test_fix_digit_one_reads_an_i_before_a_full_stop_as_the_digit():
    cat = cat_of({'i': [['H', 152, 10, 50.0]], 'dot': [['H', 152, 15, 50.0]], 'j': [['H', 152, 100, 50.0]]})
    dic = {'i': {'src': 'guess', 'kind': 'text', 'char': 'I', 'font': 'Serif-BoldItalic', 'ext': 7.0},
           'dot': {'src': 'text', 'kind': 'text', 'char': '.', 'font': 'Serif', 'ext': 1.0},
           'j': {'src': 'guess', 'kind': 'text', 'char': 'I', 'font': 'Serif', 'ext': 7.0}}
    L.fix_digit_one(cat, dic)
    assert dic['i']['char'] == '1'
    assert dic['j']['char'] == 'I'


# ------------------------------------------------------------------------------------------- the whole catalogue

WORDS = 'hello world'


def world(tmp_path, monkeypatch, words=WORDS, hand=None):
    """A fake jwpub with one song whose lyric row spells `words`, four times (so that a letter gets several votes)."""
    glyphs = []
    for row in range(4):
        x = 20.0
        for ch in words.replace(' ', ''):
            glyphs.append((outline(ch, 10), x, 50.0 + 12 * row))
            x += 6.0
    glyphs.append((outline('a', 10), 20, 150))
    svg = svg_of(glyphs, LINES)
    monkeypatch.setattr(V, 'jwpub_svgs', lambda path: {152: svg})
    monkeypatch.setattr(L, 'FONTS', {'Carlito': 'Carlito-Regular.ttf'})
    monkeypatch.setattr(L, 'CHARS', 'abcdefghijklmnopqrstuvwxyz.')
    monkeypatch.setattr(L, 'song_texts', lambda jw, numbers=None: {('H', 152): {'lyric': words.replace(' ', '') + '#', 'serif': '152#'}})
    labels = tmp_path / 'labels.json'
    labels.write_text(json.dumps(hand or {}), encoding='utf-8')
    return {'H': 'x.jwpub'}, labels, svg


@needs_font
def test_build_catalogue_collects_shapes_uses_and_staves(tmp_path, monkeypatch):
    jw, labels, svg = world(tmp_path, monkeypatch)
    cat = L.build_catalogue(jw, numbers=[152])
    assert len(cat['shapes']) == len(set(WORDS.replace(' ', '')) | {'a'})
    assert sum(len(u) for u in cat['uses'].values()) == 4 * 10 + 1
    assert cat['bands'][('H', 152)] == [(10, 26, 5, 300)]
    assert sum(c['uses'] for c in cat['clusters']) == 41


@needs_font
def test_rows_wants_enough_glyphs_on_one_baseline(tmp_path, monkeypatch):
    jw, labels, svg = world(tmp_path, monkeypatch)
    cat = L.build_catalogue(jw, numbers=[152])
    rows = L.rows(cat['uses'])
    assert sorted(k[2] for k in rows) == [50.0, 62.0, 74.0, 86.0]
    assert all(len(v) == 10 for v in rows.values())


@needs_font
def test_learn_reads_the_letters_back_from_the_text(tmp_path, monkeypatch):
    jw, labels, svg = world(tmp_path, monkeypatch)
    out = tmp_path / 'cat.json'
    dic, unknown, cat = L.learn(jw, labels_path=labels, out=out, numbers=[152], log=lambda *a: None)
    assert unknown == []
    by_hash = {V.shape_hash(outline(ch, 10)): ch for ch in set(WORDS.replace(' ', '')) | {'a'}}
    for h, ch in by_hash.items():
        assert dic[h]['char'] == ch
        assert dic[h]['kind'] == 'text'
    assert dic[V.shape_hash(outline('h', 10))]['src'] == 'text'
    assert dic[V.shape_hash(outline('h', 10))]['font'] == 'Carlito'
    assert dic[V.shape_hash(outline('h', 10))]['size'] == pytest.approx(10, rel=0.1)
    assert json.loads(out.read_text(encoding='utf-8')) == dic


@needs_font
def test_a_hand_label_wins_and_a_glyph_that_is_used_once_comes_from_the_raster_guess(tmp_path, monkeypatch):
    jw, labels, svg = world(tmp_path, monkeypatch, hand={V.shape_hash(outline('w', 10)): ['music', 'œ']})
    dic, unknown, cat = L.learn(jw, labels_path=labels, out=None, numbers=[152], log=lambda *a: None)
    assert dic[V.shape_hash(outline('w', 10))]['kind'] == 'music'
    assert dic[V.shape_hash(outline('w', 10))]['src'] == 'hand'
    assert dic[V.shape_hash(outline('w', 10))]['font'] is None
    assert dic[V.shape_hash(outline('a', 10))]['char'] == 'a'            # used once: the text did not label it


@needs_font
def test_a_shape_that_looks_like_nothing_stays_unknown(tmp_path, monkeypatch):
    jw, labels, svg = world(tmp_path, monkeypatch)
    glyph = square(0, 0, 3, -30) + square(5, 0, 8, -3) + square(10, 0, 13, -3)
    monkeypatch.setattr(V, 'jwpub_svgs', lambda path: {152: svg.replace('</svg>', f'<defs><symbol id="zz"><path d="{glyph}"/></symbol></defs><use xlink:href="#zz" x="200" y="200"/></svg>')})
    dic, unknown, cat = L.learn(jw, labels_path=labels, out=None, numbers=[152], log=lambda *a: None)
    assert unknown == [V.shape_hash(glyph)]
