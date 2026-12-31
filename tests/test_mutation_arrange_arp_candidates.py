"""Mutation tests of sjjrs.arrange: _arp_candidates, _pattern_strokes, boomchick_roles, alternate_bass."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from test_bass_boomchick import Song

E_SHAPE = (0, 2, 2, 1, 0, 0)                  # strings 0..5; roles: B 0, h 5, m 4
H = Fr(3, 2)                                  # the pulse of 6/8


def _cands(notes, i, region, ctx_over=None, ts=(6, 8), capo=0):
    song = NS(measure_at=lambda t: NS(ts=ts, key=0))
    part = NS(notes=notes, capo=capo, templates=[AR.Template('E', E_SHAPE, (0,) * 6)])
    n = len(notes)
    ctx = {'region': [region] * n, 'section_last': [False] * n, 'last_in_region': [False] * n,
           'vibrato': [False] * n, 'in_region': [5] * n, 'in_bar': [5] * n, 'last_treble': [False] * n}
    for k, v in (ctx_over or {}).items():
        ctx[k] = v
    return AR._arp_candidates(song, part, i, ctx)


def _note(string, fret=2, start=0):
    return AR.Note(Fr(start), Fr(start) + 1, 64 + fret if string == 5 else 40 + fret, string, fret)


def _kinds(out):
    return [k for k, _ in out]


def test_short_regions_and_open_plucks_have_no_ornament_but_a_region_of_one_pulse_does():
    n = _note(5)
    assert _cands([n], 0, (Fr(0), H, 0), {'in_region': [1]}) == [('hammer', 1)]          # exactly one pulse
    assert _cands([n], 0, (Fr(0), H - Fr(1, 10), 0), {'in_region': [1]}) == []
    open_ = _note(5, fret=0)                                  # an open string that is not a harmonic: none at all
    assert _cands([open_], 0, (Fr(0), Fr(6), 0), {'vibrato': [True], 'in_region': [1]}) == []


def test_treble_needs_a_treble_string_that_is_not_the_bass_string():
    mid = _note(2, fret=3)                                    # neither a treble string nor the bass string
    assert _cands([mid], 0, (Fr(0), Fr(3), 0), {'in_region': [1]}) == []
    assert _kinds(_cands([_note(4, fret=3)], 0, (Fr(0), Fr(3), 0), {'in_region': [1]})) == ['hammer']


def test_slide_needs_a_previous_pluck_on_another_string_and_a_fret_more_than_two_above_the_capo():
    region = (Fr(0), Fr(3), 0)
    a, b = _note(0, 2), _note(0, 2)
    n = _note(1, 3)
    assert _cands([a, b, n], 2, region) == [('slide', 1)]
    # the previous pluck (not the one before it) decides: it is on the same string
    other = _note(2, 2)
    assert _cands([other, _note(1, 2), n], 2, region) == []
    # fret 2 over the capo 0: the grace would be the open string, not allowed (fret - 2 > capo)
    assert _cands([a, _note(1, 2)], 1, region) == []


def test_vibrato_needs_two_pulses_of_chord_measured_as_end_minus_start():
    vib = {'vibrato': [True]}
    n = _note(2, 3)
    assert _cands([n], 0, (Fr(0), 2 * H, 0), vib) == [('vibrato', None)]                  # exactly 2 pulses
    assert _cands([n], 0, (Fr(0), H, 0), vib) == []                                       # 1 pulse: 3/2 < 3
    assert _cands([n], 0, (2 * H, 3 * H, 0), vib) == []                                   # a late short region
    assert _cands([n], 0, (Fr(0), Fr(2), 0), vib) == []                                   # 2 < 2 pulses (3)


def test_hammer_needs_the_first_pluck_of_its_region_or_of_its_bar_and_takes_the_nearest_tone():
    n = _note(5, 2)
    region = (Fr(0), H, 0)
    assert _cands([n], 0, region, {'in_region': [1], 'in_bar': [5]}) == [('hammer', 1)]
    assert _cands([n], 0, region, {'in_region': [3], 'in_bar': [1]}) == [('hammer', 1)]
    assert _cands([n], 0, region, {'in_region': [3], 'in_bar': [0]}) == [('hammer', 1)]
    assert _cands([n], 0, region, {'in_region': [3], 'in_bar': [2]}) == []


def test_pull_needs_two_pulses_the_last_treble_pluck_and_no_same_string_pluck_after_it():
    n = _note(5, 2)
    long = (Fr(0), 2 * H, 0)
    last = {'last_treble': [True] * 4, 'in_region': [5] * 4, 'in_bar': [5] * 4}
    nxt_other = [_note(5), n, _note(4), _note(5)]            # i = 1: the next pluck is on another string
    assert _cands(nxt_other, 1, long, last) == [('pull', 0)]                  # the open string wins
    assert _cands([_note(5), n, _note(5)], 1, long, last) == []               # the next pluck is on its string
    assert _cands([n, _note(5)], 0, long, last) == []                          # ... also when it is the last pluck
    assert _cands([n], 0, long, last) == [('pull', 0)]                        # no next pluck
    # shorter than two pulses (also when end + start would reach them): none
    assert _cands([n], 0, (Fr(0), H, 0), last) == []
    assert _cands([n], 0, (2 * H, 3 * H, 0), last) == []
    assert _cands([n], 0, (Fr(0), Fr(2), 0), last) == []                      # 2 > 4/3 but < 3
    assert _cands([n], 0, (Fr(0), 3 * H, 0), last) == [('pull', 0)]
    # not the last treble pluck of the region
    assert _cands([n], 0, long, {'last_treble': [False]}) == []


def test_hammer_prefers_the_nearest_tone_and_pull_the_open_string():
    n = _note(5, 2)
    both = _cands([n], 0, (Fr(0), 2 * H, 0), {'in_region': [1], 'last_treble': [True]})
    assert both == [('hammer', 1), ('pull', 0)]


def test_pattern_strokes_of_a_song_without_slashes_and_with_slashes():
    song = Song((4, 4), 2, [(0, 0, 0, '')])
    grid = AR.finger_grid(song)
    plain = NS()                                              # no `slashes` attribute at all
    got = AR._pattern_strokes(plain, grid, Fr(0), Fr(2))
    assert got == [(0, False, True), (Fr(1), False, False), (Fr(3, 2), True, False)]
    slashed = NS(slashes=[(Fr(1), Fr(3)), (Fr(4), Fr(5))])
    got = AR._pattern_strokes(slashed, grid, Fr(0), Fr(4))
    # the pattern's own strokes inside the slash [1, 3) give way to one strum per slash start; the stroke at the
    # slash end (3) is the pattern's again; a slash starting at the region end (4) belongs to the next region
    assert got == [(0, False, True), (1, False, False), (3, False, False), (Fr(7, 2), True, False)]


def test_pattern_strokes_skipped_strums_follow_the_pendulum():
    song = Song((4, 4), 1, [(0, 0, 0, '')])
    got = AR._pattern_strokes(NS(), AR.finger_grid(song), Fr(1, 2), Fr(5, 2))
    # starts on the skipped off-beat: up; beat 3 is a '-' of the pattern and is not struck
    assert [(t, up) for t, up, _ in got] == [(Fr(1, 2), True), (1, False), (Fr(3, 2), True)]


def test_boomchick_roles_alternate_root_and_fifth():
    assert AR.boomchick_roles(4, 2) == ['B', 'c', 'F', 'c']
    assert AR.boomchick_roles(2, 3) == ['B', 'c', 'c', 'F', 'c', 'c']
    assert AR.boomchick_roles(3, 2) == ['B', 'c', 'c']


def test_alternate_bass_below_the_bass_string_only_when_there_is_one():
    # A/E 002220: the bass is the lowest string; the fifth E is on the string above, not below the bass
    assert AR.alternate_bass((0, 0, 2, 2, 2, 0), 4) == (2, 2)


def test_alternate_bass_reach_is_counted_from_the_lowest_fretted_fret():
    shape = (-1, 3, 2, 0, 1, 0)                        # lowest fretted fret 1, the open strings do not count
    assert AR.alternate_bass(shape, (40 + 4) % 12) == (0, 4)                # 4 = lowest + ALT_BASS_REACH
    assert AR.alternate_bass(shape, (40 + 1) % 12) == (0, 1)                # the lowest fretted fret itself
    assert AR.alternate_bass(shape, (40 + 5) % 12) is None                  # one beyond the reach
    assert AR.alternate_bass(shape, 40 % 12) == (0, 0)                      # open string


def test_alternate_bass_of_a_shape_without_fretted_frets_uses_the_reach_from_the_open_string():
    shape = (-1, 0, 0, 0, -1, -1)
    assert AR.alternate_bass(shape, (40 + 2) % 12) == (0, 2)
    assert AR.alternate_bass(shape, (40 + 3) % 12) == (0, 3)
    assert AR.alternate_bass(shape, (40 + 4) % 12) is None
