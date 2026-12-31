"""Mutation-step 209 (second round): find_songs, _number_lyric_rows, _combine and _solve_measure of
tools/sjj_extract.py - exact edges and the inputs the first round did not reach."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X


# ------------------------------------------------------------------ find_songs

def raw_span(font, size, text, x=10.0, y=100.0):
    """A span the way PyMuPDF's rawdict has it: characters only, no 'text' key."""
    chars, cx = [], x
    for ch in text:
        chars.append({'c': ch, 'origin': (cx, y), 'bbox': (cx, y - size, cx + size / 2, y)})
        cx += size / 2
    return {'font': font, 'size': size, 'chars': chars, 'origin': (x, y), 'bbox': (x, y - size, cx, y)}


def page_of(lines, opus=False, extra_blocks=()):
    """lines: [[span, ...], ...] - every inner list is one text line."""
    blocks = list(extra_blocks) + [{'lines': [{'spans': ss} for ss in lines]}]
    dict_blocks = list(extra_blocks) + [{'lines': [{'spans': [{'font': 'OpusStd' if opus else 'Other'}]}]}]
    return SimpleNamespace(get_text=lambda kind: {'blocks': blocks} if kind == 'rawdict' else {'blocks': dict_blocks})


NUM = lambda: raw_span('MulberryTextDemiItalic', 22, '4', y=50)          # noqa: E731


def test_find_songs_blocks_without_lines_and_spans_without_text():
    image_block = {'type': 1}
    p0 = page_of([[NUM(), raw_span('MulberryTextDemi', 20, 'Song', x=40, y=50)]], extra_blocks=[image_block])
    p1 = page_of([], opus=True, extra_blocks=[image_block])
    songs = X.find_songs([p0, p1])
    assert [(s.number, s.title, s.pages) for s in songs] == [(4, 'Song', [0, 1])]


def test_find_songs_title_size_window_is_open_on_both_sides():
    def title(size):
        pg = page_of([[NUM()], [raw_span('MulberryTextDemi', size, 'T', y=50)]])
        return X.find_songs([pg])[0].title
    assert title(18.5) == ''
    assert title(21) == ''
    assert title(21.5) == ''
    assert title(18.51) == 'T'
    assert title(20.99) == 'T'


def test_find_songs_blank_span_does_not_end_the_line():
    pg = page_of([[raw_span('MulberryTextRegular', 10.2, ' ', x=0, y=70), NUM(),
                   raw_span('MulberryTextRegular', 8, '(See also Ps 1)', x=80, y=90)]])
    s = X.find_songs([pg])[0]
    assert s.number == 4
    assert s.footer == '(See also Ps 1)'
    # the number comes after a blank span of the same line
    pg = page_of([[raw_span('MulberryTextDemiItalic', 22, ' ', y=50), raw_span('MulberryTextDemiItalic', 22, '7', x=30, y=50)]])
    assert X.find_songs([pg])[0].number == 7


def test_find_songs_scripture_pieces_are_joined_in_x_order():
    right = raw_span('MulberryTextRegular', 10.2, ' ékezet 4:11)', x=60, y=90)
    left = raw_span('MulberryTextRegular', 10.2, '(Jelen', x=10, y=90)
    s = X.find_songs([page_of([[NUM()], [right, left]])])[0]
    assert s.scripture == '(Jelen ékezet 4:11)'


# ------------------------------------------------------------------ _number_lyric_rows

def words(size, *ys):
    return [SimpleNamespace(y=y, size=size) for y in ys]


def test_number_lyric_rows_cluster_edge_and_centres():
    # fsz 40: rows closer than 0.35 * 40 = 14.0 are one row, 14.0 apart exactly they are two
    ys, number, k = X._number_lyric_rows(words(40, 0.0, 14.0))
    assert ys == [[0.0], [14.0]]
    assert number == {0: 1, 1: 2}
    assert k == 2
    ys, number, k = X._number_lyric_rows(words(40, 0.0, 13.9))
    assert ys == [[0.0, 13.9]]
    assert number == {0: 1}
    assert k == 1
    # the centre of a row is the mean of its y values: 107.5 / 108.5 -> 108.0, 8 from both neighbours
    ys, number, k = X._number_lyric_rows(words(10, 100.0, 107.5, 108.5, 116.0))
    assert number == {0: 1, 1: 0, 2: 2}
    assert k == 2


def test_number_lyric_rows_shared_row_thresholds():
    T = 34.5                                                   # 0.75 * 1.15 * 40, exactly representable
    # a gap of exactly T on either side is not "close": the row is numbered
    assert X._number_lyric_rows(words(40, 0.0, T, 54.5))[1] == {0: 1, 1: 2, 2: 3}
    assert X._number_lyric_rows(words(40, 0.0, 20.0, 54.5))[1] == {0: 1, 1: 2, 2: 3}
    assert X._number_lyric_rows(words(40, 0.0, 34.4, 54.4))[1] == {0: 1, 1: 0, 2: 2}
    # fsz 10 (limit 8.625): gaps 8 / 8 are shared, 12 / 12 and 5 / 12 and 12 / 5 are not
    assert X._number_lyric_rows(words(10, 0.0, 8.0, 16.0))[1] == {0: 1, 1: 0, 2: 2}
    assert X._number_lyric_rows(words(10, 0.0, 12.0, 24.0))[1] == {0: 1, 1: 2, 2: 3}
    assert X._number_lyric_rows(words(10, 0.0, 5.0, 17.0))[1] == {0: 1, 1: 2, 2: 3}
    assert X._number_lyric_rows(words(10, 0.0, 12.0, 17.0))[1] == {0: 1, 1: 2, 2: 3}
    assert X._number_lyric_rows([]) == ([], {}, 0)


# ------------------------------------------------------------------ _combine

def sol(cost, L, assign=None):
    return (cost, 'A', assign or {}, L)


def test_combine_adds_the_short_bar_cost_to_the_staff_costs():
    best = X._combine([sol(2, Fr(1))], [sol(3, Fr(1))], Fr(2), True)
    assert best[0] == 5.5                                       # 2 + 3 + 0.5 (edge bar, short)
    assert X._combine([sol(2, Fr(1))], [sol(3, Fr(1))], Fr(2), False)[0] == 17
    assert X._combine([sol(2, Fr(3))], [sol(3, Fr(3))], Fr(2), True)[0] == 17


# ------------------------------------------------------------------ _solve_measure

def mk_ev(x, staff=0, base=1, up=True, rest_y=None, wm=False, onset=None):
    e = X.Event(staff, x, base=Fr(base), width=5.0)
    if rest_y is not None:
        e.rest, e.rest_y = 'R', rest_y
    else:
        e.heads = [SimpleNamespace(dia=5, ev=e, y=0.0, kind='q')]
    e.up, e.whole_measure, e.onset = up, wm, onset
    return e


def test_solve_measure_column_hypothesis_leaves_a_whole_measure_rest_out_of_the_voices():
    # second solve of a bar: the whole-measure rest already has onset 0 from the first time
    note = mk_ev(100.0, staff=0, base=1)
    wm = mk_ev(100.0, staff=0, rest_y=0.0, wm=True, onset=Fr(0), base=4)
    m = SimpleNamespace(events=[note, wm], edge=False, length=None, ok=None)
    lab = X._solve_measure(m, Fr(2), 5.0, [], 'T')
    assert lab == 'D'
    assert (note.onset, note.voice) == (0, 1)
    assert (wm.onset, wm.voice, wm.base) == (0, 1, Fr(1))
    assert m.length == Fr(1)
