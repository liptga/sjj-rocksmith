"""Mutation tests of jwpub_paragraph_notes.paragraph_notes (steps 127-129): its defaults, the exact calls it makes,
the borrow windows between neighbouring matches and the exact output lines."""
import json
from pathlib import Path
from types import SimpleNamespace

import jwpub_paragraph_notes as JPN
from conftest import build_score

PN_CFG = {'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'},
          'recordings': {'api': 'http://x', 'language': 'H', 'dir': 'mp3'}}
PN_MARKERS = [(10, 1.0, 0.5), (11, 2.0, 0.5), (20, 20.0, 0.5), (21, 21.0, 0.5)]
PN_TEXTS = {10: 'la00 la01', 11: 'la02 la03 sz0sz1sz2 sz3', 20: 'la20 la21', 21: 'la22 la23 la30 la31 la32 la33'}


def _pn_dirs(root, lang='H', verses=2):
    """root/data/V9/musicxml_<lang> with a four-bar score (q 0..16), root/data/mp3/manifest.json without markers."""
    data = Path(root) / 'data'
    gen = data / 'V9'
    xml_dir = gen / f'musicxml_{lang}'
    xml_dir.mkdir(parents=True)
    build_score(xml_dir / '010_dal.musicxml', verses=verses)
    (xml_dir / 'report.json').write_text(
        json.dumps([{'number': 10, 'title': 'Dal', 'lyric_lines': verses}]), encoding='utf-8')
    (data / 'mp3').mkdir()
    (data / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': []}}), encoding='utf-8')
    return data, gen


def _pn_jwpub(monkeypatch, markers=PN_MARKERS, texts=PN_TEXTS, doc_id=1, cfg=PN_CFG):
    """Patch the jwpub layer; returns the list of recorded calls (name, args, kwargs)."""
    calls = []
    monkeypatch.setattr(JPN.config, 'load', lambda: cfg)

    def rec(name, ret):
        def f(*a, **k):
            calls.append((name, a, k))
            return ret
        return f
    monkeypatch.setattr(JPN.webtext, 'load', rec('webtext_load', texts if doc_id else {}))
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_api_markers', rec('fetch_api_markers', markers))
    return calls


def test_paragraph_notes_defaults_and_jwpub_calls(tmp_path, monkeypatch):
    _pn_dirs(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(JPN.config, 'version', lambda: '9')
    calls = _pn_jwpub(monkeypatch)
    out = JPN.paragraph_notes(10)                       # lang 'H', data 'data', gen data/V9
    assert [li['mepsParagraphId'] for li in out['lines']] == [10, 11, 20, 21]
    assert 'markers_from' not in out
    assert calls == [('fetch_api_markers', ('http://x', 'H', 10), {}),
                     ('webtext_load', (Path('data'), 'H', 10), {})]


def test_paragraph_notes_other_language_asks_for_its_own_markers(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path, 'E')
    calls = _pn_jwpub(monkeypatch)
    seen = []

    def fake_retimed(n, lang, hu, cfg):
        seen.append((n, lang, hu, cfg))
        return [(10, 1.0, 0.5), (11, 2.0, 0.5), (20, 20.0, 0.5), (21, 22.0, 0.5)]
    monkeypatch.setattr(JPN, 'retimed_own_markers', fake_retimed)
    out = JPN.paragraph_notes(10, 'E', data, gen=gen)
    assert seen == [(10, 'E', PN_MARKERS, PN_CFG)]
    assert calls[0] == ('fetch_api_markers', ('http://x', 'H', 10), {})
    assert calls[1] == ('webtext_load', (data, 'E', 10), {})
    assert out['lines'][3]['marker_start_s'] == 22.0
    # an own recording without markers: the reference markers stay
    monkeypatch.setattr(JPN, 'retimed_own_markers', lambda *a: [])
    assert [li['marker_start_s'] for li in JPN.paragraph_notes(10, 'E', data, gen=gen)['lines']] == [1.0, 2.0, 20.0, 21.0]


def test_paragraph_notes_fallback_markers_get_every_argument(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    _pn_jwpub(monkeypatch, markers=[])
    seen = []

    def fake_fb(*a):
        seen.append(a)
        return 'E', PN_MARKERS
    monkeypatch.setattr(JPN, 'fallback_markers', fake_fb)
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(gen))
    assert seen == [(10, 'H', data, PN_CFG, gen)]
    assert out['markers_from'] == 'E'


def test_paragraph_notes_without_a_document_reads_no_texts_and_reports_the_marker_problem(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    calls = _pn_jwpub(monkeypatch, doc_id=None, markers=PN_MARKERS[:3])
    out = JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert out == {'number': 10, 'title': 'Dal', 'lines': [],
                   'why': 'marker count does not divide evenly into verses'}


def test_paragraph_notes_exact_lines_rounding_and_missing_text(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    markers = [(10, 1.23456, 0.45678), (11, 2.0, 0.5), (20, 20.0, 0.5), (21, 21.0, 0.5)]
    texts = {k: v for k, v in PN_TEXTS.items() if k != 11}          # paragraph 11 has no text at all
    _pn_jwpub(monkeypatch, markers=markers, texts=texts)
    out = JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert out['number'] == 10
    assert out['title'] == 'Dal'
    assert out['pickup_quarters'] == 0.0
    assert set(out) == {'number', 'title', 'pickup_quarters', 'lines'}
    assert out['lines'][0] == {
        'mepsParagraphId': 10, 'verse': 1, 'jwpub_text': 'la00 la01', 'marker_start_s': 1.235,
        'marker_duration_s': 0.457, 'matched': True, 'score_text': 'la00 la01', 'q0': 0.0, 'q1': 2.0,
        'n_notes': 2, 'bar_index_0based': 0, 'n_bars': 1, 'first_bar_is_pickup': False,
        'beat_offset_in_first_bar': 0.0,
        'notes': [{'q': 0.0, 'pitches': [72], 'text': 'la00'}, {'q': 1.0, 'pitches': [74], 'text': 'la01'}],
        'borrowed': False}
    assert out['lines'][1] == {
        'mepsParagraphId': 11, 'verse': 1, 'jwpub_text': '', 'marker_start_s': 2.0, 'marker_duration_s': 0.5,
        'matched': False, 'score_text': None, 'q0': None, 'q1': None, 'n_notes': 0, 'bar_index_0based': None,
        'n_bars': 0, 'first_bar_is_pickup': None, 'beat_offset_in_first_bar': None, 'notes': []}
    last = out['lines'][3]
    assert (last['verse'], last['q0'], last['q1'], last['n_notes'], last['n_bars']) == (2, 10.0, 16.0, 6, 2)
    assert (last['bar_index_0based'], last['beat_offset_in_first_bar']) == (2, 2.0)
    assert [n['text'] for n in last['notes']] == ['la22', 'la23', 'la30', 'la31', 'la32', 'la33']


def _pn_stubbed(monkeypatch, plans, words, matches, borrow, notes_all=None, borrowed_notes=None):
    """paragraph_notes with scripted verse_plan / verse_words / matching; returns the call log."""
    log = {'words': [], 'segs': [], 'borrow': [], 'notes': [], 'vw': []}
    monkeypatch.setattr(JPN, 'verse_plan', lambda song, markers, t: plans)

    def fake_vw(song, v):
        log['vw'].append(v)
        return list(words)
    monkeypatch.setattr(JPN, 'verse_words', fake_vw)

    def fake_match(w, segs):
        log['words'].append(list(w))
        log['segs'].append(segs)
        return matches
    monkeypatch.setattr(JPN, 'match_segments_to_words', fake_match)

    def fake_borrow(song, v, w, text, q_lo, q_hi, orig):
        log['borrow'].append((v, text, q_lo, q_hi, orig))
        return borrow.get(text)
    monkeypatch.setattr(JPN, 'match_paragraph_with_borrow', fake_borrow)

    def fake_vn(song, v, lv, *a, **k):
        log['notes'].append((v, a, k))
        log.setdefault('sl', []).append((song, lv))
        return borrowed_notes if k.get('allow_borrow') is True else notes_all
    monkeypatch.setattr(JPN, '_verse_notes', fake_vn)
    return log


def test_paragraph_notes_window_of_the_verse_and_the_song_end(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    _pn_jwpub(monkeypatch, texts={1: 'a b'})
    words = [(0.0, 1.0, 'a'), (1.0, 3.0, 'b'), (2.0, 3.0, 'c')]
    notes = [{'q': 0.0, 'pitches': [1], 'text': 'a'}, {'q': 1.5, 'pitches': [2], 'text': 'b'},
             {'q': 2.0, 'pitches': [3], 'text': 'c'}]
    plan = SimpleNamespace(markers=[(1, 0.5, 0.5)], verse=1, text_verse=2, q_lo=0.0, q_hi=2.0)
    log = _pn_stubbed(monkeypatch, [plan], words, [(0, 1)], {}, notes_all=notes)
    out = JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert log['vw'] == [2]
    assert log['words'] == [words[:2]]            # the word at q_end (2.0) is out
    assert log['segs'] == [[{'text': 'a b'}]]
    assert log['borrow'] == []
    assert [x['q'] for x in out['lines'][0]['notes']] == [0.0, 1.5]
    assert out['lines'][0]['verse'] == 1
    assert log['notes'][0][0] == 2
    assert log['notes'][0][1:] == ((), {})
    # no q_hi: the window ends at the end of the last measure (16.0)
    plan.q_hi = None
    words2 = [(15.0, 15.5, 'a'), (16.0, 16.5, 'b')]
    log = _pn_stubbed(monkeypatch, [plan], words2, [None], {}, notes_all=notes)
    JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert log['words'] == [words2[:1]]


def test_paragraph_notes_empty_score_ends_at_zero(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    _pn_jwpub(monkeypatch, texts={1: 'a'})
    real = JPN.SongScore

    def empty(xml, report):
        s = real(xml, report)
        s.measures = []
        s.line_verses = lambda: {}
        return s
    monkeypatch.setattr(JPN, 'SongScore', empty)
    plan = SimpleNamespace(markers=[(1, 0.5, 0.5)], verse=1, text_verse=1, q_lo=0.0, q_hi=None)
    log = _pn_stubbed(monkeypatch, [plan], [(0.5, 0.9, 'a')], [None], {}, notes_all=[])
    out = JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert log['words'] == [[]]
    assert out['lines'][0]['matched'] is False


def test_paragraph_notes_borrow_windows_between_the_neighbouring_matches(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    texts = {1: 'p0', 2: 'p1', 3: 'w1 w2', 4: 'p3', 5: 'p4', 6: 'w6 w7 extra'}
    _pn_jwpub(monkeypatch, texts=texts)
    words = [(float(i), float(i) + 1, f'w{i}') for i in range(10)]
    chunk = [(i, 1.0 + i, 0.5) for i in range(1, 7)]
    plan = SimpleNamespace(markers=chunk, verse=1, text_verse=1, q_lo=0.0, q_hi=None)
    matches = [None, None, (1, 2), None, None, (6, 7)]
    notes_all = [{'q': 0.5, 'pitches': [1], 'text': 'a', 'end': 9}, {'q': 1.0, 'pitches': [2], 'text': 'b'},
                 {'q': 2.9, 'pitches': [3], 'text': 'c'}, {'q': 3.0, 'pitches': [4], 'text': 'd'}]
    bnotes = [{'q': 0.5, 'pitches': [9], 'text': 'z', 'end': 9}]
    log = _pn_stubbed(monkeypatch, [plan], words, matches,
                      {'p3': (0.12345, 1.5, 'bor text', True)}, notes_all=notes_all, borrowed_notes=bnotes)
    out = JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert log['borrow'] == [
        (1, 'p0', 0.0, 1.0, None), (1, 'p1', 0.0, 1.0, None),
        (1, 'p3', 3.0, 6.0, None), (1, 'p4', 3.0, 6.0, None),
        (1, 'w6 w7 extra', 3.0, 16.0, (6.0, 8.0, 'w6 w7'))]
    assert log['notes'] == [(1, (), {}), (1, (0.12345, 1.5), {'allow_borrow': True})]
    (song1, lv1), (song2, lv2) = log['sl']
    assert song1 is not None
    assert song2 is song1
    assert lv1 is not None
    assert lv2 == lv1
    lines = out['lines']
    assert [li['matched'] for li in lines] == [False, False, True, True, False, True]
    assert [li['mepsParagraphId'] for li in lines] == [1, 2, 3, 4, 5, 6]
    assert lines[4] == {
        'mepsParagraphId': 5, 'verse': 1, 'jwpub_text': 'p4', 'marker_start_s': 6.0, 'marker_duration_s': 0.5,
        'matched': False, 'score_text': None, 'q0': None, 'q1': None, 'n_notes': 0, 'bar_index_0based': None,
        'n_bars': 0, 'first_bar_is_pickup': None, 'beat_offset_in_first_bar': None, 'notes': []}
    assert lines[2] == {
        'mepsParagraphId': 3, 'verse': 1, 'jwpub_text': 'w1 w2', 'marker_start_s': 4.0, 'marker_duration_s': 0.5,
        'matched': True, 'score_text': 'w1 w2', 'q0': 1.0, 'q1': 3.0, 'n_notes': 2, 'bar_index_0based': 0,
        'n_bars': 1, 'first_bar_is_pickup': False, 'beat_offset_in_first_bar': 1.0,
        'notes': [{'q': 1.0, 'pitches': [2], 'text': 'b'}, {'q': 2.9, 'pitches': [3], 'text': 'c'}],
        'borrowed': False}
    assert lines[3] == {
        'mepsParagraphId': 4, 'verse': 1, 'jwpub_text': 'p3', 'marker_start_s': 5.0, 'marker_duration_s': 0.5,
        'matched': True, 'score_text': 'bor text', 'q0': 0.12345, 'q1': 1.5, 'n_notes': 1, 'bar_index_0based': 0,
        'n_bars': 1, 'first_bar_is_pickup': False, 'beat_offset_in_first_bar': 0.123,
        'notes': [{'q': 0.5, 'pitches': [9], 'text': 'z'}], 'borrowed': True}
    # the borrow found nothing: the plain match of the sixth paragraph stays, from the second bar on
    assert (lines[5]['score_text'], lines[5]['q0'], lines[5]['q1'], lines[5]['bar_index_0based'],
            lines[5]['beat_offset_in_first_bar'], lines[5]['borrowed']) == ('w6 w7', 6.0, 8.0, 1, 2.0, False)


def test_paragraph_notes_line_outside_every_bar_has_no_bar(tmp_path, monkeypatch):
    data, gen = _pn_dirs(tmp_path)
    _pn_jwpub(monkeypatch, texts={1: 'a'})
    plan = SimpleNamespace(markers=[(1, 0.5, 0.5)], verse=1, text_verse=1, q_lo=0.0, q_hi=None)
    _pn_stubbed(monkeypatch, [plan], [], [None], {'a': (100.0, 101.0, 'a', True)},
                notes_all=[], borrowed_notes=[])
    line = JPN.paragraph_notes(10, 'H', data, gen=gen)['lines'][0]
    assert (line['bar_index_0based'], line['n_bars'], line['first_bar_is_pickup'],
            line['beat_offset_in_first_bar'], line['n_notes'], line['notes']) == (None, 0, False, None, 0, [])
