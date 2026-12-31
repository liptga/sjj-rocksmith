import math
import re
import xml.etree.ElementTree as ET
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import check_rs
import score2bass as S2B
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import chords as CH
from sjjrs import hymnbass as HB
from sjjrs import packages as PK
from sjjrs import rsxml
from sjjrs.score import SongScore, VMeasure

BASS_OPEN = [28, 33, 38, 43]                 # E1 A1 D2 G2, string 0 = lowest


def test_rs_text_maps_to_latin1():
    assert AR.rs_text('Jehovától') == 'Jehovától'
    assert AR.rs_text('hőség űr ŐŰ') == 'höség ür ÖÜ'              # long o / u are missing in the game font
    assert AR.rs_text('„szó” – ’így’ … —') == '"szó" - \'így\' ... -'
    assert AR.rs_text('日本') == '??'


def test_melody_events_is_the_top_voice():
    class Ev:
        def __init__(self, s, e, p):
            self.start, self.end, self.pitches = Fr(s), Fr(e), p

    class Song:
        rh_events = [Ev(0, 4, (60, 72)), Ev(1, 2, (64,)), Ev(2, 3, (76,))]
    mel = AR.melody_events(Song)
    # the held 72 is the highest until 76 starts on beat 3; 64 never is the top voice
    assert [(float(s), float(e), p) for s, e, p in mel] == [(0, 2, 72), (2, 3, 76)]


def test_melody_events_of_the_song(song):
    mel = AR.melody_events(song)
    assert len(mel) == 16
    assert all(mel[i][1] <= mel[i + 1][0] for i in range(len(mel) - 1))
    assert [m[2] for m in mel[:4]] == [72, 74, 76, 77]


def test_build_lead_frets_match_pitches(song):
    part = AR.build_lead(song)
    assert part.name == 'lead'
    assert part.strings == 6
    assert part.capo == 0
    assert len(part.notes) == 16
    for n in part.notes:
        assert CH.OPEN[n.string] + n.fret == n.midi
        assert 0 <= n.string <= 5
        assert 0 <= n.fret <= 22
    assert part.info['notes'] == 16
    assert part.info['folded'] == 0
    assert part.info['range'] == (72, 79)


def test_build_lead_folds_notes_out_of_range(song):
    class Ev:
        def __init__(self, s, p):
            self.start, self.end, self.pitches = Fr(s), Fr(s + 1), (p,)

    class Song:
        rh_events = [Ev(0, 20), Ev(1, 120), Ev(2, 64)]
    part = AR.build_lead(Song)
    assert part.info['folded'] == 2
    assert all(40 <= n.midi <= 64 + 22 for n in part.notes)


def test_build_lead_empty():
    class Song:
        rh_events = []
    part = AR.build_lead(Song)
    assert part.notes == []
    assert part.info['range'] == (0, 0)
    assert part.info['highest_fret'] == 0


def test_build_bass(song):
    part = AR.build_bass(song)
    assert part.name == 'bass'
    assert part.strings == 4
    assert len(part.notes) == 8
    for n in part.notes:
        assert BASS_OPEN[n.string] + n.fret == n.midi
        assert n.fret <= 17
    assert part.info['octave_shift'] == -12
    assert all(a.end <= b.start for a, b in zip(part.notes, part.notes[1:]))


def test_beat_times_plain_and_pickup(song, pickup_song):
    assert AR.beat_times(song) == [Fr(i) for i in range(16)]
    pb = AR.beat_times(pickup_song)
    assert pb[0] == 0
    assert pb[1] == 1
    assert len(pb) == 17  # the pickup beat sits at its end


def test_beat_times_in_compound_meter(tmp_path):
    from conftest import build_score
    s = SongScore(build_score(tmp_path / '001_Hat_nyolcad.musicxml', ts='6/8'))
    beats = AR.beat_times(s)
    assert beats[:3] == [Fr(0), Fr(3, 2), Fr(3)]


def test_beat_times_with_a_short_first_measure_that_is_not_a_pickup_of_one_beat(pickup_song):
    # the pickup is 1 beat long: the one beat of it is at 0
    assert AR.beat_times(pickup_song)[0] == 0


def test_chord_timeline_full_and_simple(song):
    full = AR.chord_timeline(song, False)
    assert [(float(s), float(e), n) for s, e, _, n in full] == [(0, 4, 'C'), (4, 8, 'G7'), (8, 12, 'F/A'),
                                                                  (12, 16, 'Cmaj7')]
    simple = AR.chord_timeline(song, True)
    assert [n for *_, n in simple] == ['C', 'G', 'F', 'C']
    assert all(sp.quality in ('', 'm') for _, _, sp, _ in simple)


def test_chord_timeline_simple_merges_same_chords_and_short_changes(song):
    song2 = SongScore(song.path, {'lyric_lines': 2})
    from sjjrs.score import Chord
    song2.chords = [Chord(Fr(0), 0, 0, '', 'C'), Chord(Fr(2), 0, 0, '7', 'C7'), Chord(Fr(3), 7, 7, '', 'G'),
                    Chord(Fr(Fr(7, 2)), 9, 9, 'm', 'Am'), Chord(Fr(4), 7, 7, '', 'G')]
    tl = AR.chord_timeline(song2, True)
    # C and C7 are both the C triad; the half-beat G and Am are not played: the C rings on until the next G
    assert [(float(s), float(e), n) for s, e, _, n in tl] == [(0, 4, 'C'), (4, 16, 'G')]


def test_build_rhythm_full(song):
    part = AR.build_rhythm(song, False)
    assert part.name == 'rhythm'
    assert part.strings == 6
    assert len(part.regions) == 4
    assert len(part.templates) == 4
    assert [t.name for t in part.templates] == ['C', 'G7', 'F/A', 'Cmaj7']
    assert len(part.strums) == 16                               # one strum per beat
    for st in part.strums:
        assert st.end > st.start
        assert part.regions[st.region][2] == st.chord
    # strums of a region tile it without overlap
    for a, b in zip(part.strums, part.strums[1:]):
        assert a.end <= b.start
    assert part.info['chords'] == 4
    assert part.info['distinct_chords'] == 4
    assert part.info['voicings_simplified'] == 0
    assert part.info['barre_templates'] == 0


def test_build_rhythm_simple(song):
    part = AR.build_rhythm(song, True)
    assert part.name == 'rhythm_simple'
    assert [t.name for t in part.templates] == ['C', 'G', 'F']   # the repeated C triad shares its template
    assert len(part.regions) == 4


def test_build_rhythm_without_chords(song):
    class NoChords:
        chords = []
        length = Fr(8)
        first_ts = (4, 4)
        measures = []
    part = AR.build_rhythm(NoChords, False)
    assert part.strums == []
    assert part.templates == []
    assert part.capo == 0


def test_build_rhythm_uses_a_capo_when_it_helps(song, monkeypatch):
    from sjjrs.score import Chord
    song2 = SongScore(song.path, {'lyric_lines': 2})
    # F# B C#m G#m: the same hard set as in the chord tests
    names = [(6, ''), (11, ''), (1, 'm'), (8, 'm')]
    song2.chords = [Chord(Fr(4 * i), r, r, s, f'{CH.NAMES[r]}{s}') for i, (r, s) in enumerate(names)]
    part = AR.build_rhythm(song2, False)
    assert part.capo > 0
    assert all(f == -1 or f == 0 or f > part.capo for t in part.templates for f in t.frets)
    assert all(CH.NAMES[0] != t.name for t in part.templates)  # templates are named by the shapes played


def test_build_rhythm_skips_unplayable_chords(song, monkeypatch):
    monkeypatch.setattr(AR.CH, 'find_voicing', lambda spec, capo=0, max_fret=12: None)
    part = AR.build_rhythm(song, False)
    assert part.strums == []
    assert part.regions == []


def test_build_rhythm_counts_simplified_voicings(song, monkeypatch):
    real = CH.find_voicing

    def fake(spec, capo=0, max_fret=12):
        import dataclasses
        return dataclasses.replace(real(spec, capo, max_fret), level=2)       # the real one is cached: do not touch it
    monkeypatch.setattr(AR.CH, 'find_voicing', fake)
    part = AR.build_rhythm(song, False)
    assert part.info['voicings_simplified'] == 4


def test_vocals_for_verse_notation(song):
    v = AR.vocals_for_verse(song, 1)
    texts = [t for _, _, t in v]
    assert texts[4:8] == ['sz0-', 'sz1-', 'sz2', 'sz3+']          # '-' joins syllables, '+' ends a printed line
    assert texts.count('la33+') == 1
    assert sum(t.endswith('+') for t in texts) == 2
    assert all(a_end <= b_start for (_, a_end, _), (b_start, _, _) in zip(v, v[1:]))
    assert v[0][0] == 0


def test_vocals_verse_two_and_repeated_sections(repeat_song):
    v1 = AR.vocals_for_verse(repeat_song, 1)
    assert len(v1) > 0
    assert v1[-1][2].endswith('+')


def test_vocals_skip_empty_text(song, monkeypatch):
    monkeypatch.setattr(AR, 'rs_text', lambda t: '')
    assert AR.vocals_for_verse(song, 1) == []


def test_vocals_without_a_syllable_for_the_verse(song):
    class NoLyrics:
        rh_events = song.rh_events
        lines = song.lines

        def line_verses(self):
            return [set(), set()]

        def verse_text(self, ev, verse, lv):
            return None

        def line_of(self, q):
            return song.line_of(q)
    assert AR.vocals_for_verse(NoLyrics(), 1) == []


# --------------------------------------------------------------------------- lead_expr

class _LegatoEv:
    def __init__(self, s, e, p, slur=False, melisma=False, fermata=False):
        self.start, self.end, self.pitches, self.slur, self.melisma = Fr(s), Fr(e), (p,), slur, melisma
        self.fermata = fermata


def _legato_song(events, lines=(), ts=(4, 4)):
    class Measure:
        pass
    measure = Measure()
    measure.ts = ts

    class Song:
        rh_events = events

        def _melody_onsets(self):
            return [(e, True) for e in events]

        def measure_at(self, q):
            return measure
    song = Song()
    song.lines = list(lines)
    return song


def test_fret_search_rewards_a_slurred_pair_on_one_string():
    g = AR.GUITAR_HIGH_TO_LOW
    assert S2B.assign_frets([58, 60], g, 22) == [(3, 3), (2, 1)]                 # plain: C4 on the B string
    assert S2B.assign_frets([58, 60], g, 22, legato=[False, False]) == [(3, 3), (2, 1)]
    assert S2B.assign_frets([58, 60], g, 22, legato=[False, True]) == [(3, 3), (3, 5)]   # slurred: G string 3 -> 5
    assert S2B.assign_frets([], g, 22, legato=[]) == []
    assert S2B.is_hopo_pair((3, 3), (3, 7))
    assert not S2B.is_hopo_pair((3, 3), (3, 8))
    assert not S2B.is_hopo_pair((3, 3), (3, 3))
    assert not S2B.is_hopo_pair((3, 3), (2, 4))


def test_legato_flags_need_a_slur_or_melisma_and_no_rest():
    evs = [_LegatoEv(0, 1, 58), _LegatoEv(1, 2, 60, slur=True), _LegatoEv(3, 4, 62, melisma=True),
           _LegatoEv(4, 5, 64, melisma=True), _LegatoEv(5, 6, 65)]
    song = _legato_song(evs)
    assert AR.legato_onsets(song) == {1, 3, 4}
    assert AR.legato_flags(song, AR.melody_events(song)) == [False, True, False, True, False]   # 3: after a rest


def test_build_lead_expr_marks_the_pairs_on_one_string():
    evs = [_LegatoEv(0, 1, 58), _LegatoEv(1, 2, 60, slur=True), _LegatoEv(2, 3, 72, melisma=True),
           _LegatoEv(3, 4, 64)]
    part = AR.build_lead_expr(_legato_song(evs))
    assert part.name == 'lead_expr'
    assert [(n.string, n.fret) for n in part.notes[:2]] == [(3, 3), (3, 5)]
    assert [n.legato for n in part.notes] == [False, True, False, False]           # 60 -> 72: an octave, no hopo
    # a harmonic ornament sounds its natural harmonic, the rest open + fret
    assert all((AR.natural_harmonic(CH.OPEN[n.string], n.fret) if n.harmonic else CH.OPEN[n.string] + n.fret) == n.midi
               for n in part.notes)
    assert part.info['slurred'] == 2
    assert part.info['legato'] == 1
    assert part.info['notes'] == 4
    plain = AR.build_lead(_legato_song(evs))
    assert plain.name == 'lead'
    assert not any(n.legato for n in plain.notes)
    assert all(plain.info[k] == part.info[k] for k in plain.info)


# --------------------------------------------------------------------------- slide candidates

def _slide_song(notes, lines, sharps=0, slurred=()):
    """A melody of (start, end, pitch) in 4/4 (pulse = 1), measures of 4 starting at 0."""
    evs = [_LegatoEv(s, e, p, slur=i in slurred) for i, (s, e, p) in enumerate(notes)]
    song = _legato_song(evs, lines)
    song.measure_at = lambda q: SimpleNamespace(ts=(4, 4), start=Fr(int(q // 4) * 4), length=Fr(4), vidx=1, key=sharps)
    return song


def _cands(song):
    return AR.slide_candidates(song, AR.melody_events(song))


def _flags(song, **kw):
    return AR.slide_flags(song, AR.melody_events(song), **kw)


def test_slide_flags_choose_an_ascending_fourth_into_a_long_downbeat_note():
    song = _slide_song([(0, 1, 60), (1, 4, 62), (4, 5, 60), (5, 8, 65)], [(0, 4), (4, 8)])
    assert _cands(song) == [(3, 'leap')]                         # 60 -> 65, but on beat 2: weak
    song = _slide_song([(0, 1, 62), (1, 3, 60), (3, 4, 60), (4, 6, 65)], [(0, 4), (4, 6)])
    assert _cands(song) == []                                    # 60 -> 60 is no step and the line break cuts 60 -> 65
    song = _slide_song([(0, 1, 62), (1, 3, 62), (3, 4, 60), (4, 6, 65)], [(0, 6)])
    assert _cands(song) == [(3, 'leap')]
    assert _flags(song) == [False, False, False, True]           # 3 + downbeat 2 + long 1.5 + highest 1.5 + short source .5


def test_slide_flags_never_for_descents_or_repeated_notes():
    song = _slide_song([(0, 1, 67), (1, 2, 60), (2, 3, 60), (3, 4, 60), (4, 6, 60), (6, 8, 53)], [(0, 8)])
    assert _cands(song) == []
    assert not any(_flags(song, min_score=-99))


def test_slide_flags_one_per_line_the_better_one_and_the_earlier_on_a_tie():
    song = _slide_song([(0, 1, 60), (1, 2, 65), (2, 3, 60), (3, 4, 60), (4, 5, 60), (5, 7, 65)], [(0, 7)])
    assert [i for i, _k in _cands(song)] == [1, 5]
    assert _flags(song, min_score=0) == [False, False, False, False, False, True]    # the second: long, highest
    tie = _slide_song([(0, 1, 60), (1, 2, 65), (2, 3, 60), (3, 4, 65)], [(0, 4)])
    assert _flags(tie, min_score=0) == [False, True, False, False]
    two_lines = _slide_song([(0, 1, 60), (1, 2, 65), (4, 5, 60), (5, 6, 65)], [(0, 4), (4, 8)])
    assert _flags(two_lines, min_score=0) == [False, True, False, True]


def test_slide_approach_needs_a_short_source_and_a_long_target():
    ok = _slide_song([(0, Fr(1, 2), 59), (Fr(1, 2), Fr(5, 2), 60)], [(0, 4)])
    assert _cands(ok) == [(1, 'approach')]
    long_source = _slide_song([(0, 1, 59), (1, 3, 60)], [(0, 4)])
    assert _cands(long_source) == []
    short_target = _slide_song([(0, Fr(1, 2), 59), (Fr(1, 2), Fr(3, 2), 60)], [(0, 4)])
    assert _cands(short_target) == []


def test_slide_flags_leave_a_slurred_step_to_the_hammer_on():
    song = _slide_song([(0, 1, 60), (1, 3, 65)], [(0, 4)], slurred=(1,))
    assert _cands(song) == []
    assert not any(_flags(song, min_score=-99))
    assert _cands(_slide_song([(0, 1, 60), (1, 3, 65)], [(0, 4)])) == [(1, 'leap')]


# --------------------------------------------------------------------------- the bass line's legato and slide places

class _LhEv:
    def __init__(self, s, e, p, slur_lh=False):
        self.start, self.end, self.pitches, self.slur_lh = Fr(s), Fr(e), (p,), slur_lh


def _bass_song(notes, lines=((0, 16),), slurred=(), tenor=(), chords=(), lead=False):
    """notes (start, end, pitch) = the bass voice, `tenor` = (start, end, pitch, slur) of a higher left-hand voice,
    `chords` = (start, root pc); 4/4 measures of 4."""
    lh = [_LhEv(s, e, p, i in slurred) for i, (s, e, p) in enumerate(notes)] + [_LhEv(s, e, p, sl) for s, e, p, sl in tenor]
    song = SimpleNamespace(lh_events=[] if lead else lh, lines=list(lines), is_lead_sheet=lead,
                           chords=[SimpleNamespace(start=Fr(s), root=r, bass=r, suffix='', name='') for s, r in chords],
                           length=Fr(16), first_ts=(4, 4))
    song.measure_at = lambda q: SimpleNamespace(ts=(4, 4), start=Fr(int(q // 4) * 4), length=Fr(4), vidx=1, end=Fr(int(q // 4) * 4 + 4))
    return song, [[Fr(s), Fr(e), p] for s, e, p in notes]


def test_bass_legato_flags_follow_the_bass_voice_slur_and_not_the_tenor():
    song, ev = _bass_song([(0, 1, 40), (1, 2, 42), (2, 3, 45)], slurred=(1,), tenor=[(2, 3, 52, True)])
    assert AR.bass_legato_flags(song, ev) == [False, True, False]          # the tenor's slur at 2 is not the bass's
    song, ev = _bass_song([(0, 1, 40), (2, 3, 42)], slurred=(1,))
    assert AR.bass_legato_flags(song, ev) == [False, False]                # a rest before the slurred note
    song, ev = _bass_song([(0, 1, 40), (1, 2, 42)], lead=True)
    assert AR.bass_legato_flags(song, ev) == [False, False]                # a lead sheet has no left hand


def test_bass_slide_fourth_up_into_a_downbeat_root_is_a_candidate_a_fourth_down_is_not():
    chords = [(0, 7), (4, 0)]                                              # G, then C
    song, ev = _bass_song([(0, 4, 43), (4, 8, 48)], chords=chords)
    assert AR.bass_slide_candidates(song, ev) == [(1, 'root')]
    assert AR.bass_slide_flags(song, ev) == [False, True]                  # 4 + long 1.5
    song, ev = _bass_song([(0, 4, 48), (4, 8, 43)], chords=[(0, 0), (4, 7)])
    assert AR.bass_slide_candidates(song, ev) == []
    assert not any(AR.bass_slide_flags(song, ev, min_score=-99))


def test_bass_slide_needs_the_downbeat_the_root_and_no_slur():
    song, ev = _bass_song([(0, 1, 43), (1, 4, 48)], chords=[(0, 7)])       # beat 2: no
    assert AR.bass_slide_candidates(song, ev) == []
    song, ev = _bass_song([(0, 4, 43), (4, 5, 48)], chords=[(0, 7), (4, 4)])       # the chord root is E, not C; short
    assert AR.bass_slide_candidates(song, ev) == []
    song, ev = _bass_song([(0, 4, 43), (4, 8, 48)], chords=[(0, 7), (4, 4)])       # long: a plain leap, not a root slide
    assert AR.bass_slide_candidates(song, ev) == [(1, 'leap')]
    song, ev = _bass_song([(0, 4, 43), (4, 8, 48)], chords=[(0, 7), (4, 0)], slurred=(1,))
    assert AR.bass_slide_candidates(song, ev) == []                        # a slurred step is the hammer-on's
    song, ev = _bass_song([(0, 4, 43), (4, 8, 48)], lines=[(0, 4), (4, 16)], chords=[(0, 7), (4, 0)])
    assert AR.bass_slide_candidates(song, ev) == []                        # across a printed line


def test_bass_slide_leap_and_approach_kinds():
    song, ev = _bass_song([(0, 4, 40), (4, 8, 44)], chords=[(0, 4), (4, 4)])      # a third up into a long note
    assert AR.bass_slide_candidates(song, ev) == [(1, 'leap')]
    song, ev = _bass_song([(0, 4, 40), (4, 5, 44)], chords=[(0, 4)])              # ... into a short one: no
    assert AR.bass_slide_candidates(song, ev) == []
    song, ev = _bass_song([(3, Fr(7, 2), 47), (Fr(7, 2), 8, 48)], chords=[(0, 0)])
    assert AR.bass_slide_candidates(song, ev) == []                        # the target is not on a downbeat
    song, ev = _bass_song([(Fr(7, 2), 4, 47), (4, 8, 48)], chords=[(0, 0)])
    assert AR.bass_slide_candidates(song, ev) == [(1, 'approach')]


def test_bass_slide_one_per_line_and_a_lead_sheet_line_gets_only_slides():
    notes = [(0, 4, 43), (4, 8, 48), (8, 12, 43), (12, 16, 48)]
    chords = [(0, 7), (4, 0), (8, 7), (12, 0)]
    song, ev = _bass_song(notes, chords=chords)
    assert AR.bass_slide_flags(song, ev) == [False, True, False, False]    # one line: the earlier of the equal ones
    song, ev = _bass_song(notes, lines=[(0, 8), (8, 16)], chords=chords)
    assert AR.bass_slide_flags(song, ev) == [False, True, False, True]
    song, ev = _bass_song(notes, lines=[(0, 8), (8, 16)], chords=chords, lead=True)
    assert AR.bass_legato_flags(song, ev) == [False] * 4
    assert AR.bass_slide_flags(song, ev) == [False, True, False, True]


# --- the wider places of bass_expr

def test_bass_wide_slides_keep_a_realised_strict_place_else_take_the_best_one_string_place():
    song, ev = _bass_song([(0, 4, 40), (4, 6, 42), (6, 8, 43), (8, 12, 45)])
    one_string = [(4, 0), (4, 2), (4, 3), (4, 5)]
    legato = [False] * 4
    # no strict place: the step into the downbeat (bar 2) beats the third on beat 3 (off the downbeat)
    assert AR.bass_wide_slides(song, ev, one_string, legato, [False] * 4) == [False, True, False, False]
    # the strict place stays where the frets keep it on one string, whatever the wide scores
    assert AR.bass_wide_slides(song, ev, one_string, legato, [False, False, True, False]) == [False, False, True, False]
    # ... and gives way where they do not
    crossed = [(4, 0), (4, 2), (3, 0), (3, 0)]
    assert AR.bass_wide_slides(song, ev, crossed, legato, [False, False, True, False]) == [False, True, False, False]
    slurred = [False, True, False, False]                                  # a slurred note is the hammer-on's
    assert AR.bass_wide_slides(song, ev, one_string, slurred, [False] * 4) == [False, False, False, True]
    assert AR.bass_wide_slides(song, ev, [(4, 0), (3, 0), (4, 3), (3, 0)], legato, [False] * 4) == [False] * 4


def test_bass_wide_slides_need_a_pulse_beat_legato_in_time_an_ascent_and_one_line():
    song, ev = _bass_song([(0, Fr(7, 2), 40), (Fr(7, 2), 4, 42)])              # off the beat
    assert AR.bass_wide_slides(song, ev, [(4, 0), (4, 2)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, 3, 40), (4, 8, 42)])                           # a rest before it
    assert AR.bass_wide_slides(song, ev, [(4, 0), (4, 2)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, 4, 42), (4, 8, 40)])                           # a descent
    assert AR.bass_wide_slides(song, ev, [(4, 2), (4, 0)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, 4, 40), (4, 8, 48)])                           # wider than a fifth
    assert AR.bass_wide_slides(song, ev, [(4, 0), (4, 8)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, 4, 40), (4, 8, 42)], lines=[(0, 4), (4, 16)])  # across a printed line
    assert AR.bass_wide_slides(song, ev, [(4, 0), (4, 2)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, 4, 40), (4, 8, 42), (8, 12, 40), (12, 16, 42)], lines=[(0, 8), (8, 16)])
    frets = [(4, 0), (4, 2), (4, 0), (4, 2)]
    assert AR.bass_wide_slides(song, ev, frets, [False] * 4, [False] * 4) == [False, True, False, True]


def test_bass_wide_slide_scores_prefer_a_fourth_a_long_target_and_a_short_source():
    assert [AR._wide_slide_kind(s) for s in (1, 2, 3, 4, 5, 7, 6)] == ['step', 'step', 'third', 'third', 'root', 'root',
                                                                        'root']
    # a third into a long note beats a fourth into a short one: 2 + 1.5 > 3 + 0
    song, ev = _bass_song([(0, 4, 40), (4, 5, 45), (5, 8, 40), (8, 12, 44)])
    frets = [(4, 0), (4, 5), (4, 0), (4, 4)]
    assert AR.bass_wide_slides(song, ev, frets, [False] * 4, [False] * 4) == [False, False, False, True]


def test_bass_wide_legato_takes_a_step_inside_one_beat_in_a_line_without_another_ornament():
    song, ev = _bass_song([(0, Fr(1, 2), 40), (Fr(1, 2), 1, 42), (1, Fr(3, 2), 43), (Fr(3, 2), 2, 45)])
    frets = [(4, 0), (4, 2), (4, 3), (4, 5)]
    none = [False] * 4
    assert AR.bass_wide_legato(song, ev, frets, none, none) == [False, True, False, False]     # the first one only
    assert AR.bass_wide_legato(song, ev, frets, [False, False, False, True], none) == [False, False, False, True]
    assert AR.bass_wide_legato(song, ev, frets, none, [False, False, True, False]) == none     # the line has a slide
    assert AR.bass_wide_legato(song, ev, [(4, 0), (3, 0), (3, 1), (3, 3)], none, none) == [False, False, False, True]
    song, ev = _bass_song([(0, 1, 40), (1, 2, 42)])                                           # across a beat
    assert AR.bass_wide_legato(song, ev, [(4, 0), (4, 2)], [False] * 2, [False] * 2) == [False, False]
    song, ev = _bass_song([(0, Fr(1, 2), 40), (Fr(1, 2), 1, 43)])                             # a third
    assert AR.bass_wide_legato(song, ev, [(4, 0), (4, 3)], [False] * 2, [False] * 2) == [False, False]


def _with_fermatas(song, *starts):
    song._melody_onsets = lambda: [(SimpleNamespace(start=Fr(s), fermata=True), True) for s in starts]
    return song


def test_bass_line_end_falls_on_a_held_last_note_of_a_plain_line_on_fret_three_or_higher():
    song, ev = _bass_song([(0, 2, 43), (2, 4, 45), (4, 5, 43), (5, 8, 45)], lines=[(0, 4), (4, 8)])
    song = _with_fermatas(song)
    frets = [(4, 3), (4, 5), (4, 3), (4, 5)]
    none = [False] * 4
    assert AR.bass_line_end_falls(song, ev, frets, none, none, none) == [False, True, False, True]
    assert AR.bass_line_end_falls(song, ev, frets, none, [False, True, False, False], none) == [False, False, False,
                                                                                                True]
    assert AR.bass_line_end_falls(song, ev, frets, none, none, [False, False, True, False]) == [False, True, False,
                                                                                                False]
    assert AR.bass_line_end_falls(song, ev, [(4, 3), (3, 0), (4, 3), (4, 5)], none, none, none) == [False, False,
                                                                                                    False, True]
    short = _with_fermatas(_bass_song([(0, 3, 43), (3, 4, 45)])[0])
    ev = _bass_song([(0, 3, 43), (3, 4, 45)])[1]
    assert AR.bass_line_end_falls(short, ev, [(4, 3), (4, 5)], [False] * 2, [False] * 2, [False] * 2) == [False, False]
    held = _with_fermatas(_bass_song([(0, 3, 43), (3, 4, 45)])[0], 3)
    assert AR.bass_line_end_falls(held, ev, [(4, 3), (4, 5)], [False] * 2, [False] * 2, [False] * 2) == [False, True]


def test_bass_expr_flags_realise_every_wide_place():
    song, ev = _bass_song([(0, 4, 40), (4, 8, 42), (8, 12, 40), (12, 16, 45)], chords=[(0, 4)])
    song = _with_fermatas(song)
    legato, slides, falls = AR.bass_expr_flags(song, ev)
    frets = AR._bass_frets(song, [e[2] for e in ev], AR.bass_open(False), 17, legato=legato, slides=slides,
                           fall_offs=falls)
    assert legato == [False] * 4
    assert sum(slides) == 1
    assert falls == [False, False, False, True]
    i = slides.index(True)
    assert AR.S2B.is_slide_target_pair(frets[i - 1], frets[i])
def test_slide_pair_across_two_lines_or_a_rest_is_no_candidate():
    assert _cands(_slide_song([(0, 1, 60), (1, 2, 65)], [(0, 1), (1, 4)])) == []
    assert _cands(_slide_song([(0, 1, 60), (2, 3, 65)], [(0, 4)])) == []


def test_slide_score_parts_and_stable_degree():
    def score(notes, sharps=0):
        song = _slide_song(notes, [(0, 4)], sharps)
        return AR.melody_slide_score(song, AR.melody_events(song), 1, 'leap')
    assert score([(0, 1, 60), (1, 2, 65)]) == 3 + 1.5 + 0.5          # highest + short source (F is no stable degree of C)
    assert score([(0, 1, 60), (1, 2, 67)]) == 3 + 1.5 + 1 + 0.5      # G is the fifth of C
    assert score([(0, 1, 60), (1, 2, 65)], sharps=-1) == 3 + 1.5 + 1 + 0.5   # F is the tonic of one flat
    assert score([(0, 1, 60), (1, 3, 64)]) == 3 + 1.5 + 1.5 + 1 + 0.5        # long target, E is the third
    assert score([(0, 1, 60), (1, Fr(3, 2), 65)]) == 3 + 1.5 - 1.5 + 0.5    # a blip as target
    assert score([(0, 1, 62), (1, 2, 67), (2, 3, 70)]) == 3 + 1 + 0.5       # not the line's highest


def test_slide_pairs_are_ascending_leaps_of_3_to_7_frets_on_one_string():
    assert S2B.is_slide_pair((1, 3), (1, 6))
    assert S2B.is_slide_pair((1, 3), (1, 10))
    assert not S2B.is_slide_pair((1, 3), (1, 5))
    assert not S2B.is_slide_pair((1, 3), (1, 11))
    assert not S2B.is_slide_pair((1, 8), (1, 3))                           # descending: a pull-off or nothing
    assert not S2B.is_slide_pair((1, 3), (2, 7))


def test_vibrato_on_fermatas_long_line_ends_and_half_bars():
    evs = [_LegatoEv(0, 1, 60, fermata=True), _LegatoEv(1, 2, 62), _LegatoEv(2, 4, 64), _LegatoEv(4, 6, 65),
           _LegatoEv(6, 9, 67), _LegatoEv(9, 10, 69)]
    song = _legato_song(evs, lines=[(0, 4), (4, 10)], ts=(6, 4))            # half a bar: 3 beats
    assert AR.vibrato_flags(song, AR.melody_events(song)) == [True, False, True, False, True, False]


# --------------------------------------------------------------------------- fall-offs

VERSE_CHORUS = [(Fr(0), 'verse'), (Fr(8), 'chorus'), (Fr(16), 'verse')]


def _falls(notes, sections, fermatas=()):
    evs = [_LegatoEv(s, e, p, fermata=s in fermatas) for s, e, p in notes]
    song = _slide_song(notes, [(0, 40)])
    song._melody_onsets = lambda: [(e, True) for e in evs]
    return AR.fall_off_flags(song, AR.melody_events(song), sections)


def test_fall_off_flags_the_last_note_before_each_section_change_and_of_the_score():
    notes = [(0, 2, 60), (4, 6, 62), (6, 8, 64), (8, 10, 65), (12, 14, 67), (14, 16, 69), (16, 18, 71), (18, 20, 72)]
    assert _falls(notes, VERSE_CHORUS) == [False, False, True, False, False, True, False, True]
    assert _falls(notes, [(Fr(0), 'verse')]) == [False] * 7 + [True]          # no sections: only the last note
    assert _falls(notes, []) == [False] * 7 + [True]
    assert _falls([], VERSE_CHORUS) == []


def test_fall_off_needs_two_pulses_or_a_fermata():
    notes = [(0, 2, 60), (6, 7, 64), (8, 9, 65), (12, 13, 67), (16, 17, 71)]
    assert _falls(notes, VERSE_CHORUS) == [False, False, False, False, False]    # 1 pulse before both changes and the end
    assert _falls(notes, VERSE_CHORUS, fermatas={6, 16}) == [False, True, False, False, True]


def test_fall_off_notes_get_a_high_fret_where_the_search_has_a_tie():
    g = AR.GUITAR_HIGH_TO_LOW
    plain = S2B.assign_frets([54, 59], g, 22)
    assert plain == [(4, 4), (2, 0)]                                          # the open B string
    assert S2B.assign_frets([54, 59], g, 22, fall_offs=[False, True]) == [(4, 4), (3, 4)]   # G string, fret 4: it can fall off
    assert S2B.assign_frets([54, 59], g, 22, fall_offs=[True, False]) == plain
    assert S2B.assign_frets([54, 59], g, 22, fall_offs=[False, False]) == plain
    assert S2B.assign_frets([], g, 22, fall_offs=[]) == []


def test_build_lead_expr_flags_only_fretted_fall_offs():
    part = AR.build_lead_expr(_slide_song([(0, 1, 54), (1, 5, 59)], [(0, 5)]))
    assert [n.fall_off for n in part.notes] == [False, True]                  # last note, 4 beats, moved off the open string
    assert (part.notes[1].string, part.notes[1].fret) == (3, 4)
    short = AR.build_lead_expr(_slide_song([(0, 1, 54), (1, 2, 59)], [(0, 2)]))
    assert not any(n.fall_off for n in short.notes)                           # one pulse: no fall-off
    assert part.info['fall_offs'] == 1


def test_build_lead_expr_slides_up_a_slurred_leap_on_one_string():
    evs = [_LegatoEv(0, 1, 82), _LegatoEv(1, 2, 86, slur=True), _LegatoEv(2, 3, 84), _LegatoEv(3, 7, 81, melisma=True)]
    part = AR.build_lead_expr(_legato_song(evs, lines=[(0, 7)]))
    assert [(n.string, n.fret) for n in part.notes] == [(5, 18), (5, 22), (5, 20), (5, 17)]   # high E only
    assert [n.slide for n in part.notes] == [False, True, False, False]   # 4 frets up: a slide, not a hammer-on
    assert [n.legato for n in part.notes] == [False, False, False, True]  # 3 frets down: a pull-off
    assert [n.vibrato for n in part.notes] == [False, False, False, True]
    assert (part.info['slides'], part.info['legato'], part.info['vibrato']) == (1, 1, 1)


def _slide_melody():
    """Three notes of one printed line: a 4-semitone leap up into a long downbeat note (the one flagged slide)."""
    evs = [_LegatoEv(0, 1, 55), _LegatoEv(1, 2, 57), _LegatoEv(2, 3, 57), _LegatoEv(3, 4, 55), _LegatoEv(4, 8, 59)]
    song = _legato_song(evs, lines=[(0, 8)])
    song.measure_at = lambda q: SimpleNamespace(ts=(4, 4), start=Fr(int(q // 4) * 4), length=Fr(4), vidx=1, key=0)
    return song


def test_build_lead_expr_slides_a_flagged_leap_without_a_slur():
    song = _slide_melody()
    assert AR.slide_flags(song, AR.melody_events(song)) == [False, False, False, False, True]
    part = AR.build_lead_expr(song)
    assert [n.slide for n in part.notes] == [False, False, False, False, True]
    assert part.notes[3].string == part.notes[4].string
    assert part.notes[4].fret - part.notes[3].fret == 4
    assert part.info['slides'] == 1
    assert part.info['legato'] == 0
    assert AR.build_melody_expr(song).info['slides'] <= 1


def test_lead_low_expr_slide_keeps_one_finger_and_passes_check_rs(tmp_path):
    song = _slide_melody()
    part = AR.on_guitar(song, AR.build_melody_expr(song), 'lead_low_expr')
    assert sum(n.slide for n in part.notes) == part.info['slides']


def test_a_flagged_slide_is_written_as_slide_to_and_passes_check_rs(song, tmp_path):
    ev = AR.melody_events(song)
    part = AR.Part('lead_expr', 6)
    for i, (s, e, m) in enumerate(ev):
        part.notes.append(AR.Note(s, e, m, 3, 5 + 3 * (i % 2), slide=i % 2 == 1))
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    phrases = {p.get('time') for p in root.findall('phraseIterations/phraseIteration')}
    xs = root.findall('levels/level/notes/note')
    # a slide into a phrase start is simply played picked: no link into a phrase iteration's first note
    assert all(nxt.get('time') not in phrases for x, nxt in zip(xs, xs[1:]) if x.get('linkNext') == '1')
    p = tmp_path / '001_lead_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_anchors_move_with_the_finger_at_a_slide_target():
    assert rsxml._anchors([(0, 3), (1, 7), (2, 8)], {'1.000': (3, 7)}) == [(0, 1), (1, 5)]   # finger 3 slides 3 -> 7
    assert rsxml._anchors([(0, 3), (1, 7)]) == [(0, 1), (1, 4)]
    assert rsxml._slide_targets([(0, dict(time='0.000', fret=3, slideTo=7)), (1, dict(time='1.000', fret=7)),
                                 (2, dict(time='2.000', fret=8))]) == {'1.000': (3, 7)}


def test_hand_techniques_give_fingers_and_keep_the_hand_still_into_a_pull_off():
    notes = [(1.0, dict(time='1.000', fret=5, leftHand=-1)),
             (2.0, dict(time='2.000', fret=0, leftHand=-1, pullOff=1, hopo=1)),
             (3.0, dict(time='3.000', fret=9, leftHand=-1)),
             (4.0, dict(time='4.000', fret=7, leftHand=-1, pullOff=1, hopo=1)),
             (5.0, dict(time='5.000', fret=8, leftHand=-1, pullOff=1, hopo=1))]
    rsxml._hand_techniques(notes, [(0.5, 4), (3.0, 7), (4.0, 6)])
    assert [a['leftHand'] for _, a in notes] == [2, -1, 3, 2, 3]           # open string: no finger
    assert notes[1][1]['pullOff'] == 1                                     # an open pull-off may come with a shift
    assert (notes[3][1]['pullOff'], notes[3][1]['hopo']) == (0, 0)          # an anchor starts at it: dropped
    assert notes[4][1]['pullOff'] == 1
    assert rsxml._anchor_at([(1.0, 3)], 0.5) == 3


def test_xml_of_the_legato_lead(song, tmp_path, monkeypatch):
    mel = AR.melody_events(song)
    monkeypatch.setattr(AR, 'legato_onsets', lambda s: {m[0] for m in mel})     # every note slurred
    part = AR.build_lead_expr(song)
    assert part.info['legato'] > 0
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    assert 'hopo="1"' in re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    root = ET.fromstring(text)
    xs = root.findall('levels/level/notes/note')
    assert len(xs) == 2 * len(part.notes)                                  # two verses
    anchors = [(float(a.get('time')), int(a.get('fret'))) for a in root.findall('levels/level/anchors/anchor')]
    flagged = 0
    for i, x in enumerate(xs):
        fret, hand = int(x.get('fret')), int(x.get('leftHand'))
        assert hand == (-1 if fret == 0 else fret - rsxml._anchor_at(anchors, float(x.get('time'))) + 1)
        h, p = int(x.get('hammerOn')), int(x.get('pullOff'))
        assert int(x.get('hopo')) == h + p
        if h or p:
            flagged += 1
            prev = xs[i - 1]
            assert prev.get('string') == x.get('string')
            assert (int(prev.get('fret')) < fret) == bool(h)
            if p and fret > 0:
                # the hand never moves into a fretted pull-off (a legato chain may move it at a hammer-on)
                assert rsxml._anchor_at(anchors, float(prev.get('time'))) == rsxml._anchor_at(anchors, float(x.get('time')))
    assert int(xs[len(part.notes)].get('hopo')) == 0       # the second verse's first note: its predecessor is not before it
    assert flagged > 0
    p = tmp_path / '001_lead_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def _pick_song(measures):
    """A song stub with real measures [(start, length, ts)] for the pick pendulum."""
    ms = [SimpleNamespace(vidx=i, start=Fr(s), length=Fr(ln), ts=ts, end=Fr(s) + Fr(ln))
          for i, (s, ln, ts) in enumerate(measures)]
    return SimpleNamespace(measure_at=lambda q: next((m for m in ms if m.start <= q < m.end), ms[-1]))


def test_pick_pendulum_down_on_beats_and_even_steps_of_each_beats_grid():
    song = _pick_song([(0, 4, (4, 4))])
    onsets = [0, Fr(1, 2), 1, Fr(3, 2), Fr(7, 4), 2, Fr(7, 3), Fr(8, 3), Fr(7, 2)]
    ev = [[s, s + Fr(1, 4), 60] for s in onsets]
    # eighths D U; eighth + two sixteenths D D U; a triplet D U D; a rest on beat 4, then its off-beat: U
    assert AR.pick_up_flags(song, ev) == [False, True, False, False, True, False, True, False, True]


def test_pick_pendulum_counts_a_pickup_from_the_end_of_its_bar_and_compound_meters_on_eighths():
    song = _pick_song([(0, Fr(1, 2), (4, 4)), (Fr(1, 2), 4, (4, 4))])      # an eighth pickup: the 'and' of beat 4
    assert AR.pick_up_flags(song, [[0, Fr(1, 2), 60], [Fr(1, 2), 1, 62]]) == [True, False]
    assert AR.metric_position(song, Fr(1, 4)) == (Fr(-1, 2), Fr(3, 4))    # beat 4 starts half a beat before 0
    song = _pick_song([(0, 3, (6, 8))])                                     # dotted-quarter pulse
    ev = [[Fr(k, 2), Fr(k + 1, 2), 60] for k in range(6)]
    assert AR.pick_up_flags(song, ev) == [False, True, False] * 2


def test_lead_expr_writes_pick_directions_only_on_the_chosen_song(song, tmp_path, monkeypatch):
    plain = AR.build_lead_expr(song)
    assert 'pick_up' not in plain.info
    assert not any(n.pick_up for n in plain.notes)
    assert not any(AR.pick_up_flags(song, AR.melody_events(song)))      # the fixture's melody is all on the beat
    monkeypatch.setattr(AR, 'pick_up_flags', lambda s, ev: [i % 2 == 1 for i in range(len(ev))])
    monkeypatch.setattr(song, 'pick_direction', True)
    part = AR.build_lead_expr(song)
    ups = [i % 2 == 1 for i in range(len(part.notes))]
    assert [n.pick_up for n in part.notes] == ups
    assert part.info['pick_up'] == sum(ups) > 0
    assert [(n.string, n.fret) for n in part.notes] == [(n.string, n.fret) for n in plain.notes]
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    assert 'pickDirection="1"' in re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    xs = ET.fromstring(text).findall('levels/level/notes/note')
    assert [int(x.get('pickDirection')) for x in xs[:len(part.notes)]] == [int(u) for u in ups]
    p = tmp_path / '001_lead_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    text = rsxml.instrument_xml(plain, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    assert 'pickDirection="1"' not in text


def test_build_melody_expr_plays_the_melody_low_with_hopos_and_vibrato():
    evs = [_LegatoEv(0, 1, 60), _LegatoEv(1, 2, 62, slur=True), _LegatoEv(2, 3, 64, melisma=True),
           _LegatoEv(3, 4, 62, slur=True), _LegatoEv(4, 8, 55, fermata=True)]
    part = AR.build_bass(_legato_song(evs, lines=[(0, 8)]), variant='bass_melody_expr')
    assert part.name == 'bass_melody_expr'
    assert part.strings == 4
    assert part.open == [28, 33, 38, 43]
    assert [(n.midi, n.string, n.fret) for n in part.notes] == [(36, 1, 3), (38, 2, 0), (40, 2, 2), (38, 2, 0), (31, 0, 3)]
    assert [n.legato for n in part.notes] == [False, False, True, True, False]     # D string 0 -> 2 -> 0
    assert [n.vibrato for n in part.notes] == [False, False, False, False, True]   # the fermata
    assert part.info == {'notes': 5, 'chords': 0, 'octave_shift': -24, 'folded': 0, 'events': 5, 'drop_d': False,
                         'highest_fret': 3, 'slurred': 3, 'legato': 2, 'slides': 0, 'vibrato': 1,
                         'fall_offs': 1, 'harmonics': 0}                           # the last note, fret 3, 4 beats
    assert [n.fall_off for n in part.notes] == [False] * 4 + [True]
    plain = AR.build_bass(_legato_song(evs), variant='bass_melody')
    assert [n.midi for n in plain.notes] == [n.midi for n in part.notes]


def test_bass_fingers_are_simandl_low_and_one_per_fret_high():
    assert [rsxml._finger(f, 2, True) for f in (1, 2, 3, 4, 5, 6)] == [1, 1, 2, 4, 4, 4]
    assert [rsxml._finger(f, 6, True) for f in (6, 7, 8)] == [1, 2, 4]               # fret 6 is still low
    assert [rsxml._finger(f, 7, True) for f in (7, 8, 9, 10)] == [1, 2, 3, 4]        # from fret 7: one per fret
    assert [rsxml._finger(f, 2, False) for f in (2, 3, 4, 5)] == [1, 2, 3, 4]        # the guitar
    notes = [(1.0, dict(time='1.000', fret=4, leftHand=-1)), (2.0, dict(time='2.000', fret=0, leftHand=-1))]
    rsxml._hand_techniques(notes, [(0.5, 2)], bass=True)
    assert [a['leftHand'] for _, a in notes] == [4, -1]


def test_xml_of_the_legato_bass_melody(song, tmp_path, monkeypatch):
    mel = AR.melody_events(song)
    monkeypatch.setattr(AR, 'legato_onsets', lambda s: {m[0] for m in mel})     # every note slurred
    part = AR.build_melody_expr(song)
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass', 1, 0)
    root = ET.fromstring(text)
    xs = root.findall('levels/level/notes/note')
    assert len(xs) == 2 * len(part.notes)                                  # two verses
    anchors = [(float(a.get('time')), int(a.get('fret'))) for a in root.findall('levels/level/anchors/anchor')]
    for x in xs:
        fret, hand = int(x.get('fret')), int(x.get('leftHand'))
        anchor = rsxml._anchor_at(anchors, float(x.get('time')))
        assert hand == (-1 if fret == 0 else rsxml._finger(fret, anchor, True))
    assert ('hopo="1"' in text) == (part.info['legato'] > 0)
    p = tmp_path / '001_bass_melody_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_xml_of_slides_and_vibrato(song, tmp_path):
    """Every second note slides up 3 frets, the others are pulled off back down, every fourth has vibrato."""
    part = AR.Part('lead_expr', 6)
    for i, (s, e, m) in enumerate(AR.melody_events(song)):
        part.notes.append(AR.Note(s, e, m, 3, 5 + 3 * (i % 2), slide=i % 2 == 1, legato=i % 2 == 0 and i > 0,
                                  vibrato=i % 4 == 0))
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    props = re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    assert 'slides="1"' in props
    assert 'vibrato="1"' in props
    root = ET.fromstring(text)
    xs = root.findall('levels/level/notes/note')
    phrases = {p.get('time') for p in root.findall('phraseIterations/phraseIteration')}
    slides = 0
    for x, nxt in zip(xs, xs[1:]):
        if x.get('linkNext') == '1':
            slides += 1
            assert x.get('slideTo') == nxt.get('fret') == '8'
            assert x.get('fret') == '5'
            assert round(float(x.get('time')) + float(x.get('sustain')), 3) == float(nxt.get('time'))
            assert x.get('leftHand') == nxt.get('leftHand')                 # the finger slides with the hand
            assert nxt.get('time') not in phrases
    assert slides > 0
    assert all(float(x.get('sustain')) > 0 for x in xs if x.get('vibrato') == '80')
    assert any(x.get('vibrato') == '80' for x in xs)
    p = tmp_path / '001_lead_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_xml_of_the_plain_lead_has_no_techniques(song):
    text = rsxml.instrument_xml(AR.build_lead(song), rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Lead', 'lead')
    assert 'hammerOn="1"' not in text
    assert 'pullOff="1"' not in text
    assert 'hopo="1"' not in text


@pytest.mark.parametrize('build, path', [(AR.build_lead, 'lead'), (AR.build_rhythm_finger, 'rhythm'),
                                         (AR.build_bass, 'bass'),
                                         (lambda s: AR.build_bass(s, variant='bass_melody'), 'bass')])
def test_every_part_fingers_its_fretted_single_notes(song, tmp_path, build, path):
    part = build(song)
    assert all(n.finger == -1 for n in part.notes)                        # rsxml's job, from the anchors
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Part', path)
    root = ET.fromstring(text)
    anchors = [(float(a.get('time')), int(a.get('fret'))) for a in root.findall('levels/level/anchors/anchor')]
    xs = root.findall('levels/level/notes/note')
    assert any(int(x.get('fret')) > part.capo for x in xs)
    for x in xs:
        fret, hand = int(x.get('fret')), int(x.get('leftHand'))
        anchor = rsxml._anchor_at(anchors, float(x.get('time')))
        assert hand == (rsxml._finger(fret, anchor, path == 'bass') if fret > part.capo else -1)
    p = tmp_path / '001_part.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_fingers_keep_a_given_one_and_skip_the_string_at_the_capo():
    notes = [(1.0, dict(time='1.000', fret=5, leftHand=4)), (2.0, dict(time='2.000', fret=2, leftHand=-1)),
             (3.0, dict(time='3.000', fret=3, leftHand=-1))]
    rsxml._hand_techniques(notes, [(0.5, 3)], capo=2)
    assert [a['leftHand'] for _, a in notes] == [4, -1, 1]



# --------------------------------------------------------------------------- rhythm_pattern

def test_bar_strokes_per_meter():
    assert AR.bar_strokes(4, 2) == 'D-DU-UDU'                   # 4/4 "old faithful"
    assert AR.bar_strokes(3, 2) == 'D-DUDU'
    assert AR.bar_strokes(2, 2) == 'D-DU'
    assert AR.bar_strokes(2, 3) == 'D-UD-U'                     # 6/8 on the dotted-quarter pulse
    assert AR.bar_strokes(4, 3) == 'D-U' * 4                    # 12/8
    assert AR.bar_strokes(6, 2) == 'D-DUDU' * 2                 # 6/4: twice the 3/4 pattern
    assert AR.bar_strokes(8, 2) == 'D-DU-UDU' * 2
    assert AR.bar_strokes(7, 2) == 'D-DU-UDU' + 'D-DUDU'        # 7/4 = 4 + 3
    assert AR.bar_strokes(5, 2) == 'D-DUDU' + 'D-DU'            # 5/4 = 3 + 2
    assert AR.bar_strokes(11, 2) == 'D-DU-UDU' * 2 + 'D-DUDU'
    assert AR.bar_strokes(13, 2) == 'D-DU-UDU' * 2 + 'D-DUDU' + 'D-DU'
    assert AR.bar_strokes(1, 2) == 'D-'                         # one pulse: the start of the 2-pulse pattern


def test_up_shape_keeps_the_upper_strings():
    assert AR.up_shape((-1, 3, 2, 0, 1, 0), (-1, 3, 2, -1, 1, -1)) == ((-1, -1, 2, 0, 1, 0), (-1, -1, 2, -1, 1, -1))
    assert AR.up_shape((3, 2, 0, 0, 0, 3), (2, 1, -1, -1, -1, 3))[0] == (-1, -1, 0, 0, 0, 3)
    assert AR.up_shape((-1, -1, 0, 2, 3, 2), (-1, -1, -1, 1, 3, 2))[0] == (-1, -1, -1, 2, 3, 2)   # four played: three


def test_build_rhythm_pattern_strums_the_pattern(song):
    part = AR.build_rhythm_pattern(song)
    assert part.name == 'rhythm_pattern'
    assert part.capo == AR.build_rhythm(song, False).capo
    assert [(float(st.start), st.up, st.accent) for st in part.strums[:6]] == [
        (0, False, True), (1, False, False), (1.5, True, False), (2.5, True, False), (3, False, False), (3.5, True, False)]
    assert len(part.strums) == 24
    assert sum(st.up for st in part.strums) == 12
    assert [float(st.start) for st in part.strums if st.accent] == [0, 4, 8, 12]
    for a, b in zip(part.strums, part.strums[1:]):              # the strums tile the song
        assert a.end == b.start
    for st in part.strums:
        full = part.templates[part.regions[st.region][2]]
        tpl = part.templates[st.chord]
        assert tpl.name == full.name           # a shape of three strings (the G7 here) is its own up strum
        assert tpl.frets == (AR.up_shape(full.frets, full.fingers)[0] if st.up else full.frets)
    assert any(len([f for f in part.templates[st.chord].frets if f >= 0]) == 4 for st in part.strums if st.up)
    assert part.info['intro'] == 'D-DU-UDU'
    assert part.info['patterns'] == ['D-DU-UDU']
    assert part.info['up_strums'] == 12
    assert part.info['accents'] == 4
    assert part.info['templates'] == len(part.templates)


def test_pattern_strokes_at_a_chord_change_off_the_pattern(song):
    grid = AR.finger_grid(song)
    got = AR._pattern_strokes(song, grid, Fr(9, 2), Fr(6))        # starts on a skipped off-beat: up
    assert [(float(t), up, acc) for t, up, acc in got] == [(4.5, True, False), (5, False, False), (5.5, True, False)]
    got = AR._pattern_strokes(song, grid, Fr(6), Fr(8))           # starts on the skipped beat 3: down
    assert [(float(t), up) for t, up, _ in got] == [(6, False), (6.5, True), (7, False), (7.5, True)]
    assert AR._pattern_strokes(song, grid, Fr(1, 3), Fr(1))[0] == (Fr(1, 3), True, False)   # off the grid: up


def test_rhythm_slashes_win_over_the_pattern(song):
    song2 = SongScore(song.path, {'lyric_lines': 2})
    song2.slashes = [(Fr(4), Fr(5)), (Fr(5), Fr(6))]
    got = AR._pattern_strokes(song2, AR.finger_grid(song2), Fr(4), Fr(8))
    assert [(float(t), up, acc) for t, up, acc in got] == [(4, False, True), (5, False, False), (6.5, True, False),
                                                           (7, False, False), (7.5, True, False)]


def test_song_strum_patterns_of_a_compound_meter(tmp_path):
    from conftest import build_score
    s = SongScore(build_score(tmp_path / '001_Hat_nyolcad.musicxml', ts='6/8'))
    assert AR.song_strum_patterns(s) == ['D-UD-U']


def test_build_rhythm_pattern_without_chords():
    class NoChords:
        chords = []
        length = Fr(8)
        first_ts = (4, 4)
        measures = []
    part = AR.build_rhythm_pattern(NoChords)
    assert part.strums == []
    assert part.templates == []
    assert part.info['intro'] == ''


def test_xml_of_the_pattern_rhythm(song, tmp_path):
    part = AR.build_rhythm_pattern(song)
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm', 'rhythm')
    chords = ET.fromstring(text).findall('levels/level/chords/chord')
    passes = len(chords) // len(part.strums)                     # the plan plays the verse more than once
    assert passes >= 1
    assert len(chords) == passes * len(part.strums)
    assert [c.get('strum') for c in chords] == ['up' if st.up else 'down' for st in part.strums] * passes
    accented = [c for c in chords if c.get('accent') == '1']
    assert len(accented) == 4 * passes
    assert all(n.get('accent') == '1' for c in accented for n in c.findall('chordNote'))
    p = tmp_path / '001_rhythm_pattern.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_xml_of_the_plain_rhythm_has_no_accents(song):
    text = rsxml.instrument_xml(AR.build_rhythm(song, False), rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal',
                                'Rhythm', 'rhythm')
    assert 'accent="1"' not in text
    assert 'strum="up"' not in text


def test_intro_lines_add_a_songs_own_detail_and_the_style_of_the_tone():
    package = {'heading': {'H': 'Piros csomag', 'E': 'Red package'}}
    slots = {inst: [PK.entry(k) for k in keys] for inst, keys in
             (('lead', ['lead']), ('rhythm', ['rhythm_pattern', 'rhythm_simple']), ('bass', ['bass']))}
    assert AR.intro_lines(package, slots, 'E', {'rhythm_pattern': 'D-DU-UDU'}) == [
        'Red package', 'Lead: melody / indie pop', 'Rhythm: strumming D-DU-UDU / 60s folk rock',
        'Rhythm2: simple chords / 60s folk rock', 'Bass: low octave / 70s soft rock']
    assert AR.intro_lines(package, slots, 'H')[2] == 'Ritmus: pengetés / 60s folk rock'
    # a tone without a style (or one the catalogue lacks) adds nothing
    assert AR.intro_lines(package, slots, 'E', tones={})[1:] == [
        'Lead: melody', 'Rhythm: strumming', 'Rhythm2: simple chords', 'Bass: low octave']


def test_intro_line_prefix_follows_the_place_in_the_package():
    package = {'heading': {'H': 'Kék csomag', 'E': 'Blue package', 'X': 'Blaues Paket'}}
    # a bonus variant in the main slot gets the plain word, a main variant in the second slot the number
    slots = {'lead': [], 'rhythm': [PK.entry('rhythm_simple'), PK.entry('rhythm')],
             'bass': [PK.entry('bass_high'), PK.entry('bass')]}
    assert AR.intro_lines(package, slots, 'H', tones={})[1:] == [
        'Ritmus: egyszerű akkordok', 'Ritmus2: írott akkordok', 'Basszus: írott oktáv', 'Basszus2: mély oktáv']
    assert AR.intro_lines(package, slots, 'X', tones={})[1:] == [
        'Rhythmus: einfache Akkorde', 'Rhythmus2: notierte Akkorde', 'Bass: notierte Oktave', 'Bass2: tiefe Oktave']
    assert AR._intro_line('bass', 1, 'E', 'no colon') == 'no colon'


def test_intro_line_of_a_variant_standing_twice_names_its_tone():
    package = {'heading': {'H': 'Kék csomag', 'E': 'Blue package', 'X': 'Blaues Paket'}}
    slots = {'lead': [PK.entry('lead', 'lead_clean'), PK.entry('lead', 'guitar_12string')],
             'rhythm': [PK.entry('rhythm'), PK.entry('rhythm', 'guitar_acoustic')], 'bass': [PK.entry('bass')]}
    assert AR.intro_lines(package, slots, 'H')[1:5] == [
        'Lead: dallam / indie pop', 'Lead2: dallam (12 húros) / 90s grunge', 'Ritmus: írott akkordok / 70s reggae',
        'Ritmus2: írott akkordok (akusztikus) / 60s folk rock']
    assert AR.intro_lines(package, slots, 'E')[2] == 'Lead2: melody (12-string) / 90s grunge'
    assert AR.intro_lines(package, slots, 'X')[2] == 'Lead2: Melodie (12-saitig) / 90s grunge'
    # a detail of the song comes before the label
    slots = {'lead': [PK.entry('lead')], 'bass': [PK.entry('bass')],
             'rhythm': [PK.entry('rhythm_pattern'), PK.entry('rhythm_pattern', 'guitar_tremolo')]}
    assert AR.intro_lines(package, slots, 'E', {'rhythm_pattern': 'D-DU'})[3] ==         'Rhythm2: strumming D-DU (tremolo) / 60s swamp rock'
    # a tone the given catalogue lacks: no label
    assert AR.intro_lines(package, slots, 'E', tones={})[3] == 'Rhythm2: strumming'


# --------------------------------------------------------------------------- rhythm_full

def test_build_rhythm_full_strums_textbook_shapes(song):
    part, plain = AR.build_rhythm_full(song), AR.build_rhythm(song, False)
    assert part.name == 'rhythm_full'
    assert part.capo == plain.capo
    assert [(t.name, t.frets, t.fingers) for t in part.templates] == [
        ('C', (-1, 3, 2, 0, 1, 0), (-1, 3, 2, -1, 1, -1)),
        ('G7', (3, 2, 0, 0, 0, 1), (3, 2, -1, -1, -1, 1)),            # the plain rhythm: xxx001
        ('F/A', (-1, 0, 3, 2, 1, 1), (-1, -1, 4, 3, 1, 2)),           # the plain rhythm: x032xx
        ('Cmaj7', (-1, 3, 2, 0, 0, 0), (-1, 2, 1, -1, -1, -1))]
    assert [(st.start, st.end) for st in part.strums] == [(st.start, st.end) for st in plain.strums]   # one per beat
    assert [r[:2] for r in part.regions] == [r[:2] for r in plain.regions]
    assert part.info == {'capo': 0, 'chords': 4, 'templates': 4, 'kept_fingers': 1, 'barre_templates': 0,
                         'resolutions': 0}


def test_kept_fingers():
    assert AR.kept_fingers(None, (3, 2, 0, 0, 0, 3)) == 0
    assert AR.kept_fingers((-1, 3, 2, 0, 1, 0), (-1, 0, 2, 2, 1, 0)) == 2       # C -> Am keeps the D and B strings
    assert AR.kept_fingers((0, 2, 2, 0, 0, 0), (0, 2, 2, 1, 0, 0)) == 2         # an open string is no finger


def test_rhythm_full_keeps_fingers_of_the_previous_chord(song, monkeypatch):
    def voicing(frets, cost):
        return CH.Voicing(frets, (-1,) * 6, cost, False)
    shapes = {'C': [voicing((-1, 3, 2, 0, 3, 0), 3.8)],
              'G7': [voicing((3, 2, 0, 0, 0, 1), 2.2), voicing((3, 2, 0, 0, 3, 1), 2.6)],      # the 2nd keeps 1
              'F/A': [voicing((-1, 0, 3, 2, 1, 1), 5.0), voicing((-1, 0, 3, 2, 3, 1), 5.1),    # 1 and 2 kept
                      voicing((-1, 0, 3, 2, 1, 2), 5.1)],                                    # 0 kept
              'Cmaj7': []}                                                               # nothing strummable: dropped
    monkeypatch.setattr(AR.CH, 'strummed_voicings', lambda sp, capo: shapes[CH.spec_name(sp)])
    part = AR.build_rhythm_full(song)
    assert [t.frets for t in part.templates] == [(-1, 3, 2, 0, 3, 0), (3, 2, 0, 0, 3, 1), (-1, 0, 3, 2, 3, 1)]
    assert len(part.regions) == 3
    assert part.info['kept_fingers'] == 1 + 2
    shapes['G7'].reverse()                                       # equally keeping shapes: the first (cheapest) one
    shapes['C'] = [voicing((-1, 3, 2, 0, 1, 0), 3.8)]
    assert AR.build_rhythm_full(song).templates[1].frets == (3, 2, 0, 0, 3, 1)


def test_build_rhythm_full_without_chords():
    class NoChords:
        chords = []
        length = Fr(8)
        first_ts = (4, 4)
        measures = []
    part = AR.build_rhythm_full(NoChords)
    assert part.strums == []
    assert part.templates == []
    assert part.info['chords'] == 0


def test_xml_of_the_full_rhythm(song, tmp_path):
    part = AR.build_rhythm_full(song)
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_full.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    shapes = {c.get('chordName'): tuple(int(c.get(f'fret{i}')) for i in range(6))
              for c in ET.fromstring(text).findall('chordTemplates/chordTemplate')}
    assert shapes['G7'] == (3, 2, 0, 0, 0, 1)


def _chord_song(song, chords):
    """The fixture song with the chords [(start, root, suffix)] instead of its own."""
    from sjjrs.score import Chord
    song2 = SongScore(song.path, {'lyric_lines': 2})
    song2.chords = [Chord(Fr(t), r, r, s, f'{CH.NAMES[r]}{s}') for t, r, s in chords]
    return song2


def test_is_resolution():
    spec = CH.make_spec
    assert AR.is_resolution(spec(9, 9, 'sus4'), spec(9, 9, ''))
    assert AR.is_resolution(spec(2, 2, 'sus2'), spec(2, 2, 'm'))
    assert AR.is_resolution(spec(0, 0, 'add9'), spec(0, 0, ''))
    assert not AR.is_resolution(spec(9, 9, 'sus4'), spec(2, 2, ''))          # another root
    assert not AR.is_resolution(spec(9, 9, 'sus4'), spec(9, 4, ''))          # another bass
    assert not AR.is_resolution(spec(9, 9, 'sus4'), spec(9, 9, '7'))         # not a plain triad
    assert not AR.is_resolution(spec(9, 9, '7'), spec(9, 9, ''))             # nothing suspended


def test_one_string_step():
    assert AR.one_string_step((-1, 0, 2, 2, 3, 0), (-1, 0, 2, 2, 2, 0)) == 4
    assert AR.one_string_step((-1, -1, 0, 2, 3, 0), (-1, -1, 0, 2, 3, 2)) == 5
    assert AR.one_string_step((-1, 0, 0, 2, 3, 0), (-1, 0, 2, 2, 2, 0)) is None        # two strings
    assert AR.one_string_step((-1, 0, 2, 2, 5, 0), (-1, 0, 2, 2, 2, 0)) is None        # 3 frets
    assert AR.one_string_step((-1, 0, 2, 2, 3, 0), (0, 0, 2, 2, 3, 0)) is None         # a string added
    assert AR.one_string_step((0, 2, 2, 1, 0, 0), (0, 2, 2, 1, 0, 0)) is None          # the same shape


def test_resolution_pair_picks_shapes_differing_in_one_string():
    a, b, st = AR.resolution_pair(CH.make_spec(9, 9, 'sus4'), CH.make_spec(9, 9, ''), 0)
    assert (a.frets, b.frets, st) == ((-1, 0, 2, 2, 3, 0), (-1, 0, 2, 2, 2, 0), 4)     # Asus4 x02230 -> A x02220
    a, b, st = AR.resolution_pair(CH.make_spec(2, 2, 'sus4'), CH.make_spec(2, 2, ''), 0)
    assert (a.frets, b.frets, st) == ((-1, -1, 0, 2, 3, 3), (-1, -1, 0, 2, 3, 2), 5)   # Dsus4 xx0233 -> D xx0232


def test_resolution_pair_without_a_one_string_pair(monkeypatch):
    shapes = {'Asus4': [CH.Voicing((-1, 0, 0, 2, 3, 0), (-1,) * 6, 1.0, False)],
              'A': [CH.Voicing((-1, 0, 2, 2, 2, 0), (-1,) * 6, 1.0, False)]}
    monkeypatch.setattr(AR.CH, 'strummed_voicings', lambda sp, capo, slack: shapes[CH.spec_name(sp)])
    assert AR.resolution_pair(CH.make_spec(9, 9, 'sus4'), CH.make_spec(9, 9, ''), 0) is None


def test_rhythm_full_resolves_sus_chords_by_pull_off_and_hammer_on(song, tmp_path):
    song2 = _chord_song(song, [(0, 9, 'sus4'), (4, 9, ''), (8, 2, 'sus2'), (12, 2, '')])
    part = AR.build_rhythm_full(song2, max_capo=0)          # (the plain rhythm would take capo 5)
    assert [(t.name, t.frets) for t in part.templates] == [
        ('Asus4', (-1, 0, 2, 2, 3, 0)), ('A', (-1, 0, 2, 2, 2, 0)),
        ('Dsus2', (-1, -1, 0, 2, 3, 0)), ('D', (-1, -1, 0, 2, 3, 2))]
    # the resolution's first beat is one note inside the sus hand shape, the resolved chord strummed from beat 2 on
    assert part.notes == [AR.Note(Fr(4), Fr(5), 61, 4, 2, hopo_from=3), AR.Note(Fr(12), Fr(13), 66, 5, 2, hopo_from=0)]
    assert part.regions == [(0, 5, 0), (5, 8, 1), (8, 13, 2), (13, 16, 3)]
    assert [float(st.start) for st in part.strums] == [0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15]
    assert all(part.regions[st.region][2] == st.chord for st in part.strums)
    assert part.info['resolutions'] == 2
    text = rsxml.instrument_xml(part, rsxml.Timeline(song2, make_plan(song2)), song2, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_full.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    root = ET.fromstring(text)
    notes = [(int(n.get('string')), int(n.get('fret')), n.get('pullOff'), n.get('hammerOn'), n.get('hopo'))
             for n in root.findall('levels/level/notes/note')]
    assert notes == [(4, 2, '1', '0', '1'), (5, 2, '0', '1', '1')] * (len(notes) // 2)
    assert notes  # once per pass
    assert root.find('arrangementProperties').get('hopo') == '1'


def test_rhythm_full_resolution_on_the_last_beat_keeps_the_sus_shape(song):
    part = AR.build_rhythm_full(_chord_song(song, [(0, 9, 'sus4'), (15, 9, '')]), max_capo=0)
    assert part.regions == [(0, 16, 0)]
    assert len(part.templates) == 2
    assert part.notes == [AR.Note(Fr(15), Fr(16), 61, 4, 2, hopo_from=3)]
    assert [float(st.start) for st in part.strums] == list(range(15))


# --------------------------------------------------------------------------- rhythm_boomchick

def test_boomchick_roles_per_meter():
    assert AR.boomchick_roles(4, 2) == ['B', 'c', 'F', 'c']                     # root on 1, fifth on 3
    assert AR.boomchick_roles(3, 2) == ['B', 'c', 'c']                          # 3/4: root on 1 only
    assert AR.boomchick_roles(2, 2) == ['B', 'c']
    assert AR.boomchick_roles(2, 3) == ['B', 'c', 'c', 'F', 'c', 'c']           # 6/8, every eighth
    assert AR.boomchick_roles(6, 2) == ['B', 'c', 'c', 'F', 'c', 'c']           # 6/4 = 3 + 3
    assert AR.boomchick_roles(7, 2) == ['B', 'c', 'F', 'c', 'B', 'c', 'c']      # 7/4 = 4 + 3
    assert AR.boomchick_roles(1, 2) == ['B']


def test_fifth_of():
    assert AR.fifth_of(CH.make_spec(0, 0, '')) == 7
    assert AR.fifth_of(CH.make_spec(11, 11, 'dim')) == 5
    assert AR.fifth_of(CH.make_spec(0, 0, 'aug')) == 8
    assert AR.fifth_of(CH.Spec(0, 0, frozenset({0, 4}), (frozenset({0, 4}),))) is None


def test_alternate_bass_below_or_inside_the_shape():
    assert AR.alternate_bass((-1, 3, 2, 0, 1, 0), 7) == (0, 3)        # C: G on the low E's 3rd fret
    assert AR.alternate_bass((-1, -1, 0, 2, 3, 2), 9) == (1, 0)       # D: the open A
    assert AR.alternate_bass((-1, 0, 2, 2, 2, 0), 4) == (0, 0)        # A: the open low E
    assert AR.alternate_bass((3, 2, 0, 0, 0, 3), 2) == (2, 0)         # G: the open D of the shape
    assert AR.alternate_bass((0, 2, 2, 1, 0, 0), 11) == (1, 2)        # E: the B on the A string
    assert AR.alternate_bass((-1, 0, 3, 2, 1, 1), 0) is None          # F/A: C neither below nor low in the shape
    assert AR.alternate_bass((-1, 5, 7, 7, 6, 5), 9) == (0, 5)        # a barre: within reach below
    assert AR.alternate_bass((-1, 3, 2, 0, 1, 0), None) is None
    assert AR.alternate_bass((-1,) * 6, 7) is None


def test_chick_shape_strums_above_the_bass_strings():
    assert AR.chick_shape((-1, 3, 2, 0, 1, 0), (-1, 3, 2, -1, 1, -1), 1) == (
        (-1, -1, 2, 0, 1, 0), (-1, -1, 2, -1, 1, -1))
    assert AR.chick_shape((3, 2, 0, 0, 0, 3), (2, 1, -1, -1, -1, 3), 2)[0] == (-1, -1, -1, 0, 0, 3)
    assert AR.chick_shape((-1, -1, -1, 4, 3, 2), (-1, -1, -1, 3, 2, 1), 4)[0] == (-1, -1, -1, -1, 3, 2)   # top two


def test_build_rhythm_boomchick_alternates_bass_and_strums(song):
    part = AR.build_rhythm_boomchick(song)
    assert part.name == 'rhythm_boomchick'
    assert part.capo == AR.build_rhythm(song, False).capo == 0
    assert [r[:2] for r in part.regions] == [r[:2] for r in AR.build_rhythm_full(song).regions]
    # C: the root C on beat 1 (A string 3), G on the low E's 3rd fret on beat 3, strums of D-G-B-E between
    assert [(float(n.start), n.string, n.fret, n.midi) for n in part.notes[:2]] == [(0, 1, 3, 48), (2, 0, 3, 43)]
    assert [float(st.start) for st in part.strums[:2]] == [1, 3]
    assert part.templates[part.strums[0].chord].frets == (-1, -1, 2, 0, 1, 0)
    assert len(part.notes) == len(part.strums) == 8
    events = sorted([(n.start, n.end) for n in part.notes] + [(st.start, st.end) for st in part.strums])
    for a, b in zip(events, events[1:]):                        # the strokes tile the song, one per beat
        assert a[1] == b[0]
        assert b[0] - a[0] == 1
    for st in part.strums:
        assert part.templates[st.chord].name == part.templates[part.regions[st.region][2]].name
    assert part.info == {'capo': 0, 'chords': 4, 'templates': len(part.templates), 'bass_notes': 8, 'strums': 8}


def test_boomchick_without_a_fifth_repeats_the_bass_note(song):
    part = AR.build_rhythm_boomchick(_chord_song(song, [(0, 5, '')]), max_capo=0)        # F: no reachable C
    assert {(n.string, n.fret) for n in part.notes} == {(0, 1)}


def test_boomchick_strokes_at_a_chord_change_and_on_slashes(song):
    grid = AR.finger_grid(song)
    # a change on beat 2 strums; its first bass stroke (beat 3) is the root, the next bar's beat 3 the fifth
    assert AR._boomchick_strokes(song, grid, Fr(5), Fr(12)) == [
        (5, 'c'), (6, 'B'), (7, 'c'), (8, 'B'), (9, 'c'), (10, 'F'), (11, 'c')]
    assert AR._boomchick_strokes(song, grid, Fr(1, 3), Fr(2)) == [(Fr(1, 3), 'c'), (1, 'c')]    # off the pulses
    song2 = SongScore(song.path, {'lyric_lines': 2})
    song2.slashes = [(Fr(4), Fr(5)), (Fr(9, 2), Fr(6))]
    assert AR._boomchick_strokes(song2, grid, Fr(4), Fr(8)) == [(4, 'B'), (Fr(9, 2), 'c'), (6, 'F'), (7, 'c')]


def test_build_rhythm_boomchick_without_chords():
    class NoChords:
        chords = []
        length = Fr(8)
        first_ts = (4, 4)
        measures = []
    part = AR.build_rhythm_boomchick(NoChords)
    assert part.strums == []
    assert part.notes == []
    assert part.info['chords'] == 0


def test_xml_of_the_boomchick_rhythm(song, tmp_path):
    part = AR.build_rhythm_boomchick(song)
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_boomchick.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    root = ET.fromstring(text)
    passes = len(root.findall('levels/level/chords/chord')) // len(part.strums)
    assert passes >= 1
    assert len(root.findall('levels/level/notes/note')) == passes * len(part.notes)


# --------------------------------------------------------------------------- rhythm_triads

def test_triad_pitches_and_shapes():
    assert AR.triad_pitches(CH.make_spec(7, 7, '7')) == {7, 11, 2}              # G7: the seventh left out
    assert AR.triad_pitches(CH.make_spec(2, 2, 'sus4')) == {2, 7, 9}            # the suspended tone stays
    assert AR.triad_pitches(CH.Spec(0, 0, frozenset({0, 4}), (frozenset({4}),))) == {0, 4, 7}   # no fifth: the triad
    assert AR.triad_shapes({0, 4, 7}) == [(-1, -1, -1, 0, 1, 0), (-1, -1, -1, 5, 5, 3), (-1, -1, -1, 9, 8, 8)]
    assert AR.triad_shapes({7, 11, 2}, max_fret=9) == [(-1, -1, -1, 4, 3, 3), (-1, -1, -1, 7, 8, 7)]
    for frets in AR.triad_shapes({9, 0, 4}):                                    # Am: three tones, a hand's span
        assert len({(CH.OPEN[s] + frets[s]) % 12 for s in AR.TRIAD_STRINGS}) == 3
        fretted = [f for f in frets if f > 0]
        assert max(fretted) - min(fretted) <= AR.TRIAD_SPAN
        assert 0 not in frets or max(frets) <= CH.OPEN_POSITION


def test_next_triad_holds_common_tones_and_steps():
    c, f, g = (AR.triad_shapes(AR.triad_pitches(CH.make_spec(r, r, ''))) for r in (0, 5, 7))
    assert AR.next_triad(None, c) == (-1, -1, -1, 0, 1, 0)                     # the first chord: lowest on the neck
    assert AR.next_triad((-1, -1, -1, 0, 1, 0), f) == (-1, -1, -1, 2, 1, 1)     # C -> F: the C (B 1) held
    assert AR.next_triad((-1, -1, -1, 4, 3, 3), c) == (-1, -1, -1, 5, 5, 3)     # G -> C: the G (E 3) held
    assert AR.voice_motion((-1, -1, -1, 4, 3, 3), (-1, -1, -1, 5, 5, 3)) == 3
    assert AR.next_triad((-1, -1, -1, 9, 8, 8), g) == (-1, -1, -1, 7, 8, 7)     # high up: stays there


def test_triad_fingers():
    assert AR.triad_fingers((-1, -1, -1, 4, 3, 3)) == ((-1, -1, -1, 2, 1, 1), True)      # index barre on B-E
    assert AR.triad_fingers((-1, -1, -1, 2, 3, 2)) == ((-1, -1, -1, 1, 2, 1), True)
    assert AR.triad_fingers((-1, -1, -1, 5, 5, 3)) == ((-1, -1, -1, 3, 4, 1), False)
    assert AR.triad_fingers((-1, -1, -1, 0, 1, 0)) == ((-1, -1, -1, -1, 1, -1), False)
    assert AR.triad_fingers((-1, -1, -1, 0, 0, 0)) == ((-1,) * 6, False)
    # no barre across the open B (DLC Builder: BarreOverOpenStrings): one finger per note
    assert AR.triad_fingers((-1, -1, -1, 2, 0, 2)) == ((-1, -1, -1, 1, -1, 2), False)
    assert AR.triad_fingers((-1, -1, -1, 2, 2, 0)) == ((-1, -1, -1, 1, 1, -1), True)     # open string outside it


def test_build_rhythm_triads_leads_the_voices(song):
    part, plain = AR.build_rhythm_triads(song), AR.build_rhythm(song, False)
    assert part.name == 'rhythm_triads'
    assert part.capo == plain.capo == 0
    # C -> G7 (the seventh left out) -> F/A (the bass left out) -> Cmaj7 (as C): each the nearest inversion
    assert [(t.name, t.frets[3:], t.fingers[3:], t.barre) for t in part.templates] == [
        ('C', (0, 1, 0), (-1, 1, -1), False), ('G7', (4, 3, 3), (2, 1, 1), True),
        ('F/A', (2, 1, 1), (2, 1, 1), True), ('Cmaj7', (0, 1, 0), (-1, 1, -1), False)]
    assert all(t.frets[:3] == (-1, -1, -1) for t in part.templates)
    assert [(st.start, st.end) for st in part.strums] == [(st.start, st.end) for st in plain.strums]   # one per beat
    assert [r[:2] for r in part.regions] == [r[:2] for r in plain.regions]
    assert all(part.regions[st.region][2] == st.chord for st in part.strums)
    assert part.info == {'capo': 0, 'chords': 4, 'templates': 4, 'voice_motion': 9 + 6 + 3, 'held_tones': 1}


def test_build_rhythm_triads_with_a_capo_and_a_chord_without_shapes(song, monkeypatch):
    part = AR.build_rhythm_triads(_chord_song(song, [(0, 9, ''), (8, 4, '')]), max_capo=0)
    assert [(t.name, t.frets[3:]) for t in part.templates] == [('A', (2, 2, 0)), ('E', (1, 0, 0))]
    monkeypatch.setattr(AR, 'build_rhythm', lambda s, simple, max_capo: AR.Part('rhythm', 6, capo=2))
    part = AR.build_rhythm_triads(_chord_song(song, [(0, 9, ''), (8, 4, '')]))
    assert part.capo == 2
    assert [(t.name, t.frets[3:]) for t in part.templates] == [('G', (6, 5, 5)), ('D', (4, 5, 4))]  # absolute frets
    monkeypatch.setattr(AR, 'triad_shapes', lambda pcs: [])                     # nothing playable: the chord is dropped
    part = AR.build_rhythm_triads(song)
    assert part.regions == []
    assert part.strums == []
    assert part.info['chords'] == 4


def test_build_rhythm_triads_without_chords():
    class NoChords:
        chords = []
        length = Fr(8)
        first_ts = (4, 4)
        measures = []
    part = AR.build_rhythm_triads(NoChords)
    assert part.strums == []
    assert part.templates == []
    assert part.info['chords'] == 0


def test_xml_of_the_triad_rhythm(song, tmp_path):
    part = AR.build_rhythm_triads(song)
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_triads.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    shapes = {c.get('chordName'): tuple(int(c.get(f'fret{i}')) for i in range(6))
              for c in ET.fromstring(text).findall('chordTemplates/chordTemplate')}
    assert shapes['G7'] == (-1, -1, -1, 4, 3, 3)


# --------------------------------------------------------------------------- bass_hymn (sjjrs.hymnbass)

def _bars(n, ts=(4, 4), pickup=None, key=0):
    """n virtual measures (a pickup of `pickup` quarters first when given)."""
    out, t = [], Fr(0)
    full = Fr(ts[0] * 4, ts[1])
    lengths = ([Fr(pickup)] if pickup else []) + [full] * n
    for i, ln in enumerate(lengths):
        out.append(VMeasure(i, i, t, ln, ts, key, i == 0, 0))
        t += ln
    return out


C, G, CE, G7 = (CH.make_spec(0, 0, ''), CH.make_spec(7, 7, ''), CH.make_spec(0, 4, ''), CH.make_spec(7, 7, '7'))


def test_hymn_roles_steps_and_scale():
    assert [HB.role(pc, C) for pc in (0, 4, 7, 2)] == ['bass', 'third', 'fifth', 'passing']
    assert [HB.role(pc, CE) for pc in (4, 0, 7)] == ['bass', 'root', 'fifth']
    assert HB.role(5, G7) == 'seventh'
    assert HB.role(4, CH.make_spec(0, 0, '6')) == 'third'
    assert HB.role(9, CH.make_spec(0, 0, '6')) == 'other'
    assert [HB.step_class(d) for d in (0, -2, 5, -7, 9, 12, -19)] == ['repeat', 'step', 'third', 'fifth', 'sixth',
                                                                      'octave', 'octave']
    assert HB.scale(0) == {0, 2, 4, 5, 7, 9, 11}
    assert 10 in HB.scale(-1)
    assert 6 in HB.scale(1)


def test_hymn_metric_positions():
    ms = _bars(2, pickup=1)
    assert HB.position(ms, Fr(0)) is None                                    # the pickup bar
    assert [HB.position(ms, Fr(t)) for t in (1, 2, Fr(5, 2), Fr(9, 4))] == ['down', 'beat', 'off', None]
    assert HB.measure_at(ms, Fr(5)).vidx == 2
    six = _bars(1, ts=(6, 8))
    assert [HB.position(six, Fr(t)) for t in (0, Fr(3, 2), Fr(1, 2), Fr(1, 4))] == ['down', 'beat', 'off', None]
    assert HB.position(_bars(1), Fr(0)) == 'down'                            # one short bar alone is no pickup


def test_hymn_onsets_follow_the_melody_beats_fills_and_chords():
    ms = _bars(2, pickup=1)
    melody = [(Fr(0), Fr(1), 67),                                            # pickup: no onset
              (Fr(1), Fr(2), 67), (Fr(2), Fr(9, 4), 65), (Fr(9, 4), Fr(5, 2), 64),   # a sixteenth: off the grid
              (Fr(5, 2), Fr(3), 62), (Fr(3), Fr(6), 60)]                     # a held note: fill on the next beat
    chords = [(Fr(0), Fr(4), C), (Fr(4), Fr(17, 4), G), (Fr(17, 4), Fr(9), C)]
    assert HB.onsets(melody, chords, ms) == [1, 2, Fr(5, 2), 3, 4, Fr(17, 4)]
    assert HB.onsets(melody, [], ms) == []
    late = [(Fr(2), Fr(9), C)]                                               # nothing before the first chord
    assert HB.onsets(melody, late, ms)[0] == 2


def test_hymn_onsets_keep_a_subdivision_apart():
    ms = _bars(1)
    melody = [(Fr(0), Fr(1, 2), 60), (Fr(1, 2), Fr(1), 62)]
    chords = [(Fr(0), Fr(1, 4), C), (Fr(1, 4), Fr(4), G)]
    assert HB.onsets(melody, chords, ms) == [0, Fr(1, 4)]                    # the half beat is too close to a change


def test_hymn_line_starts_chords_on_their_bass_and_stops_at_melody_rests():
    ms = _bars(2)
    melody = [(Fr(0), Fr(1), 72), (Fr(1), Fr(2), 71), (Fr(2), Fr(3), 72), (Fr(4), Fr(8), 67)]   # a rest at 3-4
    chords = [(Fr(0), Fr(4), C), (Fr(4), Fr(8), CE)]
    line = HB.line(melody, chords, ms, Fr(8))
    assert [s for s, _, _ in line] == [0, 1, 2, 4, 5]
    assert line[0][2] % 12 == 0
    assert line[3][2] % 12 == 4  # chord starts: root, slash bass
    assert line[2][1] == 3                                                   # stops where the melody rests
    assert line[-1][1] == 8
    assert all(HB.LOW <= p <= HB.LOW + HB.RANGE for _, _, p in line)


def test_hymn_line_passing_tones_move_by_step():
    ms = _bars(3)
    melody = [(Fr(t), Fr(t + 1), 72) for t in range(12)]
    chords = [(Fr(0), Fr(4), C), (Fr(4), Fr(8), G), (Fr(8), Fr(12), C)]
    line = HB.line(melody, chords, ms, Fr(12))
    for (_, _, a), (s, _, b) in zip(line, line[1:]):
        sp = HB._chord_at(chords, s)[2]
        if HB.role(b % 12, sp) == 'passing':
            assert abs(b - a) <= 2
    assert HB.line([], [], ms, Fr(12)) == []


def test_hymn_costs_shape_the_line():
    ma, mb = 72, 74
    up, down = (40, 0.0, False), (43, 0.0, False)
    hard = HB.Costs(interval=0, parallel=5, doubled_third=0, contrary=1, passing=3)
    assert HB._transition(up, down, ma, mb, hard, HB.STEP_P) == 0           # similar motion, no parallel
    assert HB._transition(down, up, ma, mb, hard, HB.STEP_P) == -1          # contrary motion rewarded
    octave = HB._transition((48, 0, False), (50, 0, False), 72, 74, hard, HB.STEP_P)
    assert octave == 5                                                       # parallel octaves
    assert HB._transition((40, 0, True), (45, 0, False), None, None, hard, HB.STEP_P) == 3   # a passing tone left by a leap
    assert HB._unary(52, C, 'beat', False, 64, HB.Costs(doubled_third=1), HB.ROLE_P) == pytest.approx(
        1 - math.log(HB.ROLE_P['beat']['third']))
    assert HB._unary(43, C, 'beat', True, None, HB.Costs(), HB.ROLE_P) is None    # a chord start takes only its bass


def test_hymn_bass_of_a_song(song):
    line = AR.hymn_bass(song)
    starts = {c.start for c in song.chords}
    assert line
    assert all(s < e for s, e, _ in line)
    assert all(p % 12 == CH.make_spec(c.root, c.bass, c.suffix).bass for c in song.chords
               for s, _, p in line if s == c.start)
    assert starts & {s for s, _, _ in line}



# --------------------------------------------------------------------------- bass_expr / bass_high_expr

def _expr_bass_song():
    """The lowest voice C3 D3 (slurred) G3 | C3 G3 (a fifth up on the second beat) | C3 held."""
    notes = [(0, 1, 48), (1, 2, 50), (2, 4, 55), (4, 6, 48), (6, 8, 55), (8, 12, 48)]
    song, _ev = _bass_song(notes, lines=[(0, 8), (8, 16)], slurred=(1,), chords=[(0, 0), (8, 0)])
    song._melody_onsets = lambda: []
    return song


@pytest.mark.parametrize('key,source,shift', [('bass_expr', 'bass', -12), ('bass_high_expr', 'bass_high', 0)])
def test_bass_expr_is_the_source_line_with_techniques(key, source, shift):
    song = _expr_bass_song()
    plain, part = AR.build_bass(song, variant=source), AR.build_bass(song, variant=key)
    assert part.name == key
    assert part.strings == 4
    assert [(n.midi, n.start, n.end) for n in part.notes] == [(n.midi, n.start, n.end) for n in plain.notes]
    assert not any(n.slide or n.legato or n.fall_off for n in plain.notes)
    assert part.info['octave_shift'] == shift
    assert part.info['slurred'] == 1                                  # the left-hand slur D3
    assert part.info['legato'] == sum(n.legato for n in part.notes)
    assert part.info['slides'] == sum(n.slide for n in part.notes)
    assert part.info['fall_offs'] == sum(n.fall_off for n in part.notes)
    assert not any(n.vibrato for n in part.notes)
    for k in ('notes', 'chords', 'folded', 'events', 'drop_d'):
        assert part.info[k] == plain.info[k]


def test_bass_expr_marks_hammer_on_slide_and_fall_off_where_the_flags_say(monkeypatch):
    song = _expr_bass_song()
    n = 6
    monkeypatch.setattr(AR, 'bass_legato_flags', lambda s, ev: [i == 1 for i in range(n)])
    monkeypatch.setattr(AR, 'bass_slide_flags', lambda s, ev: [i == 3 for i in range(n)])
    monkeypatch.setattr(AR, 'fall_off_flags', lambda s, ev: [i == n - 1 for i in range(n)])
    part = AR.build_bass(song, variant='bass_high_expr')
    pos = [(x.string, x.fret) for x in part.notes]
    assert part.notes[1].legato == S2B.is_hopo_pair(pos[0], pos[1])
    assert part.notes[3].slide == S2B.is_slide_target_pair(pos[2], pos[3])
    assert part.notes[-1].fall_off == (part.notes[-1].fret >= S2B.FALL_OFF_MIN_FRET)
    assert not any(x.fall_off for x in part.notes[:-1])
    assert part.info['fall_offs'] == int(part.notes[-1].fall_off)


def test_bass_expr_exists_exactly_when_its_source_is_kept():
    song = _expr_bass_song()
    assert AR.BASS_EXPR_SOURCE == dict(bass_expr='bass', bass_high_expr='bass_high')
    for key, source in AR.BASS_EXPR_SOURCE.items():
        p, q = AR.build_bass(song, variant=key), AR.build_bass(song, variant=source)
        assert AR._keep_bass(song, 17, key, p) == AR._keep_bass(song, 17, source, q) is True
    low = SimpleNamespace(info=dict(octave_shift=-12, folded=9, events=10), strums=[], notes=[1])
    assert not AR._keep_bass(song, 17, 'bass_expr', low)             # too many folded notes: as the plain bass
    assert not AR._keep_bass(song, 17, 'bass', low)


def test_xml_of_bass_expr_passes_the_checker(tmp_path, song):
    part = AR.build_bass_expr(song, variant='bass_expr')
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass', 1, 0)
    p = tmp_path / '001_bass_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_the_guitar_copy_of_bass_expr_takes_the_wide_flags(monkeypatch):
    seen = []
    monkeypatch.setattr(AR, 'bass_expr_flags', lambda song, ev: seen.append(ev) or ('L', 'S', 'F'))
    part = AR.Part('bass_expr', 4)
    part.notes = [AR.Note(Fr(0), Fr(1), 40, 0, 0)]
    assert AR._copy_flags(None, part) == ('L', 'S', 'F')
    assert seen == [[(Fr(0), Fr(1), 40)]]
