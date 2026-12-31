"""The arpeggio bass (bass_arp): the chord broken into one note per pulse (per eighth in compound meters), legato."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import score2bass as S2B
from conftest import build_score
from sjjrs import arrange as AR
from sjjrs import packages as PK
from sjjrs import stembass as SB
from sjjrs import variants as VR
from sjjrs.score import SongScore
from test_bass_boomchick import Song, strokes
from test_lead_sheet_song import write_lead


def pitches(part):
    return [n.midi for n in part.notes]


@pytest.fixture(scope='module')
def songs(tmp_path_factory):
    d = tmp_path_factory.mktemp('arp')
    mk = lambda n, **kw: SongScore(build_score(d / f'{n:03d}_x.musicxml', **kw), {'title': 'Dal', 'lyric_lines': 2})  # noqa: E731
    return {'4/4': mk(44), '6/8': mk(68, ts='6/8')}


def test_four_pulses_play_r_5_8_5_each_note_ringing_into_the_next():
    part = AR.build_bass(Song((4, 4), 2, [(0, 0, 0, '')]), variant='bass_arp')
    assert part.name == 'bass_arp'
    assert part.strings == 4
    assert part.strums == []
    assert part.open == [28, 33, 38, 43]
    # C: R = C2 (36), 5 = G2 (43), 8 = C3 (48)
    assert strokes(part) == [(0, 1, 36), (1, 2, 43), (2, 3, 48), (3, 4, 43), (4, 5, 36), (5, 6, 43), (6, 7, 48),
                             (7, 8, 43)]
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    frets = S2B.assign_frets(pitches(part), AR.bass_open(), 17, narrow_below=S2B.LONG_SCALE_NARROW_BELOW)
    assert [(4 - st, fr) for st, fr in frets] == [(n.string, n.fret) for n in part.notes]
    assert part.info == {'notes': 8, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 8, 'drop_d': False,
                         'pattern': {'4': 'R 5 8 5'}, 'highest_fret': max(n.fret for n in part.notes)}


@pytest.mark.parametrize('ts,bar,key,text', [((2, 4), [36, 43], '2', 'R 5'), ((3, 4), [36, 43, 48], '3', 'R 5 8'),
                                              ((2, 2), [36, 43, 48, 43], '4', 'R 5 8 5'),
                                              ((5, 4), [36, 43, 48, 43, 36], '5', 'R 5 8 5'),
                                              ((6, 4), [36, 43, 48, 43, 36, 43], '6', 'R 5 8 5')])
def test_the_pattern_of_every_pulse_count(ts, bar, key, text):
    part = AR.build_bass_arp(Song(ts, 2, [(0, 0, 0, '')]))
    assert pitches(part) == bar * 2
    assert part.info['pattern'] == {key: text}
    assert [n.start for n in part.notes] == list(range(2 * len(bar)))


def test_compound_meters_play_every_eighth_alternating_the_two_halves():
    part = AR.build_bass_arp(Song((9, 8), 1, [(0, 0, 0, '')]))
    # R 5 8 | 10 8 5 | R 5 8, the 10th = E3 (52), eighth notes
    assert strokes(part) == [(Fr(k, 2), Fr(k + 1, 2), m) for k, m in enumerate([36, 43, 48, 52, 48, 43, 36, 43, 48])]
    assert part.info['pattern'] == {'3x3': 'R 5 8 | 10 8 5'}


def test_six_eight_score(songs):
    part = AR.build_bass_arp(songs['6/8'])
    assert part.info['pattern'] == {'2x3': 'R 5 8 | 10 8 5'}
    assert all(n.end - n.start == Fr(1, 2) for n in part.notes)
    assert all(a.end == b.start for a, b in zip(part.notes, part.notes[1:]))


def test_the_pattern_restarts_on_a_chord_change_and_at_the_bar_line():
    part = AR.build_bass_arp(Song((4, 4), 2, [(0, 0, 0, ''), (2, 7, 7, '')]))
    # C on beats 1-2: R 5; G (G1 = 31) from beat 3: R 5, then the next bar R 5 8 5
    assert pitches(part) == [36, 43, 31, 38, 31, 38, 43, 38]


def test_a_short_region_plays_only_its_root():
    part = AR.build_bass_arp(Song((4, 4), 1, [(0, 0, 0, ''), (1, 7, 7, '')]))
    assert strokes(part)[:2] == [(0, 1, 36), (1, 2, 31)]


def test_a_mid_beat_chord_change_cuts_the_ringing_note_and_skips_the_beat_half_a_pulse_later():
    part = AR.build_bass_arp(Song((4, 4), 1, [(0, 0, 0, ''), (Fr(5, 2), 7, 7, '')]))
    # as in bass_walk: a beat closer than half a pulse to the region's start is not played, the root rings over it
    assert strokes(part) == [(0, 1, 36), (1, 2, 43), (2, Fr(5, 2), 48), (Fr(5, 2), 4, 31)]


def test_a_minor_chord_takes_its_minor_tenth():
    part = AR.build_bass_arp(Song((6, 8), 1, [(0, 9, 9, 'm')]))             # Am: A1 (33), E2, A2, the tenth C3 (48)
    assert pitches(part) == [33, 40, 45, 48, 45, 40]


def test_a_sus_chord_takes_its_fourth_or_second_a_chord_without_them_the_fifth():
    assert pitches(AR.build_bass_arp(Song((6, 8), 1, [(0, 0, 0, 'sus4')])))[3] == 53     # F3
    assert pitches(AR.build_bass_arp(Song((6, 8), 1, [(0, 0, 0, 'sus2')])))[3] == 50     # D3
    power = SimpleNamespace(root=0, bass=0, tones=frozenset({0, 7}), minor=False)
    assert AR._arp_tenth(power, 36, 43) == 55                                          # G3


def test_a_slash_chord_plays_its_bass_then_the_chord_root_above():
    part = AR.build_bass_arp(Song((6, 8), 1, [(0, 7, 11, '')]))             # G/B: B1 (35), G2 (43), B2, the third B2
    assert pitches(part) == [35, 43, 47, 47, 47, 43]


@pytest.mark.parametrize('max_fret', [17, 12, 9])
def test_the_highest_fret_stays_within_max_fret(songs, max_fret):
    part = AR.build_bass_arp(songs['4/4'], max_fret)
    assert part.info['highest_fret'] == max(n.fret for n in part.notes) <= max_fret


def test_a_lead_sheet_gets_the_arpeggio_bass(tmp_path):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    part = AR.build_bass_arp(lead)
    assert pitches(part)[0] == 36
    assert len(part.notes) == 16


def test_no_chords_no_notes_and_left_out_of_the_bass_parts(songs):
    part = AR.build_bass_arp(Song((4, 4), 1, []))
    assert part.notes == []
    assert part.info['highest_fret'] == 0
    assert part.info['pattern'] == {}
    cfg = {'packages': [{'id': 'p', 'lead': [], 'rhythm': [], 'bass': [PK.entry('bass_arp')]}]}
    assert 'bass_arp' not in AR.bass_parts(Song((4, 4), 1, []), cfg=cfg)
    assert AR.bass_parts(songs['4/4'], cfg=cfg)['bass_arp'].info['slot'] == 'main'


def test_the_existing_variants_are_unchanged(songs):
    cfg = {'packages': [{'id': 'p', 'lead': [], 'rhythm': [], 'bass': [PK.entry('bass_walk'), PK.entry('bass_boomchick')]}]}
    with_arp = {'packages': [{**cfg['packages'][0], 'bass': cfg['packages'][0]['bass'] + [PK.entry('bass_arp')]}]}
    before = AR.bass_parts(songs['4/4'], cfg=cfg)
    after = AR.bass_parts(songs['4/4'], cfg=with_arp)
    assert all(strokes(before[k]) == strokes(after[k]) for k in before)


def test_the_registry_entry():
    v = VR.VARIANTS['bass_arp']
    assert v.instrument == 'bass'
    assert v.tone == 'bass_round'
    assert v.sections
    assert v.intro == {'H': 'Basszus: arpeggio', 'E': 'Bass: arpeggio', 'X': 'Bass: Arpeggio'}
    assert AR.BASS_VARIANTS['bass_arp'] == (-12, False, False, False)
    assert list(VR.of('bass')).index('bass_arp') == list(VR.of('bass')).index('bass_bossa_expr') + 1   # after the bossa basses


# ---- bass_arp_high: bass_arp one octave higher, fretted up to 21 frets (19 on a short-scale bass) ----

def _scaled(song, short):
    song.bass_short_scale = short
    return song


@pytest.mark.parametrize('short,limit', [(False, 21), (True, 19)])
@pytest.mark.parametrize('ts,chords', [((4, 4), [(0, 0, 0, ''), (2, 7, 7, ''), (4, 9, 9, 'm'), (6, 3, 3, '')]),
                                       ((6, 8), [(0, 3, 3, ''), (3, 7, 11, ''), (6, 2, 2, 'sus4')]),
                                       ((3, 4), [(0, 3, 3, ''), (3, 5, 5, '')])])
def test_the_high_arpeggio_is_bass_arp_an_octave_up_with_the_notes_above_the_limit_folded(ts, chords, short, limit):
    low = AR.build_bass_arp(_scaled(Song(ts, 3, chords), short))
    part = AR.build_bass(_scaled(Song(ts, 3, chords), short), variant='bass_arp_high')
    assert part.name == 'bass_arp_high'
    assert part.strums == []
    assert part.open == low.open
    assert [(n.start, n.end) for n in part.notes] == [(n.start, n.end) for n in low.notes]
    top = AR.bass_open()[0] + limit
    folded = 0
    for a, b in zip(low.notes, part.notes):
        if a.midi + 12 > top:
            folded += 1
            assert b.midi == a.midi                      # exactly one octave lower than the high note
        else:
            assert b.midi == a.midi + 12
    assert part.info['folded'] == folded
    assert part.info['max_fret'] == limit
    assert part.info['highest_fret'] == max(n.fret for n in part.notes) <= limit
    assert part.info['pattern'] == low.info['pattern']
    assert part.info['octave_shift'] == 12
    assert (part.info['notes'], part.info['events']) == (len(part.notes), len(part.notes))
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    narrow = 0 if short else S2B.LONG_SCALE_NARROW_BELOW
    frets = S2B.assign_frets(pitches(part), AR.bass_open(), limit, narrow_below=narrow)
    assert [(4 - st, fr) for st, fr in frets] == [(n.string, n.fret) for n in part.notes]


def test_a_very_high_chord_folds_its_top_notes():
    # D# in 6/8: R D#3 (51), 5 A#3 (58), 8 D#4 (63), 10 G4 (67); the top note of 21 frets is E4 (64), of 19 D4 (62)
    long = AR.build_bass_arp_high(_scaled(Song((6, 8), 1, [(0, 3, 3, '')]), False))
    assert pitches(long) == [51, 58, 63, 55, 63, 58]
    assert long.info['folded'] == 1
    short = AR.build_bass_arp_high(_scaled(Song((6, 8), 1, [(0, 3, 3, '')]), True))
    assert pitches(short) == [51, 58, 51, 55, 51, 58]
    assert short.info['folded'] == 3
    assert short.info['max_fret'] == 19


def test_the_limit_comes_from_the_song_not_from_the_max_fret_argument():
    song = _scaled(Song((4, 4), 1, [(0, 3, 3, '')]), False)
    assert AR.build_bass_arp_high(song, 9).info['max_fret'] == 21
    assert AR.arp_high_max_fret(Song((4, 4), 1, [])) == 21        # no bass_short_scale attribute: a long-scale bass
    assert AR.arp_high_max_fret(_scaled(Song((4, 4), 1, []), True)) == 19


def _cfg(*keys):
    return {'packages': [{'id': 'p', 'lead': [], 'rhythm': [], 'bass': [PK.entry(k) for k in keys]}]}


def test_the_high_arpeggio_is_dropped_when_more_than_30_percent_would_fold(monkeypatch):
    song = _scaled(Song((4, 4), 2, [(0, 0, 0, '')]), False)       # C: C3 G3 C4 G3, nothing folds at 21 frets
    assert AR.build_bass_arp_high(song).info['folded'] == 0
    assert 'bass_arp_high' in AR.bass_parts(song, cfg=_cfg('bass_arp_high'))
    monkeypatch.setitem(AR.ARP_HIGH_MAX_FRET, False, 15)         # top note A#3 (58): C4 folds, 2 of 8 = 25 %
    assert AR.build_bass_arp_high(song).info['folded'] == 2
    assert 'bass_arp_high' in AR.bass_parts(song, cfg=_cfg('bass_arp_high'))
    monkeypatch.setitem(AR.ARP_HIGH_MAX_FRET, False, 4)          # top note B2 (47): every note folds, 100 %
    assert AR.build_bass_arp_high(song).info['folded'] == 8
    assert 'bass_arp_high' not in AR.bass_parts(song, cfg=_cfg('bass_arp_high'))


def test_a_short_scale_bass_drops_a_chart_of_mostly_high_d_sharp_chords():
    song = _scaled(Song((6, 8), 2, [(0, 3, 3, '')]), True)      # 8 and 10 fold: 3 of 6 notes
    assert 'bass_arp_high' not in AR.bass_parts(song, cfg=_cfg('bass_arp_high'))
    assert 'bass_arp_high' in AR.bass_parts(_scaled(Song((6, 8), 2, [(0, 3, 3, '')]), False), cfg=_cfg('bass_arp_high'))


def test_no_chords_no_high_arpeggio():
    part = AR.build_bass_arp_high(Song((4, 4), 1, []))
    assert part.notes == []
    assert part.info['highest_fret'] == 0
    assert 'bass_arp_high' not in AR.bass_parts(Song((4, 4), 1, []), cfg=_cfg('bass_arp_high'))


def test_the_high_arpeggio_of_a_score(songs):
    low, high = AR.build_bass_arp(songs['4/4']), AR.build_bass_arp_high(songs['4/4'])
    assert pitches(high) == [m + 12 for m in pitches(low)]
    assert AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp', 'bass_arp_high'))['bass_arp_high'].info['slot'] == 'bonus'


def test_bass_arp_is_unchanged_by_the_high_arpeggio(songs):
    before = AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp'))['bass_arp']
    after = AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp', 'bass_arp_high'))['bass_arp']
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in before.notes] == \
        [(n.start, n.end, n.midi, n.string, n.fret) for n in after.notes]
    assert before.info == after.info


def test_the_high_arpeggio_registry_entry():
    v = VR.VARIANTS['bass_arp_high']
    assert v.instrument == 'bass'
    assert v.tone == 'bass_round'
    assert v.sections
    assert v.intro == {'H': 'Basszus: arpeggio, magas oktáv', 'E': 'Bass: arpeggio, high octave',
                       'X': 'Bass: Arpeggio, hohe Oktave'}
    assert AR.BASS_VARIANTS['bass_arp_high'] == (0, False, False, False)
    assert list(VR.of('bass')).index('bass_arp_high') == list(VR.of('bass')).index('bass_arp') + 1
    assert '21 frets' in v.description
    assert '19' in v.description


# ---- arp_stem_events: the arpeggio on the rhythm of the recording's bass (the line of the stem arpeggios) ----

def _stem(*points):
    """A fake stem grid playing on `points` (virtual times; a time with a half beat fraction is a half beat)."""
    return {Fr(q): {'onset': 0.9, 'pc': None, 'half': int(Fr(q).denominator != 1)} for q in points}


def _rows(events):
    return [(s, e, m, r) for s, e, m, r, _ in events]


def test_the_stem_rhythm_takes_the_roles_by_note_index_across_bars_restarting_at_a_chord_change():
    song = Song((4, 4), 3, [(0, 0, 0, ''), (8, 7, 7, '')])
    grid = {**_stem(0, '3/2', 4, '11/2', 8, '19/2'), Fr(1): {'onset': 0.1, 'pc': None, 'half': 0}}   # beat 2 not played
    events, info = AR.arp_stem_events(song, grid)
    h = Fr(1, 2)
    assert _rows(events) == [(0, 3 * h, 36, 'R'), (3 * h, 4, 43, '5'), (4, 11 * h, 48, '8'), (11 * h, 8, 43, '5'),
                             (8, 19 * h, 31, 'R'), (19 * h, 12, 38, '5')]
    assert [b for *_, b in events] == [0, 0, 1, 1, 2, 2]
    assert info == {'stem_bars': 3, 'fallback_bars': 0, 'notes': 6, 'pattern': {'4': 'R 5 8 5'}}


def test_the_grid_defaults_to_the_songs_stem_grid():
    song = Song((4, 4), 1, [(0, 0, 0, '')])
    song.stem_grid = _stem(0, 2)
    assert _rows(AR.arp_stem_events(song)[0]) == [(0, 2, 36, 'R'), (2, 4, 43, '5')]


def test_a_bar_without_stem_points_falls_back_to_the_quarter_notes_continuing_the_index():
    song = Song((4, 4), 2, [(0, 0, 0, '')])
    events, info = AR.arp_stem_events(song, _stem(0, 2))
    assert _rows(events) == [(0, 2, 36, 'R'), (2, 4, 43, '5'), (4, 5, 48, '8'), (5, 6, 43, '5'), (6, 7, 36, 'R'),
                             (7, 8, 43, '5')]
    assert (info['stem_bars'], info['fallback_bars']) == (1, 1)


def test_a_chord_change_starts_a_region_on_r_and_cuts_the_ringing_note():
    song = Song((4, 4), 2, [(0, 0, 0, ''), (Fr(5, 2), 7, 7, '')])
    events, _ = AR.arp_stem_events(song, _stem(0, '3/2', 4, '11/2'))
    # C: R, 5 cut at the change; G from 2.5 (no stem point there): R, then 5 8 on the next bar's stem points
    assert _rows(events) == [(0, Fr(3, 2), 36, 'R'), (Fr(3, 2), Fr(5, 2), 43, '5'), (Fr(5, 2), 4, 31, 'R'),
                             (4, Fr(11, 2), 38, '5'), (Fr(11, 2), 8, 43, '8')]
    assert all(r == 'R' for s, _, _, r, _ in events if s in (0, Fr(5, 2)))


def test_a_compound_meter_takes_the_compound_pattern():
    song = Song((6, 8), 2, [(0, 0, 0, '')])
    events, info = AR.arp_stem_events(song, _stem(0, '3/2', 3, '9/2'))
    assert [(m, r) for _, _, m, r in _rows(events)] == [(36, 'R'), (43, '5'), (48, '8'), (52, '10')]
    assert info['pattern'] == {'2x3': 'R 5 8 | 10 8 5'}


def test_a_slash_chord_starts_on_its_bass():
    events, _ = AR.arp_stem_events(Song((4, 4), 1, [(0, 7, 11, '')]), _stem(0, 1, 3))   # G/B: B1, G2, B2
    assert _rows(events) == [(0, 1, 35, 'R'), (1, 3, 43, '5'), (3, 4, 47, '8')]


def test_a_three_pulse_bar_restarts_its_pattern_by_index():
    events, _ = AR.arp_stem_events(Song((3, 4), 2, [(0, 0, 0, '')]), _stem(0, 1, 2, 3))
    assert [r for _, _, _, r in _rows(events)] == ['R', '5', '8', 'R']


@pytest.mark.parametrize('grid', [None, {}])
@pytest.mark.parametrize('ts,chords', [((4, 4), [(0, 0, 0, ''), (2, 7, 7, ''), (Fr(9, 2), 9, 9, 'm')]),
                                       ((6, 8), [(0, 3, 3, ''), (3, 7, 11, '')])])
def test_without_a_stem_grid_the_events_are_the_plain_arpeggio(ts, chords, grid):
    song = Song(ts, 3, chords)
    song.stem_grid = grid
    events, info = AR.arp_stem_events(song)
    assert _rows(events) == AR.arp_line(song)[0]
    assert [(s, e, m) for s, e, m, _ in _rows(events)] == strokes(AR.build_bass_arp(Song(ts, 3, chords)))
    assert [b for *_, b in events] == [next(i for i, vm in enumerate(song.measures) if vm.start <= s < vm.end)
                                       for s, *_ in events]
    assert info == {'stem_bars': 0, 'fallback_bars': 3, 'notes': len(events), 'pattern': AR.arp_line(song)[1]}


def test_no_chords_no_events():
    events, info = AR.arp_stem_events(Song((4, 4), 1, []), _stem(0))
    assert events == []
    assert info['notes'] == 0
    assert AR.arp_stem_events(Song((4, 4), 1, []))[1]['fallback_bars'] == 0


def test_the_bass_stem_line_keeps_the_source_onsets_in_a_bar_without_stem_points():
    source = [(Fr(0), Fr(2), 36), (Fr(2), Fr(4), 43), (Fr(4), Fr(6), 36), (Fr(6), Fr(8), 43)]
    notes, info = SB.line(source, [], _stem(0, 1), [(0, 4), (4, 8)])
    # bar 1: the stem's beats 1 and 2 (the second rings over the source's onset 2); bar 2: the source's own onsets
    assert [(s, e) for s, e, _ in notes] == [(0, 1), (1, 4), (4, 6), (6, 8)]
    assert (info['stem_bars'], info['fallback_bars']) == (1, 1)



# ---- bass_arp_expr / bass_arp_high_expr: the stem arpeggio with a few slides, hammer-ons, pull-offs and fall-offs ----

class ESong(Song):
    """The minimal song with the melody hook fall_off_flags reads (no fermatas)."""
    def _melody_onsets(self):
        return []


def _expr_song(ts, bars, chords, points, short=False):
    song = _scaled(ESong(ts, bars, chords), short)
    song.stem_grid = _stem(*points)
    return song


def _halves(bars):          # 4/4: the stem on beats 1 and 3 of every bar
    return [b * 4 + k for b in range(bars) for k in (0, 2)]


def _eighths(bars):         # 6/8: the stem on every eighth
    return [Fr(k, 2) for k in range(6 * bars)]


EXPR_SONGS = [((4, 4), 8, [(0, 0, 0, ''), (16, 7, 7, '')], _halves(8)),
              ((6, 8), 8, [(0, 0, 0, ''), (12, 9, 9, 'm')], _eighths(8)),
              ((4, 4), 6, [(0, 2, 2, ''), (8, 7, 11, ''), (16, 4, 4, 'm')],
               [b * 4 + k for b in range(6) for k in (0, 1, 2, 3)])]


def _techniques(part):
    return [i for i, n in enumerate(part.notes) if n.legato or n.slide or n.fall_off]


@pytest.mark.parametrize('high', [False, True])
@pytest.mark.parametrize('ts,bars,chords,points', EXPR_SONGS)
def test_the_expressive_arpeggio_plays_the_stem_events_with_playable_techniques_apart(ts, bars, chords, points, high):
    song = _expr_song(ts, bars, chords, points)
    key = 'bass_arp_high_expr' if high else 'bass_arp_expr'
    part = AR.build_bass(song, variant=key)
    events, info = AR.arp_stem_events(song)
    shift = 12 if high else 0
    assert part.name == key
    assert part.strums == []
    assert part.open == [28, 33, 38, 43]
    assert strokes(part) == [(s, e, m + shift) for s, e, m, _, _ in events]
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    ev = [(s, e, m + shift, r, b) for s, e, m, r, b in events]
    cands = set(AR.arp_expr_candidates(song, ev))
    notes = part.notes
    for i, n in enumerate(notes):
        assert not n.vibrato
        if n.slide:
            assert (i, 'slide') in cands
            assert notes[i - 1].string == n.string
            assert 3 <= n.fret - notes[i - 1].fret <= 7
        if n.legato:
            assert (i, 'hopo') in cands
            assert notes[i - 1].string == n.string
            assert 1 <= abs(n.fret - notes[i - 1].fret) <= 4
        assert not (n.legato and n.slide)
    bars_used = [ev[i][4] for i in _techniques(part)]
    assert len(bars_used) == len(set(bars_used))                       # never two in one bar
    picked = sorted(ev[i][4] for i, n in enumerate(notes) if n.legato or n.slide)
    assert all(b - a >= AR.ARP_EXPR_MIN_GAP for a, b in zip(picked, picked[1:]))
    assert {k: part.info[k] for k in info} == info
    assert part.info['slides'] == sum(n.slide for n in notes)
    assert part.info['legato'] == sum(n.legato for n in notes)
    assert part.info['fall_offs'] == sum(n.fall_off for n in notes)
    assert part.info['octave_shift'] == shift
    assert part.info['folded'] == 0
    assert part.info['highest_fret'] == max(n.fret for n in notes)
    assert ('max_fret' in part.info) == high


def test_the_six_eight_arpeggio_hammers_8_to_10():
    part = AR.build_bass(_expr_song((6, 8), 8, [(0, 0, 0, '')], _eighths(8)), variant='bass_arp_expr')
    got = [(a.midi, b.midi, 'L' if b.legato else 'S') for a, b in zip(part.notes, part.notes[1:]) if b.legato or b.slide]
    # C: 8 = C3 (48) -> 10 = E3 (52) a hammer-on (10 -> 8 a pull-off); slides R -> 5, 5 -> 8 or 8 -> 10
    assert set(got) <= {(48, 52, 'L'), (52, 48, 'L'), (36, 43, 'S'), (43, 48, 'S'), (48, 52, 'S')}
    assert (48, 52, 'L') in got


def test_the_four_four_arpeggio_slides_from_5_to_8_on_the_g_string():
    part = AR.build_bass_arp_expr(_expr_song((4, 4), 8, [(0, 0, 0, ''), (16, 7, 7, '')], _halves(8)))
    # C: 5 = G2 (43, the open G string) -> 8 = C3 (48, fret 5); G: 5 = D2 (38) -> 8 = G2 (43) on the D string
    assert [(n.start, n.midi, n.fret) for n in part.notes if n.slide] == [(4, 48, 5), (20, 43, 5)]
    assert part.info['slides'] == 2
    assert part.info['slurred'] == 0


def test_no_candidate_no_technique():
    # one note per bar and a chord change in every bar: only roots, and two chord regions never make a pair
    song = _expr_song((4, 4), 4, [(0, 0, 0, ''), (4, 5, 5, ''), (8, 7, 7, ''), (12, 0, 0, '')], [0, 4, 8, 12])
    part = AR.build_bass_arp_expr(song)
    assert AR.arp_expr_candidates(song, AR.arp_stem_events(song)[0]) == []
    assert not any(n.legato or n.slide for n in part.notes)
    assert part.info['slurred'] == 0


def test_a_candidate_the_fretting_cannot_keep_on_one_string_is_left_out(monkeypatch):
    song = _expr_song((6, 8), 8, [(0, 0, 0, '')], _eighths(8))
    assert any(n.legato or n.slide for n in AR.build_bass_arp_expr(song).notes)
    monkeypatch.setattr(S2B, 'is_slide_pair', lambda a, b: False)
    monkeypatch.setattr(S2B, 'is_hopo_pair', lambda a, b: False)
    assert not any(n.legato or n.slide for n in AR.build_bass_arp_expr(song).notes)


def test_the_best_scored_candidate_wins_and_the_gap_keeps_the_next_ones_out():
    song = ESong((4, 4), 4, [(0, 0, 0, '')])
    # (start, end, midi, role, bar): slides 5 -> 8 and R -> 5 and a hopo 8 -> 10 in bar 0, a slide in bars 1 and 3
    ev = [(0, 1, 36, 'R', 0), (1, 2, 43, '5', 0), (2, 3, 48, '8', 0), (3, 4, 52, '10', 0), (4, 5, 43, '5', 1),
          (5, 6, 48, '8', 1), (12, 13, 43, '5', 3), (13, 16, 48, '8', 3)]
    cands = AR.arp_expr_candidates(song, ev)
    assert cands == [(1, 'slide'), (2, 'slide'), (3, 'hopo'), (3, 'slide'), (5, 'slide'), (7, 'slide')]
    # 13 -> 16 lasts three pulses after a one-pulse note: 2.5 + 1 + 0.5; the hopo 3.0 + 0.5; a plain slide 2.5 + 0.5
    assert AR.arp_expr_score(song, ev, 7, 'slide') == 4.0
    assert AR.arp_expr_score(song, ev, 3, 'hopo') == 3.5
    assert AR.arp_expr_score(song, ev, 4, 'slide') == 2.5 + 1.0 + 0.5      # on the downbeat of bar 1
    assert AR._arp_pick(song, ev, cands, set()) == {7: 'slide', 3: 'hopo'}
    assert AR._arp_pick(song, ev, cands, {0}) == {7: 'slide'}         # a fall-off bar gets nothing else


def test_a_slide_needs_a_beat_note_of_at_least_one_pulse_in_one_chord_region():
    song = ESong((4, 4), 2, [(0, 0, 0, ''), (4, 5, 5, '')])
    h = Fr(1, 2)
    ev = [(0, h, 36, 'R', 0), (h, 1, 43, '5', 0),              # the target starts on the half beat
          (1, 2, 43, '5', 0),                                  # a repeated note
          (2, 3, 43, '5', 0), (3, 3 + h, 48, '8', 0),          # into a half-pulse note: too short
          (3 + h, 4, 36, 'R', 0), (4, 5, 41, 'R', 1)]          # across a chord change: two regions
    assert AR.arp_expr_candidates(song, ev) == []
    assert AR.arp_expr_candidates(song, [(0, 1, 36, 'R', 0), (2, 3, 43, '5', 0)]) == []   # a rest between: no pair


def test_the_fall_off_falls_on_the_last_note_of_a_section_and_of_the_song(monkeypatch):
    song = _expr_song((4, 4), 4, [(0, 5, 5, ''), (8, 7, 7, '')], [0, 2, 4, 6, 8, 12])
    song.section_words = []
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda s: [(0, 'Verse'), (8, 'Chorus')])
    part = AR.build_bass_arp_expr(song)
    falls = [n.start for n in part.notes if n.fall_off]
    # F: the last note before the chorus is 6-8 (two pulses), the song's last one 12-16
    assert falls
    assert set(falls) <= {6, 12}
    assert part.info['fall_offs'] == len(falls)
    assert all(n.fret >= S2B.FALL_OFF_MIN_FRET for n in part.notes if n.fall_off)
    bars = [AR._bar_of(song, part.notes[i].start) for i in _techniques(part)]
    assert len(bars) == len(set(bars))


@pytest.mark.parametrize('short,limit', [(False, 21), (True, 19)])
def test_the_high_expressive_arpeggio_is_an_octave_up_with_the_fold_and_the_short_scale_limit(short, limit):
    # D# in 6/8: R D#3 (51), 5 A#3 (58), 8 D#4 (63), 10 G4 (67): 10 folds at 21 frets, 8 and 10 at 19
    low = AR.build_bass_arp_expr(_expr_song((6, 8), 2, [(0, 3, 3, '')], _eighths(2), short))
    high = AR.build_bass(_expr_song((6, 8), 2, [(0, 3, 3, '')], _eighths(2), short), variant='bass_arp_high_expr')
    top = AR.bass_open()[0] + limit
    assert [n.midi for n in high.notes] == [m + 12 if m + 12 <= top else m for m in pitches(low)]
    assert high.info['folded'] == sum(1 for m in pitches(low) if m + 12 > top) > 0
    assert high.info['max_fret'] == limit >= high.info['highest_fret']
    assert high.info['octave_shift'] == 12
    assert low.info['octave_shift'] == 0
    assert 'max_fret' not in low.info


def test_the_expressive_arpeggios_need_a_stem_and_keep_bass_arp_unchanged(songs):
    for key in ('bass_arp_expr', 'bass_arp_high_expr'):
        assert VR.VARIANTS[key].available(SimpleNamespace(stem_grid=_stem(0))) is True
        assert VR.VARIANTS[key].available(SimpleNamespace(stem_grid=None)) is False
        assert VR.VARIANTS[key].available(object()) is False
    assert 'bass_arp_expr' not in AR.bass_parts(ESong((4, 4), 1, []), cfg=_cfg('bass_arp_expr'))   # no notes: dropped
    before = AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp'))['bass_arp']
    after = AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp', 'bass_arp_expr', 'bass_arp_high_expr'))
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in before.notes] == \
        [(n.start, n.end, n.midi, n.string, n.fret) for n in after['bass_arp'].notes]
    assert before.info == after['bass_arp'].info
    assert not {'bass_arp_expr', 'bass_arp_high_expr'} & set(after)     # no stem: not built
    songs['4/4'].stem_grid = _stem(0, 2)
    try:
        built = AR.bass_parts(songs['4/4'], cfg=_cfg('bass_arp_expr', 'bass_arp_high_expr'))
        assert {'bass_arp_expr', 'bass_arp_high_expr'} <= set(built)
    finally:
        songs['4/4'].stem_grid = None


def test_the_expressive_arpeggio_registry_entries():
    keys = list(VR.of('bass'))
    assert keys.index('bass_arp_expr') == keys.index('bass_arp_high') + 1
    assert keys.index('bass_arp_high_expr') == keys.index('bass_arp_expr') + 1
    low, high = VR.VARIANTS['bass_arp_expr'], VR.VARIANTS['bass_arp_high_expr']
    assert (low.tone, high.tone) == ('bass_round', 'bass_chorus')
    assert low.sections
    assert high.sections
    assert low.intro == {'H': 'Basszus: arpeggio, a felvétel ritmusa, díszített',
                         'E': "Bass: arpeggio, the recording's rhythm, expressive",
                         'X': 'Bass: Arpeggio, Rhythmus der Aufnahme, ausdrucksvoll'}
    assert high.intro == {'H': 'Basszus: arpeggio, magas oktáv, díszített', 'E': 'Bass: arpeggio, high octave, expressive',
                          'X': 'Bass: Arpeggio, hohe Oktave, ausdrucksvoll'}
    assert AR.BASS_VARIANTS['bass_arp_expr'] == (-12, False, False, False)
    assert AR.BASS_VARIANTS['bass_arp_high_expr'] == (0, False, False, False)
    assert {'bass_arp_expr', 'bass_arp_high_expr'} <= set(AR.NOTES_REQUIRED)
