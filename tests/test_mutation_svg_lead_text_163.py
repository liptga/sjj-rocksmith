"""Mutation step 163: chord_systems grouping/order, chord_problems row limit, paragraph_found pieces, lyric_paragraphs spaces."""
import svg_lead_text as T


def row(y):
    return (y, ['C'], '')


def test_chord_systems_group_by_the_first_band_that_starts_strictly_below_the_row():
    bands = [(10, 30), (50, 70)]
    assert T.chord_systems([row(20)], bands) == [[row(20)]]
    assert T.chord_systems([row(5), row(20), row(50)], bands) == [[row(50)], [row(5)], [row(20)]]
    # the row at y=20 lies inside band 0 (top 10, bottom 30): the staff below it is band 1
    assert T.chord_systems([row(20), row(21)], bands) == [[row(20), row(21)]]
    assert T.chord_systems([row(50)], bands + [(90, 99)]) == [[row(50)]]


def test_chord_systems_row_below_every_band_is_kept_and_listed_first():
    bands = [(10, 30), (50, 70), (90, 99)]
    rows = [row(20), row(5), row(60), row(200)]
    assert T.chord_systems(rows, bands) == [[row(200)], [row(5)], [row(20)], [row(60)]]
    assert T.chord_systems([row(200)], bands) == [[row(200)]]


def test_chord_problems_three_rows_of_one_staff_are_reported(monkeypatch):
    rows3 = [(1.0, ['C'], ''), (2.0, ['C'], ''), (3.0, ['C'], '')]
    monkeypatch.setattr(T.ss, 'parse_svg', lambda svg: None)
    monkeypatch.setattr(T.svg_lead, 'staff_bands', lambda page: [(100, 120)])
    monkeypatch.setattr(T, 'chord_rows', lambda svg, dic: rows3)
    assert T.chord_problems('', {}) == ['y=1: rows of [1, 1, 1] chords']
    monkeypatch.setattr(T, 'chord_rows', lambda svg, dic: rows3[:2])
    assert T.chord_problems('', {}) == []


def test_paragraph_found_whole_rows_in_the_middle():
    assert T.paragraph_found('xabcdef', ['wx', 'ab', 'cd', 'ef'])
    assert not T.paragraph_found('xaaz', ['x', 'a', 'aa'])


def test_paragraph_found_one_letter_at_the_end_of_the_first_row():
    assert T.paragraph_found('abc', ['xa', 'bc'])
    assert not T.paragraph_found('abc', ['xa', 'bd'])


def test_lyric_paragraphs_non_breaking_space_inside_the_text_becomes_a_space():
    out = T.lyric_paragraphs({4: '1.\xa0a\xa0b', 5: '(Refrain)', 3: 'skip'})
    assert out == {4: 'a b'}
