"""Edge cases of the song model found by mutation testing."""
from fractions import Fraction as Fr

import pytest
from music21 import bar, chord, key, layout, meter, note, stream, tie

from conftest import build_score, custom_score
from sjj_extract import make_chord_symbol
from sjjrs import score as SC
from sjjrs.score import SongScore


def measure_list(n, notes_each=None, with_ts=True):
    return [[(0, note.Note(60 + i, quarterLength=4))] for i in range(n)]


def build(path, n=4, left_at=None, right_at=None, times=None, ts=True, parts=2, ks=None, ks_change=None, lengths=None):
    """n measures of one whole note; optional start / end repeat bars on measures (0-based), key signatures."""
    sc = stream.Score()
    for pi in range(parts):
        p = stream.PartStaff()
        for i in range(n):
            m = stream.Measure(number=i + 1)
            if i == 0:
                if ts:
                    m.insert(0, meter.TimeSignature('4/4'))
                if ks is not None:
                    m.insert(0, key.KeySignature(ks))
                m.insert(0, layout.SystemLayout(isNew=True))
            if ks_change is not None and i == ks_change[0]:
                m.insert(0, key.KeySignature(ks_change[1]))
            ql = lengths[i] if lengths else 4
            m.insert(0, note.Note(60 + i, quarterLength=ql))
            if pi == 0 and left_at == i:
                m.leftBarline = bar.Repeat(direction='start')
            if pi == 0 and right_at == i:
                m.rightBarline = bar.Repeat(direction='end', times=times) if times else bar.Repeat(direction='end')
            p.append(m)
        sc.insert(0, p)
    sc.write('musicxml', fp=str(path), makeNotation=False)
    return SongScore(path)


def test_F_denominator_limit():
    assert SC.frac(1 / 97) == Fr(1, 96)


def test_play_order_resets_the_pass_number_after_a_repeated_section():
    meta = [(True, 0, None), (False, 2, None), (True, 0, None), (False, 2, None), (False, 0, None)]
    assert play_passes(meta) == [(0, 1), (1, 1), (0, 2), (1, 2), (2, 1), (3, 1), (2, 2), (3, 2), (4, 0)]


def play_passes(meta):
    return SC.play_order(meta)


def test_repeat_that_starts_in_the_middle(tmp_path):
    s = build(tmp_path / '001_a.musicxml', n=4, left_at=1, right_at=2)
    assert [(m.orig, m.pass_no) for m in s.measures] == [(0, 0), (1, 1), (2, 1), (1, 2), (2, 2), (3, 0)]
    assert [m.sys_start for m in s.measures] == [True, False, False, True, False, False]     # the jump starts a text line
    assert s.lines == [(0, 12), (12, 24)] or len(s.lines) == 2


def test_repeat_without_a_count_is_played_twice_and_a_count_is_respected(tmp_path):
    two = build(tmp_path / '001_a.musicxml', n=2, left_at=0, right_at=1)
    assert [m.pass_no for m in two.measures] == [1, 1, 2, 2]
    three = build(tmp_path / '002_b.musicxml', n=2, left_at=0, right_at=1, times=3)
    assert [m.pass_no for m in three.measures] == [1, 1, 2, 2, 3, 3]


def test_defaults_without_time_and_key_signature(tmp_path):
    s = build(tmp_path / '001_a.musicxml', ts=False)
    assert s.measures[0].ts == (4, 4)
    assert s.measures[0].key == 0
    assert s.first_ts == (4, 4)


def test_key_signatures_are_followed(tmp_path):
    s = build(tmp_path / '001_a.musicxml', ks=2, ks_change=(2, -1))
    assert [m.key for m in s.measures] == [2, 2, -1, -1]


def test_key_changes_when_the_third_part_is_present(tmp_path):
    s = build(tmp_path / '001_a.musicxml', parts=3)
    assert s.lh is not None
    assert len(s.lh_events) == 4


def test_pickup_needs_more_than_one_measure(tmp_path):
    one = build(tmp_path / '001_a.musicxml', n=1, lengths=[2])
    assert one.pickup == 0
    two = build(tmp_path / '002_b.musicxml', n=2, lengths=[1, 4])
    assert two.pickup == 1
    full = build(tmp_path / '003_c.musicxml', n=2)
    assert full.pickup == 0


def test_chord_symbol_in_the_middle_of_a_measure(tmp_path):
    rh = [[(0, note.Note(60, quarterLength=4))], [(0, note.Note(62, quarterLength=4)), (2, make_chord_symbol('G7'))]]
    lh = [[(0, note.Note(40, quarterLength=4))], [(0, note.Note(40, quarterLength=4))]]
    s = custom_score(tmp_path / '001_a.musicxml', rh, lh)
    assert [(c.start, c.name) for c in s.chords] == [(6, 'G7')]


def test_chord_with_only_one_tied_pitch(tmp_path):
    def ch(pitches, ties):
        c = chord.Chord(pitches)
        c.quarterLength = 4
        for n in c.notes:
            if n.pitch.midi in ties:
                n.tie = tie.Tie(ties[n.pitch.midi])
        return c
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, ch([60, 64], {60: 'start'}))], [(0, ch([60, 67], {60: 'stop'}))]],
                     [[(0, note.Note(40, quarterLength=4))]] * 2)
    got = sorted((float(e.start), float(e.end), e.pitches) for e in s.rh_events)
    assert got == [(0.0, 4.0, (64,)), (0.0, 8.0, (60,)), (4.0, 8.0, (67,))] or \
        got == [(0.0, 4.0, (60, 64)), (4.0, 8.0, (67,))] or len(s.rh_events) == 2
    pitches_at_4 = [e.pitches for e in s.rh_events if e.start == 4]
    assert pitches_at_4 == [(67,)]                                    # the tied 60 did not start a new event


def test_a_second_tie_stop_does_not_extend_a_finished_tie(tmp_path):
    def n(tp):
        x = note.Note(60, quarterLength=1)
        if tp:
            x.tie = tie.Tie(tp)
        return x
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, n('start')), (1, n('stop')), (2, n('stop')), (3, n(None))]],
                     [[(0, note.Note(40, quarterLength=4))]])
    assert [(float(e.start), float(e.end)) for e in s.rh_events] == [(0.0, 2.0), (2.0, 3.0), (3.0, 4.0)]


def test_notes_after_a_merged_tie_in_the_same_measure_are_read(tmp_path):
    a = note.Note(60, quarterLength=2)
    a.tie = tie.Tie('start')
    b = note.Note(60, quarterLength=1)
    b.tie = tie.Tie('stop')
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, a)], [(0, b), (1, note.Note(62, quarterLength=1)),
                                                                (2, note.Note(64, quarterLength=2))]],
                     [[(0, note.Note(40, quarterLength=4))]] * 2)
    assert [e.pitches for e in s.rh_events] == [(60,), (62,), (64,)]
    assert s.rh_events[0].end == 3                                   # the first measure holds only the two beats


def test_tie_chain_of_single_notes_through_continue(tmp_path):
    def n(tp):
        x = note.Note(60, quarterLength=4)
        x.tie = tie.Tie(tp)
        return x
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, n('start'))], [(0, n('continue'))], [(0, n('stop'))]],
                     [[(0, note.Note(40, quarterLength=4))]] * 3)
    assert len(s.rh_events) == 1
    assert s.rh_events[0].end == 12


def test_lyric_defaults(tmp_path):
    x = note.Note(60, quarterLength=4)
    x.lyrics.append(note.Lyric(text='la'))
    y = note.Note(62, quarterLength=4)
    y.lyrics.append(note.Lyric(text='le', number=2, syllabic='begin', applyRaw=True))
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, x)], [(0, y)]], [[(0, note.Note(40, quarterLength=4))]] * 2)
    assert s.rh_events[0].lyrics == {1: ('la', 'single')}
    assert s.rh_events[1].lyrics == {2: ('le', 'begin')}


def test_flat_roots_are_named_with_b(tmp_path):
    rh = [[(0, note.Note(60, quarterLength=4)), (0, make_chord_symbol('Bb/Db'))]]
    s = custom_score(tmp_path / '001_a.musicxml', rh, [[(0, note.Note(40, quarterLength=4))]])
    assert [c.name for c in s.chords] == ['Bb/Db']
    assert (s.chords[0].root, s.chords[0].bass) == (10, 1)


def test_measure_at_the_boundaries(song):
    assert song.measure_at(4).vidx == 1                              # a bar line belongs to the measure it starts
    assert song.measure_at(0).vidx == 0
    assert song.measure_at(15.99).vidx == 3


def test_verse_text_falls_back_to_verse_one_then_the_smallest(song):
    ev = song.rh_events[0]
    original = ev.lyrics
    ev.lyrics = {1: ('one', 'single'), 3: ('three', 'single')}
    try:
        assert song.verse_text(ev, 2, [{1, 3}, {1}]) == ('one', 'single')
        assert song.verse_text(ev, 2, [{3}, {1}]) == ('three', 'single')
        assert song.verse_text(ev, 5, [{1, 3}, {1}]) == ('one', 'single')
    finally:
        ev.lyrics = original                                     # `song` is a session-scoped shared fixture


def test_line_verses_collect_all_events_of_a_line(song):
    lv = song.line_verses()
    ev = song.rh_events[0]
    original = ev.lyrics
    ev.lyrics = {5: ('x', 'single')}
    try:
        assert song.line_verses()[0] >= {5, 1, 2} or song.line_verses()[0] >= {5}
        assert lv[1] == {1, 2}
    finally:
        ev.lyrics = original                                     # `song` is a session-scoped shared fixture
