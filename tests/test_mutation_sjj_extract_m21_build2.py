"""Mutation-step 210 (second round): build_m21 / extract / main details the first round did not pin."""
import io
import sjjpdf.text
import json
from fractions import Fraction as Fr
from pathlib import Path
from types import SimpleNamespace

import pytest
from music21 import clef, harmony, key, layout, meter, spanner

import sjj_extract as X
from test_mutation_sjj_extract_m21_build import (FakeScore, ev, head, measures_of, meas, parts_of, song)


def test_elements_sit_at_offset_zero():
    a, b = ev(0, [head(30)]), ev(1, [head(31)])
    ms = [meas([a, b], ts=(3, 4), ts_eff=(3, 4), length=Fr(3), key=1, volta=([1], 500)), meas(),
          meas(sys_id=1, x0=500)]
    sc = X.build_m21(song(), ms, {'slurs': [(a, b)]})
    for tb in sc.recurse().getElementsByClass('TextBox'):
        assert sc.elementOffset(tb) == 0
    rh, lh = parts_of(sc)['RH'], parts_of(sc)['LH']
    assert rh.elementOffset(rh.getElementsByClass('Instrument')[0]) == 0
    assert all(sc.elementOffset(p) == 0 for p in (rh, lh))
    assert sc.elementOffset(sc.getElementsByClass(layout.StaffGroup)[0]) == 0
    assert len(rh.getElementsByClass(spanner.RepeatBracket)) == 1
    for p in (rh, lh):
        for rb in p.getElementsByClass(spanner.RepeatBracket):
            assert p.elementOffset(rb) == 0
    for sl in rh.getElementsByClass(spanner.Slur):
        assert rh.elementOffset(sl) == 0
    m1, m3 = measures_of(sc, 'RH')[0], measures_of(sc, 'RH')[2]
    for m in (m1, m3):
        (sl,) = m.getElementsByClass(layout.SystemLayout)
        assert sl.isNew is True
        assert m.elementOffset(sl) == 0
    for el in list(m1.getElementsByClass((clef.Clef, key.KeySignature, meter.TimeSignature))) + list(m1.voices):
        assert m1.elementOffset(el) == 0
    lh0 = measures_of(sc, 'LH')[0]
    for el in lh0.getElementsByClass(clef.Clef):
        assert lh0.elementOffset(el) == 0


def test_gap_after_an_earlier_note_is_filled_with_its_own_length():
    sc = X.build_m21(song(), [meas([ev(0, [head(30)]), ev(3, [head(31)])], ts=(4, 4))], {})
    (v,) = measures_of(sc, 'RH')[0].voices
    assert [(float(e.offset), float(e.quarterLength), e.isRest) for e in v.notesAndRests] == [
        (0, 1, False), (1, 2, True), (3, 1, False)]


def test_double_accidentals_and_raw_lyric_text():
    e = ev(0, [head(30, alter=2, acc=2)], lyrics={1: ('x-', 'single'), 2: ('-y', 'single')})
    X.build_m21(song(), [meas([e], ts=(4, 4))], {})
    assert e.m21.pitch.accidental.name == 'double-sharp'
    assert e.m21.pitch.accidental.displayStatus is True
    assert [(ly.number, ly.text, ly.syllabic) for ly in e.m21.lyrics] == [(1, 'x-', 'single'), (2, '-y', 'single')]


def test_whole_measure_rest_shorter_than_the_bar_leaves_no_tail():
    r = ev(0, rest='r', whole_measure=True, base=Fr(2))
    sc = X.build_m21(song(), [meas([r], ts=(3, 4), ts_eff=(3, 4), length=Fr(3))], {})
    (v,) = measures_of(sc, 'RH')[0].voices
    assert [(float(e.offset), float(e.quarterLength)) for e in v.notesAndRests] == [(0, 2)]
    r = ev(0, rest='r', whole_measure=True, base=Fr(2))
    sc = X.build_m21(song(), [meas([r], ts=(4, 4), length=Fr(4))], {})
    (v,) = measures_of(sc, 'RH')[0].voices
    assert [(float(e.offset), float(e.quarterLength)) for e in v.notesAndRests] == [(0, 2)]


def test_chord_symbols_slash_without_previous_and_broken_slash_keep_going(monkeypatch):
    m = meas([], ts=(4, 4), chords=[(Fr(0), '/E'), (Fr(1), 'C')])
    sc = X.build_m21(song(), [m], {})
    assert [(float(c.offset), c.root().name) for c in
            measures_of(sc, 'RH')[0].getElementsByClass(harmony.ChordSymbol)] == [(1.0, 'C')]
    real = harmony.ChordSymbol

    def fake(**kw):
        if kw.get('bass') == 'E':
            raise ValueError('broken')
        return real(**kw)

    s = song()
    s._last_cs = real(root='C', kind='major')
    monkeypatch.setattr(X.harmony, 'ChordSymbol', fake)
    m = meas([], ts=(4, 4), chords=[(Fr(0), '/E'), (Fr(1), 'D')])
    sc = X.build_m21(s, [m], {})
    assert [(float(c.offset), c.root().name) for c in
            measures_of(sc, 'RH')[0].getElementsByClass(real)] == [(1.0, 'D')]


def test_slash_chord_keeps_the_kind_of_the_previous_chord():
    m = meas([], ts=(4, 4), chords=[(Fr(0), 'Dm7'), (Fr(1), '/G')])
    sc = X.build_m21(song(), [m], {})
    first, second = measures_of(sc, 'RH')[0].getElementsByClass(harmony.ChordSymbol)
    assert (second.root().name, second.bass().name) == ('D', 'G')
    assert second.chordKind == 'minor-seventh'
    assert second.chordKindStr == 'm7'


def test_pickup_padding_never_negative_for_long_measures():
    for ts, length in (((3, 4), Fr(7, 2)), ((3, 4), Fr(5)), ((4, 4), Fr(9, 2))):
        sc = X.build_m21(song(), [meas([], ts=ts, ts_eff=ts, length=length)], {})
        assert measures_of(sc, 'RH')[0].paddingLeft == 0.0


def test_volta_on_the_last_measure():
    ms = [meas(ts=(4, 4), x0=0), meas(x0=10, volta=([1], 500))]
    sc = X.build_m21(song(), ms, {})
    (rb,) = parts_of(sc)['RH'].getElementsByClass(spanner.RepeatBracket)
    assert list(rb.getSpannedElements()) == [measures_of(sc, 'RH')[1]]


# ------------------------------------------------------------------ extract / main details

def test_extract_passes_the_document_and_writes_exact_files(monkeypatch, tmp_path, capsys):
    doc = object()
    long_title = 'A' * 45
    s1 = SimpleNamespace(number=1, title=long_title, pages=[0], max_lines=1)
    seen = {}
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    monkeypatch.setattr(X, 'has_german_note_names', lambda d: seen.setdefault('german', d) is doc)
    monkeypatch.setattr(X, 'find_songs', lambda d: seen.setdefault('songs', d) is doc and [s1])

    def build_song(d, s, cache, log):
        seen['build'] = d
        cache[0] = type('P', (), {})()
        return [meas(ts=(4, 4))], {'verses': 1, 'labels': {}}

    class Score(FakeScore):
        def write(self, fmt, fp, makeNotation):
            seen['write'] = (fmt, makeNotation)
            super().write(fmt, fp, makeNotation)

    monkeypatch.setattr(X, 'build_song', build_song)
    monkeypatch.setattr(X, 'build_m21', lambda s, ms, extra: Score())
    kw = []
    real_write = Path.write_text

    def spy(self, data, *a, **k):
        kw.append(k)
        return real_write(self, data, *a, **k)

    monkeypatch.setattr(Path, 'write_text', spy)
    X.extract(doc, tmp_path, None)
    assert seen['german'] is doc
    assert seen['songs'] is doc
    assert seen['build'] is doc
    assert seen['write'] == ('musicxml', False)
    assert kw == [{'encoding': 'utf-8'}]
    rep = [{'number': 1, 'title': long_title, 'file': '001_' + long_title + '.musicxml', 'pages': [1], 'measures': 1,
            'time': '4/4', 'key': None, 'lyric_lines': 1, 'max_lines_per_system': 1, 'has_repeat': False,
            'doubtful_measures': [], 'solver': {}, 'log': []}]
    assert (tmp_path / 'report.json').read_text(encoding='utf-8') == json.dumps(rep, indent=1, ensure_ascii=False)
    out = capsys.readouterr().out
    assert '  1 ' + 'A' * 40 + ' ' in out
    assert 'A' * 41 not in out


def test_extract_report_keeps_non_ascii_titles(monkeypatch, tmp_path):
    s1 = SimpleNamespace(number=1, title='él', pages=[0], max_lines=1)
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    monkeypatch.setattr(X, 'has_german_note_names', lambda d: False)
    monkeypatch.setattr(X, 'find_songs', lambda d: [s1])
    monkeypatch.setattr(X, 'build_song', lambda *a: (None, None))
    X.extract(object(), tmp_path, None)
    assert 'él' in (tmp_path / 'report.json').read_bytes().decode('utf-8')


def test_main_builds_the_parser_with_the_module_doc(monkeypatch):
    import argparse
    seen = {}
    real = argparse.ArgumentParser

    def spy(*a, **k):
        seen.update(k)
        return real(*a, **k)

    monkeypatch.setattr(X, 'argparse', SimpleNamespace(ArgumentParser=spy,
                        RawDescriptionHelpFormatter=argparse.RawDescriptionHelpFormatter))
    monkeypatch.setattr(X.pymupdf, 'open', lambda p: p)
    monkeypatch.setattr(X, 'extract', lambda *a: None)
    monkeypatch.setattr('sys.argv', ['sjj_extract', 'b.pdf'])
    X.main()
    assert seen == {'description': X.__doc__, 'formatter_class': argparse.RawDescriptionHelpFormatter}
