"""Mutation step 23: set_beams of leadsheet (grouping rules and the secondary beam of the sixteenths)."""
from fractions import Fraction as Fr

from music21 import note

import leadsheet as LS

E, S, Q = Fr(1, 2), Fr(1, 4), Fr(1)


def _ev(base, group=(1,), kind='note'):
    e = LS.Ev(kind, 0, 0, 'x')
    e.base, e.group = base, set(group)
    e.m21 = note.Note()
    return e


def _beams(events):
    LS.set_beams(events)
    return [[(b.type, b.direction) for b in e.m21.beams.beamsList] for e in events]


def test_eighth_and_sixteenth_beam_levels():
    out = _beams([_ev(E), _ev(S), _ev(S), _ev(E)])
    assert out == [[('start', None)],
                   [('continue', None), ('start', None)],
                   [('continue', None), ('stop', None)],
                   [('stop', None)]]
    assert _beams([_ev(S), _ev(S), _ev(S)]) == [
        [('start', None), ('start', None)], [('continue', None), ('continue', None)], [('stop', None), ('stop', None)]]
    assert _beams([_ev(S), _ev(S)]) == [[('start', None), ('start', None)], [('stop', None), ('stop', None)]]


def test_lone_sixteenth_gets_partial_beam():
    out = _beams([_ev(S), _ev(E), _ev(S)])
    assert out == [[('start', None), ('partial', 'right')], [('continue', None)], [('stop', None), ('partial', 'left')]]
    assert _beams([_ev(E), _ev(E), _ev(S)])[2] == [('stop', None), ('partial', 'left')]
    assert _beams([_ev(S), _ev(E), _ev(E)])[0] == [('start', None), ('partial', 'right')]


def test_groups_are_broken_by_rests_groupless_notes_and_long_notes():
    none = []
    start, stop = [('start', None)], [('stop', None)]
    assert _beams([_ev(E), _ev(E, kind='rest'), _ev(E)]) == [none, none, none]
    assert _beams([_ev(E), _ev(E, ()), _ev(E)]) == [none, none, none]
    assert _beams([_ev(E), _ev(Q), _ev(E)]) == [none, none, none]
    assert _beams([_ev(E), _ev(E), _ev(E, kind='rest'), _ev(E), _ev(E)]) == [start, stop, none, start, stop]
    assert _beams([_ev(Q), _ev(E), _ev(E)]) == [none, start, stop]
    # a lone note before a break or at the end is not a group
    assert _beams([_ev(E), _ev(E, kind='rest'), _ev(E), _ev(E)]) == [none, none, start, stop]
    assert _beams([_ev(E), _ev(E), _ev(E, kind='rest'), _ev(E)]) == [start, stop, none, none]


def test_new_group_starts_at_the_note_that_broke_the_old_one():
    start, stop, none = [('start', None)], [('stop', None)], []
    assert _beams([_ev(E, (1,)), _ev(E, (1,)), _ev(E, (2,)), _ev(E, (2,))]) == [start, stop, start, stop]
    # a long note of another group does not open a group; groups join on a shared id (intersection, not union)
    assert _beams([_ev(E, (1,)), _ev(E, (1,)), _ev(Q, (2,)), _ev(E, (2,)), _ev(E, (2,))]) == [
        start, stop, none, start, stop]
    assert _beams([_ev(E, (1,)), _ev(E, (1, 2)), _ev(E, (2,))]) == [start, [('continue', None)], stop]
