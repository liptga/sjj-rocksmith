import json

import jwpub_paragraph_notes as JPN
from conftest import build_score

TEXTS = {10: 'la00 la01', 11: 'la02 la03 sz0sz1sz2 sz3', 20: 'la20 la21', 21: 'la22 la23 la30 la31 la32 la33'}
MARKERS = [(10, 1.0, 0.5), (11, 2.0, 0.5), (20, 20.0, 0.5), (21, 21.0, 0.5)]


def _write_data(tmp_path):
    xml_dir = tmp_path / 'musicxml_H'
    xml_dir.mkdir()
    build_score(xml_dir / '010_dal.musicxml')
    (xml_dir / 'report.json').write_text(
        json.dumps([{'number': 10, 'title': 'Egyszerű dal', 'lyric_lines': 2}]), encoding='utf-8')
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': []}}), encoding='utf-8')
    return tmp_path


def _patch_jwpub(monkeypatch, markers=MARKERS, texts=TEXTS):
    monkeypatch.setattr(JPN.config, 'load', lambda: {
        'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}, 'recordings': {'api': 'http://x', 'language': 'H'}})
    monkeypatch.setattr(JPN.webtext, 'load', lambda data, lang, n: texts)
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_api_markers', lambda api, lang, n: markers)


def test_paragraph_notes_maps_mepsparagraphid_to_score_notes_and_bars(tmp_path, monkeypatch):
    data = _write_data(tmp_path)
    _patch_jwpub(monkeypatch)
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(data))

    assert out['title'] == 'Egyszerű dal'
    assert len(out['lines']) == 4
    assert [li['mepsParagraphId'] for li in out['lines']] == [10, 11, 20, 21]
    assert all(li['matched'] for li in out['lines'])
    assert [li['verse'] for li in out['lines']] == [1, 1, 2, 2]

    first = out['lines'][0]                        # 'la00 la01' -> the first two notes of measure 0
    assert first['score_text'] == 'la00 la01'
    assert first['n_notes'] == 2
    assert first['q0'] == 0.0
    assert first['bar_index_0based'] == 0
    assert first['beat_offset_in_first_bar'] == 0.0
    assert [n['text'] for n in first['notes']] == ['la00', 'la01']

    second = out['lines'][1]                        # 'la02 la03 sz0sz1sz2 sz3' -> rest of measure 0 + all of measure 1
    assert second['score_text'] == 'la02 la03 sz0sz1sz2 sz3'
    assert second['n_notes'] == 6
    assert second['n_bars'] == 2  # 3 syllables + 1 single word's note
    assert second['bar_index_0based'] == 0


def test_paragraph_notes_marks_an_unmatched_paragraph(tmp_path, monkeypatch):
    data = _write_data(tmp_path)
    _patch_jwpub(monkeypatch, texts={10: 'la00 la01', 11: '', 20: 'la20 la21', 21: 'la22 la23 la30 la31 la32 la33'})
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(data))
    li = out['lines'][1]
    assert li['matched'] is False
    assert li['n_notes'] == 0
    assert li['notes'] == []


def test_paragraph_notes_reports_why_when_markers_do_not_divide_evenly(tmp_path, monkeypatch):
    data = _write_data(tmp_path)
    _patch_jwpub(monkeypatch, markers=MARKERS[:3])
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(data))
    assert out['lines'] == []
    assert 'does not divide' in out['why']


def test_paragraph_notes_prefers_the_cached_manifest_markers_over_a_live_fetch(tmp_path, monkeypatch):
    data = _write_data(tmp_path)
    (data / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': [
        [f'00:00:{int(t):02d}.000', '00:00:00.500', pid] for pid, t, _ in MARKERS]}}), encoding='utf-8')
    monkeypatch.setattr(JPN.config, 'load', lambda: {
        'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}, 'recordings': {'api': 'http://x', 'language': 'H'}})
    monkeypatch.setattr(JPN.webtext, 'load', lambda data, lang, n: TEXTS)
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_api_markers',
                        lambda api, lang, n: (_ for _ in ()).throw(AssertionError('should not fetch live')))
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(data))
    assert len(out['lines']) == 4


def test_paragraph_notes_offsets_a_pickup_line_as_the_tail_of_a_full_bar(tmp_path, monkeypatch):
    # a 1-beat pickup (anacrusis) measure in 4/4 is conventionally beat 4 of an implied full bar, not
    # beat 1 - the user's score-image report: a line starting right on the pickup note must get the same
    # offset (3.0) as every other line that starts on the beat before a downbeat, not 0.0.
    xml_dir = tmp_path / 'musicxml_H'
    xml_dir.mkdir()
    build_score(xml_dir / '010_dal.musicxml', pickup=True)
    (xml_dir / 'report.json').write_text(
        json.dumps([{'number': 10, 'title': 'Felütés', 'lyric_lines': 2}]), encoding='utf-8')
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': []}}), encoding='utf-8')
    texts = {10: 'Pi', 11: 'la00 la01 la02 la03 sz0sz1sz2 sz3 la20 la21 la22 la23 la30 la31 la32 la33',
            20: 'Pi', 21: 'la00 la01 la02 la03 sz0sz1sz2 sz3 la20 la21 la22 la23 la30 la31 la32 la33'}
    markers = [(10, 1.0, 0.5), (11, 2.0, 0.5), (20, 20.0, 0.5), (21, 21.0, 0.5)]
    _patch_jwpub(monkeypatch, markers=markers, texts=texts)

    out = JPN.paragraph_notes(10, 'H', str(tmp_path), gen=str(tmp_path))
    pickup_line = out['lines'][0]
    assert pickup_line['q0'] == 0.0
    assert pickup_line['bar_index_0based'] == 0
    assert pickup_line['first_bar_is_pickup'] is True
    assert pickup_line['beat_offset_in_first_bar'] == 3.0

    full_bar_line = out['lines'][1]
    assert full_bar_line['first_bar_is_pickup'] is False


def test_main_writes_one_json_file_per_song(tmp_path, monkeypatch, capsys):
    data = _write_data(tmp_path)
    _patch_jwpub(monkeypatch)
    out_dir = tmp_path / 'out'
    monkeypatch.setattr(JPN.sys, 'argv',
                        ['jwpub_paragraph_notes.py', '10', '--data', str(data), '--gen', str(data),
                         '--out', str(out_dir), '--jobs', '1'])
    JPN.main()
    p = out_dir / '010_paragraph_notes.json'
    assert p.exists()
    assert json.loads(p.read_text(encoding='utf-8'))['number'] == 10
    assert '010' in capsys.readouterr().out


# ------------------------------------------------------------------ markers of another language (songs 162, 164)

CFG = {'recordings': {'api': 'http://x', 'language': 'H', 'dir': 'mp3'}}


def _media(monkeypatch, info):
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_media_info', lambda api, lang: {10: info[lang]} if lang in info else {})


def test_fallback_markers_takes_the_first_language_of_the_same_length(monkeypatch, tmp_path):
    _media(monkeypatch, {'H': (251.5, []), 'E': (251.5, MARKERS), 'X': (251.5, MARKERS[:2])})
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == ('E', MARKERS)


def test_fallback_markers_skips_a_recording_of_another_length_and_one_without_markers(monkeypatch, tmp_path):
    _media(monkeypatch, {'H': (251.5, []), 'E': (260.0, MARKERS), 'X': (251.9, MARKERS[:2])})
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == ('X', MARKERS[:2])
    _media(monkeypatch, {'H': (251.5, []), 'E': (251.5, [])})
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG) == (None, [])
    _media(monkeypatch, {'H': (251.5, []), 'E': (251.5, MARKERS)})
    cfg = {'recordings': {**CFG['recordings'], 'marker_fallback': ['X']}}
    assert JPN.fallback_markers(10, 'H', tmp_path, cfg) == (None, [])


def test_fallback_markers_picks_the_language_whose_markers_fit_the_taps(monkeypatch, tmp_path):
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'sjjm_H_010_marks.txt').write_text('1  00:01.000  (1.000 s)\n', encoding='utf-8')
    _media(monkeypatch, {'H': (9.0, []), 'E': (9.0, [(1, 1.0, 1.0)]), 'X': (9.0, [(2, 2.0, 1.0)])})
    seen = []

    def fake_notes(n, lang, data, markers=None, gen=None):
        seen.append(markers[0][0])
        return {'lines': [{'notes': [{'q': 0.0}], 'marker_start_s': markers[0][1]}]}
    monkeypatch.setattr(JPN, 'paragraph_notes', fake_notes)
    # one tap at 1.0 s: E's paragraph window (0.6 s on) holds it, X's (1.6 s on) does not
    assert JPN.fallback_markers(10, 'H', tmp_path, CFG)[0] == 'E'
    assert sorted(seen) == [1, 2]


def test_retimed_own_markers_keeps_its_own_pids_but_shifts_onto_the_reference_timeline():
    cfg = {'recordings': {'api': 'http://x'}}
    hu_markers = [(10, 5.0, 0.5), (11, 6.0, 0.5)]
    own = {'E': [(10, 5.2, 0.5), (11, 6.2, 0.5), (12, 7.2, 0.6)]}  # a real extra paragraph only the own doc has

    def fake_fetch(api, lang, n):
        return own.get(lang, [])

    import jwpub_paragraph_notes as mod
    old = mod.jwpub_align.fetch_api_markers
    mod.jwpub_align.fetch_api_markers = fake_fetch
    try:
        out = mod.retimed_own_markers(10, 'E', hu_markers, cfg)
    finally:
        mod.jwpub_align.fetch_api_markers = old
    # the own pid 12 survives (unlike reusing hu_markers' pid list, which would drop it), and every
    # start_s is shifted back by the 0.2 s gap between the two recordings' own first marker
    assert out == [(10, 5.0, 0.5), (11, 6.0, 0.5), (12, 7.0, 0.6)]


def test_retimed_own_markers_falls_back_to_empty_when_the_language_has_no_markers():
    import jwpub_paragraph_notes as mod
    old = mod.jwpub_align.fetch_api_markers
    mod.jwpub_align.fetch_api_markers = lambda api, lang, n: []
    try:
        assert mod.retimed_own_markers(10, 'E', [(10, 5.0, 0.5)], {'recordings': {'api': 'http://x'}}) == []
    finally:
        mod.jwpub_align.fetch_api_markers = old


def test_paragraph_notes_uses_the_targets_own_markers_for_a_paragraph_the_reference_lacks(tmp_path, monkeypatch):
    # song 9/19 in real life: the reference (Hungarian) recording's markers skip a paragraph that only
    # exists as its own pid in the OTHER language's jwpub (there a one-printed-line-becomes-two split) -
    # reusing the reference's pid list there silently drops that paragraph's notes; using the language's
    # own markers (retimed onto the reference clock) must keep it.
    xml_dir = tmp_path / 'musicxml_E'
    xml_dir.mkdir()
    build_score(xml_dir / '010_dal.musicxml', verses=1)              # one verse, so any marker count divides evenly
    (xml_dir / 'report.json').write_text(
        json.dumps([{'number': 10, 'title': 'Egyszerű dal', 'lyric_lines': 1}]), encoding='utf-8')
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'manifest.json').write_text(json.dumps({'10': {'markers': []}}), encoding='utf-8')
    data = tmp_path
    hu_markers = MARKERS                                            # pids 10, 11, 20, 21 - no pid 15
    own_e = [(10, 1.1, 0.5), (11, 2.1, 0.5), (15, 2.6, 0.4), (20, 20.1, 0.5), (21, 21.1, 0.5)]
    texts_e = {10: 'la00 la01', 11: 'la02 la03', 15: 'sz0sz1sz2 sz3', 20: 'la20 la21',
              21: 'la22 la23 la30 la31 la32 la33'}
    monkeypatch.setattr(JPN.config, 'load', lambda: {
        'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}, 'recordings': {'api': 'http://x', 'language': 'H'}})
    monkeypatch.setattr(JPN.webtext, 'load', lambda data, lang, n: texts_e)
    monkeypatch.setattr(JPN.jwpub_align, 'fetch_api_markers',
                        lambda api, lang, n: hu_markers if lang == 'H' else own_e)
    out = JPN.paragraph_notes(10, 'E', str(data), gen=str(data))
    assert [li['mepsParagraphId'] for li in out['lines']] == [10, 11, 15, 20, 21]
    assert sum(li['n_notes'] for li in out['lines']) == 16              # every note of the 4-measure score, none lost


def test_paragraph_notes_uses_the_fallback_when_the_recording_has_no_markers(tmp_path, monkeypatch):
    data = _write_data(tmp_path)
    _patch_jwpub(monkeypatch, markers=[])
    monkeypatch.setattr(JPN.config, 'load', lambda: {'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'},
                                                     'recordings': {'api': 'http://x', 'language': 'H', 'dir': 'mp3'}})
    monkeypatch.setattr(JPN, 'fallback_markers', lambda n, lang, data, cfg, gen=None: ('E', MARKERS))
    out = JPN.paragraph_notes(10, 'H', str(data), gen=str(data))
    assert out['markers_from'] == 'E'
    assert len(out['lines']) == 4
