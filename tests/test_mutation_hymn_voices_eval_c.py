"""Mutation step 24: objective, summary, _score_job and _run of tools/hymn_voices_eval.py."""
from collections import Counter

import hymn_voices_eval as HV
from test_hymn_voices_eval import _three


def test_objective_subtracts_the_role_distance():
    c = Counter({('alto', 'pc'): 6, ('tenor', 'pc'): 2, ('alto', 'exact'): 2, ('alto', 'printed'): 5,
                 ('tenor', 'printed'): 5})
    printed = Counter({('alto', 'down', 'bass'): 1})
    mine = Counter({('alto', 'down', 'root'): 1})
    assert HV.objective(c, printed, mine) == 0.5                # (80 + 20) / 100 - (1 + 0) / 2


def _counter():
    return Counter({('alto', 'printed'): 4, ('tenor', 'printed'): 4, ('alto', 'line'): 5, ('tenor', 'line'): 3,
                    ('alto', 'shared'): 2, ('tenor', 'shared'): 2, ('alto', 'exact'): 1, ('tenor', 'exact'): 1,
                    ('alto', 'pc'): 3, ('tenor', 'pc'): 3, ('alto', 'near'): 4, ('tenor', 'near'): 4,
                    'crossings': 7, 'parallels': 3, 'onsets': 1, 'printed_parallels': 5, 'printed_onsets': 4})


def test_summary_exact_text():
    c = _counter()
    assert HV.summary(c) == ('exact 25.0  pc 75.0  +-2 100.0  recall 50.0  precision 50.0  crossings 7  '
                             'par/100 300.00 (printed 125.00)')
    printed = Counter({('alto', 'down', 'bass'): 1, ('tenor', 'down', 'root'): 1})
    mine = Counter({('alto', 'down', 'root'): 1, ('tenor', 'down', 'root'): 1})
    # the voices are taken one by one from printed and mine
    assert HV.summary(c, printed, mine).endswith('(printed 125.00)  role dist a 100.0 t  0.0')
    only_tenor = Counter({('tenor', 'down', 'root'): 1})
    assert HV.summary(c, only_tenor, only_tenor).endswith('role dist a  0.0 t  0.0')
    assert HV.summary(c, printed, only_tenor).endswith('role dist a 100.0 t  0.0')
    other = Counter({('alto', 'down', 'root'): 1, ('tenor', 'down', 'fifth'): 1})
    assert HV.summary(c, printed, other).endswith('role dist a 100.0 t 100.0')


def test_score_job_picks_the_bass_and_the_costs():
    data = _three()
    for d in data:
        d['hymn'] = [(s, e, m + 7) for s, e, m in d['bass']]
    loo = HV.loo_tables(data)
    costs = HV.HVO.Costs()
    for bass, key in (('hymn', 'hymn'), ('printed', 'bass')):
        for cs in (costs, None):
            out = HV._score_job((data, loo, cs, bass))
            for (c, roles), d, tb in zip(out, data, loo):
                gen = HV.generate(d, d[key], cs, tb)
                assert c == HV.compare(gen, d, d[key])
                assert roles == HV.role_counts({**d, **gen})
    a = HV._score_job((data, loo, costs, 'hymn'))
    assert a != HV._score_job((data, loo, costs, 'printed'))
    assert a != HV._score_job((data, loo, None, 'hymn'))


def test_run_uses_the_job_count(monkeypatch):
    seen = {}

    class Pool:
        def __init__(self, jobs):
            seen['jobs'] = jobs

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, f, items):
            items = list(items)
            seen['tasks'] = len(items)
            return [f(x) for x in items]

    monkeypatch.setattr(HV, 'ProcessPoolExecutor', Pool)
    data = _three()
    loo = HV.loo_tables(data)
    for d in data:
        d['hymn'] = d['bass']
    rows = HV._run(data, loo, [(None, 'printed')], 1)
    assert seen == {'jobs': 1, 'tasks': 1}
    assert len(rows) == 1
    assert len(rows[0]) == 3
