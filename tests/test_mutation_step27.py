"""Mutation step 27: build_m21 of leadsheet.py (text expressions, first-measure padding, volta brackets, part offset)."""
from fractions import Fraction as Fr

from music21 import expressions, spanner

from test_mutation_step24_26 import build, ev, measure, measures_of


def brackets(sc):
    return list(sc.parts[0].getElementsByClass(spanner.RepeatBracket))


def test_texts_sit_on_the_nearest_event_above():
    m = measure(0, [ev('note', 10), ev('note', 100)], texts=[(95, 'rit.'), (12, 'a tempo')])
    m2 = measure(0, texts=[(50, 'x')])
    _, sc = build([m, m2])
    mm = measures_of(sc)
    t = sorted((x.content, float(x.offset), x.placement) for x in mm[0].getElementsByClass(expressions.TextExpression))
    assert t == [('a tempo', 0.0, 'above'), ('rit.', 1.0, 'above')]
    t2 = list(mm[1].getElementsByClass(expressions.TextExpression))
    assert [(x.content, x.offset, x.placement) for x in t2] == [('x', 0, 'above')]


def test_first_measure_padding_only_for_a_short_first_measure_with_events():
    def short(**kw):
        m = measure(0, [ev('note', 1)], **kw)
        m.length = Fr(3)
        return m
    full = measure(0, [ev('note', 1)])
    empty = measure(0)
    empty.length = Fr(3)
    _, sc = build([short(), short(), full])
    assert [m.paddingLeft for m in measures_of(sc)] == [1.0, 0.0, 0.0]
    _, sc = build([full, short()])
    assert [m.paddingLeft for m in measures_of(sc)] == [0.0, 0.0]
    _, sc = build([empty])
    assert measures_of(sc)[0].paddingLeft == 0.0


def test_volta_bracket_spans_the_measures_under_it():
    ms = [measure(0, volta=(['1'], 250), x0=0), measure(0, x0=100), measure(0, x0=246.5), measure(0, x0=247),
          measure(1, x0=0)]
    _, sc = build(ms)
    mm = measures_of(sc)
    br = brackets(sc)
    assert len(br) == 1
    assert br[0].number == '1'
    assert br[0].offset == 0
    assert br[0].getSpannedElements() == mm[:3]
    assert sc.parts[0].offset == 0
    assert sc.parts[0] is sc.parts[0].sites.getSitesByClass('Score')[0].parts[0]


def test_volta_brackets_follow_a_plain_measure_and_stop_at_the_next_volta():
    ms = [measure(0, x0=0), measure(0, volta=([1, 2], 1000), x0=100), measure(0, x0=200),
          measure(0, volta=([3], 1000), x0=300), measure(0, x0=400)]
    _, sc = build(ms)
    mm = measures_of(sc)
    br = brackets(sc)
    assert [b.number for b in br] == ['1, 2', '3']
    assert br[0].getSpannedElements() == mm[1:3]
    assert br[1].getSpannedElements() == mm[3:5]
