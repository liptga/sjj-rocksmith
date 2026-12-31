"""Mutation step 20: measure_at, start_groups, assign_verses of leadsheet.py."""
import leadsheet as LS


class M:
    def __init__(self, x0, x1):
        self.x0, self.x1 = x0, x1


def test_measure_at_boundaries_and_fallback():
    ms = [M(0, 10), M(10, 20), M(20, 30)]
    assert LS.measure_at(ms, 5) is ms[0]
    assert LS.measure_at(ms, 8.5) is ms[0]
    assert LS.measure_at(ms, 9) is ms[1]          # x + 1 == x1 of the first: not in it
    assert LS.measure_at(ms, 10) is ms[1]
    assert LS.measure_at(ms, -1) is ms[0]         # x + 1 == x0: inside (inclusive)
    assert LS.measure_at(ms, 18.5) is ms[1]
    assert LS.measure_at(ms, 19) is ms[2]
    assert LS.measure_at(ms, 500) is ms[2]        # beyond all: the last one
    assert LS.measure_at(ms, -500) is ms[2]
    assert LS.measure_at(ms[:2], 500) is ms[1]


def _row(y, x, x_other=0.0):
    return (y, [('t', x, x_other)])


def test_start_groups_use_x_index_one_and_strict_tolerance():
    tol = LS.VERSE_START_TOL
    a, b = _row(1, 100, 900), _row(2, 100 + tol - 1, 5)
    assert LS.start_groups([b, a]) == [[a, b]]
    # exactly the tolerance apart: a new group
    c = _row(3, 100 + tol, 100)
    assert LS.start_groups([a, c]) == [[a], [c]]
    # sorted by x (index 1), not by the other value; compared with the previous row's x
    p, q, r = _row(1, 300, 0), _row(2, 100, 999), _row(3, 110, 500)
    assert LS.start_groups([p, q, r]) == [[q, r], [p]]
    # the comparison is against the last row of the group (chain), x of the previous row only
    s1, s2, s3 = _row(1, 0, 0), _row(2, 20, 1000), _row(3, 40, -1000)
    assert LS.start_groups([s1, s2, s3]) == [[s1, s2, s3]]


def test_assign_verses_boundary_and_fallback():
    # as many rows as verses: numbered by order, not all verses
    r1, r2 = _row(1, 10), _row(2, 12)
    assert LS.assign_verses([r2, r1], 2) == [(1, r1[1], [1]), (2, r2[1], [2])]
    # no group of the verse count: the first n rows by y are the verses, the rest belong to all
    a, b, c = _row(1, 0), _row(2, 100), _row(3, 200)
    assert LS.assign_verses([c, a, b], 2) == [(1, a[1], [1]), (2, b[1], [2]), (3, c[1], [1, 2])]
