"""The recording's own bass: the Demucs bass stem and what it plays on every beat and half beat of the tapped grid.

Source of the `bass_stem` variant. Two cached files per recording, next to
it in data/mp3/ (gitignored: derived from the recording, never committed or distributed):

* `sjjm_<lang>_NNN_bass.flac` - the `bass` stem of Demucs (`beat_tightness.DEMUCS_MODEL`, the same model and venv as
  the `beat` step's drums stem), mono at `beat_tightness.SR`. Separating needs the Demucs venv (see
  tools/beat_tightness.py); without it a missing stem is simply reported, and the variant is unavailable.
* `sjjm_<lang>_NNN_bass.json` - the recording's SHA-256 the stem was made from (a changed recording makes both stale)
  and the per-point values of the last beat grid it was asked for (`grid_sha256`: the grid and the analysis
  constants, so a change of either recomputes them from the stem), one entry per beat and half beat:
  `t` (s, recording time), `beat` (index into the grid), `half` (0 = on the beat, 1 = the half beat after it),
  `onset` (how far the stem's onset strength at the point sticks out of the envelope's median from the previous to
  the next point, / the song's 95th percentile of that, so ~0-1: the raw peak alone hardly tells a played point from
  the noise of a separated stem), `level` (the stem's RMS
  in the slot up to the next point, / its 95th percentile: does the bass sound at all), `midi` (pYIN pitch, median of
  the voiced frames of the slot, None below `MIN_VOICED`) and `voiced` (share of voiced frames). Pitch tracking of a
  separated low bass makes octave errors; the user of these values snaps them to chord tones.

`song_beats(folder, lang, n, times)` is the entry point of the arrangement builder: the points of its own beat grid,
from the cache when the grid is unchanged, computed from the stem otherwise; None when there is no up-to-date stem.
The command line separates (when needed) and analyses a list of songs on the grid of the generated beat map
(`<gen>/rs/<lang>/NNN/NNN_beatmap.csv` of tools/sjj_rs.py, the tapped grid in recording time):

    .venv_demucs/Scripts/python tools/bass_stem.py --songs 17 24 136 155 160
    python tools/bass_stem.py --songs 24              # analysis only: uses the stems already there
"""
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import beat_tightness as BT  # noqa: E402
from sjjrs import songsel  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SR = BT.SR                  # the stem's sample rate (onset strength and level)
HOP = 256                   # frames of the onset envelope, RMS and pitch (~12 ms at SR, ~23 ms at PITCH_SR)
PITCH_SR = SR // 2          # pYIN runs on the stem downsampled: a bass needs nothing above 5 kHz, and it is 4x faster
FMIN, FMAX = 36.0, 400.0    # Hz: just below a drop-D low D (36.7 Hz; lower = sub-octave errors) to above fret 20 of G
ONSET_WIN = 0.05            # s: the onset strength of a point is the envelope's maximum within this distance ...
ONSET_SHARE = 1 / 3         # ... but at most this share of the slot (dense grids must not see the next point)
MIN_VOICED = 0.3            # a slot with fewer voiced pitch frames has no pitch
ANALYSIS = 2                # bump when analyze_grid changes beyond its constants (makes the cached points stale)
PLAYED = 0.3                # relative onset strength from which the command line's summary counts a point as played


def stem_path(folder, lang, n):
    return Path(folder) / f'sjjm_{lang}_{n:03d}_bass.flac'


def cache_path(folder, lang, n):
    return Path(folder) / f'sjjm_{lang}_{n:03d}_bass.json'


def mp3_path(folder, lang, n):
    return Path(folder) / f'sjjm_{lang}_{n:03d}.mp3'


def read_cache(folder, lang, n):
    """The cache document when it belongs to the current recording and Demucs settings (BT.separation_current) and its
    stem exists; else None."""
    try:
        doc = json.loads(cache_path(folder, lang, n).read_text(encoding='utf-8'))
        fresh = doc['mp3_sha256'] == BT.mp3_sha256(mp3_path(folder, lang, n)) and BT.separation_current(doc)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return doc if fresh and stem_path(folder, lang, n).exists() else None


def available(folder, lang, n):
    """Whether the song has an up-to-date bass stem (the `bass_stem` variant's availability rule)."""
    return read_cache(folder, lang, n) is not None


def demucs_installed():
    return importlib.util.find_spec('demucs') is not None


def ensure_stem(folder, lang, n, force=False, separate=None):
    """Separates the song's bass stem unless an up-to-date one exists; returns 'written', 'up to date' or
    'unavailable' (no recording, or no Demucs in this Python). `separate(mp3)` -> mono stem at SR defaults to
    Demucs (a test replaces it)."""
    mp3 = mp3_path(folder, lang, n)
    if not force and read_cache(folder, lang, n) is not None:
        return 'up to date'
    if not mp3.exists() or (separate is None and not demucs_installed()):
        return 'unavailable'
    write_stem(folder, lang, n, (separate or _separate_bass)(mp3))
    return 'written'


def write_stem(folder, lang, n, y):
    """Writes the stem `y` (mono at SR) and its cache json in the cache format; the per-point values start empty.
    Also used by the `beat` step (beat_tightness.make_song), which gets the bass from its own Demucs run."""
    import soundfile as sf
    mp3 = mp3_path(folder, lang, n)
    y = np.asarray(y, dtype=np.float32)
    sf.write(str(stem_path(folder, lang, n)), np.clip(y, -1, 1), SR, subtype='PCM_24')
    _write_cache(folder, lang, n, {'file': mp3.name, 'mp3_sha256': BT.mp3_sha256(mp3),
                                   'demucs_model': BT.DEMUCS_MODEL, 'demucs_shifts': BT.DEMUCS_SHIFTS, 'stem': stem_path(folder, lang, n).name,
                                   'grid_sha256': None, 'points': None})


def _separate_bass(mp3):
    return BT.separate_drums(mp3, source='bass')


def _write_cache(folder, lang, n, doc):
    cache_path(folder, lang, n).write_text(json.dumps(doc, indent=1) + '\n', encoding='utf-8')


def grid_points(times):
    """[(t, beat index, half)]: every beat of the sorted beat times and the half beat after it (the last beat's half
    beat uses the previous beat length)."""
    out = []
    for k, t in enumerate(times):
        if k + 1 < len(times):
            step = times[k + 1] - t
        elif k:
            step = t - times[k - 1]
        else:
            step = 0.0
        out.append((t, k, 0))
        if step > 0:
            out.append((t + step / 2, k, 1))
    return out


def grid_sha256(times):
    """The cache key of the points: the beat times (ms) and the constants of the analysis."""
    consts = [ANALYSIS, SR, HOP, PITCH_SR, FMIN, FMAX, ONSET_WIN, ONSET_SHARE, MIN_VOICED]
    return hashlib.sha256(json.dumps([consts, [round(t, 3) for t in times]]).encode()).hexdigest()


def _relative(x):
    """`x` / its 95th percentile (1 for an all-zero curve)."""
    ref = float(np.percentile(x, 95)) if len(x) else 0.0
    return x / ref if ref > 0 else x


def curves(y):
    """(onset envelope, relative RMS, f0 Hz with NaN = unvoiced, voiced flags), all at HOP frames (the pitch at HOP
    frames of PITCH_SR, i.e. twice as long)."""
    import librosa
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    rms = _relative(librosa.feature.rms(y=y, hop_length=HOP)[0])
    low = librosa.resample(y, orig_sr=SR, target_sr=PITCH_SR)
    f0, voiced, _ = librosa.pyin(low, fmin=FMIN, fmax=FMAX, sr=PITCH_SR, frame_length=2048, hop_length=HOP)
    return env, rms, f0, voiced


def _span(t0, t1, rate, size):
    """Frame index range [a, b) of the times t0..t1 at `rate` frames per second, inside 0..size, never empty."""
    a = min(max(0, int(round(t0 * rate))), size - 1)
    return a, min(size, max(a + 1, int(round(t1 * rate))))


def analyze_grid(y, times):
    """The points (see the module docstring) of the beat times `times` (s) on the mono stem `y` at SR; points outside
    the stem are left out."""
    env, rms, f0, voiced = curves(y)
    dur = len(y) / SR
    pts = grid_points(sorted(times))
    out, onsets = [], []
    for i, (t, k, half) in enumerate(pts):
        if not 0 <= t < dur:
            continue
        end = pts[i + 1][0] if i + 1 < len(pts) else min(dur, t + 0.5)
        start = pts[i - 1][0] if i else max(0.0, t - 0.5)
        win = min(ONSET_WIN, (end - t) * ONSET_SHARE)
        a, b = _span(t - win, t + win, SR / HOP, len(env))
        c, d = _span(start, end, SR / HOP, len(env))
        onsets.append(max(0.0, float(env[a:b].max() - np.median(env[c:d]))))
        r0, r1 = _span(t, end, SR / HOP, len(rms))
        p0, p1 = _span(t, end, PITCH_SR / HOP, len(f0))
        share = float(np.mean(voiced[p0:p1]))
        hz = f0[p0:p1][voiced[p0:p1] & ~np.isnan(f0[p0:p1])]
        midi = round(float(np.median(69 + 12 * np.log2(hz / 440.0))), 2) if share >= MIN_VOICED and len(hz) else None
        out.append({'t': round(t, 3), 'beat': k, 'half': half,
                    'level': round(float(rms[r0:r1].mean()), 3), 'midi': midi, 'voiced': round(share, 2)})
    for p, v in zip(out, _relative(np.array(onsets))):
        p['onset'] = round(float(v), 3)
    return out


def song_beats(folder, lang, n, times):
    """The points of the beat grid `times` (s, recording time) on the song's bass stem: cached when the grid is the one
    of the cache, computed (and cached) otherwise; None when the song has no up-to-date stem."""
    import soundfile as sf
    doc = read_cache(folder, lang, n)
    if doc is None:
        return None
    key = grid_sha256(times)
    if doc.get('grid_sha256') != key or doc.get('points') is None:
        y, _ = sf.read(str(stem_path(folder, lang, n)), dtype='float32')
        doc.update(grid_sha256=key, points=analyze_grid(y, times))
        _write_cache(folder, lang, n, doc)
    return doc['points']


def read_beatmap(path):
    """The beat times in the recording of a beat map of tools/sjj_rs.py (`beat;bar;time_in_recording;...`)."""
    lines = Path(path).read_text(encoding='utf-8').splitlines()[1:]
    return [float(line.split(';')[2]) for line in lines if line.strip()]


def beatmap_path(gen, lang, n):
    return Path(gen) / 'rs' / lang / f'{n:03d}' / f'{n:03d}_beatmap.csv'


def default_gen():
    """data/V<version>, the generated folder of the current program version (sjjrs.config is not imported: the
    Demucs venv lacks its dependencies)."""
    return ROOT / 'data' / f'V{(ROOT / "VERSION").read_text(encoding="utf-8").strip()}'


def summary(points):
    """One line about the points of a song: how many, played (onset >= PLAYED) on beats / half beats, pitched."""
    on = [p for p in points if p['half'] == 0]
    off = [p for p in points if p['half'] == 1]

    def share(ps, ok):
        return f'{sum(map(ok, ps)) / len(ps):4.0%}' if ps else '   -'
    return (f'{len(points)} points, played on beats {share(on, lambda p: p["onset"] >= PLAYED)}, on half beats '
            f'{share(off, lambda p: p["onset"] >= PLAYED)}, pitched {share(points, lambda p: p["midi"] is not None)}')


def run_song(folder, gen, lang, n, force=False, separate=None):
    """Separates and analyses one song; returns its report line."""
    state = ensure_stem(folder, lang, n, force, separate)
    if state == 'unavailable':
        why = 'no recording' if not mp3_path(folder, lang, n).exists() else 'no stem and no Demucs in this Python'
        return f'{n:3d}: unavailable ({why})'
    bm = beatmap_path(gen, lang, n)
    if not bm.exists():
        return f'{n:3d}: stem {state}; no beat map {bm} (run tools/sjj_rs.py {n} first)'
    return f'{n:3d}: stem {state}; {summary(song_beats(folder, lang, n, read_beatmap(bm)))}'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--songs', nargs='+', metavar='N', required=True, help='song numbers / ranges')
    ap.add_argument('--data', default='data', help='the download folder (recordings in <data>/mp3)')
    ap.add_argument('--gen', help='the generated folder holding rs/<lang>/NNN/NNN_beatmap.csv (default data/V<version>)')
    ap.add_argument('--lang', default='H', help='language of the recordings')
    ap.add_argument('--force', action='store_true', help='separate again even when the stem is up to date')
    a = ap.parse_args(argv)
    try:
        songs = songsel.parse(a.songs)
    except ValueError as e:
        ap.error(str(e))
    gen = Path(a.gen) if a.gen else default_gen()
    for n in songs:
        print(run_song(Path(a.data) / 'mp3', gen, a.lang, n, a.force), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
