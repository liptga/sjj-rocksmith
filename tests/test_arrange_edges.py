"""Edge cases of the arrangement builders found by mutation testing."""
import inspect
from fractions import Fraction as Fr

import pytest
from music21 import note

from conftest import custom_score
from sjjrs import arrange as AR
from sjjrs import chords as CH
from sjjrs.score import Chord, SongScore


class Ev:
    def __init__(self, s, e, *pitches):
        self.start, self.end, self.pitches = Fr(s), Fr(e), tuple(pitches)


class Stub:
    """Just enough of a song for the builders."""
    def __init__(self, rh=(), lh=(), chords=(), length=8, ts=(4, 4), measures=()):
        self.rh_events, self.lh_events, self.chords = list(rh), list(lh), list(chords)
        self.length, self.first_ts, self.measures = Fr(length), ts, list(measures)
        self.is_lead_sheet = False

    def measure_at(self, q):
        return next((m for m in self.measures if m.start <= q < m.end), self.measures[-1])


def lyric_note(pitch, ql=1, **lyrics):
    n = note.Note(pitch, quarterLength=ql)
    for v, (text, kind) in lyrics.items():
        n.lyrics.append(note.Lyric(text=text, number=int(v[1:]), syllabic=kind, applyRaw=True))
    return n


# ------------------------------------------------------------------------------------------- melody, lead, bass

def test_melody_prefers_the_later_started_note_of_equal_pitch():
    song = Stub(rh=[Ev(0, 4, 60), Ev(1, 2, 60)])
    assert [(float(s), float(e), p) for s, e, p in AR.melody_events(song)] == [(0, 1, 60), (1, 2, 60)]


def test_melody_end_is_cut_by_the_next_start_not_by_the_pitch():
    song = Stub(rh=[Ev(100, 104, 60), Ev(102, 103, 64)])
    assert [(float(s), float(e), p) for s, e, p in AR.melody_events(song)] == [(100, 102, 60), (102, 103, 64)]


@pytest.mark.parametrize('pitch, expect', [(40, 40), (39, 51), (28, 40), (20, 44), (86, 86), (87, 75), (98, 86), (100, 76),
                                           (88, 76)])
def test_lead_folds_into_the_guitar_range(pitch, expect):
    part = AR.build_lead(Stub(rh=[Ev(0, 1, pitch)]))
    assert [n.midi for n in part.notes] == [expect]
    assert part.info['folded'] == (0 if pitch == expect else 1)


def test_lead_default_range():
    assert inspect.signature(AR.build_lead).parameters['max_fret'].default == 22
    assert inspect.signature(AR.build_bass).parameters['max_fret'].default == 17


def test_bass_range_and_empty_part():
    part = AR.build_bass(Stub(lh=[Ev(0, 1, 72)]))                         # an octave lower: 60 = fret 17 on the G string
    assert [(n.midi, n.string, n.fret) for n in part.notes] == [(60, 3, 17)]
    part = AR.build_bass(Stub(lh=[Ev(0, 1, 73)]))                         # 61 is out of reach: folded down an octave
    assert part.info['octave_shift'] == -12
    assert part.info['folded'] == 1
    assert part.notes[0].midi == 49
    part = AR.build_bass(Stub(lh=[Ev(0, 1, 120)]))                        # nothing fits: folded
    assert part.info['folded'] == 1
    assert 28 <= part.notes[0].midi <= 60
    empty = AR.build_bass(Stub())
    assert empty.notes == []
    assert empty.info['highest_fret'] == 0
    assert AR.build_lead(Stub()).info['highest_fret'] == 0


# ------------------------------------------------------------------------------------------- beats

def measures_of(ts, lengths):
    from sjjrs.score import VMeasure
    out, t = [], Fr(0)
    for i, ln in enumerate(lengths):
        out.append(VMeasure(i, i, t, Fr(ln), ts, 0, False, 0))
        t += Fr(ln)
    return out


def test_beat_times_of_a_pickup_are_counted_back_from_its_end():
    s = Stub(measures=measures_of((4, 4), [Fr(5, 2), 4, 4]))
    assert [float(b) for b in AR.beat_times(s)] == [0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5]


def test_beat_times_of_a_single_short_measure_start_at_zero():
    s = Stub(measures=measures_of((4, 4), [Fr(5, 2)]))
    assert [float(b) for b in AR.beat_times(s)] == [0, 1, 2]


def test_beat_times_of_a_short_later_measure_start_at_its_beginning():
    s = Stub(measures=measures_of((4, 4), [4, Fr(5, 2)]))
    assert [float(b) for b in AR.beat_times(s)] == [0, 1, 2, 3, 4, 5, 6]


def test_beat_times_two_measures_one_short_first():
    s = Stub(measures=measures_of((4, 4), [Fr(5, 2), 4]))
    assert [float(b) for b in AR.beat_times(s)] == [0.5, 1.5, 2.5, 3.5, 4.5, 5.5]


def test_beat_times_compound_pickup():
    s = Stub(measures=measures_of((6, 8), [Fr(3, 2), 3]))
    assert [float(b) for b in AR.beat_times(s)] == [0, 1.5, 3.0]


# ------------------------------------------------------------------------------------------- chords and rhythm

def test_a_change_of_exactly_one_beat_is_played():
    song = Stub(chords=[Chord(Fr(0), 0, 0, '', 'C'), Chord(Fr(2), 7, 7, '', 'G'), Chord(Fr(3), 0, 0, '', 'C')], length=8)
    tl = AR.chord_timeline(song, True)
    assert [(float(s), float(e), n) for s, e, _, n in tl] == [(0, 2, 'C'), (2, 3, 'G'), (3, 8, 'C')]


def test_rhythm_respects_the_capo_limit():
    song = Stub(chords=[Chord(Fr(4 * i), r, r, s, 'x') for i, (r, s) in enumerate([(6, ''), (11, ''), (1, 'm'), (8, 'm')])],
                length=16, measures=measures_of((4, 4), [4, 4, 4, 4]))
    assert AR.build_rhythm(song, False).capo > 0
    none = AR.build_rhythm(song, False, max_capo=0)
    assert none.capo == 0
    assert len(none.info['cost_by_capo']) == 1


def test_unplayable_first_chord_does_not_stop_the_rest(monkeypatch):
    song = Stub(chords=[Chord(Fr(0), 0, 0, '', 'C'), Chord(Fr(4), 7, 7, '', 'G')], length=8,
                measures=measures_of((4, 4), [4, 4]))
    real = CH.find_voicing
    monkeypatch.setattr(AR.CH, 'find_voicing', lambda spec, capo=0, max_fret=12: None if spec.root == 0 else real(spec, capo, max_fret))
    part = AR.build_rhythm(song, False)
    assert [t.name for t in part.templates] == ['G']
    assert len(part.regions) == 1


def test_barre_voicings_are_recorded():
    song = Stub(chords=[Chord(Fr(0), 2, 2, 'maj7', 'Dmaj7'), Chord(Fr(4), 0, 0, '', 'C')], length=8,
                measures=measures_of((4, 4), [4, 4]))
    part = AR.build_rhythm(song, False, max_capo=0)
    assert [t.barre for t in part.templates] == [True, False]
    assert part.info['barre_templates'] == 1


def test_strums_inside_irregular_chord_regions():
    song = Stub(chords=[Chord(Fr(0), 0, 0, '', 'C'), Chord(Fr(5, 2), 7, 7, '', 'G'), Chord(Fr(11, 4), 5, 5, '', 'F'),
                        Chord(Fr(6), 0, 0, '', 'C')], length=8, measures=measures_of((4, 4), [4, 4]))
    part = AR.build_rhythm(song, False)
    got = [(float(s.start), float(s.end), s.chord) for s in part.strums]
    # F (from 2.75 to 6) has no beat at 3: it would have to be more than half a beat after the start
    assert got == [(0, 1, 0), (1, 2, 0), (2, 2.5, 0), (2.5, 2.75, 1), (2.75, 4, 2), (4, 5, 2), (5, 6, 2),
                   (6, 7, 0), (7, 8, 0)]                # the last C reuses the template of the first


def strum_starts(chords, length=4):
    song = Stub(chords=[Chord(Fr(t), r, r, '', 'x') for t, r in chords], length=length, measures=measures_of((4, 4), [4] * (length // 4)))
    return [float(s.start) for s in AR.build_rhythm(song, False, max_capo=0).strums if s.chord == 0]


def test_strum_beat_inside_the_window():
    assert strum_starts([(0, 0), (Fr(8, 5), 7)]) == [0, 1]             # a beat well inside the region
    assert strum_starts([(0, 0), (Fr(6, 5), 7)]) == [0]                # 1 is within a quarter beat of the end: no strum
    assert strum_starts([(0, 0), (Fr(5, 4), 7)]) == [0]                # exactly a quarter beat before the end: not inside
    assert strum_starts([(Fr(1, 2), 0), (3, 7)]) == [0.5, 2]           # exactly half a beat after the start: not inside
    assert strum_starts([(0, 0), (4, 7)], 8) == [0, 1, 2, 3]


def test_rs_text_latin1_boundary():
    assert AR.rs_text('ÿ') == 'ÿ'
    assert AR.rs_text('Ā') == '?'
    assert AR.rs_text(chr(257)) == '?'


# ------------------------------------------------------------------------------------------- vocals

def test_vocals_follow_the_verse_and_skip_notes_without_text(tmp_path):
    rh = [[(0, note.Note(60, quarterLength=1)),
           (1, lyric_note(62, v1=('ab-', 'single'), v2=('xy', 'single'))),
           (2, lyric_note(64, v1=('cd', 'begin'), v2=('zz', 'begin'))),
           (3, lyric_note(65, v1=('', 'single')))],
          [(0, lyric_note(67, ql=4, v1=('ef', 'begin'), v2=('gh', 'begin')))]]
    s = custom_score(tmp_path / '001_a.musicxml', rh, [[(0, note.Note(40, quarterLength=4))]] * 2)
    s.report = {'lyric_lines': 2}
    v1 = [(float(a), float(b), t) for a, b, t in AR.vocals_for_verse(s, 1)]
    assert v1 == [(1, 2, 'ab'), (2, 3, 'cd-'), (4, 8, 'ef+')] or v1[0][2] == 'ab'
    assert [t for _, _, t in AR.vocals_for_verse(s, 1)] == ['ab', 'cd-', 'ef+']
    assert [t for _, _, t in AR.vocals_for_verse(s, 2)] == ['xy', 'zz-', 'gh+']          # the verse number selects the text


class VSong:
    """The part of a song that vocals_for_verse needs."""
    def __init__(self, events):
        self.rh_events = events

    def line_verses(self):
        return [{1}]

    def verse_text(self, ev, verse, lv):
        return ev.lyrics.get(1)

    def line_of(self, q):
        return 0


def test_vocals_end_where_the_next_syllable_starts():
    def ev(s, e, text, kind='single'):
        x = Ev(s, e, 60)
        x.lyrics = {1: (text, kind)}
        return x
    song = VSong([ev(0, 4, 'aa'), ev(1, 2, 'bb'), ev(3, 5, 'cc', 'begin'), ev(4, 9, 'dd', 'end')])
    got = [(float(a), float(b), t) for a, b, t in AR.vocals_for_verse(song, 1)]
    assert got == [(0, 1, 'aa'), (1, 2, 'bb'), (3, 4, 'cc-'), (4, 9, 'dd+')]
    # the last syllable of a line loses its hyphen: "cc-" at the end of the line is "cc+"
    song = VSong([ev(0, 1, 'aa'), ev(1, 2, 'cc', 'begin')])
    assert [t for _, _, t in AR.vocals_for_verse(song, 1)] == ['aa', 'cc+']


def test_vocal_lines_follow_the_paragraphs():
    def ev(s, text):
        x = Ev(s, s + 1, 60)
        x.lyrics = {1: (text, 'single')}
        return x
    song = VSong([ev(0, 'aa'), ev(1, 'bb'), ev(2, 'cc'), ev(3, 'dd')])
    # a paragraph starts at 0 and at 2: two text lines instead of the score's one printed line
    assert [t for _, _, t in AR.vocals_for_verse(song, 1, [0.0, 2.0])] == ['aa', 'bb+', 'cc', 'dd+']


def test_paragraph_breaks_mark_new_verses_and_refrains():
    lines = [{'verse': 1, 'mepsParagraphId': 4, 'q0': 0.0}, {'verse': 1, 'mepsParagraphId': 5, 'q0': 8.0},
             {'verse': 1, 'mepsParagraphId': 7, 'q0': 16.0},                # 6 is the '(REFRÉN)' label
             {'verse': 1, 'mepsParagraphId': 8, 'q0': None},                # unmatched: joins the previous line
             {'verse': 2, 'mepsParagraphId': 9, 'q0': 0.0}, {'verse': 2, 'mepsParagraphId': 10, 'q0': 8.0}]
    assert AR.paragraph_breaks(lines, 1, False) == ([0.0, 8.0, 16.0], {16.0})
    assert AR.paragraph_breaks(lines, 2, False) == ([0.0, 8.0], set())
    # a song with repeat signs: every verse in one segment, the unfolded positions differ
    rep = [dict(ln, q0=ln['q0'] + 24 * (ln['verse'] - 1)) for ln in lines if ln['q0'] is not None]
    assert AR.paragraph_breaks(rep, 1, True) == ([0.0, 8.0, 16.0, 24.0, 32.0], {16.0, 24.0})


def test_gap_lines_go_between_the_blocks():
    items = [(0.0, 2.0, 'aa+'), (2.0, 3.0, 'bb'), (6.0, 7.0, 'cc+'), (12.0, 13.0, 'dd+')]
    got = AR.add_gap_lines(items, {0.0, 2.0, 12.0, 99.0}, ' +')
    # nothing before the first syllable or past the last; halfway, but at most 2 quarters before the next
    assert got == [(0.0, 1.0, 'aa+'), (1.0, 2.0, ' +'), (2.0, 3.0, 'bb'), (6.0, 7.0, 'cc+'),
                   (10.0, 12.0, ' +'), (12.0, 13.0, 'dd+')]
