"""The eighth-note basses built from the chord symbols: bass_eighths (the root in
steady eighths), bass_octaves (root and octave alternating) and bass_slap (bass_octaves slapped and popped), plus the
octave shape of the fret search; and bass_bossa (the bossa nova figure of root and fifth);
bass_bossa_expr (its chromatic approach notes and slides) and
bass_octaves_expr (ghost octaves, approaches, line-end fills, the slide into the one, the fall-off) and
bass_slap_expr (the funk slap groove, fills, the third hammer-on)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import numpy as np
import pytest

import check_rs
import score2bass as S2B
from conftest import build_score, make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import rsxml
from sjjrs import variants as VR
from sjjrs.score import SongScore
from test_bass_boomchick import Song

C_G7_FA = [(0, 0, 0, ''), (4, 7, 7, '7'), (8, 5, 9, '')]           # C | G7 | F/A, one bar each


def line(part):
    return [(n.start, n.end, n.midi) for n in part.notes]


# ---- bass_eighths ----

def test_four_four_bar_has_eight_root_eighths():
    part = AR.build_bass(Song((4, 4), 3, C_G7_FA), variant='bass_eighths')
    assert part.name == 'bass_eighths'
    assert part.strings == 4
    assert part.strums == []
    assert part.open == [28, 33, 38, 43]
    assert [n.start for n in part.notes] == [Fr(k, 2) for k in range(24)]
    assert all(n.end - n.start == Fr(1, 2) for n in part.notes)            # each note lasts its eighth
    # C2, G1, and the bass of the slash chord F/A: A1 (not F)
    assert [n.midi for n in part.notes] == [36] * 8 + [31] * 8 + [33] * 8
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    assert all(n.string <= 1 for n in part.notes)                           # on the E and A strings
    assert part.info == {'notes': 24, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 24, 'drop_d': False,
                         'regions': 3, 'highest_fret': 3}


def test_six_eight_bar_has_six_eighths():
    part = AR.build_bass_eighths(Song((6, 8), 2, [(0, 0, 0, '')]))
    assert [n.start for n in part.notes] == [Fr(k, 2) for k in range(12)]
    assert part.notes[-1].end == 6


def test_region_cuts_and_short_regions(monkeypatch):
    # a chord change in mid-bar (beat 3) and one on the last eighth of the bar
    part = AR.build_bass_eighths(Song((4, 4), 1, [(0, 0, 0, ''), (2, 7, 7, ''), (Fr(7, 2), 5, 5, '')]))
    assert line(part) == [(Fr(k, 2), Fr(k + 1, 2), 36) for k in range(4)] + \
        [(Fr(k, 2), Fr(k + 1, 2), 31) for k in range(4, 7)] + [(Fr(7, 2), 4, 29)]
    assert part.info['regions'] == 3
    # a region shorter than an eighth gets one note (chord_timeline merges such regions; a hand-made timeline here)
    spec = lambda r: SimpleNamespace(root=r, bass=r, tones={r, (r + 4) % 12, (r + 7) % 12}, minor=False)  # noqa: E731
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [(0, Fr(1, 4), spec(0), None),
                                                                    (Fr(1, 4), 4, spec(7), None)])
    got, regions = AR.eighth_line(Song((4, 4), 1, [(0, 0, 0, '')]))
    assert regions == 2
    assert got[0] == (0, Fr(1, 4), 36)
    # the next region starts off the grid: its first eighth point (1/2) is too close and is skipped, as in _arp_steps
    assert got[1] == (Fr(1, 4), 1, 31)
    assert [t for t, _, _ in got[2:]] == [Fr(k, 2) for k in range(2, 8)]


def test_pickup_bar_counts_from_its_end():
    part = AR.build_bass_eighths(Song((4, 4), 1, [(0, 0, 0, '')], pickup=1))
    assert [n.start for n in part.notes] == [0, Fr(1, 2)] + [1 + Fr(k, 2) for k in range(8)]


def test_nothing_below_the_low_e_and_no_overlap():
    for root in range(12):
        for key in ('bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap', 'bass_slap_expr', 'bass_bossa',
                    'bass_bossa_expr'):
            part = AR.build_bass(Song((4, 4), 2, [(0, root, root, ''), (6, (root + 5) % 12, (root + 5) % 12, '')]),
                                 variant=key)
            assert min(n.midi for n in part.notes) >= 28
            assert max(n.midi for n in part.notes) <= 28 + 11 + (12 if key != 'bass_eighths' else 0)
            assert all(a.end <= b.start for a, b in zip(part.notes, part.notes[1:]))
            assert all(n.fret <= 17 for n in part.notes)


def test_a_song_without_chords_has_no_part(tmp_path):
    song = SongScore(build_score(tmp_path / '001_x.musicxml'), {'title': 'Dal', 'lyric_lines': 2})
    song.chords = []
    for key in ('bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap', 'bass_slap_expr', 'bass_bossa',
                'bass_bossa_expr'):
        assert AR.build_bass(song, variant=key).notes == []
        assert key in AR.NOTES_REQUIRED
        assert AR._keep_bass(song, 17, key, AR.build_bass(song, variant=key)) is False


# ---- bass_octaves ----

def test_root_and_octave_alternate_restarting_at_regions_and_bars():
    part = AR.build_bass(Song((4, 4), 2, [(0, 0, 0, ''), (Fr(5, 2), 7, 7, '')]), variant='bass_octaves')
    assert part.name == 'bass_octaves'
    roles = ['R' if n.midi in (36, 31) else '8' for n in part.notes]
    # C: R 8 R 8 R; G from the 'and' of beat 3: R 8 R, bar 2 starts again on R
    assert roles == list('R8R8R') + list('R8R') + list('R8R8R8R8')
    assert all(b.midi == a.midi + 12 for a, b in zip(part.notes, part.notes[1:]) if (a.midi, b.midi) in ((36, 48), (31, 43)))
    assert {n.midi for n in part.notes} == {36, 48, 31, 43}
    assert part.info['octaves'] == 2 + 1 + 4
    assert part.info['regions'] == 2


def test_octave_pair_is_two_strings_and_two_frets_up():
    part = AR.build_bass_octaves(Song((4, 4), 3, C_G7_FA))
    pairs = [(a, b) for a, b in zip(part.notes, part.notes[1:]) if b.midi == a.midi + 12]
    assert pairs
    for a, b in pairs:
        if a.fret:                                     # a fretted root: the octave shape
            assert (b.string - a.string, b.fret - a.fret) == (2, 2)
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)


def test_octave_shape_reward_only_when_asked():
    assert S2B.is_octave_shape((4, 3), (2, 5))
    assert S2B.is_octave_shape((2, 5), (4, 3))       # (string 1 = G, fret)
    assert not S2B.is_octave_shape((4, 3), (1, 0))
    assert not S2B.is_octave_shape((4, 3), (3, 5))
    pitches = [31, 43] * 4                              # G1 and G2: G2 is the open G string without the reward
    plain = S2B.assign_frets(pitches, AR.bass_open(), 17)
    steered = S2B.assign_frets(pitches, AR.bass_open(), 17, octaves=[False] + [True] * 7)
    assert plain[:2] == [(4, 3), (1, 0)]
    assert steered[:2] == [(4, 3), (2, 5)]


# ---- bass_slap ----

def test_slap_on_roots_pop_on_octaves_in_the_thumb_and_pop_position():
    for root in range(12):
        song = Song((4, 4), 2, [(0, root, root, ''), (6, (root + 7) % 12, (root + 7) % 12, '7')])
        octaves = AR.build_bass_octaves(song)
        part = AR.build_bass(song, variant='bass_slap')
        assert part.name == 'bass_slap'
        # bass_octaves' notes (no sixteenths in 4/4), the root slapped, the octave popped
        assert line(part) == line(octaves)
        for a, b in zip(octaves.notes, part.notes):
            octave = b.midi != a.midi or a.midi >= 40
            assert (b.slap, b.pop) == (not octave, octave)
        for n in part.notes:
            assert part.open[n.string] + n.fret == n.midi
            assert n.fret <= 12
            assert n.string in ((0, 1) if n.slap else (2, 3))                    # thumb on E / A, pop on D / G
        for a, b in zip(part.notes, part.notes[1:]):
            if b.pop:
                assert (b.string - a.string, b.fret - a.fret, b.midi - a.midi) == (2, 2, 12)
        assert part.info['plain'] == 0
        assert part.info['slaps'] + part.info['pops'] == len(part.notes)
        assert part.info['pops'] == part.info['octaves'] == octaves.info['octaves']
        assert part.info['highest_fret'] == max(n.fret for n in part.notes) <= 8


def test_slap_position():
    assert AR.slap_position(28) == (28, ((0, 0), (2, 2)))                  # open E, octave on D fret 2
    assert AR.slap_position(32) == (32, ((0, 4), (2, 6)))
    assert AR.slap_position(33) == (33, ((1, 0), (3, 2)))                  # from A up: on the A string
    assert AR.slap_position(40) == (40, ((1, 7), (3, 9)))                  # fret 7 of the A string: kept
    assert AR.slap_position(41) == (29, ((0, 1), (2, 3)))                  # above it: an octave down
    assert AR.slap_position(27) is None                                     # below the low E
    # above fret 7 of the A string with no lower octave on the bass (an odd tuning, A a whole tone above E): plain
    assert AR.slap_position(50, [40, 42, 47, 52]) is None
    # the octave would pass the 12th fret (an odd tuning, an octave between the two low strings)
    assert AR.slap_position(43, [20, 32, 37, 42]) is None


def test_unplayable_roots_stay_plain(monkeypatch):
    monkeypatch.setattr(AR, 'slap_position', lambda root, open_strings=None: None if root == 31 else
                        (root, ((0, root - 28), (2, root - 26))))
    song = Song((4, 4), 3, C_G7_FA)
    part = AR.build_bass_slap(song)
    octaves = AR.build_bass_octaves(song)
    plain = [(a, b) for a, b in zip(octaves.notes, part.notes) if not b.slap and not b.pop]
    assert len(plain) == part.info['plain'] == 8                           # the G7 bar, roots and octaves
    assert all((a.string, a.fret, a.midi) == (b.string, b.fret, b.midi) for a, b in plain)   # bass_octaves' fingering
    assert {b.midi for _, b in plain} == {31, 43}


# ---- bass_bossa ----

def test_bossa_figure_in_four_four():
    part = AR.build_bass(Song((4, 4), 2, [(0, 0, 0, '')]), variant='bass_bossa')
    assert part.name == 'bass_bossa'
    assert part.strums == []
    assert part.open == [28, 33, 38, 43]
    # R . . 5 5 . . R: root a dotted quarter, the fifth (G1, below C2) an eighth, the fifth again a dotted quarter, the
    # root on the last eighth leading into the next bar
    bar = [(0, Fr(3, 2), 36), (Fr(3, 2), 2, 31), (2, Fr(7, 2), 31), (Fr(7, 2), 4, 36)]
    assert line(part) == bar + [(s + 4, e + 4, m) for s, e, m in bar]
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    assert part.info == {'notes': 8, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 8, 'drop_d': False,
                         'figures': 2, 'restarts': 0, 'fifths_below': 4, 'highest_fret': 3}


def test_bossa_figure_in_other_meters():
    assert line(AR.build_bass_bossa(Song((2, 2), 1, [(0, 0, 0, '')]))) == \
        [(0, Fr(3, 2), 36), (Fr(3, 2), 2, 31), (2, Fr(7, 2), 31), (Fr(7, 2), 4, 36)]      # the half note as the beat
    assert line(AR.build_bass_bossa(Song((3, 4), 2, [(0, 0, 0, '')]))) == \
        [(0, Fr(3, 2), 36), (Fr(3, 2), 3, 31), (3, Fr(9, 2), 36), (Fr(9, 2), 6, 31)]     # R on 1, the fifth on 2-and
    assert line(AR.build_bass_bossa(Song((6, 8), 2, [(0, 0, 0, '')]))) == \
        [(0, Fr(3, 2), 36), (Fr(3, 2), 3, 31), (3, Fr(9, 2), 36), (Fr(9, 2), 6, 31)]     # R and 5 on the pulses
    assert [m for *_x, m in line(AR.build_bass_bossa(Song((12, 8), 1, [(0, 0, 0, '')])))] == [36, 31, 36, 31]
    assert line(AR.build_bass_bossa(Song((2, 4), 2, [(0, 0, 0, '')]))) == [(0, 2, 36), (2, 4, 36)]   # R per bar
    assert line(AR.build_bass_bossa(Song((5, 4), 1, [(0, 0, 0, '')]))) == [(0, 5, 36)]


def test_mid_bar_chord_change_restarts_the_figure():
    part = AR.build_bass_bossa(Song((4, 4), 2, [(0, 0, 0, ''), (2, 7, 7, ''), (4, 4, 4, '')]))
    # C until beat 3 (its figure cut there), G from beat 3: R first again (G1), its fifth D above (D1 is below the low E)
    assert line(part)[:4] == [(0, Fr(3, 2), 36), (Fr(3, 2), 2, 31), (2, Fr(7, 2), 31), (Fr(7, 2), 4, 38)]
    # E in bar 2: the root E1, its fifth B above (B0 is below the low E)
    assert [m for *_x, m in line(part)[4:]] == [28, 35, 35, 28]
    assert part.info['figures'] == 3
    assert part.info['restarts'] == 1
    assert part.info['fifths_below'] == 1
    # a pickup bar shorter than the dotted quarter is just the root
    assert line(AR.build_bass_bossa(Song((4, 4), 1, [(0, 0, 0, '')], pickup=1)))[0] == (0, 1, 36)


def test_bossa_fifth_below_the_root_while_on_the_bass():
    for root in range(12):
        part = AR.build_bass_bossa(Song((4, 4), 1, [(0, root, root, '')]))
        r, f = part.notes[0].midi, part.notes[1].midi
        assert (f - r) % 12 == 7
        assert f >= 28
        assert f == (r - 5 if r - 5 >= 28 else r + 7)


# ---- bass_bossa_expr ----

def _bossa_pair(song):
    return AR.build_bass_bossa(song), AR.build_bass(song, variant='bass_bossa_expr')


def test_bossa_expr_approach_in_four_four_only_at_bar_line_changes():
    plain, part = _bossa_pair(Song((4, 4), 4, C_G7_FA + [(12, 5, 9, '')]))   # C | G7 | F/A | F/A (same bass note)
    assert part.name == 'bass_bossa_expr'
    assert part.strums == []
    assert [(s, e) for s, e, _m in line(part)] == [(s, e) for s, e, _m in line(plain)]
    changed = {k: (a.midi, b.midi) for k, (a, b) in enumerate(zip(plain.notes, part.notes)) if a.midi != b.midi}
    # the root on the last eighth of bar 1 leads down into G1 from above (G#1), of bar 2 up into A1 from below (G#1);
    # bar 3 -> bar 4 keeps the bass note A: no approach
    assert changed == {3: (36, 32), 7: (31, 32)}
    assert part.notes[3].start == Fr(7, 2)
    assert part.notes[7].start == Fr(15, 2)
    assert part.info['approaches'] == 2
    assert part.info['fifths_below'] == plain.info['fifths_below']
    assert {k: v for k, v in part.info.items() if k not in ('approaches', 'slides', 'highest_fret')} == \
        {k: v for k, v in plain.info.items() if k != 'highest_fret'}
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    assert not any(n.vibrato or n.fall_off or n.legato or n.harmonic for n in part.notes)


def test_bossa_expr_approach_in_other_meters():
    _plain, part = _bossa_pair(Song((3, 4), 2, [(0, 0, 0, ''), (3, 7, 7, '')]))
    assert line(part)[1] == (Fr(3, 2), 3, 32)                     # 3/4: the fifth on the 'and' of 2, above G1
    _plain, part = _bossa_pair(Song((6, 8), 2, [(0, 7, 7, ''), (3, 9, 9, '')]))
    assert line(part)[1] == (Fr(3, 2), 3, 32)                     # 6/8: the last pulse's note, below A1
    _plain, part = _bossa_pair(Song((2, 2), 2, [(0, 0, 0, ''), (4, 2, 2, '')]))
    assert line(part)[3] == (Fr(7, 2), 4, 37)                     # 2/2: the last eighth of the half-note beat, below D2
    plain, part = _bossa_pair(Song((2, 4), 2, [(0, 0, 0, ''), (2, 7, 7, '')]))
    assert line(part) == line(plain)
    assert part.info['approaches'] == 0   # one note per bar: nothing to replace


def test_bossa_expr_no_approach_before_a_mid_bar_change():
    plain, part = _bossa_pair(Song((4, 4), 2, [(0, 0, 0, ''), (2, 7, 7, ''), (4, 4, 4, '')]))
    # C -> G inside bar 1 restarts the figure (no approach); G -> E at the bar line: G's last note leads into E1 (F1)
    assert [m for *_x, m in line(part)] == [m for *_x, m in line(plain)][:3] + [29] + [m for *_x, m in line(plain)][4:]
    assert part.info['approaches'] == 1


def test_bossa_expr_slides_are_rare_and_ascending():
    chords = [(4 * k, 0 if k % 2 == 0 else 2, 0 if k % 2 == 0 else 2, '') for k in range(16)]    # C | D | C | D ...
    _plain, part = _bossa_pair(Song((4, 4), 16, chords))
    assert part.info['approaches'] == 15
    slides = [i for i, n in enumerate(part.notes) if n.slide]
    assert part.info['slides'] == len(slides) >= 2
    bars = [int(part.notes[i - 1].start // 4) for i in slides]
    assert all(b - a >= AR.BOSSA_SLIDE_MIN_GAP for a, b in zip(bars, bars[1:]))
    for i in slides:                                              # C# -> D, one fret up on one string
        a, b = part.notes[i - 1], part.notes[i]
        assert (a.midi, b.midi) == (37, 38)
        assert a.string == b.string
        assert b.fret - a.fret == 1
        assert b.start % 4 == 0


def test_bossa_expr_without_chords_falls_back_to_nothing():
    part = AR.build_bass_bossa_expr(Song((4, 4), 2, []))
    assert part.notes == []
    assert part.info['approaches'] == 0
    assert part.info['slides'] == 0


# ---- bass_octaves_expr ----

class MelSong(Song):
    """Song with printed lines (one per two bars unless given), a melody [(start, end, midi)] and a tempo."""
    def __init__(self, ts, bars, chords, melody=(), lines=None, beat_seconds=None):
        super().__init__(ts, bars, chords)
        full = Fr(ts[0] * 4, ts[1])
        self.lines = lines or [(2 * k * full, min(2 * (k + 1), bars) * full) for k in range((bars + 1) // 2)]
        self.rh_events = [SimpleNamespace(start=Fr(a), end=Fr(b), pitches=[m]) for a, b, m in melody]
        self.beat_seconds = beat_seconds


def _oct_expr(song):
    return AR.build_bass(song, variant='bass_octaves_expr')


def _held(bars, pitch=64):
    return [(4 * k, 4 * k + 4, pitch) for k in range(bars)]


def test_octaves_expr_line_end_fill_where_the_melody_holds():
    song = MelSong((4, 4), 4, [(0, 0, 0, ''), (8, 5, 5, '')], melody=_held(4))      # C C | F F, lines of two bars
    part = _oct_expr(song)
    assert part.name == 'bass_octaves_expr'
    assert part.strums == []
    # bar 2 ends line 1: the last beat runs octave, fifth, third of C down to the approach into F1 (F#1, above)
    assert [(n.start, n.midi) for n in part.notes if 7 <= n.start < 8] == \
        [(7, 48), (Fr(29, 4), 43), (Fr(15, 2), 40), (Fr(31, 4), 30)]
    assert part.info['fills'] == 1
    assert part.info['passing'] == 0
    assert part.info['approaches'] == 0                         # the only change is the fill's
    assert [n.midi for n in part.notes if n.start < 7 and not n.mute] == [36, 48] * 7
    assert part.info['ghosts'] == 1
    assert [n.start for n in part.notes if n.mute] == [Fr(27, 4)]   # bar 2, 2nd half
    assert all(part.open[n.string] + n.fret == n.midi for n in part.notes)
    # F -> C: the approach B1 lies below F's chord tones (only C2 between): the fill falls back to eighths
    f = SimpleNamespace(root=5, bass=5, tones={5, 9, 0})
    assert AR.funk_fill(song, f, 29, 36, 7, 8, [], True) is None
    assert AR.funk_fill(song, f, 29, 36, 7, 8, [], False) == ([(7, Fr(15, 2), 41), (Fr(15, 2), 8, 35)], 0)


def test_octaves_expr_no_fill_while_the_melody_moves():
    quarters = [(k, k + 1, 64 + k % 3) for k in range(16)]
    part = _oct_expr(MelSong((4, 4), 4, [(0, 0, 0, ''), (4, 5, 5, ''), (8, 0, 0, ''), (12, 5, 5, '')], melody=quarters))
    assert part.info['fills'] == 0
    plain = AR.build_bass_octaves(MelSong((4, 4), 4, [(0, 0, 0, ''), (4, 5, 5, ''), (8, 0, 0, ''), (12, 5, 5, '')]))
    assert len(part.notes) <= len(plain.notes) + 4
    assert part.info['approaches'] == 1   # C -> F, then F -> C skipped


def test_funk_fill_chord_tones_on_strong_sixteenths_passing_tones_on_weak():
    g, g7 = SimpleNamespace(root=7, bass=7, tones={7, 11, 2}), SimpleNamespace(root=7, bass=7, tones={7, 11, 2, 5})
    song = MelSong((4, 4), 2, [(0, 7, 7, '')])
    # G -> C: the minor seventh passes on the weak sixteenth (F, in the key of C), the fifth on the eighth
    assert AR.funk_fill(song, g, 31, 36, 3, 4, [], True) == ([(3, Fr(13, 4), 43), (Fr(13, 4), Fr(7, 2), 41),
                                                               (Fr(7, 2), Fr(15, 4), 38), (Fr(15, 4), 4, 35)], 1)
    # a printed G7 has the seventh as a chord tone: no passing tone
    assert AR.funk_fill(song, g7, 31, 36, 3, 4, [], True)[1] == 0
    # the melody's E sounding then is a half step from F: no passing tone, and the chord tones do not fill the slots
    mel = [(0, 4, 64)]
    assert AR.funk_fill(song, g, 31, 36, 3, 4, mel, True) is None
    assert AR.funk_fill(song, g, 31, 36, 3, 4, mel, False) == ([(3, Fr(7, 2), 43), (Fr(7, 2), 4, 35)], 0)
    assert AR.melody_clash(mel, 3, 41)
    assert not AR.melody_clash(mel, 3, 43)
    assert not AR.melody_clash(mel, 5, 41)
    assert AR.funk_fill(song, g, 31, 36, 3, Fr(13, 4), [], True) is None          # one slot: no fill


def test_melody_rests_and_line_end_windows():
    song = MelSong((3, 4), 4, [(0, 0, 0, '')], lines=[(0, 6), (6, 12)])
    assert AR.line_end_windows(song) == [(5, 6), (11, 12)]
    assert AR.melody_rests(song, [], 5, 6)
    assert AR.melody_rests(song, [(3, 6, 60)], 5, 6)                 # held for three pulses
    assert not AR.melody_rests(song, [(5, 6, 60)], 5, 6)             # a one-pulse note starting there moves
    assert not AR.melody_rests(song, [(4, 5.5, 60), (5.5, 6, 62)], 5, 6)
    assert AR.line_end_windows(MelSong((6, 8), 2, [(0, 0, 0, '')], lines=[(0, 6)])) == [(Fr(9, 2), 6)]


def test_octaves_expr_tempo_rule():
    chords = [(4 * k, 0, 0, '') for k in range(4)]
    slow = _oct_expr(MelSong((4, 4), 4, chords, melody=_held(4), beat_seconds=0.6))
    fast = _oct_expr(MelSong((4, 4), 4, chords, melody=_held(4), beat_seconds=0.4))   # sixteenth 0.1 s
    assert AR.sixteenth_seconds(MelSong((4, 4), 1, chords, beat_seconds=0.4), 0) == pytest.approx(0.1)
    assert AR.sixteenths_fit(MelSong((4, 4), 1, chords), 0)
    assert slow.info['ghosts'] > 0
    assert fast.info['ghosts'] == 0
    assert {n.end - n.start for n in fast.notes[:-1]} <= {Fr(1, 2)}            # fills and all in eighths
    assert fast.info['fills'] == 1
    assert slow.info['fills'] == 1


def test_octaves_expr_ghosts_in_every_second_bar_second_half():
    chords = [(4 * k, 2, 2, '') for k in range(6)]
    quarters = [(k, k + 1, 66 + k % 2) for k in range(24)]                     # moving melody: no fills
    part = _oct_expr(MelSong((4, 4), 6, chords, melody=quarters))
    dead = [n for n in part.notes if n.mute]
    # bars 2 and 4 (bar 6 is the held end); bar 2's last octave carries the grace of the slide into line 2
    assert part.info['ghosts'] == len(dead) == 3
    assert part.info['slides'] == 1
    for n in dead:
        assert int(n.start // 4) % 2 == 1
        assert n.start % 4 >= 2
        assert n.end - n.start == Fr(1, 4)
        before = part.notes[part.notes.index(n) - 1]
        assert before.midi == n.midi == 50
        assert before.end == n.start
        assert not before.mute


def test_octaves_expr_approaches_are_sparse():
    chords = [(4 * k, 0 if k % 2 == 0 else 2, 0 if k % 2 == 0 else 2, '') for k in range(12)]
    quarters = [(k, k + 1, 64 + k % 2) for k in range(48)]
    part = _oct_expr(MelSong((4, 4), 12, chords, melody=quarters))
    approach = [n for n in part.notes if n.midi in (37, 39) and n.start % 4 == Fr(7, 2)]
    assert part.info['approaches'] == len(approach) == 5
    bars = [int(n.start // 4) for n in approach]
    assert all(b - a >= 2 for a, b in zip(bars, bars[1:]))


def test_octaves_expr_slide_into_the_one_and_fall_off():
    chords = [(4 * k, 2, 2, '') for k in range(4)]
    quarters = [(k, k + 1, 66 + k % 2) for k in range(16)]
    part = _oct_expr(MelSong((4, 4), 4, chords, melody=quarters))
    slides = [i for i, n in enumerate(part.notes) if n.slide]
    assert part.info['slides'] == len(slides) == 1                             # one section: at most one
    grace, target = part.notes[slides[0] - 1], part.notes[slides[0]]
    assert target.start == 8
    assert (grace.start, grace.end) == (Fr(31, 4), 8)  # line 2's first root
    assert (grace.midi, target.midi) == (36, 38)
    assert grace.string == target.string
    assert target.fret - grace.fret == 2
    assert part.notes[slides[0] - 2].end == grace.start
    last = part.notes[-1]
    assert (last.start, last.end, last.midi) == (12, 16, 38)
    assert last.fall_off
    assert last.fret >= 3
    assert part.info['fall_offs'] == 1
    low = _oct_expr(MelSong((4, 4), 2, [(0, 5, 5, '')], melody=quarters))      # F1 cannot fall off: its octave does
    assert low.notes[-1].midi == 41
    assert low.notes[-1].fall_off


def test_octaves_expr_keeps_bass_octaves_elsewhere():
    chords = [(0, 0, 0, ''), (4, 7, 7, '7'), (8, 5, 9, ''), (12, 0, 0, '')]
    quarters = [(k, k + 1, 64 + k % 2) for k in range(16)]
    song = MelSong((4, 4), 4, chords, melody=quarters, beat_seconds=0.4)
    plain, part = AR.build_bass_octaves(song), _oct_expr(song)
    assert plain.name == 'bass_octaves'
    assert not any(n.mute or n.slide or n.fall_off for n in plain.notes)
    keep = {(n.start, n.midi) for n in plain.notes if n.start < 12}
    got = {(n.start, n.midi) for n in part.notes if n.start < 12}
    assert len(keep - got) <= part.info['approaches'] + part.info['slides']
    assert set(plain.info) < set(part.info)
    assert AR.build_bass_octaves_expr(Song((4, 4), 2, [])).notes == []


def test_octaves_expr_xml_has_dead_notes(song, tmp_path):
    part = AR.build_bass(song, variant='bass_octaves_expr')
    tl = rsxml.Timeline(song, make_plan(song))
    xml = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass')
    assert (xml.count('mute="1"') > 0) == (part.info['ghosts'] > 0)


# ---- registry, XML, audio ----

def test_registry_entries():
    keys = list(VR.of('bass'))
    assert keys.index('bass_eighths') == keys.index('bass_boomchick') + 1
    assert keys.index('bass_octaves') == keys.index('bass_eighths') + 1
    assert keys.index('bass_octaves_expr') == keys.index('bass_octaves') + 1
    assert keys.index('bass_slap') == keys.index('bass_octaves_expr') + 1
    assert keys.index('bass_slap_expr') == keys.index('bass_slap') + 1
    assert keys.index('bass_bossa') == keys.index('bass_slap_expr') + 1
    assert keys.index('bass_bossa_expr') == keys.index('bass_bossa') + 1
    for key, tone, h in (('bass_eighths', 'bass_pick', 'Basszus: alaphang nyolcadokban'),
                         ('bass_octaves', 'bass_default', 'Basszus: oktávok'),
                         ('bass_octaves_expr', 'bass_default', 'Basszus: oktávok, díszített'),
                         ('bass_slap', 'bass_round', 'Basszus: slap és pop'),
                         ('bass_slap_expr', 'bass_round', 'Basszus: funk slap'),
                         ('bass_bossa', 'bass_mellow', 'Basszus: bossa nova'),
                         ('bass_bossa_expr', 'bass_mellow', 'Basszus: bossa nova, díszített')):
        v = VR.VARIANTS[key]
        assert v.sections
        assert v.tone == tone
        assert v.intro['H'] == h
        assert v.bass == (-12, False, False, False) == AR.BASS_VARIANTS[key]


@pytest.mark.parametrize('key', ['bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap', 'bass_slap_expr',
                                 'bass_bossa', 'bass_bossa_expr'])
def test_xml_passes_check_rs_and_audio_renders(song, tmp_path, key):
    part = AR.build_bass(song, variant=key)
    assert part.notes
    assert all(a.end <= b.start for a, b in zip(part.notes, part.notes[1:]))
    tl = rsxml.Timeline(song, make_plan(song))
    out = AU.synth_part(part, tl, 22050)
    t0 = float(tl.plan.time_at(0))
    assert np.abs(out[int((t0 + 0.02) * 22050):int((t0 + 0.2) * 22050)]).max() > 0.01
    p = tmp_path / f'001_{key}.xml'
    p.write_text(rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_slap_xml_has_slap_and_pluck_and_counts_slap_pop(song, tmp_path):
    part = AR.build_bass(song, variant='bass_slap')
    tl = rsxml.Timeline(song, make_plan(song))
    xml = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass')
    assert 'slap="1"' in xml
    assert 'pluck="1"' in xml
    assert xml.count('slap="1"') >= part.info['slaps'] > 0
    assert xml.count('pluck="1"') >= part.info['pops'] > 0
    assert 'slapPop="1"' in xml
    for key in ('bass_eighths', 'bass_octaves'):
        other = rsxml.instrument_xml(AR.build_bass(song, variant=key), tl, song, 1, 'Dal', 'Bass', 'bass')
        assert 'slap="1"' not in other
        assert 'pluck="1"' not in other
        assert 'slapPop="0"' in other


# ---- bass_slap_expr ----

def onsets(part, a, b):
    """The notes starting in [a, b) as one symbol per sixteenth: T slapped, x dead, P popped, o other, . none."""
    out = ['.'] * int((b - a) * 4)
    for n in part.notes:
        if a <= n.start < b:
            out[int((n.start - a) * 4)] = 'x' if n.mute else 'P' if n.pop else 'T' if n.slap else 'o'
    return ''.join(out)


def expected(kind, meter, key):
    cells = AR.SLAP_GROOVE[kind][meter]
    cells = cells[key] if meter == 'simple' else cells
    return ''.join(cells).replace('-', '.').replace('A', 'T')


@pytest.mark.parametrize('ts, meter, key', [((4, 4), 'simple', 4), ((3, 4), 'simple', 3), ((2, 4), 'simple', 2),
                                            ((6, 8), 'compound', None)])
def test_slap_expr_pattern_grid_per_meter(ts, meter, key):
    song = Song(ts, 5, [(0, 0, 0, '')])
    part = AR.build_bass(song, variant='bass_slap_expr')
    full = Fr(ts[0] * 4, ts[1])
    assert part.name == 'bass_slap_expr'
    assert part.strums == []
    assert AR.slap_bar_kinds(song) == ['plain'] * 3 + ['busy'] * 2          # one section: plain, then busy
    for bar in range(3):
        assert onsets(part, bar * full, (bar + 1) * full) == expected('plain', meter, key)
    assert onsets(part, 3 * full, 4 * full) == expected('busy', meter, key)
    last = part.notes[-1]
    assert (last.start, last.end) == (4 * full, 5 * full)
    assert last.slap
    assert last.fall_off
    assert part.info['patterns'] == {'plain': 3, 'busy': 2}
    assert part.info['fall_offs'] == 1
    assert part.info['dead_notes'] == sum(n.mute for n in part.notes) > 0
    for n in part.notes:
        assert part.open[n.string] + n.fret == n.midi
        assert n.fret <= AR.SLAP_MAX_FRET
        if n.mute or n.slap:
            assert n.string <= 1 or n is last
        if n.pop:
            assert n.string >= 2
    assert all(a.end <= b.start for a, b in zip(part.notes, part.notes[1:]))


def test_slap_expr_rests_and_at_most_three_notes_a_beat():
    part = AR.build_bass(Song((4, 4), 4, C_G7_FA + [(12, 0, 0, '')]), variant='bass_slap_expr')
    beats = {}
    for n in part.notes:
        beats.setdefault(n.start // 1, []).append(n)
    assert max(len(v) for v in beats.values()) <= 3
    # funk is about space: notes stop before the next one starts
    assert sum(1 for a, b in zip(part.notes, part.notes[1:]) if a.end < b.start) >= 8
    assert part.info['notes'] == len(part.notes) < 4 * 16 * 3 // 4


def test_slap_expr_tempo_fallback_plays_eighths_with_dead_notes():
    song = MelSong((4, 4), 4, [(4 * k, 0, 0, '') for k in range(4)], beat_seconds=0.4)   # a sixteenth of 0.1 s
    part = AR.build_bass(song, variant='bass_slap_expr')
    assert part.info['patterns'] == {'eighths': 4}
    assert all(n.start % Fr(1, 2) == 0 for n in part.notes)
    assert onsets(part, 0, 4) == 'T.P.x.P.T.P.x.P.'
    slow = AR.build_bass(MelSong((4, 4), 4, [(0, 0, 0, '')], beat_seconds=0.6), variant='bass_slap_expr')
    assert 'eighths' not in slow.info['patterns']


def test_slap_expr_pattern_order_by_section(monkeypatch):
    song = Song((4, 4), 8, [(0, 0, 0, '')])
    song.section_words = []
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda s: [(0, 'verse'), (12, 'verse'), (20, 'chorus')])
    assert AR.slap_bar_kinds(song) == ['plain', 'plain', 'busy', 'plain', 'busy', 'busy', 'busy', 'busy']


def test_slap_expr_fills_only_where_the_melody_rests():
    chords = [(0, 7, 7, ''), (8, 0, 0, '')]                                    # G G | C C, lines of two bars
    part = AR.build_bass(MelSong((4, 4), 4, chords, melody=_held(4, 67)), variant='bass_slap_expr')
    # the hammer figure: a rest, the popped F (the minor seventh of G, in the key of C) hammered on to the octave G,
    # then the approach into C2 from below (B1)
    fill = [(n.start, n.midi, n.string, n.fret, n.pop, n.legato, n.slap) for n in part.notes if 7 <= n.start < 8]
    assert fill == [(Fr(29, 4), 41, 2, 3, True, False, False), (Fr(15, 2), 43, 2, 5, False, True, False),
                    (Fr(31, 4), 35, 1, 2, False, False, True)]
    assert part.notes[[n.start for n in part.notes].index(Fr(29, 4)) - 1].end <= 7          # the rest
    assert part.info['fills'] == 1
    assert part.info['passing'] == 1
    assert part.info['hammer_ons'] == 1
    # the melody's E sounding with the F: no minor seventh; the next figure, the double pop
    part = AR.build_bass(MelSong((4, 4), 4, chords, melody=_held(4, 64)), variant='bass_slap_expr')
    assert onsets(part, 7, 8) == 'PP.T'
    assert part.info['passing'] == 0
    moving = [(k, k + 1, 64 + k % 3) for k in range(16)]
    assert AR.build_bass(MelSong((4, 4), 4, chords, melody=moving), variant='bass_slap_expr').info['fills'] == 0


def test_slap_expr_fill_figures_rotate():
    chords = [(4 * k, 0, 0, '') for k in range(9)]
    part = AR.build_bass(MelSong((4, 4), 9, chords, melody=_held(9, 67)), variant='bass_slap_expr')
    # C has no minor seventh in its key: pops (bar 2), then the thumb run root - fifth - octave (bar 4), pops (bar 6)
    assert [onsets(part, b - 1, b) for b in (8, 16, 24)] == ['PP.x', 'TTP.', 'PP.x']
    assert part.info['fills'] == 4


def test_slap_expr_third_hammer_on_and_its_clash_rule():
    chords = [(0, 0, 0, '')]
    part = AR.build_bass(MelSong((4, 4), 9, chords, melody=_held(9, 67)), variant='bass_slap_expr')
    third = [(n.start, n.midi, n.string, n.fret, n.legato) for n in part.notes if 22 <= n.start < Fr(45, 2)]
    # the third eligible line end (bar 6): E flat on the D string hammered on to E, then a dead note
    assert third == [(22, 39, 2, 1, False), (Fr(89, 4), 40, 2, 2, True)]
    assert part.info['thirds'] == 1
    assert [n.start for n in part.notes if n.legato and n.midi == 40] == [Fr(89, 4)]
    melody = _held(9, 67)
    melody[5] = (20, 24, 64)                                                   # E a half step from E flat
    clash = AR.build_bass(MelSong((4, 4), 9, chords, melody=melody), variant='bass_slap_expr')
    assert clash.info['thirds'] == 0
    minor = AR.build_bass(MelSong((4, 4), 9, [(0, 0, 0, 'm')], melody=_held(9, 67)), variant='bass_slap_expr')
    assert minor.info['thirds'] == 0


def test_slap_expr_approaches_and_slides():
    chords = [(4 * k, 0 if k % 2 == 0 else 2, 0 if k % 2 == 0 else 2, '') for k in range(12)]
    quarters = [(k, k + 1, 64 + k % 2) for k in range(48)]
    part = AR.build_bass(MelSong((4, 4), 12, chords, melody=quarters), variant='bass_slap_expr')
    approach = [n for n in part.notes if n.midi in (37, 39) and n.start % 4 == Fr(15, 4)]
    assert part.info['approaches'] == len(approach) >= 3
    bars = [int(n.start // 4) for n in approach]
    assert all(b - a >= AR.OCT_APPROACH_BAR_GAP for a, b in zip(bars, bars[1:]))
    # one section: one slide, an ascending approach C#2 sliding up into D2 on the A string, not at a line start
    slides = [i for i, n in enumerate(part.notes) if n.slide]
    assert part.info['slides'] == len(slides) == 1
    grace, target = part.notes[slides[0] - 1], part.notes[slides[0]]
    assert (grace.midi, target.midi) == (37, 38)
    assert grace.string == target.string
    assert target.fret - grace.fret == 1
    assert target.start % 8 == 4
    assert grace.end == target.start
    assert not target.slap


def test_slap_expr_leaves_bass_slap_alone():
    song = Song((4, 4), 3, C_G7_FA)
    before = repr(AR.build_bass_slap(song))
    AR.build_bass_slap_expr(song)
    assert repr(AR.build_bass_slap(song)) == before
    assert AR.build_bass_slap_expr(Song((4, 4), 2, [])).notes == []


def test_slap_expr_xml_has_slaps_pops_and_dead_notes(song, tmp_path):
    part = AR.build_bass(song, variant='bass_slap_expr')
    tl = rsxml.Timeline(song, make_plan(song))
    xml = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass')
    assert 'slap="1"' in xml
    assert 'pluck="1"' in xml
    assert 'mute="1"' in xml
    assert 'slapPop="1"' in xml
    assert xml.count('hammerOn="1"') <= 2 * part.info['hammer_ons']      # the transcription track and the level


def test_slap_expr_thins_cells_crowded_by_chord_changes():
    chords = [(Fr(k, 2), 0 if k % 2 == 0 else 7, 0 if k % 2 == 0 else 7, '') for k in range(12)] + [(6, 0, 0, '')]
    part = AR.build_bass(Song((4, 4), 2, chords), variant='bass_slap_expr')
    for beat in range(6):
        notes = [n for n in part.notes if beat <= n.start < beat + 1]
        assert len(notes) <= 3 or not any(n.mute or n.pop for n in notes)
    assert AR._slap_fill('run', SimpleNamespace(tones={0, 3, 6}), (36, ((1, 3), (3, 5))), 36, 3, [], set()) is None
