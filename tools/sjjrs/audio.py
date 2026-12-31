"""Audio: the Rocksmith OGG (recording with a leading silence) and the check files used to hear whether the
alignment is right: the recording once per song (`check_recording`) and, per arrangement, the metronome + the
synthesized part (`check_part`; the lyric timing: `check_vocals`), all on the same timeline and of the same length, so a
player can sound the two together and set the recording's volume.

Techniques in the check audio (`_note_tone`, `_strum_tone`): a palm-muted note or strum sounds short (a third of its
length) and softer, a harmonic sounds its `midi` (the sounding pitch) with a bell-like envelope (few overtones, slow
decay; a harmonic strum, Strum.harmonic, likewise on every string), a tremolo note is re-struck every sixteenth of
a beat (at most TREMOLO_MAX_RATE strikes a second), a slapped or popped note is a plain, accented note. A sliding strum
(Strum.slide_to) rings over its whole length and glides, on every string rsxml gives a slideTo, by its fret offset
over the last GLIDE_SHARE of it (at most GLIDE_MAX seconds), so it reaches the target pitch as the next strum sounds.
A fret-hand-muted dead note (Note.mute) or scratch strum (Strum.mute, every string) sounds no pitch: a short click
(`_click`, MUTE_CLICK seconds of low-passed noise with a fast decay, the same noise every time so the output is
reproducible); a slapped / popped dead note is ACCENT_AMP louder. A bent note (Note.bend) starts at its fretted
`midi` and rises by its half steps over the first GLIDE_SHARE of it (at most GLIDE_MAX seconds).
A part without these flags renders exactly as before."""
import os
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np

from . import chords as CH


def _numba_warm_up():
    """Run every librosa function with a numba-cached kernel the song workers use (onset detection with peak picking
    and backtracking, pYIN with its local minima and Viterbi) once on a second of noise."""
    y = (np.random.default_rng(0).standard_normal(22050) * 0.1).astype(np.float32)
    librosa.onset.onset_detect(y=y, sr=22050, units='time', backtrack=True)
    librosa.pyin(y, fmin=40, fmax=400, sr=22050, frame_length=2048)


def numba_cache_files():
    """librosa's numba cache files (in the __pycache__ folders of the installed package)."""
    root = Path(librosa.__file__).parent
    return [p for pat in ('*.nbi', '*.nbc') for p in root.rglob(pat)]


WARM_UP_CODE = 'import sys; sys.path.insert(0, sys.argv[1]); from sjjrs import audio; audio._numba_warm_up()'


def warm_numba():
    """Compile librosa's numba kernels before worker processes start. numba writes its on-disk cache without a lock:
    many workers compiling the same kernel at once (the first run of a fresh install) can leave a cache file that
    crashes every later process that loads it (a Windows access violation, the pool then breaks). The warm-up runs in
    a child process, so a cache that is already broken only kills the child: its files are deleted and the warm-up
    runs once more."""
    cmd = [sys.executable, '-c', WARM_UP_CODE, str(Path(__file__).resolve().parents[1])]
    if subprocess.run(cmd).returncode == 0:
        return
    for p in numba_cache_files():
        p.unlink(missing_ok=True)
    print('librosa numba cache was broken: deleted and rebuilt', flush=True)
    subprocess.run(cmd, check=True)


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def duration(path):
    """Length of an audio file in seconds."""
    import soundfile as sf
    return sf.info(str(path)).duration


def encode(path, data, sr, kind, bitrate='64k'):
    """data: float array (samples, channels). kind: 'ogg' (Vorbis q6, for Rocksmith) or 'mp3' (small check file;
    `bitrate` is the MP3 bit rate). Encodes to a temporary file first and only replaces `path` once ffmpeg has
    exited cleanly, so a crashed or killed encode (several run in parallel under --jobs) never leaves a truncated
    file at the final path."""
    path = Path(path)
    data = np.atleast_2d(np.asarray(data, dtype='<f4'))
    if data.shape[0] < data.shape[1]:
        data = data.T
    ch = data.shape[1]
    codec = ['-c:a', 'libvorbis', '-q:a', '6'] if kind == 'ogg' else ['-c:a', 'libmp3lame', '-b:a', bitrate]
    tmp = path.with_name(f'{path.stem}.{os.getpid()}.part{path.suffix}')
    cmd = [ffmpeg_exe(), '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(sr), '-ac', str(ch), '-i', '-',
           *codec, str(tmp)]
    try:
        subprocess.run(cmd, input=np.ascontiguousarray(data).tobytes(), check=True)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def load_stereo(path, sr=44100):
    y, _ = librosa.load(path, sr=sr, mono=False)
    y = np.atleast_2d(y)
    if y.shape[0] == 1:
        y = np.repeat(y, 2, axis=0)
    return y


def rocksmith_ogg(path, mp3_path, shift, sr=44100, retries=3, y=None):
    """The recording preceded by `shift` seconds of silence (a negative shift cuts the start). A bad encode (an
    ffmpeg run starved or interrupted under --jobs parallelism, duration out by more than a second) is retried
    a few times before giving up, since it is normally a transient glitch, not a reproducible one.
    `y`: the already decoded stereo signal (shape (2, n) at `sr`); when given, the mp3 is not decoded again."""
    if y is None:
        y = load_stereo(mp3_path, sr)
    if shift >= 0:
        y = np.concatenate([np.zeros((2, int(round(shift * sr)))), y], axis=1)
    else:
        y = y[:, int(round(-shift * sr)):]
    expected = y.shape[1] / sr
    for _ in range(retries):
        encode(path, y.T, sr, 'ogg')
        got = duration(path)
        if abs(got - expected) <= 1.0:
            return expected
    raise RuntimeError(f'{path}: encoded to {got:.1f} s but expected {expected:.1f} s after {retries} '
                       f'attempts (ffmpeg kept producing a bad file)')


# --------------------------------------------------------------------------- synthesis for the check files

def _hz(m):
    return 440.0 * 2 ** ((np.asarray(m, dtype=float) - 69) / 12)


GLIDE_SHARE = 0.35                                         # a sliding strum glides over this share of its length
GLIDE_MAX = 0.3                                            # ... but at most this many seconds


def _tone(out, sr, t0, dur, midi, amp, decay, harm=(1.0, 0.5, 0.33, 0.2), release=0.06, glide=0, bend=0):
    """Add one tone; `glide`: semitones the pitch slides by over the end of `dur` (GLIDE_SHARE, GLIDE_MAX); `bend`:
    semitones it rises by over the start of `dur` (a bent note, the same span)."""
    i0 = int(t0 * sr)
    n = int(min(dur + release, 6.0) * sr)
    if i0 < 0 or n <= 8 or i0 + n >= len(out):
        return
    k = np.arange(n) / sr
    f = _hz(midi)
    env = np.minimum(1, k / 0.006) * np.exp(-k * decay)
    if dur < 6.0:
        env = env * np.clip((dur + release - k) / release, 0, 1)
    if glide or bend:
        span = min(dur * GLIDE_SHARE, GLIDE_MAX)
        pitch = midi + glide * np.clip((k - (dur - span)) / span, 0, 1) + bend * np.clip(k / span, 0, 1)
        phase = 2 * np.pi * np.concatenate(([0.0], np.cumsum(_hz(pitch))[:-1])) / sr      # 0 at k = 0, as below
        w = sum(a * np.sin((j + 1) * phase) for j, a in enumerate(harm))
    else:
        w = sum(a * np.sin(2 * np.pi * (j + 1) * f * k) for j, a in enumerate(harm))
    out[i0:i0 + n] += amp * env * w


PALM_MUTE_LENGTH = 1 / 3                                   # a palm-muted note sounds this share of its length
PALM_MUTE_AMP = 0.6                                        # ... this loud
HARMONIC_HARM = (1.0, 0.08)                                # a harmonic: nearly a sine (bell-like)
HARMONIC_DECAY = 0.7                                       # ... that rings longer
ACCENT_AMP = 1.3                                           # a slapped / popped note
TREMOLO_PER_BEAT = 4                                       # tremolo strikes per beat (sixteenths)
TREMOLO_MAX_RATE = 12.0                                    # strikes a second at most
MUTE_CLICK = 0.04                                          # a dead note / scratch: seconds of noise
MUTE_AMP = 0.8                                             # ... this loud (of the tone's amplitude)
MUTE_DECAY = 120.0                                         # ... decaying this fast (1/s)
MUTE_SMOOTH = 6                                            # ... low-passed by a moving average of this many samples


def _click(out, sr, t0, amp):
    """Add a pitchless click at `t0`: a burst of filtered noise (a dead note or one string of a scratch)."""
    i0 = int(t0 * sr)
    n = int(MUTE_CLICK * sr)
    if i0 < 0 or n <= 8 or i0 + n >= len(out):
        return
    noise = np.random.default_rng(7).uniform(-1, 1, n + MUTE_SMOOTH - 1)
    noise = np.convolve(noise, np.ones(MUTE_SMOOTH) / MUTE_SMOOTH, mode='valid')
    k = np.arange(n) / sr
    env = np.minimum(1, k / 0.002) * np.exp(-k * MUTE_DECAY)
    w = env * noise
    out[i0:i0 + n] += amp * MUTE_AMP * w / max(1e-9, float(np.abs(w).max()))   # its peak: amp * MUTE_AMP


def _beat_seconds(plan):
    times = getattr(plan, 'times', ())
    return float(np.median(np.diff(times))) if len(times) > 2 else 0.75


def _strum_tone(out, sr, t0, dur, midi, amp, decay, harm, st, glide=0):
    """One string of a strum; a palm-muted strum (`st.palm_mute`) sounds short and soft, a scratch (`st.mute`) a
    click; `glide`: see _tone."""
    if getattr(st, 'mute', False):
        _click(out, sr, t0, amp)
        return
    if getattr(st, 'palm_mute', False):
        dur, amp = dur * PALM_MUTE_LENGTH, amp * PALM_MUTE_AMP
    _tone(out, sr, t0, dur, midi, amp, decay, harm=harm, glide=glide)


def _strum_glide(part, st, fret, length, dur):
    """(duration, glide semitones) of one string of a strum: a string that slides (rsxml._chord_slide) rings over the
    whole strum (`length`) and glides by the offset; any other keeps `dur` and no glide."""
    from .rsxml import _chord_slide
    off = getattr(st, 'slide_to', None)
    if off and _chord_slide(fret, off, part.capo, length):
        return length, off
    return dur, 0


def _note_tone(out, sr, t0, dur, midi, amp, decay, harm, nt, beat):
    """One note with its techniques (see the module docstring); `beat`: a beat in seconds (tremolo)."""
    if getattr(nt, 'palm_mute', False):
        dur, amp = dur * PALM_MUTE_LENGTH, amp * PALM_MUTE_AMP
    if getattr(nt, 'harmonic', False):
        harm, decay = HARMONIC_HARM, HARMONIC_DECAY
    if getattr(nt, 'slap', False) or getattr(nt, 'pop', False):
        amp *= ACCENT_AMP
    if getattr(nt, 'mute', False):
        _click(out, sr, t0, amp)
        return
    if getattr(nt, 'tremolo', False):
        step = max(beat / TREMOLO_PER_BEAT, 1 / TREMOLO_MAX_RATE)
        for k in range(max(1, int(dur / step + 1e-9))):
            _tone(out, sr, t0 + k * step, min(step, dur - k * step), midi, amp, decay, harm=harm)
        return
    bend = getattr(nt, 'bend', 0)
    _tone(out, sr, t0, dur, midi, amp, decay, harm=harm, **({'bend': bend} if bend else {}))


def _synth_notes(out, sr, plan, part, dur_max, midi_shift, amp, decay, harm):
    from .rsxml import seg_events
    beat = _beat_seconds(plan)
    for si, nt, ps, pe in seg_events(part.notes, plan, lambda x: x.start, lambda x: x.end):
        t0, t1 = float(plan.time_at(ps)), float(plan.time_at(pe))
        _note_tone(out, sr, t0, min(t1 - t0, dur_max), nt.midi + midi_shift, amp, decay, harm, nt, beat)


def _synth_bass(out, sr, plan, part):
    from .rsxml import seg_events
    _synth_notes(out, sr, plan, part, 2.5, 12, 0.30, 1.8, (1.0, 0.35))      # an octave up
    for si, st, ps, pe in seg_events(part.strums, plan, lambda x: x.start, lambda x: x.end):
        t0, t1 = float(plan.time_at(ps)), float(plan.time_at(pe))
        for s, fr in enumerate(part.templates[st.chord].frets):
            if fr >= 0:
                dur, gl = _strum_glide(part, st, fr, t1 - t0, min(t1 - t0, 2.5))
                _strum_tone(out, sr, t0, dur, part.open[s] + fr + 12, 0.22, 1.8, (1.0, 0.35), st, gl)


def _synth_guitar_copy(out, sr, plan, part):
    from .rsxml import seg_events
    _synth_notes(out, sr, plan, part, 2.5, 0, 0.12, 2.6, (1.0, 0.4, 0.2))
    for si, st, ps, pe in seg_events(part.strums, plan, lambda x: x.start, lambda x: x.end):
        t0, t1 = float(plan.time_at(ps)), float(plan.time_at(pe))
        for s, fr in enumerate(part.templates[st.chord].frets):
            if fr >= 0:
                dur, gl = _strum_glide(part, st, fr, t1 - t0, min(t1 - t0, 2.5))
                _strum_tone(out, sr, t0, dur, part.open[s] + fr, 0.1, 2.2, (1.0, 0.4, 0.2), st, gl)


def _synth_rhythm(out, sr, plan, part):
    from .rsxml import seg_events
    from .arrange import HARMONIC_INTERVAL
    for si, st, ps, pe in seg_events(part.strums, plan, lambda x: x.start, lambda x: x.end):
        t0, t1 = float(plan.time_at(ps)), float(plan.time_at(pe))
        for s, fr in enumerate(part.templates[st.chord].frets):
            if fr < 0:
                continue
            if getattr(st, 'harmonic', False):          # a struck set of natural harmonics (rhythm_harmonics)
                midi = CH.OPEN[s] + part.capo + HARMONIC_INTERVAL[fr]
                _strum_tone(out, sr, t0 + 0.012 * s, min(t1 - t0, 1.6), midi, 0.07, HARMONIC_DECAY, HARMONIC_HARM, st)
                continue
            midi = CH.OPEN[s] + (fr if fr > 0 else part.capo)
            dur, gl = _strum_glide(part, st, fr, t1 - t0 - 0.012 * s, min(t1 - t0, 1.6))
            _strum_tone(out, sr, t0 + 0.012 * s, dur, midi, 0.07, 2.6, (1.0, 0.4, 0.2), st, gl)


def synth_part(part, tl, sr):
    """Render a part (notes or strums) in recording time, without the Rocksmith shift."""
    plan = tl.plan
    out = np.zeros(int((plan.duration + 2) * sr))
    if part.name.startswith('bass'):
        _synth_bass(out, sr, plan, part)
    elif 'source' in getattr(part, 'info', ()):            # a bass part on the guitar (arrange.on_guitar): pitches already + 12
        _synth_guitar_copy(out, sr, plan, part)
    elif part.name in ('lead', 'lead_expr', 'lead_descant', 'lead_tremolo', 'lead_fills'):
        _synth_notes(out, sr, plan, part, 3.0, 0, 0.22, 1.2, (1.0, 0.45, 0.25))
        if getattr(part, 'strums', None):                   # lead_fills' double stops (none in the others)
            _synth_rhythm(out, sr, plan, part)
    elif part.name in ('rhythm_arp', 'rhythm_arp_expr', 'rhythm_roll'):   # plucked single notes with the rhythm's guitar sound
        _synth_notes(out, sr, plan, part, 1.6, 0, 0.12, 2.6, (1.0, 0.4, 0.2))
    else:
        _synth_rhythm(out, sr, plan, part)
        # every single note too, whatever the part: sus resolutions, picked bass notes, a lone inner voice, Travis
        # plucks, the bossa's thumb, rhythm_finger's picked chord tones, the melody notes of the melody-chord leads ...
        # (a list of names here once left rhythm_finger silent and lead_melody_chords without its melody)
        _synth_notes(out, sr, plan, part, 1.6, 0, 0.12, 2.6, (1.0, 0.4, 0.2))
    return out


def synth_vocals(items, plan, sr):
    """Render the vocal syllables (items: [(perf_start, perf_end, text)], see sjj_rs.process_song) as a
    short blip per syllable onset - not intelligible speech, just a timing marker to hear whether the
    printed lyric's syllable falls where the recording actually sings it. A line-ending syllable ('+',
    see arrange.vocals_for_verse) gets a slightly higher pitch, as a landmark for following along."""
    n = int((plan.duration + 2) * sr)
    out = np.zeros(n)
    for ps, pe, text in items:
        t0 = float(plan.time_at(ps))
        dur = min(float(plan.time_at(pe)) - t0, 0.5)
        midi = 76 if text.endswith('+') else 72
        _tone(out, sr, t0, max(dur, 0.08), midi, 0.16, 4.0, harm=(1.0, 0.3))
    return out


def check_vocals(sr, tl, items, n, clicks=None):
    """Metronome + the vocal syllable blips (see synth_vocals), n samples - the same check-file idea as
    check_part, for the lyric timing instead of an instrument part. `clicks`: see check_part."""
    return _metronome_and(synth_vocals(items, tl.plan, sr), sr, tl, n, clicks)


def click_track(tl, sr, n):
    out = np.zeros(n)
    t_of = lambda p: float(tl.plan.time_at(p))
    for k, b in enumerate(tl.bars):
        from .score import pulse_length
        pl = float(pulse_length(b['ts']))
        for j in range(max(1, int(round(b['len'] / pl)))):
            t = t_of(b['pos'] + j * pl)
            i0 = int(t * sr)
            m = int(0.03 * sr)
            if i0 < 0 or i0 + m >= n:
                continue
            kk = np.arange(m) / sr
            f, a = (1600, 0.30) if j == 0 else (1000, 0.18)
            out[i0:i0 + m] += a * np.sin(2 * np.pi * f * kk) * np.exp(-kk * 120)
    return out


def _clicks_for(clicks, tl, sr, n):
    """The click track of at least n samples: the given one (zero-padded when shorter) or a fresh one."""
    if clicks is None:
        return click_track(tl, sr, n)
    if len(clicks) < n:
        clicks = np.pad(clicks, (0, n - len(clicks)))
    return clicks


def _normalised(y):
    """y attenuated (never amplified) to a peak of at most 0.98: the level rule of every check file."""
    return y / max(1.0, np.abs(y).max(initial=0.0) / 0.98)


def _metronome_and(syn, sr, tl, n, clicks):
    """The metronome + syn as exactly n samples (syn padded or cut), so every arrangement preview of a song starts at the same
    time and has the recording's length."""
    syn = np.pad(syn[:n], (0, max(0, n - len(syn))))
    return _normalised(syn + _clicks_for(clicks, tl, sr, n)[:n])


def check_part(sr, tl, part, n, clicks=None):
    """Metronome (accent on the bar line) + the part, n samples (the recording's length; the recording itself is not
    in it, see check_recording). `clicks` is a precomputed click_track (computed once per song by the caller; only its
    first n samples are used, a shorter one is zero-padded)."""
    return _metronome_and(synth_part(part, tl, sr), sr, tl, n, clicks)


def check_recording(y_mono):
    """The recording as its own check file (one per song), which the players mix with the arrangement previews."""
    return _normalised(y_mono)
