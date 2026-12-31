"""Mutation step 12: sjjrs.chords quality prefixes and the fret window of the voicing search."""
from sjjrs import chords as CH


def test_fret_window_is_four_frets_inclusive():
    spec = CH.make_spec(0, 0, '')                       # C major: C E G
    opts = CH._fret_options(spec, 9)
    assert opts[0] == [-1, 0, 12]                       # low E: open E, the E at fret 12 = w + 3 is inside the window
    assert opts[1] == [-1, 10]                          # A string: only G at fret 10, no open A
    assert CH._fret_options(spec, 1)[0] == [-1, 0, 3]   # G at fret 3; frets 1, 2, 4 are no chord tones


def test_quality_prefix_is_stripped_once():
    # only the leading quality is removed: a second 'm' / '+' / 'dim' further on is left for the later parsers
    assert CH._split_quality('mm7') == (True, 3, 7, None, 'm7')
    assert CH._split_quality('++') == (False, 4, 8, None, '+')
    assert CH._split_quality('augaug') == (False, 4, 8, None, 'aug')
    assert CH._split_quality('dimdim') == (True, 3, 6, None, 'dim')
    assert CH._split_quality('°7b9') == (True, 3, 6, 9, 'b9')
    assert CH.parse_suffix('min7') == (True, {0: 'root', 7: 'fifth', 3: 'third', 10: 'seventh'})
    assert CH.parse_suffix('ma7')[0] is False                                   # 'ma' is major, not minor
