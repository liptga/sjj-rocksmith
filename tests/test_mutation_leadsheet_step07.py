"""Mutation step 07: _read_naturals, _courtesy_key, _volta_text and _volta_span of leadsheet.py on hand-made input."""
import leadsheet as LS

BAND = (100, 140)


def test_read_naturals_first_within_12_of_the_bar_line():
    m = LS.Measure(100, 200, 0)
    near = [(111.9, 120, 'n'), (130, 120, '#')]
    assert LS._read_naturals(m, near) == [(111.9, 120, 'n')]
    assert near == [(130, 120, '#')]
    near = [(112, 120, 'n')]
    assert LS._read_naturals(m, near) == []
    assert near == [(112, 120, 'n')]


def test_read_naturals_each_next_within_8_of_the_one_before():
    m = LS.Measure(100, 200, 0)
    near = [(110, 120, 'n'), (117.9, 118, 'n'), (125.8, 116, 'n'), (133.8, 114, 'n')]
    assert [x for x, _, _ in LS._read_naturals(m, near)] == [110, 117.9, 125.8]
    assert near == [(133.8, 114, 'n')]


def test_courtesy_key_ignores_a_leading_natural():
    ms = [LS.Measure(0, 100, 0), LS.Measure(100, 200, 0)]
    sharp_y = BAND[1] - (LS.sx.KS_T_SHARP[0] - LS.E4) * 5        # the place of the first sharp (half a space is 5)
    assert LS._courtesy_key(1, ms, [(90, sharp_y, 'n'), (93, sharp_y, '#')], [], BAND, 0) is None
    assert LS._courtesy_key(1, ms, [(90, sharp_y, '#')], [], BAND, 0) == (1, {(90, sharp_y)})
    assert LS._courtesy_key(1, ms, [(90, sharp_y, '#')], [], BAND, 1) is None      # the key does not change
    assert LS._courtesy_key(1, ms, [], [], BAND, 0) is None


def test_volta_text_reads_the_number():
    g = lambda ch: {'char': ch, 'box': (0, 0, 2, 3)}
    assert LS._volta_text([(1, g('1')), (3, g('.')), (5.5, g('2')), (7.5, g('.'))], 0) == '1.2.'
    assert LS._volta_text([(1, g('2')), (3, g('.')), (10, g('C'))], 0) == '2.'
    assert LS._volta_text([(1, g('2')), (3, g('.')), (8.5, g('3'))], 0) == '2.'     # too far from the previous glyph
    assert LS._volta_text([(4.5, g('1'))], 0) == ''                                  # too far from the bracket
    assert LS._volta_text([], 0) == ''


def test_volta_span_stops_at_the_next_volta():
    ms = [LS.Measure(0, 100, 0), LS.Measure(100, 200, 0), LS.Measure(200, 300, 0)]
    ms[0].volta = ((1,), 300)             # (numbers, the bracket's end x)
    ms[1].volta = ((2,), 300)
    assert LS._volta_span(ms, 0, ms[0]) == [0]
    ms[1].volta = None
    assert LS._volta_span(ms, 0, ms[0]) == [0, 1, 2]
    ms[2].system = 1
    assert LS._volta_span(ms, 0, ms[0]) == [0, 1]
