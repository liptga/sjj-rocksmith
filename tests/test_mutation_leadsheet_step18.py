"""Mutation step 18: repair_tied, check_lengths, volta_marks, skeleton, section_labels of leadsheet.py."""
from fractions import Fraction as Fr

import leadsheet as LS


class _S:
    def __init__(self):
        self.number, self.log = 7, []


def _tied(base, **kw):
    e = LS.Ev(kw.pop('kind', 'note'), 12.4, 0, 'œ')
    e.tie_stop, e.base = kw.pop('tie_stop', True), Fr(base)
    e.dots, e.tuplet = kw.pop('dots', 0), kw.pop('tuplet', None)
    return e


def _bar(e, length):
    m = LS.Measure(0, 10, 0)
    m.ts_eff, m.events, m.length = (4, 4), [e], Fr(length)
    return m


def test_repair_tied_changes_only_a_plain_tied_note_and_logs_it():
    s = _S()
    e = _tied(Fr(5, 4))
    m = _bar(e, Fr(17, 4))
    LS.repair_tied(s, 4, m)
    assert e.base == 1
    assert m.length == 4
    assert s.log == ['song 7: measure 5: the tied note at x=12 is a quarter (printed without flag)']
    # each condition alone keeps the head as it is
    for kw in ({'kind': 'rest'}, {'tie_stop': False}, {'dots': 1}, {'tuplet': (3, 2)}, {'base': Fr(1, 4)}):
        s = _S()
        base = kw.pop('base', Fr(1))
        e = _tied(base, **kw)
        m = _bar(e, Fr(9, 2))
        LS.repair_tied(s, 0, m)
        assert e.base == base
        assert m.length == Fr(9, 2)
        assert s.log == [], kw


def _meas(length, system=0):
    m = LS.Measure(0, 1, system)
    m.ts_eff, m.length = (4, 4), Fr(length)
    return m


def test_check_lengths_logs_the_measure_and_system_and_pickup_needs_a_short_first():
    s = _S()
    s.measures = [_meas(4), _meas(3, 1), _meas(0, 2), _meas(3, 3), _meas(4)]
    LS.check_lengths(s)
    assert [m.ok for m in s.measures] == [True, False, False, False, True]
    assert s.log == ['song 7: measure 2 (system 2) has 3 quarters, a bar has 4',
                     'song 7: measure 3 (system 3) has 0 quarters, a bar has 4',
                     'song 7: measure 4 (system 4) has 3 quarters, a bar has 4']


def test_check_lengths_never_looks_past_the_last_measure():
    s = _S()
    s.measures = [_meas(4), _meas(2), _meas(3)]
    LS.check_lengths(s)
    assert [m.ok for m in s.measures] == [True, False, True]


def _g(ch, x, y=104.0, w=4.0):
    return (x, y, {'kind': 'text', 'char': ch, 'box': [0.0, -6.0, w, 0.0]})


def _vm(gl, x0=10.0, x1=40.0, y=100.0):
    return LS.volta_marks(gl, [(x0, x1, y)])


def test_volta_marks_vertical_window_is_exclusive():
    assert _vm([_g('1', 10.0, 102.0)]) == []
    assert _vm([_g('1', 10.0, 114.0)]) == []
    assert _vm([_g('1', 10.0, 103.0)]) == [([1], 10.0, 40.0)]


def test_volta_marks_horizontal_window_edges():
    assert _vm([_g('1', 10.0)]) == [([1], 10.0, 40.0)]          # x == x0 is in (kills x0 + 1)
    assert _vm([_g('1', 9.0)]) == [([1], 10.0, 40.0)]           # x == x0 - 1 is in
    assert _vm([_g('1', 8.5)]) == []                            # further left is out
    assert _vm([_g('1', 10.0), _g('2', 14.0)], x1=14.0) == [([12], 10.0, 14.0)]    # x == x1 is in


def test_volta_marks_sorts_by_x_only_and_keeps_ties_in_order():
    assert _vm([_g('2', 14.0), _g('1', 10.0)]) == [([12], 10.0, 40.0)]
    # equal x with different glyph dicts: a sort without key would compare the dicts and raise TypeError
    assert _vm([_g('1', 10.0), _g('2', 10.0)]) == [([12], 10.0, 40.0)]
    assert _vm([_g('2', 10.0), _g('1', 10.0)]) == [([21], 10.0, 40.0)]       # ties keep the input order


def test_volta_marks_first_glyph_and_gap_limits():
    assert _vm([_g('1', 15.0)]) == []                           # first glyph too far right
    assert _vm([_g('1', 14.0)]) == [([1], 10.0, 40.0)]          # exactly VOLTA_TEXT_DX is still near
    assert _vm([_g('1', 10.0), _g('2', 17.0)]) == [([12], 10.0, 40.0)]       # gap == VOLTA_GAP continues
    assert _vm([_g('1', 10.0), _g('2', 17.5)]) == [([1], 10.0, 40.0)]        # a bigger gap ends the number


def test_volta_marks_stop_at_the_first_non_number_glyph():
    assert _vm([_g('1', 10.0), _g('X', 14.0), _g('2', 18.0)]) == [([1], 10.0, 40.0)]
    assert _vm([_g('1', 10.0), _g('C', 14.0), _g('2', 18.0)]) == [([1], 10.0, 40.0)]
    assert _vm([_g('1', 10.0), _g('.', 14.0), _g(',', 17.0), _g('2', 20.0)]) == [([1, 2], 10.0, 40.0)]


def test_skeleton_keeps_only_unaccented_letters():
    assert LS.skeleton('Á b-1 Ő!') == 'abo'


def test_section_labels_nbsp_pid_and_length_limits():
    assert LS.section_labels({4: '(a\xa0b)'}) == ['A b']
    assert LS.section_labels({3: '(Refrén)', 4: '(Kórus)'}) == ['Kórus']
    assert LS.section_labels({5: '(' + 'a' * 20 + ')', 6: '(' + 'b' * 19 + ')'}) == ['B' + 'b' * 18]
