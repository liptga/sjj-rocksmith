import json
import re
import sys
from fractions import Fraction as Fr
from pathlib import Path

import pytest
from music21 import note

import compare_editions as CE
from test_compare_suspects import bass_bar, write


def test_F_snaps_to_denominators_up_to_96():
    assert CE.frac(Fr(1, 97)) == Fr(1, 96)
    assert CE.frac(0.5) == Fr(1, 2)


def test_only_six_differing_events_per_side_are_listed(tmp_path):
    def eighths(first):
        return [(i * 0.5, note.Note(first + i, quarterLength=0.5)) for i in range(8)]
    a = write(tmp_path / 'a.musicxml', [eighths(60)], [bass_bar()])
    b = write(tmp_path / 'b.musicxml', [eighths(70)], [bass_bar()])
    (staff, measure, kind, detail), = CE.compare_song(a.path, b.path)
    assert (staff, measure, kind) == (0, 1, 'notes')
    assert len(detail['a']) == 6
    assert len(detail['b']) == 6
    assert detail['a'][0][1] == (60,)
    assert detail['b'][5][1] == (75,)


def test_help_text_keeps_docstring_layout(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '200')
    monkeypatch.setattr(sys, 'argv', ['compare_editions.py', '--help'])
    with pytest.raises(SystemExit):
        CE.main()
    out = capsys.readouterr().out
    assert 'Compare the extracted scores of two editions' in out
    assert '\n    python tools/compare_editions.py data/musicxml_E data/musicxml_H [-o differences.json]\n' in out
    assert re.search(r'--out OUT\s+write all differences to this JSON file\n', out)


def test_main_output_flushes_and_writes_utf8_indented_json(tmp_path, monkeypatch, capsys):
    da, db = tmp_path / 'E', tmp_path / 'H'
    da.mkdir()
    db.mkdir()
    for d in (da, db):
        w = write(d / '001_x.musicxml', [[(0, note.Note(60, quarterLength=4))]], [bass_bar()])
        Path(w.path).rename(d / 'ä01_x.musicxml')
    calls, writes = [], []
    real_print, real_write = print, Path.write_text
    monkeypatch.setattr(CE, 'print', lambda *a, **k: (calls.append((a, k)), real_print(*a, **k)), raising=False)

    def spy(self, data, *a, **k):
        writes.append((data, k))
        return real_write(self, data, *a, **k)
    monkeypatch.setattr(Path, 'write_text', spy)
    monkeypatch.setattr(CE, 'compare_song', lambda x, y: [(0, 1, 'length', Fr(1, 3))])
    out = tmp_path / 'diff.json'
    monkeypatch.setattr(sys, 'argv', ['compare_editions.py', str(da), str(db), '-o', str(out)])
    CE.main()
    assert calls[0][1] == {'flush': True}
    assert calls[0][0] == ('ä01 1 differences',)
    (data, kw), = writes
    assert kw == {'encoding': 'utf-8'}
    assert data == json.dumps({'ä01': [[0, 1, 'length', '1/3']]}, indent=1, ensure_ascii=False)
    assert 'ä01' in data
    assert '\n "ä01": [\n  [\n' in data
