"""Beat tightness analysis (tools/beat_tightness.py) on synthetic signals; Demucs is replaced by a fake separator."""
import json

import numpy as np
import pytest
import soundfile as sf

import beat_tightness as B


@pytest.fixture(autouse=True)
def one_job_by_default(monkeypatch):
    """--jobs defaults to config.default_jobs() (the machine's cores); the tests expect the single-process path."""
    monkeypatch.setattr(B.config, 'default_jobs', lambda cfg=None: 1)

DUR = 8.0


def pad(dur=DUR):
    """Sustained chords: no sharp attacks in the 2-9 kHz band."""
    t = np.arange(int(dur * B.SR)) / B.SR
    return 0.2 * sum(np.sin(2 * np.pi * f * t) for f in (220.0, 277.2, 329.6))


def snare(dur=DUR, period=0.5, seed=1):
    """Short noise bursts on a steady pulse (a snare / woodblock)."""
    rng = np.random.default_rng(seed)
    y = np.zeros(int(dur * B.SR))
    n = int(0.03 * B.SR)
    env = np.exp(-np.arange(n) / (0.006 * B.SR))
    for t0 in np.arange(0.25, dur - 0.1, period):
        i = int(t0 * B.SR)
        y[i:i + n] += 0.6 * rng.standard_normal(n) * env
    return y


def write(path, y):
    sf.write(str(path), y.astype(np.float32), B.SR)
    return path


def test_features_tell_a_drum_pulse_from_a_pad():
    S_pad = B.spectrum(pad())
    f_pad = B.features(S_pad * 0.01, S_pad)
    mix = pad() + snare()
    f_drum = B.features(B.spectrum(snare()), B.spectrum(mix))
    assert f_drum['presence'] > f_pad['presence']
    assert f_drum['rate'] == pytest.approx(2.0, abs=0.4)
    assert f_drum['stick'] > B.STRONG
    assert f_drum['regularity'] > 0.5
    assert f_pad['rate'] < 0.5


def test_features_of_silence_and_of_an_empty_band():
    S = np.zeros((B.NFFT // 2 + 1, 100))
    assert B.features(S, S) == {'presence': 0.0, 'rate': 0.0, 'stick': 0.0, 'regularity': 0.0}
    short = B.spectrum(snare(dur=1.0))        # shorter than the longest lag: no regularity
    assert B.features(short, short)['regularity'] == 0.0


def test_peaks_keeps_the_first_of_close_maxima():
    x = np.zeros(40)
    x[[5, 6, 20]] = [1.0, 1.0, 2.0]
    assert list(B.peaks(x)) == [5, 20]


def test_hpss_scores_the_drum_track_higher():
    drum = B.evaluate(B.hpss(pad() + snare()), 'hpss')
    calm = B.evaluate(B.hpss(pad()), 'hpss')
    assert drum['score'] > calm['score']
    assert 0 <= calm['score'] <= drum['score'] <= 100
    assert set(B.FEATURES) <= set(drum)
    assert 'raw' in drum


def test_scaled_clips_and_raw_value_uses_the_constants():
    c = {'x': {**{k: (0.0, 1.0) for k in B.FEATURES}, 'lo': 0.0, 'hi': 2.0}}
    assert B.scaled(1.0, 'x', c) == 50.0
    assert B.scaled(-5, 'x', c) == 0.0
    assert B.scaled(9, 'x', c) == 100.0
    f = {'presence': 1.0, 'rate': 0.0, 'stick': 0.0, 'regularity': 0.4}
    assert B.raw_value(f, 'x', c) == pytest.approx(0.1)
    assert B.transformed({**f, 'presence': 0.0})['presence'] == -8.0


def fake_separate(path):
    y, _ = sf.read(str(path))
    return snare(dur=len(y) / B.SR)


def test_analyze_with_both_methods_and_the_stem_cache(tmp_path):
    f = write(tmp_path / 'song.wav', pad() + snare())
    calls = []

    def sep(p):
        calls.append(p)
        return fake_separate(p)

    r = B.analyze(f, B.METHODS, tmp_path / 'cache', sep)
    assert r['score'] == max(r['demucs']['score'], r['hpss']['score'])
    r2 = B.analyze(f, ('demucs',), tmp_path / 'cache', sep)
    assert len(calls) == 1
    assert r2['demucs'] == r['demucs']          # second time from the cache
    assert B.analyze(f, ('demucs',), None, sep)['demucs']['score'] == pytest.approx(r['demucs']['score'], abs=1)
    assert B.analyze(f)['score'] == r['hpss']['score']


def test_rescore_and_fit_corpus():
    rows = [{'file': str(i), 'hpss': {'presence': 0.001 * (i + 1), 'rate': float(i % 3), 'stick': 2.0 + i,
                                      'regularity': 0.1 * i}} for i in range(10)]
    corpus = B.fit_corpus(rows)
    assert set(corpus) == {'hpss'}
    assert corpus['hpss']['hi'] > corpus['hpss']['lo']
    out = B.rescore(rows, {**B.CORPUS, **corpus})
    assert all(0 <= r['score'] <= 100 for r in out)
    assert out[0]['score'] == out[0]['hpss']['score']
    flat = [{'file': 'a', 'hpss': {'presence': 0.01, 'rate': 1.0, 'stick': 3.0, 'regularity': 0.2}}] * 3
    c = B.fit_corpus(flat)['hpss']                                    # no spread, no drum-less file
    assert c['presence'][1] == 1.0
    assert c['hi'] == c['lo'] + 1.0
    both = [{'file': 'b', 'hpss': flat[0]['hpss'], 'demucs': flat[0]['hpss']}]
    r = B.rescore(both)[0]
    assert r['score'] == max(r['demucs']['score'], r['hpss']['score'])


def test_fit_corpus_exact_constants_and_percentiles():
    """Exact median / IQR (rounded to 4 decimals), lo = median raw, hi = 97th percentile of raw (the default)."""
    rng = np.random.default_rng(7)
    feats = [{'presence': float(rng.uniform(0.001, 0.2)), 'rate': float(rng.uniform(0, 3)),
              'stick': float(rng.uniform(1, 9)), 'regularity': float(rng.uniform(0, 1))} for _ in range(37)]
    results = [{'file': str(i), 'demucs': f} for i, f in enumerate(feats)]   # no hpss at all: that method is skipped
    corpus = B.fit_corpus(results)
    assert set(corpus) == {'demucs'}
    c = corpus['demucs']
    t = [B.transformed(f) for f in feats]
    exp = {}
    for k in B.FEATURES:
        q1, med, q3 = np.percentile([x[k] for x in t], [25, 50, 75])
        exp[k] = (round(float(med), 4), round(float(q3 - q1), 4))
        assert c[k] == exp[k]
        assert isinstance(c[k][0], float)
    raws = np.array([B.raw_value(f, 'demucs', {'demucs': exp}) for f in feats])
    assert c['lo'] == round(float(np.median(raws)), 4)
    assert c['hi'] == round(float(np.percentile(raws, 97.0)), 4)
    assert set(c) == set(B.FEATURES) | {'lo', 'hi'}
    assert B.fit_corpus(results, hi_pct=50.0)['demucs']['hi'] == round(float(np.median(raws)) + 1.0, 4)


def test_song_scores_have_one_decimal(tmp_path):
    f = {'presence': 0.01, 'rate': 1.0, 'stick': 3.0, 'regularity': 0.5}
    (tmp_path / 'sjjm_H_005_beat.json').write_text(json.dumps({'hpss': f, 'demucs': f}), encoding='utf-8')
    v = B.song_scores(tmp_path, 'H')[5]
    assert v == round(v, 1)


def test_parse_songs_and_paths(tmp_path):
    assert B.parse_songs(['1-3', '7']) == [1, 2, 3, 7]
    assert B.beat_path(tmp_path, 'H', 7).name == 'sjjm_H_007_beat.json'
    write(tmp_path / 'b.mp3', pad(1.0))
    write(tmp_path / 'a.mp3', pad(1.0))
    assert [p.name for p in B.audio_files([tmp_path, tmp_path / 'x.wav'])] == ['a.mp3', 'b.mp3', 'x.wav']


def song_folder(tmp_path):
    folder = tmp_path / 'data' / 'mp3'
    folder.mkdir(parents=True)
    write(folder / 'sjjm_H_001.mp3', pad() + snare())
    return folder


def test_analyze_song_writes_once_and_redoes_a_changed_recording(tmp_path):
    folder = song_folder(tmp_path)
    r, state = B.analyze_song(folder, 'H', 1, separate=fake_separate)
    assert state == 'written'
    assert r['file'] == 'sjjm_H_001.mp3'
    assert r['demucs_model'] == B.DEMUCS_MODEL
    stored = json.loads(B.beat_path(folder, 'H', 1).read_text(encoding='utf-8'))
    assert stored['mp3_sha256'] == B.mp3_sha256(folder / 'sjjm_H_001.mp3')
    assert B.analyze_song(folder, 'H', 1, separate=fake_separate)[1] == 'up to date'
    assert B.analyze_song(folder, 'H', 1, force=True, separate=fake_separate)[1] == 'written'
    write(folder / 'sjjm_H_001.mp3', pad())                           # a new version of the recording
    assert B.read_beat(B.beat_path(folder, 'H', 1), folder / 'sjjm_H_001.mp3') is None
    assert B.analyze_song(folder, 'H', 1, separate=fake_separate)[1] == 'written'


def test_make_song_one_run_writes_the_beat_file_and_the_bass_stem(tmp_path):
    import bass_stem
    folder = song_folder(tmp_path)
    runs = []

    def many(path, sources):
        runs.append(tuple(sources))
        return {s: fake_separate(path) for s in sources}
    r, state, stem = B.make_song(folder, 'H', 1, bass=True, separate_many=many)
    assert (state, stem, runs) == ('written', 'written', [('drums', 'bass')])
    assert bass_stem.available(folder, 'H', 1)
    doc = json.loads(bass_stem.cache_path(folder, 'H', 1).read_text(encoding='utf-8'))
    assert doc['mp3_sha256'] == B.mp3_sha256(folder / 'sjjm_H_001.mp3')
    assert doc['demucs_model'] == B.DEMUCS_MODEL
    assert B.make_song(folder, 'H', 1, bass=True, separate_many=many)[1:] == ('up to date', 'up to date')
    assert len(runs) == 1                                            # an up-to-date stem is not redone


def test_make_song_bass_only_run_for_an_up_to_date_beat_file(tmp_path):
    import bass_stem
    folder = song_folder(tmp_path)
    B.analyze_song(folder, 'H', 1, separate=fake_separate)
    runs = []

    def many(path, sources):
        runs.append(tuple(sources))
        return {s: fake_separate(path) for s in sources}
    assert B.make_song(folder, 'H', 1, bass=True, separate_many=many)[1:] == ('up to date', 'written')
    assert runs == [('bass',)]
    assert bass_stem.available(folder, 'H', 1)


def test_make_song_without_bass_makes_no_stem(tmp_path):
    import bass_stem
    folder = song_folder(tmp_path)
    r, state, stem = B.make_song(folder, 'H', 1, separate=fake_separate,
                                 separate_many=lambda *a: pytest.fail('no stem wanted'))
    assert (state, stem) == ('written', None)
    assert not bass_stem.available(folder, 'H', 1)


def test_run_songs_bass_stem_flag(tmp_path, monkeypatch, capsys):
    folder = song_folder(tmp_path)
    monkeypatch.setattr(B, 'separate_sources', lambda path, sources=(): {s: fake_separate(path) for s in sources})
    assert B.main(['--songs', '1', '--data', str(tmp_path / 'data'), '--bass-stem']) == 0
    assert 'bass stem written' in capsys.readouterr().out


def test_read_beat_rejects_missing_broken_and_incomplete_files(tmp_path):
    p = tmp_path / 'x_beat.json'
    assert B.read_beat(p) is None
    p.write_text('{', encoding='utf-8')
    assert B.read_beat(p) is None
    p.write_text(json.dumps({'hpss': {}}), encoding='utf-8')
    assert B.read_beat(p) is None
    f = {'presence': 0.01, 'rate': 1.0, 'stick': 3.0, 'regularity': 0.2}
    p.write_text(json.dumps({'hpss': f, 'demucs': f, 'score': -1}), encoding='utf-8')
    expected = max(B.evaluate(f, m)['score'] for m in B.METHODS)
    assert B.read_beat(p)['score'] == expected                            # rescored with the current constants


def test_main_songs_mode(tmp_path, monkeypatch, capsys):
    folder = song_folder(tmp_path)
    monkeypatch.setattr(B, 'separate_drums', fake_separate)
    assert B.main(['--songs', '1', '--data', str(tmp_path / 'data')]) == 0
    assert '(written)' in capsys.readouterr().out
    assert B.main(['--songs', '1', '--data', str(tmp_path / 'data')]) == 0
    assert '(up to date)' in capsys.readouterr().out


def test_main_paths_json_resume_and_fit(tmp_path, capsys):
    a = write(tmp_path / 'a.mp3', pad(3.0) + snare(3.0))
    b = write(tmp_path / 'b.mp3', pad(3.0))
    out = tmp_path / 'r.json'
    assert B.main([str(a), '--json', str(out)]) == 0
    assert len(json.loads(out.read_text(encoding='utf-8'))) == 1
    assert B.main([str(tmp_path), '--json', str(out), '--resume', '--jobs', '2']) == 0
    rows = json.loads(out.read_text(encoding='utf-8'))
    assert sorted(r['file'] for r in rows) == sorted([str(a), str(b)])
    assert 'sjjm' not in capsys.readouterr().out
    assert B.main(['--fit', '--json', str(out)]) == 0
    assert '"hpss"' in capsys.readouterr().out
    assert B.main([str(b)]) == 0
    assert 'b.mp3' in capsys.readouterr().out


def test_main_needs_paths_or_songs():
    with pytest.raises(SystemExit):
        B.main([])


def test_table_shows_missing_methods_as_dashes():
    rows = [{'file': 'x/a.mp3', 'hpss': {'score': 12.0}, 'score': 12.0},
            {'file': 'b.mp3', 'demucs': {'score': 50.0}, 'score': 50.0}]
    lines = B.table(rows).splitlines()
    assert lines[1].split()[2] == '-'
    assert lines[2].split()[1] == '-'


def test_final_score_is_the_higher_method():
    assert B.final_score({'hpss': {'score': 83.4}, 'demucs': {'score': 2.6}}) == 83.4
    assert B.final_score({'hpss': {'score': 19.4}, 'demucs': {'score': 100.0}}) == 100.0
    assert B.final_score({'hpss': {'score': 5.0}}) == 5.0


def test_song_scores_table_round_trip(tmp_path, capsys):
    d = tmp_path / 'data' / 'mp3'
    d.mkdir(parents=True)
    f = {'presence': 0.01, 'rate': 1.0, 'stick': 3.0, 'regularity': 0.5}
    for n in (2, 10):
        (d / f'sjjm_H_{n:03d}_beat.json').write_text(json.dumps({'hpss': dict(f), 'demucs': dict(f)}),
                                                      encoding='utf-8')
    (d / 'sjjm_H_011_beat.json').write_text('broken', encoding='utf-8')        # unreadable: left out
    scores = B.song_scores(d, 'H')
    assert set(scores) == {2, 10}
    assert all(isinstance(v, float) for v in scores.values())
    out = tmp_path / 'scores.json'
    assert B.write_song_scores(d, 'H', out) is True
    assert B.write_song_scores(d, 'H', out) is False                           # unchanged
    assert B.load_song_scores(out) == scores
    assert json.loads(out.read_text(encoding='utf-8'))['language'] == 'H'
    assert B.load_song_scores(tmp_path / 'missing.json') == {}
    out.write_text('{"scores": 3}', encoding='utf-8')
    assert B.load_song_scores(out) == {}
    assert B.main(['--song-scores', str(out), '--data', str(tmp_path / 'data')]) == 0
    assert 'written' in capsys.readouterr().out
    assert B.load_song_scores(out) == scores


def test_song_scores_default_path(tmp_path, monkeypatch, capsys):
    path = tmp_path / 'default.json'
    monkeypatch.setattr(B, 'SONG_SCORES', path)
    (tmp_path / 'data' / 'mp3').mkdir(parents=True)
    assert B.main(['--song-scores', '--data', str(tmp_path / 'data')]) == 0
    assert str(path) in capsys.readouterr().out
    assert B.load_song_scores() == {}


def test_committed_song_scores_match_the_beat_files():
    """The table packaged into the tap apps must follow the committed beat files (python tools/beat_tightness.py
    --song-scores after a change)."""
    folder = B.SONG_SCORES.parent.parent / 'data' / 'mp3'
    assert B.load_song_scores() == B.song_scores(folder, 'H')


def test_table_exact_layout():
    rows = [{'file': 'x/a.mp3', 'hpss': {'score': 12.0}, 'demucs': {'score': 50.25}, 'score': 50.25},
            {'file': 'b.mp3', 'hpss': {'score': 1.0}, 'score': 1.0},
            {'file': 'c.mp3', 'demucs': {'score': 7.0}, 'score': 7.0}]
    assert B.table(rows) == '\n'.join([
        f'{"file":<28} {"hpss":>6} {"demucs":>7} {"score":>6}',
        f'{"a.mp3":<28}   12.0    50.2   50.2',
        f'{"b.mp3":<28}    1.0       -    1.0',
        f'{"c.mp3":<28}      -     7.0    7.0'])


def test_write_song_scores_file_text_is_exact(tmp_path):
    d = tmp_path / 'mp3'
    d.mkdir()
    out = tmp_path / 's.json'
    assert B.write_song_scores(d, 'H', out) is True
    text = out.read_text(encoding='utf-8')
    doc = json.loads(text)
    assert list(doc) == ['about', 'language', 'scores']
    assert doc['about'] == ('Beat tightness score (0-100) of every song recording, for the tap calibration of both tap '
                            'apps (tools/sjjrs/calibration.py tap_offset_ms); written by tools/beat_tightness.py '
                            '--song-scores from data/mp3/sjjm_<lang>_NNN_beat.json (do not edit by hand).')
    assert text == json.dumps(doc, indent=1) + '\n'
    assert text.startswith('{\n "about"')


def test_analyze_song_file_text_and_cache(tmp_path):
    folder = song_folder(tmp_path)
    cache = tmp_path / 'cache'
    r, _ = B.analyze_song(folder, 'H', 1, cache=cache, separate=fake_separate)
    assert list(cache.glob('*.drums.flac'))                                  # the cache argument reaches analyze
    text = B.beat_path(folder, 'H', 1).read_text(encoding='utf-8')
    assert text == json.dumps(r, indent=1) + '\n'
    assert text.startswith('{\n "file"')


def run_help(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '500')
    with pytest.raises(SystemExit) as e:
        B.main(['--help'])
    assert e.value.code == 0
    return capsys.readouterr().out


def test_main_help_text_and_options(monkeypatch, capsys):
    out = run_help(monkeypatch, capsys)
    flat = ' '.join(out.split())
    assert B.__doc__.strip() in out                                     # raw description, not reflowed
    for s in ['audio files or folders (every *.mp3 in them)',
              'song numbers / ranges: both methods, result files sjjm_<lang>_NNN_beat.json next to the '
              'recordings (skipped when up to date)',
              'with --songs: the download folder (recordings in <data>/mp3)',
              'with --songs: language of the recordings',
              'with --songs: analyze again even when up to date',
              'write / extend the results here', 'skip files already in --json',
              'folder for the separated drum stems', 'parallel processes (hpss only)',
              'rewrite the score table of the tap apps (default: calibration/song_beat_scores.json) from '
              'the result files of <data>/mp3',
              'print CORPUS constants fitted to the --json results (no audio is read) and rescore them',
              '--method {hpss,demucs,both}', '--songs N [N ...]', '--song-scores [FILE]']:
        assert ' ' + s + ' ' in ' ' + flat + ' ', s                      # the whole help string, not a substring


def test_main_defaults_and_flags(tmp_path, monkeypatch, capsys):
    song_folder(tmp_path)
    monkeypatch.chdir(tmp_path)                                         # default --data 'data', --lang 'H'
    monkeypatch.setattr(B, 'separate_drums', fake_separate)
    calls = []
    real_print = print
    monkeypatch.setattr(B, 'print', lambda *a, **k: (calls.append(k), real_print(*a, **k)), raising=False)
    assert B.main(['--songs', '1', '--cache', str(tmp_path / 'c')]) == 0
    assert '(written)' in capsys.readouterr().out
    assert list((tmp_path / 'c').glob('*.drums.flac'))
    assert calls == [{'flush': True}]
    assert B.main(['--songs', '1']) == 0
    assert '(up to date)' in capsys.readouterr().out
    assert B.main(['--songs', '1', '--force']) == 0
    assert '(written)' in capsys.readouterr().out
    a = write(tmp_path / 'a.mp3', pad(3.0) + snare(3.0))
    calls.clear()
    assert B.main([str(a)]) == 0                                        # default --jobs 1: one line per file + table
    assert capsys.readouterr().out.count('a.mp3') == 2
    assert calls[0] == {'flush': True}
    for m in ('hpss', 'demucs', 'both'):
        assert B.main([str(a), '--method', m]) == 0
        capsys.readouterr()
    with pytest.raises(SystemExit):
        B.main([str(a), '--method', 'other'])
    capsys.readouterr()


def test_main_song_scores_messages(tmp_path, capsys):
    out = tmp_path / 's.json'
    assert B.main(['--song-scores', str(out), '--data', str(tmp_path / 'data')]) == 0
    assert capsys.readouterr().out == f'{out}: written\n'
    assert B.main(['--song-scores', str(out), '--data', str(tmp_path / 'data')]) == 0
    assert capsys.readouterr().out == f'{out}: up to date\n'


def test_main_argument_errors(tmp_path, capsys):
    for args in ([], ['--fit'], ['--json', str(tmp_path / 'x.json')]):
        with pytest.raises(SystemExit):
            B.main(args)
        assert capsys.readouterr().err.endswith('error: give audio files / folders, --songs, or --fit with --json\n')


def test_main_json_is_only_read_with_resume_or_fit(tmp_path, capsys):
    a = write(tmp_path / 'a.mp3', pad(3.0) + snare(3.0))
    out = tmp_path / 'r.json'
    out.write_text(json.dumps([{'file': 'old.mp3', 'score': 1.0}]), encoding='utf-8')
    assert B.main([str(a), '--json', str(out)]) == 0                    # no --resume: the old content is replaced
    assert [r['file'] for r in json.loads(out.read_text(encoding='utf-8'))] == [str(a)]
    assert B.main([str(a), '--resume']) == 0                            # --resume without --json: nothing to read
    capsys.readouterr()


def test_main_fit_prints_and_rewrites_exactly(tmp_path, capsys):
    rng = np.random.default_rng(3)

    def feat():
        return {'presence': float(rng.uniform(0.001, 0.2)), 'rate': float(rng.uniform(0, 3)),
                'stick': float(rng.uniform(1, 9)), 'regularity': float(rng.uniform(0, 1))}
    rows = [{'file': f'{i}.mp3', 'hpss': feat(), 'demucs': feat()} for i in range(15)]
    out = tmp_path / 'r.json'
    out.write_text(json.dumps(rows), encoding='utf-8')
    corpus = B.fit_corpus(json.loads(json.dumps(rows)))
    assert B.main(['--fit', '--json', str(out)]) == 0
    assert capsys.readouterr().out == json.dumps(corpus, indent=1) + '\n'
    expected = B.rescore(json.loads(json.dumps(rows)), {**B.CORPUS, **corpus})
    assert out.read_text(encoding='utf-8') == json.dumps(expected, indent=1)


class _FakePool:
    created = []

    def __init__(self, workers=None):
        _FakePool.created.append(workers)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def map(self, fn, items):
        return [fn(i) for i in items]


def _fake_main_env(monkeypatch, tmp_path):
    """Replace analyze / audio_files / the process pool / Path.write_text by recorders."""
    files = [tmp_path / 'a.mp3', tmp_path / 'b.mp3']
    calls, writes = [], []
    _FakePool.created = []

    def fake_analyze(f, methods, cache=None):
        calls.append((f, methods, cache))
        return {'file': str(f), 'hpss': {'score': 1.5}, 'score': 1.5}

    real_write = B.Path.write_text

    def rec_write(self, text, *args, **kw):
        writes.append((text, args, kw))
        return real_write(self, text, *args, **kw)

    monkeypatch.setattr(B, 'analyze', fake_analyze)
    monkeypatch.setattr(B, 'audio_files', lambda paths: list(files))
    monkeypatch.setattr(B, 'ProcessPoolExecutor', _FakePool)
    monkeypatch.setattr(B.Path, 'write_text', rec_write)
    return files, calls, writes


def test_main_method_both_uses_both_methods_serially(tmp_path, monkeypatch):
    files, calls, _ = _fake_main_env(monkeypatch, tmp_path)
    assert B.main(['x', '--method', 'both', '--jobs', '2']) == 0
    assert [c[1] for c in calls] == [B.METHODS, B.METHODS]            # no pool for 'both'
    assert _FakePool.created == []
    calls.clear()
    assert B.main(['x', '--method', 'demucs', '--jobs', '2']) == 0
    assert [c[1] for c in calls] == [('demucs',)] * 2
    assert _FakePool.created == []


def test_main_pool_only_for_hpss_with_several_jobs(tmp_path, monkeypatch):
    files, calls, _ = _fake_main_env(monkeypatch, tmp_path)
    B.main(['x'])                                                      # hpss, 1 job
    B.main(['x', '--jobs', '1'])
    assert _FakePool.created == []
    assert [c[1:] for c in calls] == [(('hpss',), None)] * 4
    calls.clear()
    B.main(['x', '--jobs', '2'])
    assert _FakePool.created == [2]
    assert [c[1:] for c in calls] == [(('hpss',), None)] * 2          # _hpss_only
    B.main(['x', '--jobs', '3'])
    assert _FakePool.created == [2, 3]


def test_main_serial_output_cache_and_json_writes(tmp_path, monkeypatch, capsys):
    files, calls, writes = _fake_main_env(monkeypatch, tmp_path)
    prints = []
    real_print = print
    monkeypatch.setattr(B, 'print', lambda *a, **k: (prints.append((a, k)), real_print(*a, **k)), raising=False)
    out = tmp_path / 'r.json'
    assert B.main(['x', '--json', str(out), '--cache', 'cdir']) == 0
    assert [c[2] for c in calls] == ['cdir', 'cdir']
    rows = [{'file': str(f), 'hpss': {'score': 1.5}, 'score': 1.5} for f in files]
    assert [w[0] for w in writes] == [json.dumps(rows[:1], indent=1), json.dumps(rows, indent=1),
                                      json.dumps(rows, indent=1)]
    assert all(w[1] == () and w[2] == {'encoding': 'utf-8'} for w in writes)
    lines = [B.table(rows[i:i + 1]).splitlines()[1] for i in range(2)]
    assert [p[0] for p in prints[:2]] == [(lines[0],), (lines[1],)]
    assert all(p[1] == {'flush': True} for p in prints[:2])
    assert prints[2] == ((B.table(rows),), {})
    assert capsys.readouterr().out == '\n'.join(lines) + '\n' + B.table(rows) + '\n'


def test_main_fit_writes_utf8(tmp_path, monkeypatch):
    _, _, writes = _fake_main_env(monkeypatch, tmp_path)
    out = tmp_path / 'r.json'
    monkeypatch.setattr(B, 'fit_corpus', lambda old: {})
    monkeypatch.setattr(B, 'rescore', lambda old, c: [])
    out.write_text('[]', encoding='utf-8')
    writes.clear()
    assert B.main(['--fit', '--json', str(out)]) == 0
    assert writes == [('[]', (), {'encoding': 'utf-8'})]


def test_main_option_help_strings_and_error_message_are_exact(tmp_path, monkeypatch):
    _fake_main_env(monkeypatch, tmp_path)
    helps, errors = {}, []
    real_add = B.argparse.ArgumentParser.add_argument

    def rec_add(self, *names, **kw):
        helps[names[0]] = kw.get('help')
        return real_add(self, *names, **kw)

    def rec_error(self, msg):
        errors.append(msg)
        raise SystemExit(2)

    monkeypatch.setattr(B.argparse.ArgumentParser, 'add_argument', rec_add)
    monkeypatch.setattr(B.argparse.ArgumentParser, 'error', rec_error)
    assert B.main(['x']) == 0
    assert helps['paths'] == 'audio files or folders (every *.mp3 in them)'
    assert helps['--data'] == 'with --songs: the download folder (recordings in <data>/mp3)'
    assert helps['--lang'] == 'with --songs: language of the recordings'
    assert helps['--force'] == 'with --songs: analyze again even when up to date'
    assert helps['--json'] == 'write / extend the results here'
    assert helps['--resume'] == 'skip files already in --json'
    assert helps['--cache'] == 'folder for the separated drum stems'
    assert helps['--jobs'] == 'parallel processes (hpss only)'
    assert helps['--fit'] == ('print CORPUS constants fitted to the --json results (no audio is read) '
                              'and rescore them')
    with pytest.raises(SystemExit):
        B.main([])
    assert errors == ['give audio files / folders, --songs, or --fit with --json']


def test_main_reads_resume_json_as_utf8(tmp_path, monkeypatch):
    _fake_main_env(monkeypatch, tmp_path)
    out = tmp_path / 'r.json'
    out.write_text('[]', encoding='utf-8')
    reads = []
    real_read = B.Path.read_text

    def rec_read(self, *args, **kw):
        reads.append((args, kw))
        return real_read(self, *args, **kw)

    monkeypatch.setattr(B.Path, 'read_text', rec_read)
    assert B.main(['x', '--json', str(out), '--resume']) == 0
    assert reads == [((), {'encoding': 'utf-8'})]


def test_demucs_device_uses_a_cuda_gpu_when_torch_sees_one():
    from types import SimpleNamespace
    fake = lambda seen: SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: seen))
    assert B.demucs_device(fake(True)) == 'cuda'
    assert B.demucs_device(fake(False)) == 'cpu'


def test_separation_current_default_shifts_is_one(monkeypatch):
    doc = {'demucs_model': B.DEMUCS_MODEL}                      # predates demucs_shifts: made with Demucs's default, 1
    monkeypatch.setattr(B, 'DEMUCS_SHIFTS', 1)
    assert B.separation_current(doc) is True
    monkeypatch.setattr(B, 'DEMUCS_SHIFTS', 2)
    assert B.separation_current(doc) is False
    assert B.separation_current({**doc, 'demucs_shifts': 2}) is True
    assert B.separation_current({'demucs_model': 'other', 'demucs_shifts': 2}) is False


def test_analyze_song_writes_the_result_file_as_utf8(tmp_path, monkeypatch):
    import pathlib
    folder = song_folder(tmp_path)
    calls = []
    real = pathlib.Path.write_text

    def spy(self, data, *a, **k):
        calls.append((a, k))
        return real(self, data, *a, **k)
    monkeypatch.setattr(pathlib.Path, 'write_text', spy)
    B.analyze_song(folder, 'H', 1, separate=fake_separate)
    assert calls == [((), {'encoding': 'utf-8'})]


def test_make_song_changed_recording_needs_a_full_run(tmp_path):
    folder = song_folder(tmp_path)
    B.analyze_song(folder, 'H', 1, separate=fake_separate)
    write(folder / 'sjjm_H_001.mp3', pad())                       # the beat file belongs to the old recording
    runs = []

    def many(path, sources):
        runs.append(tuple(sources))
        return {s: fake_separate(path) for s in sources}
    assert B.make_song(folder, 'H', 1, bass=True, separate_many=many)[1:] == ('written', 'written')
    assert runs == [('drums', 'bass')]


def test_parser_bass_stem_help_text():
    a = next(x for x in B._make_parser()._actions if '--bass-stem' in x.option_strings)
    assert a.help == ('with --songs: also write the bass stem (tools/bass_stem.py) from the same Demucs run; a '
                      'song with an up-to-date beat file but no stem gets a bass-only run')


def test_run_songs_reports_its_progress_to_the_window(tmp_path, monkeypatch, capsys):
    song_folder(tmp_path)
    monkeypatch.setattr(B, 'separate_sources', lambda path, sources=(): {s: fake_separate(path) for s in sources})
    monkeypatch.setenv('SJJ_PROGRESS_RANGE', '0:1')
    assert B.main(['--songs', '1', '--data', str(tmp_path / 'data'), '--bass-stem']) == 0
    assert '##PROGRESS 1.0000 recording 1 (1/1)' in capsys.readouterr().out
