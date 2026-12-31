"""Mutation tests for tap_check._render_verse_parts (step 36)."""
import numpy as np

import tap_check as TCK


def _rows3():
    return [
        {'computed_start_s': 4.0, 'computed_end_s': 6.0, 'note_times': [4.0, 5.0],
         'notes': [{'pitches': [60, 64]}, {'pitches': [62]}]},
        {'computed_start_s': 6.5, 'computed_end_s': 8.0, 'note_times': [6.5],
         'notes': [{'pitches': [55, 67]}]},
        {'computed_start_s': 9.0, 'computed_end_s': 11.0, 'note_times': [9.0],
         'notes': [{'pitches': [50]}]},
    ]


def test_render_verse_parts_tone_calls(monkeypatch):
    calls = []

    def fake(out, sr, t0, dur, midi, amp, decay, **kw):
        calls.append((len(out), sr, round(t0, 6), round(dur, 6), midi, amp, decay, kw))

    monkeypatch.setattr(TCK.AUD, '_tone', fake)
    TCK._render_verse_parts(np.zeros(5000), 100, _rows3())
    n = 1100                                  # (11 + 2.5) - (4 - 1.5) seconds at 100 Hz
    lead_kw = dict(harm=(1.0, 0.45, 0.25))
    bass_kw = dict(harm=(1.0, 0.35))
    spans = [(1.5, 1.0, 60, 64), (2.5, 1.5, 62, 62), (4.0, 2.5, 55, 67), (6.5, 2.0, 50, 50)]
    expect = []
    for t0, dur, lo, hi in spans:
        expect.append((n, 100, t0, dur, hi, 0.22, 1.1, lead_kw))
        expect.append((n, 100, t0, dur, lo - 12, 0.28, 1.6, bass_kw))
    assert calls == expect


def _render(monkeypatch, y, start, lead_peak=0.0):
    def fake(out, sr, t0, dur, midi, amp, decay, **kw):
        if amp == 0.22:
            out[0] += lead_peak
    monkeypatch.setattr(TCK.AUD, '_tone', fake)
    rows = [{'computed_start_s': start, 'computed_end_s': start + 1.0, 'note_times': [start],
             'notes': [{'pitches': [60]}]}]
    return TCK._render_verse_parts(y, 100, rows)       # n = 500 samples


def test_render_verse_parts_mix_window_and_levels(monkeypatch):
    y = 0.1 * np.sin(np.arange(2000) * 0.37)
    n = 500
    # quiet: no normalisation, exact 0.65 * recording slice from t_lo = 1.5 s
    lead, bass = _render(monkeypatch, y, 3.0)
    assert np.allclose(lead, 0.65 * y[150:150 + n])
    assert np.allclose(bass, lead)
    # recording ends exactly with the window: nothing padded
    lead, _ = _render(monkeypatch, y[:150 + n], 3.0)
    assert len(lead) == n
    assert np.allclose(lead, 0.65 * y[150:150 + n])
    # recording too short: zero padded
    lead, _ = _render(monkeypatch, y[:300], 3.0)
    assert np.allclose(lead[:150], 0.65 * y[150:300])
    assert not lead[150:].any()
    # window starts before the recording (t_lo < 0): starts at sample 0
    lead, _ = _render(monkeypatch, y, 1.0)
    assert np.allclose(lead, 0.65 * y[:n])
    # loud lead part: sum normalised to a 0.98 peak, bass part untouched
    lead, bass = _render(monkeypatch, y, 3.0, lead_peak=3.0)
    m = 0.65 * y[150:150 + n]
    m[0] += 3.0
    assert np.allclose(lead, m / (np.abs(m).max() / 0.98))
    assert np.isclose(np.abs(lead).max(), 0.98)
    assert np.allclose(bass, 0.65 * y[150:150 + n])
