"""The light onset check of the tapped note times (sjjrs/tapcheck.py)."""
import numpy as np
import pytest

from sjjrs import tapcheck as TC

SR = TC.SR


def clicks(times, length=12.0):
    y = np.zeros(int(length * SR))
    for t in times:
        i = int(t * SR)
        y[i:i + 400] += np.hanning(400) * np.sin(2 * np.pi * 800 * np.arange(400) / SR)
    return y


TIMES = [1.0 + 0.5 * k for k in range(20)]


def test_onset_peaks_find_the_clicks():
    pk = TC.onset_peaks(clicks(TIMES))
    assert len(pk) >= 18
    assert np.abs(TC._nearest(pk, TIMES)).max() < 0.06


def test_onset_hits_exact_times_beat_random_ones():
    pk = TC.onset_peaks(clicks(TIMES))
    hit, rnd = TC.onset_hits(pk, [t - 0.02 for t in TIMES])
    assert hit > 80
    assert rnd < 40
    assert TC.onset_hits(np.array([1.0]), TIMES) == (0, 0)
    assert TC.onset_hits(pk, []) == (0, 0)


def test_best_shift_recovers_a_tapping_latency():
    pk = TC.onset_peaks(clicks(TIMES))
    shift, at_shift, at_zero = TC.best_shift(pk, [t - 0.13 for t in TIMES])        # taps 130 ms early
    assert shift == pytest.approx(0.13, abs=0.03)
    assert at_shift > at_zero + 50
    assert TC.best_shift(pk, []) is None


def test_check_notes_and_active_start():
    y = clicks(TIMES)
    rep = TC.check_notes(y, [t - 0.02 for t in TIMES])
    assert set(rep) == {'hit_pct', 'random_pct', 'shift_s', 'shift_hit_pct', 'zero_hit_pct'}
    assert rep['hit_pct'] > 80
    assert abs(rep['shift_s']) <= 0.04
    assert TC.active_start(y) == pytest.approx(1.0, abs=0.05)
    assert TC.active_start(np.zeros(SR)) == 0.0
    empty = TC.check_notes(y, [])
    assert empty['shift_s'] is None
    assert empty['hit_pct'] == 0


def test_check_notes_report_fields_are_not_mixed_up():
    rep = TC.check_notes(clicks(TIMES), [t - 0.02 for t in TIMES])
    # the best-shift hit share and the at-shift-0 one are clearly different for this fixture -
    # a report that swapped or dropped either one would show it
    assert rep['shift_hit_pct'] is not None
    assert rep['zero_hit_pct'] is not None
    assert rep['shift_hit_pct'] == 100
    assert rep['zero_hit_pct'] == 20


def test_check_notes_uses_its_own_sr_argument():
    y = clicks(TIMES)
    default = TC.check_notes(y, [t - 0.02 for t in TIMES])
    other = TC.check_notes(y, [t - 0.02 for t in TIMES], sr=11025)
    assert other != default                                        # the declared sr must reach onset_peaks


def test_nearest_breaks_an_exact_tie_by_keeping_the_lower_neighbour():
    pk = np.array([0.0, 2.0])
    assert TC._nearest(pk, [1.0]) == pytest.approx([-1.0])          # equidistant: picks pk[0], not pk[1]


def test_onset_hits_random_share_is_pinned_to_a_fixed_seed_and_sample_size():
    times24 = [1.0 + 0.5 * k for k in range(24)]
    pk = TC.onset_peaks(clicks(times24, length=times24[-1] + 2))
    shifted = [t - 0.02 for t in times24]
    rep = TC.onset_hits(pk, shifted)
    assert rep == (100, 22)
    assert TC.onset_hits(pk, shifted) == rep                        # same inputs, same fixed seed: reproducible


def test_best_shift_search_is_bounded_by_its_own_max_shift():
    pk = np.arange(0.0, 20.0, 1.0)
    times = list(pk - 0.4)                                          # the true shift (0.4 s) is outside max_shift
    assert TC.best_shift(pk, times) == (-0.25, 0, 0)                 # never found within the default +-0.25 s range


def test_best_shift_search_range_includes_its_own_boundary():
    pk = np.arange(0.0, 20.0, 1.0)
    times = list(pk - 0.25)                                         # the only matching shift sits AT max_shift itself
    shift, at_shift, at_zero = TC.best_shift(pk, times, tol=0.005)
    assert shift == pytest.approx(0.25)
    assert at_shift == 100


def test_best_shift_hit_share_at_the_tolerance_boundary_is_strict():
    pk = np.array([0.0, 10.0])
    # at shift 0 the offset is exactly tol (0.03): must NOT count as a hit
    assert TC.best_shift(pk, [0.03], tol=0.03, max_shift=0.05)[2] == 0


def test_active_start_threshold_is_a_fraction_of_the_peak_not_its_reciprocal():
    sr = TC.SR
    n = sr * 3
    ramp = np.linspace(0, 1, n)
    y = ramp * np.sin(2 * np.pi * 440 * np.arange(n) / sr)
    assert TC.active_start(y, sr) == pytest.approx(0.06965986394557823, abs=1e-9)


def test_active_start_picks_the_first_active_frame_with_the_right_scale():
    # pinned exact value: distinguishes picking the first active frame (not the second, which would give
    # 0.9985) from a wrong frame-to-seconds factor (512 vs 513, which would give 0.9771)
    assert TC.active_start(clicks(TIMES)) == pytest.approx(0.9752380952380952, abs=1e-9)


def test_active_start_rms_frame_grid_follows_its_declared_hop_length():
    sr = TC.SR
    y = np.zeros(sr * 2)
    start = 512 * 20 + 2                                            # an onset a couple samples past a hop boundary
    y[start:start + 4000] = np.sin(2 * np.pi * 440 * np.arange(4000) / sr)
    assert TC.active_start(y, sr) == pytest.approx(0.44117913832199546, abs=1e-9)


def _mixed_recording(seed):
    """Noisy synthetic recording: bursts of random loudness and pitch, 0.08-0.5 s apart."""
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 0.02, SR * 12)
    t = 0.4
    while t < 11:
        a = rng.uniform(0.05, 1)
        i = int(t * SR)
        y[i:i + 600] += a * np.hanning(600) * np.sin(2 * np.pi * rng.uniform(200, 2000) * np.arange(600) / SR)
        t += rng.choice([0.08, 0.2, 0.35, 0.5])
    return y


def test_onset_peaks_exact_result_on_a_noisy_mixed_recording():
    # pins the onset-strength smoothing/normalisation, the prominence and the minimum peak distance
    pk = TC.onset_peaks(_mixed_recording(2))
    assert len(pk) == 37
    assert float(pk.sum()) == pytest.approx(226.871, abs=1e-3)
    assert [round(float(x), 4) for x in pk[:4]] == [0.058, 0.418, 0.6966, 0.9288]
    pk = TC.onset_peaks(_mixed_recording(5))
    assert len(pk) == 33
    assert float(pk.sum()) == pytest.approx(199.134, abs=1e-3)
    pk = TC.onset_peaks(_mixed_recording(2), 11025)               # the declared sr reaches librosa and the frame grid
    assert len(pk) == 54
    assert float(pk.sum()) == pytest.approx(624.013, abs=1e-3)


def test_best_shift_search_range_ends_before_the_next_step_beyond_max_shift():
    pk = np.arange(0.0, 20.0, 1.0)
    times = list(pk - 0.26)                                         # would match one step beyond max_shift
    assert TC.best_shift(pk, times, tol=0.005) == (-0.25, 0, 0)


def test_best_shift_returns_the_shift_rounded_to_three_decimals():
    pk = np.array([0.0, 10.0])
    assert TC.best_shift(pk, [-0.0004], tol=0.0002, max_shift=0.0012, step=0.0004) == (0.0, 100, 0)


def test_best_shift_offset_exactly_at_tol_is_no_hit_with_an_exact_zero_shift():
    pk = np.array([0.0, 10.0])
    assert TC.best_shift(pk, [0.5], tol=0.5, max_shift=0, step=1) == (0.0, 0, 0)


def test_active_start_needs_the_rms_strictly_above_the_threshold():
    y = np.zeros(SR)
    y[SR // 2:SR // 2 + 2048] = 1.0
    assert TC.active_start(y, thr=1.0) == 0.0                       # nothing is strictly above the maximum itself
