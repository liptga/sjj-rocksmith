"""Mutation-step 63: share_refrain_pickup, stack_consensus and takes_hyphen of tools/sjj_extract.py."""
import types

import sjj_extract as X


def _ev(x, **lyr):
    return types.SimpleNamespace(x=x, lyrics={int(k[1:]): v for k, v in lyr.items()})


def _l(t):
    return (t, 'single')


# ---------------------------------------------------------------- share_refrain_pickup

def test_refrain_pickup_only_verse_and_capital_checks():
    # verse 1's own row is a valid source (only verse 0 = the refrain row is not); 'Ab' starts a sentence
    a = _ev(0, v1=_l('id.'), v2=_l('don.'))
    c = _ev(20, v1=_l('Ab'))
    X.share_refrain_pickup([a, c], 0, 2)
    assert c.lyrics == {1: _l('Ab'), 2: _l('Ab')}
    a = _ev(0, v1=_l('id.'), v2=_l('don.'))
    r = _ev(20, v0=_l('A'))
    X.share_refrain_pickup([a, r], 0, 2)
    assert r.lyrics == {0: _l('A')}


def test_refrain_pickup_skipped_candidates_do_not_stop_the_scan():
    a = _ev(0, v1=_l('id.'), v2=_l('don.'))
    low = _ev(10, v2=_l('a'))
    c = _ev(20, v2=_l('A'))
    X.share_refrain_pickup([a, low, c], 0, 2)
    assert c.lyrics == {1: _l('A'), 2: _l('A')}
    assert low.lyrics == {2: _l('a')}


def test_refrain_pickup_needs_a_full_stop_in_every_other_verse():
    # the candidate's own verse is skipped, the other verse is still checked (and has no full stop)
    a = _ev(0, v1=_l('id.'), v2=_l('don'))
    c = _ev(20, v1=_l('A'))
    X.share_refrain_pickup([a, c], 0, 2)
    assert c.lyrics == {1: _l('A')}
    # a stop hidden behind a stray 'X' is no stop; no earlier text in a verse is no stop either
    a = _ev(0, v1=_l('id.X'), v2=_l('don.'))
    c = _ev(20, v2=_l('A'))
    X.share_refrain_pickup([a, c], 0, 2)
    assert c.lyrics == {2: _l('A')}
    c = _ev(20, v2=_l('A'))
    X.share_refrain_pickup([c], 0, 2)
    assert c.lyrics == {2: _l('A')}


def test_refrain_pickup_stop_characters():
    for q in ('”', '"'):
        a = _ev(0, v1=_l('id.' + q), v2=_l('don.'))
        c = _ev(20, v2=_l('A'))
        X.share_refrain_pickup([a, c], 0, 2)
        assert c.lyrics == {1: _l('A'), 2: _l('A')}, q
    a = _ev(0, v1=_l('id!'), v2=_l('don?'))
    c = _ev(20, v3=_l('A'))
    X.share_refrain_pickup([a, c], 0, 3)
    assert set(c.lyrics) == {1, 2, 3}
    for bad in ('id,', 'id'):
        a = _ev(0, v1=_l(bad), v2=_l('don.'))
        c = _ev(20, v2=_l('A'))
        X.share_refrain_pickup([a, c], 0, 2)
        assert c.lyrics == {2: _l('A')}


def test_refrain_pickup_later_candidates_are_still_handled():
    # an unshared first candidate does not end the scan
    a = _ev(0, v1=_l('id'), v2=_l('don.'))
    c1 = _ev(20, v2=_l('A'))
    m = _ev(30, v1=_l('so.'))
    c2 = _ev(40, v2=_l('A'))
    X.share_refrain_pickup([a, c1, m, c2], 0, 2)
    assert c1.lyrics == {2: _l('A')}
    assert set(c2.lyrics) == {1, 2}
    # nor does the end of a shared refrain run
    a = _ev(0, v1=_l('id.'), v2=_l('don.'))
    c1 = _ev(20, v2=_l('A'))
    e = _ev(30, v1=_l('x'), v2=_l('y'))
    f = _ev(40, v1=_l('z.'), v2=_l('w.'))
    c2 = _ev(50, v2=_l('A'))
    X.share_refrain_pickup([a, c1, e, f, c2], 0, 2)
    assert set(c1.lyrics) == {1, 2}
    assert set(c2.lyrics) == {1, 2}
    assert e.lyrics == {1: _l('x'), 2: _l('y')}


# ---------------------------------------------------------------- stack_consensus

def _word(x0, x1):
    return X.Word('w', x0, x1, 0.0)


def _tok(x0, x1, **cost):
    return {'w': _word(x0, x1), 'cost': cost}


def _note(name):
    return types.SimpleNamespace(name=name, voice=1, x=0)


def _lcost(t, e):
    return t['cost'].get(e.name, 99)


def _joins(w1, w2):
    """Verse 1's word (on p, best note) and verse 2's (on q): True if verse 2's moved to p, i.e. one column."""
    p, q = _note('p'), _note('q')
    staged = [(1, [_tok(*w1, p=0, q=40)], {0: p}), (2, [_tok(*w2, p=10, q=0)], {0: q})]
    X.stack_consensus(staged, [p, q], _lcost)
    return staged[1][2][0] is p


def test_column_geometry():
    assert _joins((100, 110), (100, 110))
    assert _joins((100, 150), (107, 157))          # start distance exactly STACK_DX
    assert not _joins((100, 150), (107.5, 157.5))
    assert not _joins((100, 150), (110, 160))      # far apart, though overlapping
    assert not _joins((100, 102), (105, 107))      # close starts, no overlap
    assert _joins((100, 110), (104, 114))          # overlap exactly 60 % of the shorter
    assert not _joins((100, 110), (106, 116))      # overlap 40 %
    # the shorter word's width is x1 - x0 (not x1 + x0), whichever of the two it is
    assert _joins((10, 14), (11, 40))
    assert _joins((10, 40), (11, 15))


def test_column_is_built_in_x_order_and_from_different_verses():
    # verse order differs from x order: the words must be sorted by x0 to find the columns
    p1, q1, p2, q2 = _note('p1'), _note('q1'), _note('p2'), _note('q2')
    staged = [(1, [_tok(100, 110, p1=0, q1=40), _tok(200, 210, p2=0, q2=40)], {0: p1, 1: p2}),
              (2, [_tok(100, 110, p1=10, q1=0), _tok(200, 210, p2=10, q2=0)], {0: q1, 1: q2})]
    X.stack_consensus(staged, [p1, q1, p2, q2], _lcost)
    assert staged[1][2] == {0: p1, 1: p2}
    # the column test compares verse numbers (not a token index) with the earlier members
    p, q = _note('p'), _note('q')
    staged = [(1, [_tok(500, 510), _tok(100, 110, p=0, q=40)], {1: p}), (2, [_tok(100, 110, p=10, q=0)], {0: q})]
    X.stack_consensus(staged, [p, q], _lcost)
    assert staged[1][2][0] is p
    # two words of one verse never share a column
    p, q, r = _note('p'), _note('q'), _note('r')
    staged = [(1, [_tok(100, 110, p=0, q=35), _tok(101, 111, p=5, q=20, r=5)], {0: p, 1: r}),
              (2, [_tok(100, 110, p=60, q=0)], {0: q})]
    X.stack_consensus(staged, [p, q, r], _lcost)
    assert staged[0][2] == {0: p, 1: r}


def test_columns_that_cannot_be_used_do_not_stop_the_scan():
    inf = float('inf')
    p, q, r, s = _note('p'), _note('q'), _note('r'), _note('s')
    # first column: every cost infinite -> left alone; second column is still done
    staged = [(1, [_tok(100, 110, p=inf, q=inf), _tok(200, 210, r=0, s=40)], {0: p, 1: r}),
              (2, [_tok(100, 110, p=5, q=5), _tok(200, 210, r=10, s=0)], {0: q, 1: s})]
    X.stack_consensus(staged, [p, q, r, s], _lcost)
    assert staged[1][2] == {0: q, 1: r}
    # first column: both words already on one note -> nothing to do; second column is still done
    p, p2, q2 = _note('p'), _note('p2'), _note('q2')
    staged = [(1, [_tok(100, 110), _tok(200, 210, p2=0, q2=40)], {0: p, 1: p2}),
              (2, [_tok(100, 110), _tok(200, 210, p2=10, q2=0)], {0: p, 1: q2})]
    X.stack_consensus(staged, [p, p2, q2], _lcost)
    assert staged[1][2] == {0: p, 1: p2}


def test_move_cost_limit_and_order():
    p, q, r, s = _note('p'), _note('q'), _note('r'), _note('s')
    staged = [(1, [_tok(100, 110, p=0, q=200, r=200, s=200)], {0: p}),
              (2, [_tok(100, 110, p=30, q=0)], {0: q}),       # cost 30: moves
              (3, [_tok(100, 110, p=31, r=0)], {0: r}),       # cost 31: stays
              (4, [_tok(100, 110, p=50, s=0)], {0: s})]       # cost 50: stays
    X.stack_consensus(staged, [p, q, r, s], _lcost)
    assert [st[2][0] for st in staged] == [p, p, r, s]
    # a move to a later note is allowed
    p, q = _note('p'), _note('q')
    staged = [(1, [_tok(100, 110, p=20, q=0)], {0: p}), (2, [_tok(100, 110, p=40, q=0)], {0: q})]
    X.stack_consensus(staged, [p, q], _lcost)
    assert staged[0][2][0] is q
    # ... but not onto the note of the verse's previous word ...
    p, q = _note('p'), _note('q')
    staged = [(1, [_tok(0, 5), _tok(100, 110, p=0, q=20)], {0: p, 1: q}), (2, [_tok(100, 110, p=0, q=40)], {0: p})]
    X.stack_consensus(staged, [p, q], _lcost)
    assert staged[0][2] == {0: p, 1: q}
    # ... nor onto the note of its next word
    p, q = _note('p'), _note('q')
    staged = [(1, [_tok(100, 110, p=20, q=0), _tok(500, 510)], {0: p, 1: q}), (2, [_tok(100, 110, p=40, q=0)], {0: q})]
    X.stack_consensus(staged, [p, q], _lcost)
    assert staged[0][2] == {0: p, 1: q}
