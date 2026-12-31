import json
import os
from pathlib import Path
from types import SimpleNamespace as NS

import jwpub_paragraph_notes as JPN


def test_cached_paragraph_notes_write_read_args_and_mtime_boundary(monkeypatch, tmp_path):
    xml = tmp_path / 's.xml'
    xml.write_text('x')
    monkeypatch.setattr(JPN, 'locate_song', lambda gen, lang, n: (xml, None))
    calls = []

    def fake_pn(n, lang, data, gen=None):
        calls.append((n, lang, data, gen))
        return {'t': 'é', 'n': n}
    monkeypatch.setattr(JPN, 'paragraph_notes', fake_pn)
    enc = []
    real_w, real_r = Path.write_text, Path.read_text

    def spy_w(self, s, **kw):
        enc.append(kw.get('encoding'))
        return real_w(self, s, **kw)

    def spy_r(self, **kw):
        enc.append(kw.get('encoding'))
        return real_r(self, **kw)
    monkeypatch.setattr(Path, 'write_text', spy_w)
    monkeypatch.setattr(Path, 'read_text', spy_r)
    rs = tmp_path / 'rs'
    gen = tmp_path / 'gen'
    res = JPN.cached_paragraph_notes(7, 'H', 'DATA', rs, gen=gen)
    assert res == {'t': 'é', 'n': 7}
    assert calls == [(7, 'H', 'DATA', gen)]
    assert enc == ['utf-8', 'utf-8']
    p = rs / '007' / '007_paragraph_notes.json'
    raw = p.read_bytes().replace(b'\r\n', b'\n')
    assert raw == json.dumps({'t': 'é', 'n': 7}, ensure_ascii=False, indent=1).encode('utf-8')
    # file mtime == score mtime: not older, so not rewritten
    st = xml.stat().st_mtime
    real_w(p, '{"old": 1}', encoding='utf-8')
    os.utime(p, (st, st))
    assert JPN.cached_paragraph_notes(7, 'H', 'DATA', rs, gen=gen) == {'old': 1}
    assert len(calls) == 1
    os.utime(p, (st - 5, st - 5))
    assert JPN.cached_paragraph_notes(7, 'H', 'DATA', rs, gen=gen)['n'] == 7
    assert len(calls) == 2


def _ev(start, lyrics, pitches=(40,)):
    return NS(start=start, end=start + 1, pitches=list(pitches), lyrics=lyrics, measure=0)


def _song(events):
    seen = []

    def verse_text(ev, v, lv):
        seen.append(v)
        return ev.lyrics.get(v)
    return NS(rh_events=events, verse_text=verse_text, seen=seen)


def test_verse_notes_range_borrow_and_text_cleanup():
    evs = [_ev(3, {1: ('c-', 'x')}), _ev(0, {1: ('a-', 's')}), _ev(1, {2: ('Bé ', 's')}),
           _ev(2, {1: ('  ', 's')}), _ev(4, {1: ('d', 's')}), _ev(5, {}), _ev(6, {1: ('e', 's')})]
    song = _song(evs)
    out = JPN._verse_notes(song, 1, 'LV')
    assert [(x['q'], x['text']) for x in out] == [(0.0, 'a'), (3.0, 'c'), (4.0, 'd'), (6.0, 'e')]
    assert set(song.seen) == {1}
    assert out[0] == {'q': 0.0, 'end': 1.0, 'pitches': [40], 'text': 'a'}
    assert JPN._verse_notes(_song([_ev(0, {1: ('-a--', 's')})]), 1, None)[0]['text'] == '-a'
    # range [q0, q1): start included, end excluded; outside events skipped without ending the loop
    out = JPN._verse_notes(song, 1, 'LV', 3, 6)
    assert [x['q'] for x in out] == [3.0, 4.0]
    out = JPN._verse_notes(song, 1, 'LV', 0, 1)
    assert [x['q'] for x in out] == [0.0]
    # no borrowing by default; with borrow the lowest verse's text is used
    out = JPN._verse_notes(song, 1, 'LV', allow_borrow=True)
    assert [(x['q'], x['text']) for x in out] == [(0.0, 'a'), (1.0, 'Bé'), (3.0, 'c'), (4.0, 'd'), (6.0, 'e')]
    ev = _ev(0, {3: ('three', 's'), 2: ('two', 's')})
    assert JPN._verse_notes(_song([ev]), 1, None, allow_borrow=True)[0]['text'] == 'two'
    ev = _ev(0, {1: ('own', 's'), 2: ('two', 's')})
    assert JPN._verse_notes(_song([ev]), 1, None, allow_borrow=True)[0]['text'] == 'own'
    ev = _ev(0, {2: (' ', 's')})
    assert JPN._verse_notes(_song([ev]), 1, None, allow_borrow=True) == []
    # without borrow, a verse-2-only note is dropped
    assert JPN._verse_notes(_song([_ev(0, {2: ('x', 's')})]), 1, None) == []


def test_verse_notes_rstrip_removes_only_hyphens():
    assert JPN._verse_notes(_song([_ev(0, {1: ('AXX-', 's')})]), 1, None)[0]['text'] == 'AXX'


def test_cached_paragraph_notes_are_rewritten_when_the_text_file_is_newer(monkeypatch, tmp_path):
    xml = tmp_path / 's.xml'
    xml.write_text('x')
    monkeypatch.setattr(JPN, 'locate_song', lambda gen, lang, n: (xml, None))
    monkeypatch.setattr(JPN, 'paragraph_notes', lambda n, lang, data, gen=None: {'new': n})
    data = tmp_path / 'data'
    (data / 'mp3').mkdir(parents=True)
    text = JPN.webtext.cache_path(data, 'H', 7)
    text.write_text('{}')
    p = tmp_path / 'rs' / '007' / '007_paragraph_notes.json'
    p.parent.mkdir(parents=True)
    p.write_text('{"old": 1}')
    st = xml.stat().st_mtime
    os.utime(xml, (st - 20, st - 20))
    os.utime(p, (st, st))
    os.utime(text, (st, st))                                  # same age: kept
    assert JPN.cached_paragraph_notes(7, 'H', data, tmp_path / 'rs', gen=tmp_path) == {'old': 1}
    os.utime(text, (st + 5, st + 5))                          # the text was fetched again: rewritten
    assert JPN.cached_paragraph_notes(7, 'H', data, tmp_path / 'rs', gen=tmp_path) == {'new': 7}
