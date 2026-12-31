"""Mutation-killing tests for sjjrs/lyrics.py (step 188)."""
import json
import pathlib

from sjjrs import lyrics as L

CFG = {'recordings': {'api': 'http://x/{lang}', 'language': 'H', 'dir': 'mp3'},
       'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}}
MK = [(1, 4.0, 1.0)]


def _fake_api(monkeypatch, api):
    urls = []

    def fetch(url, lang):
        urls.append((url, lang))
        if lang not in api:
            raise OSError('offline')
        return api[lang]
    monkeypatch.setattr(L.jwpub_align, 'fetch_media_info', fetch)
    return urls


def test_retime_rounds_to_three_decimals():
    own = [(1, 10.0, 2.00049), (2, 12.12349, 1.23456)]
    ref = [(1, 10.0, 1.0)]
    assert L.retime(own, ref) == [(1, 10.0, 2.0), (2, 12.123, 1.235)]
    out = L.retime(own, ref)
    assert isinstance(out[1][1], float)
    assert isinstance(out[1][2], float)


def test_media_info_io_details(tmp_path, monkeypatch):
    urls = _fake_api(monkeypatch, {'E': {10: (251.5, MK)}})
    cfg = {**CFG, 'recordings': {**CFG['recordings'], 'dir': 'a/b'}}      # parents missing
    reads, writes = [], []
    orig_read, orig_write = pathlib.Path.read_text, pathlib.Path.write_text

    def read_text(self, *a, **kw):
        reads.append(kw.get('encoding'))
        return orig_read(self, *a, **kw)

    def write_text(self, *a, **kw):
        writes.append((self.name, kw.get('encoding')))
        return orig_write(self, *a, **kw)
    monkeypatch.setattr(pathlib.Path, 'read_text', read_text)
    monkeypatch.setattr(pathlib.Path, 'write_text', write_text)
    assert L.media_info(cfg, tmp_path, 'E') == {10: (251.5, MK)}
    assert urls == [('http://x/{lang}', 'E')]
    assert (tmp_path / 'a' / 'b' / 'media_E.json').exists()
    assert writes == [('media_E.part', 'utf-8')]
    assert L.media_info(cfg, tmp_path, 'E') == {10: (251.5, MK)}
    assert reads[-1] == 'utf-8'
    assert set(reads) == {'utf-8'}


def test_default_duration_zero_for_a_song_missing_in_the_reference(tmp_path, monkeypatch):
    _fake_api(monkeypatch, {'H': {}, 'Q': {10: (0.3, MK)}})
    assert L.song_markers(CFG, tmp_path, 'Q', 10) == (MK, 'Q')


def test_same_length_tolerance_is_inclusive_and_uses_the_difference(tmp_path, monkeypatch):
    _fake_api(monkeypatch, {'H': {10: (100.0, [])}, 'Q': {10: (100.5, MK)}})
    assert L.song_markers(CFG, tmp_path, 'Q', 10) == (MK, 'Q')
    _fake_api(monkeypatch, {'H': {10: (100.0, [])}, 'Q': {10: (100.51, MK)}})
    assert L.song_markers(CFG, tmp_path / 'other', 'Q', 10) == ([], None)


def test_marker_fallback_config_key(tmp_path, monkeypatch):
    _fake_api(monkeypatch, {'H': {10: (100.0, [])}, 'Q': {10: (100.0, MK)}})
    cfg = {**CFG, 'recordings': {**CFG['recordings'], 'marker_fallback': ['Q']}}
    assert L.song_markers(cfg, tmp_path, 'H', 10) == (MK, 'Q')


def test_song_texts_passes_data_language_and_song_to_webtext(tmp_path, monkeypatch):
    seen = []

    def load(data, lang, n):
        seen.append((data, lang, n))
        return {1: 'a'}
    monkeypatch.setattr(L.webtext, 'load', load)
    assert L.song_texts(tmp_path, 'E', 10) == {1: 'a'}
    assert seen == [(tmp_path, 'E', 10)]