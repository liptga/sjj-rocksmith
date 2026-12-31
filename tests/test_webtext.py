import io
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from sjjrs import jwpub_align, webtext as W

ROOT = Path(__file__).resolve().parent.parent
VECTORS = json.loads((Path(__file__).parent / 'web_text_vectors.json').read_text(encoding='utf-8'))['vectors']


@pytest.mark.parametrize('v', VECTORS, ids=[v['name'] for v in VECTORS])
def test_vectors(v):
    out = W.parse_xhtml(v['html'], v['docid'])
    assert list(out.items()) == [(int(k), t) for k, t in v['expected'].items()]


def _x(docid, line, cls=None):
    cls = f'docId-{docid}' if cls is None else cls
    return f'<body class="{cls}"><h1 data-pid="2">T</h1><p data-pid="3">{line}</p></body>'


def test_parse_errors():
    wrong_doc = _x(6, 'a')
    with pytest.raises(W.WebTextError, match=r'not 5'):
        W.parse_xhtml(wrong_doc, 5)
    with pytest.raises(W.WebTextError, match='not 5'):
        W.parse_xhtml('<p data-pid="3">a</p>', 5)           # no body class at all
    with pytest.raises(W.WebTextError, match='no paragraph text'):
        W.parse_xhtml('<body class="docId-5"><h1 data-pid="2">T</h1><p data-pid="3"> </p>', 5)
    assert W.parse_xhtml(_x(5, 'ü').encode('utf-8'), 5) == {3: 'ü'}
    assert issubclass(W.WebTextError, RuntimeError)


def test_epub_url():
    api = {'files': {'H': {'EPUB': [{'file': {'url': 'https://cdn/sjj_H.epub'}}]}}}
    assert W.epub_url(api, 'H') == 'https://cdn/sjj_H.epub'
    for bad in ({}, {'files': {'H': {}}}, {'files': {'H': {'EPUB': []}}}, None):
        with pytest.raises(W.WebTextError, match='language H'):
            W.epub_url(bad, 'H')


def test_cache_path(tmp_path):
    assert W.cache_path(tmp_path, 'E', 7) == tmp_path / 'mp3' / 'sjjm_E_007_text.json'


def test_load_missing_corrupt(tmp_path):
    assert W.load(tmp_path, 'H', 1) == {}
    p = W.cache_path(tmp_path, 'H', 1)
    p.parent.mkdir(parents=True)
    for bad in ('{not json', '[]', '{"paragraphs": {}}', '{"paragraphs": {"x": "a"}}', '{"paragraphs": {"3": 5}}',
                '{"paragraphs": []}'):
        p.write_text(bad, encoding='utf-8')
        assert W.load(tmp_path, 'H', 1) == {}


def test_write_load_roundtrip(tmp_path):
    W._write(tmp_path, 'H', 2, 99, 'https://x/y', {3: 'Árvíz', 5: 'b'})
    d = json.loads(W.cache_path(tmp_path, 'H', 2).read_text(encoding='utf-8'))
    assert d['lang'] == 'H'
    assert d['song'] == 2
    assert d['docid'] == 99
    assert d['source'] == 'https://x/y'
    assert d['paragraphs'] == {'3': 'Árvíz', '5': 'b'}
    assert d['fetched']
    assert W.load(tmp_path, 'H', 2) == {3: 'Árvíz', 5: 'b'}
    assert not list((tmp_path / 'mp3').glob('*.part'))


def test_cache_file_is_gitignored():
    r = subprocess.run(['git', 'check-ignore', '-q', 'data/mp3/sjjm_H_024_text.json'], cwd=ROOT)
    assert r.returncode == 0


class _Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def _epub(members, opf=True):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        if opf:
            z.writestr('OEBPS/content.opf', '<package/>')
        for name, body in members.items():
            z.writestr(f'OEBPS/{name}.xhtml', body)
    return buf.getvalue()


def _setup(monkeypatch, epub, epub_api=True):
    """Returns the URLs opened with urlopen (the EPUB download) and the API patterns requested."""
    urls, apis = [], []
    media = {'files': {'H': {'MP3': [
        {'docid': 100 + n, 'file': {'url': f'https://cdn/sjjm_H_{n:03d}.mp3'}} for n in (1, 2, 3)]}}}
    if epub_api:
        media['files']['H']['EPUB'] = [{'file': {'url': 'https://cdn/sjj_H.epub'}}]

    def api(pattern, lang):
        apis.append(pattern)
        return media

    def urlopen(req, timeout=None):
        urls.append(req.full_url)
        assert req.headers['User-agent'] == jwpub_align.UA['User-Agent']
        if isinstance(epub, Exception):
            raise epub
        return _Resp(epub)

    monkeypatch.setattr(jwpub_align, 'fetch_media_json', api)
    monkeypatch.setattr(W.urllib.request, 'urlopen', urlopen)
    return urls, apis


CFG = {'recordings': {'api': 'rec{lang}'}, 'text': {'epub_api': 'epub{lang}'}}
GOOD = {101: _x(101, 'One'), 102: _x(102, 'Two'), 103: _x(103, 'Three')}


def test_fetch_all_end_to_end(tmp_path, monkeypatch):
    urls, apis = _setup(monkeypatch, _epub(GOOD))
    logs = []
    W.fetch_all(CFG, tmp_path, 'H', [3, 1], log=logs.append)
    assert urls == ['https://cdn/sjj_H.epub']
    assert sorted(apis) == ['epub{lang}', 'rec{lang}']
    assert W.load(tmp_path, 'H', 1) == {3: 'One'}
    assert W.load(tmp_path, 'H', 3) == {3: 'Three'}
    assert W.load(tmp_path, 'H', 2) == {}
    d = json.loads(W.cache_path(tmp_path, 'H', 1).read_text(encoding='utf-8'))
    assert d['source'] == 'https://cdn/sjj_H.epub'
    assert d['docid'] == 101
    assert W.valid_epub(W.epub_path(tmp_path, 'H'))
    assert not list((tmp_path / 'epub').glob('*.part'))
    assert len(logs) == 3
    assert logs[-1].endswith('2 song(s) from the EPUB, 0 from web pages')


def test_fetch_all_reports_failures_at_end(tmp_path, monkeypatch):
    _setup(monkeypatch, _epub({101: _x(101, 'One'), 102: _x(999, 'Wrong')}))
    with pytest.raises(W.WebTextError, match=r'(?s)1 song\(s\) failed.*song 2: ') as e:
        W.fetch_all(CFG, tmp_path, 'H', [1, 2], log=lambda s: None)
    assert 'song 1' not in str(e.value)
    assert W.load(tmp_path, 'H', 1) == {3: 'One'}
    assert W.load(tmp_path, 'H', 2) == {}


def test_fetch_all_cache_and_force(tmp_path, monkeypatch):
    urls, apis = _setup(monkeypatch, _epub(GOOD))
    W.fetch_all(CFG, tmp_path, 'H', [1, 2], log=lambda s: None)
    assert len(urls) == 1
    assert len(apis) == 2
    W.fetch_all(CFG, tmp_path, 'H', [1, 2], log=lambda s: None)       # all cached: no request at all
    assert len(urls) == 1
    assert len(apis) == 2
    W.cache_path(tmp_path, 'H', 2).write_text('garbage', encoding='utf-8')
    W.fetch_all(CFG, tmp_path, 'H', [1, 2], log=lambda s: None)       # the corrupt one: EPUB kept, not downloaded again
    assert len(urls) == 1
    assert W.load(tmp_path, 'H', 2) == {3: 'Two'}
    W.fetch_all(CFG, tmp_path, 'H', [1, 2], force=True, log=lambda s: None)
    assert len(urls) == 2


def test_invalid_epub_is_downloaded_again(tmp_path, monkeypatch):
    urls, _ = _setup(monkeypatch, _epub(GOOD))
    dest = W.epub_path(tmp_path, 'H')
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b'not a zip')
    W.fetch_all(CFG, tmp_path, 'H', [1], log=lambda s: None)
    assert len(urls) == 1
    assert W.valid_epub(dest)


def test_download_rejects_invalid_download(tmp_path, monkeypatch):
    _setup(monkeypatch, b'junk')
    dest = tmp_path / 'e' / 'x.epub'
    with pytest.raises(W.WebTextError, match='not a valid EPUB'):
        W.download_epub('https://cdn/x.epub', dest)
    assert not dest.exists()
    assert not list(dest.parent.glob('*.part'))
    _setup(monkeypatch, _epub({}, opf=False))                          # a zip without content.opf
    with pytest.raises(W.WebTextError, match='not a valid EPUB'):
        W.download_epub('https://cdn/x.epub', dest)


def test_download_network_error(tmp_path, monkeypatch):
    _setup(monkeypatch, OSError('boom'))
    with pytest.raises(OSError, match='boom'):
        W.download_epub('https://cdn/x.epub', tmp_path / 'x.epub')
    assert not list(tmp_path.glob('*'))


def test_fetch_all_no_epub_in_api(tmp_path, monkeypatch):
    _setup(monkeypatch, _epub(GOOD), epub_api=False)
    with pytest.raises(W.WebTextError, match='no EPUB url for language H'):
        W.fetch_all(CFG, tmp_path, 'H', [1], log=lambda s: None)


def test_fetch_all_missing_docid(tmp_path, monkeypatch):
    _setup(monkeypatch, _epub(GOOD))
    with pytest.raises(W.WebTextError, match='song 9: no docid'):
        W.fetch_all(CFG, tmp_path, 'H', [9], log=lambda s: None)


def test_nothing_to_do_makes_no_api_request(tmp_path, monkeypatch):
    W._write(tmp_path, 'H', 1, 1, 'u', {3: 'a'})
    monkeypatch.setattr(jwpub_align, 'fetch_media_json', lambda *a: pytest.fail('request'))
    W.fetch_all(CFG, tmp_path, 'H', [1])


PAGE = ('<html><p data-pid="2">T</p><p data-pid="3" data-docid="{d}">{t}</p>'
        '<p data-pid="4" data-docid="{d}">Second &amp; line</p></html>')


def _pages(monkeypatch, epub, pages):
    """urlopen serving the EPUB and, per docid, a page body (or an exception); returns the log of requested URLs."""
    urls, sleeps = [], []
    _setup(monkeypatch, epub)

    def urlopen(req, timeout=None):
        urls.append(req.full_url)
        if req.full_url.endswith('.epub'):
            return _Resp(epub)
        what = pages[int(req.full_url.rsplit('docid=', 1)[1])]
        if isinstance(what, Exception):
            raise what
        return _Resp(what.encode('utf-8'))

    monkeypatch.setattr(W.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(W.time, 'sleep', sleeps.append)
    return urls, sleeps


def test_parse_page():
    assert W.parse_page(PAGE.format(d=5, t='One'), 5) == {3: 'One', 4: 'Second & line'}
    with pytest.raises(W.WebTextError, match='no data-pid'):
        W.parse_page('<html></html>', 5)
    other_doc_page = PAGE.format(d=6, t='x')
    with pytest.raises(W.WebTextError, match=r'document \[\'6\'\], not 5'):
        W.parse_page(other_doc_page, 5, 'H', 7, 'http://u')
    with pytest.raises(W.WebTextError, match='no paragraph text left'):
        W.parse_page('<p data-pid="3" data-docid="5"> </p>', 5)
    assert W.page_url('H', 7) == 'https://www.jw.org/finder?wtlocale=H&docid=7'


def test_song_without_epub_member_comes_from_its_page_with_a_pause(tmp_path, monkeypatch):
    pages = {102: PAGE.format(d=102, t='Two'), 103: PAGE.format(d=103, t='Three')}
    urls, sleeps = _pages(monkeypatch, _epub({101: _x(101, 'One')}), pages)     # 102 and 103 are not in the EPUB
    logs = []
    cfg = {**CFG, 'text': {'epub_api': 'epub{lang}', 'pause_s': 0.25}}
    W.fetch_all(cfg, tmp_path, 'H', [1, 2, 3], log=logs.append)
    assert W.load(tmp_path, 'H', 1) == {3: 'One'}
    assert W.load(tmp_path, 'H', 2) == {3: 'Two', 4: 'Second & line'}
    d = json.loads(W.cache_path(tmp_path, 'H', 2).read_text(encoding='utf-8'))
    assert d['source'] == 'https://www.jw.org/finder?wtlocale=H&docid=102'
    assert json.loads(W.cache_path(tmp_path, 'H', 1).read_text(encoding='utf-8'))['source'] == 'https://cdn/sjj_H.epub'
    assert [u for u in urls if 'finder' in u] == [W.page_url('H', 102), W.page_url('H', 103)]
    assert sleeps == [0.25]                                      # between the two page requests only
    assert logs[-1] == 'text of language H: 1 song(s) from the EPUB, 2 from web pages (2, 3)'


def test_page_fallback_failure_is_a_real_failure_and_retries(tmp_path, monkeypatch):
    pages = {102: OSError('boom'), 103: PAGE.format(d=999, t='wrong')}
    urls, sleeps = _pages(monkeypatch, _epub({101: _x(101, 'One')}), pages)
    cfg = {**CFG, 'text': {'epub_api': 'epub{lang}', 'pause_s': 0, 'retries': 1}}
    with pytest.raises(W.WebTextError, match=r'(?s)2 song\(s\) failed.*song 2: boom.*song 3: .*not 103') as e:
        W.fetch_all(cfg, tmp_path, 'H', [1, 2, 3], log=lambda s: None)
    assert 'song 1' not in str(e.value)
    assert urls.count(W.page_url('H', 102)) == 2                  # one retry
    assert sleeps[0] == 2                                         # the retry pause
    assert W.load(tmp_path, 'H', 1) == {3: 'One'}
    assert W.load(tmp_path, 'H', 2) == {}


def test_fetch_song_one_request(monkeypatch):
    _pages(monkeypatch, b'', {5: PAGE.format(d=5, t='Solo')})
    assert W.fetch_song('H', 1, 5) == {3: 'Solo', 4: 'Second & line'}


def test_page_songs_are_read_from_the_page_although_the_epub_has_them(tmp_path, monkeypatch):
    pages = {102: PAGE.format(d=102, t='Page two')}
    urls, _ = _pages(monkeypatch, _epub(GOOD), pages)                # the EPUB has 101-103
    cfg = {**CFG, 'text': {'epub_api': 'epub{lang}', 'page_songs': {'H': [2], 'E': [1]}}}
    W.fetch_all(cfg, tmp_path, 'H', [1, 2], log=lambda s: None)
    assert W.load(tmp_path, 'H', 1) == {3: 'One'}
    assert W.load(tmp_path, 'H', 2)[3] == 'Page two'
    assert [u for u in urls if 'finder' in u] == [W.page_url('H', 102)]    # only song 2, only in language H
    W.fetch_all(cfg, tmp_path, 'H', [1, 2], log=lambda s: None)       # cached from the page: nothing again
    assert [u for u in urls if 'finder' in u] == [W.page_url('H', 102)]


def test_page_song_with_an_old_epub_cache_is_fetched_again(tmp_path, monkeypatch):
    pages = {102: PAGE.format(d=102, t='Page two')}
    urls, _ = _pages(monkeypatch, _epub(GOOD), pages)
    W.fetch_all(CFG, tmp_path, 'H', [2], log=lambda s: None)          # first cached from the EPUB
    assert W.load(tmp_path, 'H', 2) == {3: 'Two'}
    assert W.cached_source(tmp_path, 'H', 2).endswith('.epub')
    cfg = {**CFG, 'text': {'epub_api': 'epub{lang}', 'page_songs': {'H': [2]}}}
    W.fetch_all(cfg, tmp_path, 'H', [2], log=lambda s: None)
    assert W.load(tmp_path, 'H', 2)[3] == 'Page two'
    assert W.cached_source(tmp_path, 'H', 99) == ''
