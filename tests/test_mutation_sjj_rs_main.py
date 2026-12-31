"""Mutation-testing steps 72-74: details of sjj_rs.main (help texts, defaults, pool, summary, output lines)."""
import json
import re

import pytest

import sjj_rs
from sjjrs import config
from test_sjj_rs import report, reports, run_main, stub_process


def test_main_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '400')
    with pytest.raises(SystemExit):
        run_main(monkeypatch, '--help')
    raw = capsys.readouterr().out
    out = ' '.join(raw.split())
    assert 'XX' not in raw                                                 # no decorated help text
    assert sjj_rs.__doc__.strip() in raw                                   # description kept verbatim (raw formatter)
    for text in ('song numbers or ranges, e.g. 136 1-20',
                 'all songs 1-164 (152-164 are lead sheets)',
                 'edition of the score and the lyrics (H or E)',
                 'downloads root (recordings, tap files, jwpub)',
                 'generated-files root the MusicXML lives under (default <data>/V<version>, see sjjrs.config.gen_dir)',
                 'default <gen>/rs',
                 'folder of the tap files sjjm_<lang>_<NNN>_marks.txt (default <data>/mp3)',
                 'skip the Rocksmith OGG',
                 'skip the check MP3 files',
                 'only rebuild summary.md / summary.json / index.html from the existing reports'):
        assert text in out


def test_main_error_text(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        run_main(monkeypatch)
    assert 'give song numbers or --all\n' in capsys.readouterr().err


def test_main_default_paths_and_job_count(tmp_path, monkeypatch):
    seen = stub_process(monkeypatch, tmp_path)
    monkeypatch.setattr(config, 'default_jobs', lambda: 1)
    run_main(monkeypatch, '1', '--data', str(tmp_path / 'd'), '--out', str(tmp_path))
    kw = seen[0][1]
    gen = str(tmp_path / 'd' / f'V{config.version()}')
    assert kw['gen'] == gen
    assert kw['data'] == str(tmp_path / 'd')
    assert kw['out_root'] == str(tmp_path)
    assert kw['audio'] is True
    assert kw['check_audio'] is True
    assert kw['marks_root'] is None
    assert kw['lang'] == 'H'
    seen.clear()
    run_main(monkeypatch, '2', '--gen', str(tmp_path / 'g'), '--lang', 'E')
    kw = seen[0][1]
    assert kw['gen'] == str(tmp_path / 'g')
    assert kw['out_root'] == str(tmp_path / 'g' / 'rs')
    assert kw['lang'] == 'E'
    assert kw['data'] == 'data'


def test_main_all_runs_songs_1_to_164(tmp_path, monkeypatch):
    seen = stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '--all', '--out', str(tmp_path), '--jobs', '1')
    assert [n for n, _ in seen] == list(range(1, 165))


class FakeExecutor:
    created = []

    def __init__(self, workers):
        self.workers = workers
        FakeExecutor.created.append(workers)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def map(self, fn, items):
        return map(fn, items)


def test_main_pool_only_for_more_than_one_job_and_prints_flushed(tmp_path, monkeypatch):
    stub_process(monkeypatch, tmp_path)
    monkeypatch.setattr(sjj_rs, 'ProcessPoolExecutor', FakeExecutor)
    monkeypatch.setattr(FakeExecutor, 'created', [])
    monkeypatch.setattr(sjj_rs.AU, 'warm_numba', lambda: FakeExecutor.created.append('warm'))
    calls = []
    monkeypatch.setattr(sjj_rs, 'print', lambda *a, **k: calls.append((a, k)), raising=False)
    run_main(monkeypatch, '1', '2', '--out', str(tmp_path), '--jobs', '1')
    assert FakeExecutor.created == []
    assert [k for _, k in calls[:2]] == [{'flush': True}] * 2
    assert calls[0][0] == (sjj_rs._line(report(number=1, title='Dal 1')),)
    calls.clear()
    run_main(monkeypatch, '1', '2', '--out', str(tmp_path), '--jobs', '2')
    assert FakeExecutor.created == ['warm', 2]
    assert [k for _, k in calls[:2]] == [{'flush': True}] * 2
    assert calls[1][0] == (sjj_rs._line(report(number=2, title='Dal 2', status='check')),)
    monkeypatch.setattr(FakeExecutor, 'created', [])
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '3')
    assert FakeExecutor.created == ['warm', 3]


def test_main_summary_ignores_old_reports_and_foreign_files(tmp_path, monkeypatch, capsys):
    for n, rep in ((1, reports()[0]), (2, {'number': 2, 'status': 'ok', 'why': []})):
        folder = tmp_path / 'H' / f'{n:03d}'
        folder.mkdir(parents=True)
        (folder / f'{n:03d}_report.json').write_text(json.dumps(rep), encoding='utf-8')
    (tmp_path / 'H' / '001' / 'other.txt').write_text('{}', encoding='utf-8')
    (tmp_path / 'H' / '001' / '001_report.json.bak').write_text('{}', encoding='utf-8')
    encodings = []
    orig = type(tmp_path).read_text

    def spy(self, *a, **k):
        if self.is_relative_to(tmp_path):              # not /proc/meminfo, which default_jobs reads on Linux
            encodings.append(k.get('encoding'))
        return orig(self, *a, **k)
    monkeypatch.setattr(type(tmp_path), 'read_text', spy)
    run_main(monkeypatch, '--summary', '--out', str(tmp_path))
    assert 'summary of 1 songs written' in capsys.readouterr().out
    assert encodings
    assert all(e and e.lower() == 'utf-8' for e in encodings)
    summary = json.loads((tmp_path / 'H' / 'summary.json').read_text(encoding='utf-8'))
    assert [r['number'] for r in summary] == [1]


def test_main_summary_lists_errors_once_and_reports_the_outcome(tmp_path, monkeypatch, capsys):
    def fake(n, **kw):
        if n in (3, 5):
            return {'number': n, 'status': 'error' if n == 5 else 'no-taps', 'why': [f'why {n}']}
        if n == 4:                                      # fails now, but an up-to-date report is on disk
            folder = tmp_path / 'H' / '004'
            folder.mkdir(parents=True)
            (folder / '004_report.json').write_text(json.dumps(report(number=4)), encoding='utf-8')
            return {'number': 4, 'status': 'error', 'why': ['failed again']}
        old = tmp_path / 'H' / '006'                    # an old-pipeline report on disk is ignored
        old.mkdir(parents=True, exist_ok=True)
        (old / '006_report.json').write_text(json.dumps({'number': 6, 'status': 'ok', 'why': []}), encoding='utf-8')
        r = report(number=n, status='check' if n == 2 else 'ok')
        (old.parent / f'{n:03d}').mkdir(exist_ok=True)
        (old.parent / f'{n:03d}' / f'{n:03d}_report.json').write_text(json.dumps(r), encoding='utf-8')
        return r
    monkeypatch.setattr(sjj_rs, 'process_song', fake)
    encodings = []
    orig = type(tmp_path).read_text

    def spy(self, *a, **k):
        if self.is_relative_to(tmp_path):              # not /proc/meminfo, which default_jobs reads on Linux
            encodings.append(k.get('encoding'))
        return orig(self, *a, **k)
    monkeypatch.setattr(type(tmp_path), 'read_text', spy)
    run_main(monkeypatch, '1-5', '--out', str(tmp_path), '--jobs', '1')
    out = capsys.readouterr().out
    assert encodings
    assert all(e and e.lower() == 'utf-8' for e in encodings)
    summary = json.loads((tmp_path / 'H' / 'summary.json').read_text(encoding='utf-8'))
    assert [r['number'] for r in summary] == [1, 2, 3, 4, 5]
    assert 'check: [2]; error: [4, 5]; without taps (skipped): [3]' in out
    m = re.search(r'\n(\d+) songs in (\d+) s;', out)
    assert m
    assert m.group(1) == '2'
    assert int(m.group(2)) < 1000
