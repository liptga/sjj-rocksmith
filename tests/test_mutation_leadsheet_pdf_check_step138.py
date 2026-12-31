"""Mutation step 138: pdf_facts of leadsheet_pdf_check, with a fake pymupdf."""
import sys
from types import SimpleNamespace as NS

import leadsheet_pdf_check as C


def _p(x, y):
    return NS(x=x, y=y)


def hl(x0, x1, y, w=None):
    d = {'items': [('l', _p(x0, y), _p(x1, y))]}
    if w is not None:
        d['width'] = w
    return d


def vl(x, y0, y1):
    return {'items': [('l', _p(x, y0), _p(x, y1))]}


def sp(text, bbox, origin_y=None, font='Arial'):
    return {'font': font, 'bbox': bbox, 'origin': (bbox[0], bbox[3] if origin_y is None else origin_y),
            'chars': [{'c': c} for c in text]}


def page(drawings, spans, extra_blocks=()):
    def get_text(kind):
        assert kind == 'rawdict'
        return {'blocks': [{'lines': [{'spans': spans}]}, *extra_blocks]}
    return NS(get_drawings=lambda: drawings, get_text=get_text, rect=NS(height=800.0))


def _install(monkeypatch, pages):
    class Doc:
        def __enter__(self):
            return pages

        def __exit__(self, *a):
            return False
    monkeypatch.setitem(sys.modules, 'pymupdf', NS(open=lambda path: Doc()))


def test_voltas_order_hooks_and_text_window(monkeypatch):
    d = [hl(10, 400, 500, 1.0), hl(10, 400, 505, 1.0), hl(10, 400, 510, 0.0)]        # staff lines (+ a width-less one)
    # decoys that must NOT count as volta brackets (all drawn before the real ones)
    d += [hl(50, 400, 20, 1.1), vl(50, 20, 24.5)]            # width == staff + 0.1
    d += [hl(50, 400, 40, 1.05), vl(50, 40, 44.5)]           # width below staff + 0.1
    d += [hl(50, 400, 60, 2.0), vl(51.0, 60, 64.5)]          # hook 1.0 to the right
    d += [hl(50, 400, 80, 2.0), vl(51.5, 80, 84.5)]          # hook 1.5 to the right
    d += [hl(50, 400, 100, 2.0), vl(50, 101.0, 105.5)]       # hook starts 1.0 below
    d += [hl(50, 400, 120, 2.0), vl(50, 121.5, 126)]         # hook starts 1.5 below
    d += [hl(50, 400, 140, 2.0), vl(50, 140, 142)]           # hook too short (sum would pass)
    d += [hl(50, 400, 160, 2.0), vl(50, 160, 164)]           # hook exactly 4
    # real brackets: V1 and Vc on one line (y 200), V2 below with the smallest x0 and the thinnest stroke
    d += [hl(50, 400, 200, 3.0), vl(50, 200, 204.5), hl(300, 320, 200, 2.5), vl(300, 200, 204.5),
          hl(10, 400, 300, 2.0), vl(10, 300, 304.5)]
    spans = [
        sp('2.', (55.0, 202, 60, 210)),         # right edge of the window
        sp('1.', (49.0, 205, 52, 211)),         # left edge of the window
        sp('3.', (52.0, 199, 54, 200.5)),       # just below the line
        sp('9.', (48.5, 205, 51, 210)),         # too far left
        sp('8.', (52.5, 195, 54, 200.0)),       # bottom on the line
        sp('7.', (53.0, 205, 55, 216.0)),       # bottom exactly VOLTA_DY below
        sp('1', (300.0, 195, 303, 205)),        # digits of one number split over two spans
        sp('2', (304.0, 195, 307, 205)),
    ]
    _install(monkeypatch, [page(d, spans)])
    assert C.pdf_facts('x')['voltas'] == [[1, 3, 2], [12], None]


def test_no_staff_width_default(monkeypatch):
    _install(monkeypatch, [page([hl(0, 100, 10)], []), page([], [])])      # only a width-less line / no line at all
    assert C.pdf_facts('x') == {'voltas': [], 'lines': []}


def test_text_rows_and_filters(monkeypatch):
    spans = [
        sp('b', (30, 90, 35, 105), 100.0),
        sp('a', (10, 95, 15, 105), 100.0),
        sp('c', (50, 90, 55, 105), 100.5),         # within ROW_DY: same row
        sp('d', (10, 90, 15, 105), 101.0),         # exactly ROW_DY: a new row
        sp('E1!', (10, 190, 15, 205), 200.0),
        sp('12', (10, 250, 15, 255), 250.0),       # no letters: no line
        sp('zz', (10, 290, 15, 305), 300.0, font='OpusText'),
        sp('ft', (10, 740, 15, 760.0), 400.0),     # bottom exactly at the footer limit
        sp('gg', (10, 750, 15, 770.0), 410.0),
    ]
    _install(monkeypatch, [page([], spans, extra_blocks=[{'type': 1}])])     # an image block has no 'lines'
    assert C.pdf_facts('x')['lines'] == ['abc', 'd', 'e']
