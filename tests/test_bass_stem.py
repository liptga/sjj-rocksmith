"""The recording's bass stem (tools/bass_stem.py) on a synthetic bass line; Demucs is replaced by a fake separator."""
import json

import numpy as np
import pytest

import bass_stem as S

BEAT = 0.5
DUR = 6.0
A1 = 55.0                   # midi 33


def bass_line(dur=DUR, beat=BEAT, hz=A1):
    """A plucked A1 on every beat (decaying, nothing on the half beats)."""
    t = np.arange(int(dur * S.SR)) / S.SR
    y = np.zeros_like(t)
    for t0 in np.arange(0.0, dur - 0.01, beat):
        i = int(t0 * S.SR)
        tt = t[i:] - t0
        y[i:] += 0.5 * np.sin(2 * np.pi * hz * tt) * np.exp(-tt / 0.08)
    return y.astype(np.float32)


@pytest.fixture
def song(tmp_path):
    """A download folder with recording 24 (any bytes: only its hash is read) and a fake separator counting calls."""
    (tmp_path / 'sjjm_H_024.mp3').write_bytes(b'recording')
    calls = []

    def separate(mp3):
        calls.append(mp3)
        return bass_line()
    return tmp_path, separate, calls


def beats(dur=DUR):
    return list(np.arange(0.0, dur - 0.01, BEAT))


def test_grid_points_add_the_half_beats():
    assert S.grid_points([1.0, 2.0, 2.5]) == [(1.0, 0, 0), (1.5, 0, 1), (2.0, 1, 0), (2.25, 1, 1),
                                              (2.5, 2, 0), (2.75, 2, 1)]
    assert S.grid_points([3.0]) == [(3.0, 0, 0)]
    assert S.grid_points([]) == []


def test_grid_hash_ignores_sub_millisecond_noise():
    assert S.grid_sha256([1.0, 2.0]) == S.grid_sha256([1.0001, 2.0])
    assert S.grid_sha256([1.0, 2.0]) != S.grid_sha256([1.0, 2.01])


def test_analysis_finds_the_beats_the_bass_plays_and_its_pitch():
    pts = S.analyze_grid(bass_line(), beats())
    on = [p for p in pts if p['half'] == 0]
    off = [p for p in pts if p['half'] == 1]
    assert len(on) == len(beats())
    assert len(off) == len(beats())
    assert min(p['onset'] for p in on[1:]) > 3 * max(p['onset'] for p in off)
    assert all(p['onset'] >= S.PLAYED for p in on[1:])
    assert all(p['onset'] < S.PLAYED for p in off)
    pitched = [p['midi'] for p in on if p['midi'] is not None]
    assert len(pitched) >= len(on) - 1
    assert all(abs(m - 33) < 0.5 for m in pitched)
    assert all(on[k]['level'] > off[k]['level'] for k in range(1, len(on)))


def test_points_outside_the_stem_are_left_out():
    pts = S.analyze_grid(bass_line(dur=2.0), [-1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
    assert [p['t'] for p in pts][0] == 0.0
    assert max(p['t'] for p in pts) < 2.0
    assert pts[0]['beat'] == 2


def test_silence_has_no_pitch_and_no_division_by_zero():
    pts = S.analyze_grid(np.zeros(S.SR * 2, dtype=np.float32), [0.0, 0.5, 1.0])
    assert all(p['midi'] is None and p['onset'] == 0 and p['level'] == 0 for p in pts)


def test_stem_is_separated_once_and_cached(song):
    folder, separate, calls = song
    assert not S.available(folder, 'H', 24)
    assert S.ensure_stem(folder, 'H', 24, separate=separate) == 'written'
    assert S.ensure_stem(folder, 'H', 24, separate=separate) == 'up to date'
    assert len(calls) == 1
    assert S.available(folder, 'H', 24)
    assert S.ensure_stem(folder, 'H', 24, force=True, separate=separate) == 'written'
    assert len(calls) == 2
    doc = json.loads(S.cache_path(folder, 'H', 24).read_text(encoding='utf-8'))
    assert doc['stem'] == 'sjjm_H_024_bass.flac'
    assert doc['points'] is None


def test_a_changed_recording_or_a_lost_stem_makes_it_unavailable(song):
    folder, separate, _ = song
    S.ensure_stem(folder, 'H', 24, separate=separate)
    (folder / 'sjjm_H_024.mp3').write_bytes(b'another recording')
    assert not S.available(folder, 'H', 24)
    assert S.song_beats(folder, 'H', 24, beats()) is None
    S.ensure_stem(folder, 'H', 24, separate=separate)
    S.stem_path(folder, 'H', 24).unlink()
    assert not S.available(folder, 'H', 24)
    S.cache_path(folder, 'H', 24).write_text('{broken', encoding='utf-8')
    assert S.read_cache(folder, 'H', 24) is None


def test_no_recording_or_no_demucs_is_unavailable(song, monkeypatch):
    folder, separate, calls = song
    assert S.ensure_stem(folder, 'H', 25, separate=separate) == 'unavailable'
    monkeypatch.setattr(S, 'demucs_installed', lambda: False)
    assert S.ensure_stem(folder, 'H', 24) == 'unavailable'
    assert not calls


def test_song_beats_are_cached_per_grid(song, monkeypatch):
    folder, separate, _ = song
    S.ensure_stem(folder, 'H', 24, separate=separate)
    first = S.song_beats(folder, 'H', 24, beats())
    assert len(first) == 2 * len(beats())
    monkeypatch.setattr(S, 'analyze_grid', lambda y, times: pytest.fail('the cached grid is analysed again'))
    assert S.song_beats(folder, 'H', 24, beats()) == first
    monkeypatch.setattr(S, 'analyze_grid', lambda y, times: [{'t': t} for t in times])
    assert S.song_beats(folder, 'H', 24, [0.0, 1.0]) == [{'t': 0.0}, {'t': 1.0}]
    assert json.loads(S.cache_path(folder, 'H', 24).read_text(encoding='utf-8'))['grid_sha256'] \
        == S.grid_sha256([0.0, 1.0])


def write_beatmap(gen, n, times):
    path = S.beatmap_path(gen, 'H', n)
    path.parent.mkdir(parents=True)
    path.write_text('beat;bar;time_in_recording;time_in_rocksmith_ogg\n'
                    + ''.join(f'{k + 1};-1;{t:.3f};{t + 6:.3f}\n' for k, t in enumerate(times)), encoding='utf-8')
    return path


def test_read_beatmap(tmp_path):
    assert S.read_beatmap(write_beatmap(tmp_path, 24, [-0.5, 0.25, 1.0])) == [-0.5, 0.25, 1.0]


def test_summary():
    pts = [{'half': 0, 'onset': 0.9, 'midi': 33.0}, {'half': 1, 'onset': 0.1, 'midi': None}]
    assert S.summary(pts) == '2 points, played on beats 100%, on half beats   0%, pitched  50%'
    assert 'half beats    -' in S.summary(pts[:1])


def test_run_song_reports_every_case(song, tmp_path):
    folder, separate, _ = song
    gen = tmp_path / 'gen'
    assert 'no recording' in S.run_song(folder, gen, 'H', 25, separate=separate)
    assert 'no beat map' in S.run_song(folder, gen, 'H', 24, separate=separate)
    write_beatmap(gen, 24, beats())
    line = S.run_song(folder, gen, 'H', 24, separate=separate)
    assert line.startswith(' 24: stem up to date; 24 points, played on beats')


def test_run_song_without_demucs(song, monkeypatch, tmp_path):
    folder, _, _ = song
    monkeypatch.setattr(S, 'demucs_installed', lambda: False)
    assert 'no Demucs' in S.run_song(folder, tmp_path, 'H', 24)


def test_main_runs_the_songs(song, monkeypatch, capsys, tmp_path):
    folder, _, _ = song
    seen = []
    monkeypatch.setattr(S, 'run_song', lambda f, gen, lang, n, force: seen.append((f, gen, n, force)) or f'{n}')
    assert S.main(['--songs', '23-24', '--data', str(tmp_path), '--gen', 'g', '--force']) == 0
    assert seen == [(tmp_path / 'mp3', S.Path('g'), 23, True), (tmp_path / 'mp3', S.Path('g'), 24, True)]
    assert S.main(['--songs', '7']) == 0
    assert seen[-1][1] == S.default_gen()
    assert capsys.readouterr().out.split() == ['23', '24', '7']
    with pytest.raises(SystemExit):
        S.main(['--songs', 'x'])


def test_default_gen_follows_the_version():
    assert S.default_gen().name == 'V' + (S.ROOT / 'VERSION').read_text(encoding='utf-8').strip()


def test_grid_hash_follows_the_analysis_constants(monkeypatch):
    key = S.grid_sha256([1.0, 2.0])
    monkeypatch.setattr(S, 'ONSET_WIN', 0.04)
    assert S.grid_sha256([1.0, 2.0]) != key


def test_demucs_installed_looks_up_demucs(monkeypatch):
    seen = []

    def fake(name):
        seen.append(name)
        return object() if name == 'demucs' else None
    monkeypatch.setattr(S.importlib.util, 'find_spec', fake)
    assert S.demucs_installed() is True
    assert seen == ['demucs']
    monkeypatch.setattr(S.importlib.util, 'find_spec', lambda name: None)
    assert S.demucs_installed() is False


def test_separate_bass_asks_for_the_bass_source(monkeypatch):
    calls = []

    def fake(path, *args, **kwargs):
        calls.append((path, args, kwargs))
        return 'stem'
    monkeypatch.setattr(S.BT, 'separate_drums', fake)
    assert S._separate_bass('a.mp3') == 'stem'
    assert calls == [('a.mp3', (), {'source': 'bass'})]
