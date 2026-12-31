"""Mutation step 13 of svg_lead: song_texts on a broken title, _row_votes' mismatch cost, _top and fix_case's loop."""
import collections
import sqlite3

import svg_lead as L


def test_song_texts_replaces_invalid_utf8_in_a_title(tmp_path, monkeypatch):
    from conftest import write_web_text
    from sjjrs import jwpub_align as ja
    real_connect = sqlite3.connect

    def connect(path):
        con = real_connect(':memory:')
        con.execute('create table Document (ChapterNumber integer, Title text)')
        con.execute("insert into Document values (152, cast(x'5469ff746c65' as text))")     # 'Ti', a stray 0xff, 'tle'
        return con
    monkeypatch.setattr(ja, 'extract_db', lambda path: ':memory:')
    monkeypatch.setattr(sqlite3, 'connect', connect)
    monkeypatch.setattr(L, 'DIRECTIONS', {'E': ''})
    write_web_text(tmp_path, 'E', 152, {4: 'a'})
    out = L.song_texts({'E': tmp_path / 'jwpub' / 'e.jwpub'}, numbers=[152])
    assert out[('E', 152)]['serif'] == '152Title###'


def test_row_votes_pairs_a_mismatch_cheaper_than_skipping_a_glyph_and_a_letter():
    # glyph 1 is known not to be 'x': pairing it with 'x' costs 1, skipping it and the letter 0.7 + 1.2
    votes = collections.defaultdict(collections.Counter)
    prior = {0: {'a'}, 1: {'z'}, 2: {'c'}}
    assert L._row_votes(['g0', 'g1', 'g2'], 'axc', {'g0': 0, 'g1': 1, 'g2': 2}, prior, {}, 10, votes)
    assert votes == {'g0': {'a': 1}, 'g1': {'x': 1}, 'g2': {'c': 1}}


def test_top_is_the_most_voted_character_and_the_first_counted_on_a_tie():
    assert L._top(collections.Counter('abbcc')) == ('b', 2)
    assert L._top(collections.Counter('cab')) == ('c', 1)
    assert L._labels_from_votes({'h1': collections.Counter('abb'), 'h2': collections.Counter('A')},
                                {'h1': 0, 'h2': 0}, 2) == {0: 'a'}
    hand, clusters = {}, {}
    entry = L._label_entry({}, 'h', 0, [], None, {'h': collections.Counter('ababab')}, clusters, hand)
    assert entry is None                        # 3 of 6 votes are below 80 %
    entry = L._label_entry({}, 'h', 0, [], None, {'h': collections.Counter('Qqqqqq')}, clusters, hand)
    assert entry == {'kind': 'text', 'char': 'q', 'src': 'text'}


def test_fix_case_goes_on_after_a_letter_without_a_reference_row():
    dic = {'lone': {'char': 'o', 'size': 10, 'src': 'text', 'kind': 'text', 'box': [0, -8, 5, 0], 'ext': 1},
           'ref': {'char': 'a', 'size': 10, 'src': 'text', 'kind': 'text', 'box': [0, -8, 5, 0], 'ext': 1},
           'o': {'char': 'o', 'size': 10, 'src': 'text', 'kind': 'text', 'box': [0, -8, 5, 0], 'ext': 1}}
    cat = {'uses': {'lone': [('H', 9, 0, 1.0)], 'ref': [('H', 1, 0, 5.0)], 'o': [('H', 1, 0, 5.0)]}}
    L.fix_case(cat, dic)
    assert [dic[h]['char'] for h in ('lone', 'o')] == ['o', 'O']
