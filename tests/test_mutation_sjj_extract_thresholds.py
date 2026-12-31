"""Mutation-step 209 (last round): the thresholds of _solve_measure (collaborators scripted) and the next-bar
pairing of build_song's partial bars."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import sjj_extract as X
import sjjpdf.rhythm
import test_mutation_sjj_extract_build_song2 as B


def _scripted(monkeypatch, combos, column=None, xmap=None, xorder=0):
    calls = {'staff': 0, 'xmap': 0}
    seq = iter(combos)

    def staff(evs, hw, anchors=None):
        calls['staff'] += 1
        return [(0, 'A', {}, Fr(1))]

    def xm(evs):
        calls['xmap'] += 1
        return xmap
    monkeypatch.setattr(sjjpdf.rhythm, 'solve_staff', staff)
    monkeypatch.setattr(sjjpdf.rhythm, '_combine', lambda *a: next(seq))
    monkeypatch.setattr(sjjpdf.rhythm, 'column_solve', lambda *a: column)
    monkeypatch.setattr(sjjpdf.rhythm, 'xmap_solve', xm)
    monkeypatch.setattr(sjjpdf.rhythm, 'check_xorder', lambda *a: xorder)
    m = SimpleNamespace(events=[], edge=True, length=None, ok=None)
    lab = X._solve_measure(m, Fr(1), 5.0, [], 'T')
    return lab, m, calls


def _s(label, L=Fr(1)):
    return (0, label, {}, L)


def test_cost_ten_runs_second_pass_and_xmap(monkeypatch):
    lab, m, calls = _scripted(monkeypatch, [(10, _s('a'), _s('b'), Fr(1)), (11, _s('c'), _s('d'), Fr(1))])
    assert calls['staff'] == 4
    assert calls['xmap'] == 1
    assert lab == 'ab'
    lab, m, calls = _scripted(monkeypatch, [(9.5, _s('a'), _s('b'), Fr(1))])
    assert calls['staff'] == 2
    assert calls['xmap'] == 0


def test_second_pass_tie_keeps_the_first(monkeypatch):
    lab, m, calls = _scripted(monkeypatch, [(10, _s('a'), _s('b'), Fr(1)), (10, _s('c'), _s('d'), Fr(2))])
    assert lab == 'ab'
    assert m.length == 1
    lab, m, calls = _scripted(monkeypatch, [(10, _s('a'), _s('b'), Fr(1)), (9, _s('c'), _s('d'), Fr(2))])
    assert lab == 'cd'
    assert m.length == 2


def test_column_solution_at_cost_three_wins_a_tie(monkeypatch):
    lab, m, calls = _scripted(monkeypatch, [(3, _s('a'), _s('b'), Fr(1))], column=(3.0, {}, Fr(1)))
    assert lab == 'D'
    lab, m, calls = _scripted(monkeypatch, [(2.5, _s('a'), _s('b'), Fr(1))], column=(2.5, {}, Fr(1)))
    assert lab == 'ab'


def test_xmap_order_errors_weigh_three(monkeypatch):
    e = B.ev(100.0)
    # 3 errors * 3 = 9 < 10: taken; with a weight of 4 it would be 12 and refused
    lab, m, calls = _scripted(monkeypatch, [(10, _s('a'), _s('b'), Fr(1)), (10, _s('a'), _s('b'), Fr(1))], xmap=({e: (1, Fr(0))}, Fr(1)), xorder=3)
    assert lab == 'C'
    assert m.ok is True


def test_next_bar_completes_a_partial_bar_after_an_unknown_length(monkeypatch):
    s = B.mk_system()
    lengths = [4, None, 1, 3, 4]
    ms = [X.Measure(0, 100 * i, 100 * i + 100, events=[B.ev(100 * i + 10)]) for i in range(5)]
    index = {id(m): i for i, m in enumerate(ms)}
    second = []

    def solve(m, tl, hw, log, tag):
        if tag == '':
            second.append(index[id(m)])
        else:
            L = lengths[index[id(m)]]
            m.length, m.ok = (None if L is None else Fr(L)), True
        return 'A'
    rig = B.Rig(monkeypatch, {0: [s]}, {id(s): (ms, {'key': {}, 'ts': {(0, 0): (4, 4)}})}, solve)
    rig.run()
    assert second == []
