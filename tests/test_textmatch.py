import pytest

from sjjrs import textmatch as VA


def test_fold_strips_accents_case_and_punctuation():
    assert VA.fold('Jehovától!') == 'jehovatol'
    assert VA.fold('A-B,') == 'ab'


def test_join_syllables_merges_a_doubled_digraph_hyphenation():
    # "messze" (far) hyphenates as "mesz-sze": a digraph is never split, so a geminated "sz" is printed in
    # full on both sides of the break - naive concatenation would duplicate it ("meszsze").
    assert VA.join_syllables('mesz', 'sze') == 'messze'
    assert VA.join_syllables('Mesz', 'sze') == 'Messze'            # the first syllable's own case is kept


def test_join_syllables_is_a_plain_concatenation_without_a_shared_digraph():
    assert VA.join_syllables('la0', 'la1') == 'la0la1'
    assert VA.join_syllables('vasz', 'ta') == 'vaszta'             # 'vasz' ends in 'sz', but 'ta' does not
                                                                     # start with it - no false match


def test_verse_words_reassembles_syllables_into_whole_words(song):
    words = VA.verse_words(song, 1)
    texts = [w[2] for w in words]
    assert texts == ['la00', 'la01', 'la02', 'la03', 'sz0sz1sz2', 'sz3', 'la20', 'la21', 'la22', 'la23',
                     'la30', 'la31', 'la32', 'la33']
    assert words[0][0] == 0
    assert words[0][1] == 1                 # first word: one quarter
    assert words[4][0] == 4
    assert words[4][1] == 7                 # the 3-syllable word spans 3 quarters


def _seg(text):
    return {'text': text}


def test_match_segments_to_words_recovers_contiguous_ranges(song):
    words = VA.verse_words(song, 1)
    segments = [_seg('la00 la01'), _seg('la02 la03 sz0sz1sz2 sz3'), _seg('la20 la21 la22 la23')]
    out = VA.match_segments_to_words(words, segments)
    assert out[0] == (0, 1)
    assert out[1] == (2, 5)
    assert out[2] == (6, 9)


def test_match_segments_to_words_tolerates_a_misread_word(song):
    # word-level matching needs an exact token match; a single misread word (O/0) only costs that one
    # word at the matched range's edge, it does not break the match of the rest of the segment.
    words = VA.verse_words(song, 1)
    segments = [_seg('la0O la01')]                                # 'la0O' instead of 'la00' (O/0 slip)
    out = VA.match_segments_to_words(words, segments)
    assert out[0] == (1, 1)


def test_match_segments_to_words_blank_segment_is_unmatched(song):
    words = VA.verse_words(song, 1)
    out = VA.match_segments_to_words(words, [_seg('')])
    assert out == [None]



def test_normalize_words_drops_verse_number_dehyphenates_and_strips_punctuation():
    assert VA.normalize_words('1. mesz-sze, hagy-lak!') == ['messze', 'hagylak']
    assert VA.normalize_words('alma – fa') == ['alma', 'fa']      # an en dash is a word boundary
    assert VA.normalize_words('a​b c d') == ['a', 'b', 'c', 'd']
    assert VA.normalize_words('- , .') == []


def test_match_paragraph_with_borrow_returns_the_original_match_when_it_already_fits(song):
    words = VA.verse_words(song, 1)
    orig = (float(words[0][0]), float(words[1][1]), 'la00 la01')
    got = VA.match_paragraph_with_borrow(song, 1, words, 'la00 la01', 0, 100, orig=orig)
    assert got == orig + (False,)


def test_a_borrowed_word_that_starts_with_an_own_fragment_is_matched_whatever_the_hash_seed(song, monkeypatch):
    # song 141: verse 2 has only "cso" printed under the note where verse 1 has the whole "csoda."; the two start at
    # the same time, and their order used to be the order of a set, which changes with the hash seed of the run
    # (without the tie-break this test fails under about half of the seeds, e.g. PYTHONHASHSEED=0)
    own = [(0.0, 1.0, 'az'), (1.0, 2.0, 'életünk'), (2.0, 3.0, 'cso')]
    monkeypatch.setattr(VA, 'verse_words', lambda s, v: [(2.0, 4.0, 'csoda.')])
    got = VA.match_paragraph_with_borrow(song, 2, own, 'az életünk csoda.', 0, 100, orig=(0.0, 2.0, 'az életünk'))
    assert got == (0.0, 4.0, 'az életünk csoda.', True)


def test_match_paragraph_with_borrow_without_a_match_is_none(song):
    words = VA.verse_words(song, 1)
    assert VA.match_paragraph_with_borrow(song, 1, words, 'zzz yyy', 0, 100) is None


# ------------------------------------------------------------------------------------------- borrowing and details

from types import SimpleNamespace  # noqa: E402


def fake_song(texts, n_verses):
    """texts: {(start, verse): (text, syllabic)}; every event lasts one quarter."""
    starts = sorted({s for s, _ in texts})
    events = [SimpleNamespace(start=float(s), end=float(s) + 1.0, key=s) for s in starts]
    return SimpleNamespace(n_verses=n_verses, rh_events=events, line_verses=lambda: None,
                           verse_text=lambda ev, v, lv: texts.get((ev.key, v)))


def test_verse_words_skip_notes_without_text_and_drop_a_trailing_hyphen():
    song = fake_song({(0, 1): ('a-', 'begin'), (1, 1): ('b', 'end'), (3, 1): ('c', 'single'), (4, 1): ('-', 'single')},
                     1)
    song.rh_events.insert(2, SimpleNamespace(start=2.0, end=3.0, key=2))          # a note with no syllable
    assert VA.verse_words(song, 1) == [(0.0, 2.0, 'ab'), (3.0, 4.0, 'c')]


def test_a_refrain_engraved_once_is_borrowed_from_the_sibling_verse():
    song = fake_song({(0, 1): ('a1', 'single'), (1, 1): ('b1', 'single'), (2, 1): ('r1', 'single'),
                      (3, 1): ('r2', 'single'),
                      (0, 2): ('a2', 'single'), (1, 2): ('b2', 'single')}, 2)
    words = VA.verse_words(song, 2)
    assert VA.match_paragraph_with_borrow(song, 2, words, 'a2 b2 r1 r2', 2.0, 10.0) == (
        0.0, 4.0, 'a2 b2 r1 r2', True)
    # the window decides which sibling words may be spliced in: nothing in it, nothing borrowed
    assert VA.match_paragraph_with_borrow(song, 2, words, 'a2 b2 r1 r2', 10.0, 20.0) is None
    got = VA.match_paragraph_with_borrow(song, 2, words, 'a2 b2 r1 r2', 10.0, 20.0, orig=(0.0, 2.0, 'a2 b2'))
    assert got == (0.0, 2.0, 'a2 b2', False)                      # the original match is the safe answer


def test_a_window_edge_word_is_included_and_one_outside_is_not():
    song = fake_song({(0, 1): ('a1', 'single'), (1, 1): ('r1', 'single'), (2, 1): ('r2', 'single'),
                      (0, 2): ('a2', 'single')}, 2)
    words = VA.verse_words(song, 2)
    assert VA.match_paragraph_with_borrow(song, 2, words, 'a2 r1 r2', 1.0, 3.0)[3] is True      # q_lo is inclusive
    assert VA.match_paragraph_with_borrow(song, 2, words, 'a2 r1 r2', 1.5, 3.0, orig=(0.0, 1.0, 'a2')) == (
        0.0, 1.0, 'a2', False)                                                                    # r1 lies before it
    assert VA.match_paragraph_with_borrow(song, 2, words, 'a2 r1 r2', 0.0, 2.0, orig=(0.0, 1.0, 'a2')) == (
        0.0, 1.0, 'a2', False)                                                                    # q_hi is exclusive


def test_a_borrowed_whole_word_replaces_the_own_fragment_of_it():
    # verse 1 sings "fedd-het-len," over three notes; verse 2 prints only the last syllable "len," itself
    song = fake_song({(0, 1): ('fedd-', 'begin'), (1, 1): ('het-', 'middle'), (2, 1): ('len,', 'end'),
                      (2, 2): ('len,', 'single')}, 2)
    words = VA.verse_words(song, 2)
    assert words == [(2.0, 3.0, 'len,')]
    got = VA.match_paragraph_with_borrow(song, 2, words, 'feddhetlen,', 0.0, 10.0)
    assert got == (0.0, 3.0, 'feddhetlen,', True)


def test_verse_words_skips_a_hyphen_only_note_in_the_middle_not_just_at_the_end():
    # a note whose text is pure hyphens (e.g. a melisma dash) rstrips to '' and must be SKIPPED, not stop
    # the whole scan - the word after it ('c') still has to come out as its own word.
    song = fake_song({(0, 1): ('a-', 'begin'), (1, 1): ('b', 'end'), (3, 1): ('-', 'single'),
                      (4, 1): ('c', 'single')}, 1)
    assert VA.verse_words(song, 1) == [(0.0, 2.0, 'ab'), (4.0, 5.0, 'c')]


def test_verse_words_flushes_a_word_left_unterminated_at_the_end_of_the_verse():
    # the verse ends mid-word (every syllable is 'begin'/'middle', never 'end'/'single'): the pending
    # word must still be emitted, not silently dropped.
    song = fake_song({(0, 1): ('a-', 'begin'), (1, 1): ('b-', 'middle'), (2, 1): ('c', 'middle')}, 1)
    assert VA.verse_words(song, 1) == [(0.0, 3.0, 'abc')]


def test_normalize_words_keeps_hyphenated_words_with_a_digit_prefix_clean():
    assert VA.normalize_words('12) - te-szt') == ['teszt']
    assert VA.normalize_words('a  b') == ['a', 'b']


# ------------------------------------------------------------------ split words, repeated lines, repeated paragraphs

def _words(*texts):
    return [(float(i), float(i) + 1, t) for i, t in enumerate(texts)]


def _segs(*texts):
    return [{'text': t} for t in texts]


def test_merge_split_words_joins_two_score_words_that_spell_a_printed_word():
    S, first, last = VA.merge_split_words(['mind', 'ujja', 'teszem'], [0, 1, 2], {'mind', 'ujjateszem'})
    assert S == ['mind', 'ujjateszem']
    assert first == [0, 1]
    assert last == [0, 2]
    # nothing to merge: both words are printed as they are, or they belong to the same entry
    assert VA.merge_split_words(['a', 'b'], [0, 1], {'a', 'b', 'ab'})[0] == ['a', 'b']
    assert VA.merge_split_words(['a', 'b'], [0, 0], {'ab'})[0] == ['a', 'b']


def test_match_segments_matches_a_printed_word_the_engraver_split():
    words = _words('Most', 'újjá', 'írom!', 'így')
    assert VA.match_segments_to_words(words, _segs('„Most újjáírom!”', 'így')) == [(0, 2), (3, 3)]


def test_in_order_keeps_the_largest_consistent_set():
    assert VA.in_order([(10, 12), (0, 2), (3, 4), None, (5, 6)]) == {1, 2, 4}
    assert VA.in_order([None, None]) == set()
    # the chain is on STARTS, not full containment: an earlier range that overlaps a later one (its end
    # reaches past the later one's start) still chains with it, as long as its own start comes first.
    assert VA.in_order([(0, 10), (5, 7)]) == {0, 1}
    # two equal starts cannot both be in a strictly increasing chain - only the first-seen one is kept.
    assert VA.in_order([(5, 6), (5, 8)]) == {0}
    assert VA.in_order([(3, 4), (1, 5)]) == {0}


def test_match_segments_puts_a_repeated_line_at_its_own_place():
    # "la lo" is sung three times; the whole-verse alignment gives the paragraph after the second one the first occurrence
    words = _words('la', 'lo', 'x', 'la', 'lo', 'y', 'la', 'lo', 'z')
    segs = _segs('la lo', 'x', 'la lo', 'y', 'la lo', 'z')
    assert VA.match_segments_to_words(words, segs) == [(0, 1), (2, 2), (3, 4), (5, 5), (6, 7), (8, 8)]


def test_match_segments_finds_the_second_of_two_identical_paragraphs():
    words = _words('a', 'b', 'nu', 'vi', 'nu', 'vi')
    assert VA.match_segments_to_words(words, _segs('a b', 'nu vi', 'nu vi')) == [(0, 1), (2, 3), (4, 5)]


def test_repair_order_leaves_unmatched_text_unmatched():
    words = _words('a', 'b')
    assert VA.match_segments_to_words(words, _segs('a', 'q', 'b')) == [(0, 0), None, (1, 1)]


def test_a_borrow_prefers_the_window_over_an_earlier_identical_refrain():
    # "r1 r2" is sung at q 0-2 (verse 1 and 2 alike) and again at q 10-12, where verse 2 has no text of its own
    song = fake_song({(0, 1): ('r1', 'single'), (1, 1): ('r2', 'single'), (0, 2): ('r1', 'single'), (1, 2): ('r2', 'single'),
                      (10, 1): ('r1', 'single'), (11, 1): ('r2', 'single')}, 2)
    words = VA.verse_words(song, 2)
    assert VA.match_paragraph_with_borrow(song, 2, words, 'r1 r2', 9.0, 13.0)[:2] == (10.0, 12.0)


def test_a_borrow_never_takes_an_identical_line_far_from_the_window():
    # the plain match of the paragraph at q 10 is not word for word the printed text ("r1 r2" is printed "r1r2"), an exact copy of
    # the printed text exists at q 0-2: it is not accepted, the plain match stays
    song = fake_song({(0, 1): ('r1r2', 'single'), (0, 2): ('r1r2', 'single'), (10, 1): ('r1', 'single'), (11, 1): ('r2', 'single'),
                      (10, 2): ('r1', 'single'), (11, 2): ('r2', 'single')}, 2)
    words = VA.verse_words(song, 2)
    got = VA.match_paragraph_with_borrow(song, 2, words, 'r1r2', 9.0, 13.0, orig=(10.0, 12.0, 'r1 r2'))
    assert got == (10.0, 12.0, 'r1 r2', False)


# ------------------------------------------------------------------------------------------- repair_order directly

def test_repair_order_recovers_a_missing_segment_from_the_gap_between_its_neighbours():
    # fabricate a raw alignment where the middle segment was lost even though its own words ('r1','r2')
    # sit, unclaimed, right between its two correctly placed neighbours: repair_order must find them.
    words = _words('a', 'r1', 'r2', 'b')
    segments = _segs('a', 'r1 r2', 'b')
    assert VA.repair_order(words, segments, [(0, 0), None, (3, 3)]) == [(0, 0), (1, 2), (3, 3)]


def test_repair_order_fixes_two_independent_gaps_in_one_pass():
    words = _words('r1', 'r2', 'x', 'r1', 'r2', 'y')
    segments = _segs('r1 r2', 'x', 'r1 r2', 'y')
    # segment 0 was wrongly given the SECOND occurrence of the refrain, segment 2 (its sibling further
    # down) was left with nothing at all - each gap is repaired on its own, with its own lo/hi window.
    got = VA.repair_order(words, segments, [(3, 4), (2, 2), None, (5, 5)])
    assert got == [(0, 1), (2, 2), (3, 4), (5, 5)]


def test_repair_order_redoes_the_previous_identical_paragraph_together_with_the_broken_one():
    # the refrain is sung twice; the raw alignment gave BOTH occurrences to the first paragraph (the
    # second, identical paragraph has nothing) - texts[a-1] == texts[i] must pull the first paragraph
    # back into the redo too, so the pair is re-matched together and lands on its own two occurrences.
    words = _words('r1', 'r2', 'x', 'r1', 'r2')
    segments = _segs('r1 r2', 'r1 r2')
    assert VA.repair_order(words, segments, [(3, 4), None]) == [(0, 1), (3, 4)]


def test_normalize_words_joins_after_an_empty_first_part():
    assert VA.normalize_words('-ab') == ['ab']


def test_verse_words_strips_only_hyphens_from_the_end():
    song = fake_song({(0, 1): ('aX-', 'single')}, 1)
    assert VA.verse_words(song, 1) == [(0.0, 1.0, 'aX')]


def test_match_segments_repairs_by_default_and_not_when_asked_not_to():
    words = _words('a', 'b', 'b', 'a', 'b', 'a', 'b', 'a', 'a')
    segs = _segs('b b b', 'a a a a', 'a a a a')
    assert VA.match_segments_to_words(words, segs, repair=False) == [(1, 2), (3, 8), None]
    assert VA.match_segments_to_words(words, segs) == [(1, 2), (7, 8), None]
    assert VA.match_segments_to_words(words, segs, True) == [(1, 2), (7, 8), None]


def test_match_segments_segment_without_text_key_is_unmatched():
    assert VA.match_segments_to_words(_words('xxxx', 'a'), [dict()]) == [None]


def test_merge_split_words_boundary_cases():
    # the pair is not at the start; the neighbour before it shares the first word's owner
    assert VA.merge_split_words(['x', 'a', 'b'], [0, 0, 1], {'ab'})[0] == ['x', 'ab']
    # one part printed on its own, the other not: still merged; judged by the pair, not by its left neighbour
    assert VA.merge_split_words(['c', 'a', 'b'], [0, 1, 2], {'ab', 'a', 'c'})[0] == ['c', 'ab']
    # a merge consumes exactly two tokens
    S, first, last = VA.merge_split_words(['a', 'b', 'c'], [0, 1, 2], {'ab', 'c'})
    assert S == ['ab', 'c']
    assert first == [0, 2]
    assert last == [1, 2]




# ---------------------------------------------------------------- repair_order: run boundaries and redo window (mutation step 174)

def test_repair_order_segments_without_text_are_never_treated_as_identical_paragraphs():
    words = _words('a', 'b')
    assert VA.repair_order(words, [{}, {}], [(0, 0), None]) == [(0, 0), None]


def test_repair_order_redoes_a_whole_run_of_broken_segments_together():
    words = _words('a', 'b', 'a', 'b', 'a', 'b')
    segs = _segs('a b', 'a b', 'a b')
    assert VA.repair_order(words, segs, [None, None, None]) == [(0, 1), (2, 3), (4, 5)]
    # a run of two at the end
    assert VA.repair_order(_words('a', 'b', 'a', 'b'), _segs('a b', 'a b'), [None, None]) == [(0, 1), (2, 3)]


def test_repair_order_does_not_pull_a_consistent_neighbour_into_the_redo():
    # the consistent segment after the run (wrongly placed, but "in order") bounds the window: nothing is left before it
    assert VA.repair_order(_words('a', 'b', 'a'), _segs('a', 'a'), [None, (0, 0)]) == [None, (0, 0)]
    assert VA.repair_order(_words('a', 'b', 'a'), _segs('a', 'b', 'a'), [None, None, (0, 0)]) == [None, None, (0, 0)]


def test_repair_order_window_is_bounded_by_the_next_consistent_segment_start():
    # 'a' is only printed after the consistent segment: it is not found in the window before it
    assert VA.repair_order(_words('b', 'a'), _segs('a', 'b'), [None, (0, 0)]) == [None, (0, 0)]
    # the bound is the START of the next range, not its end
    assert VA.repair_order(_words('a', 'a'), _segs('a', 'a a'), [None, (0, 1)]) == [None, (0, 1)]


def test_repair_order_does_not_pull_in_a_previous_segment_of_other_text():
    # the previous consistent segment is not identical: only the broken one is redone, after it
    assert VA.repair_order(_words('a', 'b', 'a'), _segs('a', 'b'), [(2, 2), None]) == [(2, 2), None]
    # the segment two before is different from the broken one: the identical one right before it is redone with it
    words = _words('x', 'r1', 'r2', 'r1', 'r2')
    assert VA.repair_order(words, _segs('x', 'r1 r2', 'r1 r2'), [(0, 0), (3, 4), None]) == [(0, 0), (1, 2), (3, 4)]


def test_repair_order_matches_after_the_last_consistent_segment_before_it_only():
    # the broken segment starts after the consistent one before it, not at the earlier broken segment's guess
    words = _words('a', 'b', 'b')
    assert VA.repair_order(words, _segs('a', 'b', 'b'), [None, (1, 1), None]) == [(0, 0), (1, 1), (2, 2)]


def test_repair_order_keeps_a_wrong_range_when_there_is_no_room_to_redo_it():
    assert VA.repair_order(_words('a', 'b', 'c', 'd', 'e'), _segs('a', 'b'), [(3, 4), (2, 2)]) == [(3, 4), (2, 2)]


def test_repair_order_extra_segment_after_the_window_does_not_steal_its_words():
    words = _words('a', 'b', 'a', 'b')
    assert VA.repair_order(words, _segs('b', 'a b'), [None, (2, 3)]) == [(1, 1), (2, 3)]


# ------------------------------------------------------------------------------------------- borrow: mutation step 175

def _borrow(song, verse, text, q_lo, q_hi, orig=None):
    return VA.match_paragraph_with_borrow(song, verse, VA.verse_words(song, verse), text, q_lo, q_hi, orig)


def test_a_borrowed_match_ends_with_its_last_word_not_one_more():
    song = fake_song({(0, 2): ('a2', 'single'), (2, 1): ('r1', 'single'), (3, 1): ('r2', 'single')}, 2)
    assert _borrow(song, 2, 'a2 r1', 2.0, 10.0) == (0.0, 3.0, 'a2 r1', True)


def test_only_the_verses_one_to_n_verses_other_than_this_one_are_borrowed_from():
    own = {(0, 2): ('a2', 'single')}
    for other in (0, 3):                                       # there is no verse 0 and no verse n_verses + 1
        song = fake_song({**own, (2, other): ('r1', 'single')}, 2)
        assert _borrow(song, 2, 'a2 r1', 2.0, 10.0) is None
    song = fake_song({**own, (2, 1): ('r1', 'single')}, 2)
    assert _borrow(song, 2, 'a2 r1', 2.0, 10.0) == (0.0, 3.0, 'a2 r1', True)


def test_a_borrowed_word_drops_only_a_text_fragment_of_a_word_that_contains_it():
    # fragment of the containing word, containing span starting at the same time: dropped (nothing else left to match)
    song = fake_song({(0, 1): ('ab-', 'begin'), (1, 1): ('c', 'end'), (0, 2): ('bc', 'single')}, 2)
    assert _borrow(song, 2, 'bc', 0.0, 10.0) is None
    # ... ending at the same time: dropped, so the match is not split by it
    song = fake_song({(0, 1): ('fedd-', 'begin'), (1, 1): ('het-', 'middle'), (2, 1): ('len,', 'end'),
                      (2, 2): ('len,', 'single'), (3, 2): ('x', 'single')}, 2)
    assert _borrow(song, 2, 'feddhetlen, x', 0.0, 10.0) == (0.0, 4.0, 'feddhetlen, x', True)
    # the very same span with a fragment text is no containment: both stay
    song = fake_song({(0, 1): ('feddhetlen,', 'single'), (0, 2): ('len,', 'single')}, 2)
    assert _borrow(song, 2, 'len,', 0.0, 10.0) == (0.0, 1.0, 'len,', True)
    # a fragment text that is merely somewhere else in time stays
    song = fake_song({(0, 1): ('fedd-', 'begin'), (1, 1): ('hetlen,', 'end'),
                      (5, 2): ('len,', 'single'), (6, 2): ('z', 'single')}, 2)
    assert _borrow(song, 2, 'feddhetlen, len,', 0.0, 10.0) == (0.0, 6.0, 'feddhetlen, len,', True)
    # a word overlapping the start of the container, not nested in it, stays
    song = fake_song({(1, 1): ('fedd-', 'begin'), (2, 1): ('hetlen,', 'end'),
                      (0, 2): ('le-', 'begin'), (1, 2): ('n,', 'end')}, 2)
    assert _borrow(song, 2, 'len, feddhetlen,', 0.0, 10.0) == (0.0, 3.0, 'len, feddhetlen,', True)
    # an unrelated word nested in the time of another stays, and the words are kept in order of their start
    song = fake_song({(0, 2): ('a-', 'begin'), (1, 2): ('b-', 'middle'), (2, 2): ('c', 'end'), (1, 1): ('s', 'single')}, 2)
    assert _borrow(song, 2, 'abc s', 0.0, 10.0) == (0.0, 2.0, 'abc s', True)


def test_the_window_pass_includes_a_word_touching_its_lower_edge_but_not_one_starting_at_the_upper_edge():
    # q_lo: the own r1 ends exactly where the window starts and belongs to the match (not the earlier r1 r2)
    song = fake_song({(0, 2): ('r1', 'single'), (1, 2): ('r2', 'single'), (8, 2): ('r1', 'single'),
                      (9, 1): ('r2', 'single')}, 2)
    assert _borrow(song, 2, 'r1 r2', 9.0, 13.0) == (8.0, 10.0, 'r1 r2', True)
    # q_hi: a word that starts before it but ends after it is in the window
    song = fake_song({(0, 2): ('r1', 'single'), (1, 2): ('r2', 'single'), (9, 1): ('r1', 'single'),
                      (10, 2): ('r2', 'single')}, 2)
    assert _borrow(song, 2, 'r1 r2', 9.0, 10.5) == (9.0, 11.0, 'r1 r2', True)
    # ... a word starting exactly at it is not (the whole-verse pass then finds only the earlier occurrence)
    assert _borrow(song, 2, 'r1 r2', 9.0, 10.0) is None


def test_a_whole_verse_match_must_reach_into_the_window_with_both_ends_strictly():
    song = fake_song({(0, 2): ('a2', 'single'), (5, 1): ('zz', 'single')}, 2)
    assert _borrow(song, 2, 'a2', 1.0, 10.0) is None            # ends exactly at q_lo
    assert _borrow(song, 2, 'a2', 0.5, 10.0) == (0.0, 1.0, 'a2', True)
    song = fake_song({(3, 2): ('a2', 'single'), (1, 1): ('zz', 'single')}, 2)
    assert _borrow(song, 2, 'a2', 0.0, 3.0) is None             # starts exactly at q_hi
    assert _borrow(song, 2, 'a2', 0.0, 3.5) == (3.0, 4.0, 'a2', True)


def test_blocks_to_ranges_matches_a_popular_token_that_is_not_next_to_an_anchor():
    # 'la' occurs 200 times (popular for difflib's autojunk); it must still be matched after 'y'
    O = ['y', 'z'] + ['la'] * 200
    assert list(VA._blocks_to_ranges(['y', 'la'], [0, 1], [0, 1], O, [(0, 202)])) == [(0, 1)]


def test_merge_split_words_walks_past_the_second_token_without_merging():
    S, first, last = VA.merge_split_words(['a', 'b', 'c', 'd'], [0, 1, 2, 3], set())
    assert S == ['a', 'b', 'c', 'd']
    assert first == [0, 1, 2, 3]
    assert last == [0, 1, 2, 3]


def test_a_sibling_word_starting_exactly_at_q_hi_is_not_borrowed():
    song = fake_song({(0, 2): ('a2', 'single'), (1, 1): ('r1', 'single'), (2, 1): ('r2', 'single')}, 2)
    assert _borrow(song, 2, 'a2 r1 r2', 0.0, 2.0) is None             # r2 starts at q_hi: outside the window
    assert _borrow(song, 2, 'a2 r1 r2', 0.0, 2.5) == (0.0, 3.0, 'a2 r1 r2', True)
