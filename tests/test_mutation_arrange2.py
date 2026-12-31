"""More pinned values of the arrangement builders: beat thresholds, altered fifths of the walking bass, pickups,
the 30 % rule of the low bass variants and other meters of the fingerstyle grid."""
from fractions import Fraction as Fr

import pytest

from sjjrs import arrange as AR


class VM:
    def __init__(self, vidx, ts, start, end):
        self.vidx, self.ts, self.start, self.end = vidx, ts, Fr(start), Fr(end)
        self.length = self.end - self.start


class Ch:
    def __init__(self, start, root, suffix='', bass=None):
        self.start, self.root, self.suffix = Fr(start), root, suffix
        self.bass = root if bass is None else bass
        self.name = f'{root}{suffix}'


class ChordSong:
    """A song stub made of bars of one meter and the given chords."""
    first_ts = (4, 4)
    lh_events = []
    rh_events = []

    def __init__(self, chords, bars=2, ts=(4, 4), length=None):
        q = Fr(ts[0] * 4, ts[1])
        self.measures = [VM(i, ts, q * i, q * (i + 1)) for i in range(bars)]
        self.length = Fr(length) if length is not None else q * bars
        self.chords = chords
        self.first_ts = ts

    def measure_at(self, t):
        return next((m for m in self.measures if m.start <= t < m.end), self.measures[-1])

    lines = []

    def _melody_onsets(self):             # no slurs, melismas or fermatas (bass_melody_expr)
        return []


def starts(part, attr):
    return [float(x.start) for x in getattr(part, attr)]


# off-beat chord changes: where a beat still gets its own strum
@pytest.mark.parametrize('changes,expected', [
    ([0, 0.5], [0, 0.5, 2, 3]),                  # a beat exactly half a pulse after the chord start is skipped
    ([0, 0.6], [0, 0.6, 2, 3]),                  # 0.4 pulse after the start: skipped
    ([0, 0.45], [0, 0.45, 1, 2, 3]),             # 0.55 pulse after: played
    ([0, 3.25], [0, 1, 2, 3.25]),                # a beat exactly a quarter pulse before the end is skipped
    ([0, 3.22], [0, 1, 2, 3.22]),
    ([0, 3.3], [0, 1, 2, 3, 3.3]),               # 0.3 pulse before the end: played
])
def test_strum_and_walk_times_follow_the_beat_thresholds(changes, expected):
    chords = [Ch(Fr(c).limit_denominator(100), 0 if i % 2 == 0 else 7) for i, c in enumerate(changes)]
    song = ChordSong(chords, bars=1)
    got = starts(AR.build_rhythm_power(song), 'strums')
    assert got == expected[:len(got)]
    assert got[:len(expected)] == [x for x in expected if x < 4]
    walk = [float(n.start) for n in AR.build_walk(song).notes]
    assert walk[:len(expected)] == [x for x in expected if x < 4][:len(walk)]


@pytest.mark.parametrize('suffix,expected', [
    ('', [36, 43, 36, 32, 31, 38, 31, 38]),
    ('dim', [36, 42, 36, 32, 31, 38, 31, 38]),                 # the fifth of a diminished chord is the flat fifth
    ('aug', [36, 32, 36, 32, 31, 38, 31, 38]),                 # ... of an augmented one the sharp fifth, below the root
    ('7b13', [36, 43, 36, 32, 31, 38, 31, 38]),                # a chord that has both keeps the perfect fifth
])
def test_the_walk_plays_the_altered_fifth_of_the_chord(suffix, expected):
    part = AR.build_walk(ChordSong([Ch(0, 0, suffix), Ch(4, 7)], bars=2))
    assert [n.midi for n in part.notes] == expected


def test_a_two_beat_chord_ends_with_an_approach_note():
    part = AR.build_walk(ChordSong([Ch(0, 0), Ch(2, 7), Ch(4, 0)], bars=1))
    assert [n.midi for n in part.notes] == [36, 32, 31, 35, 36]
    assert part.info['approach_notes'] == 2


def test_a_walk_without_chords_has_no_fret():
    assert AR.build_walk(ChordSong([], bars=1)).info == {
        'notes': 0, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 0, 'drop_d': False, 'approach_notes': 0,
        'highest_fret': 0}


def _picks(song):
    return [(float(n.start), n.string) for n in AR.build_rhythm_finger(song).notes]


def test_fingerstyle_plucks_near_a_chord_change_are_skipped_when_too_close():
    song = ChordSong([Ch(0, 0), Ch(Fr(1, 4), 7), Ch(Fr(23, 10), 5), Ch(Fr(17, 5), 0)], bars=1)
    assert _picks(song) == [(0.0, 1), (0.25, 0), (1.0, 3), (1.5, 4), (2.0, 1), (2.3, 0), (3.0, 1), (3.4, 1)]


@pytest.mark.parametrize('ts,strings', [
    ((2, 4), [1, 4, 3, 4, 1, 4, 3, 4]),                              # two pulses a bar: B h m h
    ((3, 4), [1, 4, 3, 4, 2, 4, 1, 4, 3, 4, 2, 4]),                  # three: B h m h m2 h
    ((5, 4), [1, 4, 3, 4, 1, 4, 3, 4, 1, 4, 1, 4, 3, 4, 1, 4, 3, 4, 1, 4]),      # any other count falls back to two
    ((6, 4), [1, 4, 3, 4, 2, 4, 1, 4, 3, 4, 2, 4] * 2),              # a multiple of three: the three-pulse pattern
    ((8, 4), [1, 4, 3, 4, 2, 4, 3, 4] * 4),                          # a multiple of four: the four-pulse pattern
    ((9, 8), [1, 3, 4, 2, 3, 4, 1, 3, 4, 1, 3, 4, 2, 3, 4, 1, 3, 4]),            # compound meter: B m h A m h
])
def test_fingerstyle_pattern_of_the_meter(ts, strings):
    assert [s for _, s in _picks(ChordSong([Ch(0, 2, 'm')], bars=2, ts=ts))] == strings


def test_finger_grid_of_a_short_first_measure_without_a_partner_is_not_a_pickup():
    song = ChordSong([Ch(0, 0)], bars=1, length=2)
    song.measures = [VM(0, (4, 4), 0, 2)]
    assert [(float(a), b, c, d) for a, b, c, d in AR.finger_grid(song)] == [(0.0, 4, 0, 2), (0.5, 4, 1, 2), (1.0, 4, 2, 2), (1.5, 4, 3, 2)]
    assert [float(x) for x in AR.beat_times(song)] == [0.0, 1.0]


def test_finger_grid_of_a_two_beat_pickup_before_one_full_bar_counts_from_its_end():
    song = ChordSong([Ch(0, 0)], bars=1, length=6)
    song.measures = [VM(0, (4, 4), 0, 2), VM(1, (4, 4), 2, 6)]
    grid = [(float(a), b, c, d) for a, b, c, d in AR.finger_grid(song)]
    assert grid[:6] == [(0.0, 4, 4, 2), (0.5, 4, 5, 2), (1.0, 4, 6, 2), (1.5, 4, 7, 2), (2.0, 4, 0, 2), (2.5, 4, 1, 2)]
    assert [float(x) for x in AR.beat_times(song)] == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]


def test_melody_shift_keeps_a_group_that_exactly_fills_the_range():
    assert AR.melody_shift([[0, 1, [28, 60]]], 28, 60) == 0


def _low_song(low, high):
    from test_mutation_arrange import Stub, Ev
    song = Stub(*[Ev(i, i + 1, 27) for i in range(low)] + [Ev(low + i, low + i + 1, 50) for i in range(high)])
    song.length, song.measures = Fr(low + high), [VM(0, (4, 4), 0, low + high)]
    return song


def test_the_accompaniment_an_octave_down_is_kept_up_to_thirty_percent_folded_notes():
    assert 'bass_high' in AR.bass_parts(_low_song(4, 6))                      # the written octave is never dropped
    assert AR.bass_parts(_low_song(3, 7))['bass_high'].info['folded'] == 3
    assert 'bass' not in AR.bass_parts(_low_song(4, 6))                        # 4 of 10 fold in the low octave
    kept = AR.bass_parts(_low_song(3, 7))
    assert kept['bass'].info['folded'] == 3
    assert kept['bass'].info['events'] == 10     # exactly 30 %: kept


def test_double_stop_prefers_strings_close_together():
    assert AR.double_stop_shape([28, 40], AR.bass_open(), 17) == ((4, 0), (2, 2))
    assert AR.double_stop_shape([26, 38], AR.bass_open(True), 17) == ((4, 0), (2, 0))
    assert len(AR.double_stop_shape([40], AR.bass_open(), 17)) == 1                  # one note: no span to measure
