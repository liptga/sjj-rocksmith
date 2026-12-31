"""Integration test of the jw.org downloads the tap marker app relies on, for the songs after the printed 151.

The app shows a song's lyrics from two sources: the text of the song's web page (found by the docid of the media API) and the
line markers of the media API (mepsParagraphId -> paragraph of that text). Songs 162 and 164 of the Hungarian book
show "no lyrics" in the app: the web page has their text, but the media API sends no markers for them (checked
2026-11-03), so the app has no cue to show. The marker test is an expected failure that turns into an error as
soon as jw.org adds them (strict), and then the app's fallback can go. The Hungarian EPUB has no text for songs
159-164: they come from the web page (the fallback of webtext.fetch_all), which is what is read here.

    pytest tests/test_integration_jwpub.py -m network -q
"""
import json
import urllib.error
import urllib.request

import pytest

from sjjrs import webtext

pytestmark = pytest.mark.network

API = ('https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub={pub}&fileformat={fmt}&alllangs=0'
       '&langwritten={lang}&txtCMSLang={lang}')
UA = {'User-Agent': 'Mozilla/5.0'}


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError) as e:
        pytest.skip(f'jw.org is not reachable: {e}')


@pytest.fixture(scope='module')
def tracks():
    info = json.loads(get(API.format(pub='sjjm', fmt='MP3', lang='H')))
    return {f['track']: f for f in info['files']['H']['MP3']}


@pytest.mark.parametrize('n', [
    160, 161, 163,
    pytest.param(162, marks=pytest.mark.xfail(strict=True, reason='the media API sends no markers for song 162')),
    pytest.param(164, marks=pytest.mark.xfail(strict=True, reason='the media API sends no markers for song 164')),
])
def test_the_media_api_has_markers_that_point_into_the_text(tracks, n):
    paras = webtext.fetch_song('H', n, tracks[n]['docid'])
    markers = ((tracks[n].get('markers') or {}).get('markers')) or []
    assert len(markers) > 10
    hit = sum(1 for m in markers if m['mepsParagraphId'] in paras)
    assert hit >= len(markers) - 1                     # the closing marker (pid 99) has no text
