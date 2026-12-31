"""Segment, Plan and the beat grid (sjjrs/plan.py)."""
from fractions import Fraction as Fr

import numpy as np
import pytest

from sjjrs import plan as P


def make_plan_object():
    segs = [P.Segment('verse', Fr(0), Fr(4), 1, pos=0.0), P.Segment('verse', Fr(0), Fr(4), 2, pos=4.0)]
    pos = np.arange(0, 9.0)
    return P.Plan(segs, pos, 1.0 + 0.5 * pos, 6.0)


def test_segment_length_and_plan_positions():
    plan = make_plan_object()
    assert plan.segments[0].length == 4.0
    assert plan.perf_pos(1, Fr(2)) == 6.0


def test_plan_time_at_interpolates_and_extrapolates():
    plan = make_plan_object()
    assert plan.time_at(2.0) == pytest.approx(2.0)
    assert plan.time_at(2.5) == pytest.approx(2.25)
    assert plan.time_at(-2.0) == pytest.approx(0.0)              # before the first beat: first interval's slope
    assert plan.time_at(10.0) == pytest.approx(6.0)
    out = plan.time_at(np.array([-2.0, 0.0, 4.0, 10.0]))
    assert list(out) == pytest.approx([0.0, 1.0, 3.0, 6.0])
    assert plan.time_at(Fr(5, 2)) == pytest.approx(2.25)         # a bar position is a Fraction, not always a float


def test_plan_time_at_never_freezes_on_a_flat_tail():
    plan = P.Plan([], np.array([0.0, 1.0, 2.0]), np.array([1.0, 2.0, 2.0]), 5.0)
    assert plan.time_at(10.0) > plan.time_at(2.0)
    assert plan.time_at(10.0) == pytest.approx(2.008)      # the degenerate slope is clamped to exactly 1e-3


def test_grid_positions():
    segs = [P.Segment('verse', Fr(0), Fr(4), pos=0.0), P.Segment('verse', Fr(0), Fr(Fr(7, 2)), pos=4.0)]
    g = P.grid_positions(segs)
    assert list(g) == [0, 1, 2, 3, 4, 5, 6, 7, 7.5]
