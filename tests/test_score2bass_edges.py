"""Edge cases of score2bass's bass_voice/assign_frets (the two functions sjjrs.arrange still uses), found by
mutation testing."""
import score2bass as S


def test_bass_voice_prefers_the_later_note_of_equal_pitch_and_cuts_at_the_next_start():
    notes = [(0, 4, 40), (2, 3, 40)]
    assert S.bass_voice(notes) == [[0, 2, 40], [2, 3, 40]]
    notes = [(0, 50, 40), (100, 101, 43)]
    assert S.bass_voice(notes) == [[0, 50, 40], [100, 101, 43]]


# ------------------------------------------------------------------------------------------- frets

PITCHES = [28, 33, 38, 43, 45, 47, 50, 52, 55, 57, 59, 60, 58, 34, 35, 36, 40, 41, 42, 44, 46, 48, 49, 51, 53, 54, 56,
           29, 30, 31, 32, 37, 39, 28, 60, 28, 43, 43, 45, 45, 38, 33, 28, 35, 42, 49, 56, 44]


def test_assign_frets_follows_the_pitches_and_costs():
    path = S.assign_frets(PITCHES, S.STD_TUNING, 17)
    assert [S.STD_TUNING[s - 1] + f for s, f in path] == PITCHES
    assert path == GOLDEN_PATH


# characterisation of the Viterbi search on PITCHES (checked to be playable and compact)
GOLDEN_PATH = [(4, 0), (3, 0), (2, 0), (1, 0), (1, 2), (1, 4), (1, 7), (1, 9), (1, 12), (1, 14), (1, 16), (1, 17), (1, 15), (3, 1), (3, 2), (3, 3), (2, 2), (2, 3), (2, 4), (1, 1), (1, 3), (1, 5), (1, 6), (1, 8), (1, 10), (1, 11), (1, 13), (4, 1), (4, 2), (4, 3), (4, 4), (3, 4), (2, 1), (4, 0), (1, 17), (4, 0), (1, 0), (1, 0), (1, 2), (1, 2), (2, 0), (3, 0), (4, 0), (3, 2), (2, 4), (1, 6), (1, 13), (2, 6)]


def test_assign_frets_small_cases():
    assert S.assign_frets([35, 36], S.STD_TUNING, 17) == [(3, 2), (3, 3)]
    assert S.assign_frets([], S.STD_TUNING, 17) == []
    assert S.assign_frets([28, 33], S.STD_TUNING, 17) == [(4, 0), (3, 0)]


def test_assign_frets_fret_cost_penalty_starts_strictly_above_fret_7():
    assert S.assign_frets([49, 35], S.STD_TUNING, 17) == [(1, 6), (3, 2)]


def test_assign_frets_fret_cost_below_the_penalty_threshold_adds_nothing_extra():
    assert S.assign_frets([26, 57, 47, 41], S.STD_TUNING, 17) == [(4, 0), (1, 14), (1, 4), (2, 3)]


def test_assign_frets_worst_move_tracking_covers_every_layer_after_the_first():
    assert S.assign_frets([53, 45, 52, 58], S.STD_TUNING, 17) == [(2, 15), (3, 12), (2, 14), (1, 15)]


def test_assign_frets_worst_move_tracking_does_not_skip_the_second_note():
    assert S.assign_frets([46, 40, 60, 44, 52, 43], S.STD_TUNING, 12) == [(2, 8), (4, 12), (4, 32), (2, 6), (1, 9), (1, 0)]


def test_assign_frets_bottleneck_limit_adds_its_slack_rather_than_subtracting_it():
    assert S.assign_frets([48, 60, 52, 40, 47, 27], S.STD_TUNING, 17) == [(3, 15), (1, 17), (1, 9), (2, 2), (1, 4), (4, 0)]


def test_assign_frets_moves_at_exactly_the_bottleneck_limit_stay_admissible():
    assert S.assign_frets([44, 37, 45], S.STD_TUNING, 12) == [(1, 1), (3, 4), (1, 2)]


def test_assign_frets_does_not_shift_for_a_note_inside_the_hand_position():
    assert S.assign_frets([40, 42, 44], [43, 38, 33, 28], 17)[-1] == (1, 1)     # G string fret 1, not D string fret 6


def test_assign_frets_long_scale_hand_reaches_three_frets_low_on_the_neck():
    assert S._positions(4, 17, 0) == [1, 2, 3, 4]
    assert S._positions(4, 17, 7) == [2, 3, 4]
    assert S._positions(10, 17, 7) == [7, 8, 9, 10]
