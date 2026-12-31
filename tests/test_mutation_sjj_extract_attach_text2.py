"""Mutation-step 210 (second round): attach_text edge cases the first round did not pin."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X
import sjjpdf.lyrics
from test_mutation_sjj_extract_attach_text import (HW, ROW1, ROW2, ROW3, center, meas, mk_system, note_ev, run, word)


def lyr(e):
    return e.lyrics.get(1)


def test_no_systems_at_all():
    song = SimpleNamespace(number=1)
    assert X.attach_text([], [], [], song) == 0
    assert song.max_lines == 0


def test_a_single_row_system_before_a_three_row_one_is_not_shared(monkeypatch):
    calls = []
    monkeypatch.setattr(sjjpdf.lyrics, 'share_refrain_pickup', lambda tre, hw, nl: calls.append(nl))
    e1, e2 = note_ev(100, 0), note_ev(100, 0)
    s1 = mk_system(lyrics=[word('a', cx=center(e1))])
    s2 = mk_system(lyrics=[word('a', cx=center(e2), y=ROW1), word('b', cx=center(e2), y=ROW2),
                           word('c', cx=center(e2), y=ROW3)])
    run([(s1, [meas([e1])]), (s2, [meas([e2])])])
    assert calls == [3]
    assert e1.lyrics == {1: ('a', 'single')}


def test_rows_are_matched_with_two_decimal_y_values():
    e = note_ev(100, 0)
    run([(mk_system(lyrics=[word('a', cx=center(e), y=120.34)]), [meas([e])])])
    assert lyr(e) == ('a', 'single')


def test_words_starting_or_ending_with_x_keep_their_letters():
    e1, e2 = note_ev(100, 0), note_ev(150, 1)
    ws = [word('Xa', cx=center(e1)), word('bX', cx=center(e2))]
    run([(mk_system(lyrics=ws), [meas([e1, e2])])])
    assert (lyr(e1), lyr(e2)) == (('Xa', 'single'), ('bX', 'single'))


def test_equal_voice_notes_in_one_slot_keep_the_first():
    a, b = note_ev(100, 0), note_ev(104, 0)
    run([(mk_system(lyrics=[word('x', cx=center(a))]), [meas([a, b])])])
    assert lyr(a) == ('x', 'single')
    assert lyr(b) is None


@pytest.mark.parametrize('s', ['s', 'S'])
def test_elided_s_under_a_free_note_stays_unplaced(s):
    a, b = note_ev(100, 0), note_ev(150, 1)
    ws = [word('ne', cx=center(a)), word(s, cx=center(b), width=6)]
    run([(mk_system(lyrics=ws), [meas([a, b])])])
    assert lyr(a) == ('ne ' + s, 'single')
    assert lyr(b) is None


def wide_run(tokens, evs):
    run([(mk_system(lyrics=tokens), [meas(evs)])])


def flush_notes():
    first = note_ev(100 - HW / 2, 0)
    a = note_ev(200 - HW / 2, 1)          # centre ~200
    b = note_ev(201 - HW / 2, 2)          # one point further
    return first, a, b


def test_end_and_middle_syllables_are_flush_left_to_x0_plus_three():
    for last, syl in (('wide', 'end'), ('wide-', 'middle')):
        first, a, b = flush_notes()
        ws = [word('x', cx=100), word('-', cx=130, width=3), word(last, x0=197, width=60)]
        if syl == 'middle':
            ws[0] = word('x', cx=100)
        wide_run(ws, [first, a, b])
        assert lyr(a) == ('wide', syl)
        assert lyr(b) is None, syl


def test_skip_costs_31_so_crossing_both_words_in_is_not_always_better():
    n1 = note_ev(200, 0)
    ec = X.ev_center(n1, HW)
    n2 = note_ev(200 + 29.8, 1)
    ws = [X.Word('a', ec - 2, ec - 1, ROW1, 'W', 9.7), X.Word('b', ec - 0.5, ec + 0.5, ROW1, 'W', 9.7)]
    wide_run(ws, [n1, n2])
    assert lyr(n1) == ('a b', 'single')
    assert lyr(n2) is None


def test_the_nearer_note_wins():
    far, near = note_ev(200 - HW / 2, 0), note_ev(215 - HW / 2, 1)
    wide_run([word('x', cx=213)], [far, near])
    assert lyr(near) == ('x', 'single')
    assert lyr(far) is None


def test_a_note_after_the_placed_one_is_carried_over():
    n1, n2 = note_ev(100, 0), note_ev(300, 1)
    wide_run([word('x', cx=center(n1))], [n1, n2])
    assert lyr(n1) == ('x', 'single')
    assert lyr(n2) is None


def test_exact_ties_between_notes_prefer_the_later_note():
    n1, n2 = note_ev(100.0, 0), note_ev(116.0, 1)
    w = X.Word('x', 107.41, 115.41, ROW1, 'W', 9.7)
    assert abs(X.ev_center(n1, HW) - w.cx) == abs(X.ev_center(n2, HW) - w.cx)
    wide_run([w], [n1, n2])
    assert lyr(n2) == ('x', 'single')
    assert lyr(n1) is None


def test_exact_ties_between_words_keep_the_first_word_on_the_note():
    n = note_ev(100.0, 0)
    ec = X.ev_center(n, HW)
    a = X.Word('a', ec - 3, ec - 1, ROW1, 'W', 9.7)
    dash = X.Word('-', ec - 0.5, ec + 0.5, ROW1, 'W', 9.7)
    b = X.Word('b', ec + 1, ec + 3, ROW1, 'W', 9.7)
    assert abs(ec - a.cx) == abs(ec - b.cx)
    wide_run([a, dash, b], [n])
    assert lyr(n) == ('a b', 'begin')


def test_stack_consensus_gets_the_cost_function(monkeypatch):
    got = []
    monkeypatch.setattr(sjjpdf.lyrics, 'stack_consensus', lambda staged, cand, lcost: got.append(lcost))
    e = note_ev(100, 0)
    run([(mk_system(lyrics=[word('a', cx=center(e))]), [meas([e])])])
    (lcost,) = got
    tok = {'text': 'a', 'w': word('a', cx=center(e)), 'syl': 'single'}
    assert lcost(tok, e) == pytest.approx(0)
    assert lcost({**tok, 'text': 's'}, e) == float('inf')


def test_chords_and_texts_after_skipped_ones_are_still_handled():
    e = note_ev(100, 0)
    m = meas([e], 0, 200)
    s = mk_system(chords=[word('X1', cx=100, y=90), word('X3', cx=450, y=60), word('C', cx=center(e), y=60)],
                  texts=[word('above', x0=100, y=10, font='Mulberry', size=9),
                         word('(see)', x0=100, y=60, font='Mulberry', size=9),
                         word('big', x0=100, y=60, font='Mulberry', size=11.1),
                         word('1.', x0=50, y=60, font='Times', size=9),
                         word('ok', x0=100, y=60, font='Mulberry', size=9)])
    run([(s, [m])])
    assert [t for _, t in m.chords] == ['C']
    assert m.volta == ([1], 200)
    assert [t for _, _, t, _ in m.texts] == ['ok']


def test_text_exactly_on_the_system_top_belongs_to_it():
    e = note_ev(100, 0)
    m = meas([e], 0, 200)
    s = mk_system()
    s.page.texts = [word('top', x0=100, y=s.top, font='Mulberry', size=9)]
    run([(s, [m])])
    assert [t for _, _, t, _ in m.texts] == ['top']


def test_text_on_the_staff_middle_line_is_below():
    e = note_ev(100, 0)
    m = meas([e], 0, 200)
    s = mk_system()
    s.page.texts = [word('mid', x0=100, y=s.st[0].mid, font='Mulberry', size=9)]
    run([(s, [m])])
    assert [(t, p) for _, _, t, p in m.texts] == [('mid', 'below')]


def text_run(measures, texts):
    s = mk_system(texts=[word(t, x0=x0, y=60, font='Mulberry', size=9) for t, x0 in texts])
    run([(s, measures)])


def test_text_measure_bounds_and_fallbacks():
    m0, m1 = meas([note_ev(30, 0)], 0, 50), meas([note_ev(130, 0)], 100, 200)
    text_run([m0, m1], [('lo', 96.0), ('out', 95.5)])        # x0 + 1 = 97 is m1's left bound - 3; 96.5 is not
    assert [t for _, _, t, _ in m1.texts] == ['lo']
    assert [t for _, _, t, _ in m0.texts] == ['out']
    a, b, c = meas([note_ev(30, 0)], 0, 50), meas([note_ev(130, 0)], 100, 150), meas([note_ev(230, 0)], 200, 250)
    text_run([a, b, c], [('mid', 170.0), ('right', 400.0)])
    assert [t for _, _, t, _ in a.texts] == ['mid']
    assert [t for _, _, t, _ in c.texts] == ['right']
    zero = meas([note_ev(130, 0)], 100, 100)                # zero-width last measure: x0 == its x0 is not "after"
    first = meas([note_ev(30, 0)], 0, 50)
    text_run([first, zero], [('z', 100.0)])
    assert [t for _, _, t, _ in first.texts] == ['z']


def test_text_onset_is_taken_two_points_right_of_the_word_start():
    def onset(x0):
        m = meas([note_ev(100, 0), note_ev(300, 2)], 0, 400)
        text_run([m], [('t', x0)])
        return m.texts[0][1]
    boundary = 128.41                                          # (x - 103.41) / 50 = 0.5
    assert onset(boundary - 2 + 0.5) == Fr(1, 2)               # x = boundary + 0.5 -> rounds up
    assert onset(boundary - 2 - 0.5) == Fr(0)                  # x = boundary - 0.5 -> rounds down
    assert onset(boundary + 0.4 - 2) == Fr(1, 2)
    assert onset(boundary - 0.4 - 2) == Fr(0)
    assert onset(boundary - 0.9 - 2) == Fr(0)                  # +3 would give boundary + 0.1 -> up
    assert onset(boundary + 0.9 - 2) == Fr(1, 2)


def test_volta_line_left_edge_is_six_points_before_the_number():
    for x0, end in ((93.5, 300), (94.0, 300), (94.5, 180)):
        m = meas([note_ev(100, 0)], 0, 300)
        s = mk_system(texts=[word('1.', x0=x0, y=60, font='Times', size=9)], hlines=[X.Line(100, 50.5, 180, 50.5, 1.0)])
        run([(s, [m])])
        assert m.volta == ([1], end), x0


def test_a_placed_word_is_carried_over_empty_notes_to_the_next_word():
    n1, n2, n3 = note_ev(100, 0), note_ev(290, 1), note_ev(300, 2)
    ws = [word('a', cx=center(n1)), word('b', cx=center(n3))]
    wide_run(ws, [n1, n2, n3])
    assert (lyr(n1), lyr(n2), lyr(n3)) == (('a', 'single'), None, ('b', 'single'))
