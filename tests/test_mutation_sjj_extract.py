"""Mutation-step 62: make_chord_symbol and ev_center of tools/sjj_extract.py."""
import types

import pytest

import sjj_extract as X


def test_slash_only_text_returns_bass_marker():
    assert X.make_chord_symbol('/Eb') == ('slash', 'E-')
    assert X.make_chord_symbol(' /F# ') == ('slash', 'F#')
    assert X.make_chord_symbol('/G') == ('slash', 'G')
    assert X.make_chord_symbol('/h') is None
    assert X.make_chord_symbol('H') is None


def test_root_and_bass_accidentals():
    cs = X.make_chord_symbol('F#m/C#')
    assert (cs.root().name, cs.bass().name, cs.chordKind, cs.chordKindStr) == ('F#', 'C#', 'minor', 'm')
    cs = X.make_chord_symbol('Bb/Db')
    assert (cs.root().name, cs.bass().name) == ('B-', 'D-')
    cs = X.make_chord_symbol('G')
    assert cs.root().name == 'G'


def test_chord_symbol_arguments_and_fallback(monkeypatch):
    calls = []

    def fake(**kw):
        calls.append(kw)
        if kw.get('kind') != 'major':
            raise ValueError('unsupported kind')
        return kw

    import sjjpdf.m21out
    monkeypatch.setattr(sjjpdf.m21out, 'harmony', types.SimpleNamespace(ChordSymbol=fake))
    # kind accepted at once
    assert X.make_chord_symbol('C') == {'root': 'C', 'bass': None, 'kind': 'major', 'kindStr': ''}
    # kind rejected -> fallback to major with the same root/bass/kindStr
    calls.clear()
    res = X.make_chord_symbol('Ebm7/Bb')
    assert calls[0] == {'root': 'E-', 'bass': 'B-', 'kind': 'minor-seventh', 'kindStr': 'm7'}
    assert res == {'root': 'E-', 'bass': 'B-', 'kind': 'major', 'kindStr': 'm7'}


def test_ev_center():
    e = types.SimpleNamespace(x=10.0)
    assert X.ev_center(e, 4.0) == 12.0
    assert X.ev_center(e, 0.0) == 10.0
