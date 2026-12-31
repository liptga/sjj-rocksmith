"""Mutation tests of sjjrs.hymnbass: _rest_after, _unary, _passing_unary, _candidates, _transition."""
import math

import pytest

from sjjrs import chords as CH
from sjjrs import hymnbass as HB

C = CH.Spec(0, 0, frozenset({0, 4, 7}), ())
G = CH.Spec(7, 7, frozenset({7, 11, 2}), ())


def test_rest_after_boundaries():
    # a note ending exactly at t is already over; touching notes make no rest; a short inner note keeps the long end
    assert HB._rest_after([(0, 1, 60), (2, 3, 60)], 1) == 3
    assert HB._rest_after([(0, 1, 60), (1, 2, 60), (3, 4, 60)], 0) == 2
    assert HB._rest_after([(0, 4, 60), (1, 2, 60), (5, 6, 60)], 0) == 4
    assert HB._rest_after([], 0) is None


def test_unary_roles():
    costs, rp = HB.Costs(), HB.ROLE_P
    lp = -math.log(rp['beat']['bass'])
    assert HB._unary(48, C, 'down', True, None, costs, rp) == 0.0
    assert HB._unary(52, C, 'down', True, None, costs, rp) is None
    assert HB._unary(50, C, 'beat', False, None, costs, rp) is None   # D: passing tone
    # no melody: no crash, plain role cost; a melody on the bass pitch class adds nothing
    assert HB._unary(48, C, 'beat', False, None, costs, rp) == pytest.approx(lp)
    assert HB._unary(48, C, 'beat', False, 60, costs, rp) == pytest.approx(lp)
    third = -math.log(rp['beat']['third'])
    assert HB._unary(52, C, 'beat', False, 64, costs, rp) == pytest.approx(third + 0.5)
    assert HB._unary(52, C, 'beat', False, 65, costs, rp) == pytest.approx(third)
    assert HB._unary(52, C, 'beat', False, None, costs, rp) == pytest.approx(third)


def test_passing_unary_exact():
    p = HB.ROLE_P['beat']['passing']
    assert HB._passing_unary('beat', HB.ROLE_P, 2) == pytest.approx(-math.log(p / 2))
    assert HB._passing_unary('beat', HB.ROLE_P, 1) == pytest.approx(-math.log(p))
    assert HB._passing_unary('beat', HB.ROLE_P, 0) == pytest.approx(-math.log(p))


def test_candidates_full_range_and_flags():
    costs, rp = HB.Costs(), HB.ROLE_P
    keypcs = HB.scale(1)                      # G major; passing pcs outside the G chord: 0, 4, 6, 9
    got = HB._candidates(G, keypcs, 'beat', False, 71, costs, rp)
    assert [(p, f) for p, _, f in got] == [(40, True), (42, True), (43, False), (45, True), (47, False),
                                           (48, True), (50, False), (52, True), (54, True)]
    d = {p: u for p, u, _ in got}
    r = rp['beat']
    assert d[43] == pytest.approx(-math.log(r['bass']))
    assert d[47] == pytest.approx(-math.log(r['third']) + costs.doubled_third)   # melody B doubles the third
    assert d[50] == pytest.approx(-math.log(r['fifth']))
    assert d[54] == pytest.approx(-math.log(r['passing'] / 4))
    # a chord start has only the bass note, no passing tones
    assert HB._candidates(G, keypcs, 'down', True, 71, costs, rp) == [(43, 0.0, False)]


def test_transition_terms():
    c = HB.Costs()
    sp = HB.STEP_P

    def base(d):
        return -c.interval * math.log(sp[HB.step_class(d)])
    a, b = (48, 0.7, False), (50, 0.7, False)
    assert HB._transition(a, b, None, None, c, sp) == pytest.approx(base(2))
    # passing tone: the penalty only for moves larger than a whole tone, added to the interval cost
    ap = (48, 0.7, True)
    assert HB._transition(ap, b, None, None, c, sp) == pytest.approx(base(2))
    assert HB._transition(ap, (51, 0.7, False), None, None, c, sp) == pytest.approx(base(3) + c.passing)
    assert HB._transition(a, (53, 0.7, True), None, None, c, sp) == pytest.approx(base(5) + c.passing)
    # parallel octaves and fifths with the melody (melody moves up with the bass: no contrary reward)
    a, b = (40, 0.7, False), (43, 0.7, False)
    assert HB._transition(a, b, 52, 55, c, sp) == pytest.approx(base(3) + c.parallel)
    assert HB._transition(a, b, 47, 50, c, sp) == pytest.approx(base(3) + c.parallel)
    assert HB._transition(a, b, 51, 54, c, sp) == pytest.approx(base(3))      # a third, not a fifth/octave
    # contrary motion is rewarded; a standing melody is not
    a, b = (48, 0.7, False), (50, 0.7, False)
    assert HB._transition(a, b, 60, 57, c, sp) == pytest.approx(base(2) - c.contrary)
    assert HB._transition(a, b, 60, 60, c, sp) == pytest.approx(base(2))
