"""Mutation-killing tests of arrange._fall_position, _with_slide_graces, section_halves, slap_symbol, _slap_place,
_sounds_against and _slap_note."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import pytest

from sjjrs import arrange as AR

STD = AR.S2B.STD_TUNING


# --------------------------------------------------------------------------- _fall_position

def _fall(midi, fret=0, string=3, opens=(43, 38, 33, 28), max_fret=12):
    note = NS(midi=midi, fret=fret, string=string, fall_off=None)
    AR._fall_position(note, list(opens), max_fret)
    return note.string, note.fret, note.fall_off


def test_fall_position_moves_to_the_lowest_fret_of_at_least_the_minimum():
    assert AR.S2B.FALL_OFF_MIN_FRET == 3
    assert _fall(31, fret=0, string=0) == (3, 3, True)      # only the E string's fret 3: exactly the minimum counts
    assert _fall(40, fret=0, string=0) == (2, 7, True)      # D fret 2 is too low, A fret 7 is the lowest allowed
    assert _fall(46, opens=(43, 43), fret=0, string=1) == (0, 3, True)   # same fret twice: the lower string index


def test_fall_position_upper_boundary_and_no_place():
    assert _fall(40, max_fret=7, fret=0, string=0) == (2, 7, True)       # exactly max_fret is allowed
    assert _fall(40, max_fret=6, fret=0, string=0) == (0, 0, False)      # one above: no place, nothing falls off
    assert _fall(29, fret=1, string=3) == (3, 1, False)                  # fret 1 at best: stays, no fall-off


# --------------------------------------------------------------------------- _with_slide_graces

def _ev(ps):
    return [[Fr(i), Fr(i + 1), p, 'root'] for i, p in enumerate(ps)]


def _graces(ps, target, max_fret, tuning=STD, song=None):
    return AR._with_slide_graces(song or NS(), _ev(ps), tuning, max_fret, {Fr(target)})


def test_slide_grace_inserted_before_the_last_note_as_target():
    # the target is the last event; the grace is two semitones below the TARGET (not below the note before)
    assert _graces([32, 44, 41, 43], 3, 12) == [
        [0, 1, 32, 'root'], [1, 2, 44, 'root'], [2, Fr(11, 4), 41, 'root'], [Fr(11, 4), 3, 41, 'grace'],
        [3, 4, 43, 'slide']]


def test_slide_grace_at_the_first_event_uses_the_next_pitch_not_the_last():
    out = _graces([40, 45, 47], 1, 17)
    assert out == [[0, Fr(3, 4), 40, 'root'], [Fr(3, 4), 1, 43, 'grace'], [1, 2, 45, 'slide'], [2, 3, 47, 'root']]


def test_unplayable_slide_drops_the_grace_and_restores_the_note_before():
    # on a 4-fret bass the pair does not lie on one string two frets apart: back to the plain notes
    assert _graces([28, 33, 38], 2, 4) == [[0, 1, 28, 'root'], [1, 2, 33, 'root'], [2, 3, 38, 'root']]
    assert _graces([28, 33, 36, 40, 43], 4, 4)[-1] == [4, 5, 43, 'root']


def test_slide_graces_without_target_returns_the_events():
    ev = _ev([40, 45])
    assert AR._with_slide_graces(NS(), ev, STD, 17, set()) is ev


def test_octave_pair_flag_follows_the_second_note_on_and_the_drop_d_tuning():
    # pitches 32, 44 are an octave pair at index 1 (not only from index 2 on): it changes the fingering of the slide
    assert _graces([32, 44, 41, 43], 3, 12)[3][3] == 'grace'
    # drop D: the octave flag only rewards the shape; with the flag on every step (no octave test) the result differs
    assert _graces([44, 46, 34], 2, 20, AR.BASS_DROPD) == [[0, 1, 44, 'root'], [1, 2, 46, 'root'], [2, 3, 34, 'root']]


def test_short_scale_song_gets_the_four_fret_hand_span():
    ps = [42, 39, 44, 41]
    short = _graces(ps, 2, 20, song=NS(bass_short_scale=True))
    long_ = _graces(ps, 2, 20, song=NS(bass_short_scale=False))
    assert [x[3] for x in short] == ['root'] * 4
    assert [x[3] for x in long_] == ['root', 'root', 'grace', 'slide', 'root']


# --------------------------------------------------------------------------- section_halves

def test_section_halves_a_chorus_in_the_first_group_is_busy_throughout(monkeypatch):
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda song: [(0, 'chorus'), (4, 'verse')])
    song = NS(section_words=[], measures=[NS(start=Fr(i)) for i in range(8)])
    assert AR.section_halves(song) == ['busy'] * 4 + ['plain'] * 2 + ['busy'] * 2


def test_section_halves_bars_before_the_first_section_form_a_group_of_their_own(monkeypatch):
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda song: [(Fr(2), 'chorus')])
    song = NS(section_words=[], measures=[NS(start=Fr(i)) for i in range(4)])
    assert AR.section_halves(song) == ['plain', 'busy', 'busy', 'busy']


# --------------------------------------------------------------------------- slap_symbol

def _bar_song(ts):
    full = Fr(ts[0] * 4, ts[1])
    vm = NS(start=Fr(0), end=full, length=full, ts=ts, vidx=0)
    return NS(measures=[vm], measure_at=lambda t: vm)


@pytest.mark.parametrize('ts, sixteenths, expected', [
    ((4, 4), range(16), 'T--x' '.xP.' 'T.x.' 'P.x.'),
    ((3, 4), range(12), 'T--x' '.xP.' 'T.P.'),
    ((2, 4), range(8), 'T--x' '.xP.'),
    ((5, 4), range(20), 'T--x' '.xP.' 'T.x.' 'P.x.' 'T--x'),      # no 5-beat pattern: the 4-beat one, cycled
    ((7, 8), range(14), 'T--x.xP.T.x.P.x.'[:14]),            # a half-integer bar length: the 4-beat one
])
def test_slap_symbol_pattern_table_of_the_bar_length(ts, sixteenths, expected):
    song = _bar_song(ts)
    got = ''.join(AR.slap_symbol(song, 'plain', Fr(i, 4)) for i in sixteenths)
    assert got == expected


def test_slap_symbol_compound_meter_uses_the_compound_cells():
    song = _bar_song((6, 8))
    assert ''.join(AR.slap_symbol(song, 'plain', Fr(i, 4)) for i in range(12)) == 'T--x.P' 'x.T.P.'


# --------------------------------------------------------------------------- _slap_place

def test_slap_place_boundaries_and_nearest_fret():
    assert AR.SLAP_MAX_FRET == 12
    assert AR._slap_place(28, 0) == (0, 0)                 # the open E string: fret 0 counts
    assert AR._slap_place(33, 0) == (1, 0)                 # the open A string is nearest to fret 0
    assert AR._slap_place(33, 5) == (0, 5)                 # E fret 5 is nearest to fret 5
    assert AR._slap_place(33 + 12, 12) == (1, 12)          # fret 12 on the A string is the highest allowed
    assert AR._slap_place(28 + 12, 12) == (0, 12)          # fret 12 on E; A fret 7 is farther from 12
    # nearest fret: 38 is E fret 10 or A fret 5
    assert AR._slap_place(38, 10) == (0, 10)
    assert AR._slap_place(38, 5) == (1, 5)
    assert AR._slap_place(38, 7) == (1, 5)                 # |5-7| = 2 < |10-7| = 3
    assert AR._slap_place(38, 8) == (0, 10)


# --------------------------------------------------------------------------- _sounds_against / _slap_note

def test_sounds_against_overlap_boundaries():
    mel = lambda s, e, m=61: [(Fr(s), Fr(e), m)]
    assert AR._sounds_against(mel(1, 3), 2, 4, 60)         # inside the window, a half step above
    assert AR._sounds_against(mel(1, 3), 2, 4, 62)         # 11 semitones' class: a half step below
    assert not AR._sounds_against(mel(1, 3), 2, 4, 63)     # a whole step: no clash
    assert not AR._sounds_against(mel(4, 5), 2, 4, 60)     # starts exactly at b: outside [a, b)
    assert not AR._sounds_against(mel(0, 2), 2, 4, 60)     # ends exactly at a: outside
    assert not AR._sounds_against(mel(0, 1), 2, 4, 60)     # ends before a (starts before b): outside
    assert not AR._sounds_against(mel(5, 6), 2, 4, 60)     # starts after b (ends after a): outside


def test_slap_note_has_equal_start_and_end():
    note, role = AR._slap_note(Fr(3, 2), 40, (1, 7), 'root', slap=True)
    assert (note.start, note.end, note.midi, note.string, note.fret, note.slap, role) == (
        Fr(3, 2), Fr(3, 2), 40, 1, 7, True, 'root')
