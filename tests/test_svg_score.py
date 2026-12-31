"""svg_score on synthetic SVGs: the outline paths, the glyph dictionary, the PyMuPDF-like page and the jwpub reader.
The real jwpub SVGs against the PDF are in test_integration_svg.py (real_data)."""
import io
import sqlite3
import zipfile
from types import SimpleNamespace

import pytest

import sjj_extract as X
import svg_score as V

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'

# shapes of a tiny synthetic font: the path text is the identity of a glyph
SHAPES = {name: f'M0,0L{i},{i}L0,{i}ZM0,0' for i, name in enumerate('abcdefghijklmnopq', 1)}


def entry(font, ch, size=9.7, bb=(0, -7, 5, 2)):
    return [font, ch, size, list(bb)]


def dictionary(**spec):
    """{hash: entry} from name=(font, char[, size, bbox])."""
    return {V.shape_hash(SHAPES[k]): entry(*v) for k, v in spec.items()}


def svg_of(symbols, body, view='0 0 400 300', css=''):
    syms = ''.join(f'<symbol class="c0" id="{k}"><path d="{SHAPES[k]}"/></symbol>' for k in symbols)
    return (f'<svg {NS} width="100%" viewBox="{view}"><style type="text/css">{css}</style><defs>{syms}</defs>'
            f'<g clip-path="url(#X)">{body}</g></svg>')


def uses(*items):
    return '<g class="c3">' + ''.join(f'<use xlink:href="#{k}" x="{x}" y="{y}"/>' for k, x, y in items) + '</g>'


def page(symbols, items, dic, **kw):
    svg = V.parse_svg(svg_of(symbols, uses(*items)))
    return V.SvgPage(svg, dic, **kw)


def spans_of(pg, mode='rawdict'):
    return pg.get_text(mode)['blocks'][0]['lines'][0]['spans']


# --------------------------------------------------------------------------------------------- paths and matrices

def test_parse_path_reads_absolute_move_line_curve_close():
    cmds = V.parse_path('M1,2L3,4 5,6C7,8 9,10 11,12Z')
    assert cmds == [('M', (1, 2)), ('L', (3, 4)), ('L', (5, 6)), ('C', (7, 8), (9, 10), (11, 12)), ('Z',)]
    assert V.parse_path('M0-1L.5-.25') == [('M', (0, -1)), ('L', (0.5, -0.25))]
    assert V.parse_path('M1 2 3 4') == [('M', (1, 2)), ('L', (3, 4))]


def test_parse_path_refuses_relative_and_unknown_commands():
    with pytest.raises(ValueError):
        V.parse_path('M0,0H5')


def test_parse_matrix_and_apply():
    assert V.parse_matrix(None) == (1, 0, 0, 1, 0, 0)
    m = V.parse_matrix('matrix(2,0,0-3,10,20)')
    assert m == (2, 0, 0, -3, 10, 20)
    assert V.apply(m, (1, 1)) == (12, 17)
    assert V.parse_matrix('translate(5)') == (1, 0, 0, 1, 5, 0)
    assert V.parse_matrix(' translate(5, 7)') == (1, 0, 0, 1, 5, 7)
    with pytest.raises(ValueError):
        V.parse_matrix('rotate(3)')


def test_shape_hash_is_the_path_text():
    assert V.shape_hash('M0,0') == V.shape_hash('M0,0') != V.shape_hash('M0,1')


def test_font_family_drops_the_subset_suffix():
    assert V.font_family('WtKnollTextMedium01Aig44') == 'WtKnollTextMedium'
    assert V.font_family('WtMulberryTextRegular01A') == 'WtMulberryTextRegular'
    assert V.font_family('OpusStd') == 'OpusStd'


# --------------------------------------------------------------------------------------------------- parse_svg

def test_parse_svg_glyphs_paths_styles_and_scale():
    css = ('.c1{fill:none;stroke-width:.4;stroke:rgb(1%,1%,1%)}.c6{fill-rule:evenodd;fill:rgb(1%,1%,1%);stroke-width:.2;stroke:rgb(1%,1%,1%)}'
           '.c9{fill:rgb(1%,1%,1%)}')
    body = (uses(('a', 10, 20), ('b', 30.5, 40))
            + '<path class="c1" d="M0,0L0-17" transform="matrix(.998,0,0-.998,26,73)"/>'          # a stem
            + '<path class="c6" d="M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0ZM0,0" transform="matrix(.998,0,0-.998,5,6)"/>'
            + '<path style="fill-rule:evenodd;fill:rgb(1%,1%,1%);" d="M1,1L5,1L5,3L1,3Z"/>'          # a beam, no class
            + '<path class="c9" d="M0,0L4,0" transform="translate(7,8)"/>')
    svg = V.parse_svg(svg_of('abc', body, '0 0 476.15 635.77', css))
    assert svg['size'] == (476.15, 635.77)
    assert svg['glyphs'] == [(V.shape_hash(SHAPES['a']), 10, 20), (V.shape_hash(SHAPES['b']), 30.5, 40)]
    stem, tie, beam, filled = svg['paths']          # the symbols' own paths are not drawn
    # the exported scale .998 is the rounded SX / SY
    (_, p0), (_, p1) = stem['cmds']
    assert p0 == pytest.approx((26, 73))
    assert p1 == pytest.approx((26, 73 + 17 * V.SY))
    assert stem['stroke']
    assert not stem['fill']
    assert stem['width'] == pytest.approx(0.4 * V.SX)
    assert tie['fill']
    assert tie['stroke']
    assert [c[0] for c in tie['cmds']] == ['M', 'C', 'C', 'Z', 'M']
    assert beam['fill']
    assert not beam['stroke']
    assert beam['width'] == 0.0
    assert filled['cmds'][0] == ('M', (7, 8))
    assert filled['fill']


def test_parse_svg_skips_a_use_of_a_symbol_without_outline():
    text = (f'<svg {NS} viewBox="0 0 10 10"><defs><symbol id="e"/><symbol id="s"><path d=""/></symbol></defs>'
            '<use xlink:href="#e" x="1" y="1"/><use xlink:href="#s" x="1" y="1"/><use xlink:href="#zz" x="2" y="2"/></svg>')
    assert V.parse_svg(text)['glyphs'] == []


# ------------------------------------------------------------------------------------------------ dictionary

def test_build_dictionary_takes_the_most_frequent_reading_and_reports_conflicts():
    c = {'h1': {('F', 'a', 9.7, (0, -7, 5, 2)): 5, ('F', 'a', 9.71, (0, -7, 5, 2)): 2, ('F', 'b', 9.7, (0, 0, 1, 1)): 1},
         'h2': {('F', 'x', 9.7, (0, 0, 2, 2)): 3, ('F', 'x', 9.7, (0, 0, 3, 3)): 1},
         'h3': {('F', 'H', 7.0, (0, 0, 2, 2)): 6, ('G', 'H', 7.0, (0, 0, 2, 2)): 2, ('G', 'H', 8.0, (0, 0, 2, 2)): 1}}
    dic, conflicts = V.build_dictionary(c)
    assert dic['h1'] == ['F', 'a', 9.7, [0, -7, 5, 2], []]
    assert dic['h2'] == ['F', 'x', 9.7, [0, 0, 2, 2], []]
    assert dic['h3'][:2] == ['F', 'H']
    assert dic['h3'][4] == ['G']              # the other font of the same outline
    assert set(conflicts) == {'h1', 'h3'}


def test_load_dictionary_roundtrip(tmp_path):
    p = tmp_path / 'd.json'
    p.write_text('{"h": ["F", "a", 9.7, [0, -7, 5, 2]]}', encoding='utf-8')
    assert V.load_dictionary(p) == {'h': ['F', 'a', 9.7, [0, -7, 5, 2]]}


def test_dict_path_is_under_the_version_directory():
    from sjjrs import config
    assert V.dict_path(V.DATA) == V.DATA / f'V{config.version()}' / 'svg_glyphs.json'


def test_dict_fresh_tracks_the_pdf_and_jwpub_files_it_was_learned_from(tmp_path, monkeypatch):
    (tmp_path / 'jwpub').mkdir()
    (tmp_path / 'sjjls_H.pdf').write_bytes(b'1')
    (tmp_path / 'jwpub' / 'sjj_H.jwpub').write_bytes(b'1')
    out = tmp_path / 'd.json'
    assert not V.dict_fresh(['H', 'E'], data=tmp_path, out=out)        # nothing written yet
    monkeypatch.setattr(V, '_learn_lang', lambda lang, data: ({}, 0, []) if lang == 'H' else None)
    V.learn(['H', 'E'], out=out, data=tmp_path, log=lambda m: None, jobs=1)
    assert V.dict_fresh(['H', 'E'], data=tmp_path, out=out)
    (tmp_path / 'sjjls_H.pdf').write_bytes(b'2')                       # the PDF changed since
    assert not V.dict_fresh(['H', 'E'], data=tmp_path, out=out)


def test_match_page_pairs_characters_with_glyphs_by_position():
    chars = [('F', 'a', 9.7, 100.0, 200.0, (0, 0, 5, 5)), ('F', 'b', 9.7, 120.0, 200.0, (0, 0, 5, 5)),
             ('F', 'c', 9.7, 140.0, 230.0, (0, 0, 5, 5))]
    tx, ty = -20.4, -7.1
    glyphs = [('ha', V.SX * 100 + tx, V.SY * 200 + ty), ('hb', V.SX * 120 + tx, V.SY * 200 + ty),
              ('hc', V.SX * 140 + tx + 0.01, V.SY * 230 + ty), ('hx', 5.0, 5.0)]
    taken = set()
    off, pairs, miss = V.match_page(chars, glyphs, taken)
    assert off == (-20.5, -7.0) or off == (-20.0, -7.0) or abs(off[0] - tx) < 0.6
    assert [(c[1], g[0]) for c, g in pairs] == [('a', 'ha'), ('b', 'hb'), ('c', 'hc')]
    assert miss == 0
    assert len(taken) == 3
    # a character with no glyph near it is a miss
    off, pairs, miss = V.match_page(chars + [('F', 'z', 9.7, 300.0, 100.0, (0, 0, 1, 1))], glyphs, set())
    assert miss == 1
    assert len(pairs) == 3
    assert V.match_page(chars, [], set()) == (None, [], 3)


def test_learn_dictionary_counts_the_readings(monkeypatch):
    chars = [('WtKnollTextMedium01uaaAO', 'a', 9.7, 100.0, 200.0, (100.0, 193.0, 105.0, 202.0))]
    glyphs = [('ha', V.SX * 100 - 20.4, V.SY * 200 - 7.1), ('hb', V.SX * 100 - 20.4, V.SY * 200 - 7.1)]
    monkeypatch.setattr(V, 'pdf_chars', lambda page: chars)
    monkeypatch.setattr(V, 'parse_svg', lambda text: {'glyphs': glyphs})
    songs = [SimpleNamespace(number=1, pages=[0]), SimpleNamespace(number=2, pages=[0])]
    logged = []
    dic = V.learn_dictionary('H', {0: None}, songs, {1: 'x'}, log=logged.append)
    assert dict(dic['ha']) == {('WtKnollTextMedium', 'a', 9.7, (0.0, -7.0, 5.0, 2.0)): 1}
    assert len(logged) == 1
    assert 'without a PDF character' in logged[0]          # the second glyph stays unmatched


def test_split_accent_of_a_precomposed_letter():
    assert V.split_accent('ö', 'WtKnollTextMedium') == ('o', '¨')
    assert V.split_accent('ő', 'WtMulberryTextRegular') == ('o', '˝')
    assert V.split_accent('Á', 'WtKnollTextMedium') == ('A', '´')
    assert V.split_accent('o', 'WtKnollTextMedium') is None
    assert V.split_accent('ö', 'OpusStd') is None
    assert V.split_accent('ß', 'WtKnollTextMedium') is None


def test_learn_dictionary_reads_a_precomposed_letter_as_letter_plus_accent(monkeypatch):
    font = 'WtKnollTextMedium01uaaAO'
    chars = [(font, 'ö', 9.7, 100.0, 200.0, (100.0, 193.0, 105.0, 202.0)),
             (font, 'ä', 9.7, 120.0, 200.0, (120.0, 193.0, 125.0, 202.0))]
    ox, oy = V.SX * 100 - 20.4, V.SY * 200 - 7.1
    glyphs = [('ho', ox, oy), ('hdots', ox + 1.0, oy - 6.0),                           # o and its accent
              ('ha', ox + V.SX * 20, oy)]                                         # an a without an accent glyph
    monkeypatch.setattr(V, 'pdf_chars', lambda page: chars)
    monkeypatch.setattr(V, 'parse_svg', lambda text: {'glyphs': glyphs})
    dic = V.learn_dictionary('X', {0: None}, [SimpleNamespace(number=1, pages=[0])], {1: 'x'}, log=lambda m: None)
    assert dict(dic['ho']) == {('WtKnollTextMedium', 'o', 9.7, (0.0, -7.0, 5.0, 2.0)): 1}
    assert list(dic['hdots']) == [('WtKnollTextMedium', '¨', 9.7, (0.0, -7.0102, 0.193, 1.8818))]
    assert list(dic['ha']) == [('WtKnollTextMedium', 'ä', 9.7, (0.0, -7.0, 5.0, 2.0))]          # one outline: stays precomposed


# -------------------------------------------------------------------------------------------------- SvgPage

KNOLL, MUL, OPUS, CHORD = 'WtKnollTextMedium', 'WtMulberryTextRegular', 'OpusStd', 'OpusPlainChordsStd'


def test_touching_letters_make_one_span_and_a_gap_a_new_one():
    dic = dictionary(a=(KNOLL, 'M', 9.7, (0, -7, 7, 2)), b=(KNOLL, 'i', 9.7, (0, -7, 2, 2)), c=(KNOLL, 'n', 9.7, (0, -7, 5, 2)))
    pg = page('abc', [('a', 10, 50), ('b', 17.1, 50), ('c', 19.1, 50), ('a', 40, 50)], dic)
    sp = spans_of(pg)
    assert [s['text'] for s in sp] == ['Min', 'M']
    assert sp[0]['font'] == KNOLL
    assert sp[0]['size'] == 9.7
    c0 = sp[0]['chars'][0]
    assert c0['origin'] == (pytest.approx(10 / V.SX), pytest.approx(50 / V.SY))
    assert c0['bbox'][2] - c0['bbox'][0] == pytest.approx(7)
    assert sp[0]['bbox'][0] == c0['bbox'][0]
    assert sp[0]['origin'] == c0['origin']


def test_a_hyphen_is_a_span_of_its_own_in_the_lyrics():
    dic = dictionary(a=(KNOLL, 'M', 9.7, (0, -7, 5, 2)), b=(KNOLL, '-', 9.7, (0, -7, 3, 2)), c=(KNOLL, 'n', 9.7, (0, -7, 5, 2)))
    pg = page('abc', [('a', 10, 50), ('b', 15, 50), ('c', 18, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['M', '-', 'n']


def test_an_accent_in_the_lyrics_gets_the_covering_space_of_the_pdf():
    # t, then the raised accent, then the letter that the accent belongs to (drawn back to the left)
    dic = dictionary(a=(KNOLL, 't', 9.7, (0, -7, 3.4, 2)), b=(KNOLL, '´', 9.7, (0, -7, 0.2, 2)), c=(KNOLL, 'o', 9.7, (0, -7, 5, 2)))
    pg = page('abc', [('a', 10, 50), ('b', 15.6, 44), ('c', 13.4, 50)], dic)
    sp = spans_of(pg)
    assert [s['text'] for s in sp] == ['t ', '´o']
    # fix_accents of the extractor fuses them back into one letter and drops the space
    raw = pg.get_text('rawdict')
    X.fix_accents(raw)
    assert [s['text'] for s in raw['blocks'][0]['lines'][0]['spans']] == ['t', 'ó']


def test_a_lone_accent_before_the_letter_has_no_covering_space_when_it_starts_the_line():
    dic = dictionary(b=(KNOLL, '´', 9.7, (0, -7, 0.2, 2)), c=(KNOLL, 'o', 9.7, (0, -7, 5, 2)))
    pg = page('bc', [('b', 15.6, 44), ('c', 13.4, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['´o']


def test_mulberry_text_gets_spaces_at_word_gaps_and_keeps_its_accents_inline():
    dic = dictionary(a=(MUL, 'A', 10.2, (0, -7, 6, 2)), b=(MUL, 'b', 10.2, (0, -7, 5, 2)), c=(MUL, '´', 10.2, (0, -7, 0.2, 2)),
                     d=(MUL, 'e', 10.2, (0, -7, 5, 2)))
    # 'Ab' (gap of a space) 'é' with the accent drawn first, then a far away run
    pg = page('abcd', [('a', 10, 50), ('b', 16, 50), ('c', 25, 43), ('d', 22.5, 50), ('a', 200, 50)], dic)
    sp = spans_of(pg)
    assert [s['text'] for s in sp] == ['Ab ´e', 'A']
    raw = pg.get_text('rawdict')
    X.fix_accents(raw)
    assert raw['blocks'][0]['lines'][0]['spans'][0]['text'] == 'Ab é'


def test_an_accent_that_heads_a_mulberry_span_joins_the_letter_below_it():
    dic = dictionary(a=(MUL, '´', 8.0, (0, -6, 0.2, 2)), b=(MUL, 'A', 8.0, (0, -6, 5, 2)))
    pg = page('ab', [('a', 13, 40), ('b', 10, 47)], dic)
    sp = spans_of(pg)
    assert [s['text'] for s in sp] == ['´A']
    assert sp[0]['base'] == pytest.approx(47 / V.SY)


def test_text_printed_twice_is_dropped_but_a_notehead_pair_is_kept():
    dic = dictionary(a=(KNOLL, 'M', 9.7), b=(KNOLL, 'i', 9.7), c=(OPUS, 'œ', 17.0, (0, -13, 7, 3)), d=(OPUS, '˙', 17.0, (0, -13, 7, 3)))
    # a letter repeated 0.01 pt away after another glyph (text) is dropped; the same notehead twice, not in a row, stays
    pg = page('abcd', [('a', 10, 50), ('b', 17, 50), ('a', 10.01, 50), ('c', 60, 80), ('d', 90, 80), ('c', 60, 80)], dic)
    chars = [c['c'] for s in spans_of(pg) for c in s['chars']]
    assert chars.count('M') == 1
    assert chars.count('œ') == 2
    # directly repeated glyph (MuPDF's own rule) is dropped even for music
    pg = page('c', [('c', 60, 80), ('c', 60, 80)], dic)
    assert len(spans_of(pg)) == 1


def test_unknown_shapes_are_counted_not_dropped_silently():
    pg = page('ab', [('a', 10, 50), ('b', 20, 50), ('b', 30, 50)], dictionary(a=(KNOLL, 'M', 9.7)))
    assert pg.unknown == {V.shape_hash(SHAPES['b']): 2}
    assert [s['text'] for s in spans_of(pg)] == ['M']


def test_an_outline_shared_by_two_fonts_takes_the_font_of_the_span():
    dic = {V.shape_hash(SHAPES['a']): [MUL, 'R', 7.0, [0, -5, 4, 2], []],
           V.shape_hash(SHAPES['b']): [MUL, 'H', 7.0, [0, -5, 4, 2], ['MEPSMulberry-Regular']],
           V.shape_hash(SHAPES['c']): ['MEPSMulberry-Regular', '.', 7.0, [0, -5, 2, 2], []]}
    # a glyph whose alternative is not the span's font keeps its own font
    pg = page('abc', [('c', 10, 50), ('b', 12, 50), ('a', 16, 50)], dic)
    assert [(s['font'], s['text']) for s in spans_of(pg)] == [('MEPSMulberry-Regular', '.H'), (MUL, 'R')]


def test_a_word_starts_after_punctuation_in_the_lyrics():
    dic = dictionary(a=(KNOLL, 'k', 9.7, (0, -7, 5, 2)), b=(KNOLL, ',', 9.7, (0, -7, 2, 2)), c=(KNOLL, 'n', 9.7, (0, -7, 5, 2)))
    pg = page('abc', [('a', 10, 50), ('b', 15, 50), ('c', 17, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['k,', 'n']


def test_the_chord_font_m_before_a_is_the_ma_of_a_major_seventh():
    dic = dictionary(a=(CHORD, '‹', 8.5, (0, -6, 6, 2)), b=(CHORD, '„', 8.5, (0, -6, 3, 2)), c=(CHORD, '7', 8.5, (0, -6, 4, 2)),
                     d=(CHORD, 'ˆ', 8.5, (0, -6, 2, 2)))
    pg = page('abc', [('a', 10, 50), ('b', 16, 50), ('c', 19, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['Œ„7']
    # 'm' + 'add' (a, d, d) stays a minor chord
    pg = page('abd', [('a', 10, 50), ('b', 16, 50), ('d', 19, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['‹„ˆ']
    # a minor chord on its own, and the last glyph of the page
    pg = page('a', [('a', 10, 50)], dic)
    assert [s['text'] for s in spans_of(pg)] == ['‹']


def test_dict_mode_has_no_chars_and_the_page_is_not_changed_by_the_reader():
    pg = page('a', [('a', 10, 50)], dictionary(a=(KNOLL, 'M', 9.7)))
    d = pg.get_text('dict')
    assert 'chars' not in spans_of(pg, 'dict')[0]
    assert spans_of(pg, 'dict')[0]['text'] == 'M'
    raw = pg.get_text('rawdict')
    raw['blocks'][0]['lines'][0]['spans'][0]['chars'][0]['c'] = 'X'
    assert pg.get_text('rawdict')['blocks'][0]['lines'][0]['spans'][0]['chars'][0]['c'] == 'M'


def test_the_page_feeds_the_pdf_extractor_page():
    """sjj_extract.Page reads lyrics, chords and music glyphs from it."""
    dic = dictionary(a=(KNOLL, 'M', 9.7, (0, -7, 7, 2)), b=(KNOLL, 'i', 9.7, (0, -7, 2, 2)), c=(OPUS, 'œ', 17.0, (0, -13, 7, 3)),
                     d=(CHORD, 'F', 8.5, (0, -6, 5, 2)), e=(MUL, 'x', 10.2, (0, -7, 5, 2)))
    body = uses(('a', 10, 300), ('b', 17, 300), ('c', 60, 80), ('d', 40, 20), ('e', 200, 50))
    body += '<path class="c1" d="M0,0L0-17" transform="matrix(.998,0,0-.998,26,73)"/>'
    p = X.Page(V.SvgPage(V.parse_svg(svg_of('abcde', body, css='.c1{fill:none;stroke-width:.4;stroke:rgb(1%,1%,1%)}')), dic, 5), 1)
    assert [w.text for w in p.lyrics] == ['Mi']
    assert [w.text for w in p.chords] == ['F']
    assert [g.ch for g in p.glyphs] == ['œ']
    assert [w.text for w in p.texts] == ['x']
    assert len(p.vlines) == 1
    assert p.vlines[0].w == pytest.approx(0.4, abs=0.001)


# ----------------------------------------------------------------------------------------------- drawings

def draw(css, body):
    return V.SvgPage(V.parse_svg(svg_of('a', body, css=css)), {}).get_drawings()


STROKE = '.s{fill:none;stroke-width:.4;stroke:rgb(1%,1%,1%)}'
FILL = '.f{fill-rule:evenodd;fill:rgb(1%,1%,1%)}'
BOTH = '.b{fill:rgb(1%,1%,1%);stroke-width:.2;stroke:rgb(1%,1%,1%)}'


def test_drawings_are_pymupdf_like_items_in_pdf_units():
    ds = draw(STROKE + FILL + BOTH,
              '<path class="s" d="M0,0L10,0"/>'
              '<path class="f" d="M0,0L4,0L4,2L0,2"/>'
              '<path class="f" d="M0,0L4,0L4,2Z"/>'
              '<path class="b" d="M0,0C1,1 2,1 3,0L3,3"/>')
    line, open_poly, closed_poly, mixed = ds
    assert line['type'] == 's'
    assert line['width'] == pytest.approx(0.4 / V.SX)
    kind, a, b = line['items'][0]
    assert kind == 'l'
    assert (a.x, a.y) == (0, 0)
    assert b.x == pytest.approx(10 / V.SX)
    assert open_poly['type'] == 'f'
    assert open_poly['width'] is None
    assert len(open_poly['items']) == 3
    assert len(closed_poly['items']) == 3
    assert closed_poly['items'][-1][2].x == 0            # Z draws the closing line
    assert mixed['type'] == 'fs'
    assert [i[0] for i in mixed['items']] == ['c', 'l']
    kind, p0, c1, c2, p3 = mixed['items'][0]
    assert kind == 'c'
    assert p3.x == pytest.approx(3 / V.SX)


def test_a_closed_outline_of_two_curves_is_a_tie_whatever_its_flags():
    body = ('<path class="s" d="M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0ZM0,0"/>'        # stroke only, as the export may split it
            '<path class="f" d="M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0ZM0,0"/>'
            '<path class="s" d="M0,0C1,1 2,1 3,0"/>')
    a, b, c = draw(STROKE + FILL, body)
    assert a['type'] == 'fs'
    assert b['type'] == 'fs'
    assert c['type'] == 's'
    assert all(i[0] == 'c' for i in a['items'])
    assert len(a['items']) == 2        # the Z of a closed curve adds no line


# ------------------------------------------------------------------------------------------------- the jwpub

def make_jwpub(tmp_path, songs):
    """A .jwpub (zip of a zip with the SVGs) and its extracted database (Document / Multimedia tables)."""
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, 'w') as z:
        for n, text in songs.items():
            z.writestr(f'1102016{800 + n}_H_sub.svg', text)
    path = tmp_path / 'sjj_H.jwpub'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('contents', inner.getvalue())
    con = sqlite3.connect(str(tmp_path / 'sjj_H.db'))
    con.executescript('create table Document(DocumentId integer, ChapterNumber integer);'
                      'create table Multimedia(MultimediaId integer, MimeType text, FilePath text);'
                      'create table DocumentMultimedia(DocumentId integer, MultimediaId integer);')
    con.execute('insert into Document values (0, null)')
    for n in songs:
        con.execute('insert into Document values (?, ?)', (n, n))
        con.execute('insert into Multimedia values (?, ?, ?)', (n, 'image/svg+xml', f'1102016{800 + n}_H_sub.svg'))
        con.execute('insert into DocumentMultimedia values (?, ?)', (n, n))
    con.execute("insert into Multimedia values (99, 'image/jpeg', 'x.jpg')")
    con.execute('insert into DocumentMultimedia values (1, 99)')
    con.commit()
    con.close()
    return path


def test_jwpub_svgs_and_open_svg_doc(tmp_path):
    text = svg_of('a', uses(('a', 10, 50)))
    jw = make_jwpub(tmp_path, {1: text, 2: text})
    assert V.jwpub_svgs(jw) == {1: text, 2: text}
    dic = dictionary(a=(KNOLL, 'M', 9.7))
    doc = V.open_svg_doc(jw, dic=dic)
    assert [p.number for p in doc] == [1, 2]
    assert isinstance(doc, V.SvgDoc)
    assert [p.number for p in V.open_svg_doc(jw, dic=dic, songs={2})] == [2]


def test_learn_writes_the_dictionary_and_skips_a_language_without_files(tmp_path, monkeypatch):
    from collections import Counter, defaultdict
    log = []
    part = defaultdict(Counter, {'h': Counter({('F', 'a', 9.7, (0, 0, 1, 1)): 2})})
    monkeypatch.setattr(V, '_learn_lang', lambda lang, data: (part, 7, ['a note']) if lang == 'H' else None)
    out = tmp_path / 'out' / 'd.json'
    dic = V.learn(['H', 'E'], out=out, data=tmp_path, log=log.append, jobs=1)
    assert dic == {'h': ['F', 'a', 9.7, [0, 0, 1, 1], []]}
    assert V.load_dictionary(out) == dic
    assert any('E: needs' in l for l in log)
    assert any('1 shapes' in l for l in log)
    assert 'a note' in log
    assert 'H: 1 glyph shapes from 7 songs' in log


def test_learn_lang_reads_the_pdf_and_the_jwpub(tmp_path, monkeypatch):
    import pymupdf
    assert V._learn_lang('H', tmp_path) is None
    (tmp_path / 'jwpub').mkdir()
    (tmp_path / 'sjjls_H.pdf').write_bytes(b'')
    (tmp_path / 'jwpub' / 'sjj_H.jwpub').write_bytes(b'')
    monkeypatch.setattr(pymupdf, 'open', lambda path: ['doc'])
    monkeypatch.setattr(X, 'find_songs', lambda doc: [SimpleNamespace(number=1, pages=[0])])
    monkeypatch.setattr(V, 'jwpub_svgs', lambda jw: {1: 'svg'})
    monkeypatch.setattr(V, 'learn_dictionary', lambda lang, doc, songs, svgs, log=print: (log('m'), {'h': 1})[1])
    assert V._learn_lang('H', tmp_path) == ({'h': 1}, 1, ['m'])


def test_main_extract_reads_the_whole_jwpub_and_passes_the_song_selection(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(V, 'open_svg_doc', lambda jw, **kw: seen.setdefault('doc', ('doc', jw, kw)))
    monkeypatch.setattr(X, 'extract', lambda doc, out, songs: seen.update(out=out, songs=songs))
    V.main(['extract', 'x.jwpub', '-o', str(tmp_path), '--songs', '1-3', '--jobs', '1'])
    assert seen['doc'] == ('doc', 'x.jwpub', {})
    assert seen['songs'] == ['1-3']
    assert seen['out'] == str(tmp_path)
    called = {}
    monkeypatch.setattr(V, 'learn', lambda langs: called.update(langs=langs))
    V.main(['learn', '--langs', 'H'])
    assert called == {'langs': ['H']}


# --------------------------------------------------------- the changes of sjj_extract that the SVG route needed

def word(text, x0, x1, y=50.0, font='WtMulberryTextDemiItalic', size=8.0):
    return X.Word(text, x0, x1, y, font, size)


def test_merge_text_runs_joins_words_of_one_phrase_on_one_baseline():
    out = X.merge_text_runs([word('1.', 10, 14), word('versszak', 16, 40), word('Refrén', 60, 80),
                             word('x', 90, 94, y=60), word('y', 95, 99, y=60, font='WtMulberryTextRegular'),
                             word('a ', 110, 120, y=70), word('b', 118.5, 125, y=70), word('c', 140, 145, y=70)])
    assert [(w.text, w.x0, w.x1) for w in out] == [('1. versszak', 10, 40), ('Refrén', 60, 80), ('x', 90, 94), ('y', 95, 99),
                                                   ('a  b', 110, 125), ('c', 140, 145)]       # overlapping words join too


def span(text, font='WtMulberryTextRegular01A', size=10.2, x=100.0):
    chars, cx = [], x
    for ch in text:
        chars.append({'c': ch, 'origin': (cx, 50.0), 'bbox': (cx, 43.0, cx + (0.2 if ch in '´¨˝' else 5.0), 52.0)})
        cx += 0.0 if ch in '´¨˝' else 5.0
    return {'font': font, 'size': size, 'chars': chars, 'text': text, 'origin': chars[0]['origin'],
            'bbox': (x, 43.0, cx, 52.0)}


def raw_of(*spans):
    return {'blocks': [{'lines': [{'spans': list(spans)}]}]}


def test_fix_accents_rejoins_a_mulberry_text_cut_at_its_accent():
    # '(Jelen' + accent + 'esek 4:11)': the text is one span again when no word gap is left
    a, acc, b = span('(Jelen'), span('´', x=130.0), span('esek 4:11)', x=130.0)
    raw = X.fix_accents(raw_of(a, acc, b))
    texts = [s['text'] for s in raw['blocks'][0]['lines'][0]['spans']]
    assert texts == ['(Jelenések 4:11)', '', '']
    assert raw['blocks'][0]['lines'][0]['spans'][0]['bbox'][2] == b['bbox'][2]


def test_fix_accents_keeps_words_apart_when_the_covering_space_is_a_real_gap():
    a = span('(Lásd mégy: ')
    acc, b = span('´', x=200.0), span('Ezs 9:6)', x=200.0)
    raw = X.fix_accents(raw_of(a, acc, b))
    texts = [''.join(c['c'] for c in s['chars']) for s in raw['blocks'][0]['lines'][0]['spans']]
    assert texts == ['(Lásd mégy: ', '', 'Ézs 9:6)']


def test_fix_accents_origin_of_a_span_that_started_with_an_accent_is_the_letter():
    acc = span('´A')
    acc['chars'][0]['origin'] = (100.0, 44.0)
    acc['origin'] = (100.0, 44.0)
    acc['chars'][0]['bbox'] = (96.0, 43.0, 96.2, 52.0)
    acc['bbox'] = (96.0, 43.0, 105.0, 52.0)
    raw = X.fix_accents(raw_of(acc))
    s = raw['blocks'][0]['lines'][0]['spans'][0]
    assert s['text'] == 'Á'
    assert s['origin'][1] == 50.0
    assert s['bbox'] == (100.0, 43.0, 105.0, 52.0)                       # starts at the letter, not at the accent


def test_a_german_umlaut_on_an_a_is_fused_too():
    raw = X.fix_accents(raw_of(span('¨a', font='WtKnollTextMedium01uaaAO', size=9.7)))
    assert ''.join(c['c'] for c in raw['blocks'][0]['lines'][0]['spans'][0]['chars']) == 'ä'


def test_the_two_pdf_page_typos_are_also_fixed_by_song_number():
    words = [word('Ie', 0, 5), word('Iát', 6, 9), word('Isten', 10, 15)]
    X.fix_lyric_typos(words, 99, song=5)
    assert [w.text for w in words] == ['le', 'Iát', 'Isten']
    X.fix_lyric_typos(words, 99, song=127)
    assert [w.text for w in words] == ['le', 'lát', 'Isten']
    words = [word('Ie', 0, 5)]
    X.fix_lyric_typos(words, 14)
    assert words[0].text == 'le'


def test_extract_parallel_merges_the_parts_and_reports_in_song_order(tmp_path, monkeypatch):
    import concurrent.futures
    import json

    def fake_chunk(jwpub, out, numbers, dic_path=None):
        from pathlib import Path
        Path(out).mkdir(parents=True, exist_ok=True)
        for n in numbers:
            (Path(out) / f'{n:03d}_x.musicxml').write_text('x', encoding='utf-8')
        (Path(out) / 'report.json').write_text(json.dumps([{'number': n} for n in numbers]), encoding='utf-8')

    monkeypatch.setattr(V, '_extract_chunk', fake_chunk)
    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', concurrent.futures.ThreadPoolExecutor)
    V.extract_parallel('x.jwpub', tmp_path / 'out', [3, 1, 2, 5, 4], jobs=2)
    out = tmp_path / 'out'
    assert sorted(p.name for p in out.glob('*.musicxml')) == [f'{n:03d}_x.musicxml' for n in range(1, 6)]
    assert [r['number'] for r in json.loads((out / 'report.json').read_text(encoding='utf-8'))] == [1, 2, 3, 4, 5]
    assert not list(out.glob('part*'))
    # one job runs in this process
    V.extract_parallel('x.jwpub', tmp_path / 'one', [1, 2], jobs=5)
    assert len(list((tmp_path / 'one').glob('*.musicxml'))) == 2


def test_main_extract_with_jobs_uses_the_parallel_extraction(monkeypatch):
    seen = {}
    monkeypatch.setattr(V, 'extract_parallel', lambda jw, out, numbers, jobs: seen.update(n=list(numbers), jobs=jobs))
    V.main(['extract', 'x.jwpub', '-o', 'o', '--songs', '1-3', '5', '--jobs', '4'])
    assert seen == {'n': [1, 2, 3, 5], 'jobs': 4}
