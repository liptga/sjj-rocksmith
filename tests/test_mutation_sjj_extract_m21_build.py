"""Mutation-step 210: build_m21, extract and main of tools/sjj_extract.py on hand-made measures / fakes."""
import json
import sjjpdf.text
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest
from music21 import bar, clef, expressions, harmony, key, layout, meter, note, spanner, stream
from music21 import chord as m21chord
from music21 import articulations

import sjj_extract as X


def song(**kw):
    d = dict(number=7, title='Title', scripture='Ps 1:1', footer='(See also 2)')
    d.update(kw)
    return SimpleNamespace(**d)


def head(dia, alter=0, acc=None, tie_start=False, tie_stop=False):
    return X.Head(g=None, kind='q', dia=dia, x=0, y=0, acc=acc, alter=alter, tie_start=tie_start, tie_stop=tie_stop)


def ev(onset, heads=(), staff=0, voice=1, base=Fr(1), dots=0, rest=None, **kw):
    e = X.Event(staff, 10.0 + float(onset) * 10, base=base, dots=dots, voice=voice, onset=Fr(onset))
    e.heads = list(heads)
    e.rest = rest
    for k, v in kw.items():
        setattr(e, k, v)
    return e


def meas(events=(), sys_id=0, ts=None, ts_eff=(4, 4), length=Fr(4), **kw):
    m = X.Measure(sys_id, 0, 100, events=list(events), length=length, ts=ts)
    m.ts_eff = ts_eff
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def parts_of(sc):
    return {p.id: p for p in sc.parts}


def measures_of(sc, pid):
    return list(parts_of(sc)[pid].getElementsByClass(stream.Measure))


# ------------------------------------------------------------------ score level

def test_metadata_and_text_boxes():
    sc = X.build_m21(song(), [meas(ts=(4, 4))], {})
    assert sc.metadata.title == 'Title'
    assert sc.metadata.number == '7'
    assert sc.metadata.movementName == '7. Title'
    boxes = {tb.content: tb for tb in sc.recurse().getElementsByClass('TextBox')}
    assert set(boxes) == {'Ps 1:1', '(See also 2)'}
    scr, foot = boxes['Ps 1:1'], boxes['(See also 2)']
    assert (scr.style.justify, scr.style.fontSize, scr.style.absoluteX, scr.style.absoluteY) == ('center', 10, 600, 1560)
    assert (foot.style.justify, foot.style.fontSize, foot.style.absoluteX, foot.style.absoluteY) == ('right', 8, 1150, 80)
    sc = X.build_m21(song(scripture='', footer=''), [meas(ts=(4, 4))], {})
    assert not list(sc.recurse().getElementsByClass('TextBox'))
    sc = X.build_m21(song(scripture='', footer='f'), [meas(ts=(4, 4))], {})
    assert [t.content for t in sc.recurse().getElementsByClass('TextBox')] == ['f']
    sc = X.build_m21(song(footer=''), [meas(ts=(4, 4))], {})
    assert [t.content for t in sc.recurse().getElementsByClass('TextBox')] == ['Ps 1:1']


def test_parts_staff_group_and_instrument():
    sc = X.build_m21(song(), [meas(ts=(4, 4))], {})
    assert [p.id for p in sc.parts] == ['RH', 'LH']
    assert all(isinstance(p, stream.PartStaff) for p in sc.parts)
    (grp,) = sc.getElementsByClass(layout.StaffGroup)
    assert (grp.name, grp.abbreviation, grp.symbol) == ('Piano', 'Pno.', 'brace')
    assert list(grp) == list(sc.parts)
    insts = list(parts_of(sc)['RH'].getElementsByClass('Instrument'))
    assert len(insts) == 1
    assert insts[0].instrumentName == 'Piano'
    assert not list(parts_of(sc)['LH'].getElementsByClass('Instrument'))


def test_measure_furniture_systems_clefs_key_time():
    ms = [meas(ts=(3, 4), ts_eff=(3, 4), length=Fr(3), key=-2), meas(), meas(sys_id=1)]
    sc = X.build_m21(song(), ms, {})
    rh, lh = measures_of(sc, 'RH'), measures_of(sc, 'LH')
    assert [m.number for m in rh] == [1, 2, 3]
    assert [m.number for m in lh] == [1, 2, 3]
    assert [bool(m.getElementsByClass(layout.SystemLayout)) for m in rh] == [True, False, True]
    assert not any(m.getElementsByClass(layout.SystemLayout) for m in lh)
    assert isinstance(rh[0].getElementsByClass(clef.Clef)[0], clef.TrebleClef)
    assert isinstance(lh[0].getElementsByClass(clef.Clef)[0], clef.BassClef)
    assert not rh[1].getElementsByClass(clef.Clef)
    assert not lh[2].getElementsByClass(clef.Clef)
    for m in (rh[0], lh[0]):
        assert m.getElementsByClass(key.KeySignature)[0].sharps == -2
        assert m.getElementsByClass(meter.TimeSignature)[0].ratioString == '3/4'
    assert not rh[1].getElementsByClass(key.KeySignature)
    assert not rh[1].getElementsByClass(meter.TimeSignature)
    sc = X.build_m21(song(), [meas(ts=(4, 4), key=0)], {})
    assert measures_of(sc, 'RH')[0].getElementsByClass(key.KeySignature)[0].sharps == 0     # key 0 is not "None"


def test_barlines():
    ms = [meas(ts=(4, 4), left_bar='start-repeat', right_bar='end-repeat'), meas(right_bar='double'),
          meas(right_bar='heavy-light'), meas(right_bar='final'), meas(right_bar='regular'), meas(left_bar='none')]
    sc = X.build_m21(song(), ms, {'repeat_times': 3})
    for pid in ('RH', 'LH'):
        rh = measures_of(sc, pid)
        assert isinstance(rh[0].leftBarline, bar.Repeat)
        assert rh[0].leftBarline.direction == 'start'
        assert isinstance(rh[0].rightBarline, bar.Repeat)
        assert (rh[0].rightBarline.direction, rh[0].rightBarline.times) == ('end', 3)
        assert [rh[i].rightBarline.type if rh[i].rightBarline else None for i in (1, 2, 3)] == \
            ['double', 'heavy-light', 'final']
        assert not isinstance(rh[1].leftBarline, bar.Repeat)
        assert rh[4].rightBarline is None
        assert rh[5].leftBarline is None
        assert type(rh[1].rightBarline) is bar.Barline
        assert type(rh[3].rightBarline) is bar.Barline


@pytest.mark.parametrize('extra,times', [({}, 2), ({'repeat_times': 1}, 2), ({'repeat_times': 2}, 2),
                                         ({'repeat_times': 4}, 4)])
def test_repeat_times_floor_of_two(extra, times):
    sc = X.build_m21(song(), [meas(ts=(4, 4), right_bar='end-repeat')], extra)
    assert measures_of(sc, 'RH')[0].rightBarline.times == times


# ------------------------------------------------------------------ notes

def test_notes_chords_stems_lyrics_marks_and_offsets():
    n1 = ev(0, [head(30)], up=True, lyrics={1: ('Al', 'begin'), 2: ('Be', 'single')}, tenuto=True, caesura=True,
            fermata='above')
    n2 = ev(1, [head(33), head(31)], up=False, base=Fr(1), dots=1)
    n3 = ev(Fr(5, 2), [head(28)], base=Fr(1, 2))
    n4 = ev(3, [head(29)], base=Fr(1))
    n5 = ev(0, [head(14)], staff=1, base=Fr(4))
    sc = X.build_m21(song(), [meas([n1, n2, n3, n4, n5], ts=(4, 4))], {})
    (rh,) = measures_of(sc, 'RH')
    (lh,) = measures_of(sc, 'LH')
    (v,) = rh.voices
    els = list(v.notesAndRests)
    assert [float(e.offset) for e in els] == [0, 1, 2.5, 3]
    a, b, c, d = els
    assert a is n1.m21
    assert isinstance(a, note.Note)
    assert a.pitch.nameWithOctave == 'E4'
    assert a.stemDirection == 'up'
    assert b.stemDirection == 'down'
    assert c.stemDirection == 'unspecified'
    assert [(ly.number, ly.text, ly.syllabic) for ly in a.lyrics] == [(1, 'Al', 'begin'), (2, 'Be', 'single')]
    assert [type(x).__name__ for x in a.articulations] == ['Tenuto', 'Caesura']
    assert [x.type for x in a.expressions] == ['upright']
    assert isinstance(b, m21chord.Chord)
    assert [p.nameWithOctave for p in b.pitches] == ['F4', 'A4']
    assert b.duration.quarterLength == 1.5
    assert float(a.duration.quarterLength) == 1
    assert float(c.duration.quarterLength) == 0.5
    (lv,) = lh.voices
    (low,) = lv.notesAndRests
    assert low.pitch.nameWithOctave == 'C2'
    assert low.duration.quarterLength == 4
    assert n5.m21 is low


def test_pitches_accidentals_and_ties():
    e1 = ev(0, [head(30, alter=1, acc=1)])                      # explicit sharp: shown
    e2 = ev(1, [head(30, alter=1)])                             # implied by the key: not shown
    e3 = ev(2, [head(30, alter=0, acc=0)])                      # explicit natural: shown
    e4 = ev(3, [head(30, alter=-1, acc=-1)])
    X.build_m21(song(), [meas([e1, e2, e3, e4], ts=(4, 4))], {})
    assert e1.m21.pitch.accidental.name == 'sharp'
    assert e1.m21.pitch.accidental.displayStatus is True
    assert e2.m21.pitch.accidental.name == 'sharp'
    assert e2.m21.pitch.accidental.displayStatus is False
    assert e3.m21.pitch.accidental.name == 'natural'
    assert e3.m21.pitch.accidental.displayStatus is True
    assert e4.m21.pitch.accidental.name == 'flat'
    assert e4.m21.pitch.accidental.displayStatus is True
    assert e3.m21.pitch.step == e1.m21.pitch.step


def test_tie_types_and_chord_sorting():
    e = ev(0, [head(32, tie_start=True), head(30, tie_stop=True), head(31, tie_start=True, tie_stop=True),
               head(33)])
    X.build_m21(song(), [meas([e], ts=(4, 4))], {})
    ch = e.m21
    assert isinstance(ch, m21chord.Chord)
    assert [n.pitch.diatonicNoteNum for n in ch.notes] == sorted(n.pitch.diatonicNoteNum for n in ch.notes)
    assert [(n.pitch.step, n.tie.type if n.tie else None) for n in ch.notes] == [
        (X.LETTERS[30 % 7], 'stop'), (X.LETTERS[31 % 7], 'continue'), (X.LETTERS[32 % 7], 'start'),
        (X.LETTERS[33 % 7], None)]


def test_note_marks_and_durations():
    plain = ev(0, [head(30)], base=Fr(1, 2), dots=1)
    plain2 = ev(1, [head(30)], base=Fr(1, 2), up=None)
    arp = ev(2, [head(30), head(32)], arpeggio=True, tenuto=True, caesura=True, fermata='above', up=True)
    single_arp = ev(3, [head(30)], arpeggio=True, fermata='below', up=False)
    X.build_m21(song(), [meas([plain, plain2, arp, single_arp], ts=(4, 4))], {})
    assert plain.m21.duration.quarterLength == 0.75
    assert plain.m21.duration.type == 'eighth'
    assert plain.m21.stemDirection == 'unspecified'
    assert plain2.m21.stemDirection == 'unspecified'
    assert not plain.m21.articulations
    assert not plain.m21.expressions
    assert not plain.m21.lyrics
    assert [type(x) for x in arp.m21.expressions] == [expressions.ArpeggioMark, expressions.Fermata]
    assert arp.m21.expressions[1].type == 'upright'
    assert [type(x) for x in arp.m21.articulations] == [articulations.Tenuto, articulations.Caesura]
    assert arp.m21.stemDirection == 'up'
    assert [type(x) for x in single_arp.m21.expressions] == [expressions.Fermata]     # no arpeggio on a note
    assert single_arp.m21.expressions[0].type == 'inverted'
    assert single_arp.m21.stemDirection == 'down'


def test_rests_gaps_overlaps_and_voices():
    r_full = ev(0, rest='r', whole_measure=True, base=Fr(4))
    m1 = meas([r_full], ts=(4, 4))
    r_part = ev(0, rest='r', whole_measure=True, base=Fr(3))
    m2 = meas([r_part], ts=(3, 4), ts_eff=(3, 4), length=Fr(3))
    r_short = ev(0, rest='r', whole_measure=True, base=Fr(4))
    m3 = meas([r_short], ts=(4, 4), ts_eff=(4, 4), length=Fr(3))            # whole rest in a short bar
    q = ev(1, [head(30)], base=Fr(1))
    q_over = ev(Fr(3, 2), [head(31)], base=Fr(1, 2))                         # starts inside q: skipped
    rest_q = ev(2, rest='r', base=Fr(1))
    m4 = meas([q, q_over, rest_q], ts=(4, 4))
    low = ev(0, [head(14)], voice=2, base=Fr(2))
    hi = ev(0, [head(30)], voice=1, base=Fr(1))
    m5 = meas([low, hi], ts=(4, 4))
    sc = X.build_m21(song(), [m1, m2, m3, m4, m5], {})
    rh = measures_of(sc, 'RH')
    (f,) = rh[0].voices[0].notesAndRests
    assert f.fullMeasure is True
    assert f.duration.quarterLength == 4
    assert not f.style.hideObjectOnPrint
    (f,) = rh[1].voices[0].notesAndRests
    assert f.fullMeasure is True
    assert f.duration.quarterLength == 3
    (f,) = rh[2].voices[0].notesAndRests
    assert f.fullMeasure is not True
    assert f.quarterLength == 3
    els = list(rh[3].voices[0].notesAndRests)
    assert [(float(e.offset), float(e.quarterLength), e.isRest, bool(e.style.hideObjectOnPrint)) for e in els] == [
        (0, 1, True, True), (1, 1, False, False), (2, 1, True, False), (3, 1, True, True)]
    assert not hasattr(q_over, 'm21')
    assert [v.id for v in rh[4].voices] == ['1', '2']
    v1, v2 = rh[4].voices
    assert [(float(e.offset), float(e.quarterLength), e.isRest) for e in v1.notesAndRests] == [
        (0, 1, False), (1, 3, True)]
    assert [(float(e.offset), float(e.quarterLength), e.isRest) for e in v2.notesAndRests] == [
        (0, 2, False), (2, 2, True)]


def test_empty_staff_gets_one_empty_voice_and_default_length():
    m = meas([ev(0, [head(30)], staff=0)], ts=(4, 4), length=None)
    sc = X.build_m21(song(), [m], {})
    lh = measures_of(sc, 'LH')[0]
    (v,) = lh.voices
    assert v.id == '1'
    assert [(float(e.offset), float(e.quarterLength), e.style.hideObjectOnPrint) for e in v.notesAndRests] == [
        (0, 4, True)]
    (v,) = measures_of(sc, 'RH')[0].voices
    assert [(float(e.offset), float(e.quarterLength)) for e in v.notesAndRests] == [(0, 1), (1, 3)]


def test_events_without_onset_are_ignored_and_triplets_offset():
    lost = ev(0, [head(30)])
    lost.onset = None
    t1 = ev(0, [head(30)], base=Fr(1, 2), tuplet=(3, 2))
    t2 = ev(Fr(1, 3), [head(31)], base=Fr(1, 2), tuplet=(3, 2))
    t3 = ev(Fr(2, 3), [head(32)], base=Fr(1, 2), tuplet=(3, 2))
    for t in (t1, t2, t3):
        t.beam_key = 'k'
    X.build_m21(song(), [meas([lost, t1, t2, t3], ts=(4, 4))], {})
    assert not hasattr(lost, 'm21')
    assert [float(e.m21.offset) for e in (t1, t2, t3)] == pytest.approx([0, 1 / 3, 2 / 3])
    assert t1.m21.duration.tuplets
    assert t1.m21.beams.beamsList[0].type == 'start'


# ------------------------------------------------------------------ pickup, chords, texts

def test_pickup_padding_only_on_first_measure():
    short = meas([ev(0, [head(30)])], ts=(4, 4), length=Fr(1))
    short2 = meas([ev(0, [head(30)])], length=Fr(1))
    full = meas([], ts=(4, 4))
    sc = X.build_m21(song(), [short, short2, full], {})
    rh, lh = measures_of(sc, 'RH'), measures_of(sc, 'LH')
    assert [m.paddingLeft for m in rh] == [3.0, 0.0, 0.0]
    assert lh[0].paddingLeft == 3.0
    sc = X.build_m21(song(), [meas([], ts=(3, 4), ts_eff=(3, 4), length=Fr(3))], {})
    assert measures_of(sc, 'RH')[0].paddingLeft == 0.0
    sc = X.build_m21(song(), [meas([], ts=(3, 4), ts_eff=(6, 8), length=Fr(3))], {})
    assert measures_of(sc, 'RH')[0].paddingLeft == 0.0
    sc = X.build_m21(song(), [meas([], ts=(6, 8), ts_eff=(6, 8), length=Fr(2))], {})
    assert measures_of(sc, 'RH')[0].paddingLeft == 1.0
    sc = X.build_m21(song(), [meas([], ts=(4, 4), length=None)], {})
    assert measures_of(sc, 'RH')[0].paddingLeft == 0.0


def test_chord_symbols():
    s = song()
    m1 = meas([ev(0, [head(30)])], ts=(4, 4), chords=[(Fr(0), 'C'), (Fr(1), '/E'), (Fr(2), '???'), (Fr(3, 2), 'Dm7')])
    m2 = meas([], chords=[(Fr(1), '/G')])
    sc = X.build_m21(s, [m1, m2], {})
    rh, lh = measures_of(sc, 'RH'), measures_of(sc, 'LH')
    css = list(rh[0].getElementsByClass(harmony.ChordSymbol))
    assert [(float(c.offset), c.root().name, c.bass().name) for c in css] == [
        (0, 'C', 'C'), (1, 'C', 'E'), (1.5, 'D', 'D')]
    assert css[2].chordKind == 'minor-seventh'
    assert css[0].writeAsChord is False
    cs2 = list(rh[1].getElementsByClass(harmony.ChordSymbol))
    assert [(float(c.offset), c.root().name, c.bass().name) for c in cs2] == [(1, 'D', 'G')]
    assert not lh[0].getElementsByClass(harmony.ChordSymbol)
    assert s._last_cs is cs2[0]


def test_slash_chord_without_previous_is_dropped():
    sc = X.build_m21(song(), [meas([], ts=(4, 4), chords=[(Fr(0), '/E')])], {})
    assert not measures_of(sc, 'RH')[0].getElementsByClass(harmony.ChordSymbol)


def test_slash_chord_with_broken_previous_is_dropped(monkeypatch):
    s = song()
    s._last_cs = SimpleNamespace(root=lambda: SimpleNamespace(name='C'), chordKind='major', chordKindStr='')
    monkeypatch.setattr(X.harmony, 'ChordSymbol', lambda **kw: (_ for _ in ()).throw(ValueError('x')))
    sc = X.build_m21(s, [meas([], ts=(4, 4), chords=[(Fr(0), '/E')])], {})
    assert not measures_of(sc, 'RH')[0].getElementsByClass(harmony.ChordSymbol)


def test_text_expressions():
    m = meas([], ts=(4, 4), texts=[(0, Fr(1), 'Chorus', 'above'), (1, Fr(2), 'Verse 2', 'below'),
                                  (0, Fr(3), 'rit.', 'below'), (0, Fr(0), 'Bridge', 'above'),
                                  (0, Fr(0), 'Ending', 'above'), (0, Fr(0), 'a Verse', 'above')])
    sc = X.build_m21(song(), [m], {})
    rh = list(measures_of(sc, 'RH')[0].getElementsByClass(expressions.TextExpression))
    lh = list(measures_of(sc, 'LH')[0].getElementsByClass(expressions.TextExpression))
    got = {t.content: (float(t.offset), t.placement, t.style.fontStyle) for t in rh}
    assert got == {'Chorus': (1.0, 'above', 'bolditalic'), 'rit.': (3.0, 'below', None),
                   'Bridge': (0.0, 'above', 'bolditalic'), 'Ending': (0.0, 'above', 'bolditalic'),
                   'a Verse': (0.0, 'above', None)}
    assert [(t.content, float(t.offset), t.placement, t.style.fontStyle) for t in lh] == [
        ('Verse 2', 2.0, 'below', 'bolditalic')]


# ------------------------------------------------------------------ voltas and slurs

def test_voltas():
    ms = [meas(ts=(4, 4), x0=0, x1=50), meas(x0=50, x1=100, volta=([1, 2], 120)), meas(x0=100, x1=150),
          meas(x0=150, x1=200), meas(x0=200, x1=250, volta=([3], 260)), meas(sys_id=1, x0=0),
          meas(sys_id=1, x0=10, volta=([4], 100)), meas(sys_id=1, x0=20), meas(sys_id=1, x0=300)]
    sc = X.build_m21(song(), ms, {})
    for pid in ('RH', 'LH'):
        rb = list(parts_of(sc)[pid].getElementsByClass(spanner.RepeatBracket))
        mm = measures_of(sc, pid)
        assert [r.number for r in rb] == ['1, 2', '3', '4']
        assert [list(r.getSpannedElements()) for r in rb] == [[mm[1], mm[2]], [mm[4]], [mm[6], mm[7]]]


def test_volta_stops_before_the_next_volta_and_at_the_x_end():
    ms = [meas(ts=(4, 4), x0=0, volta=([1], 500)), meas(x0=10), meas(x0=20, volta=([2], 500)), meas(x0=30),
          meas(x0=40, volta=([3], 45)), meas(x0=41), meas(x0=42), meas(x0=43)]
    sc = X.build_m21(song(), ms, {})
    mm = measures_of(sc, 'RH')
    rb = list(parts_of(sc)['RH'].getElementsByClass(spanner.RepeatBracket))
    assert [list(r.getSpannedElements()) for r in rb] == [[mm[0], mm[1]], [mm[2], mm[3]], [mm[4], mm[5]]]
    assert len(parts_of(sc)['LH'].getElementsByClass(spanner.RepeatBracket)) == 3


def test_slurs_only_between_events_of_one_staff_that_were_built():
    a = ev(0, [head(30)]); b = ev(1, [head(31)]); c = ev(2, [head(14)], staff=1); d = ev(3, [head(15)], staff=1)
    lost = ev(0, [head(30)])
    lost.onset = None
    sc = X.build_m21(song(), [meas([a, b, c, d, lost], ts=(4, 4))], {'slurs': [(a, b), (a, c), (c, d), (a, lost)]})
    rh = list(parts_of(sc)['RH'].getElementsByClass(spanner.Slur))
    lh = list(parts_of(sc)['LH'].getElementsByClass(spanner.Slur))
    assert [list(s.getSpannedElements()) for s in rh] == [[a.m21, b.m21]]
    assert [list(s.getSpannedElements()) for s in lh] == [[c.m21, d.m21]]
    assert float(rh[0].offset) == 0
    assert float(lh[0].offset) == 0


# ------------------------------------------------------------------ extract / main

class FakeScore:
    def __init__(self):
        self.written = []

    def write(self, fmt, fp, makeNotation):
        self.written.append((fmt, fp, makeNotation))
        open(fp, 'w').write('<x/>')


def fake_pipeline(monkeypatch, songs, built):
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    monkeypatch.setattr(X, 'has_german_note_names', lambda doc: True)
    monkeypatch.setattr(X, 'find_songs', lambda doc: songs)
    seen = {}
    monkeypatch.setattr(X, 'build_song', lambda doc, s, cache, log: built(s, cache, log))
    monkeypatch.setattr(X, 'build_m21', lambda s, ms, extra: seen.setdefault('args', []).append((s, ms, extra))
                        or FakeScore())
    return seen


def test_extract_writes_files_and_report(monkeypatch, tmp_path, capsys):
    s1 = SimpleNamespace(number=1, title='Ne "szolj"!', pages=[0, 1], max_lines=3)
    s2 = SimpleNamespace(number=2, title='Nothing', pages=[2], max_lines=1)
    s3 = SimpleNamespace(number=3, title='Skipped', pages=[3], max_lines=1)
    m_a = meas(ts=(3, 4), key=2, right_bar='end-repeat')
    m_b = meas()
    m_b.ok = False
    m_c = meas()
    m_c.ok = False

    def built(s, cache, log):
        if s.number == 2:
            return None, None
        cache[0] = type('P', (), {})()
        cache[0].slurs = ['A']
        cache[1] = type('P', (), {})()
        cache[1].slurs = ['B']
        log.append('hello')
        return [m_a, m_b, m_c], {'verses': 2, 'labels': {'ok': 3}}

    seen = fake_pipeline(monkeypatch, [s1, s2, s3], built)
    out = tmp_path / 'sub' / 'out'
    X.extract(object(), out, ['1-2'])
    assert sjjpdf.text.GERMAN_NOTE_NAMES is True
    rep = json.loads((out / 'report.json').read_text(encoding='utf-8'))
    assert rep[1] == {'number': 2, 'title': 'Nothing', 'error': 'no music found'}
    assert rep[0] == {'number': 1, 'title': 'Ne "szolj"!', 'file': '001_Ne_szolj.musicxml', 'pages': [1, 2],
                      'measures': 3, 'time': '3/4', 'key': 2, 'lyric_lines': 2, 'max_lines_per_system': 3,
                      'has_repeat': True, 'doubtful_measures': [2, 3], 'solver': {'ok': 3}, 'log': ['hello']}
    assert len(rep) == 2
    assert (out / '001_Ne_szolj.musicxml').read_text() == '<x/>'
    assert not list(out.glob('003*'))
    ((song_arg, ms_arg, extra),) = seen['args']
    assert song_arg is s1
    assert ms_arg == [m_a, m_b, m_c]
    assert extra == {'slurs': ['A', 'B'], 'repeat_times': 3}
    text = capsys.readouterr().out
    assert 'chord note names: German/Hungarian (H = B, B = Bb)' in text
    assert '  1 Ne "szolj"!' in text
    assert "m=  3 bad=2 {'ok': 3}" in text


def test_extract_repeat_times_floor_and_flags(monkeypatch, tmp_path, capsys):
    s1 = SimpleNamespace(number=5, title='T', pages=[0], max_lines=0)
    m = meas(ts=(4, 4), right_bar='regular')

    def built(s, cache, log):
        cache[0] = type('P', (), {})()
        return [m], {'verses': 0, 'labels': {}}

    seen = fake_pipeline(monkeypatch, [s1], built)
    monkeypatch.setattr(X, 'has_german_note_names', lambda doc: False)
    X.extract(object(), tmp_path, None)
    assert seen['args'][0][2] == {'slurs': [], 'repeat_times': 2}
    rep = json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
    assert rep[0]['has_repeat'] is False
    assert rep[0]['doubtful_measures'] == []
    assert rep[0]['pages'] == [1]
    assert 'chord note names: English' in capsys.readouterr().out
    assert (tmp_path / '005_T.musicxml').exists()


def test_extract_all_songs_when_no_selection(monkeypatch, tmp_path):
    ss = [SimpleNamespace(number=n, title=f't{n}', pages=[0], max_lines=1) for n in (1, 2, 3)]
    got = []

    def built(s, cache, log):
        got.append(s.number)
        return None, None

    fake_pipeline(monkeypatch, ss, built)
    X.extract(object(), tmp_path, None)
    assert got == [1, 2, 3]
    X.extract(object(), tmp_path, ['2'])
    assert got == [1, 2, 3, 2]
    assert len(json.loads((tmp_path / 'report.json').read_text())) == 1


def test_main_parses_arguments(monkeypatch):
    calls = []
    monkeypatch.setattr(X.pymupdf, 'open', lambda p: ('doc', p))
    monkeypatch.setattr(X, 'extract', lambda *a: calls.append(a))
    monkeypatch.setattr('sys.argv', ['sjj_extract', 'book.pdf'])
    X.main()
    monkeypatch.setattr('sys.argv', ['sjj_extract', 'book.pdf', '-o', 'outdir', '--songs', '1-3', '7'])
    X.main()
    assert calls == [(('doc', 'book.pdf'), 'sjj_musicxml', None), (('doc', 'book.pdf'), 'outdir', ['1-3', '7'])]
