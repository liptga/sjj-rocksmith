"""Mutation-killing tests for tap_check.main (argument parser, song selection, job dispatch, summary line)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import tap_check as TC
from sjjrs import config


def _rep(n, status='ok'):
    return {'number': n, 'title': f'T{n}', 'status': status, 'why': ['w'], 'gate2_errors': [], 'verses': {}}


class Env:
    def __init__(self, monkeypatch, statuses=None):
        self.kws, self.prints, self.pool, self.summary = [], [], [], []
        self.statuses = statuses or {}
        env = self

        def worker(arg):
            n, kw = arg
            env.kws.append(kw)
            return _rep(n, env.statuses.get(n, 'ok'))

        class Pool:
            def __init__(self, workers):
                env.pool.append(('init', workers))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def map(self, fn, items):
                items = list(items)
                env.pool.append(('map', fn is worker, items))
                return [fn(i) for i in items]

        self.worker = worker
        monkeypatch.setattr(TC, '_worker', worker)
        monkeypatch.setattr(TC, 'ProcessPoolExecutor', Pool)
        monkeypatch.setattr(TC.AUD, 'warm_numba', lambda: env.pool.append(('warm',)))
        monkeypatch.setattr(TC, 'write_summary', lambda *a: env.summary.append(a))
        monkeypatch.setattr(TC, 'print', lambda *a, **k: env.prints.append((a, k)), raising=False)
        ticks = iter([100.0, 107.0])
        monkeypatch.setattr(TC, 'time', SimpleNamespace(time=lambda: next(ticks)))

    def run(self, monkeypatch, *args):
        monkeypatch.setattr(sys, 'argv', ['tap_check.py', *args])
        TC.main()


def test_help_texts_and_description(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '10000')
    monkeypatch.setattr(sys, 'argv', ['tap_check.py', '--help'])
    with pytest.raises(SystemExit):
        TC.main()
    out = capsys.readouterr().out
    assert TC.__doc__.strip() in out
    for text in ('song numbers or ranges, e.g. 73; with --with-marks, restricts it to these songs instead of '
                 'every tapped one',
                 'all songs 1-164 (only those with a _marks.txt work)',
                 'every song that has a _marks.txt in --marks-root (a missing paragraph-notes file is generated '
                 'with jwpub_paragraph_notes.py first)',
                 'downloads root (recordings, tap files, jwpub)',
                 'generated-files root the MusicXML/rs outputs live under (default <data>/V<version>, see '
                 'sjjrs.config.gen_dir)',
                 'default <gen>/tap_check',
                 'folder of the tap files (default <data>/mp3)'):
        assert text in out
    assert 'XX' not in out                  # a mutated help text keeps the original as a substring, plus markers


def test_defaults_are_passed_on_to_the_workers(monkeypatch):
    env = Env(monkeypatch)
    env.run(monkeypatch, '--all', '--jobs', '1')
    gen = str(Path('data') / f'V{config.version()}')
    assert env.kws[0] == dict(data='data', lang='H', out_root=str(Path(gen) / 'tap_check'), marks_root=None,
                              gen=gen, force=False)
    assert len(env.kws) == 164
    assert env.summary[0][1:] == (str(Path(gen) / 'tap_check'), 'H')


def test_explicit_options_are_passed_on(monkeypatch):
    env = Env(monkeypatch)
    env.run(monkeypatch, '4', '--data', 'dd', '--gen', 'gg', '--lang', 'E', '--out', 'oo', '--marks-root', 'mm',
            '--jobs', '1')
    assert env.kws == [dict(data='dd', lang='E', out_root='oo', marks_root='mm', gen='gg', force=False)]
    assert env.prints == [((TC._line(_rep(4)),), {'flush': True})]
    assert env.summary == []                                       # a single song writes no summary


def test_all_means_songs_1_to_164(monkeypatch):
    env = Env(monkeypatch)
    env.run(monkeypatch, '--all', '3', '--jobs', '1')
    got = [a[0][0] for a in env.prints if a[1] == {'flush': True}]
    assert got[0] == TC._line(_rep(1))
    assert got[-1] == TC._line(_rep(164))
    assert len(got) == 164


def test_with_marks_defaults_to_data_mp3(monkeypatch, tmp_path):
    (tmp_path / 'mp3').mkdir()
    for n in (3, 12):
        (tmp_path / 'mp3' / f'sjjm_H_{n:03d}_marks.txt').write_text('', encoding='utf-8')
    env = Env(monkeypatch)
    env.run(monkeypatch, '--with-marks', '--data', str(tmp_path), '--jobs', '1')
    assert [a[0][0] for a in env.prints[:2]] == [TC._line(_rep(3)), TC._line(_rep(12))]


def test_no_songs_gives_the_usage_message(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['tap_check.py'])
    with pytest.raises(SystemExit):
        TC.main()
    err = capsys.readouterr().err
    assert 'give song numbers, ranges (e.g. 1-20), --all or --with-marks' in err
    assert 'XX' not in err


@pytest.mark.parametrize('args, pooled', [(['1', '2', '--jobs', '2'], True), (['1', '2', '--jobs', '3'], True),
                                          (['1', '2', '--jobs', '1'], False), (['1', '--jobs', '2'], False),
                                          (['1', '2'], True)])
def test_pool_only_for_several_jobs_and_several_songs(monkeypatch, args, pooled):
    monkeypatch.setattr(config, 'default_jobs', lambda: 3)
    env = Env(monkeypatch)
    env.run(monkeypatch, *args)
    if pooled:
        jobs = int(args[args.index('--jobs') + 1]) if '--jobs' in args else 3
        assert env.pool == [('warm',), ('init', jobs), ('map', True, [(1, env.kws[0]), (2, env.kws[0])])]
    else:
        assert env.pool == []
    n = len(env.kws)
    assert [a[1] for a in env.prints[:n]] == [{'flush': True}] * n
    assert [a[0] for a in env.prints[:n]] == [(TC._line(_rep(i)),) for i in range(1, n + 1)]


@pytest.mark.parametrize('jobs', ['1', '2'])
def test_summary_and_final_line(monkeypatch, jobs):
    env = Env(monkeypatch, {1: 'bad', 2: 'check', 3: 'error', 4: 'ok', 5: 'check'})
    env.run(monkeypatch, '1-5', '--jobs', jobs, '--out', 'oo')
    assert env.summary == [([_rep(1, 'bad'), _rep(2, 'check'), _rep(3, 'error'), _rep(4), _rep(5, 'check')],
                            'oo', 'H')]
    assert env.prints[-1] == (('\n5 songs in 7 s; check: [2, 5]; bad/error: [1, 3]',), {})
