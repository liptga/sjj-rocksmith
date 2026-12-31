"""Mutation step 19: direction_rows of leadsheet.py."""
import leadsheet as LS

BOLD = 'Arial-BoldItalic'


def _g(x, y, ch, font=BOLD, kind='text', box=(0, 0, 0, 0)):
    return x, y, {'kind': kind, 'font': font, 'char': ch, 'box': box}


def _word(y, word, x0=10, **kw):
    return [_g(x0 + i, y, c, **kw) for i, c in enumerate(word)]


def test_glyph_filter_kind_font_accent_and_band_window():
    bands = [(100, 150), (300, 350)]
    g = []
    g += _word(90, 'keep')                                  # in the window above band 0
    g += _word(75.5, 'edge')                                # just inside the 25 high window
    g += _word(75, 'low')                                   # exactly 25 above: out (strict)
    g += _word(74.5, 'far')                                 # out
    g += _word(100, 'top')                                  # on the band top: out
    g += _word(120, 'ins')                                  # below the top: out
    g += _word(290, 'reg', font='Arial-Regular')            # not bold italic
    g += _word(291, 'nil', font=None)                       # no font at all
    g += _word(292, 'not', kind='note')                     # not a text glyph
    g += [_g(30, 90, '´')]                                  # accent mark of the first row
    out = LS.direction_rows(g, bands, [])
    assert out == [(0, 10, 'edge'), (0, 10, 'keep')]


def test_short_rows_skipped_and_bi_is_first_band_top_below_the_row():
    # two letters are skipped (continue, not break), three are kept; the bands overlap on purpose
    bands = [(90, 200), (100, 150), (110, 150)]
    g = _word(80, 'ab') + _word(100, 'abc', x0=5) + _word(105, 'xyz', x0=7)
    assert LS.direction_rows(g, bands, []) == [(2, 5, 'abc'), (2, 7, 'xyz')]
    # the band index is decided by the top (b[0]), not the bottom (b[1])
    assert LS.direction_rows(_word(105, 'abc'), [(90, 200), (110, 150)], []) == [(1, 10, 'abc')]


def test_section_label_replaces_a_matching_row_only():
    bands = [(100, 150)]
    # subsequence and long enough -> the label itself
    assert LS.direction_rows(_word(90, 'Refrn'), bands, ['abcde', 'Refrén']) == [(0, 10, 'Refrén')]
    # exactly 0.6 of the label's length ('ace' of 'abcde') still matches
    assert LS.direction_rows(_word(90, 'ace'), bands, ['abcde']) == [(0, 10, 'abcde')]
    # too short against a long label -> the row's own text
    assert LS.direction_rows(_word(90, 'ace'), bands, ['abcdefghij']) == [(0, 10, 'ace')]
    # long enough but not a subsequence -> the row's own text
    assert LS.direction_rows(_word(90, 'reefrn'), bands, ['Refrén']) == [(0, 10, 'reefrn')]
    # no labels -> own text
    assert LS.direction_rows(_word(90, 'xyz'), bands, []) == [(0, 10, 'xyz')]


def test_own_text_spaces_by_the_gap_between_boxes():
    bands = [(100, 150)]
    g = [_g(0, 90, 'a', box=(0, 7, 0.5, 9)),
         _g(2.0, 90, 'b', box=(0.2, 7, 0.7, 9)),      # gap 1.7: space
         _g(3.0, 90, 'c', box=(0.3, 7, 0.8, 9)),      # gap 0.6: none
         _g(5.8, 90, 'd', box=(0.1, 7, 0.2, 9))]      # gap 2.1: space
    assert LS.direction_rows(g, bands, []) == [(0, 0, 'a bc d')]
    # a gap of exactly 1.6 is no space; one of 1.7 is
    g = [_g(0, 90, 'a'), _g(1.6, 90, 'b'), _g(3.2, 90, 'c')]
    assert LS.direction_rows(g, bands, []) == [(0, 0, 'abc')]
    g = [_g(0, 90, 'a'), _g(1.7, 90, 'b'), _g(2.0, 90, 'c')]
    assert LS.direction_rows(g, bands, []) == [(0, 0, 'a bc')]
    # a gap of 2.0 is still a space (the threshold is 1.6, not 2.6)
    g = [_g(0, 90, 'a'), _g(2.0, 90, 'b'), _g(2.0, 90, 'c')]
    assert LS.direction_rows(g, bands, []) == [(0, 0, 'a bc')]
