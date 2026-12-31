"""Mutation step 162: split_chord and chord_rows of svg_lead_text (chord symbol splitting, row grouping, degree signs, filters)."""
import pytest

import svg_lead_text as T
import svg_score as V
from test_svg_lead import LINES, square, svg_of


def chord_page(glyphs, tops=(100,)):
    """(svg, dic) with glyphs [(char, x, y)] or [(char, x, y, kind)], every glyph 4 wide; staves have their top line at `tops`."""
    dic, drawn = {}, []
    for g in glyphs:
        ch, x, y = g[:3]
        kind = g[3] if len(g) > 3 else 'text'
        d = square(0, -6 - 0.01 * (ord(ch) + (0 if kind == 'text' else 1000)), 4, 0)
        dic[V.shape_hash(d)] = {'kind': kind, 'char': ch, 'font': 'Carlito', 'size': 9.0, 'box': [0.0, -6.0, 4.0, 0.0],
                                'ext': 6.0, 'src': 'text'}
        drawn.append((d, x, y))
    lines = [(y + t - 10, x0, x1) for t in tops for y, x0, x1 in LINES]
    return svg_of(drawn, lines), dic


def rows(glyphs, tops=(100,), with_x=False):
    svg, dic = chord_page(glyphs, tops)
    return T.chord_rows(svg, dic, with_x)


def word(s, x, y, step=4.0):
    return [(c, x + i * step, y) for i, c in enumerate(s)]


# ------------------------------------------------------------------------------------------------------ split_chord

def test_split_chord_splits_after_a_lower_case_letter_a_digit_or_a_full_stop():
    assert T.split_chord('aD') == ['a', 'D']
    assert T.split_chord('erintonDm') == ['erinton', 'Dm']
    assert T.split_chord('2D') == ['2', 'D']
    assert T.split_chord('2.D') == ['2.', 'D']
    assert T.split_chord('ADm') == ['ADm']              # an upper-case letter before it: no split
    assert T.split_chord('Dm') == ['Dm']
    assert T.split_chord('') == []


# ------------------------------------------------------------------------------------------------------ chord_rows

def test_chord_rows_symbols_with_sharps_flats_and_the_filter_of_glyph_kinds():
    glyphs = (word('D', 10, 90) + [('#', 14, 90, 'music')] + word('E', 30, 90) + [('b', 34, 90, 'music')]
              + [('X', 60, 90, 'music'), ('´', 70, 90)])
    assert rows(glyphs) == [(90.0, ['D#', 'Eb'], '')]


def test_chord_rows_the_row_is_the_rounded_first_baseline_of_its_group():
    (y, symbols, text), = rows(word('D', 10, 90.26) + word('m', 14, 90.9))
    assert y == pytest.approx(90.3)
    assert symbols == ['Dm']
    assert text == ''


def test_chord_rows_baselines_exactly_chord_dy_apart_are_one_row():
    (y, symbols, text), = rows(word('D', 10, 2.6) + word('m', 14, 0.0), tops=(10,))
    assert y == 0.0
    assert symbols == ['Dm']


def test_chord_rows_degree_sign_joins_the_nearest_row_it_follows():
    glyphs = word('B', 10, 90) + word('C', 10, 80) + [('°', 16, 86)]
    assert rows(glyphs) == [(80.0, ['C'], ''), (90.0, ['B°'], '')]
    assert rows(word('B', 10, 90) + [('°', 14.5, 86)]) == [(90.0, ['B°'], '')]    # gap 0.5
    assert rows(word('B', 10, 90) + [('°', 14, 86)]) == [(90.0, ['B'], '')]            # gap 0: not following
    assert rows(word('B', 10, 90) + [('°', 17, 86)]) == [(90.0, ['B'], '')]            # gap 3: too far
    assert rows(word('B', 10, 90) + [('°', 16, 78)]) == [(90.0, ['B'], '')]            # 12 above: too far
    assert rows(word('B', 10, 90) + [('°', 16, 77.5)]) == [(90.0, ['B'], '')]
    assert rows(word('B', 10, 90) + [('°', 16, 78.5)]) == [(90.0, ['B°'], '')]


def test_chord_rows_only_rows_between_0_and_22_above_a_staff_top_and_later_rows_still_count():
    assert rows(word('D', 10, 50) + word('E', 10, 90)) == [(90.0, ['E'], '')]       # the first is skipped, not a stop
    assert rows(word('D', 10, 78)) == []                                             # exactly 22
    assert rows(word('D', 10, 78.5)) == [(78.5, ['D'], '')]
    assert rows(word('D', 10, 99.5)) == [(99.5, ['D'], '')]
    assert rows(word('D', 10, 100)) == []                                            # on the top line
    assert rows(word('D', 10, 105)) == []


def test_chord_rows_symbols_are_split_at_gaps_wider_than_3_and_sorted_by_x():
    assert rows(word('D', 10, 90) + word('m', 17, 90)) == [(90.0, ['Dm'], '')]       # gap exactly 3
    assert rows(word('D', 10, 90) + word('A', 17.5, 90)) == [(90.0, ['D', 'A'], '')]
    assert rows(word('m', 14, 90) + word('D', 10, 90)) == [(90.0, ['Dm'], '')]       # drawn in the wrong order
    assert rows(word('D', 10, 90) + word('m', 10, 90.5)) == [(90.0, ['Dm'], '')]     # equal x: order of drawing


def test_chord_rows_full_stop_ends_a_token_and_text_words_are_joined_by_blanks():
    glyphs = word('a.b', 10, 90) + word('D', 40, 90)
    assert rows(glyphs) == [(90.0, ['D'], 'a. b')]


def test_chord_rows_a_symbol_glued_to_text_keeps_the_x_of_its_own_first_glyph():
    glyphs = word('abDm', 10, 90)
    assert rows(glyphs, with_x=True) == [(90.0, [('Dm', 18.0)], 'ab')]
    # two chords glued together: the first piece is a symbol too, so its x shows (it starts at the first glyph, not at 3-2)
    assert rows(word('DmD', 10, 90), with_x=True) == [(90.0, [('Dm', 10.0), ('D', 18.0)], '')]
    assert rows(word('Dm', 10, 90), with_x=True) == [(90.0, [('Dm', 10.0)], '')]
    assert rows(word('D', 10, 90) + word('E', 30, 90), with_x=True) == [(90.0, [('D', 10.0), ('E', 30.0)], '')]


def test_chord_rows_a_row_with_a_non_chord_after_the_first_chord_is_not_a_chord_row():
    assert rows(word('D', 10, 90) + word('x', 30, 90)) == []
    assert rows(word('x', 10, 90)) == []
    assert rows(word('2.', 10, 90) + word('D', 30, 90)) == [(90.0, ['D'], '2.')]
