"""A light audio check of the hand-tapped note times: do they fall on onsets of the recording?

The taps are the ground truth of the timing; this only tells whether a tap file went wrong (a song tapped
against the wrong recording, a shifted file, a systematic latency). It compares the note times with the onset
peaks of the recording: the share of notes within `tol` s of a peak against the same share for random times,
and the constant shift that fits best (a hint of a tapping latency, never a correction).
"""
import librosa
import numpy as np
from scipy.signal import find_peaks

SR, HOP = 22050, 256


def onset_peaks(y, sr=SR, hop=HOP):
    """Times (s) of the onset peaks of the recording."""
    on = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop, max_size=3)
    on = np.maximum(0, on - np.convolve(on, np.ones(41) / 41, mode='same'))
    on = on / (np.percentile(on, 99) + 1e-9)
    fo = hop / sr
    return find_peaks(on, prominence=0.15, distance=max(1, int(0.15 / fo)))[0] * fo


def _nearest(pk, ts):
    ts = np.asarray(ts, dtype=float)
    i = np.clip(np.searchsorted(pk, ts), 1, len(pk) - 1)
    lo, hi = pk[i - 1], pk[i]
    return np.where(np.abs(hi - ts) < np.abs(lo - ts), hi, lo) - ts      # signed offset to the nearest peak


def onset_hits(pk, times, tol=0.05):
    """Share (%) of `times` within `tol` s of an onset peak, and the share for random times in the same span."""
    if len(pk) < 2 or len(times) == 0:
        return 0, 0
    rnd = np.random.default_rng(3).uniform(min(times), max(times), 2000)
    share = lambda ts: float(np.mean(np.abs(_nearest(pk, ts)) < tol) * 100)      # noqa: E731
    return round(share(times)), round(share(rnd))


def best_shift(pk, times, tol=0.03, max_shift=0.25, step=0.01):
    """(shift, hit % at that shift, hit % at 0): the constant shift (s) of all `times` that puts most of them
    within `tol` s of an onset peak. A tapping latency shows as a clearly non-zero shift with a clearly
    higher hit share than at 0; None without data."""
    if len(pk) < 2 or len(times) == 0:
        return None
    ts = np.asarray(times, dtype=float)
    shifts = np.arange(-max_shift, max_shift + step / 2, step)
    hits = np.array([np.mean(np.abs(_nearest(pk, ts + sh)) < tol) * 100 for sh in shifts])
    i0 = int(np.argmin(np.abs(shifts)))
    i = int(np.argmax(hits))
    return round(float(shifts[i]), 3), round(float(hits[i])), round(float(hits[i0]))


def active_start(y, sr=SR, thr=0.02):
    """Time (s) of the first audible content of the recording (RMS above `thr` of its maximum)."""
    rms = librosa.feature.rms(y=y, hop_length=512)[0]
    on = np.nonzero(rms > thr * rms.max())[0]
    return float(on[0] * 512 / sr) if len(on) else 0.0


def check_notes(y, note_times, sr=SR):
    """{'hit_pct', 'random_pct', 'shift_s', 'shift_hit_pct'} for the times (s) of the notes of a part: the share
    within 50 ms of an onset, the same for random times, and the best constant shift with its (30 ms) hit share."""
    pk = onset_peaks(y, sr)
    hit, rnd = onset_hits(pk, note_times)
    bs = best_shift(pk, note_times)
    return {'hit_pct': hit, 'random_pct': rnd, 'shift_s': bs[0] if bs else None,
            'shift_hit_pct': bs[1] if bs else None, 'zero_hit_pct': bs[2] if bs else None}
