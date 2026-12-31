"""Mutation step 178: sjjrs.jwpub_align - exact values, call arguments and error handlers."""
import io
import json
import pathlib
import sqlite3
import sys
import zipfile

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import jwpub_align as ja  # noqa: E402


def _make_jwpub(tmp_path, symbol_sql="'sjj'", issue=20240100, short_sql="'Short'", docs=()):
    dbp = tmp_path / 'build.db'
    con = sqlite3.connect(str(dbp))
    con.execute('create table Publication (MepsLanguageIndex, Symbol, Year, IssueTagNumber, ShortTitle, Title)')
    con.execute(f"insert into Publication values (7, {symbol_sql}, 2024, {issue}, {short_sql}, 'Full')")
    con.execute('create table Document (DocumentId integer, ChapterNumber integer, Content blob)')
    for d in docs:
        con.execute('insert into Document values (?, ?, ?)', d)
    con.commit()
    con.close()
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, 'w') as z:
        z.writestr('x.db', dbp.read_bytes())
    jw = tmp_path / 'a.jwpub'
    with zipfile.ZipFile(jw, 'w') as z:
        z.writestr('contents', inner.getvalue())
    return jw


def test_tsec_exact():
    assert ja.tsec('1:02:03.5') == 3600 + 120 + 3.5
    assert ja.tsec('0:00:01.25') == 1.25


class _Resp:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        d, self.data = self.data[:n] if n >= 0 else self.data, (self.data[n:] if n >= 0 else b'')
        return d


def _zip(data=b'DATA'):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('contents', data)
    return buf.getvalue()


def test_download_jwpub_call_details(tmp_path, monkeypatch):
    calls = {}
    payload = _zip()                                 # once: a zip holds the time it was made

    def fake_urlopen(req, *args, **kw):
        calls['req'] = req
        calls['args'] = args
        calls['kw'] = kw
        return _Resp(payload)
    monkeypatch.setattr(ja.urllib.request, 'urlopen', fake_urlopen)
    replaced = []
    orig_replace = pathlib.Path.replace

    def spy_replace(self, target):
        replaced.append(self.name)
        return orig_replace(self, target)
    monkeypatch.setattr(pathlib.Path, 'replace', spy_replace)

    dest = tmp_path / 'a' / 'b' / 'f.jwpub'          # nested: parents=True needed
    assert ja.download_jwpub('http://x/y', dest) == dest
    assert dest.read_bytes() == payload
    assert calls['req'].full_url == 'http://x/y'
    assert calls['req'].get_header('User-agent') == ja.UA['User-Agent']
    assert calls['kw'] == {'timeout': 120}
    assert calls['args'] == ()
    assert replaced == ['f.part']
    # existing parent directory (exist_ok) and an already existing destination
    dest2 = tmp_path / 'a' / 'b' / 'g.jwpub'
    ja.download_jwpub('http://x/z', dest2)
    assert dest2.read_bytes() == payload
    calls.clear()
    assert ja.download_jwpub('http://x/z', dest2) == dest2
    assert calls == {}


def test_extract_db_explicit_cache(tmp_path):
    jw = _make_jwpub(tmp_path)
    target = tmp_path / 'sub.db'
    assert ja.extract_db(jw, str(target)) == target
    assert target.exists()
    assert not jw.with_suffix('.db').exists()
    assert ja.extract_db(jw) == jw.with_suffix('.db')


def test_extract_db_refreshes_stale_db_only(tmp_path):
    import os
    jw = _make_jwpub(tmp_path)
    db = jw.with_suffix('.db')
    db.write_bytes(b'old')
    os.utime(db, (1000, 1000))
    os.utime(jw, (2000, 2000))
    assert ja.extract_db(jw) == db
    assert db.read_bytes() != b'old'                 # older than the jwpub: rewritten
    db.write_bytes(b'new')
    os.utime(db, (3000, 3000))
    ja.extract_db(jw)
    assert db.read_bytes() == b'new'                 # newer: kept


def test_extract_db_missing_jwpub_keeps_db(tmp_path):
    db = tmp_path / 'x.db'
    db.write_bytes(b'db')
    assert ja.extract_db(tmp_path / 'x.jwpub') == db
    assert db.read_bytes() == b'db'


def test_book_names_replace_handler(tmp_path):
    jw = _make_jwpub(tmp_path, short_sql="cast(x'41ff' as text)")
    assert ja.book_names(jw) == ('A�', 'Full')


def test_load_manifest_markers_reads_utf8(tmp_path, monkeypatch):
    p = tmp_path / 'm.json'
    p.write_text(json.dumps({'1': {'markers': [['0:00:01.5', '0:00:02.0', 9]]}}), encoding='utf-8')
    seen = []
    orig = pathlib.Path.read_text

    def spy(self, *a, **kw):
        seen.append(kw.get('encoding', a[0] if a else None))
        return orig(self, *a, **kw)
    monkeypatch.setattr(pathlib.Path, 'read_text', spy)
    assert ja.load_manifest_markers(p) == {1: [(9, 1.5, 2.0)]}
    assert seen == ['utf-8']


def _fake_api(monkeypatch, payload):
    calls = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_request(url, **kw):
        calls['request'] = (url, kw)
        return ('REQ', url)

    def fake_urlopen(*args, **kw):
        calls['urlopen'] = (args, kw)
        return Resp(json.dumps(payload).encode())

    monkeypatch.setattr(ja.urllib.request, 'Request', fake_request)
    monkeypatch.setattr(ja.urllib.request, 'urlopen', fake_urlopen)
    return calls


def _payload():
    def mk(url, dur=None, markers=None):
        f = {'file': {'url': url}}
        if dur is not None:
            f['duration'] = dur
        if markers is not None:
            f['markers'] = {'markers': markers}
        return f
    mm = [{'mepsParagraphId': 7, 'startTime': '0:00:01.5', 'duration': '0:00:02.0'}]
    return {'files': {'H': {'MP3': [
        mk('http://x/other.mp3'),
        mk('http://x/sjjm_H_002.mp3', 12.5, mm),
        mk('http://x/sjjm_H_003.mp3'),
    ]}}}


def test_fetch_all_markers_request_and_skip(monkeypatch):
    calls = _fake_api(monkeypatch, _payload())
    out = ja.fetch_all_markers('http://api/{lang}', 'H')
    assert calls['request'] == ('http://api/H', {'headers': ja.UA})
    assert calls['urlopen'] == ((('REQ', 'http://api/H'),), {'timeout': 60})
    assert out == {2: [(7, 1.5, 2.0)], 3: []}


def test_fetch_media_info_request_and_skip(monkeypatch):
    calls = _fake_api(monkeypatch, _payload())
    out = ja.fetch_media_info('http://api/{lang}', 'H')
    assert calls['request'] == ('http://api/H', {'headers': ja.UA})
    assert calls['urlopen'] == ((('REQ', 'http://api/H'),), {'timeout': 60})
    assert out == {2: (12.5, [(7, 1.5, 2.0)]), 3: (0.0, [])}


def test_fetch_api_markers_default_empty(monkeypatch):
    _fake_api(monkeypatch, _payload())
    assert ja.fetch_api_markers('http://api/{lang}', 'H', 2) == [(7, 1.5, 2.0)]
    assert ja.fetch_api_markers('http://api/{lang}', 'H', 99) == []


def test_download_jwpub_for_builds_url_and_dest(monkeypatch, tmp_path):
    """Mutation step 221: url from jw[lang]['url'], dest = data/dir/file_pattern.format(lang=lang)."""
    calls = []

    def fake(url, dest, force=False):
        calls.append((url, dest, force))
        return 'result'

    monkeypatch.setattr(ja, 'download_jwpub', fake)
    jw = {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub',
          'H': {'url': 'http://h'}, 'E': {'url': 'http://e'}}
    assert ja.download_jwpub_for(jw, 'E', str(tmp_path)) == 'result'
    assert calls == [('http://e', tmp_path / 'jwpub' / 'sjj_E.jwpub', False)]
    ja.download_jwpub_for(jw, 'E', str(tmp_path), True)
    assert calls[-1][2] is True
