"""Synthetic tests of tools/tap_report_leads.py (the per-paragraph tap report)."""
import re
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import tap_report_leads as T  # noqa: E402


def test_pitch_name():
    assert T.pitch_name((60,)) == 'C4'
    assert T.pitch_name((61, 1)) == 'C#4'
    assert T.pitch_name((71,)) == 'B4'
    assert T.pitch_name((72,)) == 'C5'
    assert T.pitch_name((11,)) == 'B-1'
    assert T.pitch_name(()) == '?'
    assert T.pitch_name(None) == '?'


def test_fit_residual():
    assert T.fit_residual([0, 1], [0, 5]) == 0.0
    assert T.fit_residual([0, 1, 2], [0, 1, 2]) == pytest.approx(0.0, abs=1e-9)
    # points 0,1,0 on q 0,1,2: line is t=1/3 -> residuals 1/3, 2/3, 1/3
    assert T.fit_residual([0, 1, 2], [0, 1, 0]) == pytest.approx(4 / 3)
    assert T.fit_residual([0, 1, 2, 3], [0, 1, 2, 4]) == pytest.approx(1.0)
    assert isinstance(T.fit_residual([0, 1, 2], [0, 1, 0]), float)


def test_guess_extra():
    q = [0, 1, 2]
    taps = [0.0, 0.5, 0.7, 1.0]
    kind, idx, cost, second = T.guess(q, taps)
    assert (kind, idx) == ('extra', 2)
    assert cost == pytest.approx(0.0, abs=1e-9)
    assert second > 0.05


def test_guess_missing():
    q = [0, 1, 2, 3]
    taps = [0.0, 0.5, 1.5]          # q=2 has no tap
    kind, idx, cost, second = T.guess(q, taps)
    assert (kind, idx) == ('missing', 2)
    assert cost == pytest.approx(0.0, abs=1e-9)
    assert second > 0.05


def test_guess_none_and_second():
    assert T.guess([0, 1, 2], [0, 1, 2]) is None
    assert T.guess([0, 1, 2, 3], [0, 1]) is None            # m == n - 2
    assert T.guess([0, 1, 2], [0.0, 1.0, 2.0, 3.0, 4.0]) is None
    # missing needs m >= 3: n=3, m=2 -> None
    assert T.guess([0, 1, 2], [0, 1]) is None
    # m == n-1 == 3 is accepted (boundary)
    assert T.guess([0, 1, 2, 3], [0, 1, 3]) is not None
    # a single candidate has no second best: n=1, m=2 -> two candidates; m == 1 impossible for extra with n=0
    r = T.guess([], [5.0])
    assert r == ('extra', 0, 0.0, None)


def test_system_of_measures(tmp_path):
    x = tmp_path / 'a.xml'
    x.write_text('<score><part>'
                 '<measure number="1"/>'
                 '<measure number="2"><print new-system="yes"/></measure>'
                 '<measure number="3"><print/></measure>'
                 '<measure number="4"><print new-system="no"/></measure>'
                 '<measure number="5"><print new-system="yes"/></measure>'
                 '</part></score>', encoding='utf-8')
    assert T.system_of_measures(x) == {1: 0, 2: 0, 3: 0, 4: 0, 5: 1}
    y = tmp_path / 'b.xml'
    y.write_text('<score><measure number="1"><print new-system="yes"/></measure>'
                 '<measure number="2"><print new-system="yes"/></measure>'
                 '<measure number="3"/></score>', encoding='utf-8')
    assert T.system_of_measures(y) == {1: 0, 2: 1, 3: 1}


def test_findings_without_lines():
    assert T.findings_without_lines({'lines': [1]}, None) is None
    m = T.findings_without_lines({'lines': []}, [])
    assert m.startswith('The jw.org media API sends NO markers (paragraph start times) for this song')
    assert 'not a tapping mistake' in m
    m2 = T.findings_without_lines({'lines': [], 'why': 'odd'}, [(1, 0.0, 1.0)] * 3)
    assert m2.startswith('The API has 3 markers but the score has a different verse structure (odd):')
    assert m2.endswith('This is a reader / pipeline matter, not a tapping mistake.')
    assert 'NO markers' not in m2
    m3 = T.findings_without_lines({'lines': []}, [(1, 0.0, 1.0)])
    assert '(None)' in m3


def test_wrong_place():
    L = lambda v, q: {'verse': v, 'q0': q}        # noqa: E731
    assert T.wrong_place([L(1, 0), L(1, 4), L(2, 0), L(2, 4)]) == []
    assert T.wrong_place([L(1, 0), L(1, 4), L(1, 2)]) == [2]
    assert T.wrong_place([L(1, 4), L(1, 4)]) == []              # equal is not backwards
    # None is skipped and does not reset; the last position is the last accepted one
    assert T.wrong_place([L(1, 5), L(1, None), L(1, 3), L(1, 4), L(1, 6)]) == [2, 3]
    # a wrong line does not move the verse's reference
    assert T.wrong_place([L(1, 5), L(1, 3), L(1, 6)]) == [1]


def test_slice_mp3(monkeypatch, tmp_path):
    calls = {}

    def load(path, **kw):
        calls['load'] = (path, kw)
        return types.SimpleNamespace(shape=(3,), __getitem__=None), 22050

    class Y:
        def __getitem__(self, k):
            calls['idx'] = k
            return 'col'

    fake = types.ModuleType('librosa')
    fake.load = lambda path, **kw: (calls.update(load=(path, kw)) or (Y(), 22050))
    monkeypatch.setitem(sys.modules, 'librosa', fake)
    monkeypatch.setattr(T.AUD, 'encode', lambda *a: calls.update(enc=a))
    T.slice_mp3(tmp_path / 'a.mp3', 2.0, 5.5, 'out.mp3')
    assert calls['load'] == (str(tmp_path / 'a.mp3'), {'sr': 22050, 'mono': True, 'offset': 2.0, 'duration': 3.5})
    assert calls['enc'] == ('out.mp3', 'col', 22050, 'mp3')
    assert calls['idx'] == (slice(None), None)
    T.slice_mp3('b.mp3', -1.0, 4.0, 'o2')
    assert calls['load'][1]['offset'] == 0
    assert calls['load'][1]['duration'] == 4.0


# ---- one_song ----

def _note(q, text='la', pitches=(60,)):
    return {'q': q, 'text': text, 'pitches': pitches}


def _line(verse, pid, text, q0, qs, start, dur=2.0, matched=True, bar=0, n_bars=1, texts=None):
    texts = texts or ['la'] * len(qs)
    return {'verse': verse, 'mepsParagraphId': pid, 'jwpub_text': text, 'matched': matched, 'marker_start_s': start,
            'marker_duration_s': dur, 'q0': q0, 'q1': (qs[-1] if qs else None), 'bar_index_0based': bar, 'n_bars': n_bars,
            'beat_offset_in_first_bar': 0.5, 'notes': [_note(q, t) for q, t in zip(qs, texts)]}


LINES = [
    _line(1, 11, 'First <line>', 0, [0, 1, 2, 3], 1.0, bar=0, n_bars=1, texts=['a', 'b', 'c', 'd']),
    _line(1, 12, 'Second', 4, [4, 5, 6], 4.0, bar=1, n_bars=2),
    _line(2, 21, 'First again', 10, [10, 11, 12, 13], 8.0, bar=3),
    _line(2, 22, 'Wrong', 5, [5, 6], 12.0, bar=1),
    _line(2, 23, 'Not found', None, [], 14.0, matched=False),
    _line(2, 24, '  ', None, [], 20.0),
]
TAPS = [0.2, 1.0, 1.5, 2.0, 2.5, 4.0, 4.5, 4.75, 5.0, 8.0, 8.5, 9.5, 12.0, 12.5]


def _setup(monkeypatch, tmp_path, lines=LINES, taps=TAPS, markers=((1, 1.0, 2.0),), pictures=True, pn=None, sub=''):
    tmp_path = tmp_path / sub
    data = tmp_path / 'data'
    (data / 'mp3').mkdir(parents=True)
    (data / 'mp3' / 'sjjm_H_152_marks.txt').write_text(
        '\n'.join(f'{i + 1}  00:00.000  ({t} s)' for i, t in enumerate(taps)) + '\n', encoding='utf-8')
    pn = pn if pn is not None else {'title': 'T <x>', 'lines': lines}
    seen = {}
    monkeypatch.setattr(T.jwpub_paragraph_notes, 'cached_paragraph_notes',
                        lambda n, lang, d, rs, gen: seen.update(cpn=(n, lang, Path(d), Path(rs), Path(gen))) or pn)
    monkeypatch.setattr(T.config, 'load', lambda: {'recordings': {'dir': 'mp3', 'file_pattern': 'sjjm_{lang}_{n:03d}.mp3',
                                                                    'language': 'H'}})
    monkeypatch.setattr(T.config, 'version', lambda: '7')
    from sjjrs import jwpub_align
    monkeypatch.setattr(jwpub_align, 'load_manifest_markers', lambda p: seen.update(man=Path(p)) or {152: list(markers)})
    gen = tmp_path / 'gen'
    xml = tmp_path / 'song.xml'
    xml.write_text('<score><measure number="1"><print new-system="yes"/></measure><measure number="2"/>'
                   '<measure number="3"><print new-system="yes"/></measure><measure number="4"/></score>', encoding='utf-8')
    monkeypatch.setattr(T.jwpub_paragraph_notes, 'locate_song', lambda g, lang, n: seen.update(loc=(Path(g), lang, n)) or (xml, None))
    review = tmp_path / 'review'
    if pictures:
        (review / '152').mkdir(parents=True)
        (review / '152' / 's01.png').write_bytes(b'one')
        (review / '152' / 's02.png').write_bytes(b'two')
    sl = []

    def fake_slice(mp3, t0, t1, out):
        sl.append((Path(mp3), t0, t1, Path(out)))
        Path(out).write_bytes(b'mp3')
    monkeypatch.setattr(T, 'slice_mp3', fake_slice)
    return data, gen, review, seen, sl


def test_one_song_full(monkeypatch, tmp_path):
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path)
    out_root = tmp_path / 'out'
    parts, s = T.one_song(152, 'H', data, out_root, review, gen)
    text = '\n'.join(parts)
    assert seen['cpn'] == (152, 'H', data, gen / 'rs' / 'H', gen)
    assert seen['man'] == data / 'mp3' / 'manifest.json'
    assert seen['loc'] == (gen, 'H', 152)
    assert s['number'] == 152
    assert s['title'] == 'T <x>'
    assert s['taps'] == 14
    assert s['onsets'] == 13
    assert parts[0] == '<h2 id="s152">152. T &lt;x&gt;</h2>'
    assert '<p><b>14 taps, 13 onsets in the score paragraphs</b> (difference +1).</p>' in text
    assert s['problems'] == [
        '1 taps before the first paragraph (tap file #1-#1)',
        'verse 1 paragraph 12: 3 onsets / 4 taps',
        'verse 2 paragraph 21: 4 onsets / 3 taps',
        'verse 2 paragraph 22: 2 onsets / 2 taps (wrong place)',
        'verse 2 paragraph 23: 0 onsets / 0 taps',
    ]
    # the table: first row ok, bad ones flagged, the blank paragraph skipped
    assert '<tr><td class="l">1 / 11</td><td>00:01.000</td><td class="l">First &lt;line&gt;</td><td>4</td><td>4</td><td class="l"></td></tr>' in text
    assert '<tr class="bad"><td class="l">1 / 12</td><td>00:04.000</td><td class="l">Second</td><td>3</td><td>4</td><td class="l"></td></tr>' in text
    assert 'matched to the wrong place of the score (position runs backwards)</td>' in text
    assert '<td class="l">text not found in the score</td>' in text
    assert '2 / 24' not in text
    # early taps
    assert ('<p class="bad">1 taps lie before the first paragraph window (the first line starts at 00:01.000), in the intro: '
            '#1 00:00.200. The score has no sung note there') in text
    assert 'Every paragraph window has exactly' not in text
    # pictures: line 12 spans measures 2-3 -> systems 0 and 1
    assert (out_root / '152' / 's152_01.png').read_bytes() == b'one'
    assert (out_root / '152' / 's152_02.png').read_bytes() == b'two'
    assert '<div><img src="152/s152_01.png"></div>' in text
    assert 'Measures 2-3 of the lead sheet' in text
    assert 'The line starts at q = 4, i.e. measure 2, beat offset 0.5.' in text
    # extra tap guess; the index counts from the first in-window tap (the early tap is not in `got`)
    assert 'tap #7 at 00:04.750 looks EXTRA (delete it)' in text
    assert '<tr class="guess"><td>7</td><td>00:04.750</td><td>0.250 s</td></tr>' in text
    assert '<tr><td>5</td><td>00:04.000</td><td></td></tr>' in text
    assert '<tr><td>1</td><td>4</td><td>E2</td>' not in text
    assert '<tr><td>1</td><td>4</td><td>C4</td><td class="l">la</td></tr>' in text
    assert 'misfit 0.00 s against' in text
    assert 'for the next best).' in text
    assert re.findall(r'misfit [\d.]+ s against [\d.]+ s for the next best\)(.{0,12})', text) == [' - not clear', '.</p>']
    # missing guess: onset #3 of line 21 (q 12), the syllable of the first line texts
    assert 'onset #3 (q 12, "la") looks like it has NO tap (add one at about the yellow position)' in text
    assert '<tr class="guess"><td>3</td><td>12</td><td>C4</td><td class="l">la</td></tr>' in text
    # sibling rhythm: line 11 and 21 are the same shape
    assert '<p>The same rhythm in the other verses (taps in window / onsets): verse 1 para 11: 4/4</p>' in text
    assert text.count('The same rhythm in the other verses') == 1
    assert 'The matcher placed this line at the FIRST occurrence of the same words (q 5-6, measure 2)' in text
    assert '4 onsets in the score, 3 taps in the time window.' in text
    assert 'The text of this paragraph was not found in the score.' in text
    assert '<h3>verse 1, paragraph 12: Second</h3>' in text
    # audio slices: window and file name
    assert [(x[1], x[2], x[3].name) for x in sl] == [(3.6, 7.6, 'p12_v1.mp3'), (7.6, 11.6, 'p21_v2.mp3'),
                                                      (11.6, 13.6, 'p22_v2.mp3'), (13.6, 19.0, 'p23_v2.mp3')]
    assert all(x[0] == data / 'mp3' / 'sjjm_H_152.mp3' for x in sl)
    assert '<p>Recording of the window (00:03.600 - 00:07.600): <audio controls src="152/p12_v1.mp3"></audio></p>' in text
    assert (out_root / '152' / 'p12_v1.mp3').exists()


def test_one_song_default_gen_ok_and_no_pictures(monkeypatch, tmp_path):
    lines = [_line(1, 11, 'Only', 0, [0, 1, 2], 1.0)]
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, lines=lines, taps=[1.0, 1.5, 2.0], pictures=False)
    parts, s = T.one_song(152, 'H', data, tmp_path / 'out', review)
    text = '\n'.join(parts)
    assert seen['cpn'][3:] == (data / 'V7' / 'rs' / 'H', data / 'V7')
    assert '(equal).' in text
    assert s['problems'] == []
    assert '<p class="ok">Every paragraph window has exactly as many taps as onsets;' in text
    assert 'taps lie before' not in text
    assert '<table><tr><th>#</th>' not in text


def test_one_song_no_pictures_and_slice_error(monkeypatch, tmp_path):
    # pictures missing (no png) but a bad line: no <img>, the error of the slice is reported
    lines = [_line(1, 11, 'Only', 0, [0, 1, 2], 1.0)]
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, lines=lines, taps=[1.0, 1.5, 2.0, 2.2, 3.0], pictures=False)
    monkeypatch.setattr(T, 'slice_mp3', lambda *a: (_ for _ in ()).throw(RuntimeError('no <lib>')))
    parts, s = T.one_song(152, 'H', data, tmp_path / 'out', review, gen)
    text = '\n'.join(parts)
    assert '<img' not in text
    assert 'Measures' not in text
    assert '<p>(no audio slice: no &lt;lib&gt;)</p>' in text
    assert 'Onsets of the score (one tap each)' in text
    # only the one bad line, the sibling paragraph text is absent
    assert 'The same rhythm in the other verses' not in text
    assert s['problems'] == ['verse 1 paragraph 11: 3 onsets / 5 taps']


def test_one_song_picture_count_mismatch_and_near_guess(monkeypatch, tmp_path):
    lines = [_line(1, 11, 'Only', 0, [0, 1, 2], 1.0)]
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, lines=lines, taps=[1.0, 1.5, 2.0, 2.2], pictures=True)
    (review / '152' / 's02.png').unlink()           # 1 png, 2 systems in the xml -> no pictures
    parts, s = T.one_song(152, 'H', data, tmp_path / 'out', review, gen)
    text = '\n'.join(parts)
    assert '<img' not in text
    # several candidates with similar cost -> not clear-cut
    assert 'not clear-cut, listen to the slice' in text or 'misfit' in text
    # fewer than 3 taps in the window: no guess at all
    data2, gen2, review2, _, _ = _setup(monkeypatch, tmp_path, lines=[_line(1, 11, 'Only', 0, [0, 1, 2], 1.0)], taps=[1.0, 1.5], sub='two')
    parts2, _ = T.one_song(152, 'H', data2, tmp_path / 'two' / 'out2', review2, gen2)
    assert 'Guess (line fit' not in '\n'.join(parts2)


def test_one_song_no_lines(monkeypatch, tmp_path):
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, pn={'title': 'Z', 'lines': []}, markers=())
    parts, s = T.one_song(152, 'H', data, tmp_path / 'out', review, gen)
    assert len(parts) == 2
    assert parts[1].startswith('<p class="note"><b>14 taps, no paragraphs.</b> The jw.org media API sends NO markers')
    assert s['onsets'] is None
    assert s['taps'] == 14
    assert s['title'] == 'Z'
    assert s['problems'] == ['no paragraph windows: The jw']
    assert (tmp_path / 'out' / '152').is_dir()


# ---- main ----

def test_main(monkeypatch, tmp_path, capsys):
    calls = []

    def fake_one(n, lang, data, root, review, gen):
        calls.append((n, lang, data, Path(root), Path(review), Path(gen)))
        if n == 153:
            raise ValueError('bad <x>')
        return [f'<h2 id="s{n}">{n}</h2>'], {'number': n, 'title': 't', 'taps': 5, 'onsets': 6, 'problems': ['p1', 'p2']}
    monkeypatch.setattr(T, 'one_song', fake_one)
    monkeypatch.setattr(T.config, 'version', lambda: '9')
    monkeypatch.setattr(sys, 'argv', ['x', '152-153', '--lang', 'E', '--data', str(tmp_path / 'd')])
    T.main()
    gen = tmp_path / 'd' / 'V9'
    assert calls[0] == (152, 'E', str(tmp_path / 'd'), gen / 'tap_report' / 'E', gen / 'leadsheet_review' / 'E', gen)
    assert [c[0] for c in calls] == [152, 153]
    html_ = (gen / 'tap_report' / 'E' / 'index.html').read_text(encoding='utf-8')
    assert html_.startswith('<!doctype html><meta charset="utf-8"><title>Tap report</title><style>' + T.CSS + '</style><h1>Tap report</h1>\n')
    assert '<td><a href="#s152">152</a></td><td>5</td><td>6</td><td class="l">p1; p2</td>' in html_
    assert '<td><a href="#s153">153</a></td><td>None</td><td>None</td><td class="l">ValueError(&#x27;bad &lt;x&gt;&#x27;)</td>' in html_
    assert '<h2 id="s153">153</h2><p class="bad">ValueError(&#x27;bad &lt;x&gt;&#x27;)</p>' in html_
    assert html_.index('id="s152">152</h2>') < html_.index('id="s153">153</h2>')
    assert '<th class="l">what is wrong</th>' in html_
    assert '</table>\n<h2 id="s152">' in html_
    o = capsys.readouterr().out
    assert '152 5 6 2 problems' in o
    assert '153 None None 1 problems' in o
    assert f'report: {gen / "tap_report" / "E" / "index.html"}' in o


def test_main_explicit_dirs_and_nothing_found(monkeypatch, tmp_path, capsys):
    calls = []
    monkeypatch.setattr(T, 'one_song', lambda n, lang, data, root, review, gen: calls.append((lang, data, Path(root), Path(review), Path(gen)))
                        or ([], {'number': n, 'title': '', 'taps': 1, 'onsets': 1, 'problems': []}))
    monkeypatch.setattr(sys, 'argv', ['x', '152', '--gen', str(tmp_path / 'g'), '--out', str(tmp_path / 'o')])
    T.main()
    assert calls == [('H', 'data', tmp_path / 'o' / 'H', tmp_path / 'g' / 'leadsheet_review' / 'H', tmp_path / 'g')]
    assert 'nothing found' in (tmp_path / 'o' / 'H' / 'index.html').read_text(encoding='utf-8')
