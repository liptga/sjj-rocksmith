"""Repair of stray hand-tapped note onsets (the GUI's tap window, the Android app) using the score.

Inside one jwpub paragraph (one sung line) the tempo is almost constant, so the tapped time of a note is
close to a straight line of its position in the score: t = a + b * q (q in quarters, b = seconds per
quarter). A tap is judged against the line through its own neighbours (the `WINDOW` nearest notes on each
side, the note itself left out), not against one line for the whole paragraph: a ritardando at the end of a
line bends the global line and hides a stray tap near it (song 3, "Is-te-nem."), while the local line follows
the tempo. The worst offender is taken out first and the others are judged again without it; the taps that
lie far from their line are replaced by the value of the line through the remaining ones.

Two things are deliberately left alone:
  * a LATE tap on the last note of a line may be a real ritardando or a fermata; it is only reported
    (`kind` = 'ritardando?'), not corrected;
  * a paragraph with fewer than `MIN_NOTES` notes has too little data for a fit; it is reported as skipped.
A correction that would break the order of the taps (a tap must come strictly after the previous one) is
dropped and reported as 'kept'.

A tap file with ONE tap too many is repaired too (`repair_count`): the paragraph that holds the extra tap is
found by the jw.org marker times, and the tap whose removal makes the timing of the line most like the same
line in the other verses (identical score positions) is dropped. Anything else (a missing tap, several extra
ones, no clear paragraph) raises an error that names the paragraphs.
"""
import numpy as np

Q_EPS = 1e-6

MIN_NOTES = 4
EDGE_FACTOR = 2.0    # the first and the last note of a line are predicted by extrapolation: judged more leniently
WINDOW = 3           # neighbours on each side that predict a tap
MIN_DEV_S = 0.08     # a tap closer to the line than this is never touched
MAD_K = 3.5          # ... and neither is one within this many robust sigmas of it
MIN_SIGMA_S = 0.03   # floor of the robust sigma (a perfectly straight line has MAD 0)
MIN_GAP_S = 0.02     # taps must stay at least this far apart after a correction


def theil_sen(q, t):
    """Slope and intercept of the Theil-Sen line through (q, t); None if all q are equal."""
    q = np.asarray(q, float)
    t = np.asarray(t, float)
    i, j = np.triu_indices(len(q), 1)
    dq = q[j] - q[i]
    ok = dq > 1e-9
    if not ok.any():
        return None
    slope = float(np.median((t[j] - t[i])[ok] / dq[ok]))
    return slope, float(np.median(t - slope * q))


def fit_paragraph(q, t):
    """(slope, intercept, outlier_mask, residuals) of the robust line, or None when it cannot be fitted."""
    q = np.asarray(q, float)
    t = np.asarray(t, float)
    first = theil_sen(q, t)
    if first is None:
        return None
    slope, icpt = first
    resid = t - (icpt + slope * q)
    sigma = max(1.4826 * float(np.median(np.abs(resid - np.median(resid)))), MIN_SIGMA_S)
    out = np.abs(resid) > max(MAD_K * sigma, MIN_DEV_S)
    if out.any() and (~out).sum() >= 2 and np.ptp(q[~out]) > 0:
        # refit on the inliers only, with ordinary least squares, then re-judge every tap
        slope, icpt = np.polyfit(q[~out], t[~out], 1)
        resid = t - (icpt + slope * q)
        out = np.abs(resid) > max(MAD_K * sigma, MIN_DEV_S)
    return float(slope), float(icpt), out, resid


def local_predictions(q, t, active):
    """Predicted tap time of every note from the `active` notes around it (itself left out); NaN where fewer
    than three neighbours or no spread in q."""
    n = len(q)
    pred = np.full(n, np.nan)
    for i in range(n):
        near = [j for j in range(i - 1, -1, -1) if active[j]][:WINDOW]             + [j for j in range(i + 1, n) if active[j]][:WINDOW]
        if len(near) < 3 or np.ptp(q[near]) <= 0:
            continue
        slope, icpt = np.polyfit(q[near], t[near], 1)
        pred[i] = icpt + slope * q[i]
    return pred


def find_outliers(q, t, inactive=None):
    """(outlier mask, prediction from the inliers, residuals) of one paragraph; worst offender first."""
    q = np.asarray(q, float)
    t = np.asarray(t, float)
    active = np.ones(len(q), bool) if inactive is None else ~np.asarray(inactive, bool)
    out = np.zeros(len(q), bool)
    for _ in range(len(q) // 2):
        resid = t - local_predictions(q, t, active)
        ok = active & ~np.isnan(resid)
        if ok.sum() < 3:
            break
        sigma = max(1.4826 * float(np.median(np.abs(resid[ok] - np.median(resid[ok])))), MIN_SIGMA_S)
        limit = np.full(len(q), max(MAD_K * sigma, MIN_DEV_S))
        limit[[0, -1]] *= EDGE_FACTOR
        cand = np.flatnonzero(ok & (np.abs(np.nan_to_num(resid)) > limit))
        if not len(cand):
            break
        worst = cand[np.argmax(np.abs(resid[cand]))]
        active[worst] = False
        out[worst] = True
    pred = local_predictions(q, t, active)
    return out, pred, t - pred


def _apply_fix(fixed, i, is_last, new, res):
    """Classify the outlier tap `i` and, when it is a plain correction, replace it in `fixed` by `new`."""
    if is_last and res > 0:
        return 'ritardando?'
    before = fixed[i - 1] if i > 0 else -np.inf
    after = fixed[i + 1] if i + 1 < len(fixed) else np.inf
    if not (before + MIN_GAP_S < new < after - MIN_GAP_S):
        return 'kept'
    fixed[i] = new
    return 'corrected'


def fix_taps(taps, lines):
    """Return (fixed taps, fixes). `lines` are the entries of a `_paragraph_notes.json` in singing order;
    `taps` holds exactly one time per note of all of them. `fixes` is a list of dicts: mepsParagraphId,
    verse, note_index, text, raw_s, fixed_s, diff_s and kind ('corrected', 'ritardando?', 'kept',
    'skipped')."""
    fixed = [float(x) for x in taps]
    fixes = []
    starts, cursor = [], 0
    for ln in lines:
        starts.append(cursor)
        cursor += len(ln['notes'])
    for k, ln in enumerate(lines):
        notes = ln['notes']
        n = len(notes)
        first = starts[k]
        meta = {'mepsParagraphId': ln['mepsParagraphId'], 'verse': ln['verse']}
        if n < MIN_NOTES:
            fixes.append({**meta, 'note_index': None, 'text': '', 'raw_s': None, 'fixed_s': None,
                          'diff_s': None, 'kind': 'skipped'})
            continue
        q = [nt['q'] for nt in notes]
        out, pred, resid = find_outliers(q, fixed[first:first + n])
        for j in np.flatnonzero(out):
            if np.isnan(pred[j]):
                continue
            i = first + int(j)
            raw = fixed[i]
            kind = _apply_fix(fixed, i, j == n - 1, float(pred[j]), float(resid[j]))
            fixes.append({**meta, 'note_index': int(j), 'text': notes[j].get('text', ''),
                          'raw_s': raw, 'fixed_s': fixed[i], 'diff_s': fixed[i] - raw, 'kind': kind})
    return fixed, fixes


def onset_notes(notes):
    """The notes of a paragraph with one entry per distinct onset (the first one of each position q). Two
    syllables on the same position (an elided "s a" = "es a") are tapped once."""
    out = []
    for nt in notes:
        if not out or abs(nt['q'] - out[-1]['q']) > Q_EPS:
            out.append(nt)
    return out


def onset_lines(lines):
    """`lines` with each paragraph reduced to its distinct onsets: what one tap per onset is matched to."""
    return [{**ln, 'notes': onset_notes(ln['notes'])} for ln in lines]


def expand_times(notes, onsets, onset_times):
    """One time per note: a note takes the time of the onset with the same position q."""
    out = []
    k = 0
    for nt in notes:
        while k + 1 < len(onsets) and abs(nt['q'] - onsets[k]['q']) > Q_EPS:
            k += 1
        out.append(onset_times[k])
    return out


MARKER_LEAD_S = 0.4   # taps of a line start up to this long before its jw.org marker


def window_counts(taps, lines):
    """Number of taps inside the time window of every paragraph (marker - lead .. next marker - lead)."""
    taps = np.asarray(taps, float)
    edges = [ln['marker_start_s'] - MARKER_LEAD_S for ln in lines] + [np.inf]
    return [int(((taps >= edges[i]) & (taps < edges[i + 1])).sum()) for i in range(len(lines))]


def _shape(x):
    x = np.asarray(x, float)
    return (x - x[0]) / (x[-1] - x[0])


def drop_extra_tap(q, taps, siblings):
    """Index of the tap to drop from `taps` (one more than the notes at `q`). The remaining taps are compared
    with the same line in other verses (`siblings`: tap lists of the right length at the same positions) by
    their relative timing; without siblings, by how well they follow local lines."""
    q = np.asarray(q, float)
    taps = np.asarray(taps, float)
    template = np.mean([_shape(sb) for sb in siblings], axis=0) if siblings else None
    best, best_cost = None, np.inf
    for j in range(len(taps)):
        rest = np.delete(taps, j)
        if template is not None:
            cost = float(np.sum((_shape(rest) - template) ** 2))
        else:
            cost = float(np.nansum(np.abs(rest - local_predictions(q, rest, np.ones(len(q), bool)))))
        if cost < best_cost:
            best, best_cost = j, cost
    return best


def repair_count(taps, lines):
    """(taps without the extra one, [removal info]) for a tap file with exactly one tap too many; raises
    ValueError naming the paragraphs when the mismatch is anything else."""
    taps = [float(x) for x in taps]
    want = [len(ln['notes']) for ln in lines]
    got = window_counts(taps, lines)
    bad = [(i, w, g) for i, (w, g) in enumerate(zip(want, got)) if w != g]
    names = '; '.join(f"verse {lines[i]['verse']} paragraph {lines[i]['mepsParagraphId']} "
                      f"\"{lines[i]['jwpub_text'][:40]}\": {w} onsets, {g} taps" for i, w, g in bad)
    if len(taps) - sum(want) != 1 or len(bad) != 1 or bad[0][2] != bad[0][1] + 1:
        raise ValueError(f'{len(taps)} taps for {sum(want)} onsets and not one extra tap in one paragraph; '
                         f'paragraphs whose tap count differs: {names or "none found"}')
    i = bad[0][0]
    first = sum(got[:i])
    mine = taps[first:first + got[i]]
    q = [nt['q'] for nt in lines[i]['notes']]
    sibs = []
    pos = 0
    for k, ln in enumerate(lines):
        if k != i and [nt['q'] for nt in ln['notes']] == q and got[k] == want[k]:
            sibs.append(taps[pos:pos + got[k]])
        pos += got[k]
    j = drop_extra_tap(q, mine, sibs)
    removed = {'mepsParagraphId': lines[i]['mepsParagraphId'], 'verse': lines[i]['verse'], 'note_index': j,
               'text': 'felesleges tap', 'raw_s': mine[j], 'fixed_s': None, 'diff_s': None, 'kind': 'removed'}
    del taps[first + j]
    return taps, [removed]
