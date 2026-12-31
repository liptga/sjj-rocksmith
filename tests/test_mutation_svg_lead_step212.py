"""Mutation step 212: font-independent tests of svg_lead (the older tests in test_svg_lead.py skip without Carlito).

The TrueType font of `raster_char` is replaced by Pillow's bundled default font, the jwpub reading by fakes, and the heavy
steps of `learn` by recorders."""
import collections
import json
import sqlite3

import numpy as np
import pytest

import svg_lead as L
import svg_score as V
from sjjrs import sourcecache

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def square(x0, y0, x1, y1):
    return f'M{x0},{y0}L{x1},{y0}L{x1},{y1}L{x0},{y1}Z'


def svg_of(glyphs, lines=()):
    ids = {}
    for d, x, y in glyphs:
        ids.setdefault(d, f's{len(ids)}')
    syms = ''.join(f'<symbol id="{i}"><path d="{d}"/></symbol>' for d, i in ids.items())
    uses = ''.join(f'<use xlink:href="#{ids[d]}" x="{x}" y="{y}"/>' for d, x, y in glyphs)
    paths = ''.join(f'<path d="M{x0},{y}L{x1},{y}" class="c1"/>' for y, x0, x1 in lines)
    return (f'<svg {NS} width="100%" viewBox="0 0 400 300"><style type="text/css">'
            f'.c1{{fill:none;stroke-width:.4;stroke:#000}}</style><defs>{syms}</defs>{uses}{paths}</svg>')


LINES = [(10, 5, 300), (14, 5, 300), (18, 5, 300), (22, 5, 300), (26, 5, 300)]


def bm_of(d):
    return L.raster_outline(d)[0]


# ------------------------------------------------------------------------------------------------ build_catalogue

def test_build_catalogue_over_languages_and_songs(monkeypatch):
    a, b = square(0, 0, 4, -6), square(0, 0, 6, -6)
    svgs = {'H': {152: svg_of([(a, 10, 20), (b, 30, 20)], LINES), 153: svg_of([(a, 5, 7)])},
            'E': {152: svg_of([(a, 11, 21)]), 153: svg_of([(b, 6, 8)], LINES)}}
    monkeypatch.setattr(V, 'jwpub_svgs', lambda path: svgs[path])
    cat = L.build_catalogue({'H': 'H', 'E': 'E'}, numbers=[152, 153])
    ha, hb = V.shape_hash(a), V.shape_hash(b)
    assert cat['shapes'] == {ha: a, hb: b}
    assert cat['uses'] == {ha: [['H', 152, 10.0, 20.0], ['H', 153, 5.0, 7.0], ['E', 152, 11.0, 21.0]],
                           hb: [['H', 152, 30.0, 20.0], ['E', 153, 6.0, 8.0]]}
    assert cat['bands'] == {('H', 152): [(10, 26, 5, 300)], ('H', 153): [], ('E', 152): [], ('E', 153): [(10, 26, 5, 300)]}
    assert sorted((c['members'], c['uses']) for c in cat['clusters']) == sorted([([ha], 3), ([hb], 2)])


def test_build_catalogue_default_numbers_are_the_lead_sheets(monkeypatch):
    seen = []

    class Svgs(dict):
        def __getitem__(self, n):
            seen.append(n)
            return svg_of([(square(0, 0, 1, -1), 1, 1)])

    monkeypatch.setattr(V, 'jwpub_svgs', lambda path: Svgs())
    cat = L.build_catalogue({'H': 'x'})
    assert seen == [n for n in range(152, 165) for _ in (0, 1)]        # read_shapes and staff_bands each ask for the SVG
    assert sorted(k[1] for k in cat['bands']) == list(range(152, 165))


# ------------------------------------------------------------------------------------------------------------ rows

def test_rows_groups_by_language_song_and_rounded_baseline():
    uses = {f'h{i}': [['H', 152, 10.0 * i, 50.04 + (0.0 if i % 2 else 0.0)]] for i in range(6)}
    uses['x'] = [['E', 152, 1.0, 50.0], ['H', 153, 1.0, 50.0]]
    uses['late'] = [['H', 152, 5.0, 50.0]]
    r = L.rows(uses)
    assert r == {('H', 152, 50.0): ['h0', 'late', 'h1', 'h2', 'h3', 'h4', 'h5']}


def test_rows_minimum_number_of_glyphs():
    uses = {f'h{i}': [['H', 1, float(i), 7.0]] for i in range(5)}
    assert L.rows(uses) == {}
    assert L.rows(uses, min_glyphs=5) == {('H', 1, 7.0): ['h0', 'h1', 'h2', 'h3', 'h4']}
    uses['h5'] = [['H', 1, 9.0, 7.0]]
    assert L.rows(uses) == {('H', 1, 7.0): ['h0', 'h1', 'h2', 'h3', 'h4', 'h5']}
    assert L.rows({'a': [['H', 1, 0.0, 7.04]], 'b': [['H', 1, 1.0, 7.06]]}, min_glyphs=1) == {('H', 1, 7.0): ['a'], ('H', 1, 7.1): ['b']}


# -------------------------------------------------------------------------------------------------------- raster_char

@pytest.fixture
def default_font(monkeypatch):
    from PIL import ImageFont
    font = ImageFont.load_default(L.EM)
    calls = []

    def truetype(path, size, **kw):
        calls.append((path, size))
        return font

    monkeypatch.setattr('PIL.ImageFont.truetype', truetype)
    return font, calls


def ground_truth(font, ch):
    from PIL import Image, ImageDraw
    im = Image.new('L', (700, 700), 0)
    ImageDraw.Draw(im).text((100, 400), ch, font=font, fill=255, anchor='ls')
    ys, xs = np.nonzero(np.asarray(im) > 127)
    ink = ((xs.min() - 100) / L.EM, (ys.min() - 400) / L.EM, (xs.max() + 1 - 100) / L.EM, (ys.max() + 1 - 400) / L.EM)
    return ink, (xs.max() + 1 - xs.min()) / (ys.max() + 1 - ys.min())


def test_raster_char_measures_the_ink_and_scales_the_bitmap(default_font, tmp_path):
    font, calls = default_font
    path = tmp_path / 'f.ttf'
    for ch in 'gxl':
        bm, asp, adv, ink = L.raster_char(path, ch)
        ref_ink, ref_asp = ground_truth(font, ch)
        assert calls[-1] == (str(path), L.EM)
        assert asp == pytest.approx(ref_asp, abs=1e-9)
        assert adv == font.getlength(ch) / L.EM
        assert ink == pytest.approx(ref_ink, abs=1e-9)
        assert isinstance(ink, tuple)
        assert bm.shape == (L.RES, L.RES)
        assert bm.dtype == bool
        ys, xs = np.nonzero(bm)
        assert ys.min() >= 4
        assert xs.min() >= 4
        assert ys.max() < L.RES - 4
        assert xs.max() < L.RES - 4
        assert max(ys.max() - ys.min(), xs.max() - xs.min()) + 1 >= L.RES - 8 - 1
        assert min(ys.min(), xs.min()) == 4 or min(ys.min(), xs.min()) == 5
    bm, asp, adv, ink = L.raster_char(path, 'g', res=32)
    assert bm.shape == (32, 32)
    ys, xs = np.nonzero(bm)
    assert max(ys.max() - ys.min(), xs.max() - xs.min()) + 1 >= 32 - 8 - 1
    assert ys.max() < 28
    assert xs.max() < 28
    assert ink[1] < 0 < ink[3]                      # the g has a descender


def test_raster_char_of_a_blank_character_is_none(default_font, tmp_path):
    assert L.raster_char(tmp_path / 'f.ttf', ' ') is None


# ------------------------------------------------------------------------------------------------------ candidates

def test_candidates_rasterise_every_char_of_every_font(monkeypatch):
    two = np.zeros((8, 8), bool)
    two[0, 0] = two[5, 5] = True
    one = np.zeros((8, 8), bool)
    one[2:4, 2:4] = True
    calls = []

    def fake(path, ch):
        calls.append((path, ch))
        return None if ch == 'z' else ((two if ch == 'i' else one), 1.5, 0.5, (0, 0, 1, 1))

    monkeypatch.setattr(L, 'raster_char', fake)
    monkeypatch.setattr(L, 'FONT_DIR', L.Path('/fonts'))
    out = L.candidates({'A': 'a.ttf', 'B': 'b.ttf'}, 'izo')
    assert calls == [(L.Path('/fonts/a.ttf'), 'i'), (L.Path('/fonts/a.ttf'), 'z'), (L.Path('/fonts/a.ttf'), 'o'),
                     (L.Path('/fonts/b.ttf'), 'i'), (L.Path('/fonts/b.ttf'), 'z'), (L.Path('/fonts/b.ttf'), 'o')]
    assert [(n, c) for n, c, r in out] == [('A', 'i'), ('A', 'o'), ('B', 'i'), ('B', 'o')]
    assert [r[4] for n, c, r in out] == [2, 1, 2, 1]
    assert out[0][2][0] is two
    assert out[0][2][1:4] == (1.5, 0.5, (0, 0, 1, 1))
    assert len(out[0][2]) == 5


def test_candidates_default_to_the_module_fonts_and_chars(monkeypatch):
    calls = []
    monkeypatch.setattr(L, 'raster_char', lambda path, ch: calls.append((path.name, ch)))
    monkeypatch.setattr(L, 'FONTS', {'A': 'a.ttf'})
    monkeypatch.setattr(L, 'CHARS', 'qr')
    assert L.candidates() == []
    assert calls == [('a.ttf', 'q'), ('a.ttf', 'r')]
    calls.clear()
    L.candidates({'B': 'b.ttf'})
    assert calls == [('b.ttf', 'q'), ('b.ttf', 'r')]
    calls.clear()
    L.candidates(None, 'w')
    assert calls == [('a.ttf', 'w')]


# -------------------------------------------------------------------------------------------------- guess_clusters

def test_guess_clusters_ranks_by_iou_filters_by_aspect_and_parts_and_cuts_at_top():
    sq = square(0, 0, 4, -4)
    bm = bm_of(sq)
    ring = bm_of(square(0, 0, 4, -4) + square(1, -1, 3, -3))
    two = bm_of(square(0, 0, 2, -4) + square(3, 0, 5, -4))
    cat = {'shapes': {'s': sq}, 'clusters': [{'members': ['s'], 'uses': 1}]}
    # (name, ch, (bitmap, aspect, advance, box, ink areas))
    cands = [('F', 'a', (bm, 1.0, 0, 0, 1)), ('F', 'b', (ring, 1.0, 0, 0, 1)), ('G', 'a', (bm, 0.7, 0, 0, 1)),
             ('G', 'c', (bm, 0.6, 0, 0, 1)), ('G', 'd', (bm, 1.0, 0, 0, 2)), ('H', 'e', (two, 1.0, 0, 0, 2)),
             ('G', 'f', (bm, 1.4, 0, 0, 1)), ('G', 'g', (bm, 1.5, 0, 0, 1))]
    [g] = L.guess_clusters(cat, cands)
    assert [(n, c) for v, n, c in g] == [('G', 'g'), ('G', 'f'), ('G', 'a'), ('F', 'a'), ('F', 'b')]
    assert g[0][0] == 1.0 == g[3][0]
    assert g[4][0] < 1.0
    # a more specific order: equal iou sorts by name then char, descending
    cands = [('A', 'x', (bm, 1.0, 0, 0, 1)), ('B', 'x', (bm, 1.0, 0, 0, 1)), ('B', 'y', (bm, 1.0, 0, 0, 1))]
    assert [(n, c) for v, n, c in L.guess_clusters(cat, cands)[0]] == [('B', 'y'), ('B', 'x'), ('A', 'x')]


def test_guess_clusters_aspect_rules_for_thin_shapes_and_top_count():
    thin = square(0, 0, 1, -20)
    bm = bm_of(thin)
    cat = {'shapes': {'t': thin, 'u': square(0, 0, 4, -4)}, 'clusters': [{'members': ['t'], 'uses': 1}, {'members': ['u', 't'], 'uses': 2}]}
    cands = [('F', 'a', (bm, 0.14, 0, 0, 1)), ('F', 'b', (bm, 0.16, 0, 0, 1)), ('F', 'c', (bm, 0.05, 0, 0, 1)),
             ('F', 'd', (bm, 0.07, 0, 0, 1)), ('F', 'e', (bm, 0.065, 0, 0, 1))]
    first, second = L.guess_clusters(cat, cands)
    assert sorted(c for v, n, c in first) == ['a', 'c', 'd', 'e']
    assert len(second) == 0 or all(abs(1.0 - 0.14) > 0 for v, n, c in second)
    many = [('F', chr(97 + i), (bm, 0.05, 0, 0, 1)) for i in range(9)]
    assert len(L.guess_clusters(cat, many)[0]) == 6
    assert len(L.guess_clusters(cat, many, top=2)[0]) == 2
    assert L.guess_clusters({'shapes': {}, 'clusters': []}, many) == []


# ----------------------------------------------------------------------------------------------------- song_texts

class FakeJa:
    """The jwpub side of song_texts: only the unencrypted Document titles; the paragraphs come from the web-text cache."""
    def __init__(self):
        self.closed = []
        self.paths = []

    def extract_db(self, path):
        self.paths.append(path)
        return ':memory:'


def _fake_titles(monkeypatch, fake):
    from sjjrs import jwpub_align as ja
    real_connect = sqlite3.connect
    cons = fake.closed

    def connect(path):
        con = real_connect(':memory:')
        con.execute('create table Document (ChapterNumber integer, Title text)')
        for n in range(152, 170):
            con.execute('insert into Document values (?, ?)', (n, f'Ti-tle! {n}'))
        cons.append(con)
        return con
    monkeypatch.setattr(ja, 'extract_db', fake.extract_db)
    monkeypatch.setattr(sqlite3, 'connect', connect)


PARAS = {1: 'zz', 2: 'bb', 3: 'Ps. 12:3', 4: 'Ab, c-d (e)! 5 ä', 7: 'x„Y’ &q'}


def test_song_texts_builds_the_lyric_and_serif_text_of_every_song(tmp_path, monkeypatch):
    from conftest import write_web_text
    fake = FakeJa()
    _fake_titles(monkeypatch, fake)
    for lang in 'HE':
        for n in (152, 153):
            write_web_text(tmp_path, lang, n, PARAS)
    monkeypatch.setattr(L, 'DIRECTIONS', {'H': 'Re-frén 1. x', 'E': 'Ch;or'})
    jws = {'H': tmp_path / 'jwpub' / 'h.jwpub', 'E': tmp_path / 'jwpub' / 'e.jwpub'}
    out = L.song_texts(jws, numbers=[153, 152])
    lyr = 'Ab,cd(e)!5äx„Y’&q'
    assert out == {('H', 153): {'lyric': lyr + '#Refrén1.x#', 'serif': '153Title153#Ps123#Refrén1.x#'},
                   ('H', 152): {'lyric': lyr + '#Refrén1.x#', 'serif': '152Title152#Ps123#Refrén1.x#'},
                   ('E', 153): {'lyric': lyr + '#Ch;or#', 'serif': '153Title153#Ps123#Ch;or#'},
                   ('E', 152): {'lyric': lyr + '#Ch;or#', 'serif': '152Title152#Ps123#Ch;or#'}}
    assert fake.paths == list(jws.values())
    for con in fake.closed:
        with pytest.raises(sqlite3.ProgrammingError):
            con.execute('select 1')


def test_song_texts_default_songs_and_explicit_data_root(tmp_path, monkeypatch):
    from conftest import write_web_text
    fake = FakeJa()
    _fake_titles(monkeypatch, fake)
    for n in range(152, 165):
        write_web_text(tmp_path / 'root', 'E', n, {4: 'a'})
    monkeypatch.setattr(L, 'DIRECTIONS', {'E': ''})
    out = L.song_texts({'E': tmp_path / 'else' / 'e.jwpub'}, data=tmp_path / 'root')
    assert sorted(n for _, n in out) == list(range(152, 165))
    assert out[('E', 152)] == {'lyric': 'a##', 'serif': '152Title152###'}


def test_song_texts_without_the_cache_file_names_the_text_step(tmp_path, monkeypatch):
    fake = FakeJa()
    _fake_titles(monkeypatch, fake)
    with pytest.raises(FileNotFoundError, match='--from-step text --to-step text'):
        L.song_texts({'E': tmp_path / 'jwpub' / 'e.jwpub'}, numbers=[152])
    with pytest.raises(sqlite3.ProgrammingError):
        fake.closed[0].execute('select 1')


# ---------------------------------------------------------------------------------------------------- read_labels

def mk(rows_spec, glyph_clusters):
    """cat of clusters 0.. (one hash per cluster, named after the letter) and rows {y: [hash]} in H/152."""
    names = list(glyph_clusters)
    cat = {'clusters': [{'members': [h], 'uses': 1} for h in names], 'uses': collections.defaultdict(list)}
    for y, hs in rows_spec.items():
        for x, h in enumerate(hs):
            cat['uses'][h].append(['H', 152, float(x), float(y)])
    return cat


def guess(font, ch, v=1.0):
    return [(v, font, ch)]


def test_read_labels_lines_up_a_row_with_the_lyrics_and_counts_votes():
    cat = mk({50: list('abcabc')}, ['a', 'b', 'c'])
    guesses = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c')]
    texts = {('H', 152): {'lyric': 'ZZ#AbcAbc#', 'serif': 'zzzzzz'}}
    logs = []
    votes, label = L.read_labels(cat, texts, guesses, log=logs.append)
    assert label == {0: 'a', 1: 'b', 2: 'c'}
    assert {h: dict(c) for h, c in votes.items()} == {'a': {'A': 2}, 'b': {'b': 2}, 'c': {'c': 2}}
    assert logs == [f'round {r}: 1 of 1 rows lined up, 3 clusters labelled' for r in range(4)]
    logs.clear()
    L.read_labels(cat, texts, guesses, rounds=2, log=logs.append)
    assert len(logs) == 2


def test_read_labels_prints_by_default_and_returns_plain_dict(capsys):
    cat = mk({50: list('abcabc')}, ['a', 'b', 'c'])
    guesses = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c')]
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, guesses, rounds=1)
    assert type(votes) is dict
    assert 'round 0: 1 of 1 rows lined up, 3 clusters labelled' in capsys.readouterr().out


def test_read_labels_serif_rows_use_the_serif_text_and_a_tie_goes_to_sans():
    cat = mk({50: list('abcabc'), 60: list('abcabc')}, ['a', 'b', 'c'])
    serif = [guess('Serif', 'a'), guess('Serif', 'b'), guess('Serif', 'c')]
    texts = {('H', 152): {'lyric': 'xxxxxx', 'serif': 'abcabc'}}
    votes, label = L.read_labels(cat, texts, serif, log=lambda *a: None)
    assert label == {0: 'a', 1: 'b', 2: 'c'}
    assert votes['a']['a'] == 4
    mixed = [guess('Serif', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c')]       # 2 sans : 1 serif -> lyric
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': 'xxxxxx'}}, mixed, log=lambda *a: None)
    assert label == {0: 'a', 1: 'b', 2: 'c'}
    tie = [guess('Serif', 'a'), guess('Carlito', 'b'), []]
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': 'xxxxxx'}}, tie, log=lambda *a: None)
    assert label[0] == 'a'
    assert label[1] == 'b'


def test_read_labels_row_must_line_up_and_votes_must_reach_the_minimum():
    cat = mk({50: list('abcabc'), 60: list('abcabd')}, ['a', 'b', 'c', 'd'])
    guesses = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c'), guess('Carlito', 'd')]
    logs = []
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, guesses, rounds=1, log=logs.append)
    # row 2 ('d' at the end) costs 0.7 / 6 per skipped glyph: lines up too, but d has no vote
    assert 'd' not in votes
    assert 3 not in label
    assert logs == ['round 0: 2 of 2 rows lined up, 3 clusters labelled']
    assert votes['a']['a'] == 4
    # a row that does not fit the text at all is left out
    bad = [guess('Carlito', 'x')] * 4
    logs.clear()
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, bad, rounds=1, log=logs.append)
    assert votes == {}
    assert label == {}
    assert logs == ['round 0: 0 of 2 rows lined up, 0 clusters labelled']
    logs.clear()
    L.read_labels(cat, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, bad, rounds=1, max_cost=2.0, log=logs.append)
    assert logs == ['round 0: 2 of 2 rows lined up, 0 clusters labelled']
    # min_votes
    cat1 = mk({50: list('abcabc')}, ['a', 'b', 'c'])
    g3 = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c')]
    assert L.read_labels(cat1, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, g3, min_votes=3, log=lambda *a: None)[1] == {}
    assert len(L.read_labels(cat1, {('H', 152): {'lyric': 'abcabc', 'serif': ''}}, g3, min_votes=2, log=lambda *a: None)[1]) == 3
    cat2 = mk({50: list('abcdef')}, ['a', 'b', 'c', 'd', 'e', 'f'])
    g6 = [guess('Carlito', c) for c in 'abcdef']
    assert L.read_labels(cat2, {('H', 152): {'lyric': 'abcdef', 'serif': ''}}, g6, log=lambda *a: None)[1] == {}


def test_read_labels_cases_are_folded_for_the_labels_but_kept_in_the_votes():
    cat = mk({50: list('abcabc')}, ['a', 'b', 'c'])
    g = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c')]
    votes, label = L.read_labels(cat, {('H', 152): {'lyric': 'AbcaBc', 'serif': ''}}, g, log=lambda *a: None)
    assert label == {0: 'a', 1: 'b', 2: 'c'}
    assert dict(votes['a']) == {'A': 1, 'a': 1}


def test_read_labels_prior_accepts_close_guesses_and_a_glyph_without_guess_costs_a_little():
    # cluster 3 has no guess at all: it may be any letter (cost .5) and is labelled by the text
    rowa = list('abcdabcdabcd')
    cat = mk({50: rowa, 60: list('abcabc') + ['d']}, ['a', 'b', 'c', 'd'])
    g = [guess('Carlito', 'a'), guess('Carlito', 'b'), guess('Carlito', 'c'), []]
    texts = {('H', 152): {'lyric': 'abcdabcdabcd#abcabce#', 'serif': ''}}
    votes, label = L.read_labels(cat, texts, g, log=lambda *a: None)
    assert label[3] == 'd'
    assert dict(votes['d']) == {'d': 3}           # the later rounds use the label: the 'e' of the second row is not voted for
    # a second guess within 0.18 of the best is part of the prior, a worse one is not
    cat = mk({50: list('xxxxxx')}, ['x'])
    close = [[(1.0, 'Carlito', 'x'), (0.85, 'Carlito', 'y'), (0.8, 'Carlito', 'z')]]
    assert dict(L.read_labels(cat, {('H', 152): {'lyric': 'yyyyyy', 'serif': ''}}, close, rounds=1, log=lambda *a: None)[0]['x']) == {'y': 6}
    assert L.read_labels(cat, {('H', 152): {'lyric': 'zzzzzz', 'serif': ''}}, close, rounds=1, log=lambda *a: None)[0] == {}


# ------------------------------------------------------------------------------- catalogue sources and freshness

def test_catalogue_sources_name_the_existing_files(tmp_path):
    (tmp_path / 'h.jwpub').write_bytes(b'1')
    labels = tmp_path / 'labels.json'
    assert L._catalogue_sources({'H': tmp_path / 'h.jwpub', 'E': tmp_path / 'e.jwpub'}, labels) == {'jwpub/sjj_H.jwpub': tmp_path / 'h.jwpub'}
    labels.write_text('{}')
    assert L._catalogue_sources({'H': str(tmp_path / 'h.jwpub')}, str(labels)) == {
        'jwpub/sjj_H.jwpub': tmp_path / 'h.jwpub', 'svg_lead_labels.json': labels}


def test_catalogue_fresh_follows_the_sources_and_the_output(tmp_path):
    jw = tmp_path / 'h.jwpub'
    jw.write_bytes(b'one')
    labels = tmp_path / 'labels.json'
    labels.write_text('{}')
    out = tmp_path / 'sub' / 'cat.json'
    jws = {'H': jw}
    assert not L.catalogue_fresh(jws, labels, out=out)
    sourcecache.write(out, {'a': 1}, L._catalogue_sources(jws, labels))
    assert L.catalogue_fresh(jws, labels, out=str(out)) is True
    labels.write_text('{"x": 1}')
    assert not L.catalogue_fresh(jws, labels, out=out)
    labels.write_text('{}')
    jw.write_bytes(b'two')
    assert not L.catalogue_fresh(jws, labels, out=out)
    jw.write_bytes(b'one')
    assert L.catalogue_fresh(jws, labels, out=out)


def test_catalogue_fresh_notices_a_changed_text_file(tmp_path):
    from conftest import write_web_text
    jw = tmp_path / 'jwpub' / 'h.jwpub'
    jw.parent.mkdir()
    jw.write_bytes(b'one')
    labels = tmp_path / 'labels.json'
    labels.write_text('{}')
    out = tmp_path / 'cat.json'
    write_web_text(tmp_path, 'H', 152, {4: 'a'})
    sourcecache.write(out, {'a': 1}, L._catalogue_sources({'H': jw}, labels))
    assert 'text/sjjm_H_152_text.json' in L._catalogue_sources({'H': jw}, labels)
    assert L.catalogue_fresh({'H': jw}, labels, out=out)
    write_web_text(tmp_path, 'H', 152, {4: 'b'})
    assert not L.catalogue_fresh({'H': jw}, labels, out=out)


def test_catalogue_fresh_defaults_to_the_catalogue_path_of_the_data_dir(tmp_path):
    jw = tmp_path / 'h.jwpub'
    jw.write_bytes(b'one')
    labels = tmp_path / 'labels.json'
    jws = {'H': jw}
    out = L.catalogue_path(tmp_path / 'data')
    assert not L.catalogue_fresh(jws, labels, data=tmp_path / 'data')
    sourcecache.write(out, {}, L._catalogue_sources(jws, labels))
    assert L.catalogue_fresh(jws, labels, data=tmp_path / 'data')
    assert L.catalogue_fresh(jws, labels, data=tmp_path / 'data', out='') is True
    assert not L.catalogue_fresh(jws, labels, data=tmp_path / 'data', out=tmp_path / 'elsewhere.json')


# ------------------------------------------------------------------------------------------------------- assemble

def entry_cat():
    shapes = {'hand': square(0, 0, 4.123456, -6.987654), 'handtext': square(0, 0, 3, -5), 'lowq': square(0, 0, 3, 2),
              'highq': square(0, -7, 3, -4), 'mark': square(0, 0, 2, -2), 'v4': square(0, 0, 5, -5), 'v3': square(0, 0, 5, -6),
              'v1': square(0, 0, 5, -7), 'v2': square(0, 0, 5, -8), 'cl': square(0, 0, 6, -3), 'cl2': square(0, 0, 6, -4),
              'g55': square(0, 0, 6, -5), 'g54': square(0, 0, 6, -6), 'noguess': square(0, 0, 6, -7), 'zero': square(0, 0, 7, -3),
              'unk': square(0, 0, 9, -3), 'late': square(0, 0, 9, -4)}
    clusters = [{'members': ['unk', 'late'], 'uses': 2}] + [{'members': [h], 'uses': 1} for h in shapes if h not in ('unk', 'late')]
    return {'shapes': shapes, 'clusters': clusters, 'uses': {h: [['H', 152, 1.0, 1.0]] for h in shapes}, 'bands': {('H', 152): []}}


def test_assemble_picks_the_label_source_in_order_and_fills_font_and_size():
    cat = entry_cat()
    names = [c['members'][0] for c in cat['clusters']]
    bm = bm_of(cat['shapes']['handtext'])
    other = np.zeros_like(bm)
    cands = [('F0', 'X', (bm, 1.0, 0, (0.0, -0.5, 0.25, 0.0), 1)), ('F1', 'x', (bm, 1.0, 0, (0.1, -0.2, 0.4, 0.0), 1)), ('F2', 'x', (other, 1.0, 0, (0.0, -1.0, 1.0, 0.0), 1)),
             ('F3', 'k', (bm_of(cat['shapes']['cl']), 1.0, 0, (0.0, -0.25, 0.5, 0.0), 1)),
             ('F4', 'K', (bm_of(cat['shapes']['cl']), 1.0, 0, (0.0, -0.75, 0.5, 0.0), 1)),     # taller than wide: ink = 0.75
             ('F5', 'Z', (bm_of(cat['shapes']['zero']), 1.0, 0, (0.0, 0.0, 0.0, 0.0), 1))]
    guesses = [[] for _ in names]
    guesses[names.index('mark')] = [(0.9, 'F1', '.')]
    guesses[names.index('v4')] = [(0.9, 'F1', 'q')]
    guesses[names.index('cl')] = [(0.4, 'F4', 'K')]
    guesses[names.index('cl2')] = [(0.4, 'F4', 'Q')]
    guesses[names.index('g55')] = [(0.55, 'F1', 'x')]
    guesses[names.index('g54')] = [(0.549, 'F1', 'x')]
    guesses[names.index('zero')] = [(0.6, 'F5', 'Z')]
    votes = {'v4': collections.Counter({'a': 4, 'b': 1}), 'v3': collections.Counter({'a': 3, 'b': 1}),
             'v1': collections.Counter({'a': 1}), 'v2': collections.Counter({'a': 2}), 'mark': collections.Counter({'a': 9})}
    clusters = {names.index('cl'): 'k', names.index('cl2'): 'k', names.index('v3'): 'v', names.index('v1'): 'w'}
    hand = {'late': ['text', 'x'], 'hand': ['music', 'X'], 'handtext': ['text', 'x'], 'lowq': ['text', '„'], 'highq': ['text', '”']}
    d = L.assemble(cat, guesses, votes, clusters, hand, cands)
    assert set(d) == set(cat['shapes']) - {'g54', 'noguess', 'unk'}
    assert d['hand'] == {'kind': 'music', 'char': 'X', 'src': 'hand', 'box': [0.0, -6.9877, 4.1235, 0.0], 'ext': 6.9877,
                         'font': None, 'size': None}
    assert d['handtext'] == {'kind': 'text', 'char': 'x', 'src': 'hand', 'box': [0.0, -5.0, 3.0, 0.0], 'ext': 5.0,
                             'font': 'F1', 'size': 16.667}
    assert d['lowq']['char'] == '„'
    assert d['highq']['char'] == '”'
    assert d['lowq']['src'] == 'hand'
    assert d['mark'] == {'kind': 'text', 'char': '.', 'src': 'guess', 'box': [0.0, -2.0, 2.0, 0.0], 'ext': 2.0, 'font': None, 'size': None}
    for h, ch in (('v4', 'a'), ('v2', 'a'), ('v3', 'v'), ('v1', 'w')):
        assert (d[h]['kind'], d[h]['char'], d[h]['src']) == ('text', ch, 'text')
    assert d['cl']['char'] == 'K'
    assert d['cl']['src'] == 'text'
    assert d['cl']['kind'] == 'text'
    assert d['cl2']['char'] == 'k'
    assert d['g55']['char'] == 'x'
    assert d['g55']['src'] == 'guess'
    assert d['g55']['kind'] == 'text'
    assert d['zero']['char'] == 'Z'
    assert d['zero']['font'] == 'F5'
    assert d['zero']['size'] is None
    assert d['cl']['font'] == 'F4'
    assert d['cl']['size'] == 8.0


def test_assemble_hand_label_of_the_round_dot_depends_on_its_uses():
    cat = {'shapes': {'dot': square(0, 0, 1, -1)}, 'clusters': [{'members': ['dot'], 'uses': 2}],
           'uses': {'dot': [['H', 152, 50, 80], ['H', 152, 60, 90]]}, 'bands': {('H', 152): [(10, 26, 5, 300)]}}
    d = L.assemble(cat, [[]], {}, {}, {'dot': ['music', '™']}, [])
    assert d['dot']['kind'] == 'text'
    assert d['dot']['char'] == '.'
    assert d['dot']['src'] == 'hand'


# ---------------------------------------------------------------------------------------------------------- learn

def test_learn_wires_the_steps_together_and_writes_the_catalogue(tmp_path, monkeypatch):
    calls = {}
    cat = {'shapes': {'a': 'd1', 'b': 'd2', 'c': 'd3'}, 'clusters': [1, 2],
           'uses': {'a': [1, 2], 'b': [3], 'c': [4, 5, 6]}}

    def rec(name, ret):
        def f(*a, **k):
            calls[name] = (a, k)
            return ret
        return f

    monkeypatch.setattr(L, 'build_catalogue', rec('build', cat))
    monkeypatch.setattr(L, 'candidates', rec('cands', ['cand']))
    monkeypatch.setattr(L, 'guess_clusters', rec('guess', ['g']))
    monkeypatch.setattr(L, 'song_texts', rec('texts', {'t': 1}))
    monkeypatch.setattr(L, 'read_labels', rec('labels', ('votes', 'clusters')))
    monkeypatch.setattr(L, 'assemble', rec('assemble', {'a': {'x': 1}, 'c': {'x': 2}}))
    monkeypatch.setattr(L, 'fix_case', rec('case', None))
    monkeypatch.setattr(L, 'fix_digit_one', rec('one', None))
    labels = tmp_path / 'labels.json'
    labels.write_text(json.dumps({'a': ['music', 'x']}), encoding='utf-8')
    jw = tmp_path / 'h.jwpub'
    jw.write_bytes(b'1')
    out = tmp_path / 'o' / 'cat.json'
    logs = []
    dic, unknown, c = L.learn({'H': jw}, labels_path=labels, out=str(out), log=logs.append)
    assert (dic, unknown, c) == ({'a': {'x': 1}, 'c': {'x': 2}}, ['b'], cat)
    assert calls['build'] == (({'H': jw}, range(152, 165)), {})
    assert calls['cands'] == ((), {})
    assert calls['guess'] == ((cat, ['cand']), {})
    assert calls['texts'] == (({'H': jw}, range(152, 165)), {})
    assert calls['labels'] == ((cat, {'t': 1}, ['g']), {'log': logs.append})
    assert calls['assemble'] == ((cat, ['g'], 'votes', 'clusters', {'a': ['music', 'x']}, ['cand']), {})
    assert calls['case'] == ((cat, dic), {})
    assert calls['one'] == ((cat, dic), {})
    assert logs == ['3 shapes in 2 clusters', '2 shapes labelled, 1 unknown (1 of 6 glyphs)']
    assert json.loads(out.read_text(encoding='utf-8')) == dic
    assert sourcecache.fresh(out, L._catalogue_sources({'H': jw}, labels))


def test_learn_without_labels_file_and_default_or_no_output(tmp_path, monkeypatch):
    cat = {'shapes': {'a': 'd'}, 'clusters': [1], 'uses': {'a': [1]}}
    seen = {}
    monkeypatch.setattr(L, 'build_catalogue', lambda jw, numbers: (seen.setdefault('numbers', list(numbers)), cat)[1])
    monkeypatch.setattr(L, 'candidates', lambda: [])
    monkeypatch.setattr(L, 'guess_clusters', lambda c, k: [[]])
    monkeypatch.setattr(L, 'song_texts', lambda jw, numbers: {})
    monkeypatch.setattr(L, 'read_labels', lambda c, t, g, log: ({}, {}))
    monkeypatch.setattr(L, 'assemble', lambda c, g, v, cl, hand, cands: seen.setdefault('hand', hand) and {})
    monkeypatch.setattr(L, 'fix_case', lambda c, d: None)
    monkeypatch.setattr(L, 'fix_digit_one', lambda c, d: None)
    written = []
    monkeypatch.setattr(L.sourcecache, 'write', lambda *a: written.append(a))
    default = tmp_path / 'default.json'
    monkeypatch.setattr(L, 'catalogue_path', lambda data=None: default)
    dic, unknown, c = L.learn({}, labels_path=tmp_path / 'none.json', numbers=[152, 153], log=lambda *a: None)
    assert seen['numbers'] == [152, 153]
    assert unknown == ['a']
    assert dic == {}
    assert written == [(default, {}, {})]
    written.clear()
    L.learn({}, labels_path=tmp_path / 'none.json', out=None, log=lambda *a: None)
    assert written == []
    L.learn({}, labels_path=tmp_path / 'none.json', out='', log=lambda *a: None)
    assert written == []
    L.learn({}, labels_path=tmp_path / 'none.json', out=tmp_path / 'x.json', log=lambda *a: None)
    assert written == [(tmp_path / 'x.json', {}, {})]
