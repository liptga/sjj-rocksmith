"""Mutation tests of sjjrs.arrange (step 02): lick_frets, _fill, melody_slide_score, pick_up_flags."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

from sjjrs import arrange as AR


# --------------------------------------------------------------------------- lick_frets

def test_lick_frets_position_bounds_are_inclusive_and_frets_not_negative():
    assert AR.lick_frets([42], (1, 5), 22, tuning=[40]) == [(1, 2)]        # fret 2 = held - 3: the lowest place
    assert AR.lick_frets([48], (1, 5), 22, tuning=[40]) == [(1, 8)]        # fret 8 = held + 3: the highest place
    assert AR.lick_frets([48], (1, 5), 7, tuning=[40]) is None             # max_fret cuts the position
    assert AR.lick_frets([39], (1, 1), 22, tuning=[40]) is None            # fret -1 lies in the position but is no fret
    assert AR.lick_frets([40], (1, 1), 22, tuning=[40]) == [(1, 0)]


def test_lick_frets_cost_is_string_change_plus_a_tenth_of_the_fret_move():
    # two places equally one string away (strings 1 and 3 of a held note on string 2): the nearer fret wins, although
    # the first one in product order is the other
    assert AR.lick_frets([65], (2, 6), 22, tuning=[62, 50, 58]) == [(3, 7)]
    # the same string beats a neighbour string with the same fret, however far the fret is moved inside the position
    assert AR.lick_frets([64], (1, 5), 22, tuning=[62, 59]) == [(1, 2)]
    # the path is the cheapest over the whole lick, each note measured from the one before (the held note first)
    assert AR.lick_frets([62, 64, 65], (1, 2), 22, tuning=[62, 59]) == [(1, 0), (1, 2), (1, 3)]


# --------------------------------------------------------------------------- _fill

FILL_CASES = [
    # f15
    ((6, 8), 2, 54, 47, 6, 9, Fr(1), Fr(4), Fr(16), [], 12,
     None),
    # f17
    ((4, 4), 2, 49, 44, 6, 5, Fr(2), Fr(0), Fr(19, 2), [], 12,
     [(Fr(13, 2), 47, 1, 2), (Fr(7), 50, 1, 5), (Fr(15, 2), 52, 1, 7), (Fr(8), 50, 1, 5), (Fr(17, 2), 47, 0, 7), (Fr(9), 45, 0, 5)]),
    # f18
    ((6, 8), -1, 66, 74, 1, 13, Fr(2), Fr(4), Fr(9), [], 22,
     None),
    # f19
    ((4, 4), 0, 71, 68, 5, 3, Fr(4), Fr(4), Fr(13, 2), [], 12,
     [(Fr(5), 69, 5, 5), (Fr(11, 2), 67, 5, 3), (Fr(6), 69, 5, 5)]),
    # f30
    ((4, 4), 2, 78, 69, 1, 9, Fr(4), Fr(4), Fr(23, 2), [], 12,
     [(Fr(17, 2), 76, 5, 12), (Fr(9), 71, 5, 7), (Fr(19, 2), 74, 5, 10), (Fr(10), 76, 5, 12), (Fr(21, 2), 74, 5, 10), (Fr(11), 71, 5, 7)]),
    # f33
    ((6, 8), -1, 60, 57, 3, 15, Fr(4), Fr(0), Fr(17, 2), [(Fr(-100), Fr(17, 2), [0, 2, 5, 8, 9, 10]), (Fr(17, 2), Fr(100), [1, 2, 6, 8, 10, 11])], 12,
     [(Fr(11, 2), 62, 2, 12), (Fr(6), 57, 1, 12), (Fr(13, 2), 62, 2, 12), (Fr(7), 67, 3, 12), (Fr(15, 2), 62, 2, 12), (Fr(8), 57, 1, 12)]),
    # f35
    ((4, 4), 2, 68, 77, 6, 9, Fr(3), Fr(0), Fr(17, 2), [(Fr(-100), Fr(8), [0, 1, 2, 5, 10]), (Fr(8), Fr(100), [3, 4, 5, 8, 9])], 12,
     None),
    # f52
    ((6, 8), 2, 63, 58, 1, 13, Fr(3), Fr(4), Fr(7), [(Fr(-100), Fr(13, 2), [4, 6, 7]), (Fr(13, 2), Fr(100), [1, 3, 5, 7, 8, 9])], 12,
     None),
    # f54
    ((4, 4), 2, 64, 58, 5, 15, Fr(3), Fr(4), Fr(15, 2), [], 12,
     [(Fr(11, 2), 62, 2, 12), (Fr(6), 57, 1, 12), (Fr(13, 2), 62, 2, 12), (Fr(7), 57, 1, 12)]),
    # f62 (the notes on the beats 9 and 21/2 are chord tones, G and E)
    ((6, 8), 0, 79, 73, 1, 13, Fr(4), Fr(0), Fr(23, 2), [(Fr(-100), Fr(11), [0, 3, 4, 7, 8, 11]), (Fr(11), Fr(100), [0, 9, 10])], 22,
     [(Fr(17, 2), 76, 5, 12), (Fr(9), 79, 5, 15), (Fr(19, 2), 76, 5, 12), (Fr(10), 74, 5, 10), (Fr(21, 2), 76, 5, 12), (Fr(11), 72, 4, 13)]),
    # f64
    ((4, 4), 0, 61, 68, 4, 0, Fr(2), Fr(0), Fr(7), [(Fr(-100), Fr(13, 2), [3, 5, 6, 8, 10, 11]), (Fr(13, 2), Fr(100), [0, 3, 5, 6, 7, 8])], 5,
     [(Fr(4), 60, 4, 1), (Fr(9, 2), 57, 3, 2), (Fr(5), 60, 4, 1), (Fr(11, 2), 62, 4, 3), (Fr(6), 64, 5, 0), (Fr(13, 2), 67, 5, 3)]),
    # f74
    ((4, 4), 2, 55, 57, 2, 7, Fr(2), Fr(0), Fr(15, 2), [], 12,
     [(Fr(9, 2), 57, 2, 7), (Fr(5), 54, 1, 9), (Fr(11, 2), 52, 1, 7), (Fr(6), 54, 1, 9), (Fr(13, 2), 57, 2, 7), (Fr(7), 59, 2, 9)]),
    # f103
    ((6, 8), 0, 72, 78, 4, 12, Fr(3), Fr(0), Fr(17, 2), [], 22,
     [(Fr(11, 2), 69, 4, 10), (Fr(6), 67, 3, 12), (Fr(13, 2), 69, 3, 14), (Fr(7), 72, 4, 13), (Fr(15, 2), 74, 5, 10), (Fr(8), 76, 5, 12)]),
]


@pytest.mark.parametrize('ts,key,h,t,hstring,hfret,dur,hstart,nstart,timeline,max_fret,expected', FILL_CASES)
def test_fill_exact_licks(ts, key, h, t, hstring, hfret, dur, hstart, nstart, timeline, max_fret, expected):
    """Exact lick (or None) of hand-picked situations: the held note's length against FILL_MIN_PULSES (also in a compound
    meter), the room for 3..6 eighths, the pitches within FILL_RANGE of the held note, the chord of the last eighth
    (segment bounds), the ends within two semitones of the next note, the repeat discount and the held string."""
    song = SimpleNamespace(measure_at=lambda q: SimpleNamespace(ts=ts, key=key))
    held = AR.Note(hstart, hstart + dur, h, hstring, hfret)
    nxt = AR.Note(nstart, nstart + 1, t, 3, 5)
    tl = [(a, b, SimpleNamespace(tones=set(tones)), None) for a, b, tones in timeline]
    assert AR._fill(song, held, nxt, max_fret, tl) == expected


# --------------------------------------------------------------------------- melody_slide_score

def _slide_stub(lines, ts=(4, 4), key=0, length=4):
    """A song stub with measures of `length` quarters from 0; key=None: measures without a key signature."""
    def measure_at(q):
        m = SimpleNamespace(ts=ts, start=Fr(int(q // length) * length), length=Fr(length), vidx=1)
        if key is not None:
            m.key = key
        return m
    return SimpleNamespace(lines=lines, measure_at=measure_at)


def test_slide_score_downbeat_bonus_needs_the_measure_start():
    song = _slide_stub([(0, 8)])
    ev = [(3, 4, 60), (4, 5, 65)]                    # the target starts on the second measure's first beat
    assert AR.melody_slide_score(song, ev, 1, 'leap') == 3 + 2 + 1.5 + 0.5
    ev = [(2, 3, 60), (3, 4, 65)]                    # beat 4: a beat, but not the measure's first; source starts late
    assert AR.melody_slide_score(song, ev, 1, 'leap') == 3 + 1.5 + 0.5


def test_slide_score_long_target_counts_in_pulses_of_a_compound_meter():
    song = _slide_stub([(0, 6)], ts=(6, 8), length=3)           # pulse = 3/2: two quarters are less than two pulses
    ev = [(0, 1, 60), (1, 3, 65)]
    assert AR.melody_slide_score(song, ev, 1, 'leap') == 3 + 1.5 + 0.5
    ev = [(0, 1, 60), (1, 4, 65)]                               # three quarters = two pulses
    assert AR.melody_slide_score(song, ev, 1, 'leap') == 3 + 1.5 + 1.5 + 0.5


def test_slide_score_highest_note_of_the_line_is_found_by_the_event_start():
    song = _slide_stub([(0, 4)])
    ev = [(0, 1, 60), (1, 2, 65), (2, 3, 62), (3, 4, 72)]         # the last event ends on the line's end (= next line)
    assert AR.melody_slide_score(song, ev, 1, 'leap') == 3 + 0.5


def test_slide_score_without_a_key_signature_has_no_stable_degree_bonus():
    ev = [(0, 1, 60), (1, 2, 67)]
    assert AR.melody_slide_score(_slide_stub([(0, 4)], key=None), ev, 1, 'leap') == 3 + 1.5 + 0.5
    assert AR.melody_slide_score(_slide_stub([(0, 4)], key=0), ev, 1, 'leap') == 3 + 1.5 + 1 + 0.5


# --------------------------------------------------------------------------- pick_up_flags

def _pick_stub():
    m = SimpleNamespace(vidx=1, start=Fr(0), length=Fr(4), ts=(4, 4), end=Fr(4))
    return SimpleNamespace(measure_at=lambda q: m)


def test_pick_pendulum_an_odd_subdivision_falls_back_to_the_finest_grid():
    ev = [[Fr(0), Fr(1, 8), 60], [Fr(1, 5), Fr(1, 4), 62]]        # a fifth of a beat: on no grid of PICK_GRIDS
    assert AR.pick_up_flags(_pick_stub(), ev) == [False, True]      # 16 grid: step 3 of the beat = odd = up


def test_pick_pendulum_keeps_the_finest_grid_of_a_beat_over_its_later_coarser_notes():
    ev = [[Fr(1, 4), Fr(3, 8), 60], [Fr(1, 2), Fr(3, 4), 62]]      # sixteenth step 1, then an eighth: grid stays 4
    assert AR.pick_up_flags(_pick_stub(), ev) == [True, False]
