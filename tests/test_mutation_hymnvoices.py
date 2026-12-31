"""sjjrs.hymnvoices: exact values of the small cost functions and candidate layers (mutation-testing step 56)."""
import math
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

from sjjrs import chords as CH
from sjjrs import hymnvoices as HV
from sjjrs.score import VMeasure

C = CH.make_spec(0, 0, '')
COSTS = HV.Costs()
ALL = set(range(12))
ROLE_P = HV.role_p_default()
STEP_P = HV.step_p_default()


def test_a_skipped_close_pickup_onset_does_not_end_the_search():
    ms = [VMeasure(0, 0, Fr(0), Fr(1), (4, 4), 0, True, 0), VMeasure(1, 1, Fr(1), Fr(4), (4, 4), 0, False, 0)]
    melody = [(Fr(0), Fr(1, 4), 72), (Fr(1, 4), Fr(1, 2), 74), (Fr(1, 2), Fr(1), 76), (Fr(1), Fr(5), 77)]
    bass = [(Fr(1), Fr(5), 48)]
    chords = [(Fr(0), Fr(5), C)]
    assert HV.onsets(melody, chords, ms, bass) == [0, Fr(1, 2), 1]


def test_doubling_detects_minor_and_major_thirds_and_sevenths_below_the_root():
    minor = SimpleNamespace(root=0, tones={0, 3, 7})
    assert HV._doubling((0, 3, 7, 0), minor, COSTS) == 0.0                 # a minor third present
    assert HV._doubling((0, 0, 7, 0), minor, COSTS) == COSTS.missing_third
    assert HV._doubling((3, 3, 7, 0), minor, COSTS) == COSTS.doubled_third
    a_major = SimpleNamespace(root=9, tones={9, 1, 4})                     # C sharp is 4 above A, 8 below
    assert HV._doubling((9, 1, 4, 9), a_major, COSTS) == 0.0
    assert HV._doubling((9, 9, 4, 9), a_major, COSTS) == COSTS.missing_third
    maj7 = SimpleNamespace(root=1, tones={1, 5, 8, 0})                     # C is the major seventh of C sharp
    assert HV._doubling((1, 5, 0, 8), maj7, COSTS) == 0.0
    assert HV._doubling((1, 0, 0, 8), maj7, COSTS) == COSTS.doubled_seventh + COSTS.missing_third
    min7 = SimpleNamespace(root=0, tones={0, 4, 7, 10})
    assert HV._doubling((10, 4, 10, 0), min7, COSTS) == COSTS.doubled_seventh


def test_voice_unary_exact_terms():
    alto = ROLE_P['alto']
    # a chord tone inside the soft range: only -log p(role)
    assert HV._voice_unary(64, C, 'down', [], alto, HV.ALTO_RANGE, COSTS) == pytest.approx(-math.log(0.284))
    # below the soft range (56) by 4 semitones
    assert HV._voice_unary(52, C, 'down', [], alto, HV.ALTO_RANGE, COSTS) == pytest.approx(
        -math.log(0.284) + COSTS.range * 4)
    # a non-chord pitch class is a passing tone; its share is split among the passing tones
    assert HV._voice_unary(62, C, 'off', [2], alto, HV.ALTO_RANGE, COSTS) == pytest.approx(-math.log(0.141))
    assert HV._voice_unary(62, C, 'off', [2, 5], alto, HV.ALTO_RANGE, COSTS) == pytest.approx(-math.log(0.141 / 2))


def _cands(sop=None, bas=None, **kw):
    return HV._layer(C, ALL, 'off', sop, bas, ROLE_P, COSTS, **kw)


def test_layer_defaults_keep_hard_ranges_and_allow_passing_tones():
    out = _cands(bounds=(None, None))
    altos = {c[0][0] for c in out}
    tenors = {c[0][1] for c in out}
    assert min(altos) == HV.ALTO_RANGE[0]
    assert max(altos) == HV.ALTO_RANGE[3]
    assert max(tenors) == HV.TENOR_RANGE[3]
    assert (50, 38) in {c[0] for c in out}                                  # the tenor reaches an octave below
    assert any(c[2][0] or c[2][1] for c in out)                             # passing tones off the down beat


def test_layer_alto_top_is_the_melody_pitch_and_no_passing_at_a_chord_start():
    out = _cands(sop=64)
    assert max(c[0][0] for c in out) == 64
    assert min(c[0][0] for c in out) == 52                                  # an octave below the melody
    assert (64, 64) in {c[0] for c in out}
    assert not any(c[2][0] or c[2][1] for c in _cands(sop=64, start=True))


def test_layer_soft_ranges_are_unlimited():
    pairs = {c[0] for c in _cands(hard=False, bounds=(None, None))}
    assert min(a for a, _ in pairs) == 0
    assert max(a for a, _ in pairs) == 127
    assert (0, 0) in pairs
    assert (127, 127) in pairs


def test_tenors_under_range_and_doubling_arguments():
    out = HV._tenors_under(64, (30, 70), ALL, [], (C, 72, 48), 'down', ROLE_P, COSTS)
    ts = [c[0][1] for c in out]
    assert max(ts) == 64
    assert min(ts) == 52
    byp = {c[0]: c for c in HV._tenors_under(64, (30, 70), {0, 4, 7, 2}, [2], (C, 76, 48), 'down', ROLE_P, COSTS)}
    ua = HV._voice_unary(64, C, 'down', [2], ROLE_P['alto'], HV.ALTO_RANGE, COSTS)
    ut = HV._voice_unary(62, C, 'down', [2], ROLE_P['tenor'], HV.TENOR_RANGE, COSTS)
    assert byp[(64, 62)][1] == pytest.approx(ua + ut)                      # a passing tenor: no doubling cost
    assert byp[(64, 62)][2] == (False, True)
    # alto and tenor both the third: doubled
    d = {c[0]: c for c in HV._tenors_under(64, (30, 70), {0, 4, 7}, [], (C, 72, 48), 'down', ROLE_P, COSTS)}
    ua = HV._voice_unary(64, C, 'down', [], ROLE_P['alto'], HV.ALTO_RANGE, COSTS)
    ut = HV._voice_unary(52, C, 'down', [], ROLE_P['tenor'], HV.TENOR_RANGE, COSTS)
    assert d[(64, 52)][1] == pytest.approx(ua + ut + COSTS.doubled_third)
    # the bass takes part: alto and bass both the third
    d = {c[0]: c for c in HV._tenors_under(64, (30, 70), {0, 4, 7}, [], (C, 72, 52), 'down', ROLE_P, COSTS)}
    ut = HV._voice_unary(55, C, 'down', [], ROLE_P['tenor'], HV.TENOR_RANGE, COSTS)
    assert d[(64, 55)][1] == pytest.approx(ua + ut + COSTS.doubled_third)


def _vs(d, voice, strike='both'):
    return HV._voice_step(d, voice, strike, STEP_P, COSTS)


def _move(c1, c2, ctx=(None, None, None, None, 'both')):
    return HV._pair_transition(c1, c2, ctx, STEP_P, COSTS)


def _cand(a, t, pa=False, pt=False):
    return ((a, t), 0.0, (pa, pt))


def test_pair_transition_exact_costs():
    # no move: only the stay costs
    assert _move(_cand(60, 50), _cand(60, 50)) == pytest.approx(_vs(0, 'alto') + _vs(0, 'tenor'))
    # the alto's own passing flags count when it leaps by a fourth
    assert _move(_cand(60, 50, True), _cand(65, 50)) == pytest.approx(
        _vs(5, 'alto') + _vs(0, 'tenor') + COSTS.passing)
    assert _move(_cand(60, 50), _cand(65, 50, True)) == pytest.approx(
        _vs(5, 'alto') + _vs(0, 'tenor') + COSTS.passing)
    # a move by a third is not stepwise
    assert _move(_cand(60, 50, True), _cand(63, 50)) == pytest.approx(
        _vs(3, 'alto') + _vs(0, 'tenor') + COSTS.passing)
    # by a step it is
    assert _move(_cand(60, 50, True), _cand(62, 50)) == pytest.approx(_vs(2, 'alto') + _vs(0, 'tenor'))
    # a sixth is not a leap, a seventh is
    assert _move(_cand(60, 50), _cand(69, 50)) == pytest.approx(_vs(9, 'alto') + _vs(0, 'tenor'))
    assert _move(_cand(60, 50), _cand(70, 50)) == pytest.approx(_vs(10, 'alto') + _vs(0, 'tenor') + COSTS.leap)


def test_pair_transition_parallel_between_neighbouring_voices():
    # soprano and alto in parallel octaves
    assert _move(_cand(60, 50), _cand(62, 50), (72, 74, None, None, 'both')) == pytest.approx(
        _vs(2, 'alto') + _vs(0, 'tenor') + COSTS.parallel)


def test_merge_goes_on_after_a_silent_onset_and_holds_only_off_both_strikes():
    ctx = [((Fr(0), Fr(1)), 'both'), ((Fr(1), Fr(2)), 'both'), ((Fr(2), Fr(3)), 'melody'),
           ((Fr(3), Fr(4)), 'melody')]
    out = HV._merge(ctx, [None, (60, 50), (60, 50), (62, 50)])
    assert out['alto'] == [(1, 3, 60), (3, 4, 62)]
    assert out['tenor'] == [(1, 4, 50)]


def _old_close_pair(sop, sp):
    used, got = {sop % 12}, []
    for p in range(sop - 1, sop - 2 * HV.OCTAVE, -1):
        if p % 12 in sp.tones and (p % 12 not in used or sp.tones <= used):
            got.append(p)
            used.add(p % 12)
            if len(got) == 2:
                break
    return tuple(got) if len(got) == 2 else None


def test_close_pair_exact_values_and_limits():
    tones = lambda *t: SimpleNamespace(tones=set(t))
    assert HV._close_pair(72, tones(0, 4, 7)) == (67, 64)
    assert HV._close_pair(72, tones(11, 7, 2)) == (71, 67)           # sop - 1 counts
    assert HV._close_pair(72, tones(0, 7)) == (67, 60)               # the melody's pitch class again, an octave down
    assert HV._close_pair(72, tones(0)) is None                      # sop - 24 is out of reach
    assert HV._close_pair(72, tones()) is None
    assert HV._close_pair(72, tones(4)) == (64, 52)
    # the simplified search agrees with the earlier one that tracked the used pitch classes
    for sop in (40, 60, 71):
        for ts in ((0,), (0, 4), (4, 9), (0, 4, 7), (2, 5, 8, 11), (sop % 12, 3), (sop % 12,)):
            assert HV._close_pair(sop, tones(*ts)) == _old_close_pair(sop, tones(*ts))


def test_lines_falls_back_to_soft_layers_and_passes_the_onset_arguments(monkeypatch):
    sp = C
    ctx = [((Fr(0), Fr(1)), sp, 'down', {0, 2}, 72, 48, (70, 50), True, 'both'),
           ((Fr(1), Fr(2)), sp, 'off', {0, 2}, 74, 50, (73, 51), False, 'melody')]
    monkeypatch.setattr(HV, '_context', lambda *a: ctx)
    calls = []

    def fake_layer(*args, **kw):
        calls.append((args, kw))
        return [] if kw.get('hard', True) else [((60, 50), 0.0, (False, False))]

    monkeypatch.setattr(HV, '_layer', fake_layer)
    seen = {}

    def fake_viterbi(layers, ctxs, step_p, costs):
        seen['ctxs'] = ctxs
        return [layer[0] for layer in layers]

    monkeypatch.setattr(HV, '_pair_viterbi', fake_viterbi)
    out = HV.lines([], [(Fr(0), Fr(2), sp)], [], Fr(2), [])
    assert out['alto'] == [(0, 2, 60)]
    assert len(calls) == 4
    for i, (_, sp_, pos, keypcs, sop, bas, bounds, start, _) in enumerate(ctx):
        for args, kw in (calls[2 * i], calls[2 * i + 1]):
            assert args[:5] == (sp_, keypcs, pos, sop, bas)
            assert kw['bounds'] == bounds
            assert kw['start'] == start
        assert 'hard' not in calls[2 * i][1]
        assert calls[2 * i + 1][1]['hard'] is False
    assert seen['ctxs'] == [(None, 72, None, 48, 'both'), (72, 74, 48, 50, 'melody')]
