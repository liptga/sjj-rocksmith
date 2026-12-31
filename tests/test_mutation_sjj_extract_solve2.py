"""Mutation-step 209 (second round): pins the exact results of the rhythm solver of tools/sjj_extract.py
(column_solve, solve_staff, assign_voices, sanitize_voices, _solve_measure) on hand-made event sets.

The CASES_* tables are small hand-made event sets (x positions, staff, stem direction, note value, ...) together with
the exact result of the current solver (cost, onsets, lengths, voices). They were picked so that every arithmetic
or comparison change of the solver changes at least one of them; the explicit tests below pin the boundaries one by
one. Nothing here reads real score material."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X
import sjjpdf.rhythm


_COLUMN_SOLVE = X.column_solve


def mk_ev(d):
    e = X.Event(d.get('staff', 0), d['x'], base=Fr(d.get('base', 1)), width=d.get('width', 5.0), dots=d.get('dots', 0))
    if d.get('rest_y') is not None:
        e.rest = 'R'
        e.rest_y = d['rest_y']
    elif d.get('dia') is not None:
        e.heads = [SimpleNamespace(dia=d['dia'], ev=e, y=0.0, kind='q')]
    e.up = d.get('up')
    e.whole_measure = d.get('wm', False)
    return e


def call_col(s):
    evs = [mk_ev(d) for d in s['evs']]
    r = X.column_solve(evs, Fr(s['ts']), s['edge'])
    if r is None:
        return None
    c, on, L = r
    return (c, [str(on[e]) for e in evs if e in on], str(L))


def call_staff(s):
    evs = [mk_ev(d) for d in s['evs']]
    ext = None if s['ext'] is None else [(a, Fr(b), c) for a, b, c in s['ext']]
    r = X.solve_staff(evs, s['hw'], ext)
    return [(c, lab, sorted((evs.index(e), v, str(t)) for e, (v, t) in a.items()), None if L is None else str(L))
            for c, lab, a, L in r]


def call_assign(s):
    evs = []
    for d in s['evs']:
        e = mk_ev(d)
        e.onset = Fr(d['on'])
        evs.append(e)
    r = X.assign_voices(evs)
    return [r.get(e) for e in evs]


def call_sanit(s):
    evs = []
    for d in s['evs']:
        e = mk_ev(d)
        e.onset = Fr(d['on'])
        e.voice = d['voice']
        evs.append(e)
    m = SimpleNamespace(events=list(evs))
    X.sanitize_voices(m)
    return [(None if e.onset is None else str(e.onset), e.voice, e in m.events, len(e.heads)) for e in evs]


def call_meas(s, monkeypatch):
    evs = [mk_ev(d) for d in s['evs']]
    m = SimpleNamespace(events=list(evs), edge=s['edge'], length=None, ok=None)
    log = []
    monkeypatch.setattr(sjjpdf.rhythm, 'column_solve', (lambda *a: None) if s['nocol'] else _COLUMN_SOLVE)
    lab = X._solve_measure(m, Fr(s['ts']), s['hw'], log, 'T')
    return (lab, str(m.length), m.ok, log,
            [(None if e.onset is None else str(e.onset), e.voice, str(e.base)) for e in evs])


CASES_COL = [
    ({'evs': [{'x': 100, 'staff': 1, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 120, 'staff': 0, 'up': False, 'base': '4', 'dots': 0, 'dia': 9}, {'x': 143, 'staff': 0, 'up': True, 'base': '4', 'dots': 0, 'dia': 9}, {'x': 160, 'staff': 0, 'up': True, 'base': '1', 'dots': 0, 'dia': 5}, {'x': 183, 'staff': 0, 'up': True, 'base': '3/2', 'dots': 0, 'dia': 9}, {'x': 200, 'staff': 1, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 220, 'staff': 1, 'up': False, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 240, 'staff': 0, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 6}, {'x': 263, 'staff': 0, 'up': True, 'base': '3/2', 'dots': 0, 'dia': 5}], 'ts': 8, 'edge': False},
     (7.0, ['0', '1/2', '1', '3/2', '9/2', '5', '11/2', '6', '13/2'], '8')),
    ({'evs': [{'x': 112.5, 'staff': 0, 'up': None, 'base': '1/2', 'dots': 0, 'dia': 9}, {'x': 101, 'staff': 0, 'up': False, 'base': '1', 'dots': 1, 'dia': 7}, {'x': 100, 'staff': 0, 'up': True, 'base': '1/2', 'dots': 1, 'dia': 6}, {'x': 112.5, 'staff': 0, 'up': True, 'base': '2', 'dots': 0, 'dia': 6}, {'x': 108, 'staff': 0, 'up': False, 'base': '1/4', 'dots': 0, 'dia': 7}], 'ts': 4, 'edge': True},
     (6.0, ['1', '0', '0', '1', '3/4'], '3')),
    ({'evs': [{'x': 108, 'staff': 0, 'up': None, 'base': '1', 'dots': 0, 'dia': 7}, {'x': 100, 'staff': 0, 'up': True, 'base': '1/4', 'dots': 1, 'dia': 7}], 'ts': 1, 'edge': False},
     (3.2, ['0', '0'], '1')),
    ({'evs': [{'x': 112.5, 'staff': 0, 'up': False, 'base': '2', 'dots': 1, 'dia': 6}, {'x': 100, 'staff': 0, 'up': True, 'base': '1', 'dots': 1, 'dia': 9}], 'ts': 4, 'edge': True},
     (4.5, ['1', '0'], '4')),
    ({'evs': [{'x': 108, 'staff': 1, 'up': False, 'base': '1', 'dots': 1, 'dia': 9}, {'x': 101, 'staff': 1, 'up': True, 'base': '1/2', 'dots': 1, 'dia': 9}], 'ts': 2, 'edge': False},
     (6.0, ['1/2', '0'], '2')),
    ({'evs': [{'x': 108, 'staff': 0, 'up': True, 'base': '1', 'dots': 0, 'dia': 6}, {'x': 104, 'staff': 1, 'up': False, 'base': '1/2', 'dots': 1, 'dia': 7}, {'x': 100, 'staff': 0, 'up': False, 'base': '1', 'dots': 1, 'dia': 6}], 'ts': 3, 'edge': True},
     (3.1, ['3/2', '3/2', '0'], '5/2')),
]

CASES_BIG = [
    ({'evs': [{'x': 100, 'staff': 1, 'up': False, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 120, 'staff': 0, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 143, 'staff': 1, 'up': True, 'base': '3/2', 'dots': 0, 'dia': 9}, {'x': 160, 'staff': 1, 'up': True, 'base': '4', 'dots': 0, 'dia': 9}, {'x': 183, 'staff': 0, 'up': False, 'base': '4', 'dots': 0, 'dia': 9}, {'x': 200, 'staff': 0, 'up': True, 'base': '4', 'dots': 0, 'dia': 5}, {'x': 223, 'staff': 1, 'up': True, 'base': '2', 'dots': 0, 'dia': 9}, {'x': 240, 'staff': 0, 'up': False, 'base': '3/2', 'dots': 0, 'dia': 5}, {'x': 260, 'staff': 0, 'up': False, 'base': '3/2', 'dots': 0, 'dia': 9}], 'ts': 8, 'edge': True},
     (12.0, ['0', '1/2', '1', '5/2', '13/2', '21/2', '29/2', '33/2', '18'], '39/2')),
]

CASES_STAFF = [
    ({'evs': [{'x': 120, 'base': '1/2', 'rest_y': 0}, {'x': 120, 'up': None, 'base': '1/2', 'dia': 5}], 'hw': 5, 'ext': [[104, '2', 5.0], [120, '3', 5.0]]},
     [(37, 'B', [(0, 1, '0'), (1, 2, '3')], '7/2')]),
    ({'evs': [{'x': 100.4, 'base': '1', 'rest_y': 2}, {'x': 101, 'up': True, 'base': '2', 'dia': 5}], 'hw': 0.5, 'ext': [[100, '1', 5.0]]},
     [(12, 'A', [(0, 1, '1'), (1, 1, '2')], '4'), (3, 'B', [(0, 2, '1'), (1, 1, '0')], '2')]),
    ({'evs': [{'x': 100.4, 'up': None, 'base': '2', 'dia': 5}, {'x': 100.4, 'up': None, 'base': '1', 'dia': 5}, {'x': 100, 'up': None, 'base': '2', 'dia': 5}, {'x': 100, 'up': None, 'base': '2', 'dia': 5}, {'x': 102, 'up': None, 'base': '1/2', 'dia': 5}, {'x': 130, 'up': None, 'base': '1', 'dia': 5}, {'x': 102, 'up': None, 'base': '2', 'dia': 5}], 'hw': 5, 'ext': None},
     [(37, 'B', [(0, 2, '0'), (1, 2, '2'), (2, 1, '2'), (3, 1, '4'), (4, 2, '3'), (5, 2, '11/2'), (6, 2, '7/2')], '13/2')]),
]

CASES_ASSIGN = [
    ({'evs': [{'x': 2, 'staff': 0, 'base': '1/2', 'on': '1', 'rest_y': 0}, {'x': 3, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 1}, {'x': 2, 'staff': 0, 'base': '1/2', 'on': '2', 'rest_y': -2}, {'x': 4, 'staff': 0, 'base': '1/2', 'on': '0', 'rest_y': -2}, {'x': 3, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 21}, {'x': 3, 'staff': 0, 'base': '1', 'on': '0', 'dia': 1}, {'x': 2, 'staff': 0, 'base': '2', 'on': '0', 'dia': 21}, {'x': 5, 'staff': 0, 'base': '1', 'on': '0', 'dia': 20}, {'x': 4, 'staff': 0, 'base': '1', 'on': '1', 'rest_y': 2}, {'x': 2, 'staff': 0, 'base': '2', 'on': '2', 'rest_y': 0}]},
     [4, 1, 2, 1, 3, 4, 2, 3, 5, 3]),
    ({'evs': [{'x': 1, 'staff': 0, 'base': '1/2', 'on': '0', 'dia': 21}, {'x': 0, 'staff': 0, 'base': '1', 'on': '0', 'dia': 9}, {'x': 0, 'staff': 0, 'base': '2', 'on': '1', 'dia': 20}, {'x': 5, 'staff': 0, 'base': '1', 'on': '1', 'rest_y': 2}, {'x': 0, 'staff': 0, 'base': '2', 'on': '0', 'dia': 20}, {'x': 5, 'staff': 0, 'base': '1', 'on': '2', 'dia': 5}, {'x': 3, 'staff': 0, 'base': '2', 'on': '1', 'dia': 40}, {'x': 1, 'staff': 0, 'base': '1', 'on': '1', 'rest_y': -2}, {'x': 1, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 9}, {'x': 0, 'staff': 0, 'base': '2', 'on': '0', 'rest_y': 0}]},
     [1, 4, 5, 5, 2, 1, 4, 1, 5, 3]),
    ({'evs': [{'x': 4, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 4}, {'x': 2, 'staff': 1, 'base': '2', 'on': '1', 'rest_y': 0}, {'x': 5, 'staff': 1, 'base': '1/2', 'on': '0', 'dia': 5}, {'x': 1, 'staff': 0, 'base': '2', 'on': '0', 'dia': 5}, {'x': 5, 'staff': 1, 'base': '2', 'on': '1', 'dia': 6}, {'x': 3, 'staff': 0, 'base': '1', 'on': '1/2', 'dia': 2}]},
     [3, 1, 1, 1, 2, 2]),
    ({'evs': [{'x': 2, 'staff': 0, 'base': '1/2', 'on': '0', 'dia': 20}, {'x': 5, 'staff': 0, 'base': '1', 'on': '1', 'dia': 5}, {'x': 1, 'staff': 0, 'base': '3', 'on': '1', 'rest_y': -2}, {'x': 0, 'staff': 0, 'base': '3', 'on': '1', 'dia': 5}, {'x': 4, 'staff': 0, 'base': '1', 'on': '1', 'dia': 21}, {'x': 0, 'staff': 0, 'base': '1', 'on': '0', 'dia': 9}]},
     [1, 4, 2, 1, 3, 2]),
    ({'evs': [{'x': 5, 'staff': 0, 'base': '1/2', 'on': '2', 'dia': 21}, {'x': 4, 'staff': 0, 'base': '3', 'on': '0', 'rest_y': -2}, {'x': 0, 'staff': 0, 'base': '1', 'on': '2', 'dia': 1}, {'x': 4, 'staff': 0, 'base': '2', 'on': '0', 'dia': 5}, {'x': 3, 'staff': 0, 'base': '2', 'on': '0', 'dia': 9}, {'x': 0, 'staff': 0, 'base': '1/2', 'on': '2', 'rest_y': 0}, {'x': 1, 'staff': 0, 'base': '1', 'on': '0', 'dia': 21}]},
     [3, 1, 2, 4, 3, 4, 2]),
    ({'evs': [{'x': 4, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 40}, {'x': 1, 'staff': 0, 'base': '2', 'on': '1', 'rest_y': 0}, {'x': 0, 'staff': 0, 'base': '1', 'on': '0', 'dia': 21}, {'x': 4, 'staff': 0, 'base': '3', 'on': '2', 'dia': 40}, {'x': 5, 'staff': 0, 'base': '2', 'on': '1', 'dia': 20}, {'x': 0, 'staff': 0, 'base': '1/2', 'on': '0', 'dia': 1}, {'x': 2, 'staff': 0, 'base': '1', 'on': '0', 'dia': 1}, {'x': 0, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 5}]},
     [1, 3, 1, 1, 4, 2, 3, 2]),
    ({'evs': [{'x': 1, 'staff': 0, 'base': '1', 'on': '0', 'rest_y': 2}, {'x': 4, 'staff': 0, 'base': '1', 'on': '0', 'dia': 5}, {'x': 5, 'staff': 0, 'base': '1', 'on': '0', 'dia': 7}, {'x': 5, 'staff': 0, 'base': '2', 'on': '1/2', 'dia': 6}]},
     [3, 2, 1, 4]),
]

CASES_SANIT = [
    ({'evs': [{'x': 1, 'staff': 1, 'base': '1', 'on': '0', 'voice': 3, 'dia': 4}, {'x': 3, 'staff': 1, 'base': '1', 'on': '0', 'voice': 3, 'rest_y': 0}, {'x': 2, 'staff': 0, 'base': '1/2', 'on': '0', 'voice': 1, 'dia': 5}, {'x': 4, 'staff': 0, 'base': '1/2', 'on': '0', 'voice': 1, 'dia': 5}, {'x': 1, 'staff': 1, 'base': '1', 'on': '1', 'voice': 1, 'dia': 1}, {'x': 4, 'staff': 0, 'base': '1', 'on': '0', 'voice': 2, 'dia': 1}]},
     [('0', 3, True, 1), ('0', 1, True, 0), ('0', 1, True, 2), ('0', 1, False, 1), ('1', 1, True, 1), ('0', 2, True, 1)]),
    ({'evs': [{'x': 1, 'staff': 1, 'base': '1', 'on': '1', 'voice': 3, 'dia': 5}, {'x': 4, 'staff': 1, 'base': '1/2', 'on': '1', 'voice': 3, 'dia': 3}, {'x': 0, 'staff': 1, 'base': '1/2', 'on': '1', 'voice': 1, 'dia': 2}]},
     [('1', 3, True, 1), ('1', 2, True, 1), ('1', 1, True, 1)]),
]

CASES_MEAS = [
    ({'evs': [{'x': 140, 'staff': 1, 'up': False, 'base': '1/2', 'dots': 1, 'dia': 5}, {'x': 140, 'staff': 1, 'up': False, 'base': '1', 'dots': 0, 'dia': 5, 'wm': True}, {'x': 130, 'staff': 1, 'base': '1', 'rest_y': 2}, {'x': 130, 'staff': 1, 'up': None, 'base': '1/2', 'dots': 0, 'dia': 6}, {'x': 140, 'staff': 0, 'up': False, 'base': '1', 'dots': 1, 'dia': 6}], 'ts': 4, 'hw': 0.5, 'edge': True, 'nocol': True},
     ('C', '2', False, ['T: rhythm unresolved (C cost 12, L=2)'], [('1/2', 2, '1/2'), ('1/2', 2, '1'), ('0', 1, '1'), ('0', 1, '1/2'), ('1/2', 2, '1')])),
    ({'evs': [{'x': 120, 'staff': 0, 'base': '1', 'rest_y': -2}, {'x': 100, 'staff': 0, 'up': True, 'base': '1', 'dots': 1, 'dia': 6}], 'ts': 2, 'hw': 0.5, 'edge': True, 'nocol': False},
     ('D', '3/2', False, ['T: rhythm doubtful (D cost 3.0, L=3/2)'], [('1/2', 2, '1'), ('0', 1, '1')])),
    ({'evs': [{'x': 120, 'staff': 0, 'up': None, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 101, 'staff': 1, 'up': False, 'base': '1', 'dots': 0, 'dia': 7}, {'x': 108, 'staff': 1, 'up': True, 'base': '1/2', 'dots': 1, 'dia': 7}, {'x': 112.5, 'staff': 1, 'up': False, 'base': '1', 'dots': 0, 'dia': 7, 'wm': True}, {'x': 116, 'staff': 1, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 7}], 'ts': 2, 'hw': 5, 'edge': True, 'nocol': True},
     ('AB', '5/4', False, ['T: rhythm doubtful (cost 10.5, AB, L=5/4)'], [('3/4', 1, '1/2'), ('0', 2, '1'), ('0', 1, '1/2'), ('0', 2, '5/4'), ('3/4', 1, '1/2')])),
    ({'evs': [{'x': 116, 'staff': 0, 'up': None, 'base': '2', 'dots': 0, 'dia': 6}, {'x': 100, 'staff': 0, 'up': None, 'base': '2', 'dots': 0, 'dia': 7}, {'x': 120, 'staff': 1, 'up': None, 'base': '2', 'dots': 0, 'dia': 6}], 'ts': 4, 'hw': 0.5, 'edge': False, 'nocol': True},
     ('AA', '4', True, [], [('2', 1, '2'), ('0', 1, '2'), ('2', 1, '2')])),
    ({'evs': [{'x': 101, 'staff': 0, 'up': True, 'base': '1/2', 'dots': 1, 'dia': 5}, {'x': 108, 'staff': 0, 'up': False, 'base': '1', 'dots': 0, 'dia': 6}], 'ts': 1, 'hw': 5, 'edge': False, 'nocol': True},
     ('Bempty', '1', False, ['T: rhythm doubtful (cost 5, Bempty, L=1)'], [('0', 1, '1/2'), ('0', 2, '1')])),
    ({'evs': [{'x': 112.5, 'staff': 0, 'up': True, 'base': '1/2', 'dots': 0, 'dia': 5}, {'x': 140, 'staff': 1, 'up': False, 'base': '1', 'dots': 0, 'dia': 6}, {'x': 116, 'staff': 0, 'up': None, 'base': '1', 'dots': 0, 'dia': 6}, {'x': 116, 'staff': 1, 'up': None, 'base': '1', 'dots': 0, 'dia': 6}, {'x': 112.5, 'staff': 1, 'up': True, 'base': '1', 'dots': 0, 'dia': 5}], 'ts': 4, 'hw': 0.5, 'edge': True, 'nocol': True},
     ('C', '2', True, [], [('0', 1, '1/2'), ('1', 2, '1'), ('1/2', 1, '1'), ('1/2', 1, '1'), ('0', 1, '1')])),
    ({'evs': [{'x': 100, 'staff': 1, 'up': None, 'base': '2', 'dots': 0, 'dia': 7}], 'ts': 1, 'hw': 5, 'edge': False, 'nocol': True},
     ('emptyA', '2', False, ['T: rhythm doubtful (cost 12, emptyA, L=2)'], [('0', 1, '2')])),
    ({'evs': [{'x': 112.5, 'staff': 1, 'up': True, 'base': '2', 'dots': 0, 'dia': 7}, {'x': 101, 'staff': 1, 'up': False, 'base': '1', 'dots': 1, 'dia': 5}, {'x': 100, 'staff': 0, 'up': None, 'base': '2', 'dots': 0, 'dia': 5}, {'x': 112.5, 'staff': 0, 'up': True, 'base': '1', 'dots': 1, 'dia': 5}, {'x': 120, 'staff': 0, 'up': None, 'base': '1', 'dots': 1, 'dia': 6}], 'ts': 2, 'hw': 5, 'edge': False, 'nocol': True},
     ('BA', '7/2', False, ['T: rhythm doubtful (cost 19, BA, L=7/2)'], [('3/2', 1, '2'), ('0', 1, '1'), ('0', 2, '2'), ('3/2', 1, '1'), ('2', 2, '1')])),
]


CASES_A44 = [
    ({'evs': [{'x': 2, 'staff': 0, 'base': '1', 'on': '0', 'dia': 9}, {'x': 5, 'staff': 0, 'base': '3', 'on': '1', 'rest_y': -2}, {'x': 5, 'staff': 0, 'base': '1', 'on': '0', 'dia': 21}, {'x': 5, 'staff': 0, 'base': '1/2', 'on': '1', 'rest_y': 0}, {'x': 1, 'staff': 0, 'base': '1/2', 'on': '0', 'dia': 20}, {'x': 5, 'staff': 0, 'base': '1/2', 'on': '1', 'dia': 9}, {'x': 2, 'staff': 0, 'base': '3', 'on': '1', 'dia': 9}, {'x': 5, 'staff': 0, 'base': '1', 'on': '0', 'rest_y': -2}]},
     [4, 1, 2, 2, 3, 4, 3, 1]),
]


def _check(call, cases, *extra):
    for spec, expected in cases:
        assert call(spec, *extra) == expected, spec


def test_column_solve_golden():
    _check(call_col, CASES_COL + CASES_BIG)


def test_solve_staff_golden():
    _check(call_staff, CASES_STAFF)


def test_assign_voices_golden():
    _check(call_assign, CASES_ASSIGN + CASES_A44)


def test_sanitize_voices_golden():
    _check(call_sanit, CASES_SANIT)


def test_solve_measure_golden(monkeypatch):
    _check(call_meas, CASES_MEAS, monkeypatch)


# ------------------------------------------------------------------ explicit boundaries

def test_check_xorder_counts_every_bad_pair():
    # three events at the same time spread out: all three pairs are bad (not "bad = 1")
    same = [(mk_ev(dict(x=x)), Fr(0)) for x in (0, 10, 20)]
    assert X.check_xorder(same) == 3
    # later times further left: every pair is bad
    back = [(mk_ev(dict(x=0)), Fr(2)), (mk_ev(dict(x=10)), Fr(1)), (mk_ev(dict(x=20)), Fr(0))]
    assert X.check_xorder(back) == 3


def test_column_solve_merge_limit_is_exclusive():
    # 1.3 apart exactly (0.0 and 1.3 are exact floats): two columns, one after the other
    a, b = mk_ev(dict(x=0.0, dia=5, up=True)), mk_ev(dict(x=1.3, dia=5, up=True))
    c, on, L = X.column_solve([a, b], Fr(2), True)
    assert (on[a], on[b], L) == (0, 1, 2)
    # just under 1.3: one column
    b2 = mk_ev(dict(x=1.29, dia=5, up=True))
    c, on, L = X.column_solve([a, b2], Fr(1), True)
    assert (on[a], on[b2], L) == (0, 0, 1)


def test_column_solve_collision_width_is_the_previous_columns():
    # the widest event of the PREVIOUS column decides the sideways-collision window, not the one before that
    wide, narrow = mk_ev(dict(x=100.0, width=10.0, dia=5, up=True)), mk_ev(dict(x=114.0, width=1.0, dia=5, up=True))
    third = mk_ev(dict(x=119.0, width=5.0, dia=5, up=True))
    c, on, L = X.column_solve([wide, narrow, third], Fr(2), True)
    assert [on[wide], on[narrow], on[third]] == [0, Fr(1, 2), 1]
    assert L == 2
    assert c == 4.5
