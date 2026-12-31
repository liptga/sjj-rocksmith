"""Mutation step 218: main of leadsheet.py (argument parsing, report file), with extract stubbed."""
import json

import pytest

import leadsheet as LS


def _rig(monkeypatch):
    calls = []

    def fake(lang, out, songs, review=None):
        calls.append((lang, out, songs, review))
        return [{'number': 152, 'title': 'Ü é'}]

    monkeypatch.setattr(LS, 'extract', fake)
    return calls


def test_main_defaults_and_report(monkeypatch, tmp_path):
    calls = _rig(monkeypatch)
    LS.main(['-o', str(tmp_path)])
    assert calls == [('H', str(tmp_path), None, None)]
    text = (tmp_path / 'report_lead.json').read_text(encoding='utf-8')
    assert text == json.dumps([{'number': 152, 'title': 'Ü é'}], indent=1, ensure_ascii=False)
    assert 'Ü é' in text


def test_main_all_options(monkeypatch, tmp_path):
    calls = _rig(monkeypatch)
    LS.main(['--out', str(tmp_path), '--lang', 'E', '--songs', '152', '155', '--review', 'rv'])
    assert calls == [('E', str(tmp_path), [152, 155], 'rv')]
    LS.main(['-o', str(tmp_path), '--songs'])
    assert calls[-1][2] == []


def test_main_out_required_and_help(monkeypatch, capsys):
    _rig(monkeypatch)
    with pytest.raises(SystemExit) as e:
        LS.main([])
    assert e.value.code == 2
    assert '--out' in capsys.readouterr().err
    with pytest.raises(SystemExit):
        LS.main(['--help'])
    raw = capsys.readouterr().out
    out = ' '.join(raw.split())
    assert '--review REVIEW folder for the pictures of what was read (tools/leadsheet_review.py)' in out
    assert 'XX' not in out
    # RawDescriptionHelpFormatter keeps the docstring's line breaks and indentation verbatim
    assert LS.__doc__.strip() in raw


def test_main_writes_report_with_utf8_encoding(monkeypatch, tmp_path):
    _rig(monkeypatch)
    seen = {}
    orig = LS.Path.write_text

    def spy(self, data, *a, **kw):
        seen['kw'] = kw
        seen['a'] = a
        return orig(self, data, *a, **kw)

    monkeypatch.setattr(LS.Path, 'write_text', spy)
    LS.main(['-o', str(tmp_path)])
    assert seen['kw'].get('encoding', seen['a'][0] if seen['a'] else None) == 'utf-8'

