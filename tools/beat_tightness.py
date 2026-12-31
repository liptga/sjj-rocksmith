"""How tight / snappy the beat of a recording is: one number from 0 to 100 per audio file, by two independent methods.

Both methods look for a "percussive" part of the recording and describe it with the same four features, measured in
the 2-9 kHz band where a snare drum, a hi-hat or a woodblock lives and sustained strings or a piano pad mostly do not:

* presence    - energy of the percussive part in that band / energy of the whole recording (all frequencies),
* rate        - strong, sharp transients of the percussive part per second of non-silent audio,
* stick       - how far those transients stick out of the percussive flux (median peak / median flux),
* regularity  - the highest autocorrelation of the percussive flux at lags of 0.25-1.5 s (a steady pulse).

The methods differ only in how the percussive part is found:

* hpss   - librosa's harmonic/percussive separation with a strict percussive margin. Fast (a few seconds per song) and
           needs nothing beyond requirements.txt, but every sharp, noisy attack counts: hard piano chords, pizzicato
           and plucked strings may raise it.
* demucs - the `drums` stem of the Demucs source-separation model (default `htdemucs`; CPU about 25 s per minute of
           audio, or a CUDA GPU when torch sees one: demucs_device). It knows what a drum kit sounds like (trained on
           pop/rock multitracks), so it ignores most non-drum attacks; orchestral percussion (timpani) is outside its training data and may be missed.

Each method turns its features into a raw value (the mean of the features, each standardised with the median and the
interquartile range of the songbook's 164 Hungarian recordings - the `CORPUS` constants below) and maps that onto
0-100: 0 is the typical drum-less recording of the songbook, 100 the snappiest ones (the 97th percentile). Values
outside are clipped. A file far from this kind of music still gets a number, but its meaning is "compared with the
songbook". `score` is the higher of the two methods' values (each method misses some clearly rhythmic songs - by
ear, songs 8 and 10 are both strongly rhythmic, hpss rates only 8 and demucs only 10 high), or the one that ran.

    python tools/beat_tightness.py data/mp3/sjjm_H_070.mp3            # hpss only, prints a table
    python tools/beat_tightness.py data/mp3 --json out.json --jobs 6  # every mp3 of a folder
    .venv_demucs/Scripts/python tools/beat_tightness.py data/mp3 --method both --json out.json --resume

Demucs (PyTorch) is not in requirements.txt; it lives in its own venv (Python 3.11, gitignored):

    py -3.11 -m venv .venv_demucs
    .venv_demucs/Scripts/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
    .venv_demucs/Scripts/python -m pip install demucs librosa soundfile

`--cache DIR` keeps the separated drum stems (FLAC, named after the file, the first 8 hex digits of its SHA-256
and DEMUCS_SHIFTS),
so a rerun with other constants does not separate again. `--resume` skips files already in the `--json` output,
which is rewritten after every file (a long run can be interrupted).

One Demucs run gives every source (`separate_sources`), so `--songs ... --bass-stem` (what the `beat` step passes) also
writes the recording's bass stem in tools/bass_stem.py's cache format (`make_song`): a song needing both is separated
once, a song with an up-to-date beat file but no stem gets a bass-only run.

The tap apps correct the taps of a song with its score (tools/sjjrs/calibration.py `tap_offset_ms`); they read it from
the committed table `calibration/song_beat_scores.json` (`SONG_SCORES`, packaged into both apps), which
`write_song_scores` builds from the result files (rescored with the current constants, no audio needed). The `beat`
step of tools/make_all.py keeps it up to date; by hand:

    python tools/beat_tightness.py --song-scores                      # from data/mp3/sjjm_H_NNN_beat.json
"""
import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import config, progress, songsel  # noqa: E402

SR = 22050                 # analysis sample rate
NFFT, HOP = 1024, 256      # 46 ms window, 11.6 ms hop
BAND = (2000.0, 9000.0)    # Hz
STRONG = 4.0               # a transient is strong when its flux is this many times the median flux
MIN_FLUX = 1.0             # floor of that median: a (nearly) silent stem between hits must not make every hit strong
MAX_LAG_S, MIN_LAG_S = 1.5, 0.25
METHODS = ('hpss', 'demucs')
FEATURES = ('presence', 'rate', 'stick', 'regularity')
DEMUCS_MODEL = 'htdemucs'
# Demucs's random time shifts (apply_model's `shifts`, default 1): with one random shift two runs on the same recording
# differ (about 16 % relative RMS of the bass stem); 0 makes every run, CPU or GPU, give the same stems. A beat file or a
# bass stem made with other settings (no `demucs_shifts` key = 1) counts as outdated (separation_current).
DEMUCS_SHIFTS = 0
# the setup lines of the Demucs venv (the module docstring has the same; make_all.py's beat step prints them)
VENV_SETUP = ('py -3.11 -m venv .venv_demucs',
              '.venv_demucs/Scripts/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu',
              '.venv_demucs/Scripts/python -m pip install demucs librosa soundfile')
# The same with the CUDA build of PyTorch (an NVIDIA card; the cu126 index still supports Pascal cards, GTX 10xx);
# demucs_device picks the GPU by itself.
VENV_SETUP_CUDA = (VENV_SETUP[0],
                   VENV_SETUP[1].replace('/whl/cpu', '/whl/cu126'),
                   VENV_SETUP[2])

# (median, interquartile range) of every transformed feature over the songbook's 164 Hungarian recordings, and the
# raw values mapped to 0 and 100; recomputed with --fit (see fit_corpus).
CORPUS = {
    'hpss': {'presence': (-3.8861, 0.4771), 'rate': (0.4801, 0.8106), 'stick': (1.8177, 0.2566),
             'regularity': (0.4834, 0.2238), 'lo': 0.0309, 'hi': 2.4419},
    'demucs': {'presence': (-3.1249, 1.1163), 'rate': (0.7249, 0.8522), 'stick': (2.9922, 1.0272),
               'regularity': (0.775, 0.3456), 'lo': 0.0757, 'hi': 0.5955},
}


def spectrum(y):
    """Magnitude STFT (bins x frames) of a mono signal at SR."""
    import librosa
    return np.abs(librosa.stft(np.asarray(y, dtype=np.float32), n_fft=NFFT, hop_length=HOP))


def band_rows():
    """Boolean mask of the STFT bins inside BAND."""
    f = np.fft.rfftfreq(NFFT, 1.0 / SR)
    return (f >= BAND[0]) & (f <= BAND[1])


def peaks(x):
    """Local maxima of x: the frames that are the maximum of x[i-3 .. i+3] and above the mean of x[i-10 .. i+10]."""
    n = len(x)
    out = []
    for i in range(n):
        lo, hi = max(0, i - 3), min(n, i + 4)
        if x[i] > 0 and x[i] == x[lo:hi].max() and x[i] >= x[max(0, i - 10):min(n, i + 11)].mean():
            if not out or i - out[-1] > 2:
                out.append(i)
    return np.array(out, dtype=int)


def features(perc, spec):
    """The four features (raw, untransformed) of the percussive magnitude spectrogram `perc` against the whole
    recording's `spec` (same shape)."""
    rows = band_rows()
    perc_band = perc[rows]
    e_full = float((spec ** 2).sum())
    presence = float((perc_band ** 2).sum()) / e_full if e_full > 0 else 0.0
    ref = float(np.percentile(spec, 99)) if spec.size else 0.0        # the loudness of the whole recording
    lp = np.log1p(perc_band / ref * 100) if ref > 0 else np.zeros_like(perc_band)
    flux = np.concatenate([[0.0], np.maximum(0.0, np.diff(lp, axis=1)).sum(axis=0)])
    loud = np.sqrt((spec ** 2).mean(axis=0))
    nz = loud[loud > 0]
    active = loud > 0.1 * np.median(nz) if nz.size else np.zeros(len(loud), bool)
    act_s = active.sum() * HOP / SR
    if act_s <= 0:
        return {'presence': presence, 'rate': 0.0, 'stick': 0.0, 'regularity': 0.0}
    fa = flux[active]
    med = max(float(np.median(fa)), MIN_FLUX)
    pk = peaks(flux)
    strong = pk[flux[pk] > STRONG * med] if len(pk) else pk
    x = fa - fa.mean()
    ac = np.correlate(x, x, 'full')[len(x) - 1:]
    l0, l1 = int(MIN_LAG_S * SR / HOP), int(MAX_LAG_S * SR / HOP)
    regularity = float(ac[l0:l1].max() / ac[0]) if len(ac) > l1 and ac[0] > 0 else 0.0
    return {'presence': presence,
            'rate': len(strong) / act_s,
            'stick': float(np.median(flux[strong]) / med) if len(strong) else 0.0,
            'regularity': regularity}


def transformed(f):
    """The features on the scale the constants are given in (log of the skewed ones)."""
    return {'presence': float(np.log10(max(f["presence"], 1e-8))), 'rate': float(np.log1p(f['rate'])),
            'stick': float(np.log1p(f['stick'])), 'regularity': float(f['regularity'])}


def raw_value(f, method, corpus=CORPUS):
    """Mean of the standardised transformed features."""
    t = transformed(f)
    c = corpus[method]
    return float(np.mean([(t[k] - c[k][0]) / c[k][1] for k in FEATURES]))


def scaled(raw, method, corpus=CORPUS):
    """0-100 between the method's lo and hi raw values."""
    c = corpus[method]
    return float(np.clip(100.0 * (raw - c['lo']) / (c['hi'] - c['lo']), 0.0, 100.0))


def evaluate(f, method, corpus=CORPUS):
    raw = raw_value(f, method, corpus)
    return {**{k: round(v, 5) for k, v in f.items()}, 'raw': round(raw, 4), 'score': round(scaled(raw, method, corpus), 1)}


def load_mono(path):
    import librosa
    y, _ = librosa.load(str(path), sr=SR, mono=True)
    return y


def hpss(y):
    """hpss features of a mono signal at SR."""
    import librosa
    S = spectrum(y)
    _H, P = librosa.decompose.hpss(S, margin=(1.0, 3.0))
    return features(P, S)


def file_hash(path):
    return mp3_sha256(path)[:8]


def separate_sources(path, sources=('drums', 'bass'), model=DEMUCS_MODEL):  # pragma: no cover - needs the Demucs venv
    """One Demucs run (minutes of CPU) of `path`: {source: mono stem at SR} for every name of `sources` ('drums',
    'bass', ... of the model's sources)."""
    try:
        import torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model
    except ImportError as e:
        raise SystemExit(f'demucs is not installed in this Python ({e}); see the module docstring for .venv_demucs')
    import librosa
    m = _MODELS.get(model)
    if m is None:
        m = _MODELS[model] = get_model(model)
        m.eval()
    y, _ = librosa.load(str(path), sr=m.samplerate, mono=False)
    y = np.atleast_2d(y)
    if y.shape[0] == 1:
        y = np.repeat(y, 2, axis=0)
    wav = torch.tensor(y)
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        out = apply_model(m, ((wav - mean) / std)[None], device=demucs_device(torch), shifts=DEMUCS_SHIFTS,
                          progress=False)[0]
    return {name: librosa.resample((out[m.sources.index(name)] * std + mean).mean(0).numpy(),
                                   orig_sr=m.samplerate, target_sr=SR) for name in sources}


def separation_current(doc):
    """Whether a stored beat file or bass-stem cache document was made with the current Demucs settings (model and
    shifts; a document without `demucs_shifts` predates DEMUCS_SHIFTS and was made with Demucs's default, 1)."""
    return doc.get('demucs_model') == DEMUCS_MODEL and doc.get('demucs_shifts', 1) == DEMUCS_SHIFTS


def demucs_device(torch):
    """'cuda' when this Python's PyTorch sees a CUDA GPU (a venv with a CUDA build of torch: the
    https://download.pytorch.org/whl/cu126 index still supports Pascal cards such as the GTX 10xx), else
    'cpu'. Same stems either way (measured: GTX 1050 Ti vs CPU, shifts=0, 3e-6 relative RMS); the GPU was about 5 times
    faster (11 s vs 60 s for a 130 s recording)."""
    return 'cuda' if torch.cuda.is_available() else 'cpu'


def separate_drums(path, model=DEMUCS_MODEL, source='drums'):  # pragma: no cover - needs the Demucs venv
    """The Demucs stem `source` of `path`, mono at SR (one source of separate_sources)."""
    return separate_sources(path, (source,), model)[source]


_MODELS = {}


def drums_stem(path, cache=None, separate=None):
    """The drums stem of `path`, from the cache folder when it is there; `separate` defaults to separate_drums
    (looked up at call time, so a test can replace the module attribute)."""
    import soundfile as sf
    if cache is not None:
        cached = Path(cache) / f'{Path(path).stem}.{file_hash(path)}.s{DEMUCS_SHIFTS}.drums.flac'
        if cached.exists():
            y, _ = sf.read(str(cached), dtype='float32')
            return y
    y = np.asarray((separate or separate_drums)(path), dtype=np.float32)
    if cache is not None:
        cached.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(cached), np.clip(y, -1, 1), SR, subtype='PCM_24')
        y, _ = sf.read(str(cached), dtype='float32')       # the same samples as a later cache hit
    return y


def final_score(r):
    """The higher score of the methods present in the result `r`."""
    return max(r[m]['score'] for m in METHODS if m in r)


def analyze(path, methods=('hpss',), cache=None, separate=None):
    """{'file', <method>: evaluate(...), 'score'} of one audio file."""
    y = load_mono(path)
    out = {'file': str(path)}
    if 'hpss' in methods:
        out['hpss'] = evaluate(hpss(y), 'hpss')
    if 'demucs' in methods:
        d = drums_stem(path, cache, separate)
        n = min(len(d), len(y))
        out['demucs'] = evaluate(features(spectrum(d[:n]), spectrum(y[:n])), 'demucs')
    out['score'] = final_score(out)
    return out


def rescore(results, corpus=CORPUS):
    """Recomputes raw and score of stored results (e.g. after new constants) without touching the audio."""
    for r in results:
        for m in METHODS:
            if m in r:
                r[m] = evaluate({k: r[m][k] for k in FEATURES}, m, corpus)
        r['score'] = final_score(r)
    return results


def fit_corpus(results, hi_pct=97.0):
    """CORPUS constants from the features of `results`: median / IQR per transformed feature, lo = the median raw value
    (most songs of the songbook have no drum, so this is a typical drum-less one), hi = the hi_pct percentile of the
    raw values."""
    corpus = {}
    for m in METHODS:
        rows = [r[m] for r in results if m in r]
        if not rows:
            continue
        t = [transformed(f) for f in rows]
        c = {}
        for k in FEATURES:
            v = np.array([x[k] for x in t])
            q1, med, q3 = np.percentile(v, [25, 50, 75])
            c[k] = (round(float(med), 4), round(float(q3 - q1), 4) or 1.0)
        raws = np.array([raw_value(f, m, {m: c}) for f in rows])
        lo = float(np.median(raws))
        hi = float(np.percentile(raws, hi_pct))
        c['lo'], c['hi'] = round(lo, 4), round(hi if hi > lo else lo + 1.0, 4)
        corpus[m] = c
    return corpus


def parse_songs(args):
    """'1-10', '24' ... -> song numbers (sjj_rs.parse_songs is not imported: the Demucs venv lacks its deps)."""
    return songsel.parse(args)


def beat_path(folder, lang, n):
    """The song's result file, next to its recording and tap file (committed to git)."""
    return Path(folder) / f'sjjm_{lang}_{n:03d}_beat.json'


SONG_SCORES = Path(__file__).resolve().parent.parent / 'calibration' / 'song_beat_scores.json'


def song_scores(folder, lang):
    """{song number: score (1 decimal)} of every result file of `folder`."""
    out = {}
    for path in sorted(Path(folder).glob(f'sjjm_{lang}_*_beat.json')):
        r = read_beat(path)
        if r is not None:
            out[int(path.name.split('_')[2])] = round(r['score'], 1)
    return out


def write_song_scores(folder, lang, out=None):
    """Rewrites the table of the tap apps (default `SONG_SCORES`) from the result files of `folder`; returns
    whether it changed."""
    doc = {'about': 'Beat tightness score (0-100) of every song recording, for the tap calibration of both tap apps '
                    '(tools/sjjrs/calibration.py tap_offset_ms); written by tools/beat_tightness.py --song-scores '
                    'from data/mp3/sjjm_<lang>_NNN_beat.json (do not edit by hand).',
           'language': lang, 'scores': {str(n): v for n, v in song_scores(folder, lang).items()}}
    text = json.dumps(doc, indent=1) + '\n'
    out = Path(out or SONG_SCORES)
    if out.exists() and out.read_text(encoding='utf-8') == text:
        return False
    out.write_text(text, encoding='utf-8')
    return True


def load_song_scores(path=None):
    """{song number: score} of the table (default `SONG_SCORES`); empty when it is missing or unreadable."""
    try:
        doc = json.loads(Path(path or SONG_SCORES).read_text(encoding='utf-8'))
        return {int(n): float(v) for n, v in doc['scores'].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def mp3_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_beat(path, mp3=None, corpus=CORPUS):
    """The stored result rescored with the current constants; None when it is missing, unreadable, lacks a method, or
    (with `mp3`) was made on another version of the recording or with other Demucs settings (separation_current)."""
    try:
        r = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if any(m not in r for m in METHODS) or (mp3 is not None and (r.get('mp3_sha256') != mp3_sha256(mp3)
                                                            or not separation_current(r))):
        return None
    return rescore([r], corpus)[0]


def analyze_song(folder, lang, n, cache=None, force=False, separate=None):
    """Writes the song's result file unless an up-to-date one exists; returns (result, 'written' | 'up to date')."""
    mp3 = Path(folder) / f'sjjm_{lang}_{n:03d}.mp3'
    out = beat_path(folder, lang, n)
    if not force:
        old = read_beat(out, mp3)
        if old is not None:
            return old, 'up to date'
    r = analyze(mp3, METHODS, cache, separate)
    r = {'file': mp3.name, 'mp3_sha256': mp3_sha256(mp3), 'demucs_model': DEMUCS_MODEL,
         'demucs_shifts': DEMUCS_SHIFTS, **{k: v for k, v in r.items() if k != 'file'}}
    out.write_text(json.dumps(r, indent=1) + '\n', encoding='utf-8')
    return r, 'written'


def make_song(folder, lang, n, cache=None, force=False, bass=False, separate=None, separate_many=None):
    """analyze_song plus, when `bass`, the song's bass stem (tools/bass_stem.py's cache pair). One Demucs run gives
    every source: a song that needs both the beat file and the stem is separated once; a song with an up-to-date
    beat file but no (or an outdated) stem gets a bass-only run. `separate_many(path, sources)` -> {source: stem}
    defaults to separate_sources (a test replaces it). Returns (result, beat state, stem state) with the states
    'written' / 'up to date' (stem state None without `bass`)."""
    folder = Path(folder)
    mp3 = folder / f'sjjm_{lang}_{n:03d}.mp3'
    many = separate_many or separate_sources
    need_beat = force or read_beat(beat_path(folder, lang, n), mp3) is None
    stem_state = None
    got = {}
    if bass:
        import bass_stem
        if force or bass_stem.read_cache(folder, lang, n) is None:
            got = many(mp3, ('drums', 'bass') if need_beat else ('bass',))
            bass_stem.write_stem(folder, lang, n, got['bass'])
            stem_state = 'written'
        else:
            stem_state = 'up to date'
    if 'drums' in got:
        separate = lambda path: got['drums']          # noqa: E731 - the drums of the run that made the bass
    r, state = analyze_song(folder, lang, n, cache, force, separate)
    return r, state, stem_state


def audio_files(paths):
    out = []
    for p in map(Path, paths):
        out.extend(sorted(p.glob('*.mp3')) if p.is_dir() else [p])
    return out


def table(results):
    lines = [f'{"file":<28} {"hpss":>6} {"demucs":>7} {"score":>6}']
    for r in results:
        h = f'{r["hpss"]["score"]:6.1f}' if 'hpss' in r else f'{"-":>6}'
        d = f'{r["demucs"]["score"]:7.1f}' if 'demucs' in r else f'{"-":>7}'
        lines.append(f'{Path(r["file"]).name:<28} {h} {d} {r["score"]:6.1f}')
    return '\n'.join(lines)


def _hpss_only(path):
    return analyze(path, ('hpss',))


def _make_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*', help='audio files or folders (every *.mp3 in them)')
    ap.add_argument('--songs', nargs='+', metavar='N',
                    help='song numbers / ranges: both methods, result files sjjm_<lang>_NNN_beat.json next to the '
                         'recordings (skipped when up to date)')
    ap.add_argument('--data', default='data', help='with --songs: the download folder (recordings in <data>/mp3)')
    ap.add_argument('--lang', default='H', help='with --songs: language of the recordings')
    ap.add_argument('--force', action='store_true', help='with --songs: analyze again even when up to date')
    ap.add_argument('--bass-stem', action='store_true',
                    help='with --songs: also write the bass stem (tools/bass_stem.py) from the same Demucs run; a '
                         'song with an up-to-date beat file but no stem gets a bass-only run')
    ap.add_argument('--method', choices=('hpss', 'demucs', 'both'), default='hpss')
    ap.add_argument('--json', help='write / extend the results here')
    ap.add_argument('--resume', action='store_true', help='skip files already in --json')
    ap.add_argument('--cache', help='folder for the separated drum stems')
    ap.add_argument('--jobs', type=int, default=config.default_jobs(), help='parallel processes (hpss only)')
    ap.add_argument('--song-scores', nargs='?', const='', metavar='FILE',
                    help='rewrite the score table of the tap apps (default: calibration/song_beat_scores.json) from '
                         'the result files of <data>/mp3')
    ap.add_argument('--fit', action='store_true',
                    help='print CORPUS constants fitted to the --json results (no audio is read) and rescore them')
    return ap


def _run_songs(a):
    folder = Path(a.data) / 'mp3'
    songs = list(parse_songs(a.songs))
    for i, n in enumerate(songs, 1):
        r, state, stem = make_song(folder, a.lang, n, a.cache, a.force, a.bass_stem)
        extra = f'; bass stem {stem}' if stem else ''
        print(f'{n:3d}: hpss {r["hpss"]["score"]:5.1f}  demucs {r["demucs"]["score"]:5.1f}  ({state}{extra})',
              flush=True)
        progress.report(i / len(songs), f'recording {n} ({i}/{len(songs)})')
    return 0


def _run_fit(out, old):
    corpus = fit_corpus(old)
    print(json.dumps(corpus, indent=1))
    out.write_text(json.dumps(rescore(old, {**CORPUS, **corpus}), indent=1), encoding='utf-8')
    return 0


def _analyze_files(a, files, results, out):
    methods = METHODS if a.method == 'both' else (a.method,)
    if methods == ('hpss',) and a.jobs > 1:
        with ProcessPoolExecutor(a.jobs) as ex:
            results.extend(ex.map(_hpss_only, files))
        return
    for f in files:
        results.append(analyze(f, methods, a.cache))
        print(table(results[-1:]).splitlines()[1], flush=True)
        if out:
            out.write_text(json.dumps(results, indent=1), encoding='utf-8')


def main(argv=None):
    ap = _make_parser()
    a = ap.parse_args(argv)
    if a.song_scores is not None:
        changed = write_song_scores(Path(a.data) / 'mp3', a.lang, a.song_scores or None)
        print(f'{a.song_scores or SONG_SCORES}: {"written" if changed else "up to date"}')
        return 0
    if a.songs:
        try:
            parse_songs(a.songs)
        except ValueError as e:
            ap.error(str(e))
        return _run_songs(a)
    if not a.paths and not (a.fit and a.json):
        ap.error('give audio files / folders, --songs, or --fit with --json')
    return _run_files(a)


def _run_files(a):
    """The --fit and the plain audio-file modes of main()."""
    out = Path(a.json) if a.json else None
    old = json.loads(out.read_text(encoding='utf-8')) if out and out.exists() and (a.resume or a.fit) else []
    if a.fit:
        return _run_fit(out, old)
    done = {r['file'] for r in old}
    files = [f for f in audio_files(a.paths) if str(f) not in done]
    results = list(old)
    _analyze_files(a, files, results, out)
    if out:
        out.write_text(json.dumps(results, indent=1), encoding='utf-8')
    print(table(results))
    return 0


if __name__ == '__main__':
    sys.exit(main())
