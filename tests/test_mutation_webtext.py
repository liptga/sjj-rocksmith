"""Pinning tests for sjjrs.webtext found by mutation testing."""
import io
import json
import zipfile
from pathlib import Path

import pytest

from sjjrs import webtext as W


def _epub_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(W.OPF, '<package/>')
    return buf.getvalue()


def test_epub_path():
    assert W.epub_path('d', 'H') == Path('d') / 'epub' / 'sjj_H.epub'


def test_download_epub_keeps_a_valid_file_by_default(tmp_path, monkeypatch):
    dest = tmp_path / 'sjj_H.epub'
    dest.write_bytes(_epub_bytes())
    monkeypatch.setattr(W.urllib.request, 'urlopen', lambda *a, **k: pytest.fail('downloaded'))
    assert W.download_epub('https://cdn/x', dest) == dest


def test_download_epub_into_a_new_nested_dir_with_timeout_and_part_file(tmp_path, monkeypatch):
    dest = tmp_path / 'a' / 'b' / 'sjj_H.epub'
    seen = {}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, **kw):
        seen['kw'] = kw
        return R(_epub_bytes())

    checked = []
    real_valid = W.valid_epub

    def valid(p):
        checked.append(Path(p).name)
        return real_valid(p)

    monkeypatch.setattr(W.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(W, 'valid_epub', valid)
    assert W.download_epub('https://cdn/x', dest, force=True) == dest
    assert seen['kw'] == {'timeout': W.TIMEOUT_S}
    assert checked == ['sjj_H.epub.part']
    assert W.valid_epub(dest) is not False
    assert sorted(p.name for p in dest.parent.iterdir()) == ['sjj_H.epub']


def test_parse_xhtml_replaces_bad_utf8():
    raw = b'<body class="docId-5"><p data-pid="3">a\xffb</p></body>'
    assert W.parse_xhtml(raw, 5) == {3: 'a�b'}


def test_parse_xhtml_error_names_the_found_ids():
    with pytest.raises(W.WebTextError, match=r"the document is \?, not 5 "):
        W.parse_xhtml('<p data-pid="3">a</p>', 5)
    with pytest.raises(W.WebTextError, match=r"the document is \['6'\], not 5 "):
        W.parse_xhtml('<body class="docId-6"><p data-pid="3">a</p></body>', 5)


def test_parse_page_error_messages():
    with pytest.raises(W.WebTextError) as e:
        W.parse_page('<p>x</p>', 7)
    assert str(e.value) == f'no data-pid in the page (song ?, language ?, {W.page_url("?", 7)})'
    with pytest.raises(W.WebTextError) as e:
        W.parse_page('<p>x</p>', 7, lang='H', n=3)
    assert str(e.value) == 'no data-pid in the page (song 3, language H, https://www.jw.org/finder?wtlocale=H&docid=7)'
    with pytest.raises(W.WebTextError) as e:
        W.parse_page('<p data-pid="3">x</p>', 7, lang='H', n=3, url='https://u')
    assert str(e.value) == 'the page is document ?, not 7 (song 3, language H, https://u)'


def test_load_and_cached_source_read_utf8(tmp_path):
    p = W.cache_path(tmp_path, 'H', 1)
    p.parent.mkdir(parents=True)
    p.write_bytes(json.dumps({'source': 'ő-src', 'paragraphs': {'3': 'Ég és föld'}},
                             ensure_ascii=False).encode('utf-8'))
    assert W.load(tmp_path, 'H', 1) == {3: 'Ég és föld'}
    assert W.cached_source(tmp_path, 'H', 1) == 'ő-src'


def test_cached_source_without_source_key(tmp_path):
    p = W.cache_path(tmp_path, 'H', 2)
    p.parent.mkdir(parents=True)
    p.write_text('{"paragraphs": {}}', encoding='utf-8')
    assert W.cached_source(tmp_path, 'H', 2) == ''


def test_write_file_format(tmp_path, monkeypatch):
    data = tmp_path / 'x' / 'data'                 # two missing levels above mp3/
    written = []
    real = Path.write_text

    def write_text(self, *a, **k):
        written.append(self.name)
        return real(self, *a, **k)

    monkeypatch.setattr(Path, 'write_text', write_text)
    W._write(data, 'H', 4, 99, 'src', {3: 'Ég'})
    assert written == ['sjjm_H_004_text.json.part']
    raw = W.cache_path(data, 'H', 4).read_bytes().decode('utf-8')
    lines = raw.splitlines()
    assert lines[1] == ' "lang": "H",'
    assert ' "paragraphs": {' in lines
    assert '  "3": "Ég"' in lines
    assert sorted(p.name for p in (data / 'mp3').iterdir()) == ['sjjm_H_004_text.json']


# ---- step 02: _get_page, _fetch_page, fetch_song, fetch_all ----

from sjjrs import jwpub_align  # noqa: E402


class _PageResp(io.BytesIO):
    """A urlopen answer; `final` is the URL after redirects (None: a response without geturl)."""

    def __init__(self, body, final=None):
        super().__init__(body)
        if final is not None:
            self.geturl = lambda: final

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _page(docid, text):
    return f'<p data-pid="3" data-docid="{docid}">{text}</p>'.encode('utf-8')


def _serve(monkeypatch, answers):
    """urlopen giving the answers in order (an exception is raised); returns the calls and the sleeps."""
    calls, sleeps = [], []
    answers = list(answers)

    def urlopen(req, **kw):
        calls.append((req.full_url, req.headers.get('User-agent'), kw))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(W.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(W.time, 'sleep', sleeps.append)
    return calls, sleeps


def test_get_page_request_redirect_and_bad_utf8(monkeypatch):
    calls, _ = _serve(monkeypatch, [_PageResp(b'a\xffb', final='https://www.jw.org/hu/song-5')])
    assert W._get_page('H', 5) == ('https://www.jw.org/hu/song-5', 'a\ufffdb')
    assert calls == [(W.page_url('H', 5), jwpub_align.UA['User-Agent'], {'timeout': W.PAGE_TIMEOUT_S})]


def test_get_page_without_geturl_uses_the_request_url(monkeypatch):
    _serve(monkeypatch, [_PageResp(b'x')])
    assert W._get_page('H', 5) == (W.page_url('H', 5), 'x')


def test_get_page_retry_pauses_grow(monkeypatch):
    calls, sleeps = _serve(monkeypatch, [OSError('a'), OSError('b'), _PageResp(b'ok')])
    assert W._get_page('H', 5)[1] == 'ok'
    assert sleeps == [2, 4]
    assert len(calls) == 3
    calls, sleeps = _serve(monkeypatch, [OSError('a'), OSError('b'), OSError('c')])
    with pytest.raises(OSError, match='c'):
        W._get_page('H', 5)
    assert sleeps == [2, 4]
    assert len(calls) == 3


def test_fetch_page_and_fetch_song_errors_name_song_language_and_final_url(monkeypatch):
    _serve(monkeypatch, [_PageResp(_page(5, 'Solo'), final='https://r/5')])
    assert W._fetch_page('H', 7, 5) == ('https://r/5', {3: 'Solo'})
    _serve(monkeypatch, [_PageResp(_page(6, 'x'), final='https://r/6')])
    with pytest.raises(W.WebTextError, match=r'not 5 \(song 7, language H, https://r/6\)$'):
        W._fetch_page('H', 7, 5)
    _serve(monkeypatch, [_PageResp(_page(6, 'x'))])
    with pytest.raises(W.WebTextError, match=r'\(song 7, language H, https://www\.jw\.org/finder'):
        W.fetch_song('H', 7, 5)


def _epub(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(W.OPF, '<package/>')
        for docid, text in members.items():
            z.writestr(f'OEBPS/{docid}.xhtml',
                       f'<html><body class="x docId-{docid}"><p data-pid="3">{text}</p></body></html>')
    return buf.getvalue()


def _fetch_all_setup(monkeypatch, epub, pages, docids=(1, 2, 3)):
    """The media API (asked languages recorded), the EPUB and the song pages (docid 100 + n)."""
    langs, sleeps = [], []
    media = {'files': {'H': {'EPUB': [{'file': {'url': 'https://cdn/sjj_H.epub'}}], 'MP3': [
        {'docid': 100 + n if n in docids else None, 'file': {'url': f'https://cdn/sjjm_H_{n:03d}.mp3'}}
        for n in (1, 2, 3)]}}}

    def api(pattern, lang):
        langs.append((pattern, lang))
        return media

    def urlopen(req, **kw):
        if req.full_url.endswith('.epub'):
            return _PageResp(epub)
        docid = int(req.full_url.rsplit('docid=', 1)[1])
        return _PageResp(_page(docid, pages[docid]))

    monkeypatch.setattr(jwpub_align, 'fetch_media_json', api)
    monkeypatch.setattr(W.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(W.time, 'sleep', sleeps.append)
    return langs, sleeps


CFG = {'recordings': {'api': 'rec'}, 'text': {'epub_api': 'epub'}}


def test_fetch_all_logs_and_default_pause(tmp_path, monkeypatch):
    langs, sleeps = _fetch_all_setup(monkeypatch, _epub({101: 'One'}), {102: 'Two', 103: 'Three'})
    logs = []
    W.fetch_all(CFG, tmp_path, 'H', [1, 2, 3], log=logs.append)
    assert sorted(langs) == [('epub', 'H'), ('rec', 'H')]
    assert sleeps == [1.0]                                   # the default pause between the two page requests
    assert logs == ['  1 text ok (1 lines)', '  2 text ok (1 lines) from the web page',
                    '  3 text ok (1 lines) from the web page',
                    'text of language H: 1 song(s) from the EPUB, 2 from web pages (2, 3)']


def test_fetch_all_missing_docid_does_not_stop_the_rest(tmp_path, monkeypatch):
    _fetch_all_setup(monkeypatch, _epub({102: 'Two'}), {}, docids=(2, 3))

    def no_page(lang, n, docid, retries=None):
        raise W.WebTextError(f'page of song {n}, language {lang}')

    monkeypatch.setattr(W, '_fetch_page', no_page)
    logs = []
    with pytest.raises(W.WebTextError) as e:
        W.fetch_all(CFG, tmp_path, 'H', [1, 2, 3], log=logs.append)
    assert W.load(tmp_path, 'H', 2) == {3: 'Two'}
    assert str(e.value) == ('2 song(s) failed for language H:\n  song 1: no docid in the media list\n'
                            '  song 3: page of song 3, language H')
    assert logs[-2] == '  3 text FAILED: page of song 3, language H'


def test_fetch_all_epub_that_cannot_be_opened(tmp_path, monkeypatch):
    _fetch_all_setup(monkeypatch, _epub({}), {})
    bad = tmp_path / 'bad.epub'
    bad.write_bytes(b'not a zip')
    monkeypatch.setattr(W, 'download_epub', lambda *a, **k: bad)
    with pytest.raises(W.WebTextError, match=r'^cannot open .*bad\.epub: '):
        W.fetch_all(CFG, tmp_path, 'H', [1], log=lambda s: None)
