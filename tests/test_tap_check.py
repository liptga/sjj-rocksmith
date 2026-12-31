"""tools/tap_check.py end to end on a synthetic song: a short wav stands in for the recording."""
import json
import sys

import numpy as np
import pytest

import jwpub_paragraph_notes as JPN
import tap_check as TC
from conftest import write_wav
from sjjrs import config, taps as T

QS = [0, 1, 2, 3, 4, 6, 7, 8]


def pn_line(pid, verse, t0, spq=0.5):
    notes = [{'q': q, 'pitches': [60 + i, 48], 'text': f'n{i}'} for i, q in enumerate(QS)]
    return {'mepsParagraphId': pid, 'verse': verse, 'jwpub_text': f'text {pid}', 'score_text': f'text {pid}',
            'q0': 0.0, 'q1': 9.0, 'marker_start_s': t0 - 0.3, 'notes': notes}


@pytest.fixture
def tap_env(tmp_path):
    data = tmp_path / 'data'
    (data / 'mp3').mkdir(parents=True)
    rs = config.gen_dir({'data_dir': str(data)}) / 'rs' / 'H' / '005'
    rs.mkdir(parents=True)
    pn = {'number': 5, 'title': 'Test song', 'lines': [pn_line(1, 1, 2.0), pn_line(2, 1, 8.0)]}
    (rs / '005_paragraph_notes.json').write_text(json.dumps(pn), encoding='utf-8')
    write_wav(data / 'mp3' / 'sjjm_H_005.mp3', np.sin(np.linspace(0, 2000, 22050 * 14)) * 0.1)
    taps = [2.0 + 0.5 * q for q in QS] + [8.0 + 0.5 * q for q in QS]
    taps[3] += 0.4                                                 # a stray tap
    (data / 'mp3' / 'sjjm_H_005_marks.txt').write_text(T.marks_text(taps), encoding='utf-8')
    return data, tmp_path / 'out'


class _Spy:
    """Forwards to the real matplotlib object and records every call."""
    def __init__(self, real, calls, name):
        self._real, self._calls, self._name = real, calls, name

    def __getattr__(self, attr):
        target = getattr(self._real, attr)

        def call(*a, **kw):
            self._calls.append((self._name + attr, a, kw))
            return target(*a, **kw)
        return call


class _PltSpy:
    def __init__(self, real, calls):
        self._real, self._calls = real, calls

    def subplots(self, *a, **kw):
        self._calls.append(('subplots', a, kw))
        fig, ax = self._real.subplots(*a, **kw)
        return _Spy(fig, self._calls, 'fig.'), _Spy(ax, self._calls, 'ax.')

    def close(self, fig):
        self._calls.append(('close', (fig,), {}))
        self._real.close(fig._real)


def _check_notemap_calls(rep, calls):
    row = rep['verses']['1'][0]
    first = calls[:calls.index(next(c for c in calls if c[0] == 'close')) + 1]
    assert first[0] == ('subplots', (), dict(figsize=(6.5, 3.2), dpi=150))
    (_, a1, k1), (_, a2, k2) = first[1], first[2]
    assert a1[0] == pytest.approx(row['note_times'])
    assert a1[2] == 'o-'
    assert a1[1] == [0, 1, 2, 3, 4, 6, 7, 8]
    assert k1 == dict(color='#06c', label='note onset (corrected)')
    assert a2[0] == [pytest.approx(row['raw_note_times'][3])]
    assert a2[1] == [3]
    assert a2[2] == 'x'
    assert k2 == dict(color='#d33', ms=9, mew=2, label='raw tap')
    assert first[3][0] == 'ax.axvline'
    assert first[3][1] == (pytest.approx(1.7),)
    assert first[3][2] == dict(color='#d33', ls='--', lw=1.2, label='raw marker (jw.org)')
    assert first[4][0] == 'ax.axvline'
    assert first[4][1] == (pytest.approx(7.7),)
    assert first[4][2] == dict(color='#999', ls='--', lw=1.0, label='next marker (jw.org)')
    assert [c[:1] + c[1:] for c in first[5:-2]] == [
        ('ax.set_xlabel', ('t (s)',), dict(fontsize=9)),
        ('ax.set_ylabel', ('score (quarters)',), dict(fontsize=9)),
        ('ax.tick_params', (), dict(labelsize=8)),
        ('ax.legend', (), dict(fontsize=7, loc='best')),
        ('fig.tight_layout', (), dict(pad=0.4))]
    assert first[-2][0] == 'fig.savefig'
    assert first[-1][0] == 'close'
    assert first[-1][1][0]._name == 'fig.'
    # the second line has no next marker and no moved tap: one axvline, one data series
    second = calls[len(first):]
    names = [c[0] for c in second[:second.index(next(c for c in second if c[0] == 'close'))]]
    assert names.count('ax.plot') == 1
    assert names.count('ax.axvline') == 1


def test_process_song_writes_report_fixes_and_html(tap_env, monkeypatch):
    data, out = tap_env
    calls = []
    monkeypatch.setattr(TC, 'plt', _PltSpy(TC.plt, calls))
    rep = TC.process_song(5, data=data, lang='H', out_root=out, marks_root=data / 'mp3')
    _check_notemap_calls(rep, calls)
    d = out / 'H' / '005'
    assert rep['status'] == 'ok'
    assert rep['title'] == 'Test song'
    assert [f['kind'] for f in rep['tap_fixes']] == ['corrected']
    rows = rep['verses']['1']
    assert len(rows) == 2
    assert rows[0]['computed_start_s'] == pytest.approx(2.0)
    assert rows[0]['note_times'][3] == pytest.approx(3.5, abs=0.01)       # the stray tap was pulled back
    assert rows[0]['raw_note_times'][3] == pytest.approx(3.9)
    for name in ('index.html', '005_tap_report.json', '005_tap_fixes.json', '005_marks_fixed.txt',
                 '005_check_full.mp3', '005_check_lead_v1.mp3', '005_notemap_meps1.png', '005_seg_meps1.mp3'):
        assert (d / name).exists(), name
    assert 'Tap fixes' in (d / 'index.html').read_text(encoding='utf-8')
    assert len(T.parse_marks(d / '005_marks_fixed.txt')) == 16
    # mutmut runs only the tests it mapped to _render_verse_parts earlier: the exact checks are run from here too
    import test_mutation_tap_check_parts as P
    P.test_render_verse_parts_tone_calls(monkeypatch)
    P.test_render_verse_parts_mix_window_and_levels(monkeypatch)


def test_process_song_flags_a_line_that_runs_past_the_next_marker(tap_env):
    data, out = tap_env
    pn_path = config.gen_dir({'data_dir': str(data)}) / 'rs' / 'H' / '005' / '005_paragraph_notes.json'
    pn = json.loads(pn_path.read_text(encoding='utf-8'))
    pn['lines'][1]['marker_start_s'] = 3.0                         # the second marker is far too early
    pn_path.write_text(json.dumps(pn), encoding='utf-8')
    rep = TC.process_song(5, data=data, lang='H', out_root=out, marks_root=data / 'mp3')
    assert rep['status'] == 'check'
    assert len(rep['gate2_errors']) == 1
    assert 'gate 2' in rep['why'][0]


def test_process_song_skips_an_unmatched_line_without_notes(tap_env):
    """Lead sheets (152-164) carry unmatched markers as note-less lines (mepsParagraphId 99, empty text); they
    used to crash the page on note_times[0]. A verse made only of such lines is left out."""
    data, out = tap_env
    pn_path = config.gen_dir({'data_dir': str(data)}) / 'rs' / 'H' / '005' / '005_paragraph_notes.json'
    pn = json.loads(pn_path.read_text(encoding='utf-8'))
    empty = {**pn_line(99, 1, 7.0), 'jwpub_text': '', 'score_text': None, 'notes': []}
    pn['lines'][1:1] = [empty]
    pn['lines'].append({**empty, 'verse': 2})
    pn_path.write_text(json.dumps(pn), encoding='utf-8')
    rep = TC.process_song(5, data=data, lang='H', out_root=out, marks_root=data / 'mp3')
    assert [r['mepsParagraphId'] for r in rep['verses']['1']] == [1, 2]
    assert list(rep['verses']) == ['1']


def test_process_song_without_taps_raises(tap_env):
    data, out = tap_env
    (data / 'mp3' / 'sjjm_H_005_marks.txt').unlink()
    with pytest.raises(FileNotFoundError):
        TC.process_song(5, data=data, lang='H', out_root=out, marks_root=data / 'mp3')


def test_worker_turns_an_exception_into_an_error_report(tap_env):
    data, out = tap_env
    (data / 'mp3' / 'sjjm_H_005_marks.txt').unlink()
    r = TC._worker((5, dict(data=data, lang='H', out_root=out, marks_root=data / 'mp3')))
    assert r['status'] == 'error'
    assert 'marks' in r['why'][0]


def test_main_writes_summary_and_index(tap_env, monkeypatch, capsys):
    data, out = tap_env
    monkeypatch.setattr(sys, 'argv', ['tap_check.py', '5', '5', '--data', str(data), '--out', str(out),
                                      '--marks-root', str(data / 'mp3'), '--jobs', '1'])
    TC.main()
    assert (out / 'H' / 'summary.md').exists()
    assert (out / 'H' / 'index.html').exists()
    assert '2 songs' in capsys.readouterr().out
    assert 'Test song' in (out / 'H' / 'summary.md').read_text(encoding='utf-8')
    # mutmut runs only the tests it mapped to main earlier: the exact checks are run from here too
    import test_mutation_tap_check_main as M
    M.test_help_texts_and_description(monkeypatch, capsys)
    M.test_defaults_are_passed_on_to_the_workers(monkeypatch)
    M.test_explicit_options_are_passed_on(monkeypatch)
    M.test_all_means_songs_1_to_164(monkeypatch)
    (out.parent / 'wm').mkdir()
    M.test_with_marks_defaults_to_data_mp3(monkeypatch, out.parent / 'wm')
    M.test_no_songs_gives_the_usage_message(monkeypatch, capsys)
    for args, pooled in [(['1', '2', '--jobs', '2'], True), (['1', '2', '--jobs', '3'], True),
                         (['1', '2', '--jobs', '1'], False), (['1', '--jobs', '2'], False), (['1', '2'], True)]:
        M.test_pool_only_for_several_jobs_and_several_songs(monkeypatch, args, pooled)
    for jobs in ('1', '2'):
        M.test_summary_and_final_line(monkeypatch, jobs)


def test_main_with_marks_finds_the_tapped_songs(tap_env, monkeypatch, capsys):
    data, out = tap_env
    monkeypatch.setattr(sys, 'argv', ['tap_check.py', '--with-marks', '--data', str(data), '--out', str(out),
                                      '--marks-root', str(data / 'mp3'), '--jobs', '1'])
    TC.main()
    assert ' 5 Test song' in capsys.readouterr().out


def test_main_with_marks_and_explicit_songs_only_processes_those(tap_env, monkeypatch, capsys):
    data, out = tap_env
    rs6 = config.gen_dir({'data_dir': str(data)}) / 'rs' / 'H' / '006'
    rs6.mkdir(parents=True)
    pn6 = {'number': 6, 'title': 'Other song', 'lines': [pn_line(1, 1, 2.0), pn_line(2, 1, 8.0)]}
    (rs6 / '006_paragraph_notes.json').write_text(json.dumps(pn6), encoding='utf-8')
    write_wav(data / 'mp3' / 'sjjm_H_006.mp3', np.sin(np.linspace(0, 2000, 22050 * 14)) * 0.1)
    taps = [2.0 + 0.5 * q for q in QS] + [8.0 + 0.5 * q for q in QS]
    (data / 'mp3' / 'sjjm_H_006_marks.txt').write_text(T.marks_text(taps), encoding='utf-8')
    # both song 5 and 6 have marks, but --with-marks must stay restricted to the given song
    monkeypatch.setattr(sys, 'argv', ['tap_check.py', '--with-marks', '5', '--data', str(data), '--out', str(out),
                                      '--marks-root', str(data / 'mp3'), '--jobs', '1'])
    TC.main()
    out_text = capsys.readouterr().out
    assert ' 5 Test song' in out_text
    assert 'Other song' not in out_text


def test_main_without_songs_is_a_usage_error(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['tap_check.py'])
    with pytest.raises(SystemExit):
        TC.main()


def test_paragraph_notes_are_generated_when_missing(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(JPN, 'paragraph_notes',
                        lambda n, lang, data, gen=None: calls.append(n) or {'title': 't', 'lines': []})
    got = JPN.cached_paragraph_notes(7, 'H', 'data', tmp_path / 'rs')
    assert got == {'title': 't', 'lines': []}
    assert calls == [7]
    JPN.cached_paragraph_notes(7, 'H', 'data', tmp_path / 'rs')           # now read from the file
    assert calls == [7]


def test_paragraph_notes_are_rewritten_when_the_musicxml_is_newer(tmp_path, monkeypatch):
    import os
    gen = tmp_path / 'gen'
    xml = gen / 'musicxml_H' / '007_x.musicxml'
    xml.parent.mkdir(parents=True)
    xml.write_text('x')
    (xml.parent / 'report.json').write_text('[{"number": 7}]')
    calls = []
    monkeypatch.setattr(JPN, 'paragraph_notes',
                        lambda n, lang, data, gen=None: calls.append(n) or {'title': f't{len(calls)}', 'lines': []})
    assert JPN.cached_paragraph_notes(7, 'H', 'data', gen / 'rs' / 'H', gen)['title'] == 't1'
    assert JPN.cached_paragraph_notes(7, 'H', 'data', gen / 'rs' / 'H', gen)['title'] == 't1'   # cache is fresh
    cached = gen / 'rs' / 'H' / '007' / '007_paragraph_notes.json'
    os.utime(cached, (xml.stat().st_mtime - 10, xml.stat().st_mtime - 10))                     # the score was re-extracted
    assert JPN.cached_paragraph_notes(7, 'H', 'data', gen / 'rs' / 'H', gen)['title'] == 't2'


def test_process_song_of_another_edition_maps_the_taps_and_asks_for_a_listen(tap_env, monkeypatch):
    data, out = tap_env
    gen = config.gen_dir({'data_dir': str(data)})
    pn = json.loads((gen / 'rs' / 'H' / '005' / '005_paragraph_notes.json').read_text(encoding='utf-8'))
    pn['lines'][0]['notes'].insert(4, {'q': 3.5, 'pitches': [62, 48], 'text': 'ge'})    # the extra German sixteenth
    (gen / 'rs' / 'X' / '005').mkdir(parents=True)
    (gen / 'rs' / 'X' / '005' / '005_paragraph_notes.json').write_text(json.dumps(pn), encoding='utf-8')
    rep = TC.process_song(5, data=data, lang='X', out_root=out, marks_root=data / 'mp3')
    assert rep['mapped']
    assert rep['status'] == 'check'
    assert T.MAPPED_WHY in rep['why']
    assert len(rep['verses']['1'][0]['note_times']) == len(QS) + 1


def test_build_audio_windows_names_and_format(tmp_path, monkeypatch):
    """The render windows (-2 s / +3 s around first/last row), file names and the 'mp3' format."""
    calls, enc = [], []
    monkeypatch.setattr(TC, '_render_verse_check',
                        lambda y, sr, rows, lo, hi: calls.append((lo, hi)) or np.zeros(4))
    monkeypatch.setattr(TC, '_render_verse_parts', lambda y, sr, rows: (np.zeros(4), np.zeros(4)))
    monkeypatch.setattr(TC.AUD, 'encode', lambda p, a, sr, fmt: enc.append((p.name, fmt)))
    rows = [dict(raw_marker_s=r, computed_end_s=e) for r, e in
            [(10.0, 20.0), (21.0, 30.0), (31.0, 35.0), (40.0, 50.0), (51.0, 60.0)]]
    TC._build_audio(7, np.zeros(4), 100, dict(verses={'1': rows[:3], '2': rows[3:]}), tmp_path)
    assert calls == [(8.0, 38.0), (38.0, 63.0), (8.0, 63.0)]
    assert [n for n, _ in enc] == [
        '007_check_v1.mp3', '007_check_lead_v1.mp3', '007_check_bass_v1.mp3',
        '007_check_v2.mp3', '007_check_lead_v2.mp3', '007_check_bass_v2.mp3',
        '007_check_full.mp3', '007_check_lead_full.mp3', '007_check_bass_full.mp3']
    assert {f for _, f in enc} == {'mp3'}


def test_an_unchanged_song_is_not_checked_again(tap_env, monkeypatch):
    data, out = tap_env
    run = lambda **kw: TC.process_song(5, data=data, lang='H', out_root=out, marks_root=data / 'mp3', **kw)
    page = out / 'H' / '005' / 'index.html'
    loads = []
    real = TC.librosa.load
    monkeypatch.setattr(TC.librosa, 'load', lambda *a, **k: loads.append(a) or real(*a, **k))
    first = run()
    fresh_page = page.read_text(encoding='utf-8')
    page.write_text('kept', encoding='utf-8')
    again = run()
    assert again.pop('skipped') is True
    assert again == json.loads(json.dumps(first, default=float))
    assert '(unchanged)' in TC._line({**again, 'skipped': True})
    assert '(unchanged)' not in TC._line(first)
    assert page.read_text(encoding='utf-8') == 'kept'
    # a new arrangement preview: only the page is written again, the same as a full check writes
    rs = config.gen_dir({'data_dir': str(data)}) / 'rs' / 'H' / '005'
    (rs / '005_check_lead.mp3').write_bytes(b'x')
    assert run()['skipped'] is True
    assert len(loads) == 1
    from_stored = page.read_text(encoding='utf-8')
    assert '005_check_lead.mp3' in from_stored
    assert from_stored != fresh_page
    assert 'skipped' not in run(force=True)
    assert page.read_text(encoding='utf-8') == from_stored
    assert len(loads) == 2
    # a missing file, then a changed tap
    (out / 'H' / '005' / '005_seg_meps1.mp3').unlink()
    assert 'skipped' not in run()
    marks = data / 'mp3' / 'sjjm_H_005_marks.txt'
    taps = T.parse_marks(marks)
    marks.write_text(T.marks_text([taps[0] + 0.01, *taps[1:]]), encoding='utf-8')
    assert 'skipped' not in run()
    assert len(loads) == 4


def test_inputs_of_another_language_follow_the_recording_language(tap_env):
    data, _ = tap_env
    gen = config.gen_dir({'data_dir': str(data)})
    args = (data, gen, {'lines': []}, data / 'mp3' / 'sjjm_H_005_marks.txt', data / 'none.mp3', 22050, [('a', 'b', 'c')])
    assert 'reference' not in TC._inputs(5, 'H', *args)
    before = TC._inputs(5, 'E', *args)
    assert before['reference'] == [None, None, None]
    assert before['recording'] is None
    assert before['tracks'] == [['a', 'b', 'c']]
    text = TC.webtext.cache_path(data, 'H', 5)
    text.parent.mkdir(parents=True, exist_ok=True)
    text.write_text('{}', encoding='utf-8')
    assert TC._inputs(5, 'E', *args)['reference'][1] is not None


def test_the_summary_does_not_keep_the_skipped_mark(tmp_path):
    report = {'number': 5, 'title': 'T', 'status': 'ok', 'why': [], 'gate2_errors': [], 'verses': {}}
    TC.write_summary([{**report, 'skipped': True}], tmp_path, 'H')
    assert json.loads((tmp_path / 'H' / 'summary.json').read_text(encoding='utf-8')) == [report]
