"""Builds the tap-calibration material in calibration/.

Every piece is an MP3 (44.1 kHz mono, LEAD_S of silence before the first note, the same decoder path as the songs)
with an exactly known reference tap file next to it, cal_NN_<name>_marks.txt (the tap-file format of
tools/sjjrs/taps.py). The tap apps play the pieces and compare the user's taps with the reference.

* cal_01_morse  - the Morse code of SOS (... --- ...) repeated MORSE_REPEATS times, 700 Hz beeps of our own synthesis
                  (the Morse timing is public domain); the reference is the start of every beep;
* cal_02_elise, cal_03_ode, cal_04_minuet - short orchestral arrangements made by this tool (see PIECES: well known
                  public domain melodies - Beethoven's Fuer Elise and Ode to Joy, Petzold's Minuet in G), written as
                  General MIDI files to calibration/src/ and rendered from there. Composed here instead of downloaded:
                  the licence is clean, the melody track is known exactly and the arrangement keeps the melody in
                  front (the user taps the melody). The Ode to Joy has a rolling snare drum - some songs of the
                  songbook have one and it may change how the user taps. Everybody knows these tunes, which is the
                  point: the user taps what he or she already hears in the head.

A MIDI piece is read with mido (the tempo changes of every track form the tempo map), an optional bar range is cut out
(`bars` of its PIECES entry), the events are shifted so that the first note starts at LEAD_S, the note-ons of the melody
track become the reference (onsets closer than MERGE_S are merged into the first) and the events are rendered with
TinySoundFont at sample-exact positions (`render`: the synthesizer is run up to each event, then the event is applied).

Self-checks (the tool stops when one fails): every MP3 is decoded again with soundfile (the PC decode path) and
cross-correlated with the signal it was encoded from (lag within MAX_LAG_S: the encoder delay is trimmed); the decoded
clicks start within MAX_CLICK_ERR_S of their reference; for the percussive pieces the median distance from a reference
onset to the nearest detected onset (librosa, backtracked) is below MAX_ONSET_MEDIAN_S (the synthesizer starts at tick
0, the tempo map is right). Then every MP3 gets its beat tightness (tools/beat_tightness.py: both methods with the
Demucs venv when it exists, hpss alone otherwise) for calibration.json; the soft piece must score at most SOFT_MAX and
the snappy one at least SNAPPY_MIN, so the set spans the songbook's range.

Users never run this tool - its outputs are committed. Dev-only setup:

    pip install mido
    pip install --no-deps tinysoundfont     # --no-deps: its PyAudio dependency is only for live playback
    # the SoundFont GeneralUser GS v2.0.3 (https://github.com/mrbumpy409/GeneralUser-GS, GeneralUser-GS.sf2)
    # into calibration/GeneralUser-GS.sf2 (gitignored), or give --soundfont

    python tools/make_calibration.py

It also writes calibration/test_vectors.json, the shared test vectors of the calibration computation
(tools/sjjrs/calibration.py and its Java twin): the reference onsets of the pieces with simulated taps plus edge
cases, and the expected results. `--vectors` rewrites only that file (after a change of the computation).
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import beat_tightness as BT  # noqa: E402
from sjjrs import audio, config, taps  # noqa: E402

CAL = config.ROOT / 'calibration'
SOUNDFONT = CAL / 'GeneralUser-GS.sf2'
SOUNDFONT_NAME = 'GeneralUser GS v2.0.3 by S. Christian Collins'
SOUNDFONT_URL = 'https://github.com/mrbumpy409/GeneralUser-GS'
DEMUCS_PY = config.ROOT / '.venv_demucs' / 'Scripts' / 'python.exe'
SR = 44100
LEAD_S = 1.0                # silence before the first note
TAIL_S = 2.0                # rendered after the last event (reverb / release)
MERGE_S = 0.040             # reference onsets closer than this are one onset
PEAK = 0.89                 # peak level after normalising (-1 dBFS)
BITRATE = '128k'
TPB = 480                   # ticks per quarter note of the composed MIDI files
DRUMS = 9                   # General MIDI percussion channel (0-based)
MORSE_UNIT_S = 0.15         # the Morse unit: a dot lasts one, a dash three
MORSE_REPEATS = 8
MORSE_HZ = 700
MAX_LAG_S = 0.001
MAX_CLICK_ERR_S = 0.001
MAX_ONSET_MEDIAN_S = 0.010
ONSET_HOP = 128             # 2.9 ms frames for the onset check
SOFT_MAX = 15.0
SNAPPY_MIN = 70.0
OUR_LICENCE = 'arrangement: part of sjj-rocksmith, under its LICENSE.md'

Event = namedtuple('Event', 't kind chan a b track')      # kind: off (a=key) / prog (a=program) / cc (a, b) / on (a=key, b=velocity)
KIND_ORDER = {'off': 0, 'prog': 1, 'cc': 2, 'on': 3}
Part = namedtuple('Part', 'name channel program volume notes')   # notes: [(start_q, dur_q, key, velocity)]


# --------------------------------------------------------------------------- note lists

NOTE_RE = re.compile(r'^([A-G])([#b])?(-?\d)$')
CHORD_RE = re.compile(r'^([A-G])([#b])?([m7])?$')
PITCH_CLASS = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
ACCIDENTAL = {'#': 1, 'b': -1, None: 0}
QUALITY = {None: (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 7, 10)}


def midi_number(name):
    """'C4' -> 60, 'Bb3' -> 58, 'F#5' -> 78."""
    m = NOTE_RE.match(name)
    if not m:
        raise ValueError(f'bad note name: {name!r}')
    return 12 * (int(m.group(3)) + 1) + PITCH_CLASS[m.group(1)] + ACCIDENTAL[m.group(2)]


def _bars(text, bar_q):
    """The '|'-separated bars of `text` as token lists, each bar checked to last bar_q quarter notes."""
    bars = [b.split() for b in text.split('|')]
    for i, bar in enumerate(bars, 1):
        if not bar:
            raise ValueError(f'bar {i} is empty: {text!r}')
        total = sum(float(tok.split(':')[1]) for tok in bar if ':' in tok)
        if ':' in ''.join(bar) and abs(total - bar_q) > 1e-9:
            raise ValueError(f'bar {i} lasts {total} quarter notes, not {bar_q}: {" ".join(bar)}')
    return bars


def melody(text, bar_q):
    """'F4:1.5 Ab4:.5 Ab4:2 | ...' (durations in quarter notes, 'r' = rest, '|' = bar line, every bar checked) ->
    [(start_q, dur_q, key)]."""
    out, q = [], 0.0
    for bar in _bars(text, bar_q):
        for tok in bar:
            name, dur = tok.split(':')
            if name != 'r':
                out.append((q, float(dur), midi_number(name)))
            q += float(dur)
    return out


def chord_tones(name):
    """'Db' -> (root pitch class, the chord's pitch classes); qualities: major, 'm', '7'."""
    m = CHORD_RE.match(name)
    if not m:
        raise ValueError(f'bad chord name: {name!r}')
    root = (PITCH_CLASS[m.group(1)] + ACCIDENTAL[m.group(2)]) % 12
    return root, [(root + i) % 12 for i in QUALITY[m.group(3)]]


def lowest(pc, lo):
    """The lowest key >= lo with pitch class pc."""
    return lo + (pc - lo) % 12


def voicing(name, lo):
    """The chord's tones, each at its lowest key >= lo, sorted."""
    return sorted(lowest(pc, lo) for pc in chord_tones(name)[1])


def harmony(text, bar_q):
    """'Db | Gb:2 Db:2 | Ab' (a chord without a duration fills its bar) -> [(start_q, dur_q, chord)]."""
    out, q = [], 0.0
    for bar in _bars(text, bar_q):
        for tok in bar:
            name, dur = (tok.split(':') + [bar_q])[:2]
            out.append((q, float(dur), name))
            q += float(dur)
    return out


# --------------------------------------------------------------------------- MIDI writing / reading

def _track(name, events):
    import mido
    track = mido.MidiTrack([mido.MetaMessage('track_name', name=name, time=0)])
    last = 0
    for tick, msg in sorted(events, key=lambda e: (e[0], e[1].type != 'note_off')):
        track.append(msg.copy(time=tick - last))
        last = tick
    return track


def make_midi(parts, meter, bpm, tempos=()):
    """A type-1 MIDI file: a conductor track (time signature, tempo `bpm`, the tempo changes [(q, bpm)]) and one track
    per Part (its program, its volume as controller 7 and its notes; gate 0.95 so repeated notes are struck again)."""
    import mido
    mid = mido.MidiFile(type=1, ticks_per_beat=TPB)
    cond = [(0, mido.MetaMessage('time_signature', numerator=meter[0], denominator=meter[1])),
            (0, mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm)))]
    cond += [(round(q * TPB), mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(b))) for q, b in tempos]
    mid.tracks.append(_track('conductor', cond))
    for p in parts:
        ev = [] if p.channel == DRUMS else [(0, mido.Message('program_change', channel=p.channel, program=p.program))]
        ev.append((0, mido.Message('control_change', channel=p.channel, control=7, value=p.volume)))
        for q, d, key, vel in p.notes:
            t0 = round(q * TPB)
            ev.append((t0, mido.Message('note_on', channel=p.channel, note=key, velocity=vel)))
            ev.append((max(t0 + 1, round((q + 0.95 * d) * TPB)),
                       mido.Message('note_off', channel=p.channel, note=key, velocity=0)))
        mid.tracks.append(_track(p.name, ev))
    return mid


def tempo_map(mid):
    """tick -> seconds of a MIDI file, from the set_tempo events of all its tracks (120 bpm before the first)."""
    changes = {0: 500000}
    for track in mid.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == 'set_tempo':
                changes[tick] = msg.tempo
    segs, sec, prev_tick, prev_tempo = [], 0.0, 0, None
    for tick in sorted(changes):
        if prev_tempo is not None:
            sec += (tick - prev_tick) * prev_tempo / 1e6 / mid.ticks_per_beat
        segs.append((tick, sec, changes[tick]))
        prev_tick, prev_tempo = tick, changes[tick]
    ticks = [s[0] for s in segs]

    def to_s(tick):
        t0, s0, tempo = segs[np.searchsorted(ticks, tick, side='right') - 1]
        return s0 + (tick - t0) * tempo / 1e6 / mid.ticks_per_beat
    return to_s


def timeline(mid):
    """Every note / program / controller event of all tracks as Events (seconds), in time order; at the same time
    note-offs first, then programs, controllers, note-ons."""
    to_s = tempo_map(mid)
    out = []
    for track in mid.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                e = ('on', msg.channel, msg.note, msg.velocity)
            elif msg.type in ('note_on', 'note_off'):
                e = ('off', msg.channel, msg.note, 0)
            elif msg.type == 'program_change':
                e = ('prog', msg.channel, msg.program, 0)
            elif msg.type == 'control_change':
                e = ('cc', msg.channel, msg.control, msg.value)
            else:
                continue
            out.append(Event(to_s(tick), *e, track.name))
    return sorted(out, key=lambda e: (e.t, KIND_ORDER[e.kind]))


def bar_seconds(mid, bar):
    """Start (s) of bar number `bar` (1-based), with the file's first time signature (4/4 when it has none)."""
    num, den = 4, 4
    sigs = [m for t in mid.tracks for m in t if m.type == 'time_signature']
    if sigs:
        num, den = sigs[0].numerator, sigs[0].denominator
    return tempo_map(mid)(round((bar - 1) * mid.ticks_per_beat * 4 * num / den))


def excerpt(events, t0, t1):
    """The notes that start in [t0, t1) (still sounding at t1: cut there), with the program / controller events from
    before t0 moved to t0 (the sound of the excerpt stays the same)."""
    out, sounding = [], set()
    for e in events:
        if e.kind in ('prog', 'cc'):
            if e.t < t1:
                out.append(e._replace(t=max(e.t, t0)))
        elif e.kind == 'on':
            if t0 <= e.t < t1:
                out.append(e)
                sounding.add((e.chan, e.a))
        elif (e.chan, e.a) in sounding:
            sounding.discard((e.chan, e.a))
            out.append(e._replace(t=min(e.t, t1)))
    out += [Event(t1, 'off', c, k, 0, '') for c, k in sorted(sounding)]
    return sorted(out, key=lambda e: (e.t, KIND_ORDER[e.kind]))


def lead_in(events, lead_s=LEAD_S):
    """The events shifted so that the first note starts at lead_s (earlier program / controller events at 0)."""
    first = min(e.t for e in events if e.kind == 'on')
    return [e._replace(t=max(0.0, e.t - first + lead_s)) for e in events]


def merge_onsets(times, merge_s=MERGE_S):
    """Sorted times, a time closer than merge_s to the previous kept one merged into it."""
    out = []
    for t in sorted(times):
        if not out or t - out[-1] >= merge_s:
            out.append(t)
    return out


def reference(events, track):
    """The reference taps: the note-ons of the melody track, merged, rounded to the tap files' milliseconds."""
    return [round(t, 3) for t in merge_onsets(e.t for e in events if e.kind == 'on' and e.track == track)]


def prepared(mid, bars=None):
    """The events of a MIDI file ready to render: the bar range [first, last] cut out, then lead_in."""
    events = timeline(mid)
    if bars:
        events = excerpt(events, bar_seconds(mid, bars[0]), bar_seconds(mid, bars[1] + 1))
    return lead_in(events)


# --------------------------------------------------------------------------- rendering

def _tsf_synth(sr):  # pragma: no cover - needs the dev-only tinysoundfont package
    import tinysoundfont
    return tinysoundfont.Synth(samplerate=sr)


def render(events, soundfont, sr=SR, tail_s=TAIL_S, make_synth=_tsf_synth):
    """Mono float32 audio of the events, rendered with a TinySoundFont synthesizer: it is run up to each event's sample,
    then the event is applied, so every note starts exactly at its sample."""
    synth = make_synth(sr)
    sfid = synth.sfload(str(soundfont))
    for ch in range(16):
        synth.program_select(ch, sfid, 0, 0, is_drums=ch == DRUMS)
    n = int(round((events[-1].t + tail_s) * sr))
    out = np.zeros((n, 2), np.float32)
    pos = 0
    for e in events:
        i = int(round(e.t * sr))
        if i > pos:
            out[pos:i] = np.frombuffer(synth.generate_simple(i - pos), np.float32).reshape(-1, 2)
            pos = i
        if e.kind == 'on':
            synth.noteon(e.chan, e.a, e.b)
        elif e.kind == 'off':
            synth.noteoff(e.chan, e.a)
        elif e.kind == 'prog':
            synth.program_change(e.chan, e.a, is_drums=e.chan == DRUMS)
        else:
            synth.control_change(e.chan, e.a, e.b)
    out[pos:] = np.frombuffer(synth.generate_simple(n - pos), np.float32).reshape(-1, 2)
    return out.mean(axis=1)


def morse_beeps(unit=MORSE_UNIT_S, repeats=MORSE_REPEATS, lead_s=LEAD_S):
    """[(start_s, duration_s)] of the beeps of SOS ('...' '---' '...') sent `repeats` times: a dot lasts one unit, a dash
    three, the gap inside a letter one unit, between letters three, between words (the repetitions) seven. Starts are
    rounded to the millisecond of the tap files; the first one is at lead_s."""
    beeps, t = [], lead_s
    for _ in range(repeats):
        for letter in ('...', '---', '...'):
            for element in letter:
                length = unit * (1 if element == '.' else 3)
                beeps.append((round(t, 3), length))
                t += length + unit                       # the beep and the one unit gap after it
            t += 2 * unit                                # three units between letters in all
        t += 4 * unit                                    # seven units between words in all
    return beeps


def beep(sr=SR, length_s=0.15, hz=MORSE_HZ):
    """One beep: a sine of `hz` that rises over 1 ms (a sharp onset) and falls over 5 ms (no click at the end)."""
    n = int(round(length_s * sr))
    k = np.arange(n) / sr
    env = np.minimum(1.0, k / 0.001) * np.minimum(1.0, (n / sr - k) / 0.005)
    return (0.8 * np.cos(2 * np.pi * hz * k) * env).astype(np.float32)


def beep_audio(beeps, sr=SR, tail_s=TAIL_S):
    """The beeps [(start_s, duration_s)] as audio, every beep starting at the sample of its (millisecond) start."""
    last = max(t + d for t, d in beeps)
    out = np.zeros(int(round((last + tail_s) * sr)), np.float32)
    for t, d in beeps:
        i, b = int(round(t * sr)), beep(sr, d)
        out[i:i + len(b)] += b
    return out


def normalise(y, peak=PEAK):
    m = float(np.abs(y).max())
    return (y * (peak / m)).astype(np.float32) if m > 0 else y.astype(np.float32)


# --------------------------------------------------------------------------- self-checks

def decode(path):
    """Mono float32 samples of an audio file as soundfile (the PC tap window's path) decodes it."""
    import soundfile as sf
    y, sr = sf.read(str(path), dtype='float32', always_2d=True)
    if sr != SR:
        raise ValueError(f'{path}: decoded at {sr} Hz, not {SR}')
    return y.mean(axis=1)


def lag_s(a, b, sr=SR, start_s=LEAD_S - 0.1, span_s=10.0, max_s=0.05):
    """How much later (s) `b` is than `a` (cross-correlation of span_s from start_s, lags within +-max_s)."""
    from scipy import signal
    i0, i1 = int(start_s * sr), int((start_s + span_s) * sr)
    x, y = a[i0:i1], b[i0:i1]
    n = min(len(x), len(y))
    c = signal.correlate(y[:n], x[:n], mode='full', method='fft')
    lags = signal.correlation_lags(n, n, mode='full')
    keep = np.abs(lags) <= int(max_s * sr)
    return lags[keep][np.argmax(c[keep])] / sr


def click_errors(y, ref, sr=SR, window_s=0.02, rel=0.3):
    """Per reference time: where (s, relative to it) the click starts in `y` - the first sample within +-window_s
    that reaches `rel` of the window's peak."""
    errs = []
    for t in ref:
        i0 = max(0, int(round((t - window_s) * sr)))
        seg = np.abs(y[i0:int(round((t + window_s) * sr))])
        errs.append((i0 + int(np.argmax(seg >= rel * seg.max()))) / sr - t)
    return np.array(errs)


def onset_median_s(y, ref, sr=SR):
    """The median distance (s) from a reference time to the nearest onset librosa detects (backtracked)."""
    import librosa
    det = librosa.onset.onset_detect(y=y, sr=sr, hop_length=ONSET_HOP, units='time', backtrack=True)
    if len(det) == 0:
        return float('inf')
    return float(np.median([np.min(np.abs(det - t)) for t in ref]))


def check_piece(spec, y, mp3, ref):
    """The self-checks of one piece; returns its numbers, raises SystemExit naming the failed check."""
    dec = decode(mp3)
    lag = lag_s(y, dec)
    if abs(lag) > MAX_LAG_S:
        raise SystemExit(f'{mp3.name}: the decoded MP3 is {lag * 1000:+.1f} ms off the rendered audio')
    out = {'lag_ms': round(float(lag) * 1000, 2)}
    if spec['kind'] == 'beeps':
        err = click_errors(dec, ref)
        worst = float(np.abs(err).max())
        if worst > MAX_CLICK_ERR_S:
            raise SystemExit(f'{mp3.name}: a decoded click starts {worst * 1000:.1f} ms off its reference')
        out['click_err_ms'] = round(worst * 1000, 2)
    med = onset_median_s(dec, ref)
    if spec['percussive'] and med >= MAX_ONSET_MEDIAN_S:
        raise SystemExit(f'{mp3.name}: median onset distance {med * 1000:.1f} ms (>= {MAX_ONSET_MEDIAN_S * 1000:.0f})')
    out['onset_median_ms'] = round(med * 1000, 2)
    return out


def beat_scores(paths, python=DEMUCS_PY, run=subprocess.run, analyze=BT.analyze):
    """{stem: {'hpss', 'demucs' (with the Demucs venv), 'score'}} of the MP3s (tools/beat_tightness.py)."""
    if python and Path(python).exists():
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'beat.json'
            run([str(python), str(HERE / 'beat_tightness.py'), *map(str, paths), '--method', 'both',
                 '--json', str(out)], check=True)
            results = json.loads(out.read_text(encoding='utf-8'))
    else:
        results = [analyze(p) for p in paths]
    return {Path(r['file']).stem: {**{m: round(r[m]['score'], 1) for m in BT.METHODS if m in r},
                                   'score': round(r['score'], 1)} for r in results}


def check_beat(pieces):
    """The soft piece(s) must score at most SOFT_MAX, the snappy one(s) at least SNAPPY_MIN."""
    for p in pieces:
        s = p['beat']['score']
        if p.get('beat_target') == 'soft' and s > SOFT_MAX:
            raise SystemExit(f'{p["stem"]}: beat tightness {s} > {SOFT_MAX} - it must be a soft piece')
        if p.get('beat_target') == 'snappy' and s < SNAPPY_MIN:
            raise SystemExit(f'{p["stem"]}: beat tightness {s} < {SNAPPY_MIN} - it must be a snappy piece')


# --------------------------------------------------------------------------- the pieces

def elise():
    """Soft and slow, 3/8 (quarter = 64 bpm, a sixteenth is about a quarter of a second): a clarinet plays the first
    theme of Beethoven's Fuer Elise (public domain) three times over slow strings and a contrabass."""
    bar = 1.5
    pickup = 'r:1 E5:.25 D#5:.25'
    a = ('E5:.25 D#5:.25 E5:.25 B4:.25 D5:.25 C5:.25 | A4:.5 r:.25 C4:.25 E4:.25 A4:.25 | '
         'B4:.5 r:.25 E4:.25 G#4:.25 B4:.25 | C5:.5 r:.25 E4:.25 E5:.25 D#5:.25 | '
         'E5:.25 D#5:.25 E5:.25 B4:.25 D5:.25 C5:.25 | A4:.5 r:.25 C4:.25 E4:.25 A4:.25 | '
         'B4:.5 r:.25 E4:.25 C5:.25 B4:.25 | ')
    again = 'A4:.75 r:.25 E5:.25 D#5:.25 | '           # the last bar of a round leads into the next one
    tune = melody(pickup + ' | ' + a + again + a + again + a + 'A4:1.5', bar)
    rounds = 'Am | Am | E7 | Am | Am | Am | E7 | '
    # the accompaniment starts with the first full bar, after the two-note pickup: the melody begins the piece
    chords = [(q + bar, d, c) for q, d, c in harmony(rounds + 'Am | ' + rounds + 'Am | ' + rounds + 'Am', bar)]
    parts = [Part('melody', 0, 71, 118, [(q, d, k, 90) for q, d, k in tune]),
             Part('strings', 1, 49, 70, [(q, d, k, 52) for q, d, c in chords for k in voicing(c, 52)]),
             Part('contrabass', 2, 43, 80, [(q, d, lowest(chord_tones(c)[0], 34), 60) for q, d, c in chords])]
    return make_midi(parts, (3, 8), 64)


def _ode_oompah(chords):
    """(tuba, horns) notes of the oom-pah accompaniment of the chords."""
    tuba, horns = [], []
    for q, d, c in chords:
        root, pcs = chord_tones(c)
        for b in range(int(d)):
            beat = q + b
            if int(beat) % 4 in (0, 2):                                              # oom on beats 1 and 3
                key = lowest(root if int(beat) % 4 == 0 else pcs[2], 34)
                tuba.append((beat, 0.5, key, 88 if int(beat) % 4 == 0 else 80))
            else:                                                                    # pah on beats 2 and 4
                horns += [(beat, 0.5, k, 60) for k in voicing(c, 53)]
    return tuba, horns


def _ode_drums(bar, n_bars):
    """The drum notes of `n_bars` bars: bass drum, crash cymbal and the snare with a roll before every fifth phrase."""
    drums = []
    for i in range(n_bars):
        q = i * bar
        drums += [(q, 0.25, 36, 100), (q + 2, 0.25, 36, 92)]                         # bass drum on beats 1 and 3
        if i % 8 == 0 or i == n_bars - 1:
            drums.append((q, 1.0, 49, 96))                                          # crash cymbal
        if i % 4 == 3 and i != n_bars - 1:                                                   # a roll into the next phrase
            drums += [(q + 1, 0.25, 38, 110)]
            drums += [(q + 2 + j * 0.125, 0.125, 38, 60 + 4 * j) for j in range(16)]
        else:
            drums += [(q + o, 0.25, 38, v) for o, v in
                      ((0.5, 70), (1, 112), (1.5, 72), (2.5, 70), (3, 108), (3.5, 82))]
    return drums


def ode():
    """Snappy, 4/4, 104 bpm: a trumpet plays the Ode to Joy theme of Beethoven's Ninth Symphony (public domain) over a
    tuba / horn oom-pah, bass drum, cymbal and a rolling snare drum (rolls at the end of every fourth bar)."""
    bar = 4
    l1 = 'A4:1 A4:1 Bb4:1 C5:1 | C5:1 Bb4:1 A4:1 G4:1 | F4:1 F4:1 G4:1 A4:1 | A4:1.5 G4:.5 G4:2'
    l2 = 'A4:1 A4:1 Bb4:1 C5:1 | C5:1 Bb4:1 A4:1 G4:1 | F4:1 F4:1 G4:1 A4:1 | G4:1.5 F4:.5 F4:2'
    l3 = 'G4:1 G4:1 A4:1 F4:1 | G4:1 A4:.5 Bb4:.5 A4:1 F4:1 | G4:1 A4:.5 Bb4:.5 A4:1 G4:1 | F4:1 G4:1 C4:2'
    tune = melody(' | '.join((l1, l2, l3, l2)), bar)
    c1 = 'F | C7 | F | F:2 C7:2'
    c2 = 'F | C7 | F | C7:1 F:3'
    c3 = 'Bb | F | Bb | C7'
    chords = harmony(' | '.join((c1, c2, c3, c2)), bar)
    tuba, horns = _ode_oompah(chords)
    drums = _ode_drums(bar, 16)
    parts = [Part('melody', 0, 56, 118, [(q, d, k, 110) for q, d, k in tune]),
             Part('horns', 1, 60, 70, horns),
             Part('tuba', 2, 58, 92, tuba),
             Part('drums', DRUMS, 0, 100, drums)]
    return make_midi(parts, (4, 4), 104)


def minuet():
    """3/4, 112 bpm: oboe melody over pizzicato strings (bass on beat 1, chords on 2 and 3). The melody follows the
    Minuet in G major BWV Anh. 114 (Christian Petzold, public domain)."""
    bar = 3
    a1 = ('D5:1 G4:.5 A4:.5 B4:.5 C5:.5 | D5:1 G4:1 G4:1 | E5:1 C5:.5 D5:.5 E5:.5 F#5:.5 | G5:1 G4:1 G4:1 | '
          'C5:1 D5:.5 C5:.5 B4:.5 A4:.5 | B4:1 C5:.5 B4:.5 A4:.5 G4:.5 | F#4:1 G4:.5 A4:.5 B4:.5 G4:.5 | A4:3')
    a2 = ('D5:1 G4:.5 A4:.5 B4:.5 C5:.5 | D5:1 G4:1 G4:1 | E5:1 C5:.5 D5:.5 E5:.5 F#5:.5 | G5:1 G4:1 G4:1 | '
          'C5:1 D5:.5 C5:.5 B4:.5 A4:.5 | B4:1 C5:.5 B4:.5 A4:.5 G4:.5 | A4:1 B4:.5 A4:.5 G4:.5 F#4:.5 | G4:3')
    b = ('B5:1 G5:.5 A5:.5 B5:.5 G5:.5 | A5:1 D5:.5 E5:.5 F#5:.5 D5:.5 | G5:1 E5:.5 F#5:.5 G5:.5 D5:.5 | '
         'C#5:1 B4:.5 C#5:.5 A4:1 | A4:.5 B4:.5 C#5:.5 D5:.5 E5:.5 F#5:.5 | G5:1 F#5:1 E5:1 | F#5:1 A4:1 C#5:1 | D5:3')
    tune = melody(' | '.join((a1, a2, b, a2)), bar)
    ca1 = 'G | G | C | G | Am | G | D | D'
    ca2 = 'G | G | C | G | Am | G | D7 | G'
    cb = 'G | D | Em | A7 | A | Em | A7 | D'
    chords = harmony(' | '.join((ca1, ca2, cb, ca2)), bar)
    bass, upper = [], []
    for q, _, c in chords:
        bass.append((q, 1, lowest(chord_tones(c)[0], 40), 92))
        upper += [(q + off, 0.5, k, 64) for off in (1, 2) for k in voicing(c, 55)[:3]]
    parts = [Part('melody', 0, 68, 120, [(q, d, k, 104) for q, d, k in tune]),
             Part('pizzicato', 1, 45, 78, upper),
             Part('cellos', 2, 45, 90, bass)]
    return make_midi(parts, (3, 4), 112)


PIECES = [
    {'stem': 'cal_01_morse', 'title': 'Morse SOS', 'tap': 'Tap every beep', 'kind': 'beeps',
     'meter': 'free (Morse timing)', 'tempo_bpm': None, 'percussive': True, 'beat_target': None,
     'source': 'the Morse code of SOS (... --- ...), sent eight times; the beeps are our own synthesis (the Morse '
               'code and its timing are public domain)', 'licence': 'part of sjj-rocksmith, under its LICENSE.md'},
    {'stem': 'cal_02_elise', 'title': 'Fuer Elise', 'tap': 'Tap every note of the melody (clarinet)', 'kind': 'midi',
     'compose': elise, 'melody_track': 'melody', 'bars': None, 'meter': '3/8', 'tempo_bpm': 64,
     'percussive': False, 'beat_target': 'soft',
     'source': 'the first theme of "Fuer Elise" (Bagatelle No. 25) by Ludwig van Beethoven (1770-1827, public domain), '
               'arranged', 'licence': OUR_LICENCE},
    {'stem': 'cal_03_ode', 'title': 'Ode to Joy', 'tap': 'Tap every note of the melody (trumpet), not the drums',
     'kind': 'midi', 'compose': ode, 'melody_track': 'melody', 'bars': None, 'meter': '4/4', 'tempo_bpm': 104,
     'percussive': True, 'beat_target': 'snappy',
     'source': 'the "Ode to Joy" theme from the last movement of Symphony No. 9 by Ludwig van Beethoven (1770-1827, '
               'public domain), arranged', 'licence': OUR_LICENCE},
    {'stem': 'cal_04_minuet', 'title': 'Minuet', 'tap': 'Tap every note of the melody (oboe)', 'kind': 'midi',
     'compose': minuet, 'melody_track': 'melody', 'bars': None, 'meter': '3/4', 'tempo_bpm': 112,
     'percussive': False, 'beat_target': None,
     'source': 'melody after the Minuet in G major BWV Anh. 114 by Christian Petzold (1677-1733, public domain), '
               'arranged', 'licence': OUR_LICENCE},
]
JSON_KEYS = ('stem', 'title', 'tap', 'meter', 'tempo_bpm', 'melody_track', 'bars', 'percussive', 'beat_target',
             'source', 'licence')


def licenses_md(soundfont_sha):
    lines = ['# Calibration material: sources and licences', '',
             'Generated by `tools/make_calibration.py` (do not edit by hand). Nothing here comes from jw.org.', '']
    for p in PIECES:
        lines += [f'## {p["stem"]} - {p["title"]}', '', f'* Source: {p["source"]}.', f'* Licence: {p["licence"]}.']
        if p['kind'] == 'midi':
            lines.append(f'* MIDI: `src/{p["stem"]}.mid` (written by the tool, same licence).')
            lines.append(f'* Rendered with the SoundFont {SOUNDFONT_NAME} ({SOUNDFONT_URL}, sha256 {soundfont_sha}),'
                         ' whose licence allows any use of music made with it, private or commercial.')
        lines.append('')
    return '\n'.join(lines)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(out=CAL, soundfont=SOUNDFONT, render_fn=render, beat_fn=beat_scores, log=print):
    """Writes every piece (MIDI, MP3, marks), runs the self-checks, writes calibration.json and LICENSES.md."""
    import mido
    out = Path(out)
    (out / 'src').mkdir(parents=True, exist_ok=True)
    sf_sha = sha256(soundfont)
    pieces, mp3s = [], []
    for spec in PIECES:
        if spec['kind'] == 'beeps':
            beeps = morse_beeps()
            ref = [t for t, _ in beeps]
            y = beep_audio(beeps)
        else:
            src = out / 'src' / f'{spec["stem"]}.mid'
            spec['compose']().save(str(src))
            events = prepared(mido.MidiFile(str(src)), spec['bars'])
            ref = reference(events, spec['melody_track'])
            y = render_fn(events, soundfont)
        y = normalise(y)
        mp3 = out / f'{spec["stem"]}.mp3'
        audio.encode(mp3, y, SR, 'mp3', bitrate=BITRATE)
        (out / f'{spec["stem"]}_marks.txt').write_text(taps.marks_text(ref), encoding='utf-8')
        checks = check_piece(spec, y, mp3, ref)
        entry = {k: spec.get(k) for k in JSON_KEYS}
        entry.update(duration_s=round(len(y) / SR, 3), n_ref=len(ref), checks=checks)
        pieces.append(entry)
        mp3s.append(mp3)
        log(f'{spec["stem"]}: {len(ref)} onsets, {len(y) / SR:.1f} s, {checks}')
    scores = beat_fn(mp3s)
    for p in pieces:
        p['beat'] = scores[p['stem']]
        log(f'{p["stem"]}: beat tightness {p["beat"]}')
    check_beat(pieces)
    doc = {'sample_rate': SR, 'lead_s': LEAD_S, 'merge_s': MERGE_S,
           'soundfont': {'name': SOUNDFONT_NAME, 'url': SOUNDFONT_URL, 'sha256': sf_sha}, 'pieces': pieces}
    (out / 'calibration.json').write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    (out / 'LICENSES.md').write_text(licenses_md(sf_sha), encoding='utf-8')
    return doc


# --------------------------------------------------------------------------- shared test vectors of the computation

VECTOR_SEED = 7


def _taps_like(ref, offset_s, jitter_s, rng, drop=0.0, extra=0):
    """Simulated taps: every reference onset + offset + Gaussian jitter (ms precision like the tap files), a
    fraction `drop` left out, `extra` stray taps at random places."""
    out = [r + offset_s + rng.normal(0, jitter_s) for r in ref if rng.random() >= drop]
    if ref:
        out += list(rng.uniform(ref[0], ref[-1], extra))
    return sorted(round(float(t), 3) for t in out)


def vector_cases(out=CAL):
    """The inputs of the shared calibration test vectors: the reference onsets of the committed pieces with
    simulated taps, plus small hand-made edge cases. [(name, [(stem, taps, ref, beat)])]."""
    doc = json.loads((Path(out) / 'calibration.json').read_text(encoding='utf-8'))
    refs = [(p['stem'], [round(t, 3) for t in taps.parse_marks(Path(out) / f'{p["stem"]}_marks.txt')],
             p['beat']['score']) for p in doc['pieces']]
    rng = np.random.default_rng(VECTOR_SEED)
    steady = [(s, _taps_like(r, 0.050, 0.015, rng, drop=0.05, extra=3), r, b) for s, r, b in refs]
    # a later tap on soft attacks: a beat-0 piece +80 ms, the snappy pieces +40 ms
    by_beat = [(s, _taps_like(r, 0.080 - 0.0004 * b, 0.012, rng), r, b) for s, r, b in refs]
    s0, r0, b0 = refs[0]
    s1, r1, b1 = refs[1]
    failing = [(s0, _taps_like(r0, 0.040, 0.010, rng, drop=0.5), r0, b0),                        # coverage
               (s1, sorted(round(r + 0.05 + (-0.08, -0.05, 0.0, 0.05, 0.08)[i % 5], 3) for i, r in enumerate(r1)),
                r1, b1)]                                                                                # MAD
    edges = [('greedy', [1.05, 1.06, 1.55, 3.0], [1.0, 1.5, 2.0], None),
             ('no_taps', [], [1.0, 2.0], 10.0),
             ('far_only', [5.0], [1.0, 2.0], 20.0),
             ('no_ref', [1.0], [], None),
             ('early', [0.93, 1.42, 1.94, 2.45, 2.91], [1.0, 1.5, 2.0, 2.5, 3.0], 50.0)]
    return [('steady', steady), ('beat_dependent', by_beat), ('failing', failing), ('edges', edges)]


def _stored(pieces, fit, offset):
    """A minimal stored entry: (beat, median_ms, valid) per piece."""
    return {'offset_ms': offset, 'fit': fit,
            'pieces': {f'p{i}': {'valid': v, 'beat': b, 'median_ms': m} for i, (b, m, v) in enumerate(pieces)}}


def offset_entries(cases):
    """The stored entries of the `tap_offset_ms` vectors: those of the computed cases plus hand-made ones (a fit
    that follows its pieces, one that does not, an invalid piece off the line, no fit, no offset)."""
    out = [(c['name'], {k: c['overall'][k] for k in ('offset_ms', 'fit', 'pieces')}) for c in cases]
    s22 = [(0.0, -25.4, True), (49.4, -56.6, True), (85.3, -78.3, True), (100.0, -75.9, True)]
    out += [('follows', _stored(s22, {'a': -27.41, 'b': -0.539}, -57.0)),
            ('misses', _stored([(85.3, -43.6, True), (0.0, 17.4, True), (100.0, -8.7, True), (49.4, -38.1, True)],
                               {'a': 3.32, 'b': -0.368}, -17.7)),
            ('invalid_off_line', _stored(s22 + [(50.0, 100.0, False)], {'a': -27.41, 'b': -0.539}, -57.0)),
            ('no_valid_piece', _stored([(0.0, 1.0, False)], {'a': 0.0, 'b': 0.0}, 5.0)),
            ('no_fit', _stored([], None, -30.0)),
            ('no_offset', _stored([], None, None))]
    return out


def vectors(out=CAL):
    """The vectors document: inputs, the expected pairs of `calibration.match` and the `calibration.overall`, and
    the expected `calibration.tap_offset_ms` of stored entries at a few song scores."""
    from sjjrs import calibration as C
    cases = []
    for name, pieces in vector_cases(out):
        results = {s: C.piece_result(t, r, b) for s, t, r, b in pieces}
        cases.append({'name': name,
                      'pieces': [{'stem': s, 'taps': t, 'ref': r, 'beat': b} for s, t, r, b in pieces],
                      'pairs': {s: [[i, j] for i, j, _ in C.match(t, r)] for s, t, r, _ in pieces},
                      'overall': C.overall(results)})
    offsets = [{'name': name, 'entry': e, 'residual_ms': C.fit_residual_ms(e),
                'offsets': [[score, C.tap_offset_ms(e, score)] for score in (0.0, 37.5, 100.0, None)]}
               for name, e in offset_entries(cases)]
    return {'about': 'Shared test vectors of tools/sjjrs/calibration.py and its Java twin Calibration.java; written '
                     'by tools/make_calibration.py --vectors (do not edit by hand).',
            'tolerance': 1e-9, 'cases': cases, 'tap_offsets': offsets}


def write_vectors(out=CAL):
    path = Path(out) / 'test_vectors.json'
    path.write_text(json.dumps(vectors(out), indent=1) + '\n', encoding='utf-8')
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--soundfont', default=str(SOUNDFONT), help='the GeneralUser GS .sf2 file')
    ap.add_argument('--out', default=str(CAL), help='output folder (default: calibration/)')
    ap.add_argument('--vectors', action='store_true',
                    help='only rewrite test_vectors.json (the shared tests of the calibration computation)')
    a = ap.parse_args(argv)
    if a.vectors:
        print(write_vectors(Path(a.out)))
        return 0
    if not Path(a.soundfont).exists():
        raise SystemExit(f'SoundFont missing: {a.soundfont} (see the module docstring for where to get it)')
    build(Path(a.out), Path(a.soundfont))
    write_vectors(Path(a.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
