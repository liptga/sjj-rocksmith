from fractions import Fraction as Fr

import score2bass as S


def test_bass_voice_keeps_the_lowest_sounding_line():
    notes = [(Fr(0), Fr(4), 40), (Fr(1), Fr(2), 55), (Fr(2), Fr(3), 38), (Fr(2), Fr(4), 60)]
    ev = S.bass_voice(notes)
    # the held 40 is the bass until 38 starts; 55 and 60 never are the lowest note
    assert [(float(s), float(e), m) for s, e, m in ev] == [(0, 2, 40), (2, 3, 38)]


def test_assign_frets_prefers_open_strings_and_low_positions():
    path = S.assign_frets([28, 33, 38, 43, 45], S.STD_TUNING, 17)
    assert path[:4] == [(4, 0), (3, 0), (2, 0), (1, 0)]                  # the open strings
    assert path[4][1] <= 2                                               # A2 next to G2: second fret on the G string
    for p, (s, f) in zip([28, 33, 38, 43, 45], path):
        assert S.STD_TUNING[s - 1] + f == p
    assert S.assign_frets([], S.STD_TUNING, 17) == []


def test_assign_frets_out_of_range_note_falls_back_to_the_lowest_string():
    (s, f), = S.assign_frets([10], S.STD_TUNING, 17)
    assert s == 4
    assert f == 0
    (s, f), = S.assign_frets([100], S.STD_TUNING, 17)
    assert s == 4
    assert f == 72


def test_assign_frets_minimises_hand_movement():
    pitches = [40, 42, 43, 42, 40]                                       # E2 F#2 G2 F#2 E2
    path = S.assign_frets(pitches, S.STD_TUNING, 17)
    assert len({s for s, _ in path[1:4]}) <= 2
    assert max(f for _, f in path) <= 7


GUITAR_TUNING = [64, 59, 55, 50, 45, 40]       # open string pitches, string 1 = high E
BASS_TUNING = [43, 38, 33, 28]


def test_slurred_b_to_a_on_guitar_is_a_pull_off_not_an_open_string_start():
    flagged = S.assign_frets([59, 57], GUITAR_TUNING, 19, [0, 1])
    assert flagged == [(3, 4), (3, 2)]
    assert S.is_hopo_pair(*flagged)
    assert S.assign_frets([59, 57], GUITAR_TUNING, 19) == [(2, 0), (3, 2)]    # unflagged: the open B string


def test_slurred_b_to_a_on_bass_is_a_pull_off():
    flagged = S.assign_frets([47, 45], BASS_TUNING, 19, [0, 1])
    assert flagged == [(1, 4), (1, 2)]
    assert S.is_hopo_pair(*flagged)
    assert S.assign_frets([47, 45], BASS_TUNING, 19) == [(1, 4), (1, 2)]


def test_slide_reward_keeps_a_flagged_pair_on_one_string_and_moves_no_other_note():
    pitches = [55, 59, 55]
    plain = S.assign_frets(pitches, GUITAR_TUNING, 22)
    flagged = S.assign_frets(pitches, GUITAR_TUNING, 22, slides=[False, True, False])
    assert plain[1][0] != plain[0][0]                                    # the plain search changes the string
    assert S.is_slide_target_pair(flagged[0], flagged[1])                # the reward keeps the pair on one string
    # a pair that cannot be kept on one string (descending) is left to the plain search, nothing else moves
    down = [64, 60, 62]
    assert S.assign_frets(down, GUITAR_TUNING, 22, slides=[False, True, False]) == S.assign_frets(down, GUITAR_TUNING, 22)
    assert S.is_slide_target_pair((1, 3), (1, 4))
    assert not S.is_slide_target_pair((1, 3), (1, 11))
    assert not S.is_slide_target_pair((1, 3), (2, 5))
    assert not S.is_slide_target_pair((1, 5), (1, 3))
