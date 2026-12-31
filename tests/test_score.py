from fractions import Fraction as Fr

import pytest
from music21 import chord, expressions, key, layout, meter, note, stream, tie

from conftest import build_score, custom_score
from sjjrs import score as SC
from sjjrs.score import SongScore, bar_length, play_order, pulse_length


# ------------------------------------------------------------------------------------------- helpers

def test_bar_and_pulse_length():
    assert bar_length((4, 4)) == 4
    assert bar_length((3, 4)) == 3
    assert bar_length((6, 8)) == 3
    assert pulse_length((4, 4)) == 1
    assert pulse_length((6, 8)) == Fr(3, 2)
    assert pulse_length((12, 8)) == Fr(3, 2)
    assert pulse_length((3, 8)) == 1                              # 3/8 is a single pulse bar: not compound
    assert pulse_length((3, 4)) == 1


def test_F_is_a_small_fraction():
    assert SC.frac(0.3333333333) == Fr(1, 3)
    assert SC.frac(0.5) == Fr(1, 2)


def test_play_order_without_repeats():
    assert play_order([(False, 0, None)] * 3) == [(0, 0), (1, 0), (2, 0)]


def test_play_order_simple_repeat_numbers_the_passes():
    meta = [(True, 0, None), (False, 2, None)]
    assert play_order(meta) == [(0, 1), (1, 1), (0, 2), (1, 2)]


def test_play_order_repeat_from_the_start_without_a_left_sign():
    meta = [(False, 0, None), (False, 2, None), (False, 0, None)]
    assert play_order(meta) == [(0, 1), (1, 1), (0, 2), (1, 2), (2, 0)]


def test_play_order_volta():
    meta = [(True, 0, None), (False, 0, None), (False, 2, {1}), (False, 0, {2})]
    assert play_order(meta) == [(0, 1), (1, 1), (2, 1), (0, 2), (1, 2), (3, 0)]


def test_play_order_a_second_volta_group_starts_again_at_its_first_ending():
    # song 155: verse with endings 1/2, a bridge, then a refrain repeated with endings 1/2 of its own
    meta = [(False, 0, None), (False, 2, {1}), (False, 0, {2}), (False, 0, None),
            (True, 0, None), (False, 2, {1}), (False, 0, {2})]
    assert play_order(meta) == [(0, 1), (1, 1), (0, 2), (2, 0), (3, 0), (4, 1), (5, 1), (4, 2), (6, 0)]


def test_play_order_three_times():
    meta = [(True, 0, None), (False, 3, None)]
    assert [p for _, p in play_order(meta)] == [1, 1, 2, 2, 3, 3]


# ------------------------------------------------------------------------------------------- SongScore

def test_plain_song_structure(song):
    assert song.number == 1
    assert song.title == 'Egyszerű dal'
    assert not song.has_repeat
    assert song.pickup == 0
    assert [(float(m.start), float(m.length)) for m in song.measures] == [(0, 4), (4, 4), (8, 4), (12, 4)]
    assert [m.sys_start for m in song.measures] == [True, False, True, False]
    assert all(m.pass_no == 0 and m.ts == (4, 4) and m.key == 0 for m in song.measures)
    assert song.length == 16
    assert song.first_ts == (4, 4)
    assert song.measures[1].end == 8
    assert song.lines == [(0, 8), (8, 16)]
    assert song.n_verses == 2


def test_title_defaults_to_the_file_name(tmp_path):
    p = build_score(tmp_path / '017_Hosszu_cim_dal.musicxml')
    s = SongScore(p)
    assert s.title == 'Hosszu cim dal'
    assert s.number == 17
    assert s.n_verses == 1                                    # no report: one verse


def test_events_and_chords(song):
    assert len(song.rh_events) == 16
    assert len(song.lh_events) == 8
    first = song.rh_events[0]
    assert first.pitches == (72,)
    assert first.staff == 0
    assert first.voice == 1
    assert first.start == 0
    assert first.lyrics == {1: ('la00', 'single'), 2: ('la00', 'single')}
    assert [c.name for c in song.chords] == ['C', 'G7', 'F/A', 'Cmaj7']
    f = song.chords[2]
    assert (f.root, f.bass, f.start) == (5, 9, 8)
    assert song.lh_events[0].pitches == (48,)
    assert song.lh_events[0].end == 2


def test_pickup_song(pickup_song):
    assert pickup_song.pickup == 1
    assert pickup_song.measures[0].length == 1
    assert pickup_song.length == 17
    assert pickup_song.lines[0] == (0, 9)


def test_repeat_and_volta_are_unfolded(repeat_song):
    s = repeat_song
    assert s.has_repeat
    assert [m.orig for m in s.measures] == [0, 1, 2, 3, 0, 1, 2]       # second ending replaces measure 4
    assert [m.pass_no for m in s.measures] == [1, 1, 1, 1, 2, 2, 2]
    assert s.measures[4].sys_start                                     # a jump starts a new text line
    assert s.length == 28
    assert [c.start for c in s.chords][4] == 16


def test_line_of_and_measure_at(song):
    assert song.line_of(0) == 0
    assert song.line_of(7.9) == 0
    assert song.line_of(8) == 1
    assert song.line_of(99) == 1                                       # beyond the end: the last line
    assert song.measure_at(5).vidx == 1
    assert song.measure_at(99).vidx == 3


def test_line_verses_and_verse_text(song, repeat_song):
    lv = song.line_verses()
    assert lv == [{1, 2}, {1, 2}]
    ev = song.rh_events[0]
    assert song.verse_text(ev, 2, lv) == ('la00', 'single')
    assert song.verse_text(ev, 7, lv) == ('la00', 'single')            # unknown verse: falls back to verse 1
    # repeated section: the pass number selects the verse
    lv2 = repeat_song.line_verses()
    ev2 = next(e for e in repeat_song.rh_events if e.measure == 4)
    assert repeat_song.verse_text(ev2, 1, lv2)[0] == ev2.lyrics[2][0]
    # a line that has no text at all
    assert song.verse_text(ev, 1, [set(), set()]) == ev.lyrics.get(1)


def test_verse_text_missing_verse_prefers_smallest_available(song):
    ev = song.rh_events[0]
    assert song.verse_text(ev, 5, [{2, 3}, {2}]) == ev.lyrics.get(2)


def test_ties_merge_notes_across_the_bar_line(tmp_path):
    a = note.Note(60, quarterLength=4)
    a.tie = tie.Tie('start')
    b = note.Note(60, quarterLength=2)
    b.tie = tie.Tie('stop')
    s = custom_score(tmp_path / '001_Tie.musicxml', [[(0, a)], [(0, b), (2, note.Rest(quarterLength=2))]],
                     [[(0, note.Note(40, quarterLength=4))], [(0, note.Note(40, quarterLength=4))]])
    assert len(s.rh_events) == 1
    assert (s.rh_events[0].start, s.rh_events[0].end) == (0, 6)


def test_tie_chain_with_continue_and_chords(tmp_path):
    def ch(tp):
        c = chord.Chord([60, 64])
        c.quarterLength = 4
        for n in c.notes:
            n.tie = tie.Tie(tp)
        return c
    s = custom_score(tmp_path / '001_Chain.musicxml',
                     [[(0, ch('start'))], [(0, ch('continue'))], [(0, ch('stop'))]],
                     [[(0, note.Note(40, quarterLength=4))]] * 3)
    assert len(s.rh_events) == 1
    assert s.rh_events[0].pitches == (60, 64)
    assert s.rh_events[0].end == 12


def test_broken_tie_starts_a_new_event(tmp_path):
    a = note.Note(60, quarterLength=2)
    a.tie = tie.Tie('start')
    b = note.Note(60, quarterLength=1)
    b.tie = tie.Tie('stop')
    s = custom_score(tmp_path / '001_Broken.musicxml', [[(0, a), (3, b)]], [[(0, note.Note(40, quarterLength=4))]])
    assert len(s.rh_events) == 2                                       # the stop is not adjacent: a new note


def test_grace_notes_and_voices_and_chord_lyrics(tmp_path):
    g = note.Note(62).getGrace()
    c = chord.Chord([60, 67])
    c.quarterLength = 1
    c.addLyric('ah')
    v1, v2 = stream.Voice(id='1'), stream.Voice(id='2')
    v1.insert(0, g)
    v1.insert(0, c)
    v2.insert(1, note.Note(55, quarterLength=1))
    s = custom_score(tmp_path / '001_Voices.musicxml', [[(0, v1), (0, v2)]],
                     [[(0, note.Note(40, quarterLength=4))]])
    pitches = sorted(ev.pitches for ev in s.rh_events)
    assert (60, 67) in pitches
    assert (55,) in pitches
    assert all(ev.pitches != (62,) for ev in s.rh_events)             # no grace notes
    assert any(ev.lyrics for ev in s.rh_events)
    assert {ev.voice for ev in s.rh_events} == {1, 2}


def _q(pitch, ql=1, text=None):
    n = note.Note(pitch, quarterLength=ql)
    if text:
        n.addLyric(text)
    return n


def test_right_hand_slurs_flag_the_notes_they_lead_into(tmp_path):
    a, b, c = _q(64, text='la'), _q(62), _q(60, 2, text='lo')
    la, lb = _q(48, 2), _q(47, 2)
    s = custom_score(tmp_path / '001_Slur.musicxml', [[(0, a), (1, b), (2, c)]], [[(0, la), (2, lb)]],
                     slurs=[(0, a, b), (1, la, lb)])
    assert [(ev.pitches, ev.slur) for ev in s.rh_events] == [((64,), False), ((62,), True), ((60,), False)]
    assert [(ev.pitches, ev.slur, ev.slur_lh) for ev in s.lh_events] == [((48,), False, False), ((47,), False, True)]
    assert not any(ev.slur_lh for ev in s.rh_events)                  # each hand keeps only its own slurs


def test_fermata_on_a_note_a_chord_and_a_tie_continuation(tmp_path):
    a = _q(60)
    a.expressions.append(expressions.Fermata())
    c = chord.Chord([60, 64], quarterLength=1)
    c.expressions.append(expressions.Fermata())
    t1, t2 = _q(62, 2), _q(62, 4)
    t1.tie, t2.tie = tie.Tie('start'), tie.Tie('stop')
    t2.expressions.append(expressions.Fermata())
    s = custom_score(tmp_path / '001_Fermata.musicxml', [[(0, a), (1, c), (2, t1)], [(0, t2)]],
                     [[(0, _q(40, 4))], [(0, _q(40, 4))]])
    assert [(float(ev.start), ev.fermata) for ev in s.rh_events] == [(0, True), (1, True), (2, True)]
    assert not any(ev.fermata for ev in s.lh_events)


def test_melisma_is_an_unsung_melody_note_right_after_a_sung_one(tmp_path):
    v1, v2 = stream.Voice(id='1'), stream.Voice(id='2')
    for off, n in ((0, _q(67, text='a')), (1, _q(65)), (2, _q(64)), (3, _q(62, text='b'))):
        v1.insert(off, n)
    v2.insert(0, _q(60, 2))
    v2.insert(2, _q(59))                         # starts under a melody note that is not sung: not a melody onset
    v2.insert(3, _q(58))
    m2 = [(0, _q(67, text='c')), (2, _q(65))]    # a rest before the unsung note: no melisma
    s = custom_score(tmp_path / '001_Melisma.musicxml', [[(0, v1), (0, v2)], m2],
                     [[(0, _q(40, 4))], [(0, _q(40, 4))]])
    flagged = sorted((float(ev.start), ev.pitches) for ev in s.rh_events if ev.melisma)
    assert flagged == [(1.0, (65,))]                                     # only directly after a sung note


def test_melisma_not_a_lower_voice_note_sounding_while_the_melody_rests(tmp_path):
    # melody 'a.' ends at 2, rests, a pickup 'b' enters at 3.5; the lower voice holds a note from 2 to 4: it is the top
    # note at 2 and starts where the melody ended, but it is no melisma (a higher voice enters over it)
    v1, v2 = stream.Voice(id='1'), stream.Voice(id='2')
    v1.insert(0, _q(67, 2, text='a.'))
    v1.insert(3.5, _q(69, 0.5, text='b'))
    v2.insert(2, _q(60, 2))
    s = custom_score(tmp_path / '001_Rest.musicxml', [[(0, v1), (0, v2)]], [[(0, _q(40, 4))]])
    assert not any(ev.melisma for ev in s.rh_events)


def test_melisma_not_a_wide_drop_after_a_sentence_end(tmp_path):
    # the same note with nothing entering over it: a drop of 5+ semitones after 'a.' is a new voice, after 'a,' or
    # a smaller drop it stays a melisma
    def flagged(name, first, text, second):
        s = custom_score(tmp_path / name, [[(0, _q(first, 2, text=text)), (2, _q(second, 2))]], [[(0, _q(40, 4))]])
        return [ev.melisma for ev in s.rh_events]
    assert flagged('001_A.musicxml', 67, 'a.', 60) == [False, False]
    assert flagged('002_B.musicxml', 67, 'a,', 60) == [False, True]
    assert flagged('003_C.musicxml', 67, 'a.', 64) == [False, True]


def test_melody_onsets_skip_an_inner_voice_moving_under_a_held_melody(tmp_path):
    v1, v2 = stream.Voice(id='1'), stream.Voice(id='2')
    v1.insert(0, _q(67, 2, text='a'))
    v1.insert(2, _q(65, 2, text='b'))
    v2.insert(0, _q(60))
    v2.insert(1, _q(62))
    s = custom_score(tmp_path / '001_Inner.musicxml', [[(0, v1), (0, v2)]],
                     [[(0, _q(40, 4))]])
    assert [(float(ev.start), sung) for ev, sung in s._melody_onsets()] == [(0, True), (2, True)]
    assert not any(ev.melisma for ev in s.rh_events)


def test_chord_symbol_replaced_at_the_same_place(song_xml):
    s = SongScore(song_xml)
    n_before = len(s.chords)
    from sjj_extract import make_chord_symbol
    s._add_chord(make_chord_symbol('Dm'), s.chords[-1].start)
    assert len(s.chords) == n_before
    assert s.chords[-1].name == 'Dm'


def test_chord_symbol_that_cannot_be_read_is_dropped(song_xml):
    s = SongScore(song_xml)
    n_before = len(s.chords)

    class Broken:
        def root(self):
            raise ValueError('no root')
    s._add_chord(Broken(), Fr(99))
    assert len(s.chords) == n_before


def test_chord_symbol_without_bass_uses_the_root(song_xml):
    s = SongScore(song_xml)

    class Pc:
        pitchClass = 2
        name = 'D'

    class Cs:
        chordKindStr = None

        def root(self):
            return Pc()

        def bass(self):
            return None
    s._add_chord(Cs(), Fr(77))
    last = s.chords[-1]
    assert (last.root, last.bass, last.suffix, last.name) == (2, 2, '', 'D')
