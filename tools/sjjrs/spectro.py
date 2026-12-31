"""The scrolling spectrogram of the tap window (numpy only, no Tk).

A port of the Android tap screen's `MainActivity.spectrogram`, `PAL` and the column mapping of `TapView.onDraw`, so
the PC window shows the same picture as the phone: FFT 1024 with a Hann window, 10 ms hop, 128 log-frequency rows from
130 to 5000 Hz (the strongest bin of each row's band, or the interpolated power at the row's centre frequency where
the band is narrower than a bin), +3 dB/octave tilt, 55 dB range below the loudest value, gamma 1.6, the same
black-red-yellow palette.
"""
import numpy as np

ROWS = 128              # log-frequency rows
FFT_N = 1024
F_LO, F_HI = 130.0, 5000.0
RANGE_DB = 55.0
GAMMA = 1.6
CHUNK_FRAMES = 2048     # frames per FFT batch: ~25 MB of float64 spectra, keeps the peak memory low
VISIBLE_S = 6.0         # seconds across the canvas width
LINE_FRAC = 1 / 3       # the green "now" line, as a fraction of the width


def _palette():
    """PAL of the Android code: index 0..255 -> (r, g, b)."""
    pal = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        t = i / 255
        r = int(255 * min(1.0, t * 1.6))
        g = int(255 * max(0.0, min(1.0, (t - 0.45) * 2.2)))
        b = int(255 * min(1.0, t * 3) * min(1.0, (1 - t) * 3))
        pal[i] = (r, g, b)
    return pal


PAL = _palette()


def _rows(sr):
    """Per row: first and last bin of its band, its centre (in bins) and its tilt (dB)."""
    bin_hz = sr / FFT_N
    r = np.arange(ROWS)
    ratio = F_HI / F_LO
    f0 = F_LO * ratio ** ((r - 0.5) / (ROWS - 1))
    f1 = F_LO * ratio ** ((r + 0.5) / (ROWS - 1))
    fc = F_LO * ratio ** (r / (ROWS - 1))
    lo = np.ceil(f0 / bin_hz).astype(int)
    hi = np.minimum(FFT_N // 2 - 2, np.floor(f1 / bin_hz).astype(int))
    tilt = 3.0 * np.log2(fc / F_LO)
    return lo, hi, fc / bin_hz, tilt


def spectrogram(x, sr):
    """(rgb, hop_s, offset_s) of the mono signal `x` (floats in -1..1): `rgb` is uint8 (frames, ROWS, 3) with row 0 the
    lowest frequency, frame f is centred at offset_s + f * hop_s."""
    x = np.asarray(x, dtype=np.float32)
    hop = max(1, sr // 100)
    hop_s, offset_s = hop / sr, FFT_N / 2 / sr
    frames = (len(x) - FFT_N) // hop + 1 if len(x) >= FFT_N else 0
    if frames == 0:
        return np.zeros((0, ROWS, 3), dtype=np.uint8), hop_s, offset_s
    win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FFT_N) / FFT_N)).astype(np.float32)
    lo, hi, centre, tilt = _rows(sr)
    band = hi > lo
    k0 = np.minimum(FFT_N // 2 - 1, np.floor(centre).astype(int))     # sample rates below 10 kHz
    k1 = np.minimum(FFT_N // 2 - 1, k0 + 1)
    fr = centre - k0
    windows = np.lib.stride_tricks.sliding_window_view(x, FFT_N)[::hop]
    db = np.empty((frames, ROWS), dtype=np.float32)
    for start in range(0, frames, CHUNK_FRAMES):
        spec = np.fft.rfft(windows[start:start + CHUNK_FRAMES] * win, axis=1)[:, :FFT_N // 2]
        pw = spec.real ** 2 + spec.imag ** 2
        p = pw[:, k0] * (1 - fr) + pw[:, k1] * fr
        for r in np.flatnonzero(band):
            p[:, r] = pw[:, lo[r]:hi[r] + 1].max(axis=1)
        db[start:start + len(p)] = 10 * np.log10(p + 1e-10) + tilt
    v = np.clip((db - (db.max() - RANGE_DB)) / RANGE_DB, 0, 1)
    idx = np.floor(255 * v ** GAMMA + 0.5).astype(np.uint8)
    return PAL[idx], hop_s, offset_s


def visible_columns(n_frames, hop_s, offset_s, pos, width_cols, line_frac=LINE_FRAC, visible_s=VISIBLE_S):
    """Spectrogram frame shown in each of `width_cols` columns across the canvas when `pos` (s) is under the "now"
    line; -1 where the column lies before the start or after the end of the song."""
    t = pos + ((np.arange(width_cols) + 0.5) / width_cols - line_frac) * visible_s
    f = np.floor((t - offset_s) / hop_s + 0.5).astype(int)
    f[(f < 0) | (f >= n_frames)] = -1
    return f


def tile_columns(k, tile_px, px_per_s, n_frames, hop_s, offset_s):
    """Spectrogram frame of each pixel column of tile `k` of the song laid out at `px_per_s` pixels per second, `tile_px`
    columns per tile (pixel X shows the time (X + 0.5) / px_per_s); -1 before the start and after the end."""
    t = (k * tile_px + np.arange(tile_px) + 0.5) / px_per_s
    f = np.floor((t - offset_s) / hop_s + 0.5).astype(int)
    f[(f < 0) | (f >= n_frames)] = -1
    return f


def view_image(rgb, cols):
    """(ROWS, len(cols), 3) picture of the given frames, highest frequency on top, black for -1 columns."""
    img = np.zeros((ROWS, len(cols), 3), dtype=np.uint8)
    ok = cols >= 0
    img[:, ok] = rgb[cols[ok]].transpose(1, 0, 2)[::-1]
    return img
