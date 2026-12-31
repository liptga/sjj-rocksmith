"""The check-audio player of the window (sounddevice / soundfile); no Tk.

An arrangement preview (metronome + one synthesized part) and the song's recording are two files on one timeline; the player
mixes them in its stream callback, each with its own volume."""
import threading

import numpy as np
import sounddevice as sd
import soundfile as sf


MAX_GAIN = 1.0                         # the file as it is: no boost, so a track alone never clips
RECORDING_GAIN = 0.7                   # the recording's level in the arrangement previews that had it mixed in
PART_GAIN = 1.0


def _clamp_gain(g):
    return max(0.0, min(float(g), MAX_GAIN))


def _read_mono(path):
    data, sr = sf.read(str(path), dtype='float32', always_2d=True)
    return np.ascontiguousarray(data.mean(axis=1), dtype=np.float32), sr


def _resample(y, sr, to_sr):
    """y at `to_sr` (linear interpolation: the two check files of a song normally share one rate)."""
    if sr == to_sr:
        return y
    n = int(round(len(y) * to_sr / sr))
    return np.interp(np.arange(n) * (sr / to_sr), np.arange(len(y)), y).astype(np.float32)


def fmt_mmss(seconds):
    m, s = divmod(int(round(max(0.0, seconds))), 60)
    return f'{m:02d}:{s:02d}'


class CheckPlayer:
    """Plays a check mp3, mixed with the song's recording, through sounddevice (the whole files decoded into memory
    by soundfile first), with two volumes that act at once, pause/resume and seeking: the stream's own callback always reads from the current `pos` (in samples), so
    pausing is just stopping the stream and resuming is starting it again, and seeking is only ever a write to
    `pos` - whether the stream is currently running or not."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = None                       # the arrangement preview (metronome + part)
        self.recording = None                  # the recording, as long as `data`; None without a recording file
        self.sr = None
        self.pos = 0.0
        self.stream = None
        self.path = None
        self.part_gain = PART_GAIN
        self.recording_gain = RECORDING_GAIN

    def set_part_gain(self, g):
        self.part_gain = _clamp_gain(g)

    def set_recording_gain(self, g):
        self.recording_gain = _clamp_gain(g)

    def load(self, part_path, recording_path=None):
        """Loads the arrangement preview and, when given, the recording (resampled to the track's rate; the shorter of the
        two is padded with silence). Without a recording the arrangement preview plays alone."""
        self.close()
        data, sr = _read_mono(part_path)
        recording = None
        if recording_path is not None:
            recording = _resample(*_read_mono(recording_path), sr)
            n = max(len(data), len(recording))
            data = np.pad(data, (0, n - len(data)))
            recording = np.pad(recording, (0, n - len(recording)))
        self.data, self.recording = data, recording
        self.sr = sr
        self.pos = 0.0
        self.path = part_path

    def duration(self):
        return len(self.data) / self.sr if self.data is not None else 0.0

    def position(self):
        with self.lock:
            return self.pos / self.sr if self.sr else 0.0

    def seek(self, seconds):
        if self.sr is None:
            return
        with self.lock:
            self.pos = max(0.0, min(seconds * self.sr, len(self.data) - 1))

    def active(self):
        return self.stream is not None and self.stream.active

    def play(self):
        """(Re)starts playback from the current position; a fresh OutputStream the first time, otherwise the
        same one (sounddevice streams can be stopped and started again)."""
        if self.data is None:
            return
        if self.stream is None:
            n = len(self.data)

            def callback(outdata, frames, time_info, status):
                with self.lock:
                    idx = min(int(self.pos), n)
                end = min(idx + frames, n)
                count = end - idx
                mix = self.part_gain * self.data[idx:end]
                if self.recording is not None:
                    mix += self.recording_gain * self.recording[idx:end]
                outdata[:count, 0] = np.clip(mix, -1.0, 1.0)
                if count < frames:
                    outdata[count:, 0] = 0
                with self.lock:
                    self.pos = end
                if end >= n:
                    raise sd.CallbackStop

            self.stream = sd.OutputStream(samplerate=self.sr, channels=1, dtype='float32', callback=callback)
        self.stream.start()

    def pause(self):
        if self.stream is not None:
            self.stream.stop()

    def close(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        self.data = self.recording = self.sr = self.path = None
        self.pos = 0.0
