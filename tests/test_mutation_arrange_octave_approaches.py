"""Mutation-killing tests of arrange._octave_approaches, _octave_ghosts and _slide_targets."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import pytest

from sjjrs import arrange as AR


def _song(bars=40):
    return NS(measures=[NS(start=4 * i, end=4 * i + 4) for i in range(bars)])


def _approaches(regions, ev, fill_targets=(), busy=()):
    """regions: [(start, bass)]; every region lasts 3 (its end differs from the next start)."""
    tl = [(s, s + 3, NS(bass=b), 'x') for s, b in regions]
    return AR._octave_approaches(_song(), ev, tl, set(busy), set(fill_targets))


def _pair(s, prev_midi=40, midi=50):
    """The note ending at the region start s and the one starting there."""
    return [(s - 1, s, prev_midi), (s, s + 1, midi)]


def test_approach_value_and_first_event_index():
    ev = [(0, 3, 20)] + _pair(4)[0:1] + [(4, 5, 50), (6, 7, 60)]
    # j = 1: the approach is a half step below the next note (50 > the old root), ev[j - 1] has another pitch
    assert _approaches([(0, 0), (4, 1)], ev) == {1: 49}


def test_approach_event_zero_and_below():
    # j == 0 is allowed; the note before it starts after the previous region start
    assert _approaches([(-1, 0), (4, 1)], [(3, 4, 40), (4, 5, 20)]) == {0: 21}     # a lower next note: a half step above


def test_approach_second_to_last_event_ok_last_event_not():
    ev = [(2, 3, 30), (3, 4, 40), (4, 5, 50)]
    assert _approaches([(0, 0), (4, 1)], ev) == {1: 49}
    assert _approaches([(0, 0), (4, 1)], ev[:2]) == {}          # j + 1 is past the end


@pytest.mark.parametrize('ev, regions', [
    ([(4, 5, 50), (5, 6, 51)], [(0, 0), (4, 1)]),               # no event before the region: j < 0
    ([(3, 3.5, 40), (4, 5, 50)], [(0, 0), (4, 1)]),             # the event ends before the region start
    ([(0, 4, 40), (4, 5, 50)], [(0, 0), (4, 1)]),               # it starts exactly at the previous region start
    ([(0, 4, 40), (4, 5, 50)], [(2, 0), (4, 1)]),               # it starts before the previous region start
    ([(3, 4, 40), (4.5, 5, 50)], [(0, 0), (4, 1)]),             # the next event starts later than the region
])
def test_approach_every_bad_event_is_skipped(ev, regions):
    assert _approaches(regions, ev) == {}


def test_approach_same_bass_and_bad_event_do_not_stop_the_scan():
    ev = _pair(8) + _pair(12)
    # region 1 keeps the bass, region 2 has no event ending at 6 (a bad event), region 3 is fine
    out = _approaches([(0, 0), (4, 0), (6, 1), (12, 2)], ev)
    assert list(out) == [2]
    assert out[2] == AR.chromatic_approach(AR._walk_pitch(1), 50)
    # the first change (r = 1) is looked at too
    assert list(_approaches([(0, 0), (8, 1)], ev)) == [0]


def test_approach_uses_the_region_start_not_its_end():
    # the region of the first change ends at 7 (start + 3), which is the end of a note: only its start counts
    ev = [(6, 7, 40), (7, 8, 50), (3, 4, 41), (4, 5, 51)]
    ev.sort()
    assert _approaches([(0, 0), (4, 1)], ev) == {0: 50}


def test_approach_change_gap_counts_every_change():
    ev = _pair(4) + _pair(12) + _pair(20)
    # changes 1, 2, 3 at bars 0, 2, 4: the second is too soon after the first (one change), the third is fine
    out = _approaches([(0, 0), (4, 1), (12, 2), (20, 3)], ev)
    assert list(out) == [0, 4]


def test_approach_bar_gap_blocks_consecutive_bars():
    ev = _pair(4) + _pair(8) + _pair(12)
    # changes at 4 (bar 0), 6 (no event: change 2), 8 (bar 1: change gap 2 ok, bar gap 1 too small), 12 (bar 2)
    out = _approaches([(0, 0), (4, 1), (6, 2), (8, 3), (12, 4)], ev)
    assert list(out) == [0, 4]


def test_approach_bar_is_that_of_the_note_start():
    # the notes end at 6 and 12: both start in the bar before the one in which they end only for the second
    ev = [(5.5, 6, 40), (6, 7, 50), (11.5, 12, 41), (12, 13, 51)]
    out = _approaches([(0, 0), (6, 1), (9, 2), (12, 3)], ev)
    assert list(out) == [0]


def test_approach_fill_target_counts_as_one_and_busy_blocks():
    ev = _pair(4) + _pair(8) + _pair(16) + _pair(24)
    regions = [(0, 0), (4, 1), (8, 2), (16, 3), (24, 4)]
    # the fill at 4 sets the gap: no approach there, none at 8 (one change later), one at 16
    assert list(_approaches(regions, ev, fill_targets={4})) == [4]
    # an event in busy never gets an approach, the next change is not held back by it
    assert list(_approaches(regions, ev, busy={0})) == [2, 6]
    assert list(_approaches(regions, ev, busy={0, 2})) == [4]


def _ghost_song():
    def measure_at(t):
        start = 4 * (t // 4)
        return NS(ts=(4, 4), vidx=1, length=4, start=start, end=start + 4)
    return NS(measures=_song().measures, measure_at=measure_at, beat_seconds=None)


def test_octave_ghosts_second_half_of_every_second_bar():
    h = Fr(1, 2)
    ev = [(Fr(13, 2), Fr(7), 40, 'octave'),          # 0: never looked at
          (Fr(7), Fr(15, 2), 40, 'octave'),          # 1: bar 1, second half
          (Fr(6), Fr(13, 2), 40, 'octave'),          # 2: exactly the middle of the bar
          (Fr(11, 2), Fr(6), 40, 'octave'),          # 3: first half
          (Fr(2), Fr(5, 2), 40, 'octave'),           # 4: bar 0
          (Fr(7), Fr(8), 40, 'octave'),              # 5: a whole beat
          (Fr(7), Fr(7) + h, 40, 'root')]            # 6: not an octave
    assert AR._octave_ghosts(_ghost_song(), ev, set()) == [1, 2]
    assert AR._octave_ghosts(_ghost_song(), ev, {1}) == [2]


def _slide_ev():
    """Groups at t = 4, 8, ...: the note ending at t and the one starting there."""
    ev, groups = [], {}
    spec = [  # (prev kind, prev length, cur midi, cur kind)
        ('root', 1, 30, 'root'),                # 4: accepted
        ('octave', 1, 30, 'root'),              # 8: accepted
        ('other', 1, 30, 'root'),               # 12: the note before is not a root or octave
        ('root', 1, 29, 'root'),                # 16: less than two semitones above the low E
        ('root', Fr(1, 2), 30, 'root'),         # 20: accepted, exactly an eighth
        ('root', Fr(2, 5), 30, 'root'),         # 24: shorter than an eighth
        ('root', Fr(1, 4), 30, 'root'),         # 28
        ('root', 1, 30, 'root'),                # 32: busy before
        ('root', 1, 30, 'root'),                # 36: busy on it
        ('root', 1, 30, 'octave'),              # 40: not a root
    ]
    for g, (pk, pl, midi, ck) in enumerate(spec):
        t = 4 * (g + 1)
        ev.append((t - pl, t, 40, pk))
        groups[t] = len(ev)
        ev.append((t, t + 1, midi, ck))
    ev.append((43 - Fr(1, 2), 43, 40, 'root'))      # 44: the note before ends too early
    groups[44] = len(ev)
    ev.append((44, 45, 30, 'root'))
    return ev, groups


def _slide_song(lines, sections=None):
    song = NS(measures=[NS(start=t) for t in range(0, 48, 4)], lines=lines)
    if sections is not None:
        song.section_words = True
    return song


def test_slide_targets_conditions(monkeypatch):
    ev, g = _slide_ev()
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda song: pytest.fail('no section words'))
    lines = [(0, 1)] + [(t - 0.5, 1) for t in range(4, 48, 4)] + [(100, 1)]     # every group is a place
    out = AR._slide_targets(_slide_song(lines), ev, {g[32] - 1, g[36]})
    assert out == [(g[4], 0), (g[8], 0), (g[20], 0)]


def test_slide_targets_first_line_and_event_zero(monkeypatch):
    # the first line is not a candidate; with no note before the first one nothing is, either
    ev = [(4, 5, 30, 'root'), (2, 4, 40, 'root')]
    assert AR._slide_targets(_slide_song([(0, 1), (4, 1)]), ev, set()) == []
    assert AR._slide_targets(_slide_song([(0, 1), (4, 1)]), [(2, 4, 40, 'root'), (4, 5, 30, 'root')], set()) == [(1, 0)]
    # a place after the last note
    assert AR._slide_targets(_slide_song([(0, 1), (44, 1)]), [(2, 4, 40, 'root')], set()) == []


def test_slide_targets_sections(monkeypatch):
    ev, g = _slide_ev()
    monkeypatch.setattr(AR.SEC, 'score_sections',
                        lambda song: [(4, 'a'), (8, 'b'), (10, 'c'), (20, 'd')])
    out = AR._slide_targets(_slide_song([(0, 1)], sections=True), ev, set())
    # section 10 is not on a bar line, so it is no place; the number counts the section starts up to the place
    assert out == [(g[4], 1), (g[8], 2), (g[20], 4)]
