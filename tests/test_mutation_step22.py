"""Mutation step 22: m21_duration / reconcile_chords of leadsheet, _segment_mp3 / _line of tap_check, dedupe_words of sjj_extract."""
from fractions import Fraction as Fr

import numpy as np

import leadsheet as LS
import sjj_extract as X
import tap_check as TC


def _ev(kind, char, base=Fr(1, 2), tuplet=None, dots=0):
    e = LS.Ev(kind, 0, 0, char)
    e.base, e.tuplet, e.dots = base, tuplet, dots
    return e


def test_m21_duration_rest_note_and_tuplet():
    assert LS.m21_duration(_ev('rest', '∑'), Fr(3)).quarterLength == 3.0
    # only a whole-measure rest takes the measure length; every other rest or note follows its own value
    assert LS.m21_duration(_ev('rest', 'r', Fr(1)), Fr(3)).quarterLength == 1.0
    assert LS.m21_duration(_ev('note', '∑', Fr(1)), Fr(3)).quarterLength == 1.0
    assert LS.m21_duration(_ev('note', 'n', Fr(1), dots=1), Fr(3)).quarterLength == 1.5
    d = LS.m21_duration(_ev('note', 'n', Fr(1, 2), tuplet=(3, 2)), Fr(3))
    assert d.quarterLength == Fr(1, 3)
    assert (d.tuplets[0].numberNotesActual, d.tuplets[0].numberNotesNormal) == (3, 2)
    assert d.tuplets[0].durationNormal.type == 'eighth'
    d = LS.m21_duration(_ev('note', 'n', Fr(1, 2), tuplet=(5, 4)), Fr(3))     # normal count differs from music21's default 2
    assert d.quarterLength == Fr(2, 5)
    assert (d.tuplets[0].numberNotesActual, d.tuplets[0].numberNotesNormal) == (5, 4)


def _song(number, rows):
    s = LS.Song(number, 't', 's')
    for chords in rows:
        m = LS.Measure(0, 100, 0)
        m.chords = [(i * 10, c) for i, c in enumerate(chords)]
        s.measures.append(m)
    return s


def test_reconcile_chords_counts_and_logs_measure_numbers():
    hu, en = _song(5, [['C'], ['B', 'D']]), _song(5, [['C'], ['H', 'E']])
    assert LS.reconcile_chords(hu, en) == 2
    assert [c for _, c in hu.measures[1].chords] == ['H', 'E']
    assert hu.log == ['song 5: measure 2: chord B read as H (the English edition)',
                      'song 5: measure 2: chord D read as E (the English edition)']


def test_segment_mp3_cuts_with_padding(monkeypatch):
    got = []
    monkeypatch.setattr(TC.AUD, 'encode', lambda path, data, sr, kind, *a, **k: got.append((path, data, sr, kind)))
    y = np.arange(1000, dtype=float)
    TC._segment_mp3(y, 100, 1.0, 2.0, 'p.mp3')
    path, data, sr, kind = got[-1]
    assert (path, sr, kind) == ('p.mp3', 100, 'mp3')
    assert data.shape == (140, 1)
    assert data[0, 0] == 80
    assert data[-1, 0] == 219
    TC._segment_mp3(y, 100, 0.1, 9.9, 'q.mp3')       # clipped at both ends
    data = got[-1][1]
    assert data.shape == (1000, 1)
    assert data[0, 0] == 0


def test_line_error_and_normal():
    why = 'x' * 100 + ''.join(chr(65 + i % 26) for i in range(170))
    assert TC._line({'status': 'error', 'number': 7, 'why': [why, 'other']}) == '  7 ERROR ' + why[-160:]
    r = {'status': 'ok', 'number': 12, 'gate2_errors': [1], 'verses': {'1': [1, 2], '2': [3]}}
    assert TC._line(r) == ' 12 ' + ' ' * 30 + ' ok    gate2 1 (3 lines)'
    r['title'] = 'T' * 40
    assert TC._line(r) == ' 12 ' + 'T' * 30 + ' ok    gate2 1 (3 lines)'


def _w(text, x0, y):
    return X.Word(text, x0, x0 + 5, y)


def test_dedupe_words_tolerance():
    a = _w('G', 10.0, 20.0)
    assert X.dedupe_words([a, _w('G', 11.4, 20.0)]) == [a]        # same place: one is dropped
    assert X.dedupe_words([a, _w('G', 10.0, 21.4)]) == [a]
    for other in (_w('G', 11.5, 20.0), _w('G', 11.6, 20.0), _w('G', 10.0, 21.5), _w('G', 10.0, 21.6),
                  _w('G', 8.4, 20.0), _w('D', 10.0, 20.0), _w('G', 50.0, 20.0), _w('G', 10.0, 50.0)):
        assert X.dedupe_words([a, other]) == [a, other]
