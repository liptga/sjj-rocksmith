"""Second round of synthetic tests of tools/tap_report_leads.py: exact texts, window edges, siblings, argparse."""
import pathlib
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tap_report_leads as T  # noqa: E402
from test_tap_report_leads import _line, _setup  # noqa: E402


def _run(monkeypatch, tmp_path, lines, taps, sub='s', **kw):
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, lines=lines, taps=taps, sub=sub, **kw)
    out_root = tmp_path / sub / 'out'
    parts, s = T.one_song(152, 'H', data, out_root, review, gen)
    return parts, s, out_root, '\n'.join(parts)


def test_guess_two_candidates_have_second():
    assert T.guess([0], [0.0, 1.0]) == ('extra', 0, 0.0, 0.0)


def test_findings_exact_texts():
    assert T.findings_without_lines({'lines': []}, None) == (
        'The jw.org media API sends NO markers (paragraph start times) for this song, so the pipeline has no paragraph windows '
        'to assign the taps to. This is not a tapping mistake; a marker-free assignment (the taps in singing order against the '
        'score) would be needed in the pipeline.')


def test_one_song_edges_early_and_problem_texts(monkeypatch, tmp_path):
    e0 = 10.0 - T.MARKER_LEAD_S
    e1 = 14.0 - T.MARKER_LEAD_S
    l0 = _line(1, 1, 'y' * 60, 4, [4, 5, 6], 10.0, bar=9)
    l1 = _line(2, 2, 'unmatched', None, [], 14.0, matched=False)
    l2 = _line(1, 3, 'back', 1, [], 20.0, bar=2)
    l2['q1'] = 2
    taps = [2.0, 3.0, e0, 10.5, 11.0, 12.0, e1, 15.0, 20.5]
    parts, s, out_root, text = _run(monkeypatch, tmp_path, [l0, l1, l2], taps)
    assert f'<td class="l">{"y" * 50}</td>' in text
    assert 'in the intro: #1 00:02.000, #2 00:03.000. The score has no sung note there' in text
    assert s['problems'][0] == '2 taps before the first paragraph (tap file #1-#2)'
    assert 'class="ok"' not in text
    assert ('<table><tr><th class="l">verse / paragraph</th><th>start</th><th class="l">text</th><th>onsets</th>'
            '<th>taps</th><th class="l">note</th></tr>') in parts
    assert parts.count('</table>') == 1
    # window of line 0: the tap on its own edge is in, the tap on the next edge is not; k0 = 0
    first = text.split('<h3>')[1]
    assert '<tr><td>1</td><td>00:09.600</td><td></td></tr>' in first or '<td>1</td><td>00:09.600</td>' in first
    assert '00:12.000' in first
    assert '00:13.600' not in first.split('Recording')[0]
    assert s['problems'][1] == 'verse 1 paragraph 1: 3 onsets / 4 taps'
    # unmatched line: two problem sentences joined by one space, in one <p>
    assert ('<p class="bad">0 onsets in the score, 2 taps in the time window. '
            'The text of this paragraph was not found in the score.</p>') in text
    assert text.count('The text of this paragraph was not found in the score.') == 1
    assert '<td>0</td><td>2</td><td class="l">text not found in the score</td>' in text
    # wrong place + count mismatch; q0 set but no notes: no onset table in that section
    last = text.split('<h3>')[3]
    assert ('<p class="bad">The matcher placed this line at the FIRST occurrence of the same words (q 1-2, measure 3), but it comes '
            'after the previous line of the verse. The onsets below are from the wrong place, so no tap can fit: a matching bug '
            '(textmatch), not a tap mistake. 0 onsets in the score, 1 taps in the time window.</p>') in last
    assert 'Onsets of the score' not in last
    assert 'Measures' not in last
    # picture of a measure the xml does not know: system 0
    assert (out_root / '152' / 's152_01.png').read_bytes() == b'one'
    assert not (out_root / '152' / 's152_02.png').exists()
    assert '<div><img src="152/s152_01.png"></div>' in text


def test_one_song_syllables_sibling_guess(monkeypatch, tmp_path):
    s1 = _line(1, 31, 'S1', 2, [2, 2.5, 3.5, 4.0004], 1.0)
    b = _line(2, 32, 'B', 0, [0, 0, 1e-6, 0.5, 1.5, 2.0004], 6.0, texts=['a', 'b', 'x', 'c', 'd', 'e'])
    s3 = _line(3, 34, 'S3', 20, [20, 20.5, 21.5, 22], 12.0)
    taps = [1.0, 1.5, 2.0, 2.5, 5.7, 6.7, 7.2, 12.0, 12.5, 13.0, 13.5]
    parts, s, out_root, text = _run(monkeypatch, tmp_path, [s1, b, s3], taps)
    assert s['problems'] == ['verse 2 paragraph 32: 4 onsets / 3 taps']
    assert ('<p>The same rhythm in the other verses (taps in window / onsets): '
            'verse 1 para 31: 4/4, verse 3 para 34: 4/4</p>') in text
    assert '<tr class="guess"><td>1</td><td>0</td><td>C4</td><td class="l">a b</td></tr><tr><td>2</td><td>0.5</td>' in text
    assert '<th class="l">syllable</th></tr><tr' in text
    assert 'onset #1 (q 0, "a b") looks like it has NO tap (add one at about the yellow position)' in text
    assert 'not clear-cut' not in text
    assert ('<div class="col"><div><b>Onsets of the score (one tap each)</b><table><tr><th>#</th><th>q</th><th>pitch</th>'
            '<th class="l">syllable</th></tr>') in text
    assert ('</tr></table></div><div><b>Taps in the time window</b><table><tr><th>tap file #</th><th>time</th>'
            '<th>since previous</th></tr>') in text
    assert ('<tr><td>5</td><td>00:05.700</td><td></td></tr><tr><td>6</td><td>00:06.700</td><td>1.000 s</td></tr>'
            '<tr><td>7</td><td>00:07.200</td><td>0.500 s</td></tr></table></div></div>') in text


def test_one_song_guess_needs_three_taps_and_zero_cost_is_sure(monkeypatch, tmp_path):
    one = _line(1, 1, 'one', 0, [0], 1.0)
    _, _, _, text = _run(monkeypatch, tmp_path, [one], [1.0, 1.5], sub='a')
    assert 'Guess' not in text
    assert 'Onsets of the score' in text
    two = _line(1, 1, 'two', 0, [0, 1], 1.0)
    _, _, _, text = _run(monkeypatch, tmp_path, [two], [1.0, 1.5, 2.0], sub='b')
    assert 'misfit 0.00 s against 0.00 s for the next best).' in text
    assert 'not clear-cut' not in text


def test_one_song_ok_only_without_bad_and_early(monkeypatch, tmp_path):
    ln = _line(1, 1, 'Only', 0, [0, 1, 2], 1.0)
    _, s, _, text = _run(monkeypatch, tmp_path, [ln], [0.1, 1.0, 1.5, 2.0], sub='a')      # early, nothing bad
    assert 'class="ok"' not in text
    assert len(s['problems']) == 1
    _, s, _, text = _run(monkeypatch, tmp_path, [ln], [1.0, 1.5, 2.0, 2.2, 2.4], sub='b')  # bad, nothing early
    assert 'class="ok"' not in text
    assert 'taps lie before' not in text
    _, s, _, text = _run(monkeypatch, tmp_path, [ln], [0.6, 1.5, 2.0], sub='c')       # a tap on the edge is not early
    assert 'class="ok"' in text
    assert s['problems'] == []
    assert ('<p class="ok">Every paragraph window has exactly as many taps as onsets; if the pipeline still stops, the totals or '
            'the order are the problem (see the message of sjj_rs.py).</p>') in text


def test_one_song_blank_line_in_the_middle(monkeypatch, tmp_path):
    a = _line(1, 1, 'A', 0, [0, 1, 2], 1.0)
    blank = _line(1, 2, '  ', None, [], 5.0)
    c = _line(1, 3, 'C', 4, [4, 5, 6], 9.0)
    _, s, _, text = _run(monkeypatch, tmp_path, [a, blank, c], [1.0, 1.5, 2.0, 9.0, 9.5, 10.0])
    assert '<td class="l">1 / 3</td>' in text
    assert '1 / 2' not in text
    assert s['problems'] == []


def test_one_song_review_dir_missing_single_system(monkeypatch, tmp_path):
    ln = _line(1, 1, 'Only', 0, [0, 1, 2], 1.0)
    data, gen, review, seen, sl = _setup(monkeypatch, tmp_path, lines=[ln], taps=[1.0, 1.5, 2.0, 2.2, 3.0], pictures=False)
    xml = tmp_path / 'one.xml'
    xml.write_text('<score><measure number="1"><print new-system="yes"/></measure></score>', encoding='utf-8')
    monkeypatch.setattr(T.jwpub_paragraph_notes, 'locate_song', lambda g, lang, n: (xml, None))
    parts, s = T.one_song(152, 'H', data, tmp_path / 'out', review, gen)
    assert '<img' not in '\n'.join(parts)


def test_one_song_existing_out_dir_and_markers(monkeypatch, tmp_path):
    (tmp_path / 's' / 'out' / '152').mkdir(parents=True)
    parts, s, _, text = _run(monkeypatch, tmp_path, [], [1.0], pn={'title': 'Z', 'why': 'boom', 'lines': []},
                             markers=((1, 0.0, 1.0), (2, 1.0, 1.0)))
    assert 'The API has 2 markers but the score has a different verse structure (boom):' in text
    assert s['problems'] == ['no paragraph windows: The API has 2 markers but the score has a different verse structure (boom): '
                             'the jwpub prints a verse (or a coda line) that the lead sheet does not carry as a lyric verse']


def test_main_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    monkeypatch.setattr(sys, 'argv', ['x', '--help'])
    with pytest.raises(SystemExit):
        T.main()
    out = capsys.readouterr().out
    assert T.__doc__ in out
    flat = ' '.join(out.split())
    assert "the program's generated-files root (default: --data/V<version>)" in flat
    assert re.search(r'--out OUT default: --gen/tap_report( |$)', flat)


def test_main_existing_root_and_utf8(monkeypatch, tmp_path):
    enc = []
    orig = pathlib.Path.write_text
    monkeypatch.setattr(pathlib.Path, 'write_text',
                        lambda self, data, encoding=None, **kw: enc.append(encoding) or orig(self, data, encoding='utf-8', **kw))
    monkeypatch.setattr(T, 'one_song', lambda *a: ([], {'number': 1, 'title': '', 'taps': 1, 'onsets': 1, 'problems': []}))
    (tmp_path / 'o' / 'H').mkdir(parents=True)
    monkeypatch.setattr(sys, 'argv', ['x', '152', '--gen', str(tmp_path / 'g'), '--out', str(tmp_path / 'o')])
    T.main()
    assert enc == ['utf-8']
    assert '<td class="l">nothing found</td>' in (tmp_path / 'o' / 'H' / 'index.html').read_text(encoding='utf-8')
    assert ('</h1>\n<table><tr><th>song</th><th>taps</th><th>onsets</th><th class="l">what is wrong</th></tr>\n<tr>'
            in (tmp_path / 'o' / 'H' / 'index.html').read_text(encoding='utf-8'))
