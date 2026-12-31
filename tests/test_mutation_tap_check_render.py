"""Mutation tests for tap_check._render_verse_check and _note_span."""
import numpy as np

import tap_check as TCK


ROWS = [
    {'computed_start_s': 0.10, 'raw_marker_s': 0.15, 'computed_end_s': 0.30, 'note_times': [0.10, 0.20, 0.25]},
    {'computed_start_s': 0.40, 'raw_marker_s': 0.43, 'computed_end_s': 0.50, 'note_times': [0.40]},
]


def reference_clicks(n, off, sr=1000):  # sr must not alias the 1500/2000 Hz tones to silence
    out = np.zeros(n)
    for r in ROWS:
        TCK._click(out, sr, r['computed_start_s'] - off, 1500, 0.9, dur=0.05, decay=80)
        TCK._click(out, sr, r['raw_marker_s'] - off, 900, 0.5, dur=0.04, decay=100)
        TCK._click(out, sr, r['computed_end_s'] - off, 2000, 0.5, dur=0.05, decay=90)
        for t in r['note_times'][1:]:
            TCK._click(out, sr, t - off, 2600, 0.18, dur=0.015, decay=250)
    return out


def test_render_verse_check_exact_mix_with_offset():
    sr = 1000
    y = 0.01 * np.sin(np.arange(1000) * 0.3)
    got = TCK._render_verse_check(y, sr, ROWS, 0.05, 0.65)
    seg = y[50:650]
    exp = 0.75 * seg + reference_clicks(len(seg), 0.05)
    assert np.abs(exp).max() < 0.98                     # no normalisation: output is the mix itself
    assert np.allclose(got, exp)


def test_render_verse_check_from_zero_keeps_first_sample():
    sr = 1000
    y = np.full(1000, 0.01)
    got = TCK._render_verse_check(y, sr, ROWS, 0.0, 0.6)
    assert len(got) == 600
    assert np.allclose(got, 0.75 * y[:600] + reference_clicks(600, 0.0))
    assert np.isclose(got[0], 0.0075)


def test_render_verse_check_normalises_loud_mix():
    sr = 1000
    y = np.full(1000, 2.0)
    got = TCK._render_verse_check(y, sr, ROWS, 0.0, 0.6)
    assert np.isclose(np.abs(got).max(), 0.98)
    mix = 0.75 * y[:600] + reference_clicks(600, 0.0)
    assert np.allclose(got, mix * 0.98 / np.abs(mix).max())


def test_note_span_branches():
    rows = [
        {'computed_start_s': 1.0, 'computed_end_s': 2.0, 'note_times': [1.0, 1.3, 1.9]},
        {'computed_start_s': 2.5, 'computed_end_s': 3.0, 'note_times': [2.5, 2.52]},
    ]
    assert TCK._note_span(rows, 0, 0) == (1.0, 1.3)               # next note of the same line
    assert TCK._note_span(rows, 0, 1) == (1.3, 1.9)
    assert TCK._note_span(rows, 0, 2) == (1.9, 2.5)               # last note: until next line start
    t0, t1 = TCK._note_span(rows, 1, 0)                           # too short: minimum length 0.05
    assert t0 == 2.5
    assert np.isclose(t1, 2.55)
    assert TCK._note_span(rows, 1, 1) == (2.52, 3.0)              # last line, last note: line end
    three = rows + [{'computed_start_s': 4.0, 'computed_end_s': 5.0, 'note_times': [4.0]}]
    assert TCK._note_span(three, 0, 2) == (1.9, 2.5)
    assert TCK._note_span(three, 1, 1) == (2.52, 4.0)             # next line, not the previous one
    one = [{'computed_start_s': 1.0, 'computed_end_s': 1.02, 'note_times': [1.0]}]
    t0, t1 = TCK._note_span(one, 0, 0)
    assert t0 == 1.0
    assert np.isclose(t1, 1.05)


def test_render_verse_check_start_end_clicks_audible():
    # at sr=1000 the 1500/2000 Hz clicks alias to exact zeros, so use a rate where they sound
    sr = 16000
    y = np.zeros(16000)
    got = TCK._render_verse_check(y, sr, ROWS, 0.05, 0.65)
    exp = reference_clicks(len(got), 0.05, sr)
    assert np.allclose(got, exp)
    assert np.abs(got).max() > 0.5
