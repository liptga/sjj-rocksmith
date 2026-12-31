"""The harmonic ornaments of the melodic expressive parts:
arrange.harmonic_place / harmonic_flags / _harmonic_ornaments, the builders that use them and the guitar copy."""
from fractions import Fraction as Fr

import numpy as np

import check_rs
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import audio, rsxml

GUITAR = AR.GUITAR_HIGH_TO_LOW[::-1]          # Rocksmith numbering: 0 = low E
BASS = [28, 33, 38, 43]


class _Ev:
    def __init__(self, s, e, p, fermata=False):
        self.start, self.end, self.pitches, self.fermata = Fr(s), Fr(e), (p,), fermata
        self.slur = self.melisma = False


def _song(events=(), lines=(), ts=(4, 4)):
    class Measure:
        pass
    measure = Measure()
    measure.ts = ts

    class Song:
        rh_events = list(events)

        def _melody_onsets(self):
            return [(e, True) for e in events]

        def measure_at(self, q):
            return measure
    song = Song()
    song.lines = list(lines)
    return song


def _n(s, e, midi, string, fret, **kw):
    return AR.Note(Fr(s), Fr(e), midi, string, fret, **kw)


# --------------------------------------------------------------------------- harmonic_place

def test_the_place_is_a_pitch_identical_harmonic_within_reach():
    assert AR.harmonic_place(_n(0, 2, 76, 5, 12), GUITAR, 22) == (5, 12)           # E5 at the 12th fret of high E
    assert AR.harmonic_place(_n(0, 2, 76, 4, 17), GUITAR, 22) == (5, 12)           # 5 frets away: still in reach
    assert AR.harmonic_place(_n(0, 2, 76, 4, 17), GUITAR, 22, reach=4) is None
    assert AR.harmonic_place(_n(0, 2, 70, 3, 15), GUITAR, 22) is None              # no harmonic sounds B flat 4
    assert AR.harmonic_place(_n(0, 2, 76, 5, 12), GUITAR, 11) is None              # the 12th fret beyond max_fret


def test_the_seventh_fret_harmonic_is_never_used():
    # E4 played at the G string's 9th fret: the A string's 7th-fret harmonic (45 + 19) is 2 frets away, but a 7th-fret
    # harmonic is written without sustain; the low E's 5th-fret one (40 + 24) is 4 frets away
    note = _n(0, 2, 64, 3, 9)
    assert AR.natural_harmonic(45, 7) == 64
    assert AR.harmonic_place(note, GUITAR, 22, reach=3) is None
    assert AR.harmonic_place(note, GUITAR, 22, reach=4) == (0, 5)


def test_the_nearest_fret_then_the_own_string_wins():
    # on the bass: G2 (43) + 28 = 71 sounds at frets 4 and 9 of the G string
    assert AR.harmonic_place(_n(0, 2, 71, 3, 7), BASS, 17) == (3, 9)               # 9 is 2 away, 4 is 3 away
    assert AR.harmonic_place(_n(0, 2, 71, 3, 6), BASS, 17) == (3, 4)               # 4 is 2 away, 9 is 3 away
    assert AR.harmonic_place(_n(0, 2, 55, 2, 17), BASS, 17) == (3, 12)             # G3: only the G string's octave


# --------------------------------------------------------------------------- harmonic_flags

def test_a_candidate_is_long_and_without_techniques():
    song = _song()
    notes = [_n(0, 2, 76, 5, 12), _n(2, Fr(5, 2), 76, 5, 12), _n(3, 5, 76, 5, 12, legato=True),
             _n(5, 7, 76, 5, 12), _n(7, 9, 74, 5, 10, slide=True), _n(9, 11, 76, 5, 12, fall_off=True)]
    flags = AR.harmonic_flags(song, notes, GUITAR, 22, max_per_song=9)
    # no printed lines: one line, its only candidate 0; with a line per beat still only 0: 1 lasts half a pulse,
    # 2 is a legato target, 3 slides into 4, 4 is a slide target, 5 falls off
    assert flags == [(5, 12), None, None, None, None, None]
    lined = AR.harmonic_flags(_song(lines=[(k, k + 1) for k in range(11)]), notes, GUITAR, 22, max_per_song=9)
    assert lined == flags


def test_one_per_printed_line_the_line_end_and_the_song_end_first():
    song = _song(lines=[(0, 8), (8, 16)])
    notes = [_n(0, 2, 76, 5, 12), _n(2, 4, 76, 5, 12), _n(4, 6, 64, 3, 9), _n(6, 8, 76, 5, 12),
             _n(8, 12, 76, 5, 12), _n(12, 14, 76, 5, 12)]
    flags = AR.harmonic_flags(song, notes, GUITAR, 22)
    assert [i for i, f in enumerate(flags) if f] == [3, 5]                          # line ends beat a longer note
    assert AR.harmonic_flags(song, notes, GUITAR, 22, max_per_song=1) == [None] * 5 + [(5, 12)]   # the song's end
    assert AR.harmonic_flags(song, notes, GUITAR, 22, min_score=3.5) == [None] * 5 + [(5, 12)]   # 3 scores 2 + 1


def test_a_fermata_and_a_long_note_raise_the_score():
    events = [_Ev(0, 1, 76), _Ev(1, 2, 76, fermata=True)]
    song = _song(events, lines=[(0, 20)])
    notes = [_n(0, 1, 76, 5, 12), _n(1, 2, 76, 5, 12), _n(2, 6, 76, 5, 12), _n(6, 7, 60, 2, 1)]
    scores = [AR.harmonic_score(song, notes, i, set(), set(), {Fr(1)}) for i in range(3)]
    assert scores == [0.0, AR.HARMONIC_FERMATA, AR.HARMONIC_LONG_MAX]
    assert [i for i, f in enumerate(AR.harmonic_flags(song, notes, GUITAR, 22)) if f] == [1]   # ties: the earlier


def test_with_harmonics_moves_the_note_and_drops_its_vibrato():
    notes = [_n(0, 2, 64, 3, 9, vibrato=True), _n(2, 4, 60, 2, 1)]
    out = AR._with_harmonics(notes, [(0, 5), None])
    assert (out[0].string, out[0].fret, out[0].midi, out[0].harmonic, out[0].vibrato) == (0, 5, 64, True, False)
    assert out[1] is notes[1]


# --------------------------------------------------------------------------- the builders

def _assert_harmonics_sound_their_pitch(part, opens):
    assert part.info['harmonics'] == sum(n.harmonic for n in part.notes)
    for n in part.notes:
        if n.harmonic:
            assert n.fret in AR.HARMONIC_ORNAMENT_FRETS
            assert AR.natural_harmonic(opens[n.string], n.fret) == n.midi


def test_the_builders_set_harmonics_and_count_them(song):
    lead = AR.build_lead_expr(song)
    _assert_harmonics_sound_their_pitch(lead, GUITAR)
    assert lead.info['harmonics'] > 0
    high = AR.build_bass_expr(song, variant='bass_high_expr')
    _assert_harmonics_sound_their_pitch(high, high.open)
    assert 'harmonics' not in AR.build_bass_expr(song).info                         # bass_expr stays as it was
    assert not any(n.harmonic for n in AR.build_bass_expr(song).notes)
    mel = AR.build_melody_expr(song)
    _assert_harmonics_sound_their_pitch(mel, mel.open)
    arp = AR.build_bass_arp_expr(song, high=True)
    _assert_harmonics_sound_their_pitch(arp, arp.open)
    low = AR.build_bass_arp_expr(song)
    assert 'harmonics' not in low.info
    assert not any(n.harmonic for n in low.notes)


def test_a_harmonic_is_written_checked_and_heard(song, tmp_path):
    part = AR.build_lead_expr(song)
    assert any(n.harmonic for n in part.notes)
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    assert 'harmonic="1"' in text
    p = tmp_path / '001_lead_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    sound = audio.synth_part(part, tl, 8000)
    plain = AR.replace(part, notes=[AR.replace(n, harmonic=False) for n in part.notes])
    assert np.abs(sound).max() > 0
    assert not np.allclose(sound, audio.synth_part(plain, tl, 8000))


# --------------------------------------------------------------------------- the guitar copy

def test_the_guitar_copy_keeps_a_harmonic_in_reach_else_plays_it_plain():
    song = _song([_Ev(0, 2, 64), _Ev(2, 4, 57)], lines=[(0, 8)])
    part = AR.Part('bass_melody_expr', 4)
    part.open = list(BASS)
    part.tuning = [0] * 6
    part.notes = [_n(0, 2, 52, 0, 5, harmonic=True), _n(2, 4, 45, 1, 12, harmonic=True)]
    part.info = {'harmonics': 2}
    out = AR.on_guitar(song, part, 'lead_low_expr')
    # E4 on the guitar: the open high E, the low E's 5th-fret harmonic is 5 frets away; A3 at the G string's 2nd fret,
    # its only harmonic (the A string's 12th fret) is out of reach
    assert [(n.midi, n.string, n.fret, n.harmonic) for n in out.notes] == [(64, 0, 5, True), (57, 3, 2, False)]
    assert (out.info['harmonics'], out.info['harmonics_plain']) == (1, 1)
    part.info = {}
    assert 'harmonics' not in AR.on_guitar(song, part, 'lead_low_expr').info       # a source without ornaments
