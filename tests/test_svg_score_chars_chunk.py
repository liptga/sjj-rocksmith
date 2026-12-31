"""Mutation step 220: pdf_chars and _extract_chunk of svg_score with fake page / fake extractor."""
import sjj_extract
import svg_score as V


class FakePage:
    def __init__(self, data):
        self.data = data
        self.asked = []

    def get_text(self, mode):
        self.asked.append(mode)
        return self.data


def _span(font, size, chars):
    return {'font': font, 'size': size,
            'chars': [{'c': c, 'origin': (x, y), 'bbox': (x, y, x + 1, y + 1)} for c, x, y in chars]}


def test_pdf_chars_flattens_spans_and_skips_spaces():
    data = {'blocks': [
        {'lines': [{'spans': [_span('F1', 9.5, [('a', 1.0, 2.0), (' ', 2.0, 2.0), ('b', 3.0, 4.0)]),
                              _span('F2', 12, [('\t', 5, 5), ('c', 6.0, 7.0)])]},
                   {'spans': [_span('F3', 7, [('d', 8.0, 9.0)])]}]},
        {'type': 1},                                    # an image block has no 'lines'
        {'lines': [{'spans': [_span('F4', 8, [(' ', 1, 1), ('e', 10.0, 11.0)])]}]},
    ]}
    page = FakePage(data)
    out = V.pdf_chars(page)
    assert page.asked == ['rawdict']
    assert out == [('F1', 'a', 9.5, 1.0, 2.0, (1.0, 2.0, 2.0, 3.0)),
                   ('F1', 'b', 9.5, 3.0, 4.0, (3.0, 4.0, 4.0, 5.0)),
                   ('F2', 'c', 12, 6.0, 7.0, (6.0, 7.0, 7.0, 8.0)),
                   ('F3', 'd', 7, 8.0, 9.0, (8.0, 9.0, 9.0, 10.0)),
                   ('F4', 'e', 8, 10.0, 11.0, (10.0, 11.0, 11.0, 12.0))]


def test_pdf_chars_empty_page():
    assert V.pdf_chars(FakePage({'blocks': []})) == []
    assert V.pdf_chars(FakePage({'blocks': [{'lines': [{'spans': [_span('F', 1, [])]}]}]})) == []


def test_extract_chunk_with_dictionary(monkeypatch):
    calls = []
    monkeypatch.setattr(V, 'load_dictionary', lambda p: calls.append(('load', p)) or 'DIC')
    monkeypatch.setattr(V, 'open_svg_doc', lambda jw, dic=None: calls.append(('open', jw, dic)) or 'DOC')
    monkeypatch.setattr(sjj_extract, 'extract', lambda doc, out, songs: calls.append(('extract', doc, out, songs)))
    V._extract_chunk('a.jwpub', 'outdir', [3, 14], 'dic.json')
    assert calls == [('load', 'dic.json'), ('open', 'a.jwpub', 'DIC'), ('extract', 'DOC', 'outdir', ['3', '14'])]


def test_extract_chunk_without_dictionary(monkeypatch):
    calls = []

    def boom(p):
        raise AssertionError('must not load')
    monkeypatch.setattr(V, 'load_dictionary', boom)
    monkeypatch.setattr(V, 'open_svg_doc', lambda jw, dic=None: calls.append(('open', jw, dic)) or 'DOC')
    monkeypatch.setattr(sjj_extract, 'extract', lambda doc, out, songs: calls.append(('extract', doc, out, songs)))
    V._extract_chunk('a.jwpub', 'o', [7])
    assert calls == [('open', 'a.jwpub', None), ('extract', 'DOC', 'o', ['7'])]
