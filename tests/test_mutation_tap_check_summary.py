"""Mutation-killing tests for tap_check._worker and write_summary."""
import json
from fractions import Fraction

import tap_check as TC


def test_worker_error_report_has_last_600_chars_of_a_3_frame_traceback(monkeypatch):
    # the frames of a real traceback depend on the mutation trampoline, so format_exc is replaced by a recorder
    text = ''.join(chr(65 + i % 26) for i in range(700))
    calls = []

    class FakeTraceback:
        @staticmethod
        def format_exc(limit=None):
            calls.append(limit)
            return text

    def fake(n, **kw):
        raise ValueError('boom')
    monkeypatch.setattr(TC, 'process_song', fake)
    monkeypatch.setattr(TC, 'traceback', FakeTraceback)
    r = TC._worker((7, {}))
    assert r == {'number': 7, 'status': 'error', 'why': [text[-600:]]}
    assert calls == [3]


def _reports():
    return [
        {'number': 12, 'status': 'error', 'why': ['A' * 200 + 'tail-é']},
        {'number': 3, 'title': 'Tëst', 'status': 'ok', 'gate2_errors': [1, 2],
         'verses': {'1': [1, 2], '2': [3]}, 'why': ['n1', 'n2'], 'x': Fraction(3, 2)},
        {'number': 8, 'title': 'T8', 'status': 'check', 'gate2_errors': [],
         'verses': {}, 'why': []},
    ]


def test_write_summary_files(tmp_path, monkeypatch):
    monkeypatch.setattr(TC, 'write_index', lambda *a, **k: None)
    out = tmp_path / 'deep' / 'er'
    TC.write_summary(_reports(), out, 'H')
    d = out / 'H'
    raw = (d / 'summary.json').read_bytes().decode('utf-8')
    assert 'Tëst' in raw
    assert 'tail-é' in raw
    assert '\n  "number": 3' in raw
    assert '\n    "number"' not in raw
    data = json.loads(raw)
    assert [x['number'] for x in data] == [3, 8, 12]
    assert data[0]['x'] == 1.5
    md = (d / 'summary.md').read_bytes().decode('utf-8').replace('\r\n', '\n')
    exp = ['| # | title | status | gate2 | lines | notes |',
           '|---|---|---|---|---|---|',
           '| 3 | Tëst | ok | 2 | 3 | n1; n2 |',
           '| 8 | T8 | check | 0 | 0 |  |',
           '| 12 | | **error** | | | ' + ('A' * 200 + 'tail-é')[-120:] + ' |']
    assert md == '\n'.join(exp) + '\n'


def test_write_summary_writes_both_files_as_exact_utf8(tmp_path, monkeypatch):
    # the platform default encoding may already be UTF-8, so record the argument itself
    monkeypatch.setattr(TC, 'write_index', lambda *a, **k: None)
    seen = {}
    real = TC.Path.write_text

    def rec(self, data, *args, **kw):
        seen[self.name] = (args, kw.get('encoding'))
        return real(self, data, *args, **kw)
    monkeypatch.setattr(TC.Path, 'write_text', rec)
    TC.write_summary(_reports(), tmp_path, 'H')
    assert seen['summary.json'] == ((), 'utf-8')
    assert seen['summary.md'] == ((), 'utf-8')


def test_write_summary_error_does_not_stop_later_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(TC, 'write_index', lambda *a, **k: None)
    rs = [{'number': 1, 'status': 'error', 'why': ['e']},
          {'number': 2, 'title': 't', 'status': 'ok', 'gate2_errors': [], 'verses': {}, 'why': []}]
    TC.write_summary(rs, tmp_path, 'H')
    assert '| 2 | t | ok |' in (tmp_path / 'H' / 'summary.md').read_text(encoding='utf-8')


def test_write_index_exact_html(tmp_path):
    why = 'W' * 100 + 'x' * 199 + '<é>'          # 303 chars: only the last 200 are shown, escaped
    reports = [
        {'number': 12, 'status': 'error', 'why': [why, 'second']},
        {'number': 3, 'title': 'T<ő>', 'status': 'ok', 'gate2_errors': [1, 2],
         'verses': {'1': [1, 2], '2': [3]}, 'why': ['n1', 'a&b']},
        {'number': 8, 'title': 'T8', 'status': 'check', 'gate2_errors': [], 'verses': {}, 'why': []},
        {'number': 9, 'title': 'T9', 'status': 'bad', 'gate2_errors': [1], 'verses': {'1': [1]}, 'why': ['z']},
        {'number': 10, 'status': 'error', 'why': ['e']},
    ]
    (tmp_path / 'H').mkdir()
    TC.write_index(reports, tmp_path, 'H')
    got = (tmp_path / 'H' / 'index.html').read_bytes().decode('utf-8')
    shown = why[-200:].replace('<', '&lt;').replace('>', '&gt;')
    expected = (
        '<!doctype html><meta charset="utf-8"><title>tap check</title>'
        '<style>body{font:14px sans-serif;margin:16px}td,th{border-bottom:1px solid #ccc;'
        'padding:4px 8px;vertical-align:top}</style>'
        '<h2>Tap check (H): 5 songs</h2>'
        '<p>ok: 1, check: 1, bad/error: 3 - hand-tapped note onsets put onto '
        "the score's own notes. Gate 2 flags the accuracy of the jw.org marker.</p>"
        '<table><tr><th>#</th><th>title</th><th>status</th><th>gates</th>'
        '<th>lines</th><th>notes</th></tr>'
        '<tr><td><a href="003/index.html">3</a></td><td>T&lt;ő&gt;</td>'
        '<td style="color:#2e7d32;font-weight:bold">ok</td><td>g2 2</td><td>3</td><td>n1; a&amp;b</td></tr>'
        '<tr><td><a href="008/index.html">8</a></td><td>T8</td>'
        '<td style="color:#ef6c00;font-weight:bold">check</td><td>g2 0</td><td>0</td><td></td></tr>'
        '<tr><td><a href="009/index.html">9</a></td><td>T9</td>'
        '<td style="color:#c62828;font-weight:bold">bad</td><td>g2 1</td><td>1</td><td>z</td></tr>'
        '<tr><td>10</td><td colspan="5" style="color:#c62828">error: e</td></tr>'
        f'<tr><td>12</td><td colspan="5" style="color:#c62828">error: {shown}</td></tr>'
        '</table>')
    assert got == expected


def test_write_summary_writes_the_index_through_the_real_write_index(tmp_path):
    rs = [{'number': 2, 'title': 't', 'status': 'ok', 'gate2_errors': [], 'verses': {'1': [1]}, 'why': ['a', 'b']},
          {'number': 1, 'status': 'error', 'why': ['boom']}]
    TC.write_summary(rs, tmp_path, 'E')
    html = (tmp_path / 'E' / 'index.html').read_text(encoding='utf-8')
    assert '<h2>Tap check (E): 2 songs</h2>' in html
    assert 'ok: 1, check: 0, bad/error: 1' in html
    assert html.index('error: boom') < html.index('href="002/index.html"')
    assert '<td>a; b</td></tr></table>' in html
