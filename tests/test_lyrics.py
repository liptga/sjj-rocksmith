"""The lyrics markers and texts of the tap window (sjjrs/lyrics.py)."""
import json
import urllib.error

import pytest

from sjjrs import lyrics as L

CFG = {'recordings': {'api': 'http://x/{lang}', 'language': 'H', 'dir': 'mp3'},
       'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}}
HU = [(10, 5.0, 2.0), (11, 7.0, 2.0)]
EN = [(10, 5.3, 2.0), (11, 7.3, 2.0), (12, 9.3, 2.0)]


@pytest.fixture
def media(monkeypatch):
    """Fakes the media API: {lang: {n: (duration, markers)}}; records the languages fetched."""
    api = {}
    calls = []

    def fetch(url, lang):
        calls.append(lang)
        if lang not in api:
            raise urllib.error.URLError('offline')
        return api[lang]
    monkeypatch.setattr(L.jwpub_align, 'fetch_media_info', fetch)
    return api, calls


def _manifest(tmp_path, markers):
    (tmp_path / 'mp3').mkdir(exist_ok=True)
    ms = [[f'00:00:{s:06.3f}', f'00:00:{d:06.3f}', pid] for pid, s, d in markers]
    (tmp_path / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': ms}}), encoding='utf-8')


# ------------------------------------------------------------------ retime / line_at

def test_retime_shifts_onto_the_reference_timeline_and_keeps_its_own_pids():
    assert L.retime(EN, HU) == [(10, 5.0, 2.0), (11, 7.0, 2.0), (12, 9.0, 2.0)]
    assert L.retime([], HU) == []
    assert L.retime(EN, []) == []


def test_line_at_boundaries():
    assert L.line_at(HU, 4.999) == -1
    assert L.line_at(HU, 5.0) == 0
    assert L.line_at(HU, 6.999) == 0
    assert L.line_at(HU, 7.0) == 1
    assert L.line_at(HU, 100.0) == 1
    assert L.line_at([], 3.0) == -1


# ------------------------------------------------------------------ media_info cache

def test_media_info_writes_the_cache_once_and_reuses_it(tmp_path, media):
    api, calls = media
    api['E'] = {10: (251.5, EN)}
    assert L.media_info(CFG, tmp_path, 'E') == {10: (251.5, EN)}
    cache = tmp_path / 'mp3' / 'media_E.json'
    assert json.loads(cache.read_text(encoding='utf-8')) == {'10': [251.5, [list(m) for m in EN]]}
    assert not (tmp_path / 'mp3' / 'media_E.part').exists()
    assert L.media_info(CFG, tmp_path, 'E') == {10: (251.5, EN)}      # tuples again, from the cache
    assert calls == ['E']


def test_media_info_without_network_and_cache_is_empty(tmp_path, media):
    assert L.media_info(CFG, tmp_path, 'E') == {}
    assert not (tmp_path / 'mp3').exists()


def test_media_info_refetches_a_broken_cache(tmp_path, media):
    api, calls = media
    api['E'] = {10: (251.5, EN)}
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'media_E.json').write_text('{broken', encoding='utf-8')
    assert L.media_info(CFG, tmp_path, 'E') == {10: (251.5, EN)}
    assert calls == ['E']


# ------------------------------------------------------------------ song_markers

def test_hungarian_song_uses_its_own_manifest_markers(tmp_path, media):
    _manifest(tmp_path, HU)
    assert L.song_markers(CFG, tmp_path, 'H', 10) == (HU, 'H')
    assert media[1] == []                                    # offline is enough


def test_hungarian_markers_from_the_api_without_a_manifest(tmp_path, media):
    media[0]['H'] = {10: (251.5, HU)}
    assert L.song_markers(CFG, tmp_path, 'H', 10) == (HU, 'H')


def test_english_song_is_retimed_onto_the_hungarian_recording(tmp_path, media):
    _manifest(tmp_path, HU)
    media[0]['E'] = {10: (260.0, EN)}                          # the length does not matter here
    assert L.song_markers(CFG, tmp_path, 'E', 10) == (L.retime(EN, HU), 'E')


def test_english_song_without_own_markers_uses_the_hungarian_ones(tmp_path, media):
    _manifest(tmp_path, HU)
    media[0]['E'] = {10: (251.5, [])}
    assert L.song_markers(CFG, tmp_path, 'E', 10) == (HU, 'H')
    assert L.song_markers(CFG, tmp_path, 'X', 10) == (HU, 'H')    # X offline


def test_english_markers_unshifted_when_the_hungarian_has_none(tmp_path, media):
    media[0]['H'] = {10: (251.5, [])}
    media[0]['E'] = {10: (252.0, EN)}                          # exactly at the tolerance
    assert L.song_markers(CFG, tmp_path, 'E', 10) == (EN, 'E')


def test_english_markers_of_another_length_are_not_used(tmp_path, media):
    media[0]['H'] = {10: (251.5, [])}
    media[0]['E'] = {10: (252.1, EN)}
    media[0]['X'] = {10: (251.5, [(1, 4.0, 1.0)])}
    assert L.song_markers(CFG, tmp_path, 'E', 10) == ([(1, 4.0, 1.0)], 'X')


def test_hungarian_162_borrows_english_markers(tmp_path, media):
    _manifest(tmp_path, [])
    media[0].update(H={10: (251.5, [])}, E={10: (251.5, EN)}, X={10: (251.5, HU)})
    assert L.song_markers(CFG, tmp_path, 'H', 10) == (EN, 'E')


def test_hungarian_162_borrows_german_when_english_is_of_another_length(tmp_path, media):
    media[0].update(H={10: (251.5, [])}, E={10: (252.01, EN)}, X={10: (251.0, HU)})
    assert L.song_markers(CFG, tmp_path, 'H', 10) == (HU, 'X')


def test_no_markers_anywhere(tmp_path, media):
    media[0].update(H={10: (251.5, [])}, E={10: (251.5, [])})
    assert L.song_markers(CFG, tmp_path, 'H', 10) == ([], None)
    cfg = {**CFG, 'recordings': {**CFG['recordings'], 'marker_fallback': ['Z']}}
    media[0]['E'] = {10: (251.5, EN)}
    assert L.song_markers(cfg, tmp_path, 'H', 10) == ([], None)


def test_completely_offline_gives_no_markers(tmp_path, media):
    assert L.song_markers(CFG, tmp_path, 'E', 10) == ([], None)


# ------------------------------------------------------------------ song_texts

def test_song_texts_reads_the_cached_web_text_of_the_language(tmp_path):
    from conftest import write_web_text
    write_web_text(tmp_path, 'E', 10, {10: 'Sing', 11: 'out'})
    assert L.song_texts(tmp_path, 'E', 10) == {10: 'Sing', 11: 'out'}


def test_song_texts_of_a_missing_cache_file_is_empty(tmp_path):
    from conftest import write_web_text
    write_web_text(tmp_path, 'E', 10, {10: 'Sing'})
    assert L.song_texts(tmp_path, 'E', 99) == {}
    assert L.song_texts(tmp_path, 'H', 10) == {}