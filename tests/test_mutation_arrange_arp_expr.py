"""Mutation tests of sjjrs.arrange: _thin_cells, _put, _arp_tenth, _arp_pitches, _arp_steps, arp_expr_candidates,
arp_expr_score and _arp_pick (exact results, boundaries, untaken branches)."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from test_bass_boomchick import Song


def _cell_events(times_roles):
    return {t: AR._slap_note(t, 36, (0, 8), role) for t, role in times_roles}


def test_thin_cells_drops_dead_then_octave_notes_latest_first_and_keeps_ornaments_and_other_roles():
    song = Song((4, 4), 1, [(0, 0, 0, '')])
    f = Fr(1, 32)
    small = [(Fr(0), 'root'), (f, 'dead')]                                   # the first cell has no excess
    cell = [(1 + k * f, r) for k, r in enumerate(['root', 'dead', 'octave', 'dead', 'octave', 'root'])]
    ev = _cell_events(small + cell)
    keep = {1 + 4 * f}
    AR._thin_cells(song, ev, keep)
    # dead notes first (latest first: k=3, k=1), then the octave k=2 (k=4 is an ornament), until three are left
    assert sorted(ev) == [Fr(0), f, 1, 1 + 4 * f, 1 + 5 * f]
    assert [ev[t][1] for t in sorted(ev)] == ['root', 'dead', 'root', 'octave', 'root']


def test_thin_cells_stops_at_three_notes_and_a_kept_dead_note_stays():
    song = Song((4, 4), 1, [(0, 0, 0, '')])
    f = Fr(1, 32)
    ev = _cell_events([(k * f, r) for k, r in enumerate(['root', 'dead', 'dead', 'octave', 'dead'])])
    AR._thin_cells(song, ev, {4 * f})
    # the latest dead note is an ornament: dead k=2 goes (4 notes left), then dead k=1 (3 left): no octave is dropped
    assert [(t / f, ev[t][1]) for t in sorted(ev)] == [(0, 'root'), (3, 'octave'), (4, 'dead')]


def test_put_stores_the_role_with_the_note():
    ev = {}
    AR._put(ev, [(Fr(1), 40, (0, 12), 'third', {'slap': True}), (Fr(2), 41, (0, 13), 'dead', {'mute': True})])
    assert [(t, ev[t][1], ev[t][0].midi) for t in sorted(ev)] == [(1, 'third', 40), (2, 'dead', 41)]
    assert ev[Fr(1)][0].slap
    assert ev[Fr(2)][0].mute


def test_arp_tenth_prefers_the_minor_third_of_a_minor_chord_and_the_major_third_otherwise():
    both = frozenset({0, 3, 4, 7})
    assert AR._arp_tenth(NS(root=0, bass=0, tones=both, minor=True), 36, 43) == 36 + 12 + 3
    assert AR._arp_tenth(NS(root=0, bass=0, tones=both, minor=False), 36, 43) == 36 + 12 + 4
    # a minor chord with only a major third in its tones, a major chord with only a minor third
    assert AR._arp_tenth(NS(root=0, bass=0, tones=frozenset({0, 4, 7}), minor=True), 36, 43) == 36 + 12 + 4
    assert AR._arp_tenth(NS(root=0, bass=0, tones=frozenset({0, 3, 7}), minor=False), 36, 43) == 36 + 12 + 3


def test_arp_tenth_of_a_slash_chord_wraps_the_interval_over_the_bass_by_twelve():
    # root C, bass G: the minor third is 3 - 7 = -4 semitones from the bass, 8 above it
    assert AR._arp_tenth(NS(root=0, bass=7, tones=frozenset({0, 3, 7}), minor=True), 43, 50) == 43 + 12 + 8
    assert AR._arp_tenth(NS(root=11, bass=0, tones=frozenset({11, 3, 6}), minor=False), 36, 43) == 36 + 12 + 3


def test_arp_pitches_of_a_chord_without_a_tenth_uses_the_fifth_an_octave_up():
    sp = NS(root=0, bass=0, tones=frozenset({0, 7}), minor=False)
    assert AR._arp_pitches(sp) == {'R': 36, '5': 43, '8': 48, '10': 55}


def _six_eight():
    return Song((6, 8), 2, [(0, 0, 0, '')])


def test_arp_steps_skips_a_grid_point_closer_than_half_a_step_to_the_regions_start_and_a_quarter_to_its_end():
    song = _six_eight()                                   # a compound step is an eighth: 1/2
    half = Fr(1, 2)
    # t = s + step / 2 exactly: skipped; just beyond it: played
    assert [t for t, *_ in AR._arp_steps(song, [(half, 2, 1, 3)], Fr(1, 4), 3)] == [Fr(1, 4)]
    assert [t for t, *_ in AR._arp_steps(song, [(half, 2, 1, 3)], Fr(1, 5), 3)] == [Fr(1, 5), half]
    # t = e - step / 4 exactly: skipped; e - step / 5 < t would be played
    assert [t for t, *_ in AR._arp_steps(song, [(half, 2, 1, 3)], 0, Fr(5, 8))] == [0]
    assert [t for t, *_ in AR._arp_steps(song, [(half, 2, 1, 3)], 0, Fr(11, 16))] == [0, half]


def test_arp_steps_restarts_the_pattern_at_the_bars_first_pluck_and_skips_odd_plucks_of_two_per_pulse():
    song = Song((4, 4), 2, [(0, 0, 0, '')])
    grid = [(Fr(k, 2), 4, k, 2) for k in range(8)] + [(Fr(4) + Fr(k, 2), 4, k, 2) for k in range(8)]
    out = AR._arp_steps(song, grid, Fr(1), Fr(7))
    assert [(t, r) for t, r, _ in out] == [(1, 'R'), (2, '5'), (3, '8'), (4, 'R'), (5, '5'), (6, '8')]


def _hops(song, steps, length=Fr(1)):
    """Events a chain of notes of `length` whose pitches differ by `steps` (starting at 40)."""
    ev, m, t = [], 40, Fr(0)
    for k, step in enumerate([0] + list(steps)):
        m += step
        ev.append((t, t + length, m, 'R', 0))
        t += length
    return ev


def test_candidates_hopo_covers_one_to_four_semitones_up_and_down_and_nothing_else():
    song = Song((4, 4), 4, [(0, 0, 0, '')])
    for step in (1, 2, 3, 4, -1, -2, -3, -4):
        got = AR.arp_expr_candidates(song, _hops(song, [step]))
        assert (1, 'hopo') in got, step
    for step in (0, 5, -5, 8):
        assert (1, 'hopo') not in AR.arp_expr_candidates(song, _hops(song, [step])), step


def test_candidates_slide_covers_three_to_seven_semitones_up_into_a_beat_note():
    song = Song((4, 4), 4, [(0, 0, 0, '')])
    assert AR.arp_expr_candidates(song, _hops(song, [3])) == [(1, 'hopo'), (1, 'slide')]
    assert AR.arp_expr_candidates(song, _hops(song, [7])) == [(1, 'slide')]
    assert AR.arp_expr_candidates(song, _hops(song, [2])) == [(1, 'hopo')]
    assert AR.arp_expr_candidates(song, _hops(song, [8])) == []
    assert AR.arp_expr_candidates(song, _hops(song, [-4])) == [(1, 'hopo')]


def test_candidates_a_pair_is_never_taken_across_the_ends_of_the_list():
    song = Song((4, 4), 4, [(0, 0, 0, '')])
    # the last note ends where the first starts: only a wrap-around pair, not a candidate
    ev = [(Fr(2), Fr(3), 44, 'R', 0), (Fr(1), Fr(2), 40, 'R', 0)]
    assert AR.arp_expr_candidates(song, ev) == []


def test_candidates_a_note_outside_every_chord_region_is_a_region_of_its_own():
    song = Song((4, 4), 2, [(0, 0, 0, ''), (2, 7, 7, '')])         # regions [0, 2), [2, 8)
    # a long first note starting before the first chord and ending in the second region: not the same region
    assert AR.arp_expr_candidates(song, [(Fr(-1), Fr(2), 40, 'R', 0), (Fr(2), Fr(3), 44, 'R', 0)]) == []
    # two notes both outside the regions are in the same (no) region
    outside = [(Fr(20), Fr(21), 40, 'R', 0), (Fr(21), Fr(22), 42, 'R', 0)]
    assert AR.arp_expr_candidates(song, outside) == [(1, 'hopo')]


def test_candidates_use_the_regions_of_the_full_chord_timeline_not_the_merged_triads():
    # C then C7: the same triad, which the simple timeline merges into one region; the full one keeps two
    song = Song((4, 4), 1, [(0, 0, 0, ''), (2, 0, 0, '7')])
    ev = [(Fr(1), Fr(2), 40, 'R', 0), (Fr(2), Fr(3), 42, 'R', 0)]
    assert AR.arp_expr_candidates(song, ev) == []


def test_score_adds_the_kind_the_downbeat_a_long_target_and_a_short_source():
    song = Song((4, 4), 2, [(0, 0, 0, '')])
    # i = 2: the source (1, 3) is long and the target (3, 4) is short, on beat 4: only the kind
    ev = [(Fr(0), Fr(1), 40, 'R', 0), (Fr(1), Fr(3), 44, 'R', 0), (Fr(3), Fr(4), 48, 'R', 0)]
    assert AR.arp_expr_score(song, ev, 2, 'hopo') == 3.0
    assert AR.arp_expr_score(song, ev, 2, 'slide') == 2.5
    # a one-pulse source and a two-pulse target (exactly 2 * pulse) not on the downbeat
    ev2 = [(Fr(0), Fr(1), 40, 'R', 0), (Fr(1), Fr(3), 44, 'R', 0)]
    assert AR.arp_expr_score(song, ev2, 1, 'hopo') == 3.0 + 1.0 + 0.5
    # on the bar's first beat
    ev3 = [(Fr(3), Fr(4), 40, 'R', 0), (Fr(4), Fr(5), 44, 'R', 1)]
    assert AR.arp_expr_score(song, ev3, 1, 'slide') == 2.5 + 1.0 + 0.5


def test_score_counts_the_pulse_of_the_meter_for_a_long_target():
    song = Song((6, 8), 2, [(0, 0, 0, '')])                         # a pulse is 3/2
    h = Fr(3, 2)
    short_target = [(Fr(0), h, 40, 'R', 0), (h, h + 2, 44, 'R', 0)]          # 2 < 2 * pulse = 3
    assert AR.arp_expr_score(song, short_target, 1, 'slide') == 2.5 + 0.5
    long_target = [(Fr(0), h, 40, 'R', 0), (h, h + 3, 44, 'R', 0)]           # exactly 2 pulses
    assert AR.arp_expr_score(song, long_target, 1, 'slide') == 2.5 + 1.0 + 0.5
    over = [(Fr(0), h, 40, 'R', 0), (h, h + 5, 44, 'R', 0)]
    assert AR.arp_expr_score(song, over, 1, 'slide') == 2.5 + 1.0 + 0.5


def test_pick_breaks_a_score_tie_by_the_earlier_index_not_by_the_kind():
    song = Song((4, 4), 2, [(0, 0, 0, '')])
    # i = 1 slide: short source 2.5 + 0.5; i = 3 hopo: long source, 3.0; bars 0 and 1 are closer than the gap
    ev = [(Fr(0), Fr(1), 40, 'R', 0), (Fr(1), Fr(2), 44, 'R', 0), (Fr(2), Fr(3), 44, 'R', 0),
          (Fr(3), Fr(5), 44, 'R', 1), (Fr(5), Fr(6), 46, 'R', 1)]
    cands = [(4, 'hopo'), (1, 'slide')]
    s1, s4 = AR.arp_expr_score(song, ev, 1, 'slide'), AR.arp_expr_score(song, ev, 4, 'hopo')
    assert s1 == s4 == 3.0
    assert AR._arp_pick(song, ev, cands, set()) == {1: 'slide'}
