"""Mutation tests of sjjrs.arrange._clear and _slap_fill (exact figures, boundaries, branches)."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR

Q = Fr(1, 4)
A = Fr(3)
LOW = 41                                  # root 5: (root + 10) % 12 = 3 but % 13 = 2, (root + 7) % 12 = 0
POS = (LOW, ((1, 8), (0, 11)))            # root place (string 1, fret 8), octave place (string 0, fret 11)
APPR = (A + 3 * Q, 42, (1, 9), 'approach', {'slap': True})
DEAD = (A + 3 * Q, LOW, (1, 8), 'dead', {'slap': True, 'mute': True})


def test_clear_removes_events_and_stops_from_a_up_to_but_not_including_b():
    ev = {Fr(0): 'x', Fr(1): 'a', Fr(3, 2): 'm', Fr(2): 'b'}
    stops = {Fr(0), Fr(1), Fr(3, 2), Fr(2)}
    AR._clear(ev, stops, Fr(1), Fr(2))
    assert sorted(ev) == [Fr(0), Fr(2)]
    assert stops == {Fr(0), Fr(2)}


def test_hammer_with_a_chord_tone_seventh_and_a_chromatic_approach():
    got = AR._slap_fill('hammer', NS(tones={3}), POS, 43, A, [], set())
    assert got == ([(A + Q, 51, (0, 9), 'fill', {'pop': True}),
                    (A + 2 * Q, 53, (0, 11), 'octave', {'legato': True}), APPR], 0, [A])


def test_hammer_with_a_scale_tone_seventh_is_flagged_and_keeps_the_dead_note_when_the_root_stays():
    got = AR._slap_fill('hammer', NS(tones=set()), POS, LOW, A, [], {3})
    assert got == ([(A + Q, 51, (0, 9), 'fill', {'pop': True}),
                    (A + 2 * Q, 53, (0, 11), 'octave', {'legato': True}), DEAD], 1, [A])


def test_hammer_without_chord_or_scale_tone_is_dropped():
    assert AR._slap_fill('hammer', NS(tones=set()), POS, 43, A, [], set()) is None
    assert AR._slap_fill('hammer', NS(tones={2, 4, 11}), POS, 43, A, [], {2}) is None


def test_hammer_scale_tone_dropped_only_by_a_melody_note_in_its_own_sixteenth():
    scale = {3}
    tones = NS(tones=set())
    clash = [(A + Q, A + 2 * Q, 50)]                      # a half step under the seventh (51)
    assert AR._slap_fill('hammer', tones, POS, 43, A, clash, scale) is None
    for mel in ([(A, A + Q, 50)], [(A + 2 * Q, A + 3 * Q, 50)], [(A, A + 3 * Q, 49)]):
        assert AR._slap_fill('hammer', tones, POS, 43, A, mel, scale) is not None


def test_pops_play_the_octave_twice_then_the_approach_or_a_dead_note():
    want = [(A, 53, (0, 11), 'octave', {'pop': True}), (A + Q, 53, (0, 11), 'octave', {'pop': True})]
    assert AR._slap_fill('pops', NS(tones=set()), POS, 43, A, [], set()) == (want + [APPR], 0, [])
    assert AR._slap_fill('pops', NS(tones=set()), POS, None, A, [], set()) == (want + [DEAD], 0, [])


def test_run_is_root_fifth_octave_and_needs_the_fifth_as_chord_tone():
    got = AR._slap_fill('run', NS(tones={0}), POS, 43, A, [], set())
    assert got == ([(A, LOW, (1, 8), 'fill', {'slap': True}), (A + Q, LOW + 7, (2, 10), 'fill', {'slap': True}),
                    (A + 2 * Q, 53, (0, 11), 'octave', {'pop': True})], 0, [])
    assert AR._slap_fill('run', NS(tones={1}), POS, 43, A, [], set()) is None
