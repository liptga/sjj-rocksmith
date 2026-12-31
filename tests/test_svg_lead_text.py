"""svg_lead_text (the lyric rows and chord rows of the lead sheets) on synthetic SVGs: every character is a rectangle of its own size,
and the dictionary that stands for the glyph catalogue maps its hash to the character."""
import svg_lead as L
import svg_lead_text as T
import svg_score as V
from test_svg_lead import LINES, square, svg_of


def entry(ch, kind='text', w=4.0):
    return {'kind': kind, 'char': ch, 'font': 'Carlito', 'size': 9.0, 'box': [0.0, -6.0, w, 0.0], 'ext': 6.0, 'src': 'text'}


class Page:
    """Glyphs [(char, x, y)] on a page with staves at LINES (top line 10, bottom 26) and a second one 90 lower."""

    def __init__(self, glyphs, kinds=None):
        self.dic, drawn = {}, []
        for ch, x, y in glyphs:
            d = square(0, -6, 4 + 0.01 * ord(ch), 0)
            self.dic[V.shape_hash(d)] = entry(ch, (kinds or {}).get(ch, 'text'), 4 + 0.01 * ord(ch))
            drawn.append((d, x, y))
        second = [(y + 90, x0, x1) for y, x0, x1 in LINES]
        self.svg = svg_of(drawn, LINES + second)


def word(text, x, y, step=5.0):
    return [(ch, x + i * step, y) for i, ch in enumerate(text)]


def entries(text, step=5.0, x=0.0):
    return [(x + i * step, entry(ch, w=4.0)) for i, ch in enumerate(text)]


# ------------------------------------------------------------------------------------------------------------ words

def test_lyric_text_cuts_words_at_wide_gaps_and_joins_the_syllables_of_a_hyphenated_word():
    row = entries('Dr', x=0) + entries('-', x=20) + entries('ga', x=30) + entries('Is', x=60)
    assert T.lyric_text(row) == [('Drga', 0), ('Is', 60)]


def test_lyric_text_joins_a_doubled_digraph_across_the_hyphen_and_reads_dotless_i_as_i():
    row = entries('visz', x=0) + entries('-', x=30) + entries('szaı', x=40)
    assert T.lyric_text(row)[0][0] == 'visszai'


def test_lyric_text_keeps_the_letters_together_that_are_set_close():
    assert T.lyric_text(entries('hello')) == [('hello', 0.0)]
    assert T.lyric_text([]) == []


def test_lyric_text_cuts_at_a_tight_word_space_but_keeps_a_loosely_set_punctuation_mark():
    # English 157 sets "jus-tice and" with a 2.4 wide space; the "!" of "len!" sits just as far from its letter
    row = entries('tice') + entries('and', x=15 + 4 + 2.4)
    assert T.lyric_text(row) == [('tice', 0.0), ('and', 21.4)]
    assert T.lyric_text(entries('len') + entries('!', x=10 + 4 + 2.4)) == [('len!', 0.0)]
    assert T.word_gap('a') == T.WORD_GAP < T.PUNCT_GAP == T.word_gap('!')


def test_lyric_text_drops_a_lone_hyphen():
    assert T.lyric_text(entries('-')) == []


def test_fuse_accents_puts_each_accent_on_the_nearest_fitting_letter():
    row = entries('a') + entries('o', x=10) + entries('t', x=20)
    out = T.fuse_accents(row, [(11.5, '´'), (1.0, '¨'), (21.0, '´')])
    assert [e['char'] for _, e in out] == ['ä', 'ó', 't']            # a 't' cannot carry an accent
    assert [e['char'] for _, e in T.fuse_accents(row, [(11.5, '˝')])] == ['a', 'ő', 't']


def test_text_rows_group_the_baselines_within_the_tolerance():
    items = [(0, 10.0, entry('a')), (5, 10.1, entry('b')), (0, 20.0, entry('c'))]
    rows = T.text_rows(items)
    assert sorted(len(r) for r in rows.values()) == [1, 2]
    assert T.text_rows([]) == {}


# ---------------------------------------------------------------------------------------------------------- chords

def test_split_chord_takes_a_chord_glued_to_the_capo_words():
    assert T.split_chord('Dm') == ['Dm']
    assert T.split_chord('erinton' + 'Dm') == ['erinton', 'Dm']
    assert T.split_chord('Capofret5Am') == ['Capofret5', 'Am']
    assert T.split_chord('Kapo') == ['Kapo']
    assert T.split_chord('') == []


def test_chord_regex_accepts_the_symbols_of_the_book_and_refuses_words():
    for symbol in ('A', 'F#m7', 'Asus4', 'Fadd9/A', 'C7sus4', 'Dma7', 'Bb/D', 'G#7/B#', 'C#9sus4', 'Gsus2', 'H'):
        assert T.CHORD.match(symbol), symbol
    for symbol in ('Capo', 'erinton', '2.', 'Refren'):
        assert not T.CHORD.match(symbol), symbol


def test_chord_rows_read_two_rows_above_a_staff_with_the_capo_text_in_front():
    # the staff's top line is at y=10 and chord rows may lie up to LYRIC_ROOM above it: baselines 2 and 8
    page = Page(word('Capo', 5, 2) + word('Am', 40, 2) + word('G', 70, 2) + word('Em', 40, 8) + word('D', 70, 8))
    rows = T.chord_rows(page.svg, page.dic)
    assert [(r[1], r[2]) for r in rows] == [(['Am', 'G'], 'Capo'), (['Em', 'D'], '')]
    assert T.chord_problems(page.svg, page.dic) == []


def test_a_volta_number_inside_a_row_of_capo_shapes_is_left_out_and_does_not_glue_to_the_next_chord():
    # song 153: '1.' and '2.' stand in the row of the capo shapes, the '2.' as close to its chord as two letters of one symbol
    page = Page(word('Am', 5, 2) + word('1.', 40, 2) + word('G', 60, 2) + word('2.Em', 80, 2) + word('C', 5, 8) + word('B', 60, 8)
                + word('G', 80, 8))
    rows = T.chord_rows(page.svg, page.dic)
    assert [(r[1], r[2]) for r in rows] == [(['Am', 'G', 'Em'], ''), (['C', 'B', 'G'], '')]


def test_chord_rows_leave_out_a_row_that_is_not_made_of_chords_and_a_row_far_above_the_staff():
    page = Page(word('hello', 5, 2) + word('xx', 40, 8) + word('Am', 5, -40))
    assert T.chord_rows(page.svg, page.dic) == []
    assert T.chord_problems(page.svg, page.dic) == ['no chord rows']


def test_a_sharp_or_a_flat_is_part_of_the_chord_even_when_it_is_a_music_glyph():
    page = Page(word('F', 40, 8) + [('#', 45, 6)] + word('m', 50, 8), kinds={'#': 'music'})
    assert [r[1] for r in T.chord_rows(page.svg, page.dic)] == [['F#m']]


def test_the_raised_degree_sign_of_a_diminished_chord_joins_its_row_and_with_x_gives_the_positions():
    page = Page(word('Am', 5, 8) + word('B', 40, 8) + [('°', 46.5, 2)])
    assert [r[1] for r in T.chord_rows(page.svg, page.dic)] == [['Am', 'B°']]
    assert [r[1] for r in T.chord_rows(page.svg, page.dic, with_x=True)] == [[('Am', 5.0), ('B°', 40.0)]]
    far = Page(word('Am', 5, 8) + [('°', 90, 2)])                    # a degree sign that follows no letter closely is left out
    assert [r[1] for r in T.chord_rows(far.svg, far.dic)] == [['Am']]


def test_chord_problems_report_rows_with_different_numbers_of_chords():
    page = Page(word('Am', 5, 2) + word('G', 40, 2) + word('Em', 5, 8))
    assert T.chord_problems(page.svg, page.dic) == ['y=2: rows of [2, 1] chords']


def test_chord_systems_group_the_rows_by_the_staff_below_them():
    bands = [(10, 26, 0, 300), (100, 116, 0, 300)]
    rows = [(2, ['A'], ''), (8, ['B'], ''), (92, ['C'], '')]
    assert T.chord_systems(rows, bands) == [[rows[0], rows[1]], [rows[2]]]


# ---------------------------------------------------------------------------------------------------------- lyrics

def test_lyric_rows_are_the_text_rows_below_a_staff_and_not_the_chord_rows_above_the_next_one():
    # first staff 10..26, second 100..116: a lyric row at 40 and 50, the chord row at 92 (8 above the second staff)
    page = Page(word('la', 5, 40) + word('lo', 5, 50) + word('Am', 5, 92) + word('title', 5, 5))
    assert T.lyric_rows(page.svg, page.dic) == [(40.0, ['la']), (50.0, ['lo'])]


def test_lyric_rows_fuse_an_accent_above_a_letter_and_leave_out_a_row_far_below_the_last_staff():
    page = Page(word('ma', 5, 40) + [('´', 11, 35)] + word('far', 5, 300))
    assert T.lyric_rows(page.svg, page.dic) == [(40.0, ['má'])]


# ----------------------------------------------------------------------------------------------- the jwpub paragraphs

def test_letters_keep_the_letters_and_digits_in_lower_case():
    assert T.letters('Próba, szöveg “itt”! 2x') == 'próbaszövegitt2x'


def test_lyric_paragraphs_skip_the_heading_the_scripture_the_labels_and_the_closing_reference():
    par = {1: '158.\xa0Title', 3: '(Hab 2:3)', 4: '1. Dear God,', 5: 'we ask.', 12: '(CHORUS)', 20: '2. Next', 53: '(See also Col. 1:11.)'}
    assert T.lyric_paragraphs(par) == {4: 'Dear God,', 5: 'we ask.', 20: 'Next'}


def test_paragraph_found_in_one_row_or_across_a_system_break():
    rows = ['xxdeargodyy', 'wehaveto', 'waitforyou', 'zz']
    assert T.paragraph_found('godyy', rows)
    assert T.paragraph_found('wehavetowaitforyou', rows)                 # the end of a line continues in the next system
    assert T.paragraph_found('haveto', rows)
    assert T.paragraph_found('havetowait', rows)
    assert T.paragraph_found('godyywehavetowait', rows)                  # ... and the middle is a whole row
    assert not T.paragraph_found('wehavenotime', rows)
    assert not T.paragraph_found('godyywehave', rows[:1] + ['wehavx'])


def test_check_song_lists_the_found_and_the_missing_paragraphs():
    page = Page(word('la', 5, 40) + word('ma', 30, 40))
    found, missing = T.check_song(page.svg, page.dic, {1: 'x', 3: 'y', 4: 'la ma', 5: 'lo'})
    assert (found, missing) == ([4], [5])


def test_the_module_imports_the_catalogue_reader_it_uses():
    assert T.svg_lead is L
