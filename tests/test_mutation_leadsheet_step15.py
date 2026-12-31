"""Mutation step 15: title_rows, german_names, norm_chord, pitch_alter of leadsheet.py (synthetic input)."""
from types import SimpleNamespace as NS

import leadsheet as LS


def _tg(char, x, y, kind='text'):
    return x, y, {'kind': kind, 'char': char, 'box': [1, -5, 4, 0]}


def test_title_rows_reads_title_and_scripture_with_word_gaps_from_the_glyph_boxes():
    bands = [(100, 140)]
    # '1','2' touch; gap 7 -> space; gap exactly 3.0 -> no space; gap 3.5 -> space
    title = [_tg('1', 0, 20), _tg('2', 4, 20), _tg('A', 14, 20), _tg('B', 20, 20), _tg('C', 26.5, 20)]
    scripture = [_tg('(', 0, 50), _tg('x', 5, 50)]
    skipped = [_tg('Z', 0, 90)]                      # within LYRIC_ROOM above the staff: belongs to the chords
    assert LS.title_rows(title + scripture + skipped, bands) == ('AB C', '(x')
    assert LS.title_rows(title + [_tg('q', 0, 50)], bands) == ('AB C', '')
    assert LS.title_rows([], bands) == ('', '')


def test_title_rows_takes_only_text_glyphs_above_the_chord_room_of_the_first_staff():
    bands = [(100, 140)]
    assert LS.title_rows([_tg('Y', 0, 78)], bands) == ('', '')           # exactly at the limit: excluded
    assert LS.title_rows([_tg('Y', 0, 90)], bands) == ('', '')
    assert LS.title_rows([_tg('Q', 0, 10, kind='head')], bands) == ('', '')
    assert LS.title_rows([_tg('Y', 0, 77)], bands) == ('Y', '')


def test_title_rows_fuses_accents_within_twelve_above_and_lowers_inner_capitals():
    bands = [(100, 140)]
    letters = [_tg('A', 0, 50), _tg('S', 6, 50), _tg('A', 12, 50)]
    acc = [_tg('´', 2, 45), _tg('´', 14, 49)]        # 5 and 1 above the baseline
    assert LS.title_rows(letters + acc, bands)[0] == 'ÁSá'
    # an accent on the baseline itself or 12 above it belongs to no letter
    assert LS.title_rows(letters[:1] + [_tg('´', 2, 50)], bands)[0] == 'A'
    assert LS.title_rows(letters[:1] + [_tg('´', 2, 38)], bands)[0] == 'A'


def test_german_names_looks_for_h_as_a_chord_root_or_bass():
    def rows(*syms):
        return [(0, [(s, 0) for s in syms], 0)]
    assert LS.german_names(rows('H7'))
    assert LS.german_names(rows('F', 'G/H'))
    assert not LS.german_names(rows('Bb', 'Em'))
    assert not LS.german_names(rows('Ah', 'h'))
    assert not LS.german_names([])


def test_norm_chord_keeps_b_flat_when_reading_german_names():
    assert LS.norm_chord('Bb7', True) == 'Bb7'
    assert LS.norm_chord('B#', True) == 'B#'


def test_pitch_alter_uses_key_then_measure_accidentals_and_skips_non_notes():
    def n(dia, acc=None):
        return NS(kind='note', dia=dia, acc=acc, alter='?')
    rest = NS(kind='rest', dia=3, acc=None, alter='?')
    a1, a2, a3 = n(3, 1), n(3), n(4)
    m1 = NS(key=None, events=[rest, a1, a2, a3])
    b1, b2 = n(3), n(5, -1)
    m2 = NS(key=1, events=[b1, b2])                  # G major: F sharp; the memo of the first measure is gone
    c1 = n(3)
    m3 = NS(key=None, events=[c1])                   # the key stays
    z = n(3)
    LS.pitch_alter([NS(key=None, events=[z])])       # no key given yet: C major, F is natural (G major would sharpen it)
    assert z.alter == 0
    LS.pitch_alter([m1, m2, m3])
    assert rest.alter == '?'
    assert (a1.alter, a2.alter, a3.alter) == (1, 1, 0)
    assert (b1.alter, b2.alter, c1.alter) == (1, -1, 1)
