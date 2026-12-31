"""tools/sjjrs/spectro.py: the tap window's spectrogram (port of the Android tap screen's)."""
import numpy as np
import pytest

from sjjrs import spectro as S


def row_of(freq):
    """The row whose centre frequency is nearest to `freq`."""
    r = np.arange(S.ROWS)
    fc = S.F_LO * (S.F_HI / S.F_LO) ** (r / (S.ROWS - 1))
    return int(np.argmin(abs(np.log(fc / freq))))


def test_palette_ends():
    assert tuple(S.PAL[0]) == (0, 0, 0)
    assert tuple(S.PAL[255]) == (255, 255, 0)
    assert S.PAL.shape == (256, 3)
    assert S.PAL.dtype == np.uint8


def test_palette_values():
    pal = S._palette()
    assert pal.shape == (256, 3)
    assert pal.dtype == np.uint8
    # called here (not the import-time pal) so mutants of the function are exercised
    expected = {
        0: (0, 0, 0),
        1: (1, 0, 3),
        30: (48, 0, 89),
        50: (80, 0, 150),
        90: (144, 0, 255),
        100: (160, 0, 255),
        115: (184, 0, 255),
        128: (204, 29, 255),
        140: (224, 55, 255),
        160: (255, 99, 255),
        180: (255, 143, 224),
        200: (255, 187, 165),
        220: (255, 231, 104),
        254: (255, 255, 2),
        255: (255, 255, 0),
    }
    for i, rgb in expected.items():
        assert tuple(int(v) for v in pal[i]) == rgb
    # per-channel column sums pin the whole table (every index, the clamps and the rounding)
    assert [int(v) for v in pal.astype(int).sum(axis=0)] == [44768, 21049, 43312]


def test_shape_hop_and_offset():
    sr = 8000
    rgb, hop_s, offset_s = S.spectrogram(np.zeros(sr), sr)
    assert hop_s == pytest.approx(0.01)
    assert offset_s == pytest.approx(S.FFT_N / 2 / sr)
    assert rgb.shape == ((sr - S.FFT_N) // 80 + 1, S.ROWS, 3)
    assert rgb.dtype == np.uint8


def test_too_short_a_signal_has_no_frames():
    rgb, hop_s, _ = S.spectrogram(np.zeros(S.FFT_N - 1), 44100)
    assert rgb.shape == (0, S.ROWS, 3)
    assert hop_s == pytest.approx(441 / 44100)


def test_silence_is_the_same_in_every_frame():
    # silence is the 1e-10 floor plus the tilt: the top rows are the "loudest", every frame looks alike
    rgb, _, _ = S.spectrogram(np.zeros(4000), 8000)
    assert (rgb == rgb[0]).all()
    assert tuple(rgb[0, -1]) == tuple(S.PAL[255])


@pytest.mark.parametrize('freq', [220.0, 1000.0, 3000.0])
def test_a_sine_lands_in_its_row(freq):
    sr = 22050
    t = np.arange(sr) / sr
    rgb, _, _ = S.spectrogram(0.5 * np.sin(2 * np.pi * freq * t), sr)
    brightness = rgb[len(rgb) // 2, :, :2].astype(int).sum(axis=1)     # red + green grow with the level, blue not
    # the palette saturates, so neighbouring rows tie: the tone's row is among the brightest, an octave away is dark
    assert brightness[row_of(freq)] >= 0.9 * brightness.max()
    for far in (freq / 2, freq * 2):
        if S.F_LO <= far <= S.F_HI:
            assert brightness[row_of(far)] < 0.5 * brightness.max()


def test_long_signals_are_processed_in_chunks(monkeypatch):
    sr = 8000
    x = np.sin(np.arange(3 * sr) * 0.3)
    whole, _, _ = S.spectrogram(x, sr)
    monkeypatch.setattr(S, 'CHUNK_FRAMES', 7)
    assert (S.spectrogram(x, sr)[0] == whole).all()


def test_visible_columns_put_pos_under_the_line():
    # column x shows pos + ((x + 0.5) / 300 - 1/3) * 6 s: x = 100 (the line) 3.01 s, x = 0 1.01 s
    cols = S.visible_columns(1000, 0.01, 0.0, pos=3.0, width_cols=300)
    assert cols[100] == 301
    assert cols[0] == 101
    assert (np.diff(cols) == 2).all()
    cols = S.visible_columns(1000, 0.01, 0.01, pos=3.0, width_cols=300)
    assert cols[100] == 300


def test_visible_columns_outside_the_song_are_minus_one():
    # 60 columns of 0.1 s: column 19 is at pos - 0.05 s, column 20 at pos + 0.05 s
    cols = S.visible_columns(100, 0.01, 0.0, pos=0.0, width_cols=60)
    assert (cols[:20] == -1).all()
    assert cols[20] == 5
    cols = S.visible_columns(100, 0.01, 0.0, pos=0.99, width_cols=60)
    assert cols[19] == 94
    assert (cols[20:] == -1).all()


def test_view_image_flips_rows_and_blacks_out_missing_columns():
    rgb = np.zeros((3, S.ROWS, 3), dtype=np.uint8)
    rgb[1, 0] = (1, 2, 3)           # lowest row of frame 1
    rgb[2, -1] = (9, 9, 9)          # highest row of frame 2
    img = S.view_image(rgb, np.array([-1, 1, 2]))
    assert img.shape == (S.ROWS, 3, 3)
    assert not img[:, 0].any()
    assert tuple(img[-1, 1]) == (1, 2, 3)
    assert tuple(img[0, 2]) == (9, 9, 9)


def test_tile_columns_continue_across_tiles_and_mark_outside_as_minus_one():
    # 100 px/s, hop 10 ms, offset 1 ms (no rounding ties): pixel X lies at (X + .5) / 100 s, which is frame X
    def tile(k, off=0.001):
        return S.tile_columns(k, 64, 100.0, 150, 0.01, off)
    assert list(np.concatenate([tile(0), tile(1)])) == list(range(128))
    assert list(tile(2)[:22]) == list(range(128, 150))
    assert (tile(2)[22:] == -1).all()
    assert (tile(-1) == -1).all()                                       # before the start
    assert tile(0, 0.0128)[0] == -1                                     # the first frame is centred at 12.8 ms


@pytest.mark.parametrize("sr", [8000, 44100])
def test_rows_band_edges_centres_and_tilt_are_exact(sr):
    lo, hi, centre, tilt = S._rows(sr)
    bin_hz = sr / 1024
    ratio = 5000.0 / 130.0
    for r in range(128):
        f0 = 130.0 * ratio ** ((r - 0.5) / 127)
        f1 = 130.0 * ratio ** ((r + 0.5) / 127)
        fc = 130.0 * ratio ** (r / 127)
        assert lo[r] == int(np.ceil(f0 / bin_hz))
        assert hi[r] == min(510, int(np.floor(f1 / bin_hz)))
        assert centre[r] == pytest.approx(fc / bin_hz)
        assert tilt[r] == pytest.approx(3.0 * np.log2(fc / 130.0))
    # the last row's band is clamped to bin 510 at 8 kHz and the tilt is +3 dB per octave
    if sr == 8000:
        assert hi[-1] == 510
    assert tilt[0] == pytest.approx(0.0)
    assert tilt[-1] == pytest.approx(3.0 * np.log2(5000.0 / 130.0))


def _reference_spectrogram(x, sr):
    """Straightforward float64 re-implementation of the documented algorithm (one frame at a time)."""
    n, hop = 1024, max(1, sr // 100)
    lo, hi, centre, tilt = S._rows(sr)
    win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
    frames = (len(x) - n) // hop + 1
    db = np.zeros((frames, 128))
    for f in range(frames):
        spec = np.fft.rfft(np.asarray(x[f * hop:f * hop + n], dtype=float) * win)[:512]
        pw = spec.real ** 2 + spec.imag ** 2
        for r in range(128):
            if hi[r] > lo[r]:
                p = pw[lo[r]:hi[r] + 1].max()
            else:
                k0 = min(511, int(np.floor(centre[r])))
                k1 = min(511, k0 + 1)
                fr = centre[r] - k0
                p = pw[k0] * (1 - fr) + pw[k1] * fr
            db[f, r] = 10 * np.log10(p + 1e-10) + tilt[r]
    v = np.clip((db - (db.max() - 55.0)) / 55.0, 0, 1)
    return S.PAL[np.floor(255 * v ** 1.6 + 0.5).astype(np.uint8)]


@pytest.mark.parametrize("sr,amp", [(8000, 0.3), (44100, 0.3), (8000, 1e-7), (22050, 1e-7)])
def test_spectrogram_matches_a_plain_reference(sr, amp):
    rng = np.random.default_rng(5)
    t = np.arange(int(sr * 0.4)) / sr
    x = amp * (np.sin(2 * np.pi * 440 * t) + 0.001 * rng.standard_normal(len(t)))
    with np.errstate(invalid='raise'):          # values far below the range must be clipped, never NaN
        got, _, _ = S.spectrogram(x, sr)
    want = _reference_spectrogram(x, sr)
    assert got.shape == want.shape
    # float32 vs float64 may flip a rounding tie of a few cells, nothing more
    assert (got != want).any(axis=2).mean() < 0.01
    lo, hi, _, _ = S._rows(sr)
    assert (hi == lo).any() or sr != 22050      # the narrow-band (interpolated) rows are exercised too


@pytest.mark.parametrize("sr", [8000, 44100])
def test_spectrogram_of_loud_changing_noise_matches_the_reference(sr):
    # broadband noise with a rising level: every band's maximum is per frame (not over time) and covers exactly its bins
    rng = np.random.default_rng(11)
    n = int(sr * 0.5)
    x = rng.standard_normal(n) * np.linspace(0.02, 1.0, n) ** 3 * 0.2
    got, _, _ = S.spectrogram(x, sr)
    want = _reference_spectrogram(x, sr)
    assert (got != want).any(axis=2).mean() < 0.01


def test_every_chunk_is_computed(monkeypatch):
    # unfilled buffer cells must not be able to pass for results: make them recognisable
    monkeypatch.setattr(S.np, 'empty', lambda shape, dtype=float: np.full(shape, -1000.0, dtype=dtype))
    sr = 8000
    x = np.sin(np.arange(3 * sr) * 0.3) + 0.3 * np.sin(np.arange(3 * sr) * 1.1)
    whole, _, _ = S.spectrogram(x, sr)
    monkeypatch.setattr(S, 'CHUNK_FRAMES', 7)
    assert (S.spectrogram(x, sr)[0] == whole).all()
    assert (whole != S.PAL[0]).any()


def test_exact_one_frame_and_tiny_inputs():
    rgb, _, _ = S.spectrogram(np.zeros(S.FFT_N), 44100)
    assert rgb.shape == (1, S.ROWS, 3)
    rgb, _, _ = S.spectrogram(np.zeros(10), 44100)          # far shorter than a window
    assert rgb.shape == (0, S.ROWS, 3)
    assert rgb.dtype == np.uint8
    rgb, hop_s, _ = S.spectrogram(np.zeros(1100), 150)      # sr // 100 == 0: the hop is one sample
    assert hop_s == pytest.approx(1 / 150)
    assert rgb.shape[0] == 1100 - S.FFT_N + 1


def test_visible_columns_frame_edges_and_dtype():
    # offset 0.05: the column at t = 0 shows frame 0 (kept), the one at -0.1 s is before the start
    cols = S.visible_columns(100, 0.01, 0.05, pos=0.0, width_cols=60)
    assert cols.dtype.kind == 'i'
    assert cols[20] == 0
    assert cols[19] == -1
    # the column at t = 1.0 s would show frame 100 == n_frames: outside
    cols = S.visible_columns(100, 0.01, 0.0, pos=1.05, width_cols=60)
    assert cols[19] == -1
    assert cols[18] == 90
