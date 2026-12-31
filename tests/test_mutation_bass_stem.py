"""Mutation-testing steps for tools/bass_stem.py: the stem/cache writers, `_relative`, `curves` and `_span`."""
import json
import sys
import types
from pathlib import Path

import numpy as np

import bass_stem as S


def test_ensure_stem_hands_the_recording_to_the_separator(tmp_path):
    (tmp_path / 'sjjm_H_024.mp3').write_bytes(b'recording')
    seen = []

    def separate(mp3):
        seen.append(mp3)
        return np.zeros(100, dtype=np.float32)
    assert S.ensure_stem(tmp_path, 'H', 24, separate=separate) == 'written'
    assert seen == [tmp_path / 'sjjm_H_024.mp3']


def test_write_stem_passes_float32_clipped_pcm24_and_writes_the_cache_keys(tmp_path, monkeypatch):
    (tmp_path / 'sjjm_H_024.mp3').write_bytes(b'recording')
    got = {}

    def fake_write(path, data, sr, **kw):
        got.update(path=path, data=data, sr=sr, kw=kw)
    monkeypatch.setitem(sys.modules, 'soundfile', types.SimpleNamespace(write=fake_write))
    S.write_stem(tmp_path, 'H', 24, np.array([-3.0, -0.5, 0.25, 2.0]))
    assert got['path'] == str(tmp_path / 'sjjm_H_024_bass.flac')
    assert got['data'].dtype == np.float32
    assert list(got['data']) == [-1.0, -0.5, 0.25, 1.0]
    assert got['sr'] == S.SR
    assert got['kw'] == {'subtype': 'PCM_24'}
    doc = json.loads((tmp_path / 'sjjm_H_024_bass.json').read_text(encoding='utf-8'))
    assert set(doc) == {'file', 'mp3_sha256', 'demucs_model', 'demucs_shifts', 'stem', 'grid_sha256', 'points'}
    assert doc['file'] == 'sjjm_H_024.mp3'
    assert doc['stem'] == 'sjjm_H_024_bass.flac'
    assert doc['grid_sha256'] is None
    assert doc['points'] is None


def test_write_cache_format(tmp_path, monkeypatch):
    calls = []
    real = Path.write_text

    def spy(self, text, *a, **kw):
        calls.append(kw)
        return real(self, text, *a, **kw)
    monkeypatch.setattr(Path, 'write_text', spy)
    S._write_cache(tmp_path, 'H', 1, {'a': 1, 'b': 'é'})
    assert calls == [{'encoding': 'utf-8'}]
    raw = (tmp_path / 'sjjm_H_001_bass.json').read_bytes().replace(b'\r\n', b'\n')
    assert raw =='{\n "a": 1,\n "b": "\\u00e9"\n}\n'.encode()


def test_relative_scales_by_the_95th_percentile():
    x = np.arange(101, dtype=float)             # 95th percentile = 95
    assert list(S._relative(x)) == list(x / 95.0)
    small = np.array([0.0, 0.5])                # reference below 1 still divides
    assert abs(S._relative(small)[1] - 0.5 / np.percentile(small, 95)) < 1e-12
    assert list(S._relative(np.zeros(3))) == [0.0, 0.0, 0.0]
    assert len(S._relative(np.array([]))) == 0


def test_curves_calls_librosa_with_the_module_constants(monkeypatch):
    import librosa
    seen = {}
    real_pyin, real_onset = librosa.pyin, librosa.onset.onset_strength

    def pyin(*a, **kw):
        seen['pyin'] = kw
        return real_pyin(*a, **kw)

    def onset(*a, **kw):
        seen['onset'] = kw
        return real_onset(*a, **kw)
    monkeypatch.setattr(librosa, 'pyin', pyin)
    monkeypatch.setattr(librosa.onset, 'onset_strength', onset)
    y = (0.3 * np.sin(2 * np.pi * 55 * np.arange(S.SR // 2) / S.SR)).astype(np.float32)
    env, rms, f0, voiced = S.curves(y)
    assert seen['pyin'] == {'fmin': S.FMIN, 'fmax': S.FMAX, 'sr': S.PITCH_SR, 'frame_length': 2048,
                            'hop_length': S.HOP}
    assert seen['onset']['hop_length'] == S.HOP
    assert seen['onset']['sr'] == S.SR
    assert len(f0) == len(voiced)


def test_span_edges():
    assert S._span(0, 0, 10, 100) == (0, 1)             # starts at frame 0, never empty
    assert S._span(0, 2, 10, 100) == (0, 20)
    assert S._span(5, 5, 10, 100) == (50, 51)           # empty time range: exactly one frame
    assert S._span(20, 30, 10, 10) == (9, 10)           # beyond the end: the last frame
    assert S._span(9.9, 12, 10, 10) == (9, 10)


GRID_TIMES = [0.2, 0.7123, 1.2, 1.23, 1.26, 1.29, 1.9, 2.4, 2.9, 4.0, 5.0, 6.0, 7.0]
GRID_GOLDEN = [  # (t, level, midi, voiced, onset) of the points of GRID_TIMES on the synthetic curves below
    (0.2, 0.428, 52.24, 0.64, 0.965), (0.456, 0.484, 48.25, 0.45, 0.541), (0.712, 0.558, 45.0, 0.3, 0.19),
    (0.956, 0.519, 51.23, 0.45, 0.674), (1.2, 0.524, 46.55, 1.0, 0.192), (1.215, 0.797, 46.55, 1.0, 0.0),
    (1.23, 0.391, None, 1.0, 0.055), (1.245, 0.555, 56.52, 1.0, 0.0), (1.26, 0.161, 56.52, 1.0, 1.051),
    (1.275, 0.901, 56.16, 1.0, 0.0), (1.29, 0.565, None, 0.23, 0.749), (1.595, 0.411, 52.57, 0.46, 0.71),
    (1.9, 0.468, 47.19, 0.73, 0.571), (2.15, 0.516, None, 0.2, 0.891), (2.4, 0.587, 52.78, 0.55, 1.011),
    (2.65, 0.58, 50.93, 0.73, 0.951), (2.9, 0.512, None, 1.0, 0.906), (3.45, 0.486, 50.96, 0.52, 0.932),
    (4.0, 0.44, 51.0, 0.68, 0.864), (4.5, 0.52, 53.2, 0.81, 0.892), (5.0, 0.492, 48.63, 0.41, 0.867),
    (5.5, 0.481, 50.37, 0.62, 0.845), (6.0, 0.531, 50.99, 0.55, 0.849), (6.5, 0.528, 48.83, 0.48, 0.966),
    (7.0, 0.516, 50.24, 0.82, 0.481), (7.5, 0.454, 49.61, 0.59, 0.932)]


def test_analyze_grid_exact_values_on_synthetic_curves(monkeypatch):
    """Random onset / RMS / pitch curves: every slot / window / rounding of analyze_grid changes some value. Special
    slots: exactly 30 % voiced (still pitched), 20 % voiced with real f0 (no pitch), fully voiced with NaN f0 (no
    pitch), and unvoiced frames that carry an f0 (ignored)."""
    dur = 8.0
    rate, prate = S.SR / S.HOP, S.PITCH_SR / S.HOP
    rng = np.random.default_rng(5)
    env = rng.random(int(dur * rate) + 1)
    rms = rng.random(int(dur * rate) + 1)
    n = int(dur * prate) + 1
    f0 = 110 * 2 ** rng.random(n)
    voiced = rng.random(n) > 0.4
    f0[rng.random(n) < 0.1] = np.nan
    voiced[31:41] = [1, 1, 1] + [0] * 7
    voiced[93:103] = [0, 1, 0, 0, 0, 0, 0, 1, 0, 0]
    voiced[125:149] = True
    f0[125:149] = np.nan
    f0[31:41] = 110.0
    f0[93:103] = 110.0
    monkeypatch.setattr(S, 'curves', lambda y: (env, rms, f0, voiced))
    pts = S.analyze_grid(np.zeros(int((dur + 1) * S.SR)), GRID_TIMES)    # the last slot ends before the stem does
    assert len(pts) == len(GRID_GOLDEN)
    for p, (t, level, midi, share, onset) in zip(pts, GRID_GOLDEN):
        assert list(p) == ['t', 'beat', 'half', 'level', 'midi', 'voiced', 'onset']
        assert (p['t'], p['level'], p['midi'], p['voiced'], p['onset']) == (t, level, midi, share, onset)

def test_analyze_grid_first_slot_start_and_last_beat_end(monkeypatch):
    """A first beat later than 0.5 s (its median window starts 0.5 s before it) and a last beat step other than 1 s (the
    last beat's slot ends at its own half beat, not 0.5 s after it)."""
    rate, prate = S.SR / S.HOP, S.PITCH_SR / S.HOP
    rng = np.random.default_rng(7)
    env = rng.random(int(4 * rate) + 1)
    rms = rng.random(int(4 * rate) + 1)
    n = int(4 * prate) + 1
    f0 = 110 * 2 ** rng.random(n)
    voiced = rng.random(n) > 0.3
    monkeypatch.setattr(S, 'curves', lambda y: (env, rms, f0, voiced))
    pts = S.analyze_grid(np.zeros(5 * S.SR), [1.0, 1.4])
    got = [(p['t'], p['level'], p['midi'], p['voiced'], p['onset']) for p in pts]
    assert got == [(1.0, 0.464, 49.24, 0.56, 0.735), (1.2, 0.575, 50.66, 0.75, 1.02),
                   (1.4, 0.515, 47.29, 0.67, 0.605), (1.6, 0.524, 49.85, 0.71, 0.885)]


def test_beatmap_path_and_default_gen_names(monkeypatch, tmp_path):
    assert S.beatmap_path(tmp_path, 'H', 7).parts[-4:] == ('rs', 'H', '007', '007_beatmap.csv')
    seen = []
    real = Path.read_text

    def spy(self, *a, **kw):
        seen.append(kw)
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, 'read_text', spy)
    version = real(S.ROOT / 'VERSION', encoding='utf-8').strip()
    assert S.default_gen().parts[-2:] == ('data', f'V{version}')
    assert seen == [{'encoding': 'utf-8'}]
    seen.clear()
    (tmp_path / 'b.csv').write_text('h\n1;1;2.5\n', encoding='utf-8')
    assert S.read_beatmap(tmp_path / 'b.csv') == [2.5]
    assert seen == [{'encoding': 'utf-8'}]


def _stub_run_song(monkeypatch):
    seen = []
    monkeypatch.setattr(S, 'run_song', lambda *a: seen.append(a) or 'line')
    return seen


def test_main_help_text_is_exact(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '400')
    try:
        S.main(['--help'])
    except SystemExit as e:
        assert e.code == 0
    out = capsys.readouterr().out
    assert S.__doc__.strip() in out          # description, kept verbatim by the raw formatter
    assert '--songs N [N ...]' in out
    for text in ('song numbers / ranges', 'the download folder (recordings in <data>/mp3)',
                 'the generated folder holding rs/<lang>/NNN/NNN_beatmap.csv (default data/V<version>)',
                 'language of the recordings', 'separate again even when the stem is up to date'):
        # whole text between the column gap and the line end (an XX...XX wrapping would not match)
        assert any(line.endswith('  ' + text) for line in out.splitlines())


def test_main_requires_songs_and_reports_bad_ones(monkeypatch, capsys):
    _stub_run_song(monkeypatch)
    for argv in ([], ['--data', 'x']):
        try:
            S.main(argv)
        except SystemExit as e:
            assert e.code == 2
        assert 'required: --songs' in capsys.readouterr().err
    from sjjrs import songsel
    try:
        songsel.parse(['x'])
    except ValueError as e:
        msg = str(e)
    try:
        S.main(['--songs', 'x'])
    except SystemExit:
        pass
    assert capsys.readouterr().err.strip().endswith('error: ' + msg)


def test_main_defaults_and_forwarding(monkeypatch):
    seen = _stub_run_song(monkeypatch)
    flushes = []
    real_print = print

    def spy(*a, **kw):
        flushes.append(kw.get('flush'))
        real_print(*a, **kw)
    monkeypatch.setattr('builtins.print', spy)
    assert S.main(['--songs', '5']) == 0
    assert seen == [(S.Path('data') / 'mp3', S.default_gen(), 'H', 5, False)]
    assert flushes == [True]
    seen.clear()
    S.main(['--songs', '6', '--lang', 'E'])
    assert seen[0][2] == 'E'
    assert seen[0][4] is False
