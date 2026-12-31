"""Mutation-killing tests for tools/make_calibration.py (step 83): exact MIDI messages, ordering and boundaries."""
import mido
import numpy as np
import pytest
import soundfile as sf

import make_calibration as MC


def ev(t, kind, a=60, b=0, chan=0, track='m'):
    return MC.Event(t, kind, chan, a, b, track)


def test_bars_boundary_message_and_flat_roots():
    assert MC._bars('C4:1e-9', 0) == [['C4:1e-9']]                 # a difference of exactly 1e-9 is still fine
    with pytest.raises(ValueError) as exc:
        MC._bars('C4:1 D4:2', 2)
    assert str(exc.value).endswith(': C4:1 D4:2')
    assert MC.chord_tones('B#') == (0, [0, 4, 7])
    assert MC.chord_tones('Cb')[0] == 11


def test_track_orders_note_offs_first_at_the_same_tick():
    on = mido.Message('note_on', note=60, velocity=80)
    off = mido.Message('note_off', note=62, velocity=0)
    for events in ([(10, on), (10, off)], [(10, off), (10, on)]):
        tr = MC._track('x', events)
        assert [m.type for m in tr] == ['track_name', 'note_off', 'note_on']
        assert [m.time for m in tr] == [0, 10, 0]


def test_make_midi_exact_messages():
    parts = [MC.Part('mel', 3, 40, 99, [(0, 0.001, 60, 100), (1, 1, 62, 90)])]
    mid = MC.make_midi(parts, (6, 8), 90)
    assert mid.type == 1
    assert mid.ticks_per_beat == MC.TPB
    cond = list(mid.tracks[0])
    ts = [m for m in cond if m.type == 'time_signature'][0]
    st = [m for m in cond if m.type == 'set_tempo'][0]
    assert (ts.numerator, ts.denominator, ts.time) == (6, 8, 0)
    assert (st.tempo, st.time) == (mido.bpm2tempo(90), 0)
    tr = list(mid.tracks[1])
    pc = [m for m in tr if m.type == 'program_change'][0]
    cc = [m for m in tr if m.type == 'control_change'][0]
    assert (pc.channel, pc.program, pc.time) == (3, 40, 0)
    assert (cc.channel, cc.control, cc.value, cc.time) == (3, 7, 99, 0)
    ons = [m for m in tr if m.type == 'note_on']
    offs = [m for m in tr if m.type == 'note_off']
    assert [(m.channel, m.note, m.velocity) for m in ons] == [(3, 60, 100), (3, 62, 90)]
    assert [(m.channel, m.note, m.velocity) for m in offs] == [(3, 60, 0), (3, 62, 0)]
    abs_t, t = [], 0
    for m in tr:
        t += m.time
        abs_t.append((m.type, t))
    assert ('program_change', 0) in abs_t
    assert ('control_change', 0) in abs_t
    assert ('note_off', 1) in abs_t                              # a tiny note still ends one tick after its start
    assert ('note_off', round(1.95 * MC.TPB)) in abs_t


def test_tempo_map_accumulates_over_several_changes():
    mid = mido.MidiFile(ticks_per_beat=480)
    mid.tracks.append(mido.MidiTrack([
        mido.MetaMessage('track_name', name='c', time=480),
        mido.MetaMessage('set_tempo', tempo=1000000, time=480),      # tick 960
        mido.MetaMessage('set_tempo', tempo=250000, time=480)]))     # tick 1440
    to_s = MC.tempo_map(mid)
    assert to_s(480) == pytest.approx(0.5)
    assert to_s(960) == pytest.approx(1.0)
    assert to_s(1440) == pytest.approx(2.0)
    assert to_s(1920) == pytest.approx(2.25)


def test_timeline_velocity_one_values_and_order_at_the_same_tick():
    mid = mido.MidiFile(ticks_per_beat=100)
    mid.tracks.append(mido.MidiTrack([
        mido.MetaMessage('track_name', name='x'),
        mido.Message('note_on', channel=1, note=60, velocity=1, time=0),
        mido.Message('control_change', channel=1, control=7, value=50, time=0),
        mido.Message('program_change', channel=1, program=9, time=0),
        mido.Message('note_off', channel=1, note=61, velocity=0, time=0)]))
    got = MC.timeline(mid)
    assert [(e.kind, e.chan, e.a, e.b) for e in got] == [
        ('off', 1, 61, 0), ('prog', 1, 9, 0), ('cc', 1, 7, 50), ('on', 1, 60, 1)]


def test_excerpt_boundaries_and_forced_note_off_fields():
    events = [ev(0.0, 'on', 64, 80, chan=2), ev(1.0, 'prog', 5, chan=2), ev(1.0, 'cc', 7, 90, chan=2),
              ev(3.0, 'prog', 6, chan=2), ev(3.0, 'cc', 7, 10, chan=2), ev(3.0, 'on', 70, 80, chan=2)]
    events = [ev(1.0, 'on', 64, 80, chan=2)] + events[1:3] + events[3:]
    got = MC.excerpt(events, 1.0, 3.0)
    assert [(e.t, e.kind, e.a) for e in got] == [
        (1.0, 'prog', 5), (1.0, 'cc', 7), (1.0, 'on', 64), (3.0, 'off', 64)]
    assert got[-1] == MC.Event(3.0, 'off', 2, 64, 0, '')


def test_merge_onsets_keeps_a_time_exactly_merge_s_later():
    assert MC.merge_onsets([0.0, 0.5, 0.75], 0.5) == [0.0, 0.5]


def test_prepared_bar_range_start_and_end():
    parts = [MC.Part('mel', 0, 0, 100, [(0, 1, 60, 100), (4, 1, 62, 100), (8, 1, 64, 100)])]
    mid = MC.make_midi(parts, (4, 4), 120)
    got = MC.prepared(mid, bars=(1, 2))
    assert [e.a for e in got if e.kind == 'on'] == [60, 62]


# --------------------------------------------------------------------------- step 84: rendering, beeps, self-checks

class RecSynth:
    """Records the sample rate, the program_select arguments and every generate_simple length."""

    def __init__(self, sr):
        self.sr, self.selects, self.gens = sr, [], []

    def sfload(self, path):
        return 3

    def program_select(self, ch, sfid, bank, preset, is_drums=False):
        self.selects.append((ch, sfid, bank, preset, is_drums))

    def generate_simple(self, k):
        self.gens.append(k)
        return memoryview(np.zeros(2 * k, np.float32).tobytes())

    def noteon(self, ch, key, vel):
        pass

    def noteoff(self, ch, key):
        pass


def test_render_synth_rate_programs_length_and_no_empty_generate():
    made = []

    def make(sr):
        made.append(RecSynth(sr))
        return made[-1]
    events = [ev(0.0, 'on', 60, 80), ev(0.01, 'on', 61, 80), ev(0.01, 'off', 60), ev(0.03, 'off', 61)]
    y = MC.render(events, 'x.sf2', sr=1000, tail_s=0.01, make_synth=make)
    s = made[0]
    assert s.sr == 1000
    assert s.selects == [(ch, 3, 0, 0, ch == MC.DRUMS) for ch in range(16)]
    assert len(y) == 40                                            # last event (0.03) + tail, not the one before it
    assert s.gens == [10, 20, 10]                                  # no zero-length generate at a repeated sample
    assert 0 not in s.gens


def test_morse_start_rounding_is_to_the_millisecond():
    beeps = MC.morse_beeps(unit=0.00025, repeats=1, lead_s=0.0)
    assert beeps[1][0] == round(2 * 0.00025, 3)
    assert beeps[1][0] * 1000 == round(beeps[1][0] * 1000)


def test_beep_defaults_dtype_and_audio_mixing():
    b = MC.beep()
    assert len(b) == round(0.15 * MC.SR)
    assert b.dtype == np.float32
    sr = 8000
    one = MC.beep_audio([(0.01, 0.05)], sr=sr, tail_s=0.02)
    assert one.dtype == np.float32
    assert len(one) == round(0.08 * sr)
    assert np.allclose(one[80:80 + 400], MC.beep(sr, 0.05))        # a positive copy of the beep, of its own length
    assert not one[80 + 400:].any()                                # nothing of a default 0.15 s beep after it
    two = MC.beep_audio([(0.0, 0.05), (0.01, 0.05)], sr=sr, tail_s=0.0)
    expect = np.zeros(len(two), np.float32)
    expect[:400] += MC.beep(sr, 0.05)
    expect[80:480] += MC.beep(sr, 0.05)
    assert np.allclose(two, expect)                                # overlapping beeps add up


def test_normalise_and_decode_dtype(tmp_path):
    out = MC.normalise(np.array([0.1, -0.2], np.float64))
    assert out.dtype == np.float32
    assert out[1] == pytest.approx(-MC.PEAK)
    assert MC.normalise(np.zeros(3)).dtype == np.float32
    sf.write(str(tmp_path / 'a.wav'), np.zeros(100, np.float32), MC.SR, subtype='PCM_16')
    assert MC.decode(tmp_path / 'a.wav').dtype == np.float32


def test_lag_s_window_and_limit():
    sr, rng = 1000, np.random.default_rng(1)
    a = rng.standard_normal(12000)
    a[:900] *= 100                                                  # before start_s
    a[10900:11900] *= 100                                           # after the 10 s span
    b = np.zeros_like(a)
    b[3:] = a[:-3]
    b[:900] = a[:900]                                               # lag 0 outside the window
    b[10900:11900] = a[10900:11900]
    assert MC.lag_s(a, b, sr=sr) == pytest.approx(0.003)
    c = rng.standard_normal(3000)
    d = np.zeros_like(c)
    d[50:] = c[:-50]
    assert MC.lag_s(c, d, sr=sr, start_s=0.0, span_s=3.0) == pytest.approx(0.05)    # exactly max_s is allowed
    e = np.zeros_like(c)
    e[80:] = c[:-80]
    assert abs(MC.lag_s(c, e, sr=sr, start_s=0.0, span_s=3.0)) <= 0.05              # beyond max_s is not found


def test_click_errors_window_start_and_threshold():
    sr = 1000
    y = np.zeros(100)
    y[0] = 1.0
    assert MC.click_errors(y, [0.01], sr=sr)[0] == pytest.approx(-0.01)             # window clipped at sample 0
    y = np.zeros(100)
    y[31], y[32] = 0.5, 1.0
    assert MC.click_errors(y, [0.05], sr=sr, rel=0.5)[0] == pytest.approx(0.031 - 0.05)   # >= rel * peak counts
    y = np.zeros(100)
    y[31], y[32] = 0.5, 2.0
    assert MC.click_errors(y, [0.05], sr=sr, rel=0.5)[0] == pytest.approx(0.032 - 0.05)   # rel * peak, not rel / peak


def test_onset_median_is_backtracked():
    sr = MC.SR
    y = np.zeros(sr * 2, np.float32)
    k = np.arange(int(0.2 * sr)) / sr
    y[sr:sr + len(k)] = np.minimum(1, k / 0.03) * np.cos(2 * np.pi * 700 * k)       # a slow attack
    assert MC.onset_median_s(y, [1.0]) < 0.003                                       # backtracked: 1.4 ms, else 7 ms
