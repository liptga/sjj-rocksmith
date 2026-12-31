"""Mutation-step 210: onset_at_x, m21_duration, hidden_rests and set_beams of tools/sjj_extract.py on hand-made
events (no PDF)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest
from music21 import note, stream

import sjj_extract as X


# ------------------------------------------------------------------ onset_at_x

def col(x, onset):
    return SimpleNamespace(x=x, onset=onset)


def meas(*cols):
    return SimpleNamespace(events=list(cols))


def test_onset_at_x_no_events_is_zero():
    assert X.onset_at_x(meas(), 50, 4) == Fr(0)
    assert X.onset_at_x(meas(col(10, None)), 50, 4) == Fr(0)       # events without onset do not count


def test_onset_at_x_nearest_column_within_six_points():
    m = meas(col(10, Fr(0)), col(30, Fr(1)))        # column centres 12 and 32 (hw = 4)
    assert X.onset_at_x(m, 12.5, 4) == Fr(0)
    assert X.onset_at_x(m, 17.99, 4) == Fr(0)       # 5.99 away: still "on" the column
    assert X.onset_at_x(m, 18, 4) == Fr(1, 2)       # exactly 6 away: interpolated (0.3 -> 0.6 -> 1/2)
    assert X.onset_at_x(m, 26.5, 4) == Fr(1)        # 5.5 from the second column
    assert X.onset_at_x(m, 32, 4) == Fr(1)


def test_onset_at_x_half_width_shifts_the_centre():
    m = meas(col(10, Fr(0)), col(70, Fr(2)))
    assert X.onset_at_x(m, 25, 4) == Fr(1, 2)       # centre 12: 13 away -> interpolated 2*15/60
    assert X.onset_at_x(m, 25, 20) == Fr(0)         # centre 20: 5 away -> the first column
    assert X.onset_at_x(m, 75, 20) == Fr(2)         # centre 80: 5 away -> the second column
    assert X.onset_at_x(m, 75, 4) == Fr(2)          # centre 72: 3 away


def test_onset_at_x_interpolates_and_snaps_to_eighths():
    m = meas(col(10, Fr(0)), col(70, Fr(2)), col(130, Fr(4)))     # centres 12, 72, 132
    assert X.onset_at_x(m, 30, 4) == Fr(1, 2)       # 2 * 18/60 = 0.6 -> 1/2
    assert X.onset_at_x(m, 42, 4) == Fr(1)          # exactly 1
    assert X.onset_at_x(m, 45, 4) == Fr(1)          # 1.1 -> 1
    assert X.onset_at_x(m, 100, 4) == Fr(3)         # between the 2nd and 3rd column: 2 + 2*28/60 = 2.93 -> 3
    assert X.onset_at_x(m, 56, 4) == Fr(3, 2)       # 2 * 44/60 = 1.47 -> 1.5


def test_onset_at_x_outside_the_columns_takes_the_nearest():
    m = meas(col(10, Fr(0)), col(70, Fr(2)))
    assert X.onset_at_x(m, 200, 4) == Fr(2)
    assert X.onset_at_x(m, -50, 4) == Fr(0)


def test_onset_at_x_non_increasing_onsets_keep_the_left_one():
    m = meas(col(10, Fr(1)), col(70, Fr(1)))
    assert X.onset_at_x(m, 40, 4) == Fr(1)
    m = meas(col(10, Fr(2)), col(70, Fr(1)))
    assert X.onset_at_x(m, 40, 4) == Fr(2)


# ------------------------------------------------------------------ m21_duration

def dev(base, dots=0, tuplet=None, whole=False):
    return SimpleNamespace(base=Fr(base), dots=dots, tuplet=tuplet, whole_measure=whole)


def test_m21_duration_whole_measure_is_unlinked_with_exact_length():
    d = X.m21_duration(dev(3, whole=True))
    assert d.quarterLength == 3.0
    assert d.linked is False
    assert d.type == 'whole'


@pytest.mark.parametrize('base,typ', [(Fr(4), 'whole'), (Fr(2), 'half'), (Fr(1), 'quarter'), (Fr(1, 2), 'eighth'),
                                      (Fr(1, 4), '16th'), (Fr(1, 8), '32nd'), (Fr(1, 16), 'quarter')])
def test_m21_duration_types(base, typ):
    d = X.m21_duration(dev(base))
    assert d.type == typ
    assert d.dots == 0
    assert not d.tuplets


def test_m21_duration_dots():
    d = X.m21_duration(dev(Fr(1, 2), dots=1))
    assert d.dots == 1
    assert d.quarterLength == 0.75
    d = X.m21_duration(dev(2, dots=2))
    assert d.dots == 2
    assert d.quarterLength == 3.5


def test_m21_duration_tuplet():
    d = X.m21_duration(dev(Fr(1, 2), tuplet=(3, 2)))
    (tp,) = d.tuplets
    assert (tp.numberNotesActual, tp.numberNotesNormal) == (3, 2)
    assert tp.durationNormal.type == 'eighth'
    assert float(d.quarterLength) == pytest.approx(1 / 3)
    d = X.m21_duration(dev(Fr(1, 16), tuplet=(5, 4)))        # an unknown base falls back to a quarter
    assert d.tuplets[0].durationNormal.type == 'quarter'


# ------------------------------------------------------------------ hidden_rests

def rests_of(start, length):
    vc = stream.Voice()
    X.hidden_rests(vc, Fr(start), Fr(length))
    out = []
    for r in vc.notesAndRests:
        assert r.style.hideObjectOnPrint is True
        out.append((float(r.offset), float(r.quarterLength)))
    return out


@pytest.mark.parametrize('length', [4, 3, 2, Fr(3, 2), 1, Fr(3, 4), Fr(1, 2), Fr(3, 8), Fr(1, 4), Fr(1, 8), Fr(1, 16)])
def test_hidden_rests_single_piece_for_every_fill_value(length):
    assert rests_of(0, length) == [(0.0, float(length))]


@pytest.mark.parametrize('length,pieces', [
    (5, [4, 1]), (Fr(7, 2), [3, Fr(1, 2)]), (Fr(11, 4), [2, Fr(3, 4)]), (Fr(15, 8), [Fr(3, 2), Fr(3, 8)]),
    (Fr(3, 16), [Fr(1, 8), Fr(1, 16)]), (Fr(5, 2), [2, Fr(1, 2)]),
])
def test_hidden_rests_greedy_pieces(length, pieces):
    got = rests_of(0, length)
    assert [q for _, q in got] == [float(p) for p in pieces]
    t = 0.0
    for off, q in got:
        assert off == pytest.approx(t)
        t += q


@pytest.mark.parametrize('length,pieces', [
    (Fr(4, 3), [Fr(4, 3)]), (Fr(2, 3), [Fr(2, 3)]), (Fr(1, 3), [Fr(1, 3)]), (Fr(1, 6), [Fr(1, 6)]),
    (Fr(1, 12), [Fr(1, 12)]), (Fr(5, 6), [Fr(2, 3), Fr(1, 6)]), (Fr(1, 24), [Fr(1, 24)]),
    (Fr(2), [2]), (Fr(5, 3), [Fr(4, 3), Fr(1, 3)]),
])
def test_hidden_rests_triplet_values(length, pieces):
    got = rests_of(0, length)
    assert [q for _, q in got] == pytest.approx([float(p) for p in pieces])
    t = 0.0
    for off, q in got:
        assert off == pytest.approx(t)
        t += q


def test_hidden_rests_start_offset_and_empty():
    assert rests_of(Fr(3, 2), 2) == [(1.5, 2.0)]
    assert rests_of(Fr(1, 3), Fr(1, 3)) == [(pytest.approx(1 / 3), pytest.approx(1 / 3))]
    assert rests_of(1, 0) == []
    assert rests_of(1, Fr(-1)) == []


# ------------------------------------------------------------------ set_beams

def bev(key, base=Fr(1, 2), rest=False):
    return SimpleNamespace(beam_key=key, is_rest=rest, base=Fr(base), m21=note.Note('C4'))


def beams(e):
    return [(b.number, b.type, b.direction) for b in e.m21.beams.beamsList]


def test_set_beams_eighth_group():
    evs = [bev('a'), bev('a'), bev('a')]
    X.set_beams(evs)
    assert [beams(e) for e in evs] == [[(1, 'start', None)], [(1, 'continue', None)], [(1, 'stop', None)]]


def test_set_beams_sixteenth_levels():
    evs = [bev('a', Fr(1, 4)) for _ in range(4)]
    X.set_beams(evs)
    assert [beams(e) for e in evs] == [
        [(1, 'start', None), (2, 'start', None)],
        [(1, 'continue', None), (2, 'continue', None)],
        [(1, 'continue', None), (2, 'continue', None)],
        [(1, 'stop', None), (2, 'stop', None)]]


def test_set_beams_mixed_eighth_and_sixteenths():
    evs = [bev('a', Fr(1, 2)), bev('a', Fr(1, 4)), bev('a', Fr(1, 4))]
    X.set_beams(evs)
    assert beams(evs[0]) == [(1, 'start', None)]
    assert beams(evs[1]) == [(1, 'continue', None), (2, 'start', None)]
    assert beams(evs[2]) == [(1, 'stop', None), (2, 'stop', None)]


def test_set_beams_lone_sixteenth_gets_a_partial_beam():
    evs = [bev('a', Fr(1, 4)), bev('a', Fr(1, 2)), bev('a', Fr(1, 4)), bev('a', Fr(1, 2))]
    X.set_beams(evs)
    assert beams(evs[0]) == [(1, 'start', None), (2, 'partial', 'right')]
    assert beams(evs[1]) == [(1, 'continue', None)]
    assert beams(evs[2]) == [(1, 'continue', None), (2, 'partial', 'left')]
    assert beams(evs[3]) == [(1, 'stop', None)]


def test_set_beams_group_boundaries():
    # key change, a rest, a quarter, a missing key all end a group; a group of one gets no beam
    a1, a2, r, a3, a4, b1, b2, q, n1, n2, c1 = (bev('a'), bev('a'), bev('a', rest=True), bev('a'), bev('a'),
                                                bev('b'), bev('b'), bev('b', 1), bev(None), bev(None), bev('c'))
    X.set_beams([a1, a2, r, a3, a4, b1, b2, q, n1, n2, c1])
    assert beams(a1) == [(1, 'start', None)]
    assert beams(a2) == [(1, 'stop', None)]
    assert beams(a3) == [(1, 'start', None)]
    assert beams(a4) == [(1, 'stop', None)]
    assert beams(b1) == [(1, 'start', None)]
    assert beams(b2) == [(1, 'stop', None)]
    for e in (r, q, n1, n2, c1):
        assert not e.m21.beams.beamsList


def test_set_beams_adjacent_groups_with_different_keys():
    x1, x2, y1, y2 = bev('x'), bev('x'), bev('y'), bev('y')
    X.set_beams([x1, x2, y1, y2])
    assert [beams(e)[0][1] for e in (x1, x2, y1, y2)] == ['start', 'stop', 'start', 'stop']
    s, t1, t2 = bev('s'), bev('t'), bev('t')           # a lone note before a group does not join it
    X.set_beams([s, t1, t2])
    assert not s.m21.beams.beamsList
    assert [beams(e)[0][1] for e in (t1, t2)] == ['start', 'stop']


# ------------------------------------------------------------------ second round

def test_onset_at_x_rounds_the_column_x_to_one_decimal():
    m = meas(col(10.06, Fr(0)), col(30, Fr(1)))      # column x 10.1: centre 12.1, 5.95 from 18.05
    assert X.onset_at_x(m, 18.05, 4) == Fr(0)
    m = meas(col(10.04, Fr(0)), col(30, Fr(1)))      # column x 10.0: centre 12.0, exactly 6 from 18
    assert X.onset_at_x(m, 18.0, 4) == Fr(1, 2)


def test_onset_at_x_centre_is_x_plus_half_width():
    m = meas(col(10, Fr(0)), col(70, Fr(2)))
    assert X.onset_at_x(m, 17, 4) == Fr(0)                       # centre 12, 5 away
    m = meas(col(10, Fr(0)), col(50, Fr(2)))
    assert X.onset_at_x(m, 21.5, 12) == Fr(0)                    # centre 16, 5.5 away


def test_onset_at_x_wide_heads_classify_and_interpolate_from_the_centres():
    m = meas(col(0, Fr(0)), col(60, Fr(2)))                      # hw = 20: centres 10 and 70
    assert X.onset_at_x(m, 17, 20) == Fr(0)                      # (17-10)/15 = 0.47 -> 0
    assert X.onset_at_x(m, 22, 20) == Fr(1, 2)                   # 0.8 -> 1/2
    assert X.onset_at_x(m, 55, 20) == Fr(3, 2)                   # exactly 3 eighths
    assert X.onset_at_x(m, 62, 20) == Fr(3, 2)                   # 3.47 -> 3 eighths


def test_onset_at_x_equal_onsets_keep_a_triplet_value():
    m = meas(col(10, Fr(1, 3)), col(70, Fr(1, 3)))
    assert X.onset_at_x(m, 40, 4) == Fr(1, 3)


def test_m21_duration_tuplet_ratio_is_kept():
    d = X.m21_duration(dev(Fr(1, 16), tuplet=(5, 4)))
    assert (d.tuplets[0].numberNotesActual, d.tuplets[0].numberNotesNormal) == (5, 4)


def test_hidden_rests_small_triplet_remainders_and_running_offsets():
    got = rests_of(0, Fr(7, 48))
    assert [q for _, q in got] == pytest.approx([1 / 12, 1 / 16])
    got = rests_of(0, Fr(15, 2))
    assert got == [(0.0, 4.0), (4.0, 3.0), (7.0, 0.5)]


def test_set_beams_lone_beamable_note_before_a_rest_gets_no_beam():
    lone, rest, a, b = bev('a'), bev('a', rest=True), bev('b'), bev('b')
    X.set_beams([lone, rest, a, b])
    assert not lone.m21.beams.beamsList
    assert beams(a) == [(1, 'start', None)]
    assert beams(b) == [(1, 'stop', None)]


def test_onset_at_x_very_wide_heads_take_the_exact_half_width_for_the_sides():
    m = meas(col(-40, Fr(0)), col(0, Fr(1)), col(40, Fr(4)))        # hw = 60: centres -10, 30, 70
    assert X.onset_at_x(m, 22, 60) == Fr(1)                          # between the 1st and 2nd: 0.8 -> 1


def test_onset_at_x_nearest_column_uses_the_half_width_too():
    m = meas(col(0, Fr(0)), col(18, Fr(4)))                          # hw = 60: centres 30 and 48
    assert X.onset_at_x(m, 34, 60) == Fr(0)


def test_onset_at_x_interpolates_from_the_column_left_of_x():
    m = meas(col(-40, Fr(0)), col(0, Fr(3)), col(40, Fr(4)))        # hw = 60: centres -10, 30, 70
    assert X.onset_at_x(m, 22, 60) == Fr(5, 2)                       # 3 * 32/40 = 2.4 -> 5 eighths
