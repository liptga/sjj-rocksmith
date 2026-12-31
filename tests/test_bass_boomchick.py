"""The two-beat bass (bass_boomchick): root on beat 1, fifth on the middle beat, one-beat notes, built from the chords."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import score2bass as S2B
from conftest import build_score
from sjjrs import arrange as AR
from sjjrs import packages as PK
from sjjrs import variants as VR
from sjjrs.score import SongScore
from test_lead_sheet_song import write_lead


class Song:
    """A minimal song: bars of one meter and chord symbols (start, root pc, bass pc, suffix)."""
    def __init__(self, ts, bars, chords, pickup=None):
        full = Fr(ts[0] * 4, ts[1])
        self.measures, t = [], Fr(0)
        lengths = ([Fr(pickup)] if pickup else []) + [full] * bars
        for i, ln in enumerate(lengths):
            self.measures.append(SimpleNamespace(vidx=i, start=t, end=t + ln, length=ln, ts=ts))
            t += ln
        self.length = t
        self.first_ts = ts
        self.chords = [SimpleNamespace(start=Fr(s), root=r, bass=b, suffix=x, name='?') for s, r, b, x in chords]

    def measure_at(self, q):
        return next((m for m in self.measures if m.start <= q < m.end), self.measures[-1])


def strokes(part):
    return [(n.start, n.end, n.midi) for n in part.notes]


@pytest.fixture(scope='module')
def songs(tmp_path_factory):
    d = tmp_path_factory.mktemp('boomchick')
    mk = lambda n, **kw: SongScore(build_score(d / f'{n:03d}_x.musicxml', **kw), {'title': 'Dal', 'lyric_lines': 2})  # noqa: E731
    return {'4/4': mk(44), '3/4': mk(34, ts='3/4'), '6/8': mk(68, ts='6/8')}


def test_four_four_plays_root_on_beat_1_and_fifth_on_beat_3_one_beat_long(songs):
    part = AR.build_bass(songs['4/4'], variant='bass_boomchick')
    assert part.name == 'bass_boomchick'
    assert part.strings == 4
    assert part.strums == []
    assert part.open == [28, 33, 38, 43]
    # C: C2 (36) and the G below it; G7: G1 (31), its D below would be under the low E: above (38);
    # F/A: the bass A1 (33), the chord root F below it (29); Cmaj7: C2 and the G below
    assert strokes(part) == [(0, 1, 36), (2, 3, 31), (4, 5, 31), (6, 7, 38), (8, 9, 33), (10, 11, 29),
                             (12, 13, 36), (14, 15, 31)]
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    frets = S2B.assign_frets([n.midi for n in part.notes], AR.bass_open(), 17, narrow_below=S2B.LONG_SCALE_NARROW_BELOW)
    assert [(4 - st, fr) for st, fr in frets] == [(n.string, n.fret) for n in part.notes]
    assert part.info == {'notes': 8, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 8, 'drop_d': False,
                         'fifths_below': 3, 'highest_fret': max(n.fret for n in part.notes)}


def test_three_four_plays_beat_1_only_alternating_root_and_fifth_while_the_chord_lasts(songs):
    assert [(n.start, n.end) for n in AR.build_bass_boomchick(songs['3/4']).notes] == [(0, 1), (3, 4), (6, 7), (9, 10)]
    song = Song((3, 4), 4, [(0, 0, 0, ''), (9, 7, 7, '')])          # C over three bars, then G
    assert strokes(AR.build_bass_boomchick(song)) == [(0, 1, 36), (3, 4, 31), (6, 7, 36), (9, 10, 31)]


def test_three_two_and_nine_eight_count_three_beats():
    assert [n.start for n in AR.build_bass_boomchick(Song((3, 2), 2, [(0, 0, 0, '')])).notes] == [0, 6]
    nine = AR.build_bass_boomchick(Song((9, 8), 2, [(0, 0, 0, '')]))
    assert strokes(nine) == [(0, Fr(3, 2), 36), (Fr(9, 2), 6, 31)]


def test_six_eight_plays_root_and_fifth_on_the_two_pulses(songs):
    part = AR.build_bass_boomchick(songs['6/8'])
    assert strokes(part)[:2] == [(0, Fr(3, 2), 36), (Fr(3, 2), 3, 31)]
    assert len(part.notes) == 8


@pytest.mark.parametrize('ts,second', [((2, 2), 2), ((2, 4), 1), ((4, 2), 4), ((6, 4), 3)])
def test_even_meters_put_the_fifth_on_the_middle_beat(ts, second):
    part = AR.build_bass_boomchick(Song(ts, 1, [(0, 0, 0, '')]))
    assert strokes(part) == [(0, 1, 36), (second, second + 1, 31)]


def test_other_odd_meters_play_the_root_on_beat_1_only():
    assert strokes(AR.build_bass_boomchick(Song((5, 4), 2, [(0, 0, 0, '')]))) == [(0, 1, 36), (5, 6, 36)]


def test_a_slash_chord_plays_its_bass_then_the_chord_root():
    part = AR.build_bass_boomchick(Song((4, 4), 1, [(0, 7, 11, '')]))          # G/B: B1 (35), the root G below (31)
    assert strokes(part) == [(0, 1, 35), (2, 3, 31)]


def test_the_fifth_goes_above_at_the_bottom_of_the_register():
    low = AR.build_bass_boomchick(Song((4, 4), 1, [(0, 4, 4, '')]))           # E1: the B below would be B0
    assert strokes(low) == [(0, 1, 28), (2, 3, 35)]
    assert low.info['fifths_below'] == 0
    high = AR.build_bass_boomchick(Song((4, 4), 1, [(0, 3, 3, '')]))          # D#2 (39): its A# below (34)
    assert strokes(high) == [(0, 1, 39), (2, 3, 34)]
    assert high.info['fifths_below'] == 1


def test_a_mid_bar_chord_change_starts_with_the_root_and_notes_stay_in_their_region():
    song = Song((4, 4), 2, [(0, 0, 0, ''), (1, 7, 7, ''), (Fr(13, 2), 5, 5, '')])
    # C for one beat; G from beat 2: root at once, the fifth on beat 3, root and fifth in the next bar, its fifth cut
    # at the half beat 6.5 where F starts (off the grid, still a region start: the root at once)
    assert strokes(AR.build_bass_boomchick(song)) == [(0, 1, 36), (1, 2, 31), (2, 3, 38), (4, 5, 31),
                                                       (6, Fr(13, 2), 38), (Fr(13, 2), Fr(15, 2), 29)]


def test_a_pickup_bar_counts_from_its_end():
    song = Song((4, 4), 1, [(0, 0, 0, '')], pickup=2)                       # beats 3 and 4 of a bar: beat 3 is the fifth
    assert strokes(AR.build_bass_boomchick(song)) == [(0, 1, 36), (2, 3, 36), (4, 5, 31)]


def test_a_lead_sheet_gets_the_two_beat_bass(tmp_path):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    part = AR.build_bass_boomchick(lead)
    assert [n.midi for n in part.notes] == [36, 31, 31, 38, 33, 29, 36, 31]


def test_no_chords_no_notes_and_left_out_of_the_bass_parts(songs):
    part = AR.build_bass_boomchick(Song((4, 4), 1, []))
    assert part.notes == []
    assert part.info['highest_fret'] == 0
    cfg = {'packages': [{'id': 'p', 'lead': [], 'rhythm': [], 'bass': [PK.entry('bass_boomchick')]}]}
    assert 'bass_boomchick' not in AR.bass_parts(Song((4, 4), 1, []), cfg=cfg)
    assert AR.bass_parts(songs['4/4'], cfg=cfg)['bass_boomchick'].info['slot'] == 'main'


def test_the_registry_entry():
    v = VR.VARIANTS['bass_boomchick']
    assert v.instrument == 'bass'
    assert v.tone == 'bass_twobeat'
    assert v.bass == VR.VARIANTS['bass_walk'].bass
    assert v.intro == {'H': 'Basszus: alaphang-kvint', 'E': 'Bass: two-beat', 'X': 'Bass: Wechselbass'}
    assert v.sections                                                       # every new variant splits the sections
    assert AR.BASS_VARIANTS['bass_boomchick'] == (-12, False, False, False)
