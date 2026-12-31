import io
import json
import sqlite3
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from sjjrs import jwpub_align as JA


def test_tsec_parses_hms():
    assert JA.tsec('00:01:11.540') == pytest.approx(71.540)


def _zip_db(db_path, jwpub_path):
    with zipfile.ZipFile(jwpub_path, 'w') as outer:
        inner_buf = io.BytesIO()
        with zipfile.ZipFile(inner_buf, 'w') as inner:
            inner.writestr(db_path.name, db_path.read_bytes())
        outer.writestr('contents', inner_buf.getvalue())
    return jwpub_path


def test_book_names_come_from_the_publication_row_without_its_quotes(tmp_path):
    db_path = tmp_path / 'sjj_E.db'
    con = sqlite3.connect(str(db_path))
    con.execute('create table Publication (Title text, ShortTitle text)')
    con.execute('insert into Publication values (?, ?)', ('“Test  Songs” for All', '“Test Songs”'))
    con.commit()
    con.close()
    (tmp_path / 'built').mkdir()                                  # away from db_path: extract_db's cache is next to the jwpub
    jwpub = _zip_db(db_path, tmp_path / 'built' / 'sjj_E.jwpub')
    assert JA.book_names(jwpub) == ('Test Songs', 'Test Songs for All')


def test_book_names_fall_back_without_a_readable_jwpub(tmp_path):
    assert JA.book_names(tmp_path / 'missing.jwpub') == JA.BOOK_FALLBACK
    db_path = tmp_path / 'sjj_X.db'
    con = sqlite3.connect(str(db_path))
    con.execute('create table Publication (Title text, ShortTitle text)')
    con.execute('insert into Publication values (?, ?)', (None, '""'))
    con.commit()
    con.close()
    (tmp_path / 'built').mkdir()
    assert JA.book_names(_zip_db(db_path, tmp_path / 'built' / 'sjj_X.jwpub')) == JA.BOOK_FALLBACK
    (tmp_path / 'built' / 'sjj_X.db').unlink()
    (tmp_path / 'built' / 'sjj_X.jwpub').write_bytes(b'not a zip')
    assert JA.book_names(tmp_path / 'built' / 'sjj_X.jwpub') == JA.BOOK_FALLBACK


def _jwpub_bytes(member='contents'):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(member, b'inner')
    return buf.getvalue()


class FakeResp:
    def __init__(self, data):
        self.data = io.BytesIO(data)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.data.read(n)


def _serve(monkeypatch, data):
    monkeypatch.setattr(JA.urllib.request, 'urlopen', lambda req, timeout=120: FakeResp(data))


def test_valid_jwpub(tmp_path):
    good = tmp_path / 'good.jwpub'
    good.write_bytes(_jwpub_bytes())
    other = tmp_path / 'other.jwpub'
    other.write_bytes(_jwpub_bytes('manifest.json'))
    html = tmp_path / 'html.jwpub'
    html.write_bytes(b'<html>not found</html>')
    assert JA.valid_jwpub(good)
    assert not JA.valid_jwpub(other)
    assert not JA.valid_jwpub(html)
    assert not JA.valid_jwpub(tmp_path / 'missing.jwpub')


def test_download_jwpub_skips_an_existing_valid_file_unless_forced(tmp_path, monkeypatch):
    dest = tmp_path / 'sjj_H.jwpub'
    dest.write_bytes(_jwpub_bytes())
    monkeypatch.setattr(JA.urllib.request, 'urlopen', MagicMock(side_effect=AssertionError('should not fetch')))
    assert JA.download_jwpub('http://example/sjj_H.jwpub', dest) == dest
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('contents', b'newer')
    _serve(monkeypatch, buf.getvalue())
    JA.download_jwpub('http://example/sjj_H.jwpub', dest, force=True)
    assert dest.read_bytes() == buf.getvalue()


def test_download_jwpub_writes_atomically(tmp_path, monkeypatch):
    dest = tmp_path / 'sub' / 'sjj_H.jwpub'
    data = _jwpub_bytes()
    _serve(monkeypatch, data)
    out = JA.download_jwpub('http://example/sjj_H.jwpub', dest)
    assert out == dest
    assert dest.read_bytes() == data
    assert not dest.with_suffix('.part').exists()


def test_download_jwpub_rejects_an_html_answer(tmp_path, monkeypatch):
    dest = tmp_path / 'sjj_H.jwpub'
    _serve(monkeypatch, b'<html>moved</html>')
    with pytest.raises(IOError, match='^the answer is not a jwpub file$'):
        JA.download_jwpub('http://example/sjj_H.jwpub', dest)
    assert not dest.exists()
    assert not dest.with_suffix('.part').exists()


def test_download_jwpub_replaces_an_existing_invalid_file(tmp_path, monkeypatch):
    dest = tmp_path / 'sjj_H.jwpub'
    dest.write_bytes(b'<html>old error page</html>')
    data = _jwpub_bytes()
    _serve(monkeypatch, data)
    JA.download_jwpub('http://example/sjj_H.jwpub', dest)
    assert dest.read_bytes() == data


def test_failed_forced_download_keeps_the_old_file(tmp_path, monkeypatch):
    dest = tmp_path / 'sjj_H.jwpub'
    old = _jwpub_bytes()
    dest.write_bytes(old)
    _serve(monkeypatch, b'<html>moved</html>')
    with pytest.raises(IOError):
        JA.download_jwpub('http://example/sjj_H.jwpub', dest, force=True)
    assert dest.read_bytes() == old
    assert not dest.with_suffix('.part').exists()


def _fake_api_json(entries):
    return {'files': {'H': {'MP3': entries}}}


def _marker_entry(n, markers):
    return {'file': {'url': f'https://cfp2.jw-cdn.org/a/x/1/o/sjjm_H_{n:03d}.mp3'},
            'markers': {'markers': markers}}


def test_fetch_all_markers_keeps_mepsparagraphid(monkeypatch):
    entries = [_marker_entry(136, [{'startTime': '00:00:11.540', 'duration': '00:00:06.921', 'mepsParagraphId': 4},
                                   {'startTime': '00:00:18.462', 'duration': '00:00:05.604', 'mepsParagraphId': 5}]),
              _marker_entry(1, [])]
    data = _fake_api_json(entries)

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(data).encode('utf-8')
    monkeypatch.setattr(JA.urllib.request, 'urlopen', lambda req, timeout=60: FakeResp())
    out = JA.fetch_all_markers('http://api/{lang}', 'H')
    assert out[136] == [(4, pytest.approx(11.540), pytest.approx(6.921)), (5, pytest.approx(18.462), pytest.approx(5.604))]
    assert out[1] == []
    assert JA.fetch_api_markers('http://api/{lang}', 'H', 136)[0][0] == 4


def test_load_manifest_markers_reads_the_cached_mepsparagraphid(tmp_path):
    manifest = {'10': {'markers': [['00:00:11.159', '00:00:04.709', 4], ['00:00:15.869', '00:00:04.503', 5]]},
               '11': {'markers': []}}
    p = tmp_path / 'manifest.json'
    p.write_text(json.dumps(manifest), encoding='utf-8')
    out = JA.load_manifest_markers(p)
    assert out[10] == [(4, pytest.approx(11.159), pytest.approx(4.709)), (5, pytest.approx(15.869), pytest.approx(4.503))]
    assert out[11] == []


def test_load_manifest_markers_is_empty_for_a_missing_file(tmp_path):
    assert JA.load_manifest_markers(tmp_path / 'missing.json') == {}


def test_load_manifest_markers_is_empty_for_a_pre_mepsparagraphid_manifest(tmp_path):
    p = tmp_path / 'manifest.json'
    p.write_text(json.dumps({'10': {'markers': [['00:00:11.159', '00:00:04.709']]}}), encoding='utf-8')
    assert JA.load_manifest_markers(p) == {}


def test_fetch_media_info_gives_the_duration_and_the_markers(monkeypatch):
    entries = [{**_marker_entry(162, [{'startTime': '00:00:16.874', 'duration': '00:00:05.219', 'mepsParagraphId': 4}]), 'duration': 251.5},
               {**_marker_entry(164, []), 'duration': 250.096}, {'file': {'url': 'https://x/other.mp3'}}]
    data = _fake_api_json(entries)

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(data).encode('utf-8')
    monkeypatch.setattr(JA.urllib.request, 'urlopen', lambda req, timeout=60: FakeResp())
    out = JA.fetch_media_info('http://api/{lang}', 'H')
    assert out[162] == (251.5, [(4, pytest.approx(16.874), pytest.approx(5.219))])
    assert out[164] == (250.096, [])
    assert set(out) == {162, 164}


def _patch_api(monkeypatch, data):
    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(data).encode('utf-8')
    monkeypatch.setattr(JA.urllib.request, 'urlopen', lambda req, timeout=60: FakeResp())


def test_markers_without_an_id_are_skipped_instead_of_raising(monkeypatch):
    marks = [{'startTime': '00:00:01.000', 'duration': '00:00:02.000'},
             {'startTime': '00:00:03.000', 'duration': '00:00:02.000', 'mepsParagraphId': 7}]
    entry = {**_marker_entry(5, marks), 'duration': 100}
    _patch_api(monkeypatch, _fake_api_json([entry, {'file': {'url': 'https://x/sjjm_H_5.mp3'}}]))
    assert JA.fetch_all_markers('http://api/{lang}', 'H') == {5: [(7, pytest.approx(3.0), pytest.approx(2.0))]}
    assert JA.fetch_media_info('http://api/{lang}', 'H') == {5: (100.0, [(7, pytest.approx(3.0), pytest.approx(2.0))])}


def test_media_files_ignores_names_that_do_not_match():
    data = _fake_api_json([_marker_entry(3, []), {'file': {'url': 'https://x/sjjm_E_004.mp3'}},
                           {'file': {'url': 'https://x/sjjm_H_004.mp3.bak'}}])
    assert [n for n, _f, _raw in JA.media_files(data, 'H')] == [3]


def test_download_jwpub_failing_before_the_part_file_exists_raises_the_original_error(tmp_path, monkeypatch):
    def refuse(req, timeout=120):
        raise ConnectionError('offline')
    monkeypatch.setattr(JA.urllib.request, 'urlopen', refuse)
    with pytest.raises(ConnectionError, match='offline'):         # not a FileNotFoundError of the missing .part file
        JA.download_jwpub('http://example/sjj_H.jwpub', tmp_path / 'sjj_H.jwpub')


def test_extract_db_keeps_a_cache_exactly_as_new_as_the_jwpub(tmp_path):
    import os
    db_path = tmp_path / 'src' / 'sjj_E.db'
    db_path.parent.mkdir()
    db_path.write_bytes(b'fresh database')
    jwpub = _zip_db(db_path, tmp_path / 'sjj_E.jwpub')
    cache = tmp_path / 'sjj_E.db'
    cache.write_bytes(b'cached')
    t = jwpub.stat().st_mtime
    os.utime(cache, (t, t))
    assert JA.extract_db(jwpub) == cache
    assert cache.read_bytes() == b'cached'
    os.utime(cache, (t - 10, t - 10))                                # older than the jwpub: extracted again
    JA.extract_db(jwpub)
    assert cache.read_bytes() == b'fresh database'
