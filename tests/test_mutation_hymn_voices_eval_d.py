"""Mutation step 25: tune and score_report of tools/hymn_voices_eval.py."""
import random
from collections import Counter

import pytest

import hymn_voices_eval as HV
from test_hymn_voices_eval import _Pool, _three


def _rows(seed, n_grid=3, n_songs=3):
    rnd = random.Random(seed)
    return [[(Counter({'x': rnd.randint(0, 9)}), Counter({'r': rnd.randint(0, 9)})) for _ in range(n_songs)]
            for _ in range(n_grid)]


def _expected(rows, objective, printed):
    """tune() written out the long way: (loo (c, r), index of the grid optimum); ties go to the first."""
    allp = sum(printed, Counter())
    tot = [(sum((r[0] for r in g), Counter()), sum((r[1] for r in g), Counter())) for g in rows]
    best = max(range(len(rows)), key=lambda g: (objective(tot[g][0], allp, tot[g][1]), -g))
    out_c, out_r = Counter(), Counter()
    for i in range(len(printed)):
        k = max(range(len(rows)), key=lambda g: (objective(tot[g][0] - rows[g][i][0], allp - printed[i],
                                                             tot[g][1] - rows[g][i][1]), -g))
        out_c += rows[k][i][0]
        out_r += rows[k][i][1]
    return (out_c, out_r), best


def _fake_objective(c, printed, mine):
    return -(c['x'] - 2 * printed['p']) ** 2 - (mine['r'] - printed['p']) ** 2



def _run_tune(monkeypatch, rows):
    seen = {}
    data = [{'n': 1}, {'n': 2}, {'n': 3}]

    def fake_run(d, loo, settings, jobs):
        seen['settings'], seen['jobs'] = settings, jobs
        return rows

    monkeypatch.setattr(HV, '_run', fake_run)
    monkeypatch.setattr(HV, 'role_counts', lambda d: Counter({'p': d['n']}))
    monkeypatch.setattr(HV, 'objective', _fake_objective)
    monkeypatch.setattr(HV, 'GRID', {'interval': (0.5, 1.0, 2.0), 'range': (0.5,), 'parallel': (4.0,),
                                     'passing': (2.0,)})
    return HV.tune(data, [None] * 3, 5), seen, [Counter({'p': 1}), Counter({'p': 2}), Counter({'p': 3})]


@pytest.mark.parametrize('seed', range(6))
def test_tune_leave_one_out_choice_and_optimum(monkeypatch, seed):
    rows = _rows(seed)
    ((c, r), best), seen, printed = _run_tune(monkeypatch, rows)
    (ec, er), eb = _expected(rows, _fake_objective, printed)
    assert seen['jobs'] == 5
    assert [b for _, b in seen['settings']] == ['hymn'] * 3
    assert [x.interval for x, _ in seen['settings']] == [0.5, 1.0, 2.0]
    assert dict(c) == dict(ec)
    assert dict(r) == dict(er)
    assert best.interval == (0.5, 1.0, 2.0)[eb]


def test_score_report_default_has_no_grid_and_shows_roles(monkeypatch):
    monkeypatch.setattr(HV, 'ProcessPoolExecutor', _Pool)
    monkeypatch.setattr(HV, 'GRID', {'interval': (0.5, 1.0), 'range': (0.5,), 'parallel': (4.0,), 'passing': (2.0,)})
    data = _three()
    out = HV.score_report(data, 1)
    lines = out.split('\n')
    assert len(lines) == 7
    assert 'grid' not in out
    assert lines[0].startswith('INNER VOICES (3 songs, ')
    assert lines[0].endswith(' printed inner-voice onsets; leave-one-out tables)')
    n = sum(len(d['alto']) + len(d['tenor']) for d in data)
    assert f'3 songs, {n} printed' in lines[0]
    assert all('role dist' in ln for ln in lines[1:])
    full = HV.score_report(data, 1, grid=True).split('\n')
    assert len(full) == 9
    assert full[:7] == lines
    assert full[7].startswith('  grid (loo)     hymn    bass  exact')
    assert 'role dist' in full[7]
    assert full[8].startswith('  grid optimum {')
