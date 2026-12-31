"""The tap calibration computation: how late (or early) the user taps, measured on the calibration pieces.

The tap apps play the pieces of `calibration/` (`tools/make_calibration.py`), whose reference onsets are exactly
known, and record the user's taps (raw, no correction). This module turns them into the delay `L` that the apps
later subtract at tap time. Pure functions, no UI and no files; the Android
app has a line-by-line twin (`android/app/src/main/java/hu/sjj/tapmarker/Calibration.java`) with identical rules,
and both test suites check the shared vectors of `calibration/test_vectors.json` (written by
`tools/make_calibration.py --vectors`).

Matching (`match`): the taps of a piece are paired with its reference onsets after a robust global alignment.
The first estimate of the shift is the median of the nearest-reference deviations within `SEARCH_S`; then the taps
are paired greedily by `|tap - ref - shift|` (smallest first, ties by tap then reference index; every tap and every
reference onset at most once, only pairs within `KEEP_S` of the shift), the shift becomes the median of the paired
deviations, and this is done `ITERATIONS` times; the pairs of the last round are the result. A tap without a
partner (a stray tap, a drum hit tapped by mistake) is simply left out; so is a reference note that was not tapped.

Per piece (`piece_result`): coverage = paired / reference onsets, the median, the median absolute deviation (raw,
not scaled to sigma), the mean and the sample SD of the deviations (ms; positive = the user taps late). A piece is
valid with coverage >= `MIN_COVERAGE` and MAD <= `MAX_MAD_MS`.

Overall (`overall`): `L` = the median of all paired deviations of the valid pieces; its standard error by a
stratified bootstrap (resampling the deviations within each piece, `BOOT` rounds, the shared `SplitMix64`
generator with the fixed `SEED`, so Python and Java draw the same numbers). `ok` = every piece valid and SE <=
`MAX_SE_MS`; otherwise the app asks for the failing pieces again. The per-piece offsets are kept with each piece's
beat tightness score: when the softest and the snappiest valid piece differ clearly (by more than `FIT_MIN_MS`
AND by more than `FIT_SE_K` standard errors of the difference - the plan's "about 2 SE, or > 15 ms" read as both,
so that neither a tiny-but-certain nor a large-but-noisy difference counts), the least-squares line
`offset_ms = a + b * beat_score` through the valid pieces is stored as `fit`.

At tap time (`tap_offset_ms`) the apps subtract the song's own offset: the line at the song's beat
tightness score (`calibration/song_beat_scores.json`, written by `tools/beat_tightness.py --song-scores`) when the
entry has a fit that follows its pieces (`fit_residual_ms`: the largest distance of a valid piece's median from the
line, at most `FIT_MAX_RESID_MS`), otherwise the single `offset_ms`. The same rule chose the corrections of the tap
file migration (a one-off script, removed after use: see the git history; the S22 fit follows its pieces within about 5 ms, the Dell fit
misses them by about 25 ms).

`entry` builds the stored record of one output device (format shared by both apps):
`{"offset_ms", "se_ms", "pieces": {stem: {...}}, "fit", "date", "app_version", "device"}`.
"""
import math

SEARCH_S = 0.25      # first estimate: nearest-reference deviations within this window
KEEP_S = 0.10        # a pair must lie within this distance of the current shift
ITERATIONS = 3       # matching rounds after the first estimate (the first one with that estimate)
MIN_COVERAGE = 0.8
MAX_MAD_MS = 40.0
MAX_SE_MS = 5.0
BOOT = 1000
SEED = 20261108
FIT_MIN_MS = 15.0
FIT_SE_K = 2.0
FIT_MAX_RESID_MS = 10.0   # the fit is used at tap time only when every valid piece lies this close to it

MASK64 = (1 << 64) - 1


class SplitMix64:
    """The SplitMix64 generator (Steele, Lea, Flood 2014): tiny, and bit-identical in Java with `long` arithmetic."""

    def __init__(self, seed):
        self.state = seed & MASK64

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def below(self, n):
        """An index in [0, n) (unsigned remainder; the tiny modulo bias does not matter here)."""
        return self.next() % n


def median(values):
    """Median of a non-empty sequence (mean of the two middle values for an even count)."""
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def _sd(values):
    """Sample standard deviation (n - 1); 0 for fewer than two values."""
    n = len(values)
    if n < 2:
        return 0.0
    mean = sum(values) / n
    return math.sqrt(sum((v - mean) * (v - mean) for v in values) / (n - 1))


def _nearest(t, ref):
    """Deviation of `t` from the nearest reference onset (ref sorted, non-empty)."""
    lo, hi = 0, len(ref)
    while lo < hi:                       # first index with ref[i] >= t
        mid = (lo + hi) // 2
        if ref[mid] < t:
            lo = mid + 1
        else:
            hi = mid
    best = None
    for i in (lo - 1, lo):
        if 0 <= i < len(ref):
            d = t - ref[i]
            if best is None or abs(d) < abs(best):
                best = d
    return best


def _greedy(taps, ref, shift):
    """Pairs (tap index, ref index, deviation s) within KEEP_S of `shift`, greedy by distance, sorted by tap."""
    cand = []
    for i, t in enumerate(taps):
        for j, r in enumerate(ref):
            dist = abs(t - r - shift)
            if dist < KEEP_S:
                cand.append((dist, i, j))
    cand.sort()
    used_t, used_r, pairs = set(), set(), []
    for _, i, j in cand:
        if i in used_t or j in used_r:
            continue
        used_t.add(i)
        used_r.add(j)
        pairs.append((i, j, taps[i] - ref[j]))
    pairs.sort()
    return pairs


def match(taps, ref):
    """Pairs (tap index, reference index, deviation in s = tap - ref) of the sorted `taps` and `ref` (seconds)."""
    taps = sorted(float(t) for t in taps)
    ref = sorted(float(r) for r in ref)
    if not taps or not ref:
        return []
    near = [d for d in (_nearest(t, ref) for t in taps) if abs(d) <= SEARCH_S]
    if not near:
        return []
    shift = median(near)
    pairs = []
    for _ in range(ITERATIONS):
        pairs = _greedy(taps, ref, shift)
        if not pairs:
            return []
        shift = median([d for _, _, d in pairs])
    return pairs


def piece_result(taps, ref, beat=None):
    """The numbers of one piece; `dev_ms` (the paired deviations, in tap order) is kept for `overall`."""
    dev = [d * 1000.0 for _, _, d in match(taps, ref)]
    n_ref = len(ref)
    res = {'n_ref': n_ref, 'n_taps': len(taps), 'n_matched': len(dev),
           'coverage': len(dev) / n_ref if n_ref else 0.0,
           'median_ms': None, 'mad_ms': None, 'mean_ms': None, 'sd_ms': None, 'beat': beat, 'dev_ms': dev}
    if dev:
        med = median(dev)
        res.update(median_ms=med, mad_ms=median([abs(d - med) for d in dev]), mean_ms=sum(dev) / len(dev),
                   sd_ms=_sd(dev))
    res['valid'] = bool(dev) and res['coverage'] >= MIN_COVERAGE and res['mad_ms'] <= MAX_MAD_MS
    return res


def _boot_medians(groups, rng):
    """BOOT medians of the pooled deviations, each group resampled with replacement within itself."""
    out = []
    for _ in range(BOOT):
        pool = []
        for g in groups:
            n = len(g)
            pool.extend(g[rng.below(n)] for _ in range(n))
        out.append(median(pool))
    return out


def linear_fit(xs, ys):
    """Least-squares line y = a + b * x; None when fewer than two distinct x."""
    n = len(xs)
    mx = sum(xs) / n
    sxx = sum((x - mx) * (x - mx) for x in xs)
    if sxx <= 0:
        return None
    my = sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return {'a': my - b * mx, 'b': b}


def beat_fit(pieces):
    """The `fit` of the valid pieces with a beat score, or None when the softest and the snappiest one do not
    differ clearly (see the module docstring)."""
    use = [p for p in pieces.values() if p['valid'] and p['beat'] is not None]
    if len(use) < 2:
        return None
    soft = min(use, key=lambda p: p['beat'])      # the first one of equal scores (dicts keep the play order)
    snappy = max(use, key=lambda p: p['beat'])
    if soft['beat'] == snappy['beat']:
        return None
    diff = abs(soft['median_ms'] - snappy['median_ms'])
    se = math.sqrt(soft['se_ms'] * soft['se_ms'] + snappy['se_ms'] * snappy['se_ms'])
    if diff <= FIT_MIN_MS or diff <= FIT_SE_K * se:
        return None
    return linear_fit([p['beat'] for p in use], [p['median_ms'] for p in use])


def overall(results):
    """Combine `{stem: piece_result}` (in play order) into the calibration result (see the module docstring)."""
    rng = SplitMix64(SEED)
    pieces = {}
    for stem, r in results.items():
        p = {k: v for k, v in r.items() if k != 'dev_ms'}
        p['se_ms'] = _sd(_boot_medians([r['dev_ms']], rng)) if r['dev_ms'] else None
        pieces[stem] = p
    groups = [r['dev_ms'] for r in results.values() if r['valid']]
    offset = se = None
    if groups:
        offset = median([d for g in groups for d in g])
        se = _sd(_boot_medians(groups, rng))
    failing = [stem for stem, p in pieces.items() if not p['valid']]
    ok = bool(pieces) and not failing and se is not None and se <= MAX_SE_MS
    return {'offset_ms': offset, 'se_ms': se, 'n_matched': sum(len(g) for g in groups), 'ok': ok,
            'failing': failing, 'pieces': pieces, 'fit': beat_fit(pieces)}


def entry(result, date, app_version, device):
    """The stored record of one output device (the value under its key in the shared store)."""
    return {'offset_ms': result['offset_ms'], 'se_ms': result['se_ms'], 'pieces': result['pieces'],
            'fit': result['fit'], 'date': date, 'app_version': app_version, 'device': device}


def fit_residual_ms(entry):
    """The largest |median - fit line| (ms) over the valid pieces with a beat score of a stored entry; None without
    a fit or without such pieces."""
    fit = entry.get('fit')
    if not fit:
        return None
    use = [p for p in (entry.get('pieces') or {}).values() if p.get('valid') and p.get('beat') is not None]
    if not use:
        return None
    return max(abs(p['median_ms'] - (fit['a'] + fit['b'] * p['beat'])) for p in use)


def tap_offset_ms(entry, score):
    """The delay (ms, positive = the user taps late) the apps subtract from the taps of a song with beat tightness
    `score` (None: unknown) on the output of the stored `entry` (None: no calibration -> 0)."""
    if entry is None:
        return 0.0
    resid = fit_residual_ms(entry)
    if score is not None and resid is not None and resid <= FIT_MAX_RESID_MS:
        return entry['fit']['a'] + entry['fit']['b'] * score
    return entry['offset_ms'] if entry.get('offset_ms') is not None else 0.0
