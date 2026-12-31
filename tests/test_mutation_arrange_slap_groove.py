"""Mutation-killing tests of arrange._slap_groove."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR


def _song(bars):
    """`bars` 4/4 measures from 0; measure_at returns the containing one, else the last."""
    ms = [NS(start=Fr(4 * i), end=Fr(4 * i + 4), length=Fr(4), ts=(4, 4), vidx=i) for i in range(bars)]

    def measure_at(t):
        return next((m for m in ms if m.start <= t < m.end), ms[-1])
    return NS(measures=ms, measure_at=measure_at)


def _tl(*regions):
    return [(Fr(s), Fr(e), NS(bass=b), 'x') for s, e, b in regions]


def _run(bars, kinds, *regions):
    ev, stops = AR._slap_groove(_song(bars), _tl(*regions), kinds)
    out = {}
    for t, (n, role) in ev.items():
        assert n.start == t
        assert n.end == t        # a note starts at its own key (also the tied one)
        out[t] = (role, n.midi, n.string, n.fret, n.slap, n.pop, n.mute)
    return out, stops


def _root(m, s, f):
    return ('root', m, s, f, True, False, False)


def _dead(m, s, f):
    return ('dead', m, s, f, True, False, True)


def _oct(m, s, f):
    return ('octave', m, s, f, False, True, False)


def _tied(m, s, f):
    return ('tied', m, s, f, True, False, False)


def _ant(m, s, f):
    return ('anticipation', m, s, f, True, False, False)


E = (28, 0, 0)       # root pitch, string, fret of bass 4; its octave is (40, 2, 2)
A = (33, 1, 0)       # the same for bass 9; octave (45, 3, 2)


def test_busy_bar_in_one_region_ties_the_anticipated_root():
    ev, stops = _run(1, ['busy'], (0, 4, 4))
    assert ev == {
        Fr(0): _root(*E), Fr(3, 4): _dead(*E),
        Fr(1): _oct(40, 2, 2), Fr(3, 2): _dead(*E), Fr(7, 4): _ant(*E), Fr(2): _tied(*E),
        Fr(9, 4): _dead(*E), Fr(5, 2): _oct(40, 2, 2),
        Fr(3): _root(*E), Fr(7, 2): _oct(40, 2, 2), Fr(15, 4): _dead(*E)}
    assert stops == {Fr(5, 4), Fr(11, 4), Fr(13, 4)}


def test_anticipation_into_the_next_region_plays_its_root_and_the_tie_follows():
    ev, stops = _run(1, ['busy'], (0, 2, 4), (2, 4, 9))
    assert ev[Fr(7, 4)] == _ant(*A)
    assert ev[Fr(2)] == _tied(*A)                 # a new root right after an anticipation is tied, not struck
    assert ev[Fr(0)] == _root(*E)
    assert ev[Fr(3, 2)] == _dead(*E)
    assert ev[Fr(9, 4)] == _dead(*A)
    assert ev[Fr(5, 2)] == _oct(45, 3, 2)
    assert ev[Fr(3)] == _root(*A)
    assert stops == {Fr(5, 4), Fr(11, 4), Fr(13, 4)}


def test_new_root_between_sixteenths_is_struck_and_a_repeated_root_is_not():
    ev, stops = _run(1, ['plain'], (0, Fr(9, 8), 4), (Fr(9, 8), Fr(13, 8), 9), (Fr(13, 8), 4, 9))
    assert ev == {
        Fr(0): _root(*E), Fr(3, 4): _dead(*E),
        Fr(9, 8): _root(*A), Fr(5, 4): _dead(*A), Fr(3, 2): _oct(45, 3, 2),     # no note at 13/8: same root as before
        Fr(2): _root(*A), Fr(5, 2): _dead(*A), Fr(3): _oct(45, 3, 2), Fr(7, 2): _dead(*A)}
    assert stops == {Fr(1), Fr(7, 4), Fr(9, 4), Fr(11, 4), Fr(13, 4), Fr(15, 4)}


def test_same_root_regions_keep_the_pattern_symbol_not_a_new_strike():
    # the second region starts on a sixteenth whose symbol is a dead note, and on a bar line
    ev, _stops = _run(2, ['plain', 'plain'], (0, Fr(5, 4), 4), (Fr(5, 4), 4, 4), (4, 8, 4))
    assert ev[Fr(5, 4)] == _dead(*E)
    assert ev[Fr(4)] == _root(*E)
    assert Fr(8) not in ev
    assert Fr(4) in ev


def test_region_end_is_exclusive_and_the_grid_stops_at_the_song_end():
    # the next region starts on a '.' sixteenth: the first region must not claim it as a rest; the last region
    # reaches past the bar, which holds no notes beyond its sixteenths
    ev, stops = _run(1, ['plain'], (0, 1, 4), (1, 6, 9))
    assert Fr(1) not in stops
    assert ev[Fr(1)] == _root(*A)
    assert max(ev) == Fr(7, 2)
    assert all(t < 4 for t in ev)
    assert all(t < 4 for t in stops)
    assert sorted(ev) == [Fr(0), Fr(3, 4), Fr(1), Fr(5, 4), Fr(3, 2), Fr(2), Fr(5, 2), Fr(3), Fr(7, 2)]
