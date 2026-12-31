"""Mutation step 09: the small helpers of tools/sjjpdf/lyrics.py, pinned directly, and one attach_text case."""
from types import SimpleNamespace

from sjjpdf import lyrics as L
from test_mutation_sjj_extract_attach_text import center, meas, mk_system, note_ev, run, word


def member(verse, x0, x1=None):
    return (verse, 0, {'w': SimpleNamespace(x0=x0, x1=x0 + 20 if x1 is None else x1)})


def test_stack_columns_keeps_only_columns_of_two_or_more_words():
    # two words of the same verse never share a column: no column at all, not two one-word ones
    assert L._stack_columns([member(1, 0), member(1, 100)]) == []
    assert L._stack_columns([member(1, 0)]) == []
    a, b, c = member(1, 0), member(2, 1), member(1, 100)
    assert L._stack_columns([a, b, c]) == [[a, b]]


def test_strip_fused_hyphens():
    assert L._strip_fused_hyphens('ab') == ('ab', False, False)
    assert L._strip_fused_hyphens('-ab-') == ('ab', True, True)
    assert L._strip_fused_hyphens('–ab–') == ('ab', False, False)
    # a lone hyphen / dash is not "a word with a fused hyphen": it stays as it is
    assert L._strip_fused_hyphens('-') == ('-', False, False)
    assert L._strip_fused_hyphens('–') == ('–', False, False)


def test_pending_hyphen_of_an_unknown_verse_is_false():
    assert L._pending_hyphen_of(2, {1: True}) is False
    assert L._pending_hyphen_of(1, {1: True}) is True


def test_fill_placement_table_shape_and_choices():
    tok = {'text': 'a'}
    assert L._fill_placement_table([tok], ['n'], lambda t, e: 100) == [[None, None], ['skip', 'skip']]
    assert L._fill_placement_table([tok], ['n'], lambda t, e: 0) == [[None, None], ['skip', 'put']]


def test_group_by_verse_puts_each_word_on_its_own_row():
    words = [SimpleNamespace(y=10.0), SimpleNamespace(y=10.5), SimpleNamespace(y=10.54)]
    by = L._group_by_verse(words, [[10.0], [10.5]], {0: 1, 1: 2})
    assert by == {1: [words[0]], 2: [words[1], words[2]]}


def test_note_centres_use_the_treble_staff_head_width():
    # the bass staff's head width must not move the note centres the lyrics are matched against
    left, right = note_ev(75, 0), note_ev(100, 1)
    s = mk_system(lyrics=[word('a', cx=center(right))])
    s.st[1].hw = 60.0
    run([(s, [meas([left, right])])])
    assert (left.lyrics, right.lyrics) == ({}, {1: ('a', 'single')})
