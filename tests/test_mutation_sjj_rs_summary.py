"""Mutation-killing tests for sjj_rs._worker, structure_text, onset_text and write_summary."""
import json
from fractions import Fraction

import sjj_rs


def test_worker_error_report_has_last_600_chars_of_a_3_frame_traceback(monkeypatch, tmp_path):
    text = ''.join(chr(65 + i % 26) for i in range(700))
    calls = []

    class FakeTraceback:
        @staticmethod
        def format_exc(limit=None):
            calls.append(limit)
            return text

    def fake(n, **kw):
        raise ValueError('boom')
    monkeypatch.setattr(sjj_rs, 'process_song', fake)
    monkeypatch.setattr(sjj_rs, 'traceback', FakeTraceback)
    assert sjj_rs._worker((7, {'out_root': str(tmp_path), 'lang': 'H'})) == {'number': 7, 'status': 'error', 'why': [text[-600:]]}
    assert calls == [3]


def test_structure_text_joins_kind_initial_and_verse_number():
    r = {'structure': [('verse', 1, 0.0, 8.0), ('interlude', 0, 0.0, 8.0), ('verse', 12, 0.0, 8.0)]}
    assert sjj_rs.structure_text(r) == 'v1 + i + v12'


def test_onset_text_shift_is_in_milliseconds():
    nh = {'lead': {'hit_pct': 50, 'random_pct': 20, 'shift_s': 1.0}}
    assert sjj_rs.onset_text({'note_onsets': nh}) == '50/20% (shift +1000 ms)'


def _reports():
    ok = {'x': Fraction(3, 2), 'number': 3,'title': 'Tëst', 'status': 'ok', 'why': ['n1', 'n2'],
          'structure': [('verse', 1, 0.0, 8.0), ('interlude', 0, 0.0, 8.0)],
          'capo': {'rhythm': 0, 'rhythm_simple': 2}, 'dropped': {'bass_expr': 'bass', 'lead_fills': 'lead'},
          'timing': {'tap_fixes': {'corrected': 1, 'removed': 2, 'ritardando?': 3}, 'bpm_median': 95,
                     'note_onsets': {k: {'hit_pct': 50, 'random_pct': 20, 'shift_s': 0.0} for k in ('lead', 'bass')}}}
    err = {'number': 12, 'status': 'error', 'why': ['A' * 200 + 'tail-é']}
    return [err, ok]


def test_write_summary_exact_files(tmp_path, monkeypatch):
    monkeypatch.setattr(sjj_rs, 'write_index', lambda *a, **k: None)
    monkeypatch.setattr(sjj_rs, 'write_results', lambda *a, **k: None)
    seen = {}
    real = sjj_rs.Path.write_text

    def rec(self, data, *args, **kw):
        seen[self.name] = (args, kw.get('encoding'))
        return real(self, data, *args, **kw)
    monkeypatch.setattr(sjj_rs.Path, 'write_text', rec)
    sjj_rs.write_summary(_reports(), tmp_path, 'H')
    assert seen['summary.json'] == ((), 'utf-8')
    assert seen['summary.md'] == ((), 'utf-8')
    d = tmp_path / 'H'
    raw = (d / 'summary.json').read_bytes().decode('utf-8')
    assert 'Tëst' in raw
    assert 'tail-é' in raw
    assert '\n  "number": 3' in raw
    assert '\n    "number"' not in raw
    assert [x['number'] for x in json.loads(raw)] == [3, 12]
    md = (d / 'summary.md').read_bytes().decode('utf-8').replace('\r\n', '\n')
    exp = ['| # | title | status | structure | taps fixed | note onsets lead/bass/chance | bpm | capo rhythm / simple | '
           'dropped (equivalent -> kept) | notes |',
           '|---|---|---|---|---|---|---|---|---|---|',
           '| 3 | Tëst | ok | v1 + i | 1c 2r 3rit | 50/50/20% | 95 | 0 / 2 | bass_expr -> bass, lead_fills -> lead | n1; n2 |',
           '| 12 | | **error** | | | | | | | ' + ('A' * 200 + 'tail-é')[-120:] + ' |']
    assert md == '\n'.join(exp) + '\n'
