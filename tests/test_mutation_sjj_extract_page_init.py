"""Mutation-killing tests for sjj_extract.Page.__init__ (span routing, lyric typos, drawings -> curves/beams/lines)."""
import pymupdf

import sjj_extract as SX

P = pymupdf.Point


def ch(c, x0, x1, oy=50.0):
    return {'c': c, 'origin': (x0, oy), 'bbox': (x0, oy - 8, x1, oy + 2)}


def span(font, text, x0=10.0, step=5.0, size=9.0, oy=50.0, gap=0.0):
    chars, x = [], x0
    for c in text:
        chars.append(ch(c, x, x + step, oy))
        x += step + gap
    return {'font': font, 'size': size, 'chars': chars, 'text': text, 'origin': chars[0]['origin'],
            'bbox': (chars[0]['bbox'][0], oy - 8, chars[-1]['bbox'][2], oy + 2)}


class FakePage:
    def __init__(self, spans=(), drawings=(), **attrs):
        self.spans, self.drawings = list(spans), list(drawings)
        self.__dict__.update(attrs)

    def get_text(self, mode):
        assert mode == 'rawdict'
        return {'blocks': [{'type': 1},
                           {'lines': [{'spans': [s]} for s in self.spans]}]}

    def get_drawings(self):
        return self.drawings


def test_span_routing_and_fields():
    page = FakePage([
        span('OpusStdX', 'a b', x0=10, step=3, size=24, oy=60),
        span('OpusSpecialY', 'c', x0=30, size=12, oy=70),
        span('OpusTextZ', '3 5', x0=40, oy=20),
        span('OpusPlainChords', 'D/F#Bm7', x0=100, step=4, oy=15),
        span('OpusPlainChords', 'G', x0=200, oy=15),
        span('WtKnollTextMedium', 'ab', x0=10, oy=80, gap=0.9),
        span('WtKnollTextMedium', 'cd', x0=100, oy=80, gap=0.5),
        span('Other', ' hello ', x0=7, step=2, size=11, oy=90),
        span('Other', '   ', x0=300, oy=120),
    ])
    pg = SX.Page(page, 7)
    assert pg.pno == 7
    assert [(g.ch, g.x, g.y, g.size, g.font) for g in pg.glyphs] == [
        ('a', 10, 60, 24, 'M'), ('b', 16, 60, 24, 'M'), ('c', 30, 70, 12, 'S')]
    assert [w.text for w in pg.tuplet_nums] == ['3', '5']
    assert [w.text for w in pg.chords] == ['D/F#', 'Bm7', 'G']
    assert [w.text for w in pg.lyrics] == ['a', 'b', 'cd']
    t = pg.texts[0]
    assert len(pg.texts) == 1
    assert (t.text, t.x0, t.x1, t.y, t.font, t.size) == ('hello', 7, 21, 90, 'Other', 11)


def test_lyric_typos_by_page_and_song_and_missing_song_attr():
    sp = [span('WtKnollTextMedium', 'Ie')]
    assert [w.text for w in SX.Page(FakePage(sp), 14).lyrics] == ['le']      # page typo, page has no .song
    assert [w.text for w in SX.Page(FakePage(sp), 99).lyrics] == ['Ie']      # no .song attribute at all
    assert [w.text for w in SX.Page(FakePage(sp, song=5), 99).lyrics] == ['le']
    assert [w.text for w in SX.Page(FakePage(sp, song=6), 99).lyrics] == ['Ie']


def curve(p0, c1, c2, p3):
    return ('c', p0, c1, c2, p3)


def test_curves_orientation_and_up_flag():
    junk = curve(P(900, 900), P(901, 901), P(902, 902), P(903, 903))
    a = {'type': 'fs', 'items': [curve(P(50, 30), P(60, 10), P(70, 20), P(10, 34)), junk]}   # swapped, up
    b = {'type': 'fs', 'items': [curve(P(10, 30), P(20, 70), P(30, 10), P(50, 40)), junk]}   # ctrl 40 > mid 35
    c = {'type': 'fs', 'items': [curve(P(10, 30), P(20, 60), P(30, 20), P(50, 100)), junk]}  # ctrl 40 < mid 65
    d = {'type': 'fs', 'items': [curve(P(5, 30), P(6, 25), P(7, 25), P(5, 40)), junk]}       # equal x, ctrl 25 < 35
    e = {'type': 'fs', 'items': [curve(P(10, 30), P(20, 35), P(30, 35), P(50, 40)), junk]}   # ctrl == mid -> not up
    pg = SX.Page(FakePage(drawings=[a, b, c, d, e]), 1)
    assert [(c.xa, c.ya, c.xb, c.yb, c.up) for c in pg.curves] == [
        (10, 34, 50, 30, True), (10, 30, 50, 40, False), (10, 30, 50, 100, True),
        (5, 30, 5, 40, True), (10, 30, 50, 40, False)]


def test_curve_condition_and_continue():
    cv = curve(P(0, 0), P(1, 1), P(2, 2), P(3, 3))
    one = {'type': 'fs', 'items': [cv]}
    two_c_not_fs = {'type': 'f', 'items': [cv] * 2}
    two_c_s = {'type': 's', 'items': [cv] * 2}
    fs_lines = {'type': 'fs', 'items': [('l', P(0, 5), P(10, 5)), ('l', P(0, 6), P(10, 6))]}
    real = {'type': 'fs', 'items': [cv] * 2}
    vline = {'type': 's', 'items': [('l', P(4, 0), P(4, 9))], 'width': 0.5}
    pg = SX.Page(FakePage(drawings=[one, two_c_not_fs, two_c_s, real, vline]), 1)
    assert len(pg.curves) == 1
    assert len(pg.vlines) == 1          # drawings after a curve are still processed
    assert pg.hlines == []
    assert pg.beams == []
    pg = SX.Page(FakePage(drawings=[fs_lines]), 1)      # fs of lines only: not a curve, lines kept
    assert pg.curves == []
    assert len(pg.hlines) == 2


def test_line_width_default_is_zero():
    d = {'type': 's', 'items': [('l', P(4, 0), P(4, 9)), ('l', P(0, 5), P(8, 5))]}
    pg = SX.Page(FakePage(drawings=[d]), 1)
    assert [l.w for l in pg.vlines + pg.hlines] == [0, 0]
    d['width'] = 0.7
    pg = SX.Page(FakePage(drawings=[d]), 1)
    assert [l.w for l in pg.vlines + pg.hlines] == [0.7, 0.7]


def test_beam_from_line_and_rect_items():
    poly = {'type': 'f', 'items': [('l', P(0, 10), P(20, 12)), ('l', P(20, 12), P(20, 14)),
                                   ('l', P(20, 14), P(0, 13))]}
    rect = {'type': 'f', 'items': [('re', pymupdf.Rect(30, 10, 50, 12))]}
    other_type = {'type': 's', 'items': [('re', pymupdf.Rect(60, 10, 80, 12))]}
    empty = {'type': 'f', 'items': [('c', P(0, 0), P(1, 1), P(2, 2), P(3, 3))]}
    pg = SX.Page(FakePage(drawings=[poly, rect, other_type, empty]), 1)
    assert [(b.x0, b.x1, b.ya, b.yb) for b in pg.beams] == [(0, 20, 11.5, 13), (30, 50, 11, 11)]
    # a rect after a line item extends the point list (it does not replace it): total thickness 4 > 3.5 -> no beam
    mixed = {'type': 'f', 'items': [('l', P(0, 8), P(20, 8)), ('re', pymupdf.Rect(0, 10, 20, 12))]}
    assert SX.Page(FakePage(drawings=[mixed]), 1).beams == []
