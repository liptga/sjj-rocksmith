"""Mutation-testing step 177: SongScore._read_measure (tie bookkeeping across voices, lyric text on tied notes) and
SongScore.verse_text of sjjrs.score."""
import re

from music21 import chord, note, stream, tie

from conftest import custom_score
from sjjrs.score import SongScore

LH = [[(0, note.Note(40, quarterLength=4))]] * 4


def _n(pitch=60, ql=4, tp=None, text=None):
    x = note.Note(pitch, quarterLength=ql)
    if tp:
        x.tie = tie.Tie(tp)
    if text:
        x.addLyric(text)
    return x


def _c(pitches, ties, ql=4):
    c = chord.Chord(pitches)
    c.quarterLength = ql
    for n, tp in zip(c.notes, ties):
        if tp:
            n.tie = tie.Tie(tp)
    return c


def _v(vid, *items):
    v = stream.Voice(id=str(vid))
    for off, el in items:
        v.insert(off, el)
    return v


def _f(vid):
    """A filler note of pitch 90 in voice `vid`: a measure keeps its voices on the MusicXML round trip only when it has two."""
    return (0, _v(vid, (0, _n(90))))


def _read(tmp_path, measures):
    s = custom_score(tmp_path / '001_a.musicxml', measures, LH[:len(measures)])
    return sorted((float(e.start), float(e.end), e.pitches, e.voice) for e in s.rh_events if e.pitches != (90,))


def _se(got):
    return [(s, e) for s, e, _, _ in got]


def test_a_tie_continues_into_another_voice_that_ends_here_with_stop_or_continue(tmp_path):
    # song 139: a voice-1 note tied into a voice-2 chord
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), _f(2)], [(0, _v(2, (0, _c([60, 67], ['stop', None])))), _f(1)]])
    assert [(s, e, p) for s, e, p, _ in got] == [(0.0, 8.0, (60,)), (4.0, 8.0, (67,))]
    # the same through a 'continue' tie (stop in the third measure)
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), _f(2)],
                           [(0, _v(2, (0, _c([60, 67], ['continue', None])))), _f(1)],
                           [(0, _v(2, (0, _n(tp='stop')))), _f(1)]])
    assert [(s, e, p) for s, e, p, _ in got] == [(0.0, 12.0, (60,)), (4.0, 8.0, (67,))]


def test_a_tie_is_not_taken_over_from_another_pitch_or_a_voice_that_continues_it_itself(tmp_path):
    # another pitch that ends here is not taken over
    got = _read(tmp_path, [[(0, _v(1, (0, _n(60, tp='start')))), _f(2)], [(0, _v(2, (0, _n(62, tp='stop')))), _f(1)]])
    assert [(s, e, p) for s, e, p, _ in got] == [(0.0, 4.0, (60,)), (4.0, 8.0, (62,))]
    # voice 2 continues its own chord tie (stop and continue): the unison stop of voice 1, handled first, stays a note
    # of its own
    for tp in ('stop', 'continue'):
        got = _read(tmp_path, [[(0, _v(2, (0, _c([60, 64], ['start', 'start'])))), _f(1)],
                               [(0, _v(1, (0, _n(60, tp='stop')))), (0, _v(2, (0, _c([60, 64], [tp, tp]))))]])
        assert [(s, e, p) for s, e, p, v in got if v == 1] == [(4.0, 8.0, (60,))]
        assert [(s, e, p) for s, e, p, v in got if v == 2] == [(0.0, 8.0, (60, 64))]
    # the offsets of the continuations are the real ones, and the voices are read in the order of the offsets
    one = (0, _v(1, (0, _n(90, 2)), (2, _n(60, 2, 'stop'))))
    two = (0, _v(2, (0, _n(60, 2, 'start')), (2, _n(60, 2, 'stop'))))
    assert [(s, e, v) for s, e, p, v in _read(tmp_path, [[one, two]])] == [(0.0, 4.0, 2), (2.0, 4.0, 1)]
    two = (0, _v(2, (0, _n(60, 2, 'start'))))                         # no own continuation: voice 1 takes the tie over
    assert _se(_read(tmp_path, [[one, two]])) == [(0.0, 4.0)]


def test_a_tie_of_the_voice_itself_is_continued_before_any_other_voice_is_searched(tmp_path):
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), (0, _v(2, (0, _n(tp='start'))))],
                           [(0, _v(2, (0, _n(tp='stop')))), _f(1)]])
    assert [(s, e, v) for s, e, p, v in got] == [(0.0, 4.0, 1), (0.0, 8.0, 2)]


def test_an_untied_note_of_a_voice_keeps_the_open_tie_for_another_voice_to_continue(tmp_path):
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), _f(2)],
                           [(0, _v(1, (0, _n()))), (0, _v(2, (0, _n(ql=2, tp='stop'))))]])
    assert _se(got) == [(0.0, 6.0), (4.0, 8.0)]


def test_a_tied_note_with_its_own_text_is_an_event_of_its_own_and_closes_the_tie(tmp_path):
    got = _read(tmp_path, [[(0, _n(tp='start', text='la'))], [(0, _n(tp='stop', text='le'))]])
    assert _se(got) == [(0.0, 4.0), (4.0, 8.0)]
    # a stop with text closes the tie: a voice-2 stop at the same onset does not continue it
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), _f(2)],
                           [(0, _v(1, (0, _n(tp='stop', text='le')))), (0, _v(2, (0, _n(ql=2, tp='stop'))))]])
    assert sorted((s, e, v) for s, e, p, v in got) == [(0.0, 4.0, 1), (4.0, 6.0, 2), (4.0, 8.0, 1)]
    # a stop with text and no open tie is just a note
    assert _se(_read(tmp_path, [[(0, _n(tp='stop', text='la'))]])) == [(0.0, 4.0)]


def test_an_untied_note_with_text_does_not_close_the_open_tie(tmp_path):
    got = _read(tmp_path, [[(0, _v(1, (0, _n(tp='start')))), _f(2)],
                           [(0, _v(1, (0, _n(text='la')))), (0, _v(2, (0, _n(ql=2, tp='stop'))))]])
    assert _se(got) == [(0.0, 6.0), (4.0, 8.0)]


def test_a_continue_with_text_keeps_the_tie_open_for_the_stop(tmp_path):
    got = _read(tmp_path, [[(0, _n(tp='start', text='la'))], [(0, _n(tp='continue', text='le'))],
                           [(0, _n(tp='stop'))]])
    assert _se(got) == [(0.0, 4.0), (4.0, 12.0)]


def test_two_voices_continuing_one_chord_event_keep_the_longest_end(tmp_path):
    # chord 60+64 of voice 2 tied; voice 1 takes 64 on for a bar, voice 2 continues 60 for half a bar only
    got = _read(tmp_path, [[(0, _v(1, (0, _n(72)))), (0, _v(2, (0, _c([60, 64], ['start', 'start']))))],
                           [(0, _v(1, (0, _n(64, tp='stop')))), (0, _v(2, (0, _n(60, 2, 'stop'))))]])
    assert [(s, e, p) for s, e, p, v in got if p != (72,)] == [(0.0, 8.0, (60, 64))]


def test_lyric_without_number_and_syllabic_defaults_to_verse_one_single(tmp_path):
    p = tmp_path / '001_a.musicxml'
    custom_score(p, [[(0, _n(text='la'))]], LH[:1])
    xml = p.read_text(encoding='utf-8')
    xml = re.sub(r'<syllabic>[^<]*</syllabic>', '', xml)
    xml = re.sub(r'(<lyric)[^>]*>', r'\1>', xml)
    p.write_text(xml, encoding='utf-8')
    assert SongScore(p).rh_events[0].lyrics == {1: ('la', 'single')}


def test_verse_text_without_verse_one_takes_the_smallest_verse(tmp_path):
    s = custom_score(tmp_path / '001_a.musicxml', [[(0, _n())]], LH[:1])
    ev = s.rh_events[0]
    ev.lyrics = {1: ('one', 'single'), 2: ('two', 'single'), 3: ('three', 'single')}
    assert s.verse_text(ev, 5, [{2, 3}]) == ('two', 'single')
    assert s.verse_text(ev, 5, [{1, 3}]) == ('one', 'single')
    assert s.verse_text(ev, 3, [{1, 3}]) == ('three', 'single')
    assert s.verse_text(ev, 4, [set()]) is None
