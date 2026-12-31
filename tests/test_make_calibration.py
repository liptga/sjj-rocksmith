import json
from pathlib import Path

import mido
import numpy as np
import pytest
import soundfile as sf

import make_calibration as MC
from sjjrs import taps

SR = MC.SR


# ------------------------------------------------------------------------------------------- note lists

def test_note_names_and_melody_bars():
    assert [MC.midi_number(n) for n in ('C4', 'Bb3', 'F#5', 'C-1')] == [60, 58, 78, 0]
    assert MC.melody('C4:1 r:1 | D4:2', 2) == [(0.0, 1.0, 60), (2.0, 2.0, 62)]
    with pytest.raises(ValueError, match='bar 2 lasts 1.0'):
        MC.melody('C4:2 | D4:1', 2)
    with pytest.raises(ValueError, match='bar 2 is empty'):
        MC.melody('C4:2 | ', 2)
    with pytest.raises(ValueError, match='bad note name'):
        MC.midi_number('H4')


def test_chords_voicings_and_harmony():
    assert MC.chord_tones('Db') == (1, [1, 5, 8])
    assert MC.chord_tones('F#m') == (6, [6, 9, 1])
    assert MC.chord_tones('Ab7') == (8, [8, 0, 3, 6])
    with pytest.raises(ValueError, match='bad chord name'):
        MC.chord_tones('Hmaj')
    assert MC.lowest(0, 61) == 72
    assert MC.lowest(1, 61) == 61
    assert MC.voicing('C', 60) == [60, 64, 67]
    assert MC.voicing('G', 60) == [62, 67, 71]
    assert MC.harmony('C | F:1 G:1', 2) == [(0.0, 2.0, 'C'), (2.0, 1.0, 'F'), (3.0, 1.0, 'G')]


# ------------------------------------------------------------------------------------------- MIDI

def small_midi():
    parts = [MC.Part('melody', 0, 69, 110, [(0, 1, 60, 100), (1, 1, 62, 100), (2, 2, 64, 90)]),
             MC.Part('drums', MC.DRUMS, 0, 100, [(0, 0.25, 38, 100)])]
    return MC.make_midi(parts, (2, 4), 120, tempos=[(2, 60)])


def test_make_midi_writes_tracks_programs_and_tempo_map(tmp_path):
    path = tmp_path / 'm.mid'
    small_midi().save(str(path))
    mid = mido.MidiFile(str(path))
    assert [t.name for t in mid.tracks] == ['conductor', 'melody', 'drums']
    ev = MC.timeline(mid)
    on = [(round(e.t, 6), e.a) for e in ev if e.kind == 'on' and e.track == 'melody']
    assert on == [(0.0, 60), (0.5, 62), (1.0, 64)]                 # 120 bpm, then 60 bpm from the third quarter
    off = [round(e.t, 4) for e in ev if e.kind == 'off' and e.track == 'melody']
    assert off == [0.475, 0.975, 2.9]                               # gate 0.95; the last note at 60 bpm
    assert ('prog', 0, 69) in {(e.kind, e.chan, e.a) for e in ev}
    assert not [e for e in ev if e.kind == 'prog' and e.chan == MC.DRUMS]
    assert {(e.chan, e.a, e.b) for e in ev if e.kind == 'cc'} == {(0, 7, 110), (MC.DRUMS, 7, 100)}
    assert MC.bar_seconds(mid, 1) == 0
    assert MC.bar_seconds(mid, 2) == pytest.approx(1.0)
    assert MC.bar_seconds(mid, 3) == pytest.approx(3.0)


def test_timeline_reads_zero_velocity_note_ons_and_defaults():
    mid = mido.MidiFile(ticks_per_beat=100)
    tr = mido.MidiTrack([mido.MetaMessage('track_name', name='x'),
                         mido.Message('note_on', note=60, velocity=80, time=0),
                         mido.Message('pitchwheel', pitch=10, time=50),
                         mido.Message('note_on', note=60, velocity=0, time=50)])
    mid.tracks.append(tr)
    ev = MC.timeline(mid)
    assert [(e.kind, e.t) for e in ev] == [('on', 0.0), ('off', 0.5)]  # 120 bpm without a tempo event
    assert MC.bar_seconds(mid, 2) == pytest.approx(2.0)                # 4/4 without a time signature


def ev(t, kind, a=60, b=0, chan=0, track='m'):
    return MC.Event(t, kind, chan, a, b, track)


def test_excerpt_cuts_notes_and_keeps_the_sound():
    events = [ev(0.0, 'prog', 5), ev(0.0, 'cc', 7, 90), ev(0.0, 'on', 50, 80), ev(1.5, 'off', 50),
              ev(1.0, 'on', 60, 80), ev(2.0, 'off', 60), ev(2.5, 'on', 62, 80), ev(3.5, 'off', 62),
              ev(2.8, 'on', 64, 80), ev(4.0, 'on', 65, 80), ev(4.5, 'off', 65)]
    got = MC.excerpt(sorted(events, key=lambda e: e.t), 1.0, 3.0)
    assert [(e.t, e.kind, e.a) for e in got] == [
        (1.0, 'prog', 5), (1.0, 'cc', 7), (1.0, 'on', 60), (2.0, 'off', 60), (2.5, 'on', 62), (2.8, 'on', 64),
        (3.0, 'off', 62), (3.0, 'off', 64)]                      # 50 began before, 65 after; 64 has no off: cut


def test_lead_in_merge_and_reference():
    events = [ev(0.0, 'prog', 5), ev(2.0, 'on', 60, 80), ev(2.01, 'on', 64, 80, track='acc'), ev(2.5, 'off')]
    shifted = MC.lead_in(events)
    assert [e.t for e in shifted] == [0.0, 1.0, pytest.approx(1.01), 1.5]
    assert MC.merge_onsets([1.0, 1.03, 1.06, 1.2, 0.5]) == [0.5, 1.0, 1.06, 1.2]
    mel = [ev(1.0, 'on'), ev(1.02, 'on', 64), ev(1.5004, 'on'), ev(1.2, 'on', track='acc')]
    assert MC.reference(mel, 'm') == [1.0, 1.5]


def test_prepared_cuts_a_bar_range():
    mid = small_midi()
    full = MC.prepared(mid)
    assert min(e.t for e in full if e.kind == 'on') == MC.LEAD_S
    second_bar = MC.prepared(mid, bars=(2, 2))
    on = [round(e.t, 6) for e in second_bar if e.kind == 'on']
    assert on == [MC.LEAD_S]                                      # only the third note starts in bar 2


# ------------------------------------------------------------------------------------------- rendering

class FakeSynth:
    """Outputs, on both channels, the number of note-ons so far - so where an event was applied is visible."""

    def __init__(self, sr):
        self.sr, self.ons, self.calls = sr, 0, []

    def sfload(self, path):
        self.calls.append(('sfload', path))
        return 7

    def program_select(self, ch, sfid, bank, preset, is_drums=False):
        self.calls.append(('select', ch, sfid, is_drums))

    def generate_simple(self, k):
        return memoryview(np.full(2 * k, self.ons, np.float32).tobytes())

    def noteon(self, ch, key, vel):
        self.ons += 1
        self.calls.append(('on', ch, key, vel))

    def noteoff(self, ch, key):
        self.calls.append(('off', ch, key))

    def program_change(self, ch, prog, is_drums=False):
        self.calls.append(('prog', ch, prog, is_drums))

    def control_change(self, ch, cc, val):
        self.calls.append(('cc', ch, cc, val))


def test_render_applies_every_event_at_its_sample():
    synths = []

    def make(sr):
        synths.append(FakeSynth(sr))
        return synths[-1]
    events = [ev(0.0, 'prog', 5), ev(0.0, 'cc', 7, 90), ev(0.0, 'on', 60, 80), ev(0.01, 'on', 38, 90, chan=9),
              ev(0.02, 'off', 60), ev(0.02, 'prog', 1, chan=9)]
    y = MC.render(events, Path('x.sf2'), sr=1000, tail_s=0.005, make_synth=make)
    s = synths[0]
    assert s.calls[0] == ('sfload', 'x.sf2')
    assert ('select', 9, 7, True) in s.calls
    assert ('select', 0, 7, False) in s.calls
    assert s.calls[17:] == [('prog', 0, 5, False), ('cc', 0, 7, 90), ('on', 0, 60, 80), ('on', 9, 38, 90),
                            ('off', 0, 60), ('prog', 9, 1, True)]
    assert len(y) == 25
    assert y.dtype == np.float32
    assert list(y[[0, 9, 10, 24]]) == [1, 1, 2, 2]


def click_audio(times, sr=SR, tail_s=2.0):
    """Test helper: a 40 ms woodblock-like click (two decaying partials, full amplitude from the first sample, so a
    sample-sharp onset) at every time."""
    k = np.arange(int(0.04 * sr)) / sr
    click = (0.7 * np.cos(2 * np.pi * 1200 * k) * np.exp(-k / 0.008)
             + 0.3 * np.cos(2 * np.pi * 2900 * k) * np.exp(-k / 0.004)).astype(np.float32)
    out = np.zeros(int(round((max(times) + tail_s) * sr)), np.float32)
    for t in times:
        i = int(round(t * sr))
        out[i:i + len(click)] += click[:len(out) - i]
    return out


def test_morse_sos_timing():
    beeps = MC.morse_beeps(repeats=2)
    u = MC.MORSE_UNIT_S
    assert len(beeps) == 18
    assert beeps[0] == (MC.LEAD_S, u)
    # S = three dots (a unit apart), three units, O = three dashes, three units, S; then seven units to the next SOS
    assert [t for t, _ in beeps[:9]] == pytest.approx([1.0, 1.3, 1.6, 2.2, 2.8, 3.4, 4.3, 4.6, 4.9])
    assert [d for _, d in beeps[:9]] == pytest.approx([u] * 3 + [3 * u] * 3 + [u] * 3)
    assert beeps[9][0] == pytest.approx(MC.LEAD_S + 34 * u)                     # one SOS plus the word gap = 34 units
    assert all(t == round(t, 3) for t, _ in beeps)                              # the millisecond of the tap files
    assert len(MC.morse_beeps()) == 9 * MC.MORSE_REPEATS


def test_beep_audio_reference_and_normalise():
    b = MC.beep(length_s=0.15)
    assert len(b) == int(0.15 * SR)
    assert b[0] == 0
    assert np.abs(b).max() <= 0.8
    assert abs(b[-1]) < 0.01
    assert b[int(0.001 * SR) + 1] == pytest.approx(0.8 * np.cos(2 * np.pi * MC.MORSE_HZ * (int(0.001 * SR) + 1) / SR),
                                                    abs=0.01)                            # full level after 1 ms
    y = MC.beep_audio([(1.0, 0.15), (1.5, 0.45)])
    assert len(y) == int(round((1.95 + MC.TAIL_S) * SR))
    assert y[SR - 1] == 0
    assert np.abs(y[SR + 100:SR + 6000]).max() > 0.7
    assert np.abs(y[int(1.3 * SR):int(1.4 * SR)]).max() == 0                  # silent between the beeps
    assert np.abs(MC.normalise(y)).max() == pytest.approx(MC.PEAK)
    assert MC.normalise(np.zeros(3)).dtype == np.float32


NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def melody_names(mid):
    """The note names of the 'melody' track of a MIDI file, in order."""
    return [NAMES[m.note % 12] + str(m.note // 12 - 1) for tr in mid.tracks if tr.name == 'melody'
            for m in tr if m.type == 'note_on' and m.velocity > 0]


def test_elise_is_the_known_theme_three_times():
    names = melody_names(MC.elise())
    theme = ('E5 D#5 E5 D#5 E5 B4 D5 C5 A4 C4 E4 A4 B4 E4 G#4 B4 C5 E4 E5 D#5 E5 D#5 E5 B4 D5 C5 A4 C4 E4 A4 B4 E4 C5 B4 '
             'A4').split()
    assert len(names) == 105
    assert names[:35] == theme
    assert names[35:70] == theme
    assert names[70:] == theme   # three rounds


def test_elise_tracks_programs_volumes_voicings_meter_and_tempo():
    mid = MC.elise()
    tracks = {t.name: t for t in mid.tracks}
    assert [t.name for t in mid.tracks] == ['conductor', 'melody', 'strings', 'contrabass']
    cond = tracks['conductor']
    ts = [m for m in cond if m.type == 'time_signature'][0]
    assert (ts.numerator, ts.denominator) == (3, 8)
    assert [m.tempo for m in cond if m.type == 'set_tempo'] == [round(60_000_000 / 64)]

    def info(name):
        tr = tracks[name]
        prog = [m for m in tr if m.type == 'program_change']
        vol = [m for m in tr if m.type == 'control_change' and m.control == 7]
        ons = [m for m in tr if m.type == 'note_on' and m.velocity > 0]
        return prog[0].channel, prog[0].program, vol[0].value, ons
    ch, prog, vol, ons = info('melody')
    assert (ch, prog, vol) == (0, 71, 118)
    assert {m.velocity for m in ons} == {90}
    ch, prog, vol, ons = info('strings')
    assert (ch, prog, vol) == (1, 49, 70)
    assert {m.velocity for m in ons} == {52}
    assert [m.note for m in ons[:3]] == [52, 57, 60]          # Am, each tone at its lowest key >= 52
    assert [m.note for m in ons[-3:]] == [52, 57, 60]
    assert any(m.note == 56 for m in ons)                        # E7: G# at 56
    ch, prog, vol, ons = info('contrabass')
    assert (ch, prog, vol) == (2, 43, 80)
    assert {m.velocity for m in ons} == {60}
    assert [m.note for m in ons[:3]] == [45, 45, 40]          # A, A, E (lowest key >= 34)


def test_ode_to_joy_is_the_known_theme_in_f_major():
    names = melody_names(MC.ode())
    line1 = 'A4 A4 A#4 C5 C5 A#4 A4 G4 F4 F4 G4 A4 A4 G4 G4'.split()                  # in C major: E E F G G F E D C C D E E D D
    line2 = 'A4 A4 A#4 C5 C5 A#4 A4 G4 F4 F4 G4 A4 G4 F4 F4'.split()                  # the same, but the line ends E D C C
    line3 = 'G4 G4 A4 F4 G4 A4 A#4 A4 F4 G4 A4 A#4 A4 G4 F4 G4 C4'.split()            # D D E C D E F E C D E F E D C D G
    assert len(names) == 62
    assert names[:15] == line1
    assert names[15:30] == line2
    assert names[30:47] == line3
    assert names[47:] == line2


def track_notes(mid, name):
    """[(on_tick, off_tick, key, velocity)] of a track, sorted, from the absolute message times."""
    tr = [t for t in mid.tracks if t.name == name][0]
    tick, open_, out = 0, {}, []
    for m in tr:
        tick += m.time
        if m.type == 'note_on' and m.velocity > 0:
            open_.setdefault(m.note, []).append((tick, m.velocity))
        elif m.type in ('note_off', 'note_on'):
            t0, vel = open_[m.note].pop(0)
            out.append((t0, tick, m.note, vel))
    return sorted(out)


def expected_notes(notes):
    """The ticks make_midi gives (start_q, dur_q, key, vel) notes: gate 0.95, at least one tick long."""
    tpb = MC.TPB
    return sorted((round(q * tpb), max(round(q * tpb) + 1, round((q + 0.95 * d) * tpb)), k, v) for q, d, k, v in notes)


def test_ode_accompaniment_drums_and_track_set_up_exactly():
    mid = MC.ode()
    assert [t.name for t in mid.tracks] == ['conductor', 'melody', 'horns', 'tuba', 'drums']
    cond = mid.tracks[0]
    ts = [m for m in cond if m.type == 'time_signature'][0]
    assert (ts.numerator, ts.denominator) == (4, 4)
    assert [m.tempo for m in cond if m.type == 'set_tempo'] == [round(60_000_000 / 104)]
    info = {}
    for tr in mid.tracks[1:]:
        prog = [m for m in tr if m.type == 'program_change']
        vol = [m for m in tr if m.type == 'control_change' and m.control == 7]
        chans = {m.channel for m in tr if m.type == 'note_on'}
        info[tr.name] = (prog[0].program if prog else None, vol[0].value, chans)
    assert info == {'melody': (56, 118, {0}), 'horns': (60, 70, {1}), 'tuba': (58, 92, {2}),
                    'drums': (None, 100, {MC.DRUMS})}
    assert {n[3] for n in track_notes(mid, 'melody')} == {110}

    # the chord of every beat of the 16 bars
    bars = ['F', 'C7', 'F', 'F F C7 C7', 'F', 'C7', 'F', 'C7 F F F',
            'Bb', 'F', 'Bb', 'C7', 'F', 'C7', 'F', 'C7 F F F']
    chord_of = []
    for b in bars:
        toks = b.split()
        chord_of += toks * (4 // len(toks))
    assert len(chord_of) == 64
    pcs = {'F': (5, 0), 'C7': (0, 7), 'Bb': (10, 5)}                  # root, fifth
    voic = {'F': [53, 57, 60], 'C7': [55, 58, 60, 64], 'Bb': [53, 58, 62]}
    tuba, horns = [], []
    for beat, c in enumerate(chord_of):
        if beat % 4 in (0, 2):
            pc = pcs[c][0] if beat % 4 == 0 else pcs[c][1]
            tuba.append((beat, 0.5, 34 + (pc - 34) % 12, 88 if beat % 4 == 0 else 80))
        else:
            horns += [(beat, 0.5, k, 60) for k in voic[c]]
    assert track_notes(mid, 'tuba') == expected_notes(tuba)
    assert track_notes(mid, 'horns') == expected_notes(horns)

    drums = []
    for i in range(16):
        q = i * 4
        drums += [(q, 0.25, 36, 100), (q + 2, 0.25, 36, 92)]
        if i in (0, 8, 15):
            drums.append((q, 1.0, 49, 96))
        if i in (3, 7, 11):
            drums.append((q + 1, 0.25, 38, 110))
            drums += [(q + 2 + j * 0.125, 0.125, 38, 60 + 4 * j) for j in range(16)]
        else:
            drums += [(q + 0.5, 0.25, 38, 70), (q + 1, 0.25, 38, 112), (q + 1.5, 0.25, 38, 72),
                      (q + 2.5, 0.25, 38, 70), (q + 3, 0.25, 38, 108), (q + 3.5, 0.25, 38, 82)]
    assert track_notes(mid, 'drums') == expected_notes(drums)


# ------------------------------------------------------------------------------------------- self-checks

def test_decode_lag_clicks_and_onsets(tmp_path):
    ref = [1.0, 1.4, 1.9, 2.3]
    y = click_audio(ref)
    wav = tmp_path / 'a.wav'
    sf.write(str(wav), y, SR)
    dec = MC.decode(wav)
    assert MC.lag_s(y, dec) == 0
    assert MC.lag_s(y, np.concatenate([np.zeros(10, np.float32), y])) == pytest.approx(10 / SR)
    assert np.abs(MC.click_errors(dec, ref)).max() < 1e-4
    assert MC.click_errors(dec, [r + 0.005 for r in ref]) == pytest.approx(-0.005, abs=1e-4)
    assert MC.onset_median_s(dec, ref) < 0.005
    assert MC.onset_median_s(np.zeros(SR * 3, np.float32), ref) == float('inf')
    sf.write(str(tmp_path / 'b.wav'), y, 22050)
    with pytest.raises(ValueError, match='22050 Hz'):
        MC.decode(tmp_path / 'b.wav')


def test_check_piece_passes_and_fails(tmp_path):
    ref = [1.0, 1.4, 1.9, 2.3, 2.7, 3.0]
    y = click_audio(ref)
    wav = tmp_path / 'a.wav'
    sf.write(str(wav), y, SR)
    click = {'kind': 'beeps', 'percussive': True}
    got = MC.check_piece(click, y, wav, ref)
    assert got['lag_ms'] == 0
    assert got['click_err_ms'] < 0.1
    assert got['onset_median_ms'] < 5
    with pytest.raises(SystemExit, match=r'off the rendered audio'):
        MC.check_piece(click, np.concatenate([np.zeros(200, np.float32), y]), wav, ref)
    late = [r + 0.03 for r in ref]
    with pytest.raises(SystemExit, match='a decoded click starts 20.0 ms off'):   # the edge of the window
        MC.check_piece(click, y, wav, late)
    with pytest.raises(SystemExit, match='median onset distance'):
        MC.check_piece({'kind': 'midi', 'percussive': True}, y, wav, late)
    soft = MC.check_piece({'kind': 'midi', 'percussive': False}, y, wav, late)
    assert soft['onset_median_ms'] > 20
    assert 'click_err_ms' not in soft


def test_beat_scores_with_and_without_the_demucs_venv(tmp_path):
    def result(path, score):
        return {'file': str(path), 'hpss': {'score': score}, 'demucs': {'score': score + 1.04}, 'score': score + 1.04}
    py = tmp_path / 'python.exe'
    py.write_text('')
    calls = []

    def run(cmd, check):
        calls.append(cmd)
        Path(cmd[-1]).write_text(json.dumps([result(Path(cmd[2]), 3.0)]), encoding='utf-8')
    got = MC.beat_scores([tmp_path / 'cal_01_click.mp3'], python=py, run=run)
    assert got == {'cal_01_click': {'hpss': 3.0, 'demucs': 4.0, 'score': 4.0}}
    assert calls[0][:2] == [str(py), str(MC.HERE / 'beat_tightness.py')]
    assert '--method' in calls[0]
    hp = MC.beat_scores([tmp_path / 'x.mp3'], python=tmp_path / 'missing.exe',
                        analyze=lambda p: {'file': str(p), 'hpss': {'score': 12.34}, 'score': 12.34})
    assert hp == {'x': {'hpss': 12.3, 'score': 12.3}}


def test_check_beat():
    MC.check_beat([{'stem': 'a', 'beat': {'score': 10}, 'beat_target': 'soft'},
                   {'stem': 'b', 'beat': {'score': 80}, 'beat_target': 'snappy'}, {'stem': 'c', 'beat': {'score': 50}}])
    with pytest.raises(SystemExit, match='a: beat tightness 20'):
        MC.check_beat([{'stem': 'a', 'beat': {'score': 20}, 'beat_target': 'soft'}])
    with pytest.raises(SystemExit, match='b: beat tightness 60'):
        MC.check_beat([{'stem': 'b', 'beat': {'score': 60}, 'beat_target': 'snappy'}])


# ------------------------------------------------------------------------------------------- build / main

def fake_render(events, soundfont):
    """Clicks at every note-on: the self-checks see sharp onsets exactly at the reference."""
    return click_audio(sorted({round(e.t, 3) for e in events if e.kind == 'on'}))


def fake_beat(paths):
    targets = {p['stem']: p['beat_target'] for p in MC.PIECES}
    score = {'soft': 0.0, 'snappy': 100.0, None: 50.0}
    return {Path(p).stem: {'hpss': score[targets[Path(p).stem]], 'score': score[targets[Path(p).stem]]} for p in paths}


def test_build_writes_the_whole_folder(tmp_path):
    sf2 = tmp_path / 'fake.sf2'
    sf2.write_bytes(b'sf2')
    out = tmp_path / 'cal'
    lines = []
    doc = MC.build(out, sf2, render_fn=fake_render, beat_fn=fake_beat, log=lines.append)
    assert [p['stem'] for p in doc['pieces']] == [p['stem'] for p in MC.PIECES]
    assert doc['soundfont']['sha256'] == MC.sha256(sf2)
    assert json.loads((out / 'calibration.json').read_text(encoding='utf-8')) == doc
    for p in doc['pieces']:
        ref = taps.parse_marks(out / f'{p["stem"]}_marks.txt')
        assert len(ref) == p['n_ref']
        assert ref[0] == MC.LEAD_S
        assert ref == sorted(ref)
        assert (out / f'{p["stem"]}.mp3').exists()
    assert sorted(f.name for f in (out / 'src').iterdir()) == ['cal_02_elise.mid', 'cal_03_ode.mid',
                                                               'cal_04_minuet.mid']
    assert '## cal_03_ode - Ode to Joy' in (out / 'LICENSES.md').read_text(encoding='utf-8')
    assert any('beat tightness' in ln for ln in lines)


def test_main_needs_the_soundfont_and_calls_build(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match='SoundFont missing'):
        MC.main(['--soundfont', str(tmp_path / 'none.sf2')])
    sf2 = tmp_path / 'a.sf2'
    sf2.write_bytes(b'')
    seen = []
    monkeypatch.setattr(MC, 'build', lambda out, soundfont: seen.append((out, soundfont)))
    monkeypatch.setattr(MC, 'write_vectors', lambda out: seen.append(out))
    assert MC.main(['--soundfont', str(sf2), '--out', str(tmp_path / 'o')]) == 0
    assert seen == [(tmp_path / 'o', sf2), tmp_path / 'o']
    seen.clear()
    assert MC.main(['--vectors', '--soundfont', str(tmp_path / 'none.sf2'), '--out', str(tmp_path / 'v')]) == 0
    assert seen == [tmp_path / 'v']


def test_write_vectors_from_a_built_folder(tmp_path):
    out = tmp_path / 'cal'
    out.mkdir()
    pieces = []
    for k, beat in enumerate((100.0, 0.0, 100.0, 49.4)):
        stem = f'cal_0{k + 1}_p'
        (out / f'{stem}_marks.txt').write_text(taps.marks_text([1.0 + 0.5 * i for i in range(30)]), encoding='utf-8')
        pieces.append({'stem': stem, 'beat': {'score': beat}})
    (out / 'calibration.json').write_text(json.dumps({'pieces': pieces}), encoding='utf-8')
    path = MC.write_vectors(out)
    doc = json.loads(path.read_text(encoding='utf-8'))
    cases = {c['name']: c for c in doc['cases']}
    assert set(cases) == {'steady', 'beat_dependent', 'failing', 'edges'}
    assert cases['steady']['overall']['ok']
    assert cases['beat_dependent']['overall']['fit'] is not None
    assert cases['failing']['overall']['failing'] == ['cal_01_p', 'cal_02_p']
    assert all(len(c['pairs']) == len(c['pieces']) for c in doc['cases'])


# ------------------------------------------------------------------------------------------- the committed folder

def test_the_committed_calibration_folder_is_consistent():
    doc = json.loads((MC.CAL / 'calibration.json').read_text(encoding='utf-8'))
    assert [p['stem'] for p in doc['pieces']] == [p['stem'] for p in MC.PIECES]
    for p in doc['pieces']:
        assert (MC.CAL / f'{p["stem"]}.mp3').stat().st_size > 100_000
        ref = taps.parse_marks(MC.CAL / f'{p["stem"]}_marks.txt')
        assert len(ref) == p['n_ref']
        assert ref[0] == MC.LEAD_S
        assert all(b - a >= MC.MERGE_S - 1e-9 for a, b in zip(ref, ref[1:]))
        assert ref[-1] < p['duration_s']
        assert 35 <= p['duration_s'] <= 62
        assert 'score' in p['beat']
    beat = {p['beat_target']: p['beat']['score'] for p in doc['pieces']}
    assert beat['soft'] <= MC.SOFT_MAX
    assert beat['snappy'] >= MC.SNAPPY_MIN
    licences = (MC.CAL / 'LICENSES.md').read_text(encoding='utf-8')
    assert all(p['stem'] in licences for p in doc['pieces'])
    assert json.loads((MC.CAL / 'test_vectors.json').read_text(encoding='utf-8')) == MC.vectors(),         'calibration/test_vectors.json is stale: python tools/make_calibration.py --vectors'


def test_minuet_tracks_bass_and_pizzicato_chords_exactly():
    mid = MC.minuet()
    assert [t.name for t in mid.tracks] == ['conductor', 'melody', 'pizzicato', 'cellos']
    cond = mid.tracks[0]
    ts = [m for m in cond if m.type == 'time_signature'][0]
    assert (ts.numerator, ts.denominator) == (3, 4)
    assert [m.tempo for m in cond if m.type == 'set_tempo'] == [round(60_000_000 / 112)]
    info = {}
    for tr in mid.tracks[1:]:
        prog = [m for m in tr if m.type == 'program_change']
        vol = [m for m in tr if m.type == 'control_change' and m.control == 7]
        info[tr.name] = (prog[0].channel, prog[0].program, vol[0].value)
    assert info == {'melody': (0, 68, 120), 'pizzicato': (1, 45, 78), 'cellos': (2, 45, 90)}
    assert {n[3] for n in track_notes(mid, 'melody')} == {104}

    ca1 = 'G G C G Am G D D'
    ca2 = 'G G C G Am G D7 G'
    cb = 'G D Em A7 A Em A7 D'
    chords = ' '.join((ca1, ca2, cb, ca2)).split()
    assert len(chords) == 32
    bass, upper = [], []
    for i, c in enumerate(chords):
        q = i * 3
        bass.append((q, 1, MC.lowest(MC.chord_tones(c)[0], 40), 92))
        upper += [(q + off, 0.5, k, 64) for off in (1, 2) for k in MC.voicing(c, 55)[:3]]
    assert track_notes(mid, 'cellos') == expected_notes(bass)
    assert track_notes(mid, 'pizzicato') == expected_notes(upper)
    assert track_notes(mid, 'cellos')[0][2] == 43                    # first bar G: the lowest G >= 40
    assert track_notes(mid, 'pizzicato')[0][0] == MC.TPB             # chords start on beat 2


def test_licenses_md_text_is_exact_for_every_piece():
    text = MC.licenses_md('abc123')
    lines = text.split('\n')
    expected = ['# Calibration material: sources and licences', '',
                'Generated by `tools/make_calibration.py` (do not edit by hand). Nothing here comes from jw.org.', '']
    for p in MC.PIECES:
        expected += [f'## {p["stem"]} - {p["title"]}', '', f'* Source: {p["source"]}.', f'* Licence: {p["licence"]}.']
        if p['kind'] == 'midi':
            expected.append(f'* MIDI: `src/{p["stem"]}.mid` (written by the tool, same licence).')
            expected.append(f'* Rendered with the SoundFont {MC.SOUNDFONT_NAME} ({MC.SOUNDFONT_URL}, sha256 abc123),'
                            ' whose licence allows any use of music made with it, private or commercial.')
        expected.append('')
    assert lines == expected
    assert text.count('Rendered with the SoundFont') == 3
    assert text.count('MIDI: `src/') == 3


def test_build_passes_exact_arguments_and_writes_exact_json(tmp_path, monkeypatch):
    sf2 = tmp_path / 'fake.sf2'
    sf2.write_bytes(b'sf2')
    out = tmp_path / 'cal'
    (out / 'src').mkdir(parents=True)                      # an existing folder must not break build
    seen = {'encode': [], 'prepared': [], 'render': [], 'lens': {}}
    real_encode, real_prepared = MC.audio.encode, MC.prepared

    def spy_encode(path, y, sr, kind, bitrate='64k'):
        seen['encode'].append((Path(path).name, sr, kind, bitrate))
        seen['lens'][Path(path).stem] = len(y)
        return real_encode(path, y, sr, kind, bitrate=bitrate)

    def spy_prepared(mid, bars):
        seen['prepared'].append((type(mid), len(mid.tracks), bars))
        return real_prepared(mid, bars)

    def spy_render(events, soundfont):
        seen['render'].append(soundfont)
        y = fake_render(events, soundfont)
        return np.concatenate([y, np.zeros(1237)])       # a length that is not a round number of ms

    monkeypatch.setattr(MC.audio, 'encode', spy_encode)
    monkeypatch.setattr(MC, 'prepared', spy_prepared)
    monkeypatch.setattr(MC, 'check_piece', lambda spec, y, mp3, ref: {'spy': spec['stem']})
    pieces = [dict(p) for p in MC.PIECES]
    pieces[0]['title'] = 'Für Elise é'
    pieces[1]['bars'] = [1, 2]                              # a real bar range reaches prepared()
    monkeypatch.setattr(MC, 'PIECES', pieces)
    lines = []
    doc = MC.build(out, sf2, render_fn=spy_render, beat_fn=fake_beat, log=lines.append)
    MC.build(out, sf2, render_fn=spy_render, beat_fn=fake_beat, log=lambda s: None)        # second run: exist_ok

    n = len(pieces)
    assert seen['encode'][:n] == [(p['stem'] + '.mp3', MC.SR, 'mp3', MC.BITRATE) for p in pieces]
    midi = [p for p in pieces if p['kind'] == 'midi']
    assert seen['prepared'][:len(midi)] == [(mido.MidiFile, len(p['compose']().tracks), p['bars']) for p in midi]
    assert any(b is not None for _, _, b in seen['prepared'])
    assert seen['render'][:len(midi)] == [sf2] * len(midi)

    for p in doc['pieces']:
        assert p['checks'] == {'spy': p['stem']}
        assert p['duration_s'] == round(seen['lens'][p['stem']] / MC.SR, 3)
    raw_d = [seen['lens'][p['stem']] / MC.SR for p in doc['pieces']]
    assert any(round(d, 3) != round(d, 4) for d in raw_d)     # the test can tell 3 digits from 4
    first = pieces[0]['stem']
    expected = '%s: %d onsets, %.1f s, %s' % (first, doc['pieces'][0]['n_ref'], seen['lens'][first] / MC.SR,
                                             {'spy': first})
    assert lines[0] == expected

    assert list(doc)[:4] == ['sample_rate', 'lead_s', 'merge_s', 'soundfont']
    assert doc['sample_rate'] == MC.SR
    assert doc['lead_s'] == MC.LEAD_S
    assert doc['merge_s'] == MC.MERGE_S
    assert doc['soundfont'] == {'name': MC.SOUNDFONT_NAME, 'url': MC.SOUNDFONT_URL, 'sha256': MC.sha256(sf2)}
    raw = (out / 'calibration.json').read_bytes()
    assert 'Für Elise é'.encode('utf-8') in raw
    assert raw.decode('utf-8').replace(chr(13) + chr(10), chr(10)) == json.dumps(doc, indent=1, ensure_ascii=False) + '\n'
    assert (out / 'LICENSES.md').read_text(encoding='utf-8') == MC.licenses_md(MC.sha256(sf2))
    assert MC.sha256(sf2) in (out / 'LICENSES.md').read_text(encoding='utf-8')


def test_tsf_synth_passes_the_sample_rate_by_keyword(monkeypatch):
    import sys
    import types
    calls = []
    fake = types.ModuleType("tinysoundfont")
    fake.Synth = lambda **kw: calls.append(kw) or "synth"
    monkeypatch.setitem(sys.modules, "tinysoundfont", fake)
    assert MC._tsf_synth(22050) == "synth"
    assert calls == [dict(samplerate=22050)]
