import json
from pathlib import Path

import jwpub_paragraph_notes as JPN


def _fake(monkeypatch, calls):
    def fake(n, lang, data, gen=None):
        calls.append((n, lang, data, gen))
        return {'title': 'Dicsérjétek és', 'lines': [1, 2, 3]}
    monkeypatch.setattr(JPN, 'paragraph_notes', fake)


def test_write_one_into_rs_root_creates_parents_and_writes_exact_json(tmp_path, monkeypatch):
    calls = []
    _fake(monkeypatch, calls)
    root = tmp_path / 'a' / 'b'
    res = JPN._write_one((7, 'H', 'DATA', tmp_path / 'unused', str(root), 'GEN'))
    p = root / '007' / '007_paragraph_notes.json'
    assert calls == [(7, 'H', 'DATA', 'GEN')]
    assert res == (7, 'Dicsérjétek és', 3, str(p))
    raw = p.read_bytes().replace(b'\r\n', b'\n')
    assert raw == ('{\n "title": "Dicsérjétek és",\n "lines": [\n  1,\n  2,\n  3\n ]\n}').encode('utf-8')
    assert not (tmp_path / 'unused').exists()
    # the folder already exists: no error
    JPN._write_one((7, 'H', 'DATA', tmp_path, str(root), 'GEN'))
    assert json.loads(p.read_text(encoding='utf-8'))['lines'] == [1, 2, 3]


def test_write_one_flat_output_folder(tmp_path, monkeypatch):
    _fake(monkeypatch, [])
    res = JPN._write_one((12, 'H', 'D', str(tmp_path), None, None))
    p = Path(tmp_path) / '012_paragraph_notes.json'
    assert res[3] == str(p)
    assert p.exists()
    assert not (tmp_path / '012').exists()


def test_write_one_passes_utf8_encoding_explicitly(tmp_path, monkeypatch):
    _fake(monkeypatch, [])
    seen = []
    orig = Path.write_text

    def spy(self, data, *args, **kw):
        seen.append((args, kw.get('encoding')))
        return orig(self, data, *args, **kw)
    monkeypatch.setattr(Path, 'write_text', spy)
    JPN._write_one((1, 'H', 'D', str(tmp_path), None, None))
    assert len(seen) == 1
    assert seen[0][1] == 'utf-8' or seen[0][0] == ('utf-8',)
