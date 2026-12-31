"""Mutation step 77: the bookkeeping, counting and accent search of svg_score.learn_dictionary."""
import collections
from types import SimpleNamespace

import pytest

import svg_score as V

FONT = 'WtKnollTextMedium01uaaAO'
FAM = 'WtKnollTextMedium'
SZ = 10.00004                      # round(SZ, 4) == 10.0, round(SZ, 5) == 10.00004
LO = 0.9 * SZ * V.SX               # horizontal reach of an accent
HI = 1.3 * SZ * V.SY               # vertical reach of an accent


def run(monkeypatch, pairs, glyphs, dic=None, songs=None, svgs=None, calls=None):
    """learn_dictionary with the PDF / SVG / matching faked: `pairs` is what match_page returns for every page."""
    logged = []

    def fake_match(chars, gl, taken):
        if calls is not None:
            calls.append((chars, gl, taken))
        taken.update(id(g) for _, g in pairs)
        return None, list(pairs), 0

    def fake_parse(text):
        if calls is not None:
            calls.append(('parse', text))
        return {'glyphs': glyphs}

    monkeypatch.setattr(V, 'pdf_chars', lambda page: ('chars', page))
    monkeypatch.setattr(V, 'parse_svg', fake_parse)
    monkeypatch.setattr(V, 'match_page', fake_match)
    songs = songs or [SimpleNamespace(number=1, pages=[0])]
    out = V.learn_dictionary('H', {0: 'p0', 1: 'p1'}, songs, svgs or {1: 'svg1'}, dic=dic, log=logged.append)
    return out, logged


def ch(c, x=100.0, y=200.0, bb=None, f=FONT):
    return (f, c, SZ, x, y, bb or (x + 0.123456, y - 7.000049, x + 5.0, y + 2.0))


REL = (0.1235, -7.0, 5.0, 2.0)


def test_learn_dictionary_passes_the_right_things_on_and_skips_songs_without_svg(monkeypatch):
    calls = []
    mine = collections.defaultdict(collections.Counter)
    songs = [SimpleNamespace(number=2, pages=[0]), SimpleNamespace(number=1, pages=[0, 1])]
    glyphs = [('ha', 1.0, 2.0)]
    out, _ = run(monkeypatch, [(ch('a'), glyphs[0])], glyphs, dic=mine, songs=songs, calls=calls)
    assert out is mine
    assert mine['ha']                                  # song 2 has no svg: skipped, song 1 learned
    assert calls[0] == ('parse', 'svg1')
    matches = [c for c in calls if c[0] != 'parse']
    assert [c[0] for c in matches] == [('chars', 'p0'), ('chars', 'p1')]
    assert all(c[1] is glyphs and isinstance(c[2], set) for c in matches)
    assert matches[0][2] is matches[1][2]                              # one `taken` set per song
    # without a dictionary a fresh one is made
    fresh, _ = run(monkeypatch, [(ch('a'), glyphs[0])], glyphs)
    assert isinstance(fresh, collections.defaultdict)
    assert fresh['ha'] is not None


def test_learn_dictionary_counts_plain_readings_with_rounded_keys(monkeypatch):
    g1, g2 = ('ha', 1.0, 2.0), ('ha', 3.0, 4.0)
    out, _ = run(monkeypatch, [(ch('a'), g1), (ch('a'), g2)], [g1, g2])
    assert dict(out['ha']) == {(FAM, 'a', 10.0, REL): 2}


def test_learn_dictionary_composed_letters_accents_counts_and_fallback(monkeypatch):
    glyphs_a = [('ho', 100.0, 200.0), ('hb', 99.0, 188.0), ('hc', 101.0, 189.0), ('ha', 105.0, 190.0)]
    glyph_b = ('ho', 500.0, 200.0)
    acc_b = ('hc', 501.0, 189.0)
    c1, c2 = ('hq', 900.0, 200.0), ('hq', 950.0, 200.0)               # letters without any accent glyph
    glyphs = [c1, c2] + glyphs_a + [glyph_b, acc_b]
    pairs = [(ch('ö'), c1), (ch('ö'), c2), (ch('ö'), glyphs_a[0]), (ch('ö', x=500.0), glyph_b)]
    out, logged = run(monkeypatch, pairs, glyphs)
    assert dict(out['hq']) == {(FAM, 'ö', 10.0, REL): 2}              # precomposed fallback, counted twice
    assert dict(out['ho']) == {(FAM, 'o', 10.0, REL): 2}
    # the nearest accent glyph (by |dx| + |dy|) is chosen: hc, not the first or the smallest one
    assert dict(out['hc']) == {(FAM, '¨', 10.0, (0.0, -7.227, 0.199, 1.94)): 2}
    assert 'hb' not in out
    assert 'ha' not in out
    assert len(logged) == 1
    assert logged[0].startswith('H 1: 2 SVG glyphs')      # 8 glyphs, 6 taken (4 letters, 2 accents)


def test_learn_dictionary_an_accent_glyph_is_used_once(monkeypatch):
    letter_a, letter_b, acc = ('ho', 100.0, 200.0), ('ho', 108.0, 200.0), ('hc', 101.0, 189.0)
    out, logged = run(monkeypatch, [(ch('ö'), letter_a), (ch('ö', x=108.0), letter_b)], [letter_a, letter_b, acc])
    assert dict(out['ho']) == {(FAM, 'o', 10.0, REL): 1, (FAM, 'ö', 10.0, REL): 1}
    assert list(out['hc']) == [(FAM, '¨', 10.0, (0.0, -7.227, 0.199, 1.94))]
    assert logged == []                                                # all three glyphs are taken


@pytest.mark.parametrize('gy, ax, ay, taken_cand, found', [
    (50.0, LO * 0.999, 49.0, False, True),
    (50.0, -LO * 0.999, 49.0, False, True),
    (50.0, 0.0, 49.5, False, True),                                    # 0.5 above: inside (0, HI)
    (HI, 0.0, HI * 0.001, False, True),
    (50.0, LO, 49.0, False, False),                                    # exactly on the horizontal limit
    (50.0, LO * 1.001, 49.0, False, False),                            # just beyond it
    (50.0, 0.0, 50.0, False, False),                                   # same height: not above
    (50.0, 0.0, 51.0, False, False),                                   # below
    (HI, 0.0, 0.0, False, False),                                      # exactly on the vertical limit
    (HI * 1.001, 0.0, 0.0, False, False),                              # just beyond it
    (50.0, 0.0, 49.0, True, False),                                    # already taken by another character
])
def test_learn_dictionary_accent_window(monkeypatch, gy, ax, ay, taken_cand, found):
    letter, cand = ('ho', 0.0, gy), ('hacc', ax, ay)
    pairs = [(ch('ö', x=0.0, y=0.0), letter)]
    if taken_cand:
        pairs.append((ch('a', x=0.0, y=0.0), cand))
    out, _ = run(monkeypatch, pairs, [letter, cand])
    assert ('hacc' in out and any(k[1] == '¨' for k in out['hacc'])) is found
    assert any(k[1] == ('o' if found else 'ö') for k in out['ho'])
