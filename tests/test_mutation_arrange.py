"""Pinned outputs of the arrangement builders (for the mutation survivors of sjjrs.arrange): a change in a boundary, an index or an info key shows up here."""
from fractions import Fraction as Fr

import pytest

from sjjrs import arrange as AR
from test_rhythm_parts import songs  # noqa: F401

WALK = {
    '4/4': [(0.0, 1.0, 36, 1, 3), (1.0, 2.0, 43, 3, 0), (2.0, 3.0, 36, 1, 3), (3.0, 4.0, 32, 0, 4), (4.0, 5.0, 31, 0, 3), (5.0, 6.0, 38, 2, 0), (6.0, 7.0, 31, 0, 3), (7.0, 8.0, 32, 0, 4), (8.0, 9.0, 33, 1, 0), (9.0, 10.0, 29, 0, 1), (10.0, 11.0, 33, 1, 0), (11.0, 12.0, 35, 1, 2), (12.0, 13.0, 36, 1, 3), (13.0, 14.0, 43, 3, 0), (14.0, 15.0, 36, 1, 3), (15.0, 16.0, 43, 3, 0)],
    '3/4': [(0.0, 1.0, 36, 1, 3), (1.0, 2.0, 43, 3, 0), (2.0, 3.0, 32, 0, 4), (3.0, 4.0, 31, 0, 3), (4.0, 5.0, 38, 2, 0), (5.0, 6.0, 32, 0, 4), (6.0, 7.0, 33, 1, 0), (7.0, 8.0, 29, 0, 1), (8.0, 9.0, 35, 1, 2), (9.0, 10.0, 36, 1, 3), (10.0, 11.0, 43, 3, 0), (11.0, 12.0, 36, 1, 3)],
    '6/8': [(0.0, 1.5, 36, 1, 3), (1.5, 3.0, 43, 3, 0), (3.0, 4.0, 32, 0, 4), (4.0, 5.5, 31, 0, 3), (5.5, 7.0, 38, 2, 0), (7.0, 8.0, 32, 0, 4), (8.0, 9.5, 33, 1, 0), (9.5, 11.0, 29, 0, 1), (11.0, 12.0, 35, 1, 2), (12.0, 13.5, 36, 1, 3), (13.5, 15.0, 43, 3, 0), (15.0, 16.0, 36, 1, 3)],
    'pickup': [(1.0, 2.0, 36, 1, 3), (2.0, 3.0, 43, 3, 0), (3.0, 4.0, 36, 1, 3), (4.0, 5.0, 32, 0, 4), (5.0, 6.0, 31, 0, 3), (6.0, 7.0, 38, 2, 0), (7.0, 8.0, 31, 0, 3), (8.0, 9.0, 32, 0, 4), (9.0, 10.0, 33, 1, 0), (10.0, 11.0, 29, 0, 1), (11.0, 12.0, 33, 1, 0), (12.0, 13.0, 35, 1, 2), (13.0, 14.0, 36, 1, 3), (14.0, 15.0, 43, 3, 0), (15.0, 16.0, 36, 1, 3), (16.0, 17.0, 43, 3, 0)],
}
POWER = {
    '4/4': [(0.0, 1.0, 0, 0), (1.0, 2.0, 0, 0), (2.0, 3.0, 0, 0), (3.0, 4.0, 0, 0), (4.0, 5.0, 1, 1), (5.0, 6.0, 1, 1), (6.0, 7.0, 1, 1), (7.0, 8.0, 1, 1), (8.0, 9.0, 2, 2), (9.0, 10.0, 2, 2), (10.0, 11.0, 2, 2), (11.0, 12.0, 2, 2), (12.0, 13.0, 0, 3), (13.0, 14.0, 0, 3), (14.0, 15.0, 0, 3), (15.0, 16.0, 0, 3)],
    '6/8': [(0.0, 1.5, 0, 0), (1.5, 3.0, 0, 0), (3.0, 4.0, 0, 0), (4.0, 5.5, 1, 1), (5.5, 7.0, 1, 1), (7.0, 8.0, 1, 1), (8.0, 9.5, 2, 2), (9.5, 11.0, 2, 2), (11.0, 12.0, 2, 2), (12.0, 13.5, 0, 3), (13.5, 15.0, 0, 3), (15.0, 16.0, 0, 3)],
    'pickup': [(1.0, 2.0, 0, 0), (2.0, 3.0, 0, 0), (3.0, 4.0, 0, 0), (4.0, 5.0, 0, 0), (5.0, 6.0, 1, 1), (6.0, 7.0, 1, 1), (7.0, 8.0, 1, 1), (8.0, 9.0, 1, 1), (9.0, 10.0, 2, 2), (10.0, 11.0, 2, 2), (11.0, 12.0, 2, 2), (12.0, 13.0, 2, 2), (13.0, 14.0, 0, 3), (14.0, 15.0, 0, 3), (15.0, 16.0, 0, 3), (16.0, 17.0, 0, 3)],
}
FINGER = {
    '4/4': [(0.0, 0.5, 48, 1, 3), (0.5, 1.0, 64, 5, 0), (1.0, 1.5, 60, 4, 1), (1.5, 2.0, 64, 5, 0), (2.0, 2.5, 52, 2, 2), (2.5, 3.0, 64, 5, 0), (3.0, 3.5, 60, 4, 1), (3.5, 4.0, 64, 5, 0), (4.0, 4.5, 55, 3, 0), (4.5, 5.0, 65, 5, 1), (5.0, 5.5, 59, 4, 0), (5.5, 6.0, 65, 5, 1), (6.0, 6.5, 55, 3, 0), (6.5, 7.0, 65, 5, 1), (7.0, 7.5, 59, 4, 0), (7.5, 8.0, 65, 5, 1), (8.0, 8.5, 45, 1, 0), (8.5, 9.0, 57, 3, 2), (9.0, 9.5, 53, 2, 3), (9.5, 10.0, 57, 3, 2), (10.0, 10.5, 45, 1, 0), (10.5, 11.0, 57, 3, 2), (11.0, 11.5, 53, 2, 3), (11.5, 12.0, 57, 3, 2), (12.0, 12.5, 48, 1, 3), (12.5, 13.0, 64, 5, 0), (13.0, 13.5, 59, 4, 0), (13.5, 14.0, 64, 5, 0), (14.0, 14.5, 52, 2, 2), (14.5, 15.0, 64, 5, 0), (15.0, 15.5, 59, 4, 0), (15.5, 16.0, 64, 5, 0)],
    '3/4': [(0.0, 0.5, 48, 1, 3), (0.5, 1.0, 64, 5, 0), (1.0, 1.5, 60, 4, 1), (1.5, 2.0, 64, 5, 0), (2.0, 2.5, 55, 3, 0), (2.5, 3.0, 64, 5, 0), (3.0, 3.5, 55, 3, 0), (3.5, 4.0, 65, 5, 1), (4.0, 4.5, 59, 4, 0), (4.5, 5.0, 65, 5, 1), (5.0, 5.5, 59, 4, 0), (5.5, 6.0, 65, 5, 1), (6.0, 6.5, 45, 1, 0), (6.5, 7.0, 57, 3, 2), (7.0, 7.5, 53, 2, 3), (7.5, 8.0, 57, 3, 2), (8.0, 8.5, 53, 2, 3), (8.5, 9.0, 57, 3, 2), (9.0, 9.5, 48, 1, 3), (9.5, 10.0, 64, 5, 0), (10.0, 10.5, 59, 4, 0), (10.5, 11.0, 64, 5, 0), (11.0, 11.5, 55, 3, 0), (11.5, 12.0, 64, 5, 0)],
    '6/8': [(0.0, 0.5, 48, 1, 3), (0.5, 1.0, 60, 4, 1), (1.0, 1.5, 64, 5, 0), (1.5, 2.0, 52, 2, 2), (2.0, 2.5, 60, 4, 1), (2.5, 3.0, 64, 5, 0), (3.0, 3.5, 48, 1, 3), (3.5, 4.0, 60, 4, 1), (4.0, 4.5, 55, 3, 0), (4.5, 5.0, 59, 4, 0), (5.0, 5.5, 65, 5, 1), (5.5, 6.0, 55, 3, 0), (6.0, 6.5, 59, 4, 0), (6.5, 7.0, 65, 5, 1), (7.0, 7.5, 55, 3, 0), (7.5, 8.0, 59, 4, 0), (8.0, 8.5, 45, 1, 0), (8.5, 9.0, 53, 2, 3), (9.0, 9.5, 57, 3, 2), (9.5, 10.0, 45, 1, 0), (10.0, 10.5, 53, 2, 3), (10.5, 11.0, 57, 3, 2), (11.0, 11.5, 45, 1, 0), (11.5, 12.0, 53, 2, 3), (12.0, 12.5, 48, 1, 3), (12.5, 13.0, 59, 4, 0), (13.0, 13.5, 64, 5, 0), (13.5, 14.0, 52, 2, 2), (14.0, 14.5, 59, 4, 0), (14.5, 15.0, 64, 5, 0), (15.0, 15.5, 48, 1, 3), (15.5, 16.0, 59, 4, 0)],
    'pickup': [(1.0, 1.5, 48, 1, 3), (1.5, 2.0, 64, 5, 0), (2.0, 2.5, 60, 4, 1), (2.5, 3.0, 64, 5, 0), (3.0, 3.5, 52, 2, 2), (3.5, 4.0, 64, 5, 0), (4.0, 4.5, 60, 4, 1), (4.5, 5.0, 64, 5, 0), (5.0, 5.5, 55, 3, 0), (5.5, 6.0, 65, 5, 1), (6.0, 6.5, 59, 4, 0), (6.5, 7.0, 65, 5, 1), (7.0, 7.5, 55, 3, 0), (7.5, 8.0, 65, 5, 1), (8.0, 8.5, 59, 4, 0), (8.5, 9.0, 65, 5, 1), (9.0, 9.5, 45, 1, 0), (9.5, 10.0, 57, 3, 2), (10.0, 10.5, 53, 2, 3), (10.5, 11.0, 57, 3, 2), (11.0, 11.5, 45, 1, 0), (11.5, 12.0, 57, 3, 2), (12.0, 12.5, 53, 2, 3), (12.5, 13.0, 57, 3, 2), (13.0, 13.5, 48, 1, 3), (13.5, 14.0, 64, 5, 0), (14.0, 14.5, 59, 4, 0), (14.5, 15.0, 64, 5, 0), (15.0, 15.5, 52, 2, 2), (15.5, 16.0, 64, 5, 0), (16.0, 16.5, 59, 4, 0), (16.5, 17.0, 64, 5, 0)],
}
GRID = {
    '3/4': [(0.0, 3, 0, 2), (0.5, 3, 1, 2), (1.0, 3, 2, 2), (1.5, 3, 3, 2), (2.0, 3, 4, 2), (2.5, 3, 5, 2), (3.0, 3, 0, 2), (3.5, 3, 1, 2), (4.0, 3, 2, 2), (4.5, 3, 3, 2), (5.0, 3, 4, 2), (5.5, 3, 5, 2), (6.0, 3, 0, 2), (6.5, 3, 1, 2), (7.0, 3, 2, 2), (7.5, 3, 3, 2), (8.0, 3, 4, 2), (8.5, 3, 5, 2), (9.0, 3, 0, 2), (9.5, 3, 1, 2), (10.0, 3, 2, 2), (10.5, 3, 3, 2), (11.0, 3, 4, 2), (11.5, 3, 5, 2)],
    '6/8': [(0.0, 2, 0, 3), (0.5, 2, 1, 3), (1.0, 2, 2, 3), (1.5, 2, 3, 3), (2.0, 2, 4, 3), (2.5, 2, 5, 3), (3.0, 2, 6, 3), (3.5, 2, 7, 3), (4.0, 2, 0, 3), (4.0, 2, 8, 3), (4.5, 2, 1, 3), (5.0, 2, 2, 3), (5.5, 2, 3, 3), (6.0, 2, 4, 3), (6.5, 2, 5, 3), (7.0, 2, 6, 3), (7.5, 2, 7, 3), (8.0, 2, 0, 3), (8.0, 2, 8, 3), (8.5, 2, 1, 3), (9.0, 2, 2, 3), (9.5, 2, 3, 3), (10.0, 2, 4, 3), (10.5, 2, 5, 3), (11.0, 2, 6, 3), (11.5, 2, 7, 3), (12.0, 2, 0, 3), (12.0, 2, 8, 3), (12.5, 2, 1, 3), (13.0, 2, 2, 3), (13.5, 2, 3, 3), (14.0, 2, 4, 3), (14.5, 2, 5, 3), (15.0, 2, 6, 3), (15.5, 2, 7, 3), (16.0, 2, 8, 3)],
    'pickup': [(0.0, 4, 6, 2), (0.5, 4, 7, 2), (1.0, 4, 0, 2), (1.5, 4, 1, 2), (2.0, 4, 2, 2), (2.5, 4, 3, 2), (3.0, 4, 4, 2), (3.5, 4, 5, 2), (4.0, 4, 6, 2), (4.5, 4, 7, 2), (5.0, 4, 0, 2), (5.5, 4, 1, 2), (6.0, 4, 2, 2), (6.5, 4, 3, 2), (7.0, 4, 4, 2), (7.5, 4, 5, 2), (8.0, 4, 6, 2), (8.5, 4, 7, 2), (9.0, 4, 0, 2), (9.5, 4, 1, 2), (10.0, 4, 2, 2), (10.5, 4, 3, 2), (11.0, 4, 4, 2), (11.5, 4, 5, 2), (12.0, 4, 6, 2), (12.5, 4, 7, 2), (13.0, 4, 0, 2), (13.5, 4, 1, 2), (14.0, 4, 2, 2), (14.5, 4, 3, 2), (15.0, 4, 4, 2), (15.5, 4, 5, 2), (16.0, 4, 6, 2), (16.5, 4, 7, 2)],
}


def _notes(part):
    return [(float(n.start), float(n.end), n.midi, n.string, n.fret) for n in part.notes]


@pytest.mark.parametrize('meter', ['4/4', '3/4', '6/8', 'pickup'])
def test_walk_notes_are_pinned(songs, meter):
    part = AR.build_walk(songs[meter])
    assert _notes(part) == WALK[meter]
    assert part.info == {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                         'drop_d': False, 'approach_notes': 3, 'highest_fret': 4}


@pytest.mark.parametrize('meter', ['4/4', '6/8', 'pickup'])
def test_power_strums_are_pinned(songs, meter):
    part = AR.build_rhythm_power(songs[meter])
    assert [(float(x.start), float(x.end), x.chord, x.region) for x in part.strums] == POWER[meter]
    assert part.info == {'capo': 0, 'chords': 4, 'distinct_chords': 3}
    assert part.strings == 6


@pytest.mark.parametrize('meter', ['4/4', '3/4', '6/8', 'pickup'])
def test_fingerstyle_notes_are_pinned(songs, meter):
    part = AR.build_rhythm_finger(songs[meter])
    assert _notes(part) == FINGER[meter]
    assert part.info == {'capo': 0, 'chords': 4, 'distinct_chords': 4, 'notes': len(part.notes)}
    assert part.strings == 6
    assert part.capo == 0
    assert not any(t.barre for t in part.templates)


@pytest.mark.parametrize('meter', ['3/4', '6/8', 'pickup'])
def test_finger_grid_is_pinned(songs, meter):
    assert [(float(a), b, c, d) for a, b, c, d in AR.finger_grid(songs[meter])] == GRID[meter]


class _VM:
    vidx, ts = 0, (4, 4)
    start, end, length = Fr(0), Fr(4), Fr(4)


class _Chord:
    def __init__(self, start, root, suffix, name):
        self.start, self.root, self.bass, self.suffix, self.name = Fr(start), root, root, suffix, name


class _Song:
    """Two 4/4 bars with four hard chords (F# B C#m G#m): a capo makes them easier."""
    chords = [_Chord(0, 6, '', 'F#'), _Chord(2, 11, '', 'B'), _Chord(4, 1, 'm', 'C#m'), _Chord(6, 8, 'm', 'G#m')]
    length = Fr(8)
    first_ts = (4, 4)
    measures = [_VM(), type('V2', (_VM,), {'vidx': 1, 'start': Fr(4), 'end': Fr(8)})()]
    measure_at = staticmethod(lambda t: _VM)


def test_fingerstyle_with_a_capo_plays_the_shapes_above_the_capo():
    part = AR.build_rhythm_finger(_Song)
    full = AR.build_rhythm(_Song, False)
    assert part.capo == full.capo > 0
    assert part.info['capo'] == part.capo
    assert [t.name for t in part.templates] == [t.name for t in full.templates]
    assert part.info == {'capo': part.capo, 'chords': 4, 'distinct_chords': 4, 'notes': len(part.notes)}
    for n in part.notes:
        assert n.midi == AR.CH.OPEN[n.string] + part.capo + (n.fret - part.capo if n.fret else 0)
        assert n.fret == 0 or n.fret > part.capo
    first = part.notes[0]
    assert first.start == 0
    assert first.end == Fr(1, 2)


def test_finger_roles_of_a_four_string_shape():
    class Song(_Song):
        chords = [_Chord(0, 2, 'm', 'Dm')]
        length = Fr(4)
        measures = [_VM()]
    part = AR.build_rhythm_finger(Song)
    assert [n.string for n in part.notes] == [1, 4, 3, 4, 2, 4, 3, 4]     # B, h, m, h, A, h, m, h of x0 2 3 1 style shape


def test_finger_roles_of_a_three_string_shape():
    class Song(_Song):
        chords = [_Chord(0, 5, '5', 'F5')]
        length = Fr(4)
        measures = [_VM()]
    part = AR.build_rhythm_finger(Song)
    played = sorted({n.string for n in part.notes})
    assert len(played) == 3 or len(played) == 4
    strings = [n.string for n in part.notes]
    assert strings[0] == min(played)
    assert strings[1] == max(played)
    assert strings[2] == played[-2]


def test_power_shape_picks_the_lower_neck_at_the_tie():
    assert AR.power_shape(5)[0][:3] == (1, 3, 3)             # F: fret 1 on the low E, fret 8 on the A string
    assert AR.power_shape(0)[0][1:4] == (3, 5, 5)            # C: fret 8 on the low E, fret 3 on the A string
    assert AR.power_shape(6)[0][:3] == (2, 4, 4)             # F#: 2 on the low E, 9 on the A: low E
    assert AR.power_shape(1)[0][1:4] == (4, 6, 6)            # C#: 9 on the low E, 4 on the A: A string
    assert AR.power_shape(5)[1] == (1, 3, 4, -1, -1, -1)
    assert AR.power_shape(4)[1] == (-1, 1, 2, -1, -1, -1)


def test_beat_times_and_grid_of_a_pickup_start_at_zero(songs):
    song = songs['pickup']
    beats = AR.beat_times(song)
    assert [float(b) for b in beats[:5]] == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert [float(b) for b in AR.beat_times(songs['6/8'])[:4]] == [0.0, 1.5, 3.0, 4.0]
    assert all(b <= song.length for b in beats)


class Ev:
    def __init__(self, s, e, *pitches):
        self.start, self.end, self.pitches = Fr(s), Fr(e), tuple(pitches)
        self.slur_lh = False


class Stub:
    def __init__(self, *lh, rh=()):
        self.lh_events = list(lh)
        self.rh_events = list(rh)
        self.chords = []
        self.is_lead_sheet = False
        self.lines = []

    def _melody_onsets(self):             # no slurs, melismas or fermatas (bass_melody_expr)
        return []

    def measure_at(self, _t):
        return type('Measure', (), {'ts': (4, 4), 'start': Fr(0), 'length': Fr(4), 'vidx': 1, 'key': 0})


def test_folded_count_edges_of_the_range():
    top = AR.bass_open()[0] + 17
    assert AR.folded_count(Stub(Ev(0, 1, top)), 0, False) == 0
    assert AR.folded_count(Stub(Ev(0, 1, top + 1)), 0, False) == 1
    assert AR.folded_count(Stub(Ev(0, 1, 28)), 0, False) == 0
    assert AR.folded_count(Stub(Ev(0, 1, 27)), 0, False) == 1
    assert AR.folded_count(Stub(Ev(0, 1, top + 1)), 0, False, 18) == 0           # the max fret argument counts
    assert AR.folded_count(Stub(Ev(0, 1, top)), 0, False, 16) == 1
    assert AR.folded_count(Stub(Ev(0, 1, 27)), 0, True) == 0


def test_wants_drop_d_needs_the_difference_not_the_sum():
    assert not AR.wants_drop_d(Stub(Ev(0, 1, 38), Ev(1, 2, 37)))        # drop D saves one of the two folded notes
    assert not AR.wants_drop_d(Stub(Ev(0, 1, 40), Ev(1, 2, 40)))        # E2 - 12 fits the low E already
    assert not AR.wants_drop_d(Stub(Ev(0, 1, 27), Ev(1, 2, 27)))        # these only fit one octave up of the drop D shift
    assert AR.wants_drop_d(Stub(Ev(0, 1, 38), Ev(1, 2, 38)))
    assert AR.wants_drop_d(Stub(Ev(0, 1, 38), Ev(1, 2, 38), Ev(2, 3, 37)))


def test_double_stop_shape_is_pinned():
    tuning = AR.bass_open()
    assert AR.double_stop_shape([38, 45], tuning, 17) == ((2, 0), (1, 2))
    assert AR.double_stop_shape([40, 52], tuning, 17) == ((3, 7), (1, 9))
    assert AR.double_stop_shape([45, 52, 57], tuning, 17) == ((3, 12), (2, 14), (1, 14))
    assert AR.double_stop_shape([28, 35], tuning, 17) == ((4, 0), (3, 2))
    assert AR.double_stop_shape([43, 55], tuning, 12) == ((3, 10), (1, 12))
    assert AR.double_stop_shape([43, 55], tuning, 11) is None            # the octave needs fret 12 on the G string
    assert AR.double_stop_shape([57, 60], tuning, 17) == None


def test_melody_shift_edges():
    assert AR.melody_shift([[0, 1, [60]]], 28, 60) == -24
    assert AR.melody_shift([[0, 1, [61]]], 28, 60) == -24
    assert AR.melody_shift([[0, 1, [28]]], 28, 60) == 0
    assert AR.melody_shift([[0, 1, [40, 52]]], 28, 60) == -12
    assert AR.melody_shift([[0, 1, [30]], [1, 2, [90]], [2, 3, [31]]], 28, 60) == 0
    assert AR.melody_shift([[0, 1, [100]]], 28, 60) == -60
    assert AR.melody_shift([[0, 1, [28]], [1, 2, [28]], [2, 3, [88]]], 28, 60) == 0
