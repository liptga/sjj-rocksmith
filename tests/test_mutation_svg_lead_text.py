"""Mutation step 161: boundaries and index choices of svg_lead_text (accent fusing, word gaps, text rows, lyric-row filters)."""
import svg_lead_text as T
import svg_score as V
from test_svg_lead import LINES, square, svg_of


def box_entry(ch, box, kind='text'):
    return {'kind': kind, 'char': ch, 'font': 'Carlito', 'size': 9.0, 'box': list(box), 'ext': 6.0, 'src': 'text'}


class Staves:
    """Glyphs [(char, x, y)] on a page with a staff whose top line is at each of `tops` (staff height 16)."""

    def __init__(self, glyphs, tops):
        self.dic, drawn = {}, []
        for ch, x, y in glyphs:
            d = square(0, -6, 4 + 0.01 * ord(ch), 0)
            self.dic[V.shape_hash(d)] = box_entry(ch, (0.0, -6.0, 4 + 0.01 * ord(ch), 0.0))
            drawn.append((d, x, y))
        lines = [(y + t - 10, x0, x1) for t in tops for y, x0, x1 in LINES]
        self.svg = svg_of(drawn, lines)

    def rows(self):
        return T.lyric_rows(self.svg, self.dic)


def chars(row):
    return [e['char'] for _, e in row]


# ------------------------------------------------------------------------------------------------------ fuse_accents

def test_fuse_accents_window_is_the_box_widened_by_1_5_on_both_sides():
    box = (1.0, -7.0, 5.0, 2.0)                      # all four numbers differ: the window is 9.5 .. 16.5 for x=10
    row = [(10.0, box_entry('o', box))]
    for ax, fused in [(9.5, True), (16.5, True), (13.0, True), (9.4, False), (16.6, False)]:
        assert chars(T.fuse_accents(row, [(ax, '´')])) == (['ó'] if fused else ['o']), ax


def test_fuse_accents_picks_the_letter_whose_box_centre_is_nearest_and_the_first_on_a_tie():
    box = (1.0, -7.0, 5.0, 2.0)                      # centres 13 and 17
    row = [(10.0, box_entry('o', box)), (14.0, box_entry('o', box))]
    assert chars(T.fuse_accents(row, [(14.5, '´')])) == ['ó', 'o']
    assert chars(T.fuse_accents(row, [(15.2, '´')])) == ['o', 'ó']
    assert chars(T.fuse_accents(row, [(15.0, '´')])) == ['ó', 'o']          # tie: the first one


# ------------------------------------------------------------------------------------------------------ lyric_text

def test_lyric_text_gap_is_measured_from_the_left_edge_of_the_box_and_a_gap_of_exactly_two_stays_in_the_word():
    box = (2.0, -6.0, 6.0, 0.0)
    assert T.lyric_text([(0.0, box_entry('a', box)), (10.0, box_entry('b', box))]) == [('a', 0.0), ('b', 10.0)]
    box = (0.0, -6.0, 4.0, 0.0)
    assert T.lyric_text([(0.0, box_entry('a', box)), (6.0, box_entry('b', box))]) == [('ab', 0.0)]   # gap 2.0 == WORD_GAP


def test_lyric_text_a_row_that_starts_with_a_hyphen_keeps_the_following_letters():
    box = (0.0, -6.0, 4.0, 0.0)
    row = [(0.0, box_entry('-', box)), (5.0, box_entry('g', box)), (10.0, box_entry('a', box))]
    assert T.lyric_text(row) == [('ga', 0.0)]


# ------------------------------------------------------------------------------------------------------ text_rows

def test_text_rows_a_baseline_difference_of_exactly_the_tolerance_is_a_new_row():
    e = box_entry('a', (0, -6, 4, 0))
    assert sorted(T.text_rows([(0, 10.0, e), (0, 10.5, e)], tol=0.5)) == [10.0, 10.5]


def test_text_rows_keep_the_given_order_of_glyphs_at_the_same_x():
    a, b = box_entry('a', (0, -6, 4, 0)), box_entry('b', (0, -6, 4, 0))
    rows = T.text_rows([(7, 10.0, b), (0, 10.0, a), (0, 10.0, b), (0, 10.0, a)])
    assert [(x, e['char']) for x, e in rows[10.0]] == [(0, 'a'), (0, 'b'), (0, 'a'), (7, 'b')]


# ------------------------------------------------------------------------------------------------------ lyric_rows

def test_lyric_rows_a_row_inside_or_on_the_bottom_line_of_the_first_staff_is_not_a_lyric_row():
    page = Staves([('a', 5, 15), ('b', 5, 26)], [10, 200])
    assert page.rows() == []


def test_lyric_rows_a_row_above_the_staff_with_room_is_not_a_lyric_row():
    page = Staves([('a', 5, 50)], [100])
    assert page.rows() == []


def test_lyric_rows_the_room_above_the_next_staff_is_22_and_measured_to_its_top_line():
    page = Staves([('a', 5, 85)], [10, 100])                # 15 above the top line (31 above the bottom line)
    assert page.rows() == []
    page = Staves([('a', 5, 78)], [10, 100])                # exactly 22: still a lyric row
    assert page.rows() == [(78.0, ['a'])]


def test_lyric_rows_a_row_inside_or_at_the_top_line_of_the_next_staff_is_a_lyric_row_of_the_staff_above():
    assert Staves([('a', 5, 45)], [10, 40]).rows() == [(45.0, ['a'])]
    assert Staves([('a', 5, 40)], [10, 40]).rows() == [(40.0, ['a'])]


def test_lyric_rows_distance_below_the_bottom_line_is_at_most_60_and_further_rows_do_not_stop_the_scan():
    assert Staves([('a', 5, 86)], [10]).rows() == [(86.0, ['a'])]
    assert Staves([('a', 5, 87)], [10]).rows() == []
    page = Staves([('a', 5, 100), ('b', 5, 230)], [10, 200])         # 74 below staff 1 (skipped), then 14 below staff 2
    assert page.rows() == [(230.0, ['b'])]


def test_lyric_rows_an_accent_counts_when_it_is_between_0_and_12_above_the_baseline():
    def fused(dy):
        page = Staves([('m', 5, 40), ('a', 10, 40), ('´', 11, 40 - dy)], [10])
        return page.rows()[0][1]
    assert fused(1) == ['má']
    assert fused(11.5) == ['má']
    assert fused(0) == ['ma']
    assert fused(12) == ['ma']
    assert fused(12.5) == ['ma']
