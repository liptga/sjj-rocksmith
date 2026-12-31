"""Mutation step 15: sjjgui.requirements.vtuple, the rhythm solver (solve_staff's B hypothesis, _column_options,
assign_voices) and SvgPage's accent spans in svg_score."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X
import svg_score as V
from sjjgui.requirements import vtuple
from sjjpdf import rhythm
from test_svg_score import MUL, dictionary, page, spans_of


# ------------------------------------------------------------------ vtuple

@pytest.mark.parametrize('text, expected', [
    ('v 1.2', (1, 2)),              # two groups are enough
    ('1.2..3.4', (1, 2)),           # a double dot ends the run
    ('1.2...3', (1, 2)),
    ('1.2.', (1, 2)),
    ('1..2.3', (2, 3)),             # a single group before a double dot is dropped
    ('1...2', ()),
    ('1a2.3', (2, 3)),              # a single group before other text is dropped
    ('1.2a.3', (1, 2)),             # other text after two groups ends the run
    ('..1.2', (1, 2)),
    ('x1.', ()),
])
def test_vtuple_takes_the_first_run_of_at_least_two_dotted_groups(text, expected):
    assert vtuple(text) == expected


# ------------------------------------------------------------------ rhythm

def ev(x, up=None, dia=None, base=Fr(1), staff=0, onset=None):
    e = X.Event(staff, x, base=base, width=5.0, onset=onset)
    if dia is not None:
        e.heads = [SimpleNamespace(dia=dia, ev=e)]
    e.up = up
    return e


@pytest.mark.parametrize('up', [True, False])
def test_one_stem_direction_without_ambiguous_events_has_no_two_voice_solution(up):
    evs = [ev(0, up=up, dia=5), ev(20, up=up, dia=6)]
    assert rhythm._staff_solution_b(evs, True, None) is None
    assert [s[1] for s in rhythm.solve_staff(evs, 5)] == ['A']
    # close together (not distinct) still no B: a voice would stay empty
    assert rhythm._staff_solution_b([ev(0, up=up, dia=5), ev(1, up=up, dia=6)], False, None) is None


def test_only_ambiguous_events_are_split_into_two_voices_only_when_they_are_close():
    far = [ev(0, dia=5), ev(20, dia=6)]
    assert rhythm._staff_solution_b(far, True, None) is None
    near = [ev(0, dia=5), ev(1, dia=6)]
    best = rhythm._staff_solution_b(near, False, None)
    assert best[1] == 'B'
    assert sorted(v for v, t in best[2].values()) == [1, 2]
    # one stem up and one down: B even when they are far apart
    best = rhythm._staff_solution_b([ev(0, up=True, dia=5), ev(20, up=False, dia=6)], True, None)
    assert {e.up: v for e, (v, t) in best[2].items()} == {True: 1, False: 2}
    # an ambiguous event next to a stemmed one is tried in both voices
    up, amb = ev(0, up=True, dia=5), ev(20, dia=6)
    best = rhythm._staff_solution_b([up, amb], True, None)
    assert best[2][up][0] == 1
    assert best[2][amb][0] == 2


def test_column_options_offer_at_most_five_later_ends_and_a_hidden_rest_beat():
    first = [ev(0, dia=5, base=Fr(n)) for n in range(1, 7)]       # six different ends after 0
    cols = [[0.0, first], [20.0, [ev(20, dia=5)]]]
    assert rhythm._column_options(cols, 1, [Fr(0)]) == [
        (Fr(1), 0), (Fr(2), 2), (Fr(3), 4), (Fr(4), 6), (Fr(5), 8), (Fr(1, 2), 2.5)]


def test_assign_voices_third_event_of_an_onset_prefers_voice_three_then_four():
    a, b = ev(0, dia=30, base=Fr(1, 2), onset=Fr(0)), ev(0, dia=20, base=Fr(1, 2), onset=Fr(0))
    c = ev(0, dia=10, base=Fr(1), onset=Fr(0))
    d, e, f = (ev(10, dia=dia, onset=Fr(1)) for dia in (30, 20, 10))
    out = rhythm.assign_voices([a, b, c, d, e, f])
    assert (out[a], out[b], out[c]) == (1, 2, 3)
    # d continues voice 3 (it ends exactly at 1); e takes free voice 2; f's order 3, 4, 2, 1 leaves voice 4
    assert (out[d], out[e], out[f]) == (3, 2, 4)


# ------------------------------------------------------------------ svg_score

def test_two_accents_heading_a_mulberry_span_keep_the_first_baseline_until_the_letter():
    dic = dictionary(a=(MUL, '´', 8.0, (0, -6, 0.2, 2)), b=(MUL, '¨', 8.0, (0, -6, 0.2, 2)),
                     c=(MUL, 'A', 8.0, (0, -6, 5, 2)))
    # the second accent sits a little lower than the first; only the letter below them sets the baseline
    pg = page('abc', [('a', 13, 40), ('b', 13.5, 41), ('c', 10, 47)], dic)
    sp = spans_of(pg)
    assert [s['text'] for s in sp] == ['´¨A']
    assert sp[0]['base'] == pytest.approx(47 / V.SY)
