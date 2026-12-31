"""Mutation steps 24-26: build_m21 of leadsheet.py (metadata, system/clef/key/time/bar lines, slashes, notes, ties, chords)."""
from fractions import Fraction as Fr

import leadsheet as LS
from music21 import bar, clef, expressions, harmony, key, layout, meter, note


def ev(kind, x, char='n', base=Fr(1), **kw):
    e = LS.Ev(kind, x, 0, char, 5)
    e.base = base
    e.dia = 30
    for k, v in kw.items():
        setattr(e, k, v)
    return e


def measure(system, events=(), x0=0, **kw):
    m = LS.Measure(x0, x0 + 100, system)
    m.ts_eff = (4, 4)
    m.length = Fr(4)
    m.events = list(events)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def build(measures, verses=0):
    song = LS.Song(7, 'Title', 's')
    song.verses = verses
    song.measures = measures
    return song, LS.build_m21(song)


def measures_of(sc):
    return list(sc.parts[0].getElementsByClass('Measure'))


def test_metadata_part_measure_numbers_and_system_layout_clef_key_time():
    ms = [measure(0, key=2, ts=(3, 4)), measure(0), measure(1, ts=None)]
    song, sc = build(ms)
    assert sc.metadata.title == 'Title'
    assert sc.metadata.number == '7'
    assert sc.metadata.movementName == '7. Title'
    assert sc.parts[0].id == 'Melody'
    mm = measures_of(sc)
    assert [m.number for m in mm] == [1, 2, 3]
    sl = [list(m.getElementsByClass(layout.SystemLayout)) for m in mm]
    assert [len(x) for x in sl] == [1, 0, 1]
    assert all(x[0].isNew is True and x[0].offset == 0 for x in sl if x)
    assert [len(list(m.getElementsByClass(clef.TrebleClef))) for m in mm] == [1, 0, 0]
    assert mm[0].getElementsByClass(clef.TrebleClef)[0].offset == 0
    ks = mm[0].getElementsByClass(key.KeySignature)
    assert len(ks) == 1
    assert ks[0].sharps == 2
    assert ks[0].offset == 0
    assert not mm[1].getElementsByClass(key.KeySignature)
    ts = mm[0].getElementsByClass(meter.TimeSignature)
    assert len(ts) == 1
    assert ts[0].ratioString == '3/4'
    assert ts[0].offset == 0
    assert not mm[2].getElementsByClass(meter.TimeSignature)


def test_bar_lines():
    ms = [measure(0, left_bar='start-repeat', right_bar='end-repeat'), measure(0, right_bar='double'),
          measure(0, right_bar='final'), measure(0)]
    _, sc = build(ms, verses=3)
    mm = measures_of(sc)
    assert isinstance(mm[0].leftBarline, bar.Repeat)
    assert mm[0].leftBarline.direction == 'start'
    assert isinstance(mm[0].rightBarline, bar.Repeat)
    assert mm[0].rightBarline.direction == 'end'
    assert mm[0].rightBarline.times == 3
    assert mm[1].leftBarline is None
    assert mm[1].rightBarline.type == 'double'
    assert mm[2].rightBarline.type == 'final'
    assert mm[3].leftBarline is None
    assert mm[3].rightBarline is None
    _, sc = build([measure(0, right_bar='end-repeat')], verses=1)
    assert measures_of(sc)[0].rightBarline.times == 2


def test_rests_and_slashes():
    full = ev('rest', 1, '∑', base=Fr(4))
    q = ev('rest', 1, 'Œ')
    _, sc = build([measure(0, [full]), measure(0, [q])])
    r0, r1 = [m.notesAndRests[0] for m in measures_of(sc)]
    assert r0.fullMeasure is True
    assert r0.duration.quarterLength == 4
    assert r1.fullMeasure == 'auto'
    assert r1.duration.quarterLength == 1
    s = [ev('slash', 1), ev('slash', 2), ev('note', 3), ev('slash', 4)]
    _, sc = build([measure(0, s)])
    m = measures_of(sc)[0]
    texts = sorted((float(t.offset), t.content) for t in m.getElementsByClass(expressions.TextExpression))
    assert texts == [(0.0, 'slash'), (0.0, 'slashes'), (1.0, 'slash'), (3.0, 'slash'), (3.0, 'slashes')]
    nr = m.notesAndRests
    assert [isinstance(x, note.Rest) for x in nr] == [True, True, False, True]


def test_notes_accidentals_ties_stems_lyrics_offsets():
    a = ev('note', 1, acc=-1, alter=-1, stem=(0, 0, True), tie_start=True, lyrics={1: ('a-', 'begin'), 2: ('b', 'single')})
    b = ev('note', 2, acc=0, tie_start=True, tie_stop=True, stem=(0, 0, False))
    c = ev('note', 3, acc=1, alter=1, tie_stop=True)
    d = ev('note', 4, alter=1)
    e = ev('note', 5)
    f, g, h = (ev('note', 6 + i, base=Fr(1, 2), tuplet=(3, 2)) for i in range(3))
    _, sc = build([measure(0, [a, b, c, d, e, f, g, h])])
    n = list(measures_of(sc)[0].notes)
    assert n[0].pitch.accidental.name == 'flat'
    assert n[0].pitch.accidental.displayStatus is True
    assert n[1].pitch.accidental.name == 'natural'
    assert n[1].pitch.accidental.displayStatus is True
    assert n[2].pitch.accidental.name == 'sharp'
    assert n[2].pitch.accidental.displayStatus is True
    assert n[3].pitch.accidental.name == 'sharp'
    assert n[3].pitch.accidental.displayStatus is False
    assert n[4].pitch.accidental is None
    assert [x.tie.type if x.tie else None for x in n[:5]] == ['start', 'continue', 'stop', None, None]
    assert [x.stemDirection for x in n[:3]] == ['up', 'down', 'unspecified']
    assert [(ly.text, ly.number, ly.syllabic) for ly in n[0].lyrics] == [('a-', 1, 'begin'), ('b', 2, 'single')]
    assert n[0].duration.quarterLength == 1
    assert [x.offset for x in n[:5]] == [0, 1, 2, 3, 4]
    assert [x.offset for x in n[5:]] == [5, 5 + Fr(1, 3), 5 + Fr(2, 3)]


def test_chord_symbols_skip_unreadable_ones_and_sit_on_the_nearest_event():
    m = measure(0, [ev('note', 10), ev('note', 100)], chords=[(1, '??'), (2, '/G'), (95, 'Am')])
    m2 = measure(0, chords=[(50, 'C')])
    _, sc = build([m, m2])
    mm = measures_of(sc)
    cs = list(mm[0].getElementsByClass(harmony.ChordSymbol))
    assert len(cs) == 1
    assert cs[0].writeAsChord is False
    assert cs[0].offset == 1
    cs2 = list(mm[1].getElementsByClass(harmony.ChordSymbol))
    assert len(cs2) == 1
    assert cs2[0].offset == 0
