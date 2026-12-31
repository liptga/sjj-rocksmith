"""Mutation-killing tests of arrange.travis_alt, travis_strings, _travis_picks, _add_travis, roll_role,
_roll_back_start and _roll_picks."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from sjjrs import chords as CH


def _spec(root, tones):
    return CH.Spec(root, root, frozenset(tones), (frozenset(),))


# --------------------------------------------------------------------------- travis_alt / travis_strings

def test_travis_alt_accepts_the_fifth_only_on_the_string_that_holds_it():
    # the alternate bass is the B (string 0) fifth's string 3 open; string 1 (= the fret value 2 of a wrong lookup)
    # holds a fret 2 that is no chord tone, so the fallback would pick another string
    assert AR.travis_alt((4, 2, -1, 0, 2, -1), _spec(11, {3, 7, 11})) == (3, 0)


def test_travis_strings_top_strings_are_above_both_thumb_strings():
    # alt is the bass string itself (no fifth on the shape): the top strings are those above the bass
    roles = AR.travis_strings((4, -1, 3, 3, -1, 4), (3, -1, 2, 1, -1, 3), _spec(0, {0, 3, 6}))[0]
    assert roles == {'B': 0, 'A': 0, 'm': 3, 'h': 5}
    # the only string above the bass is the alternate bass itself: the thumb repeats the root
    roles = AR.travis_strings((-1, 3, -1, -1, 2, 0), (-1, 2, -1, -1, 2, -1), _spec(4, {4, 7, 11}))[0]
    assert roles == {'B': 1, 'A': 1, 'm': 4, 'h': 5}


def test_travis_strings_changes_only_an_open_string_below_the_shape():
    # a played string 4 (fret 3) as the alternate bass: neither frets nor fingers change
    frets, fingers = (-1, -1, 5, -1, 3, 0), (-1, -1, 4, -1, 1, -1)
    roles, fr, fi = AR.travis_strings(frets, fingers, _spec(8, {2, 8, 11}))
    assert roles == {'B': 2, 'A': 4, 'm': 5, 'h': 5}
    assert fr == frets
    assert fi == fingers
    # a played open alternate bass keeps its finger entry as it is
    c = CH.make_spec(0, 0, '')
    roles, fr, fi = AR.travis_strings((-1, 3, 2, 0, 1, 0), (-1, 3, 2, 0, 1, 0), c)
    assert roles['A'] == 3
    assert fr == (-1, 3, 2, 0, 1, 0)
    assert fi == (-1, 3, 2, 0, 1, 0)
    # an open string below the shape: its own finger entry is cleared, no other
    d = CH.make_spec(2, 2, '')
    roles, fr, fi = AR.travis_strings((-1, -1, 0, 2, 3, 2), (9, 9, -1, 1, 3, 2), d)
    assert roles['A'] == 1
    assert fr == (-1, 0, 0, 2, 3, 2)
    assert fi == (9, -1, -1, 1, 3, 2)


# --------------------------------------------------------------------------- _travis_picks

def _song(ts=(4, 4), measures=None):
    ms = measures or [NS(start=Fr(0), end=Fr(64), ts=ts)]
    return NS(measures=ms, measure_at=lambda q: next((m for m in ms if m.start <= q < m.end), ms[-1]))


def test_travis_picks_take_a_grid_point_only_after_half_a_pluck_step():
    grid = [(Fr(0), 4, 0, 2), (Fr(1, 5), 4, 1, 2), (Fr(1, 4), 4, 2, 2), (Fr(1, 2), 4, 3, 2), (Fr(1), 4, 4, 2)]
    out = AR._travis_picks(_song(), grid, Fr(0), Fr(2))
    # 1/5 and exactly 1/4 (half a pluck step of 1/2) are too close to the start; 1 is the pulse (beat 2: thumb A)
    assert out == [(Fr(0), 'B', True), (Fr(1, 2), 'h', False), (Fr(1), 'B', False)]


def test_travis_picks_a_start_off_the_grid_is_the_thumb_without_pinch():
    grid = [(Fr(0), 4, 0, 2), (Fr(1, 2), 4, 1, 2), (Fr(1), 4, 2, 2)]
    out = AR._travis_picks(_song(), grid, Fr(1, 5), Fr(2))
    assert out == [(Fr(1, 5), 'B', False), (Fr(1, 2), 'm', False), (Fr(1), 'A', False)]


# --------------------------------------------------------------------------- _add_travis

def _travis(picks, e=Fr(2), frets=(-1, 3, 2, 0, 1, 0), fingers=(-1, 3, 2, 0, 1, 0), barre=7):
    part = AR.Part('t', 6)
    part.regions.append((Fr(0), e, 0))
    strings = {'B': 1, 'A': 3, 'm': 4, 'h': 5}
    AR._add_travis(part, {}, picks, e, strings, ('C', frets, fingers, barre), 0)
    return part


def test_travis_pinch_top_string_ends_the_earlier_treble_note():
    part = _travis([(Fr(0), 'B', False), (Fr(1, 2), 'h', False), (Fr(1), 'B', True)])
    assert [(n.start, n.end, n.string) for n in part.notes] == [(0, 1, 1), (Fr(1, 2), 1, 5)]


def test_travis_pinch_chord_has_only_its_two_strings_and_ends_at_the_nearer_pluck():
    part = _travis([(Fr(0), 'B', True), (Fr(1, 2), 'h', False), (Fr(1), 'B', False)], frets=(-1, 3, 2, 0, 1, 2),
                   fingers=(-1, 3, 2, 0, 1, 4))
    assert len(part.strums) == 1
    assert part.strums[0].end == Fr(1, 2)     # the top string is plucked first
    tpl = part.templates[part.strums[0].chord]
    assert tpl.frets == (-1, 3, -1, -1, -1, 2)
    assert tpl.fingers == (-1, 3, -1, -1, -1, 4)
    assert tpl.barre == 7
    assert part.strums[0].region == 0
    part = _travis([(Fr(0), 'B', True), (Fr(1, 2), 'B', False), (Fr(1), 'h', False)])
    assert part.strums[0].end == Fr(1, 2)                               # the thumb string is plucked first


def test_travis_pinch_only_on_the_thumb_roles():
    # a pinch flag on a treble pluck is a single note
    part = _travis([(Fr(0), 'm', True)])
    assert part.strums == []
    assert [n.string for n in part.notes] == [4]


# --------------------------------------------------------------------------- roll_role

def test_roll_role_is_forward_by_default():
    assert AR.roll_role(4, 0, 2) == 'T'
    assert AR.roll_role(4, 1, 2) == 'i'
    assert AR.roll_role(2, 0, 3) == 'T'
    assert AR.roll_role(2, 4, 3) == 'i'


# --------------------------------------------------------------------------- _roll_back_start

def _bars(*bounds, ts=(4, 4)):
    return [NS(start=a, end=b, ts=ts) for a, b in zip(bounds, bounds[1:])]


def _back(measures, s, e):
    return AR._roll_back_start(NS(measure_at=lambda q: next((m for m in measures if m.start <= q < m.end),
                                                            measures[-1])), Fr(s), Fr(e))


def test_roll_back_start_is_the_last_bar_of_a_chord_of_two_bars():
    ms = _bars(Fr(0), Fr(4), Fr(8), Fr(12))
    assert _back(ms, 0, 8) == 4
    assert _back(ms, 4, 12) == 8
    assert _back(ms, 0, 12) == 8
    assert _back(ms, 0, 4) is None                                    # one bar: no backward roll
    assert _back(ms, 0, 6) is None                                    # a bar and a half: not two bars
    assert _back(ms, 2, 6) is None                                    # four beats from the middle of a bar


def test_roll_back_start_measures_the_bar_by_its_meter():
    three = _bars(Fr(0), Fr(3), Fr(6), ts=(3, 4))
    assert _back(three, 0, 6) == 3                                    # two 3/4 bars are enough
    six_eight = _bars(Fr(0), Fr(3), Fr(6), ts=(6, 8))
    assert _back(six_eight, 0, 6) == 3
    assert _back(_bars(Fr(0), Fr(2), Fr(4), ts=(2, 4)), 0, 4) == 2


def test_roll_back_start_needs_a_last_bar_after_the_start():
    # a chord running past the last bar: that bar starts at the chord start, no backward roll
    assert _back(_bars(Fr(0), Fr(4)), 0, 8) is None


def test_roll_back_start_looks_just_before_the_end():
    # bars starting a little before e: the last bar is the one holding e - 1/64
    ms = _bars(Fr(0), Fr(4), Fr(8) - Fr(1, 50), Fr(12))
    assert _back(ms, 0, 8) == Fr(8) - Fr(1, 50)
    ms = _bars(Fr(0), Fr(4), Fr(8) - Fr(1, 65), Fr(12))
    assert _back(ms, 0, 8) == 4
    assert _back(_bars(Fr(0), Fr(4), Fr(8) - Fr(1, 64), Fr(12)), 0, 8) == Fr(8) - Fr(1, 64)


# --------------------------------------------------------------------------- _roll_picks

def test_roll_picks_take_a_grid_point_only_after_half_a_pluck_step():
    grid = [(Fr(0), 4, 0, 2), (Fr(1, 5), 4, 1, 2), (Fr(1, 4), 4, 2, 2), (Fr(1, 2), 4, 3, 2), (Fr(1), 4, 4, 2)]
    ms = _bars(Fr(0), Fr(4), Fr(8))
    out = AR._roll_picks(NS(measure_at=lambda q: ms[0] if q < 4 else ms[1]), grid, Fr(0), Fr(2))
    assert out == [(Fr(0), 'T'), (Fr(1, 2), 'T'), (Fr(1), 'i')]
