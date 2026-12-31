"""Mutation tests for tap_check._click (synthetic click synthesis)."""
import numpy as np

import tap_check as TCK


def expected(sr, i0, m, freq, amp, decay, n):
    out = np.zeros(n)
    k = np.arange(m) / sr
    out[i0:i0 + m] = amp * np.sin(2 * np.pi * freq * k) * np.exp(-k * decay)
    return out


def test_click_exact_waveform_defaults():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, 0.02, 100, 0.5)            # dur 0.03 -> 30 samples at 20, decay 120
    assert np.allclose(out, expected(sr, 20, 30, 100, 0.5, 120, 100))
    assert not out[:20].any()
    assert not out[50:].any()


def test_click_explicit_params_and_accumulation():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, 0.01, 60, 0.8, dur=0.02, decay=50)
    TCK._click(out, sr, 0.01, 60, 0.8, dur=0.02, decay=50)      # adds up
    assert np.allclose(out, 2 * expected(sr, 10, 20, 60, 0.8, 50, 100))
    assert out[10] == 0
    assert out[12] > 0


def test_click_bounds():
    sr = 1000
    out = np.zeros(100)
    TCK._click(out, sr, -0.001, 100, 1.0)                        # negative start: skipped
    TCK._click(out, sr, 0.07, 100, 1.0)                          # i0+m == 100 == len: skipped
    TCK._click(out, sr, 0.5, 100, 1.0)                           # far outside
    assert not out.any()
    TCK._click(out, sr, 0.0, 100, 1.0)                           # i0 == 0 is allowed
    assert out[1:30].any()
    out2 = np.zeros(101)
    TCK._click(out2, sr, 0.07, 100, 1.0)                         # i0+m == 100 < 101: drawn
    assert out2[70:100].any()


# ------------------------------------------------------------------ _render_verse_check / _note_span

ROWS = [
    {'computed_start_s': 0.10, 'raw_marker_s': 0.15, 'computed_end_s': 0.30, 'note_times': [0.10, 0.20, 0.25]},
    {'computed_start_s': 0.40, 'raw_marker_s': 0.43, 'computed_end_s': 0.50, 'note_times': [0.40]},
]


def reference_clicks(n, off, sr=1000):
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


def test_build_audio_windows_and_encoding(tmp_path, monkeypatch):
    calls, enc = [], []
    monkeypatch.setattr(TCK, '_render_verse_check',
                        lambda y, sr, rows, lo, hi: calls.append((rows, lo, hi)) or np.zeros(4))
    monkeypatch.setattr(TCK, '_render_verse_parts', lambda y, sr, rows: (np.zeros(4), np.zeros(4)))
    monkeypatch.setattr(TCK.AUD, 'encode', lambda p, a, sr, fmt: enc.append((p.name, fmt)))

    def row(raw, end):
        return dict(raw_marker_s=raw, computed_end_s=end)
    r1, r2, r3, r4, r5 = row(10.0, 20.0), row(21.0, 30.0), row(31.0, 35.0), row(40.0, 50.0), row(51.0, 60.0)
    report = dict(verses={'1': [r1, r2, r3], '2': [r4, r5]})
    TCK._build_audio(7, np.zeros(4), 100, report, tmp_path)
    assert [(c[1], c[2]) for c in calls] == [(8.0, 38.0), (38.0, 63.0), (8.0, 63.0)]
    assert calls[2][0] == [r1, r2, r3, r4, r5]
    names = [n for n, _ in enc]
    assert names == ['007_check_v1.mp3', '007_check_lead_v1.mp3', '007_check_bass_v1.mp3',
                     '007_check_v2.mp3', '007_check_lead_v2.mp3', '007_check_bass_v2.mp3',
                     '007_check_full.mp3', '007_check_lead_full.mp3', '007_check_bass_full.mp3']
    assert {f for _, f in enc} == {'mp3'}
