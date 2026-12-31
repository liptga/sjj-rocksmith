"""Mutation-killing tests of arrange.bossa_colour_shape, bossa_colour_clashes, bossa_colour_strokes and _coloured."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import pytest

from sjjrs import arrange as AR
from sjjrs import chords as CH


def _shape(frets, root, minor, treble, thumb_string, barre):
    return {'sp': NS(root=root, minor=minor), 'frets': frets, 'treble': treble,
            'thumb': {'B': (thumb_string, 1)}, 'barre': barre}


# (frets, root, minor, capo, treble, thumb string, barre, interval, expected); each case pins several mutants:
# the capo sign, open / muted strings counting as doubles, the third (minor and major, root wrap), the lowest fret
# of the hand (no fret / an open string / a fret 1 in it), the open-string rule, the move range and its direction.
CASES = [
    # a doubled open string decides which string may move; a minor third (D#) and a wrapped third
    ((3, 0, 3, 4, 0, 5), 10, True, 2, [2, 3, 5], 1, False, 2, ((3, 0, 3, 4, 0, 6), (1, -1, 2, 3, -1, 4))),
    # the lowest fretted fret is 1: the finger may land on it but not below; fret 2 is a legal landing
    ((2, 0, 1, 4, 2, 2), 5, False, 2, [4, 5], 1, True, 2, ((2, 0, 1, 4, 2, 1), (2, -1, 1, 4, 3, 1))),
    # nothing fretted: no colour (and no crash)
    ((0, -1, -1, -1, 0, 0), 7, True, 0, [3, 5], 1, False, 11, None),
    # muted and open strings
    ((-1, 0, 0, 0, 4, 3), 10, False, 3, [4, 5], 2, False, 10, None),
    # a major third on a wrapped root, the third and the thumb's string stay
    ((2, 0, 3, 4, 0, 2), 9, False, 2, [2, 3, 5], 2, False, 2, None),
]


@pytest.mark.parametrize('case', CASES)
def test_bossa_colour_shape_cases(case):
    frets, root, minor, capo, treble, thumb, barre, interval, expected = case
    sh = _shape(frets, root, minor, treble, thumb, barre)
    assert AR.bossa_colour_shape(sh, capo, interval) == expected


def test_bossa_colour_shape_probes():
    """Single-property probes: capo moves the pitch classes, the finger lands on the lowest fret but not below it."""
    # open E (string 5) doubles the muted-out high E: only the open string's pitch makes the fretted B a double
    base = AR.bossa_colour_shape(_shape((3, 0, 3, 4, 0, 5), 10, True, [2, 3, 5], 1, False), 2, 2)
    assert base == ((3, 0, 3, 4, 0, 6), (1, -1, 2, 3, -1, 4))
    # the same shape with a different capo does not take the same colour
    assert AR.bossa_colour_shape(_shape((3, 0, 3, 4, 0, 5), 10, True, [2, 3, 5], 1, False), 0, 2) != base


def test_bossa_colour_clashes_maj7_root_is_relative_to_the_chord_root():
    mel = [(Fr(0), Fr(1), 5)]                                   # F
    assert AR.bossa_colour_clashes(mel, [(Fr(0), Fr(1))], 5, 4, 'maj7') is True       # the F is this chord's root
    mel = [(Fr(0), Fr(1), 7)]                                   # G: root 5 + 7, a third from the E, no clash
    assert AR.bossa_colour_clashes(mel, [(Fr(0), Fr(1))], 5, 4, 'maj7') is False


def _strokes_shape():
    hits = [(Fr(0), 'B', True), (Fr(1), None, False), (Fr(3, 2), None, True), (Fr(5, 2), None, True),
            (Fr(7, 2), None, True)]
    return {'hits': hits, 'e': Fr(4)}


def test_bossa_colour_strokes_end_at_the_next_hit_the_region_end_or_the_chord_length():
    assert AR.BOSSA_CHORD_LENGTH == Fr(1, 2)
    strokes = AR.bossa_colour_strokes(_strokes_shape())
    # hit 0: the chord length (the next hit is a second away); hit 3/2 (a chord after a plain hit): chord length;
    # hit 5/2: the chord length; hit 7/2 (the last): the chord length, the region end is at 4
    assert strokes == [(Fr(0), Fr(1, 2)), (Fr(3, 2), Fr(2)), (Fr(5, 2), Fr(3)), (Fr(7, 2), Fr(4))]
    # the next hit cuts a chord short, also the last but one
    close = {'hits': [(Fr(0), 'B', True), (Fr(1, 4), None, True), (Fr(3, 8), None, True)], 'e': Fr(5, 8)}
    assert AR.bossa_colour_strokes(close) == [(Fr(0), Fr(1, 4)), (Fr(1, 4), Fr(3, 8)), (Fr(3, 8), Fr(5, 8))]
    # the region end cuts the last chord short
    assert AR.bossa_colour_strokes({'hits': [(Fr(0), 'B', True)], 'e': Fr(1, 4)}) == [(Fr(0), Fr(1, 4))]
    # a next hit beyond the region end: only the end cuts the chord
    assert AR.bossa_colour_strokes({'hits': [(Fr(0), 'B', True), (Fr(5), None, False)], 'e': Fr(1, 4)}) == \
        [(Fr(0), Fr(1, 4))]
    # no end term left: the chord length cuts when both the next hit and the end are far
    assert AR.bossa_colour_strokes({'hits': [(Fr(0), 'B', True), (Fr(5), None, False)], 'e': Fr(9)}) == \
        [(Fr(0), Fr(1, 2))]


def test_coloured_names_the_chord_by_the_capo_relative_root():
    sh = {'sp': NS(root=0), 'frets': (0,) * 6, 'absf': (0,) * 6, 'fingers': (0,) * 6, 'name': 'C', 'extra': 1}
    colour = ('add9', 'add9', (-1, 3, 2, 0, 3, 0), (0, 3, 2, 0, 4, 0))
    out = AR._coloured(sh, colour, 2)
    assert out == {'sp': sh['sp'], 'extra': 1, 'frets': (-1, 3, 2, 0, 3, 0),
                   'absf': CH.absolute_frets((-1, 3, 2, 0, 3, 0), 2), 'fingers': (0, 3, 2, 0, 4, 0),
                   'name': CH.NAMES[10] + 'add9'}       # the capo shape's root is two semitones below the sounding C
    sh['sp'] = NS(root=9)
    assert AR._coloured(sh, ('m7', 'm7', (1,) * 6, (1,) * 6), 2)['name'] == CH.NAMES[7] + 'm7'
