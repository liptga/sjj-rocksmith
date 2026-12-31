"""Mutation tests of make_all: lead sheet step arguments, mp3 step, beat plan estimate, score table message."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import make_all as MA


@pytest.fixture
def cfg(tmp_path):
    return {'data_dir': str(tmp_path / 'data'), 'languages': ['H'], 'jwpub': {'dir': 'jwpub'},
            'recordings': {'dir': 'mp3', 'language': 'H', 'songs': 3, 'file_pattern': 'sjjm_{lang}_{n:03d}.mp3',
                           'api': 'https://api', 'source_page': 'https://rec'}}


@pytest.fixture(autouse=True)
def web_texts(monkeypatch):
    """No test downloads the EPUB: the calls of webtext.fetch_all are recorded."""
    calls = []
    monkeypatch.setattr(MA.webtext, 'fetch_all', lambda cfg, data, lang, songs, **kw: calls.append((lang, list(songs), kw)))
    return calls


@pytest.fixture
def ctx():
    return {'langs': ['H', 'E'], 'songs': [], 'nums': [1, 2, 3], 'total': 3, 'force': False}


def test_leadsheets_pass_the_right_arguments_and_paths(cfg, ctx, monkeypatch, capsys):
    import svg_lead
    monkeypatch.setattr(sys, 'path', list(sys.path))
    data, gen = MA.config.data_dir(cfg), MA.config.gen_dir(cfg)
    downloads, fresh_calls, runs = [], [], []
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for',
                        lambda jw, lang, d: downloads.append((jw, lang, d)) or f'jw{lang}')

    def fresh(jwpubs, **kw):
        fresh_calls.append((dict(jwpubs), kw))
        return len(fresh_calls) > 1                     # stale first, fresh after svg_lead.py ran
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', fresh)

    def fake_run(cmd, **kw):
        runs.append([str(c) for c in cmd])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    # H is complete (files + review), E has nothing: the loop must go on to E after H
    out_h, rev_h = gen / 'musicxml_lead_H', gen / 'leadsheet_review' / 'H'
    out_h.mkdir(parents=True)
    rev_h.mkdir(parents=True)
    for n in MA.LEAD_SONGS:
        (out_h / f'{n}_x.musicxml').write_text('x')
    (rev_h / 'index.html').write_text('x')
    MA.step_leadsheets(cfg, ctx)
    out = capsys.readouterr().out
    assert sys.path[0] == str(MA.HERE)
    assert downloads == [(cfg['jwpub'], lang, data) for lang in 'HEX']
    jw = {lang: 'jw' + lang for lang in 'HEX'}
    assert fresh_calls == [(jw, {'data': data}), (jw, {'data': data})]
    assert 'H: 13 lead sheets are there (' + str(rev_h / 'index.html') + ')' in out
    lead_runs = [r for r in runs if r[1].endswith('leadsheet.py')]
    assert len(lead_runs) == 1
    rev_e = gen / 'leadsheet_review' / 'E'
    assert lead_runs[0][2:] == ['-o', str(gen / 'musicxml_lead_E'), '--lang', 'E', '--review', str(rev_e),
                                '--songs', *MA.songs_arg(MA.LEAD_SONGS)]
    assert 'E: look at ' + str(rev_e / 'index.html') + ' (the notes' in out


def test_leadsheets_rerun_when_only_one_of_files_and_review_is_missing(cfg, ctx, monkeypatch):
    import svg_lead
    monkeypatch.setattr(sys, 'path', list(sys.path))
    gen = MA.config.gen_dir(cfg)
    ctx['langs'] = ['H']
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda *a: None)
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', lambda *a, **k: True)
    runs = []
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: runs.append(cmd) or SimpleNamespace(returncode=0))
    out, review = gen / 'musicxml_lead_H', gen / 'leadsheet_review' / 'H'
    out.mkdir(parents=True)
    review.mkdir(parents=True)
    (review / 'index.html').write_text('x')             # review there, no musicxml
    MA.step_leadsheets(cfg, ctx)
    assert len(runs) == 1
    for n in MA.LEAD_SONGS:
        (out / f'{n}_x.musicxml').write_text('x')
    (review / 'index.html').unlink()                    # musicxml there, no review
    MA.step_leadsheets(cfg, ctx)
    assert len(runs) == 2


def test_leadsheets_catalogue_failure_messages(cfg, ctx, monkeypatch, capsys):
    import svg_lead
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda *a: None)
    calls = []
    # svg_lead.py fails although the catalogue is fresh afterwards -> still a Stop
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', lambda *a, **k: calls.append(1) or len(calls) > 1)
    monkeypatch.setattr(MA, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_leadsheets(cfg, ctx)
    assert str(e.value) == 'tools/svg_lead.py could not build the glyph catalogue (see above)'
    # return code 0 but the catalogue is still stale -> Stop
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', lambda *a, **k: False)
    monkeypatch.setattr(MA, 'run', lambda *a, **k: SimpleNamespace(returncode=0))
    with pytest.raises(MA.Stop):
        MA.step_leadsheets(cfg, ctx)
    capsys.readouterr()
    ctx['songs'] = ['5']
    MA.step_leadsheets(cfg, ctx)
    assert capsys.readouterr().out == '  no lead sheet (152-164) among the selection\n'


def test_step_mp3_commands_and_message(cfg, ctx, monkeypatch):
    rec = []
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: rec.append([str(c) for c in cmd]) or SimpleNamespace(returncode=0))
    ctx['songs'], ctx['nums'] = ['2-3'], [2, 3]
    MA.step_mp3(cfg, ctx)
    assert Path(rec[0][1]).name == 'download_mp3.py'
    assert rec[0][2:] == ['2', '3']
    ctx['songs'] = []
    MA.step_mp3(cfg, ctx)
    assert Path(rec[1][1]).name == 'download_mp3.py'
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: SimpleNamespace(returncode=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_mp3(cfg, ctx)
    assert str(e.value).startswith('the recordings could not be downloaded completely.\n  If the links changed')


def test_beat_plan_message_uses_the_recording_files_and_exact_minutes(cfg, monkeypatch):
    seen = []

    def minutes(path):
        seen.append(Path(path))
        return 144.0
    monkeypatch.setattr(MA, 'audio_minutes', minutes)
    msg = MA.beat_plan_message(cfg, [7])
    assert seen == [MA.mp3_dir(cfg) / 'sjjm_H_007.mp3']
    assert '(144 min of audio)' in msg
    assert 'about 60 min' in msg


def test_write_song_scores_message(cfg, monkeypatch, capsys):
    import beat_tightness
    monkeypatch.setattr(beat_tightness, 'write_song_scores', lambda d, lang: True)
    MA.write_song_scores(cfg)
    assert capsys.readouterr().out == ('  ' + beat_tightness.SONG_SCORES.name + ' (the scores the tap apps correct the '
                                       'taps with) rewritten - commit it\n')


def test_step_beat_up_to_date_count_excludes_songs_without_recording(cfg, ctx, monkeypatch, capsys):
    monkeypatch.setattr(MA, 'stale_beat_songs', lambda c, nums: ([], [3]))
    monkeypatch.setattr(MA, 'write_song_scores', lambda c: None)
    MA.step_beat(cfg, ctx)
    assert '  2 beat tightness files are up to date\n' in capsys.readouterr().out


def test_step_beat_stale_message_probe_call_and_setup_text(cfg, ctx, monkeypatch, tmp_path, capsys):
    import beat_tightness
    monkeypatch.setattr(MA, 'stale_beat_songs', lambda c, nums: ([1, 2], []))
    setup = ''.join(f'    {line}\n' for line in beat_tightness.VENV_SETUP)
    cfg['beat'] = {'python': str(tmp_path / 'missing.exe')}
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    assert '  2 songs to analyse (missing or outdated beat file): [1, 2]\n' in capsys.readouterr().out
    assert str(e.value).endswith(setup)

    py = tmp_path / 'py.exe'
    py.write_text('')
    cfg['beat'] = {'python': str(py)}
    seen = []

    def probe(cmd, **kw):
        seen.append((list(cmd), kw))
        return SimpleNamespace(returncode=1, stderr='')
    monkeypatch.setattr(MA.subprocess, 'run', probe)
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    assert seen == [([str(py), '-c', 'import demucs, librosa, soundfile'], {'capture_output': True, 'text': True})]
    assert f'{py} cannot import demucs / librosa / soundfile (?); it is needed to analyse 2 recordings.\n' in str(e.value)
    assert str(e.value).endswith(setup)


def test_step_beat_flushes_the_plan_message(cfg, ctx, monkeypatch, tmp_path):
    monkeypatch.setattr(MA, 'stale_beat_songs', lambda c, nums: ([1], []))
    py = tmp_path / 'py.exe'
    py.write_text('')
    cfg['beat'] = {'python': str(py)}
    monkeypatch.setattr(MA.subprocess, 'run', lambda cmd, **kw: SimpleNamespace(returncode=0, stderr=''))
    monkeypatch.setattr(MA, 'beat_plan_message', lambda c, s: 'PLAN')
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: SimpleNamespace(returncode=1))
    prints = []
    monkeypatch.setattr(MA, 'print', lambda *a, **kw: prints.append((a, kw)), raising=False)
    with pytest.raises(MA.Stop):
        MA.step_beat(cfg, ctx)
    assert (('PLAN',), {'flush': True}) in prints


@pytest.mark.parametrize('count,listed', [(60, True), (61, False)])
def test_step_taps_lists_up_to_60_missing_songs(cfg, ctx, capsys, count, listed):
    ctx['nums'] = list(range(1, count + 1))
    MA.step_taps(cfg, ctx)
    out = capsys.readouterr().out
    assert ('without taps (skipped by the next steps): [1, 2' in out) == listed
    assert (f'{count} songs without taps' in out) == (not listed)


def test_step_align_without_taps_stops_with_the_exact_hint(cfg, ctx, monkeypatch):
    monkeypatch.setattr(MA, 'tapped_songs', lambda c, nums: [])
    with pytest.raises(MA.Stop) as e:
        MA.step_align(cfg, ctx)
    assert str(e.value) == (
        'none of the selected songs has a tap file (data/mp3/sjjm_H_NNN_marks.txt).\n'
        '  Tap the note onsets in the window (start.cmd: click ✔ / ✘ in the Tap File column) or the\n'
        '  Android app (android/), check them with tools/tap_check.py, then run again.')


@pytest.mark.parametrize('jobs_cfg,expected', [({}, '7'), ({'jobs': 3}, '3')])
def test_step_align_commands_and_jobs(cfg, ctx, monkeypatch, jobs_cfg, expected):
    cfg['rocksmith'] = dict(jobs_cfg)
    data, gen = MA.config.data_dir(cfg), MA.config.gen_dir(cfg)
    monkeypatch.setattr(MA, 'tapped_songs', lambda c, nums: [1, 3])
    monkeypatch.setattr(MA.config, 'default_jobs', lambda c=None: MA.config.configured_jobs(c) or 7)
    runs = []

    def fake_run(cmd, **kw):
        runs.append([str(c) for c in cmd])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    MA.step_align(cfg, ctx)
    assert len(runs) == 4                                  # sjj_rs + tap_check for H and E
    for i, lang in enumerate(ctx['langs']):
        rs, chk = runs[2 * i], runs[2 * i + 1]
        assert rs[1] == str(MA.HERE / 'sjj_rs.py')
        assert rs[2:] == ['--lang', lang, '--data', str(data), '--gen', str(gen),
                          '--out', str(gen / 'rs'), '--jobs', expected, '1', '3']
        assert chk[1] == str(MA.HERE / 'tap_check.py')
        assert chk[2:] == ['--lang', lang, '--data', str(data), '--gen', str(gen),
                           '--marks-root', str(data / 'mp3'), '--jobs', expected, '1', '3']
    del runs[:]
    ctx['force'] = True
    MA.step_align(cfg, ctx)
    assert [r[-1] for r in runs] == ['--force'] * 4


def test_step_align_warns_on_debug_failure_and_stops_on_alignment_error(cfg, ctx, monkeypatch, capsys):
    cfg['rocksmith'] = {'jobs': 2}
    monkeypatch.setattr(MA, 'tapped_songs', lambda c, nums: [1])
    codes = {'sjj_rs.py': 0, 'tap_check.py': 1}
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: SimpleNamespace(
        returncode=codes[Path(str(cmd[1])).name]))
    ctx['langs'] = ['H']
    MA.step_align(cfg, ctx)
    assert capsys.readouterr().out == (
        '  WARNING: the tap debug pages could not be written (see above); the packages are not affected\n')
    codes['sjj_rs.py'] = 1
    with pytest.raises(MA.Stop) as e:
        MA.step_align(cfg, ctx)
    assert str(e.value) == ('the alignment step reported errors (see above); songs marked "error" in '
                            + str(MA.config.gen_dir(cfg) / 'rs' / 'H' / 'RESULTS.md'))


def _check_ctx(ctx, tmp_path):
    ctx.update(dotnet='dn', rsbuild=tmp_path / 'rsb', env={'E': '1'})
    return ctx


def _patch_check(monkeypatch, codes, songs, calls, sub_calls):
    monkeypatch.setattr(MA, 'generated_songs', lambda c, lang, nums: songs[lang])

    def fake_run(cmd, **kw):
        calls.append(([str(c) for c in cmd], kw))
        return SimpleNamespace(returncode=codes[Path(str(cmd[1])).name].pop(0))
    monkeypatch.setattr(MA, 'run', fake_run)

    def fake_sub(cmd, **kw):
        sub_calls.append((list(cmd), kw))
        return SimpleNamespace(returncode=codes['rsbuild'].pop(0))
    monkeypatch.setattr(MA.subprocess, 'run', fake_sub)


def test_step_check_commands_and_skips_empty_language(cfg, ctx, tmp_path, monkeypatch, capsys):
    _check_ctx(ctx, tmp_path)
    gen = MA.config.gen_dir(cfg)
    calls, subs = [], []
    codes = {'check_rs.py': [0], 'make_projects.py': [0], 'rsbuild': [0]}
    _patch_check(monkeypatch, codes, {'H': [], 'E': [2, 5]}, calls, subs)
    MA.step_check(cfg, ctx)
    assert '  H: no generated songs among the selection, nothing to check\n' in capsys.readouterr().out
    assert [c[0][1:] for c in calls] == [
        [str(MA.HERE / 'check_rs.py'), str(gen / 'rs' / 'E')],
        [str(MA.HERE / 'make_projects.py'), '--lang', 'E', '--data', str(gen), '2', '5']]
    assert calls[1][1] == {'stdout': MA.subprocess.DEVNULL}
    root = gen / 'rs' / 'E'
    assert subs == [(['dn', str(tmp_path / 'rsb'), '--check', str(root / '002'), str(root / '005')],
                     {'env': {'E': '1'}})]


def test_step_check_counts_every_failure(cfg, ctx, tmp_path, monkeypatch):
    _check_ctx(ctx, tmp_path)
    songs = {'H': [1], 'E': [1]}

    def go(check_rs, rsbuild):
        codes = {'check_rs.py': list(check_rs), 'make_projects.py': [0, 0], 'rsbuild': list(rsbuild)}
        _patch_check(monkeypatch, codes, songs, [], [])
        MA.step_check(cfg, ctx)

    go([0, 0], [0, 0])
    msg = 'the checks found problems (listed above); fix them before building'
    for check_rs, rsbuild in [([1, 0], [0, 0]), ([0, 0], [1, 0]), ([1, 1], [1, 1]),
                              ([1, 0], [1, 0]), ([0, 1], [0, 0]), ([0, 0], [0, 1])]:
        with pytest.raises(MA.Stop) as e:
            go(check_rs, rsbuild)
        assert str(e.value) == msg
    ctx['langs'] = ['H']
    for check_rs, rsbuild in [([1], [1]), ([1], [0]), ([0], [1])]:
        with pytest.raises(MA.Stop):
            go(check_rs, rsbuild)


def test_step_check_projects_failure_stops(cfg, ctx, tmp_path, monkeypatch):
    _check_ctx(ctx, tmp_path)
    codes = {'check_rs.py': [0], 'make_projects.py': [1], 'rsbuild': []}
    _patch_check(monkeypatch, codes, {'H': [1], 'E': []}, [], [])
    with pytest.raises(MA.Stop) as e:
        MA.step_check(cfg, ctx)
    assert str(e.value) == 'the DLC Builder projects could not be written; the reason is printed above'


def test_step_build_commands_messages_and_failure(cfg, ctx, monkeypatch, capsys):
    ctx['env'] = {'E': '1'}
    gen = MA.config.gen_dir(cfg)
    songs = {'H': [], 'E': [4, 6]}
    monkeypatch.setattr(MA, 'generated_songs', lambda c, lang, nums: songs[lang])
    calls, code = [], [0]

    def fake_run(cmd, **kw):
        calls.append(([str(c) for c in cmd], kw))
        return SimpleNamespace(returncode=code[0])
    monkeypatch.setattr(MA, 'run', fake_run)
    MA.step_build(cfg, ctx)
    out = capsys.readouterr().out
    assert '  H: no generated songs among the selection, nothing to build\n' in out
    assert f'  packages: {gen / "dlc" / "E"}\n' in out
    assert calls == [([sys.executable, str(MA.HERE / 'build_dlc.py'), '--lang', 'E', '--data', str(gen), '4', '6'],
                      {'env': {'E': '1'}})]
    code[0] = 1
    with pytest.raises(MA.Stop) as e:
        MA.step_build(cfg, ctx)
    assert str(e.value) == 'some packages failed to build (see above); run again to retry only those'
