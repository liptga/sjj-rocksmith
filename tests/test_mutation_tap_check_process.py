"""Mutation tests of tap_check.process_song: every collaborator is faked and its calls are recorded, so the exact
arguments, the report rows, the gate-2 boundary, the tempo conditions and the fix counts are pinned."""
import sys
from pathlib import Path
from types import SimpleNamespace

import json

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import tap_check as TC  # noqa: E402


CRLF, LF = '\r\n', '\n'



def _approx(v):
    """pytest.approx for nested lists / tuples / dicts (newer pytest rejects nested structures): floats approx, the rest exact."""
    if isinstance(v, dict):
        return {k: _approx(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return type(v)(_approx(x) for x in v)
    return pytest.approx(v) if isinstance(v, float) else v

def _line(pid, verse, qs, marker, q1, onset_qs=None):
    return {'mepsParagraphId': pid, 'verse': verse, 'jwpub_text': f'j{pid}', 'score_text': f's{pid}',
            'q0': 0.0, 'q1': q1, 'marker_start_s': marker, 'notes': [{'q': q} for q in qs],
            'onsets': [{'q': q} for q in (qs if onset_qs is None else onset_qs)]}


class _Env:
    """Fakes for everything process_song talks to; records the calls."""

    def __init__(self, monkeypatch, lines, taps, raw=None, fixes=()):
        self.pn = {'title': 'T', 'lines': lines}
        self.y = np.zeros(10)
        c = self.calls = {k: [] for k in ('notes', 'load', 'warn', 'taps', 'fit', 'plot', 'seg', 'html')}
        monkeypatch.setattr(TC.jwpub_paragraph_notes, 'cached_paragraph_notes',
                            lambda *a: c['notes'].append(a) or self.pn)
        monkeypatch.setattr(TC.librosa, 'load', lambda *a, **kw: c['load'].append((a, kw)) or (self.y, 0))
        monkeypatch.setattr(TC.mp3hash, 'warning', lambda p: c['warn'].append(p) or 'W!')

        def load_taps(*a):
            c['taps'].append(a)
            return SimpleNamespace(raw=raw or taps, taps=taps, fixes=list(fixes), mapped=False)
        monkeypatch.setattr(TC, 'load_taps', load_taps)
        monkeypatch.setattr(TC, 'fit_paragraph',
                            lambda qs, u: c['fit'].append((qs, u)) or (0, 0, 0, np.array([0.1, -0.3])))
        monkeypatch.setattr(TC, '_plot_notemap', lambda *a: c['plot'].append(a))
        monkeypatch.setattr(TC, '_segment_mp3', lambda *a: c['seg'].append(a))
        monkeypatch.setattr(TC, '_build_audio', lambda *a: None)
        monkeypatch.setattr(TC, '_build_html', lambda *a: c['html'].append(a))


def test_defaults_and_arguments(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    env = _Env(monkeypatch, [_line(1, 1, [1], 0.5, 2.0)], [1.0])
    for _ in range(2):                                    # the second run finds the output folder existing
        TC.process_song(5)
    c = env.calls
    gen = Path('data') / f'V{TC.config.version()}'
    mp3 = Path('data') / 'mp3' / 'sjjm_H_005.mp3'
    assert c['notes'][0] == (5, 'H', Path('data'), gen / 'rs' / 'H', gen)
    assert c['load'][0] == ((str(mp3),), {'sr': 22050, 'mono': True})
    assert c['warn'] == [mp3] * 4
    assert capsys.readouterr().out.count('WARNING song 5: W!\n') == 2
    assert c['taps'][0] == (5, env.pn, Path('data') / 'mp3' / 'sjjm_H_005_marks.txt', None)
    assert (tmp_path / 'data' / 'tap_check' / 'H' / '005' / '005_tap_report.json').exists()


def test_explicit_gen_marks_root_and_reference(monkeypatch, tmp_path):
    env = _Env(monkeypatch, [_line(1, 1, [1], 0.5, 2.0)], [1.0])
    d, g, m = tmp_path / 'd', tmp_path / 'g', tmp_path / 'm'
    TC.process_song(5, data=d, lang='D', out_root=tmp_path / 'o', marks_root=m, sr=8000, gen=str(g))
    c = env.calls
    assert c['notes'][0] == (5, 'D', d, g / 'rs' / 'D', g)
    assert c['load'][0][1] == {'sr': 8000, 'mono': True}
    _, _, path, reference = c['taps'][0]
    assert path == m / 'sjjm_H_005_marks.txt'
    assert callable(reference)
    reference()
    assert c['notes'][1] == (5, 'H', d, g / 'rs' / 'H', g)
    assert (tmp_path / 'o' / 'D' / '005' / '005_tap_report.json').exists()


def test_rows_gate2_fits_segments_and_fix_counts(monkeypatch, tmp_path):
    lines = [{**_line(90, 1, [1], 1.0, 2.0), 'notes': [], 'onsets': []},      # verse 1: only a note-less line
             _line(101, 2, [1, 2, 4, 5], 9.5, 6.0), _line(102, 2, [1, 3, 3], 16.5, 6.0, [1, 3]),
             _line(103, 2, [5], 20.0, 7.0), _line(104, 2, [1, 2, 4], 20.5, 4.5)]
    taps = [10.0, 11.5, 13.0, 16.0, 17.0, 20.0, 21.0, 22.0, 23.5, 26.5]
    raw = [t + 0.1 for t in taps]
    fixes = [{'kind': k} for k in ('corrected', 'corrected', 'removed', 'ritardando?', 'kept', 'kept', 'kept',
                                   'skipped')]
    env = _Env(monkeypatch, lines, taps, raw, fixes)
    rep = TC.process_song(5, data=tmp_path, lang='H', out_root=tmp_path / 'o', gen=tmp_path / 'g')
    c = env.calls
    rows = rep['verses']['2']
    assert list(rep['verses']) == ['2']
    assert len(rows) == 4

    def exp(i, pid, **kw):
        base = dict(mepsParagraphId=pid, line_in_verse=i, jwpub_text=f'j{pid}', score_text=f's{pid}', q0=0.0,
                    notes=lines[i]['notes'], viz_png=f'005_notemap_meps{pid}.png',
                    segment_mp3=f'005_seg_meps{pid}.mp3')
        return {**base, **kw}
    want = [
        exp(1, 101, q1=6.0, raw_marker_s=9.5, computed_start_s=10.0, computed_end_s=17.0, next_marker_s=16.5,
            diff_start_s=0.5, diff_end_s=0.5, tempo_s_per_quarter=1.5, bpm=40.0,
            note_times=[10.0, 11.5, 13.0, 16.0], raw_note_times=[10.1, 11.6, 13.1, 16.1],
            fit_max_resid_s=0.3, gate2_error=False),
        exp(2, 102, q1=6.0, raw_marker_s=16.5, computed_start_s=17.0, computed_end_s=21.0, next_marker_s=20.0,
            diff_start_s=0.5, diff_end_s=1.0, tempo_s_per_quarter=1.5, bpm=40.0,
            note_times=[17.0, 20.0, 20.0], raw_note_times=[17.1, 20.1, 20.1],
            fit_max_resid_s=None, gate2_error=False),
        exp(3, 103, q1=7.0, raw_marker_s=20.0, computed_start_s=21.0, computed_end_s=22.0, next_marker_s=20.5,
            diff_start_s=1.0, diff_end_s=1.5, tempo_s_per_quarter=None, bpm=None,
            note_times=[21.0], raw_note_times=[21.1], fit_max_resid_s=None, gate2_error=True),
        exp(4, 104, q1=4.5, raw_marker_s=20.5, computed_start_s=22.0, computed_end_s=27.25, next_marker_s=None,
            diff_start_s=1.5, diff_end_s=None, tempo_s_per_quarter=1.5, bpm=40.0,
            note_times=[22.0, 23.5, 26.5], raw_note_times=[22.1, 23.6, 26.6],
            fit_max_resid_s=None, gate2_error=False),
    ]
    for got, w in zip(rows, want):
        assert set(got) == set(w)
        for k, v in w.items():
            assert got[k] == _approx(v), k
            assert (got[k] is None) == (v is None), k
    assert rep['gate2_errors'] == [{'verse': 2, 'mepsParagraphId': 103, 'diff_s': 1.5}]
    assert rep['status'] == 'check'
    assert rep['why'][-1] == ('tap fixes: 2 corrected, 1 extra tap removed, 1 possible ritardando (left), '
                              '3 kept (order), 1 short lines skipped')
    # fit_paragraph only for the paragraph with >= 4 onsets, on the raw taps
    assert len(c['fit']) == 1
    assert c['fit'][0][0] == [1, 2, 4, 5]
    assert c['fit'][0][1] == pytest.approx(raw[:4])
    out = tmp_path / 'o' / 'H' / '005'
    assert [(p[2], p[3], p[4]) for p in c['plot']] == [
        (9.5, 16.5, out / '005_notemap_meps101.png'), (16.5, 20.0, out / '005_notemap_meps102.png'),
        (20.0, 20.5, out / '005_notemap_meps103.png'), (20.5, None, out / '005_notemap_meps104.png')]
    assert c['plot'][0][5] == pytest.approx(raw[:4])
    assert [(s[2], s[3], s[4]) for s in c['seg']] == [
        (10.0, 17.0, out / '005_seg_meps101.mp3'), (17.0, 21.0, out / '005_seg_meps102.mp3'),
        (21.0, 22.0, out / '005_seg_meps103.mp3'), (22.0, 27.25, out / '005_seg_meps104.mp3')]
    assert all(s[0] is env.y and s[1] == 22050 for s in c['seg'])


def test_tempo_conditions_and_default_tempo(monkeypatch, tmp_path):
    # equal first/last score position: no tempo (and no division by zero); a two-note line has a tempo
    lines = [_line(1, 1, [5, 5], 29.5, 6.0, [5]), _line(2, 1, [6, 7], 30.5, 8.0)]
    _Env(monkeypatch, lines, [30.0, 31.0, 32.5])
    rows = TC.process_song(5, data=tmp_path, out_root=tmp_path / 'o', gen=tmp_path)['verses']['1']
    assert rows[0]['tempo_s_per_quarter'] is None
    assert rows[0]['bpm'] is None
    assert rows[1]['tempo_s_per_quarter'] == 1.5
    assert rows[1]['bpm'] == 40.0
    assert rows[1]['computed_end_s'] == 34.0
    # first two notes at the same position (a chord), the last one later: tempo from first to last
    _Env(monkeypatch, [_line(1, 1, [5, 5, 7], 49.5, 9.0)], [50.0, 51.0, 53.0])
    rows = TC.process_song(5, data=tmp_path, out_root=tmp_path / 'o3', gen=tmp_path)['verses']['1']
    assert rows[0]['tempo_s_per_quarter'] == 1.5
    # last note of the song without a tempo: half a second per quarter
    _Env(monkeypatch, [_line(1, 1, [5], 39.5, 7.0)], [40.0])
    rows = TC.process_song(5, data=tmp_path, out_root=tmp_path / 'o2', gen=tmp_path)['verses']['1']
    assert rows[0]['computed_end_s'] == 41.0
    assert rows[0]['tempo_s_per_quarter'] is None


def test_written_files_and_html_title(monkeypatch, tmp_path):
    taps = [np.float32(1.0), np.float32(2.5)]
    fixes = [{'kind': 'corrected', 'why': 'szép', 'at': np.float32(1.5)}]
    env = _Env(monkeypatch, [_line(1, 1, [1, 2], 0.5, 3.0)], taps, fixes=fixes)
    env.pn['title'] = 'Dicsérjük'
    rep = TC.process_song(5, data=tmp_path, out_root=tmp_path / 'o', gen=tmp_path)
    out = tmp_path / 'o' / 'H' / '005'
    written = (out / '005_tap_report.json').read_bytes().decode('utf-8').replace(CRLF, LF)
    inputs = json.loads(written)['inputs']                 # what the song was made from, only in the file
    assert set(inputs) == {'code', 'taps', 'recording', 'sr', 'notes', 'tracks'}
    assert written == json.dumps({**rep, 'inputs': inputs}, ensure_ascii=False, indent=1, default=float)
    assert (out / '005_tap_fixes.json').read_bytes().decode('utf-8').replace(CRLF, LF) == json.dumps(
        fixes, ensure_ascii=False, indent=1, default=float)
    assert 'szép' in (out / '005_tap_fixes.json').read_text(encoding='utf-8')
    assert (out / '005_marks_fixed.txt').read_text(encoding='utf-8') == TC.marks_text(taps)
    assert env.calls['html'][0][:2] == (5, 'Dicsérjük')
    assert env.calls['html'][0][3] == out
