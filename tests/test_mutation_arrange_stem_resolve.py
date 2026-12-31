"""Mutation tests of sjjrs.arrange: build_stem, resolution_pair, _append_strums, _resolve, _full_voicing,
build_rhythm_chug (empty song, string count) and _arp_grace."""
from fractions import Fraction as Fr

import pytest

import score2bass as S2B
from sjjrs import arrange as AR
from sjjrs import chords as CH
from sjjrs import stembass as SB
from sjjrs.score import SongScore


def test_build_stem_passes_its_range_chords_and_frets_on_and_reports_exact_info(song, monkeypatch):
    seen = {}
    tuning = S2B.STD_TUNING

    def bass_open(drop_d=False):
        seen['drop_d'] = drop_d
        return tuning

    def stem_source(sg, low, high):
        seen['range'] = (sg, low, high)
        return [(Fr(0), Fr(1), 40)], 3, 'hymn'

    def timeline(sg, simple):
        seen['simple'] = simple
        return [(Fr(0), Fr(4), 'SP', 'x')]

    def line(source, chords, grid, bars):
        seen['line'] = (source, chords, bars)
        return [(Fr(0), Fr(1), 40), (Fr(1), Fr(2), 45)], {'stem_bars': 7}

    def frets(sg, pitches, tun, max_fret, **kw):
        seen['frets'] = (sg, pitches, tun, max_fret)
        return [(1, 5), (2, 3)]

    monkeypatch.setattr(AR, 'bass_open', bass_open)
    monkeypatch.setattr(AR, 'stem_source', stem_source)
    monkeypatch.setattr(AR, 'chord_timeline', timeline)
    monkeypatch.setattr(SB, 'line', line)
    monkeypatch.setattr(AR, '_bass_frets', frets)
    part = AR.build_stem(song)
    assert seen['drop_d'] is False
    assert seen['simple'] is False
    assert seen['range'] == (song, tuning[-1], tuning[0] + 17)
    assert seen['line'][1] == [(Fr(0), Fr(4), 'SP')]
    assert seen['frets'] == (song, [40, 45], tuning, 17)
    assert part.name == 'bass_stem'
    assert part.strings == 4
    assert part.open == [tuning[3], tuning[2], tuning[1], tuning[0]]
    assert [(n.string, n.fret) for n in part.notes] == [(3, 5), (2, 3)]
    assert part.info == {'notes': 2, 'chords': 0, 'octave_shift': -12, 'folded': 3, 'events': 1, 'drop_d': False,
                         'highest_fret': 5, 'source': 'hymn', 'stem_bars': 7}


def test_build_stem_without_notes_has_highest_fret_zero(song, monkeypatch):
    monkeypatch.setattr(AR, 'stem_source', lambda sg, low, high: ([], 0, 'printed'))
    monkeypatch.setattr(SB, 'line', lambda *a: ([], {}))
    monkeypatch.setattr(AR, '_bass_frets', lambda *a, **k: [])
    part = AR.build_stem(song, max_fret=12)
    assert part.info == {'notes': 0, 'chords': 0, 'octave_shift': -12, 'folded': 0, 'events': 0, 'drop_d': False,
                         'highest_fret': 0, 'source': 'printed'}


def test_resolution_pair_takes_the_pair_with_the_lowest_summed_cost(monkeypatch):
    v = CH.Voicing
    shapes = {'Asus4': [v((0, 0, 0, 0, 3, 0), (-1,) * 6, 3.0, False), v((0, 0, 0, 0, 0, 0), (-1,) * 6, 1.0, False)],
              'A': [v((0, 0, 0, 0, 2, 0), (-1,) * 6, 1.0, False), v((0, 0, 0, 0, 1, 0), (-1,) * 6, 2.0, False)]}
    monkeypatch.setattr(AR.CH, 'strummed_voicings', lambda sp, capo, slack: shapes[CH.spec_name(sp)])
    a, b, st = AR.resolution_pair(CH.make_spec(9, 9, 'sus4'), CH.make_spec(9, 9, ''), 0)
    assert (a.frets, b.frets, st) == ((0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 2, 0), 4)


def test_append_strums_last_one_lasts_to_the_end():
    part = AR.Part('x', 6)
    part.regions = [(0, 9, 0), (0, 9, 1)]
    AR._append_strums(part, [Fr(0), Fr(1), Fr(2)], Fr(5), 7)
    assert [(s.start, s.end, s.chord, s.region) for s in part.strums] == [
        (0, 1, 7, 1), (1, 2, 7, 1), (2, 5, 7, 1)]


def _resolve_part(to_fret, capo):
    part = AR.Part('x', 6, capo=capo)
    part.templates = [AR.Template('s', (-1, 0, 0, 2, 3, 0), (0,) * 6), AR.Template('r', (-1, 0, 2, 2, to_fret, 0), (0,) * 6)]
    return part


def test_resolve_with_exactly_two_strums_in_the_resolution(monkeypatch):
    times = {Fr(0): [Fr(0), Fr(1)], Fr(4): [Fr(4), Fr(5)]}
    monkeypatch.setattr(AR, 'strum_times', lambda sg, s, e, beats: times[s])
    part = _resolve_part(2, 0)
    assert AR._resolve(part, None, [], (Fr(0), Fr(4), 0), (Fr(4), Fr(6), 1), 4, 0) == 1
    assert part.regions == [(0, 5, 0), (5, 6, 1)]
    assert [(s.start, s.end, s.chord, s.region) for s in part.strums] == [(0, 1, 0, 0), (1, 4, 0, 0), (5, 6, 1, 1)]
    assert part.notes == [AR.Note(Fr(4), Fr(5), CH.OPEN[4] + 2, 4, 2, hopo_from=3)]


def test_resolve_with_a_single_strum_keeps_the_resolution_in_the_sus_shape(monkeypatch):
    monkeypatch.setattr(AR, 'strum_times', lambda sg, s, e, beats: [s])
    part = _resolve_part(2, 0)
    AR._resolve(part, None, [], (Fr(0), Fr(4), 0), (Fr(4), Fr(6), 1), 4, 0)
    assert part.regions == [(0, 6, 0)]


@pytest.mark.parametrize('to_fret, capo, plus', [(0, 2, 2), (1, 3, 1), (2, 3, 2)])
def test_resolve_pitch_of_an_open_resolved_string_is_the_capo(monkeypatch, to_fret, capo, plus):
    monkeypatch.setattr(AR, 'strum_times', lambda sg, s, e, beats: [s])
    part = _resolve_part(to_fret, capo)
    AR._resolve(part, None, [], (Fr(0), Fr(4), 0), (Fr(4), Fr(6), 1), 4, capo)
    assert part.notes[0].midi == CH.OPEN[4] + plus


def test_full_voicing_after_a_sus_chord_takes_the_resolved_shape():
    pairs = {0: ('SUS', 'RES', 4)}
    assert AR._full_voicing(pairs, 0, None, 0, None) == 'SUS'
    assert AR._full_voicing(pairs, 1, CH.make_spec(0, 0, ''), 0, None) == 'RES'
    assert AR._full_voicing(pairs, 2, CH.make_spec(0, 0, ''), 0, None) not in ('SUS', 'RES')


def test_chug_of_a_song_without_chords_never_looks_at_the_grid(song, monkeypatch):
    empty = SongScore(song.path, {'lyric_lines': 2})
    empty.chords = []

    def boom(sg):
        raise AssertionError('finger_grid asked')

    monkeypatch.setattr(AR, 'finger_grid', boom)
    part = AR.build_rhythm_chug(empty)
    assert part.strings == 6
    assert part.name == 'rhythm_chug'
    assert part.regions == []
    assert part.strums == []


def test_chug_part_has_six_strings(song):
    assert AR.build_rhythm_chug(song).strings == 6


@pytest.mark.parametrize('ts, extra', [((4, 4), [Fr(1, 4), Fr(31, 8), Fr(389, 100)]),
                                       ((6, 8), [Fr(1, 5), Fr(3, 10), Fr(31, 8), Fr(389, 100)])])
def test_chug_strum_grid_window_follows_the_pluck_spacing(monkeypatch, ts, extra):
    from types import SimpleNamespace as NS
    power = NS(templates=[], regions=[(Fr(0), Fr(4), 7)], info={})
    monkeypatch.setattr(AR, 'build_rhythm_power', lambda sg: power)
    grid = sorted([Fr(1, 2), Fr(1)] + extra)
    monkeypatch.setattr(AR, 'finger_grid', lambda sg: [(t, 0, 0, 0) for t in grid])
    song = NS(measures=[NS(start=Fr(1))], measure_at=lambda s: NS(ts=ts))
    part = AR.build_rhythm_chug(song)
    # window: s + step/2 < t < e - step/4 (step = a third of a compound pulse, half of a quarter)
    times = [Fr(0)] + ([Fr(3, 10)] if ts == (6, 8) else []) + [Fr(1, 2), Fr(1)]
    assert [(st.start, st.end) for st in part.strums] == list(zip(times, times[1:] + [Fr(4)]))
    assert [st.accent for st in part.strums] == [t in (0, 1) for t in times]
    assert all(st.chord == 7 and st.region == 0 for st in part.strums)


def test_arp_grace_takes_the_top_of_the_shape_inclusively():
    n = AR.Note(Fr(0), Fr(1), 69, 5, 5)                                  # A on the high E string
    assert AR._arp_grace(n, set(AR.MAJOR_SCALE), (-1, -1, 0, 2, 3, 2), 0, False) == 3    # G on the shape's highest fret
