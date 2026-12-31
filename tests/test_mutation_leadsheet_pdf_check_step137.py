"""Mutation step 137: pdf_path, download (request details, branches) and _hlines (thresholds) of leadsheet_pdf_check."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import leadsheet_pdf_check as C


def test_pdf_path_folder_name():
    assert C.pdf_path('d', 153, 'H') == Path('d') / 'leadsheet_pdf' / '153_H.pdf'


class Resp:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(monkeypatch, listing):
    calls, sleeps = [], []

    def urlopen(req, timeout='unset'):
        calls.append((req, timeout))
        if 'GETPUBMEDIALINKS' in req.full_url:
            return Resp(json.dumps(listing(req.full_url)).encode())
        return Resp(b'PDF')
    monkeypatch.setattr(C.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(C.time, 'sleep', sleeps.append)
    return calls, sleeps


def test_download_request_details_and_pause(tmp_path, monkeypatch):
    ok = {'files': {'H': {'PDF': [{'file': {'url': 'https://cdn/x.pdf'}}]}}}
    calls, sleeps = _patch(monkeypatch, lambda url: ok)
    data = tmp_path / 'not' / 'yet'                      # parents must be created
    got = C.download(data, [153], ['H'])
    assert got == [C.pdf_path(data, 153, 'H')]
    assert [t for _, t in calls] == [60, 120]
    assert all(r.get_header('User-agent') == C.UA['User-Agent'] for r, _ in calls)
    assert sleeps == [1.0]
    C.pdf_path(data, 153, 'X').parent.mkdir(exist_ok=True)   # existing folder is fine (exist_ok)
    C.download(data, [153], ['H'], pause=2.5)
    assert C.download(data, [154], ['H'], pause=2.5)
    assert sleeps == [1.0, 2.5]


def test_download_survives_missing_keys_and_continues(tmp_path, monkeypatch, capsys):
    pdf = {'files': {'H': {'PDF': [{'file': {'url': 'https://cdn/x.pdf'}}]}}}

    def listing(url):
        if 'docid=1014269' in url:
            return {}                                    # no 'files' key
        if 'docid=1014320' in url:
            return {'files': {}}                         # no language key
        return pdf
    _patch(monkeypatch, listing)
    C.pdf_path(tmp_path, 152, 'H').parent.mkdir(parents=True)
    C.pdf_path(tmp_path, 152, 'H').write_bytes(b'x')     # already there: skipped, the loop goes on
    got = C.download(tmp_path, [152, 153, 154, 155], ['H'])
    assert got == [C.pdf_path(tmp_path, 155, 'H')]
    assert capsys.readouterr().out.count('the media API lists no PDF') == 2


def test_download_goes_on_with_the_next_language(tmp_path, monkeypatch):
    # break instead of continue would only end the language loop: the second language must still be fetched
    pdf = {'files': {'X': {'PDF': [{'file': {'url': 'https://cdn/x.pdf'}}]}}}
    _patch(monkeypatch, lambda url: {} if 'langwritten=E' in url else pdf)
    C.pdf_path(tmp_path, 152, 'H').parent.mkdir(parents=True)
    C.pdf_path(tmp_path, 152, 'H').write_bytes(b'x')
    got = C.download(tmp_path, [152], ['H', 'E', 'X'])      # H exists, E lists nothing, X is fetched
    assert got == [C.pdf_path(tmp_path, 152, 'X')]


def _page(items_list):
    return NS(get_drawings=lambda: items_list)


def _p(x, y):
    return NS(x=x, y=y)


def test_hlines_thresholds():
    drawings = [
        {'items': [('re', 1), ('l', _p(0, 0), _p(20, 0))], 'width': 2.0},       # after a non-line item: kept
        {'items': [('l', _p(100, 5), _p(110, 5))]},                              # short horizontal: not h
        {'items': [('l', _p(0, 0), _p(20, 20))]},                                # diagonal: neither
        {'items': [('l', _p(0, 0), _p(20, 0.1))]},                               # dy == 0.1: not h
        {'items': [('l', _p(0, 0), _p(20, 0.5))]},                               # dy 0.5: not h
        {'items': [('l', _p(20, 7), _p(0, 7))]},                                 # reversed, no width -> 0.0
        {'items': [('l', _p(0, 9), _p(15, 9))]},                                 # dx == 15: not h
        {'items': [('l', _p(0, 11), _p(16, 11))], 'width': 1.0},                 # dx == 16: h
        {'items': [('l', _p(0, 0), _p(0.1, 30))]},                               # dx == 0.1: not v
        {'items': [('l', _p(4, 0), _p(4.5, 30))]},                               # dx 0.5: not v
        {'items': [('l', _p(5, 30), _p(5, 0))]},                                 # vertical
    ]
    h, v = C._hlines(_page(drawings))
    assert h == [(0, 20, 0, 2.0), (0, 20, 7, 0.0), (0, 16, 11, 1.0)]
    assert v == [(5, 0, 30)]
