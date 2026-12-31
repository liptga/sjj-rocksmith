"""Mutation-killing tests for the test-vector part of tools/make_calibration.py (step 92)."""
import json
import re
from pathlib import Path

import pytest

import make_calibration as MC


class FakeRng:
    """random() always returns `r`; normal() adds nothing; uniform() returns nothing."""

    def __init__(self, r):
        self.r = r

    def random(self):
        return self.r

    def normal(self, mu, sd):
        return 0.0

    def uniform(self, a, b, n):
        return []


def test_taps_like_keeps_a_onset_whose_draw_equals_drop():
    assert MC._taps_like([1.0, 2.0], 0.1, 0.0, FakeRng(0.5), drop=0.5) == [1.1, 2.1]
    assert MC._taps_like([1.0, 2.0], 0.1, 0.0, FakeRng(0.49), drop=0.5) == []


def _spy(monkeypatch):
    calls = {'read': [], 'write': []}
    real_read, real_write = Path.read_text, Path.write_text

    def read_text(self, *a, **k):
        calls['read'].append((a, k))
        return real_read(self, *a, **k)

    def write_text(self, *a, **k):
        calls['write'].append((a, k))
        return real_write(self, *a, **k)

    monkeypatch.setattr(Path, 'read_text', read_text)
    monkeypatch.setattr(Path, 'write_text', write_text)
    return calls


def _built(tmp_path, marks_line='1  00:01.234  (1.23456 s)'):
    out = tmp_path / 'cal'
    out.mkdir()
    pieces = []
    for k in range(4):
        stem = f'cal_0{k + 1}_p'
        (out / f'{stem}_marks.txt').write_text(marks_line + '\n', encoding='utf-8')
        pieces.append({'stem': stem, 'beat': {'score': 10.0 * k}})
    (out / 'calibration.json').write_text(json.dumps({'pieces': pieces}), encoding='utf-8')
    return out


def test_vector_cases_reads_utf8_and_rounds_refs_to_ms(tmp_path, monkeypatch):
    out = _built(tmp_path)
    calls = _spy(monkeypatch)
    cases = dict(MC.vector_cases(out))
    assert all(k == {'encoding': 'utf-8'} for a, k in calls['read'] if not a)
    assert any(k.get('encoding') == 'utf-8' for a, k in calls['read'])
    assert [r for _, _, r, _ in cases['steady']] == [[1.235]] * 4
    # the MAD case: tap = ref + 0.05 + offset pattern, exact to the millisecond
    s1_taps = cases['failing'][1][1]
    assert s1_taps == [round(1.235 + 0.05 - 0.08, 3)]


def test_write_vectors_name_indent_and_encoding(tmp_path, monkeypatch):
    out = _built(tmp_path)
    calls = _spy(monkeypatch)
    path = MC.write_vectors(out)
    assert path.name == 'test_vectors.json'
    assert [k for a, k in calls['write'] if k.get('encoding') == 'utf-8' and a and a[0].startswith('{')]
    text = path.read_text(encoding='utf-8')
    assert text.startswith('{\n "about": ')
    assert text.endswith('}\n')


def test_main_defaults_and_help(tmp_path, monkeypatch, capsys):
    sf2 = tmp_path / 'x.sf2'
    sf2.write_bytes(b'')
    seen = []
    monkeypatch.setattr(MC, 'SOUNDFONT', sf2)
    monkeypatch.setattr(MC, 'CAL', tmp_path / 'calx')
    monkeypatch.setattr(MC, 'build', lambda out, soundfont: seen.append((out, soundfont)))
    monkeypatch.setattr(MC, 'write_vectors', lambda out: seen.append(out))
    assert MC.main([]) == 0
    assert seen == [(tmp_path / 'calx', sf2), tmp_path / 'calx']
    seen.clear()
    assert MC.main(['--vectors']) == 0
    assert seen == [tmp_path / 'calx']
    capsys.readouterr()

    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        MC.main(['--help'])
    text = capsys.readouterr().out
    assert '\n'.join(MC.__doc__.strip().splitlines()[:3]) in text      # description kept raw
    for h in ('the GeneralUser GS .sf2 file', 'output folder (default: calibration/)',
              'only rewrite test_vectors.json (the shared tests of the calibration computation)'):
        assert re.search(r'(?m)(^|\s)' + re.escape(h) + r'$', text)     # exact: no XX padding around it
