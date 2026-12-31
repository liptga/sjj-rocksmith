"""innervoices.voice_lines: the alto, tenor and bass lines of a four-part score."""
from fractions import Fraction as Fr
from types import SimpleNamespace

from sjjrs import innervoices as IV
from sjjrs.score import Ev


def ev(s, e, staff, *pitches, voice=1):
    return Ev(Fr(s), Fr(e), tuple(pitches), staff, voice, 0)


def song(rh, lh, lead=False):
    return SimpleNamespace(rh_events=rh, lh_events=lh, is_lead_sheet=lead)


def n(s, e, midi):
    return (Fr(s), Fr(e), midi)


def test_lead_sheet_has_no_voices():
    assert IV.voice_lines(song([ev(0, 1, 0, 67)], [], lead=True)) is None


def test_separate_voices():
    rh = [ev(0, 1, 0, 72), ev(1, 2, 0, 74), ev(0, 2, 0, 67, voice=2)]       # soprano moves, alto held
    lh = [ev(0, 1, 1, 64), ev(1, 2, 1, 65), ev(0, 1, 1, 48, voice=2), ev(1, 2, 1, 47, voice=2)]
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 2, 67)]
    assert v['tenor'] == [n(0, 1, 64), n(1, 2, 65)]
    assert v['bass'] == [n(0, 1, 48), n(1, 2, 47)]


def test_chord_events_hold_both_voices():
    rh = [ev(0, 1, 0, 72, 67), ev(1, 2, 0, 71, 65)]
    lh = [ev(0, 2, 1, 60, 48)]
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 1, 67), n(1, 2, 65)]
    assert v['tenor'] == [n(0, 2, 60)]
    assert v['bass'] == [n(0, 2, 48)]


def test_unison():
    rh = [ev(0, 1, 0, 67), ev(1, 2, 0, 72, 64)]                              # one pitch: alto = soprano
    lh = [ev(0, 2, 1, 48)]                                                    # tenor = bass
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 1, 67), n(1, 2, 64)]
    assert v['tenor'] == [n(0, 2, 48)]
    assert v['bass'] == [n(0, 2, 48)]


def test_repeated_note_is_played_again():
    rh = [ev(0, 1, 0, 72, 67), ev(1, 2, 0, 74, 67)]
    lh = [ev(0, 1, 1, 60), ev(1, 2, 1, 60), ev(0, 2, 1, 48, voice=2)]
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 1, 67), n(1, 2, 67)]
    assert v['tenor'] == [n(0, 1, 60), n(1, 2, 60)]
    assert v['bass'] == [n(0, 2, 48)]


def test_rest_in_one_staff():
    rh = [ev(0, 1, 0, 72, 67), ev(2, 3, 0, 72, 67)]                          # right hand rests 1-2
    lh = [ev(0, 3, 1, 60, 48)]
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 1, 67), n(2, 3, 67)]
    assert v['tenor'] == [n(0, 3, 60)]
    assert v['bass'] == [n(0, 3, 48)]


def test_rest_across_the_other_staffs_onsets():
    rh = [ev(0, 1, 0, 72, 67), ev(3, 4, 0, 72, 65)]                          # right hand rests 1-3
    lh = [ev(0, 2, 1, 60, 48), ev(2, 4, 1, 62, 50)]                          # left hand moves at 2
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 1, 67), n(3, 4, 65)]
    assert v['tenor'] == [n(0, 2, 60), n(2, 4, 62)]


def test_held_alto_while_tenor_moves():
    rh = [ev(0, 4, 0, 72, 67)]
    lh = [ev(0, 1, 1, 60), ev(1, 2, 1, 62), ev(2, 4, 1, 64), ev(0, 4, 1, 48, voice=2)]
    v = IV.voice_lines(song(rh, lh))
    assert v['alto'] == [n(0, 4, 67)]
    assert v['tenor'] == [n(0, 1, 60), n(1, 2, 62), n(2, 4, 64)]
    assert v['bass'] == [n(0, 4, 48)]


def test_divided_chord():
    rh = [ev(0, 1, 0, 72, 67, 64)]                                            # alto = second highest
    lh = [ev(0, 1, 1, 60, 55, 48)]                                            # tenor highest, bass lowest
    v = IV.voice_lines(song(rh, lh))
    assert v == {'alto': [n(0, 1, 67)], 'tenor': [n(0, 1, 60)], 'bass': [n(0, 1, 48)]}


def test_lines_are_ordered_without_overlaps():
    rh = [ev(0, 1, 0, 72, 67), ev(1, Fr(3, 2), 0, 71), ev(Fr(3, 2), 2, 0, 69, 65), ev(3, 4, 0, 72, 64)]
    lh = [ev(0, 2, 1, 55), ev(0, 1, 1, 48, voice=2), ev(1, 2, 1, 43, voice=2), ev(3, 4, 1, 55, 48)]
    for line in IV.voice_lines(song(rh, lh)).values():
        for (s1, e1, _), (s2, _e2, _m) in zip(line, line[1:]):
            assert s1 < e1 <= s2


# --- fingering the shapes -----------------------------------------------------------------------------------------------

def test_candidates_third_and_sixth():
    third = IV.shape_candidates((60, 64))          # C4 + E4
    assert (-1, -1, -1, -1, 1, 0) in third         # B1 + open E
    assert (-1, -1, -1, 5, 5, -1) in third
    assert all(sum(f >= 0 for f in c) == 2 for c in third)
    sixth = IV.shape_candidates((64, 57))          # A3 + E4, given high to low
    assert (-1, -1, 7, -1, 5, -1) in sixth
    assert (-1, -1, 7, -1, -1, 0) in sixth         # open E with unplayed strings between
    assert (-1, 0, -1, -1, -1, 0) in IV.shape_candidates((45, 64))   # two open strings


def test_candidates_tenth_octave_and_unison():
    assert (-1, 3, -1, -1, 5, -1) in IV.shape_candidates((48, 64))     # C3 + E4: a tenth
    assert (-1, 3, -1, 5, -1, -1) in IV.shape_candidates((48, 60))     # octave
    uni = IV.shape_candidates((57, 57))
    assert uni
    assert all(sum(f >= 0 for f in c) == 1 for c in uni)
    assert (-1, -1, 7, -1, -1, -1) in uni


def test_candidates_order_span_and_limits():
    for c in IV.shape_candidates((48, 55, 64)):
        played = [(s, f + IV.GUITAR_TUNING[s]) for s, f in enumerate(c) if f >= 0]
        assert [p for _, p in played] == sorted(p for _, p in played)
        fretted = [f for f in c if f > 0]
        assert max(fretted) - min(fretted) < IV.SPAN
    # C3 on the A string fret 3 + C5 on the high E fret 8: five frets apart, beyond the span
    assert (-1, 3, -1, -1, -1, 8) not in IV.shape_candidates((48, 72))
    assert all(max(c) <= 5 for c in IV.shape_candidates((60, 64), max_fret=5))
    assert IV.shape_candidates(()) == []
    assert IV.shape_candidates((30, 50)) == []     # below the low E


def test_finger_shapes_stays_in_one_position():
    seq = [(60, 64), (59, 62), (57, 60), (59, 62)]
    shapes = IV.finger_shapes(seq)
    positions = {min(f for f in s if f > 0) for s in shapes if any(f > 0 for f in s)}
    assert max(positions) - min(positions) < IV.SPAN
    for s, ps in zip(shapes, seq):
        assert sorted(f + IV.GUITAR_TUNING[i] for i, f in enumerate(s) if f >= 0) == sorted(set(ps))


def test_finger_shapes_prefers_low_position_and_open_keeps_position():
    assert IV.finger_shapes([(45, 52)]) == [(-1, 0, 2, -1, -1, -1)]   # A2 + E3: open A, D fret 2
    shapes = IV.finger_shapes([(62, 67), (59, 64), (62, 67)])          # the open B + E between two fretted shapes
    assert shapes[1] == (-1, -1, -1, -1, 0, 0)
    assert shapes[0] == shapes[2]


def test_finger_shapes_bass_on_low_e_and_unplayable():
    shapes = IV.finger_shapes([(43, 59, 62), (30, 31), (41, 57, 60)])
    assert shapes[0][0] == 3
    assert shapes[1] is None
    assert shapes[2][0] == 1
    assert IV.finger_shapes([(30,)]) == [None]
    assert IV.finger_shapes([]) == []


def test_shape_fingers():
    assert IV.shape_fingers((-1, -1, -1, -1, -1, -1)) == ((-1,) * 6, False)
    assert IV.shape_fingers((-1, 0, 2, -1, -1, -1)) == ((-1, -1, 1, -1, -1, -1), False)
    assert IV.shape_fingers((-1, -1, -1, 5, 5, -1)) == ((-1, -1, -1, 1, 1, -1), True)       # adjacent: barre
    assert IV.shape_fingers((-1, -1, 5, -1, 5, -1)) == ((-1, -1, 1, -1, 2, -1), False)      # unplayed between
    assert IV.shape_fingers((-1, -1, 2, 0, 2, -1)) == ((-1, -1, 1, -1, 2, -1), False)       # open between
    assert IV.shape_fingers((3, -1, -1, 2, 3, -1)) == ((2, -1, -1, 1, 3, -1), False)
    assert IV.shape_fingers((-1, 5, -1, 8, 8, -1)) == ((-1, 1, -1, 3, 4, -1), False)        # squeezed into four
