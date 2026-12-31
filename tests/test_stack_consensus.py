"""Stacked verse words sit on one note (sjj_extract.stack_consensus)."""
from types import SimpleNamespace

import sjj_extract as X


def word(x0, x1):
    return X.Word('w', x0, x1, 0.0)


def tok(x0, x1):
    return {'w': word(x0, x1), 'text': 'w', 'syl': 'single'}


def event(x, voice=1):
    return SimpleNamespace(x=x, voice=voice)


def lcost(t, e):
    """The distance of the word's centre to the note, +3 for a second voice, like attach_text's own cost."""
    return abs(e.x - t['w'].cx) + (0 if e.voice == 1 else 3)


def test_a_long_word_follows_the_shorter_words_of_its_column():
    # song 24 of the English edition: "stands" / "news" start at the same x under the half note (voice 1, x=300);
    # the long word's centre is nearer to the second voice's quarter note (x=348), so it was placed there alone
    half, low = event(300), event(348, voice=2)
    cand = [half, low]
    v1, v2 = [tok(300, 345)], [tok(300, 335)]
    staged = [(1, v1, {0: low}), (2, v2, {0: half})]
    X.stack_consensus(staged, cand, lcost)
    assert staged[0][2][0] is half
    assert staged[1][2][0] is half


def test_the_note_with_the_lowest_total_cost_wins():
    a, b = event(100), event(112)
    cand = [a, b]
    staged = [(1, [tok(98, 110)], {0: a}), (2, [tok(100, 112)], {0: b}), (3, [tok(99, 111)], {0: a})]
    X.stack_consensus(staged, cand, lcost)
    assert all(put[0] is a for _, _, put in staged)


def test_words_that_do_not_share_a_column_are_left_alone():
    a, b = event(100), event(140)
    staged = [(1, [tok(95, 108)], {0: a}), (2, [tok(135, 148)], {0: b})]
    X.stack_consensus(staged, [a, b], lcost)
    assert staged[0][2][0] is a
    assert staged[1][2][0] is b


def test_a_move_that_would_break_the_order_of_the_verse_is_not_made():
    a, b, c = event(100), event(120), event(140)
    # verse 1 has a word on b and one on c; verse 2's word stands over the first and is already on a: moving
    # verse 1's first word onto a would be fine, moving the second onto a is not (it must stay after the first)
    toks1 = [tok(98, 110), tok(118, 130)]
    staged = [(1, toks1, {0: a, 1: c}), (2, [tok(118, 130)], {0: b})]
    X.stack_consensus(staged, [a, b, c], lcost)
    assert staged[0][2] == {0: a, 1: b} or staged[0][2] == {0: a, 1: c}
    xs = [e.x for e in (staged[0][2][0], staged[0][2][1])]
    assert xs == sorted(xs)
    assert xs[0] < xs[1]


def test_words_without_a_note_or_too_far_are_ignored():
    a = event(100)
    staged = [(1, [tok(0, 10)], {}), (2, [tok(100, 110)], {0: a})]
    X.stack_consensus(staged, [a], lcost)
    assert staged[1][2][0] is a
    X.stack_consensus([], [a], lcost)


def test_a_hyphen_continues_a_word_that_ends_in_a_letter_or_an_elision_apostrophe():
    assert X.takes_hyphen('ew’')
    assert X.takes_hyphen("ew'")
    assert X.takes_hyphen('ma')
    assert not X.takes_hyphen('')
    assert not X.takes_hyphen('ma,')
    assert not X.takes_hyphen('3')
