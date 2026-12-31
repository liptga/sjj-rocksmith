"""Real-network smoke test of the web text source: fetches song 1 (H) and checks only the structure, not the text.

    pytest tests/test_integration_webtext.py -m network -q
"""
import json
import urllib.error
import urllib.request

import pytest

from sjjrs import webtext

pytestmark = pytest.mark.network

API = ('https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=sjjm&fileformat=MP3&alllangs=0'
       '&langwritten=H&txtCMSLang=H')


def test_song_1_page_structure():
    try:
        req = urllib.request.Request(API, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=120) as r:
            info = json.loads(r.read())
        entry = next(f for f in info['files']['H']['MP3'] if f['track'] == 1)
        paras = webtext.fetch_song('H', 1, entry['docid'])
    except (urllib.error.URLError, TimeoutError) as e:
        pytest.skip(f'jw.org is not reachable: {e}')
    assert len(paras) >= 3
    assert all(isinstance(pid, int) for pid in paras)
    assert 2 not in paras
