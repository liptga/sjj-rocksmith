"""Mutation tests of sjjrs.arrange (step 03): walking-line helpers, bar helpers, slap, bossa, funk melody helpers."""
from fractions import Fraction as Fr
from types import SimpleNamespace

from sjjrs import arrange as AR

C_MAJOR = {0, 2, 4, 5, 7, 9, 11}


# --------------------------------------------------------------------------- _walk_other

def test_walk_other_drops_an_octave_only_down_to_the_low_e():
    # slash chord: other = root + (chord root - bass) % 12
    sp = SimpleNamespace(bass=1, root=0, tones=())
    assert AR._walk_other(sp, 29) == 28                  # 40 - 12 == WALK_LOW is still allowed
    sp = SimpleNamespace(bass=0, root=9, tones=())
    assert AR._walk_other(sp, 28) == 37                  # 37 - 12 would lie below the low E


# --------------------------------------------------------------------------- _walk_fill / _scale_step

def test_walk_fill_pair_and_triplet_with_the_octave_rule():
    assert AR._walk_fill(C_MAJOR, 2, -1, False) == [12, -1]          # |prev - t| is a difference, not a sum
    assert AR._walk_fill(C_MAJOR, 26, 29, False) == [28, 29]         # a fill note equal to WALK_LOW stays
    assert AR._walk_fill(C_MAJOR, 40, 39, False) is None
    assert AR._walk_fill(C_MAJOR, 38, 40, False) is None


def test_walk_fill_triplet_looks_two_semitones_further_only():
    scale = {7, 10}
    assert AR._walk_fill(scale, 50, 40, False) == [43, 40]
    assert AR._walk_fill(scale, 50, 40, True) == [43, 40]            # no scale note within 2 semitones of X


def test_scale_step_nearest_note_in_both_directions():
    assert AR._scale_step(C_MAJOR, 41, 1, 3) == 43
    assert AR._scale_step(C_MAJOR, 41, -1, 3) == 40
    assert AR._scale_step({0}, 40, 1, 3) is None


# --------------------------------------------------------------------------- bars

def _bar_song(count=3, ts=(4, 4)):
    ms = [SimpleNamespace(ts=ts, vidx=i, length=Fr(4), start=Fr(4 * i), end=Fr(4 * i + 4)) for i in range(count)]
    return SimpleNamespace(measures=ms, measure_at=lambda t: ms[min(int(t // 4), count - 1)])


def test_bar_index_past_the_end_is_the_last_bar():
    song = _bar_song(3)
    assert AR._bar_index(song, Fr(5)) == 1
    assert AR._bar_index(song, Fr(100)) == 2


def test_bar_beats_is_an_integer_count():
    assert AR._bar_beats((6, 8)) == 2
    assert type(AR._bar_beats((6, 8))) is int
    assert AR._bar_beats((9, 8)) == 3
    assert type(AR._bar_beats((9, 8))) is int
    assert AR._bar_beats((3, 4)) == 3


def test_bar_offset_pickup_needs_a_short_first_bar_and_a_second_bar():
    pick = SimpleNamespace(ts=(4, 4), vidx=0, length=Fr(1), start=Fr(0), end=Fr(1))
    two = SimpleNamespace(measures=[pick, pick], measure_at=lambda t: pick)
    assert AR._bar_offset(two, Fr(0)) == (Fr(3), Fr(4), 4)          # counted from the bar's end
    one = SimpleNamespace(measures=[pick], measure_at=lambda t: pick)
    assert AR._bar_offset(one, Fr(0)) == (Fr(0), Fr(4), 4)


# --------------------------------------------------------------------------- _twobeat_strokes

def test_twobeat_strokes_window_edges_are_exclusive():
    song = _bar_song(3)
    # the beat 4 lies exactly pl/2 after the region start: not a stroke
    assert AR._twobeat_strokes(song, Fr(7, 2), Fr(12), [Fr(4)]) == [(Fr(7, 2), True)]
    assert AR._twobeat_strokes(song, Fr(0), Fr(4), [Fr(1, 2), Fr(2)]) == [(Fr(0), True), (Fr(2), False)]
    # the beat 4 lies exactly pl/4 before the region end: not a stroke
    assert AR._twobeat_strokes(song, Fr(0), Fr(17, 4), [Fr(4)]) == [(Fr(0), True)]
    assert AR._twobeat_strokes(song, Fr(0), Fr(9, 2), [Fr(4)]) == [(Fr(0), True), (Fr(4), True)]


def test_twobeat_strokes_three_beats_alternate_bar_by_bar():
    song = _bar_song(4, (3, 4))
    for m in song.measures:
        m.length = Fr(3)
        m.start = Fr(3 * m.vidx)
        m.end = m.start + 3
    song.measure_at = lambda t: song.measures[min(int(t // 3), 3)]
    assert AR._twobeat_strokes(song, Fr(0), Fr(12), [Fr(3), Fr(6), Fr(9)]) == [
        (Fr(0), True), (Fr(3), False), (Fr(6), True), (Fr(9), False)]


# --------------------------------------------------------------------------- slap_position

def test_slap_position_default_shapes():
    assert AR.slap_position(28) == (28, ((0, 0), (2, 2)))
    assert AR.slap_position(33) == (33, ((1, 0), (3, 2)))
    assert AR.slap_position(40) == (40, ((1, 7), (3, 9)))
    assert AR.slap_position(41) == (29, ((0, 1), (2, 3)))            # above fret 7 of the A string: an octave down
    assert AR.slap_position(27) is None


def test_slap_position_octave_down_must_stay_on_the_low_string():
    assert AR.slap_position(40, [28, 30]) == (28, ((0, 0), (2, 2)))   # 40 - 12 == the low string: allowed
    assert AR.slap_position(38, [28, 30]) is None                     # 26 lies below it
    assert AR.slap_position(38, [28, 20]) is None                     # (the check, not the later fret test)


def test_slap_position_highest_fret_is_inclusive():
    assert AR.slap_position(38, [28, 50]) == (38, ((0, 10), (2, 12)))
    assert AR.slap_position(39, [28, 50]) is None


# --------------------------------------------------------------------------- bossa_figure / chromatic_approach

def test_bossa_figure_compound_meters_alternate_on_the_pulses():
    assert AR.bossa_figure((6, 8)) == [(Fr(0), True), (Fr(3, 2), False)]
    assert AR.bossa_figure((9, 8)) == [(Fr(0), True), (Fr(3, 2), False), (Fr(3), True)]
    assert len(AR.bossa_figure((12, 8))) == 4


def test_chromatic_approach_of_the_same_root_goes_above():
    assert AR.chromatic_approach(30, 31) == 30
    assert AR.chromatic_approach(31, 30) == 31
    assert AR.chromatic_approach(30, 30) == 31


# --------------------------------------------------------------------------- funk helpers

def test_sixteenths_fit_boundary_with_its_tolerance(monkeypatch):
    monkeypatch.setattr(AR, 'FUNK_MIN_SIXTEENTH', 0.12)
    edge = 0.12 - 1e-9
    song = SimpleNamespace(beat_seconds=4 * edge, measure_at=lambda t: SimpleNamespace(ts=(4, 4)))
    assert AR.sixteenths_fit(song, 0) is True                         # exactly at the tolerance edge
    song.beat_seconds = 4 * (0.12 - 5e-10)
    assert AR.sixteenths_fit(song, 0) is True
    song.beat_seconds = 4 * (0.12 - 2e-9)
    assert AR.sixteenths_fit(song, 0) is False
    song.beat_seconds = None
    assert AR.sixteenths_fit(song, 0) is True


def _ts_song(ts):
    return SimpleNamespace(measure_at=lambda t: SimpleNamespace(ts=ts))


def test_melody_rests_edges(monkeypatch):
    monkeypatch.setattr(AR, 'FUNK_HOLD_PULSES', 2)
    song = _ts_song((4, 4))
    a, b = Fr(4), Fr(5)
    assert AR.melody_rests(song, [(a, a + 4, 60)], a, b) is True      # a long note starting at a holds
    assert AR.melody_rests(song, [(a, a + 2, 60)], a, b) is True      # exactly FUNK_HOLD_PULSES pulses holds
    assert AR.melody_rests(song, [(a, a + 1, 60)], a, b) is False     # a short note does not
    assert AR.melody_rests(song, [(a - 1, a, 60)], a, b) is True      # a note that ended at a is gone
    assert AR.melody_rests(song, [(a + 1, a + 2, 60)], a, a + 2) is False    # starts inside (a, b)
    assert AR.melody_rests(song, [(b, b + 1, 60)], a, b) is True      # starts at b: outside
    # the hold length counts pulses: a dotted quarter pulse in 6/8
    assert AR.melody_rests(_ts_song((6, 8)), [(a, a + 2, 60)], a, b) is False
    assert AR.melody_rests(_ts_song((6, 8)), [(a, a + 3, 60)], a, b) is True


def test_melody_clash_half_steps_and_time_edges():
    mel = [(Fr(0), Fr(4), 60)]
    assert AR.melody_clash(mel, Fr(0), 61) is True                    # note start is inside
    assert AR.melody_clash(mel, Fr(1), 59) is True                    # (59 - 60) % 12 == 11
    assert AR.melody_clash(mel, Fr(1), 62) is False
    assert AR.melody_clash(mel, Fr(1), 60) is False
    assert AR.melody_clash(mel, Fr(4), 61) is False                   # note end is outside
