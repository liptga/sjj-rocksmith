"""Mutation step 212, second round: raster_char on a fake font that paints a chosen pattern, boundaries of guess_clusters /
read_labels, the hand-label reading of learn."""
import json

import numpy as np
import pytest

import svg_lead as L


def square(x0, y0, x1, y1):
    return f'M{x0},{y0}L{x1},{y0}L{x1},{y1}L{x0},{y1}Z'


def bm_of(d):
    return L.raster_outline(d)[0]


# ------------------------------------------------------------------------------------------------ guess_clusters

def test_guess_clusters_counts_the_ink_areas_of_the_shape():
    two_d = square(0, 0, 2, -4) + square(3, 0, 5, -4)
    cat = {'shapes': {'two': two_d}, 'clusters': [{'members': ['two'], 'uses': 1}]}
    cands = [('F', 'i', (bm_of(two_d), 1.25, 0, 0, 2)), ('F', 'l', (bm_of(two_d), 1.25, 0, 0, 1))]
    assert [(n, c) for v, n, c in L.guess_clusters(cat, cands)[0]] == [('F', 'i')]


def test_guess_clusters_aspect_boundaries_are_exact():
    wide = square(0, 0, 20, -1)
    cat = {'shapes': {'w': wide}, 'clusters': [{'members': ['w'], 'uses': 1}]}
    bm = bm_of(wide)
    assert [c for v, n, c in L.guess_clusters(cat, [('F', 'a', (bm, 13.0, 0, 0, 1))])[0]] == ['a']      # 7 / 20 == 0.35
    assert L.guess_clusters(cat, [('F', 'a', (bm, 12.9, 0, 0, 1))]) == [[]]
    thin = square(0, 0, 1, -8)                                                  # aspect 0.125
    cat = {'shapes': {'t': thin}, 'clusters': [{'members': ['t'], 'uses': 1}]}
    assert abs(0.125 - 0.225) == 0.1
    assert abs(0.125 - 0.225) / 0.225 > 0.35
    assert L.guess_clusters(cat, [('F', 'a', (bm_of(thin), 0.225, 0, 0, 1))]) == [[]]       # abs < 0.1 is strict


# ------------------------------------------------------------------------- raster_char on a fake font drawing a pattern

class FakeFont:
    def __init__(self, box, paint):
        self.box, self.paint = box, paint

    def getbbox(self, ch, anchor=None):
        assert anchor == 'ls'
        return self.box

    def getlength(self, ch):
        return 64.0


@pytest.fixture
def fake_font(monkeypatch):
    holder = {'text': []}

    def truetype(path, size, **kw):
        holder['truetype'] = (path, size)
        return holder['font']

    def text(self, xy, ch, fill=None, font=None, anchor=None, **kw):
        holder['text'].append((ch, fill, anchor, font is holder['font']))
        font.paint(self, xy)

    monkeypatch.setattr('PIL.ImageFont.truetype', truetype)
    monkeypatch.setattr('PIL.ImageDraw.ImageDraw.text', text)
    return holder


def reference_bitmap(a, res=L.RES):
    from PIL import Image
    k = (res - 8) / max(a.shape)
    sc = Image.fromarray((a * 255).astype('uint8')).resize(
        (max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), Image.LANCZOS)
    out = np.zeros((res, res), bool)
    arr = np.asarray(sc) > 127
    out[4:4 + arr.shape[0], 4:4 + arr.shape[1]] = arr
    return out


def test_raster_char_pattern_ink_aspect_advance_and_scaled_bitmap(fake_font):
    h, w = 23, 24
    i, j = np.indices((h, w))
    a = ((i * 7 + j * 13 + i * j) % 5) < 2
    a[0, :] = a[:, 0] = a[-1, :] = a[:, -1] = True

    def paint(draw, xy):
        for r in range(h):
            for c in range(w):
                if a[r, c]:
                    draw.point((xy[0] - 3 + c, xy[1] - 23 + r), fill=255)

    fake_font['font'] = FakeFont((-3, -23, 21, 0), paint)
    bm, asp, adv, ink = L.raster_char('some/font.ttf', 'q')
    assert fake_font['truetype'] == ('some/font.ttf', L.EM)
    assert fake_font['text'] == [('q', 255, 'ls', True)]
    assert asp == 24 / 23
    assert adv == 0.25
    assert ink == (-3 / L.EM, -23 / L.EM, 21 / L.EM, 0.0)
    assert bm.dtype == bool
    assert (bm == reference_bitmap(a)).all()
    assert (L.raster_char('f', 'q', res=32)[0] == reference_bitmap(a, 32)).all()


def test_raster_char_threshold_blank_and_thin_glyphs(fake_font):
    def rect(x0, y0, x1, y1):
        return lambda draw, xy: draw.rectangle([xy[0] + x0, xy[1] + y0, xy[0] + x1, xy[1] + y1], fill=255)

    def two_levels(draw, xy):
        draw.rectangle([xy[0], xy[1] - 10, xy[0] + 9, xy[1] - 1], fill=255)
        draw.rectangle([xy[0] + 10, xy[1] - 10, xy[0] + 11, xy[1] - 1], fill=127)       # 127 is not above the threshold

    fake_font['font'] = FakeFont((0, -10, 12, 0), two_levels)
    assert L.raster_char('f', 'a')[3] == (0.0, -10 / L.EM, 10 / L.EM, 0.0)
    fake_font['font'] = FakeFont((0, -10, 0, 0), rect(0, -10, 0, -1))
    assert L.raster_char('f', 'a') is None                      # no width
    fake_font['font'] = FakeFont((0, 0, 10, 0), rect(0, 0, 0, 0))
    assert L.raster_char('f', 'a') is None                      # no height
    fake_font['font'] = FakeFont((0, -100, 1, 0), rect(0, -100, 0, -1))      # one pixel wide: one column of the bitmap
    bm = L.raster_char('f', 'a')[0]
    assert bm.sum() == 56
    assert bm[4:60, 4].all()
    fake_font['font'] = FakeFont((0, -1, 100, 0), rect(0, -1, 99, -1))       # one pixel high
    bm = L.raster_char('f', 'a')[0]
    assert bm.sum() == 56
    assert bm[4, 4:60].all()


# ---------------------------------------------------------------------------------------------------- read_labels

def mk(rows_spec, names):
    import collections
    cat = {'clusters': [{'members': [h], 'uses': 1} for h in names], 'uses': collections.defaultdict(list)}
    for y, hs in rows_spec.items():
        for x, h in enumerate(hs):
            cat['uses'][h].append(['H', 152, float(x), float(y)])
    return cat


def test_read_labels_prior_boundary_and_max_cost_boundary(monkeypatch):
    cat = mk({50: list('xxxxxx')}, ['x'])
    edge = [[(1.0, 'Carlito', 'x'), (1.0 - 0.18, 'Carlito', 'y')]]
    votes = L.read_labels(cat, {('H', 152): {'lyric': 'yyyyyy', 'serif': ''}}, edge, rounds=1, log=lambda *a: None)[0]
    assert dict(votes['x']) == {'y': 6}                      # a guess exactly 0.18 below the best still counts
    monkeypatch.setattr(L, 'align', lambda seq, text, cost: (3.0, [(0, 0)]))
    logs = []
    L.read_labels(cat, {('H', 152): {'lyric': 'abc', 'serif': ''}}, edge, rounds=1, max_cost=0.5, log=logs.append)
    assert logs == ['round 0: 0 of 1 rows lined up, 0 clusters labelled']
    logs.clear()
    L.read_labels(cat, {('H', 152): {'lyric': 'abc', 'serif': ''}}, edge, rounds=1, max_cost=0.51, log=logs.append)
    assert logs[0].startswith('round 0: 1 of 1')


# --------------------------------------------------------------------------------------------------------- learn

def test_learn_reads_the_hand_labels_as_utf8_and_gives_a_path_to_the_cache(tmp_path, monkeypatch):
    cat = {'shapes': {}, 'clusters': [], 'uses': {}}
    seen = {}
    monkeypatch.setattr(L, 'build_catalogue', lambda jw, numbers: cat)
    monkeypatch.setattr(L, 'candidates', lambda: [])
    monkeypatch.setattr(L, 'guess_clusters', lambda c, k: [])
    monkeypatch.setattr(L, 'song_texts', lambda jw, numbers: {})
    monkeypatch.setattr(L, 'read_labels', lambda c, t, g, log: ({}, {}))

    def assemble(c, g, v, cl, hand, cands):
        seen['hand'] = hand
        return {'h': {}}

    monkeypatch.setattr(L, 'assemble', assemble)
    monkeypatch.setattr(L, 'fix_case', lambda c, d: None)
    monkeypatch.setattr(L, 'fix_digit_one', lambda c, d: None)
    written = []
    monkeypatch.setattr(L.sourcecache, 'write', lambda *a: written.append(a))
    labels = tmp_path / 'labels.json'
    labels.write_text(json.dumps({'a': ['text', 'é']}, ensure_ascii=False), encoding='utf-8')
    encodings = []
    real = L.Path.read_text

    def read_text(self, *a, **k):
        encodings.append(k.get('encoding'))
        return real(self, *a, **k)

    monkeypatch.setattr(L.Path, 'read_text', read_text)
    L.learn({}, labels_path=labels, out=str(tmp_path / 'o.json'), log=lambda *a: None)
    assert encodings == ['utf-8']
    assert seen['hand'] == {'a': ['text', 'é']}
    assert written == [(tmp_path / 'o.json', {'h': {}}, {'svg_lead_labels.json': labels})]
    assert type(written[0][0]) is type(tmp_path)
