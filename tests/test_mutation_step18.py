"""Mutation-killing tests: textmatch._redo_span's return value, the song-argument errors of three command lines,
the job process's session flag per platform and curves._half_tie's handled cases."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import beat_tightness as BT  # noqa: E402
import sjj_extract as X  # noqa: E402
from sjjgui import jobs  # noqa: E402
from sjjpdf import curves  # noqa: E402
from sjjrs import textmatch  # noqa: E402


# ------------------------------------------------------------------ textmatch._redo_span
def test_redo_span_returns_the_index_after_the_run():
    texts = [['a'], ['b'], ['c'], ['d']]
    segs = [{'text': t[0]} for t in texts]
    # a run reaching the end: 1 and 2 are out of order, nothing consistent after them
    out = [(0, 0), None, None]
    assert textmatch._redo_span([], segs[:3], out, {0}, texts[:3], 1) == 3
    # a run in the middle stops before the next consistent segment
    out = [(0, 0), None, None, (5, 5)]
    assert textmatch._redo_span([], segs, out, {0, 3}, texts, 1) == 3
    # a run at the very start
    assert textmatch._redo_span([], segs, [None, (1, 1)], {1}, texts[:2], 0) == 1


# ------------------------------------------------------------------ bad song arguments
BAD = '"x" is not a song number or a range'


def test_sjj_extract_names_the_bad_song_argument(monkeypatch, capsys):
    monkeypatch.setattr(X, 'extract', lambda *a: pytest.fail('must not run'))
    monkeypatch.setattr('sys.argv', ['sjj_extract', 'book.pdf', '--songs', 'x'])
    with pytest.raises(SystemExit):
        X.main()
    assert BAD in capsys.readouterr().err


def test_beat_tightness_names_the_bad_song_argument(capsys):
    with pytest.raises(SystemExit):
        BT.main(['--songs', 'x'])
    assert BAD in capsys.readouterr().err


# ------------------------------------------------------------------ JobRunner._run_one
class _Proc:
    stdout = ['line\n']

    @staticmethod
    def wait():
        return 0


@pytest.mark.parametrize('name, extra', [('nt', {}), ('posix', {'start_new_session': True})])
def test_run_one_starts_its_own_session_only_off_windows(monkeypatch, name, extra):
    popens = []
    monkeypatch.setattr(jobs, 'os', SimpleNamespace(name=name))
    monkeypatch.setattr(jobs.subprocess, 'Popen', lambda argv, **kw: popens.append(kw) or _Proc())
    runner = jobs.JobRunner.__new__(jobs.JobRunner)
    logged = []
    runner.log = logged.append
    assert runner._run_one(['s.py'], {}) == 0
    assert logged == ['line\n']
    assert {k: popens[0][k] for k in popens[0] if k == 'start_new_session'} == extra


# ------------------------------------------------------------------ curves._half_tie
def _head(y):
    return SimpleNamespace(y=y, tie_start=False, tie_stop=False)


def test_half_tie_from_the_line_start():
    hb = _head(10)
    c = SimpleNamespace(xa=50, ya=10, xb=80, yb=10)
    assert curves._half_tie([], [(hb, 'e')], c, SimpleNamespace(x1=500), 49, []) is True
    assert hb.tie_stop


def test_half_tie_into_a_volta_from_a_barline():
    hb = _head(10)
    c = SimpleNamespace(xa=200, ya=10, xb=230, yb=10)
    st = SimpleNamespace(x1=500)
    assert curves._half_tie([], [(hb, 'e')], c, st, 49, [SimpleNamespace(x0=100)]) is False
    assert not hb.tie_stop
    assert curves._half_tie([], [(hb, 'e')], c, st, 49, [SimpleNamespace(x0=203)]) is True
    assert hb.tie_stop
