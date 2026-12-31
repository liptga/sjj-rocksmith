"""The tap window of the GUI: play a recording (optionally slowed down) and tap its note onsets by ear.

It is opened from the main window (tools/sjj_gui.py) by clicking the ✔ / ✘ in the Tap File column of a song's row:
`load_song` decodes the recording, computes its spectrogram and finds its lyrics (in a background thread),
`choose_start` asks how to go on when the song already has taps (Continue / Edit / Start over, like the phone), then
`TapWindow` shows the same tap screen as the Android app (docs/android-tap-marker.md): the scrolling spectrogram with the green "now" line, the taps as lines, the previous / current / next lyric line and a seek bar.
While playing, Space or a mouse button on the picture is a tap; while stopped, dragging or the mouse wheel moves
through the song and the buttons edit the taps (`sjjrs.tapedit`). Unlike the phone nothing is saved automatically:
**Save** writes `data/mp3/sjjm_H_NNN_marks.txt` and closes the window, **◀ Back** / Escape / the close button close it
without saving (after asking when the taps were changed).

`TapPlayer` is the playback engine (no Tk): the whole song is decoded into memory before playback (no disk I/O
while playing) and runs through a `sounddevice` output stream with a small block size and 'low' latency. Speed
changes act immediately and do NOT preserve pitch (plain linear resampling) - good enough for hearing where a fast
line's notes fall. With the click on, a short 1.8 kHz click is mixed in at every earlier tap, exactly like the
Android app's `Player`.

Latency compensation: a tap does not take the position the callback has reached (that is a buffer ahead of what is
audible) but the position that is being heard at the PortAudio stream time of the key press: every callback logs the
DAC time of its buffer, and `sjjrs.playpos.heard_position` interpolates between those entries; if the host API
reports no DAC times, the output latency of the stream is subtracted instead. On Windows the time the input event
spent in the Tk queue is subtracted as well (`event_delay_s`: Tk's `event.time` is the `GetMessageTime()` of the
event). The user's own delay is calibrated (tools/tap_calibration.py): every Play takes
the stored calibration of the current output and the song's beat tightness score (`calibration/song_beat_scores.json`)
and `sjjrs.calibration.tap_offset_ms` gives the delay `calib_s` that `TapPlayer.tap_s` subtracts in wall-clock time,
so the tap files hold absolute note onsets.

Output device: with a `guard` (tools/tap_calibration.py `OutputGuard`) every Play first checks the current audio
output; an output without a calibration stops the window from playing until it is calibrated
(`require_calibration`), since the tap delay depends on the output.
"""
import bisect
import ctypes
import gc
import os
import sys
import threading
import time
import traceback
from ctypes import wintypes
from collections import deque
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

import numpy as np
import sounddevice as sd
import soundfile as sf
from PIL import Image, ImageTk

import beat_tightness
from sjjrs import calibration, config, lyrics, spectro, taps as tapfiles
from sjjrs.playpos import heard_position
from sjjrs.tapedit import SCOPES, NoTap, Taps
from sjjrs.winpos import place_window, save_window


START_OVER = 'Start over'   # label of the restart button / dialog choice
BLOCKSIZE = 256  # frames per callback; ~6 ms at 44.1 kHz
CLICK_LEN = 1100            # samples of the click (25 ms at 44.1 kHz)
MAX_EVENT_DELAY_MS = 250    # a longer measured queue delay is not trusted (clock mismatch): no compensation
PRELOAD_S = 0.008            # time per frame spent on making tiles of the rest of the song
TILE_PX = 512               # width of a spectrogram tile
FRAME_MS = 16               # redraw interval of the tap window (with the 1 ms timer: about 60 frames a second)
STALL_S = 0.03              # trace only: a tick this late (s) gets a stack sample of the main thread
SMOOTH_GAIN = 0.1           # per frame, how far the shown position is pulled towards the audio position
SMOOTH_SNAP_S = 0.15        # a larger difference is a jump (seek, stall): show the audio position at once
HINT_MS = 2000              # how long a hint stays in the overlay
END_RESTART_S = 0.3         # "Play" this close to the end starts from the beginning
WHEEL_S = 0.25              # one mouse wheel step while stopped
SPEED_MIN, SPEED_MAX, SPEED_STEP = 0.1, 1.0, 0.05
SHIFTS_MS = (-50, -10, 10, 50)
EDIT_HINT = 'Editing works only while playback is stopped.'
NO_SYNC = '(no paragraph sync data for this song)'
NO_TEXT = '(no lyrics text for this song)'
BG = '#000000'
PANEL = '#1c1c1c'
FG = '#ffffff'
DIM = '#aaaaaa'
NOW_COLOUR, TAP_COLOUR, SEL_COLOUR = '#00ff00', '#a0a0a0', '#ffff00'
MONO = ('Consolas', 13)


def fmt_ms(seconds):
    total_ms = round(seconds * 1000)
    m, rem_ms = divmod(total_ms, 60000)
    s, ms = divmod(rem_ms, 1000)
    return f'{m:02d}:{s:02d}.{ms:03d}'


def tap_line(i, t):
    """The line of tap i (0-based) as the tap file and the window show it."""
    return f'{i + 1:3d}  {fmt_ms(t)}  ({t:.3f} s)'


def click_wave(sr):
    """The click played at earlier taps: a decaying 1.8 kHz tone (the Android app's CLICK, as floats)."""
    i = np.arange(CLICK_LEN)
    return (16000 / 32768 * np.sin(2 * np.pi * 1800 * i / sr) * np.exp(-i / 180)).astype(np.float32)


def _tick_count():
    return ctypes.windll.kernel32.GetTickCount()


def event_delay_s(ev_time_ms, tick=None):
    """How long ago (s) the Tk input event with `event.time` = `ev_time_ms` happened. On Windows `event.time` is the
    event's GetMessageTime(), on the same clock as GetTickCount() (both wrap at 2**32 ms); elsewhere, and for a
    delay outside 0..MAX_EVENT_DELAY_MS, 0."""
    if tick is None:
        if sys.platform != 'win32':
            return 0.0
        tick = _tick_count
    d = (tick() - ev_time_ms) & 0xFFFFFFFF
    return d / 1000 if d <= MAX_EVENT_DELAY_MS else 0.0


def smooth_pos(shown, now, measured, speed, gain=SMOOTH_GAIN, snap_s=SMOOTH_SNAP_S):
    """The position (s) to show: the previous shown position `shown` = (pos, time) carried on by the wall clock at
    `speed`, pulled by `gain` towards the audio position `measured`; the audio position itself on the first frame and
    after a jump of more than `snap_s` (a seek, a speed change, a stall)."""
    if shown is None:
        return measured
    est = shown[0] + (now - shown[1]) * speed
    if abs(est - measured) > snap_s:
        return measured
    return est + gain * (measured - est)


def timer_resolution(on):
    """Asks Windows for a 1 ms timer (default 15.6 ms: Tk's `after` then fires at multiples of 15.6 ms, so a requested
    33 ms frame took 46.8 ms). Must be balanced: True at the start, False at the end."""
    if sys.platform == 'win32':
        try:
            getattr(ctypes.windll.winmm, 'timeBeginPeriod' if on else 'timeEndPeriod')(1)
        except (OSError, AttributeError):
            pass


def time_after_callbacks(calls):  # pragma: no cover - trace only
    """Trace only: wraps Tk's `after` so that every timed callback slower than 2 ms is appended to `calls` as (start,
    name, ms); the tick itself (it waits for the screen) is left out. Returns the function that undoes it."""
    original = tk.Misc.after

    def timed_after(self, ms, func=None, *args):
        if func is None:
            return original(self, ms)
        name = getattr(func, '__qualname__', repr(func))

        def wrapper(*a):
            t0 = time.perf_counter()
            try:
                return func(*a)
            finally:
                took = (time.perf_counter() - t0) * 1000
                if took > 2 and not name.endswith('.tick'):
                    calls.append((t0, name, took))
        return original(self, ms, wrapper, *args)

    tk.Misc.after = timed_after
    return lambda: setattr(tk.Misc, 'after', original)


HIGH_PRIORITY_CLASS = 0x80      # Windows process priority classes; REALTIME is only for experiments
REALTIME_PRIORITY_CLASS = 0x100  # (without administrator rights Windows silently gives HIGH instead)
applied_priority = None         # the class the process really got after the last raise_priority()


def raise_priority(previous=None, level=HIGH_PRIORITY_CLASS):
    """Puts this process at high priority and returns the class it had (None where that is not possible); with
    `previous` (the value returned earlier) it sets that class back. While the tap window is open other programs'
    work then waits for the scrolling picture, not the other way round."""
    if sys.platform != 'win32':
        return None
    try:
        kernel = ctypes.windll.kernel32
        # without these types ctypes passes the 64-bit process handle as a 32-bit int and Windows refuses it
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetPriorityClass.argtypes, kernel.GetPriorityClass.restype = [wintypes.HANDLE], wintypes.DWORD
        kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.SetPriorityClass.restype = wintypes.BOOL
        process = kernel.GetCurrentProcess()
        if previous is not None:
            kernel.SetPriorityClass(process, previous)
            return previous
        before = kernel.GetPriorityClass(process)
        ok = before and kernel.SetPriorityClass(process, level)
        global applied_priority
        applied_priority = kernel.GetPriorityClass(process) if ok else None
        return before if ok else None
    except (OSError, AttributeError):
        return None


def vsync_wait():
    """Blocks until the screen's next refresh (Windows DWM); False where that is not available."""
    if sys.platform == 'win32':
        try:
            return ctypes.windll.dwmapi.DwmFlush() == 0
        except (OSError, AttributeError):
            return False
    return False


def trace_report(rows, gc_pauses=()):
    """Text summary of the frames recorded while playing (`SJJ_TAP_TRACE=1`): `rows` are (time s, position s, draw ms,
    speed). Shows where jerky motion comes from: uneven frame intervals (timer), an uneven position step against the
    wall clock (audio clock), or slow drawing."""
    if len(rows) < 3:
        return 'trace: fewer than 3 frames'
    cols = list(zip(*rows))
    t, pos, draw, speed = (np.array(c, dtype=float) for c in cols[:4])
    dt, dp = np.diff(t) * 1000, np.diff(pos) * 1000
    err = dp - dt * speed[1:]          # how far the shown position moved from where the wall clock says it should
    q = lambda a, p: float(np.percentile(a, p))
    stalls = []
    if len(cols) >= 6:         # which frames came late, and did the tiles or the lyric line change around them
        tile, line = cols[4], cols[5]
        for i in np.flatnonzero(dt > 25) + 1:
            changed = [name for name, c in (('tile', tile), ('lyric', line)) if c[i] != c[i - 1] or c[i - 1] != c[i - 2]]
            stalls.append(f'    at {t[i] - t[0]:6.2f} s  {dt[i - 1]:5.1f} ms  {"+".join(changed) or "nothing changed"}')
    return '\n'.join([
        f'trace: {len(rows)} frames over {t[-1] - t[0]:.1f} s',
        f'  frame interval ms   median {q(dt, 50):5.1f}  p95 {q(dt, 95):5.1f}  max {dt.max():5.1f}  '
        f'(over 25 ms: {int((dt > 25).sum())}, over 50 ms: {int((dt > 50).sum())})',
        f'  draw ms             median {q(draw, 50):5.1f}  p95 {q(draw, 95):5.1f}  max {draw.max():5.1f}',
        f'  position step error median {q(np.abs(err), 50):5.1f}  p95 {q(np.abs(err), 95):5.1f}  '
        f'max {np.abs(err).max():5.1f} ms  (backwards steps: {int((dp < 0).sum())}, frozen: {int((dp == 0).sum())})',
    ] + (['  late frames:'] + stalls if stalls else [])
      + (['  garbage collector pauses over 3 ms:'] + [f'    at {at - t[0]:6.2f} s  generation {gen}  {ms:5.1f} ms'
                                                       for at, gen, ms in gc_pauses] if gc_pauses else []))


class TapPlayer:
    """Plays a mono float32 recording from any position at a changeable speed, optionally clicking at taps, and
    knows which position is audible when."""

    def __init__(self, data, sr):
        self.data = np.ascontiguousarray(data, dtype=np.float32)
        self.sr = sr
        self.click_on = False
        self.stream = None
        self.reached_end = False
        self.lock = threading.Lock()
        self.history = deque(maxlen=256)   # (dac_time, first sample position, speed, frames) of the latest callbacks
        self._pos = 0.0                    # position (samples) the callback has reached, or the stop position
        self._speed = 1.0
        self._clicks = np.zeros(0)         # tap positions (samples), ascending
        self._click_at = -1                # index into the click wave while a click sounds
        self._click = click_wave(sr)

    @property
    def speed(self):
        with self.lock:
            return self._speed

    @speed.setter
    def speed(self, value):
        with self.lock:
            self._speed = float(value)

    def set_clicks(self, times_s):
        """The taps (s) to click at; may be changed while playing."""
        self._clicks = np.sort(np.asarray(times_s, dtype=float)) * self.sr

    def duration(self):
        return len(self.data) / self.sr

    def play(self, pos_s):
        """Starts playback at `pos_s` (s), stopping a running one first."""
        self.stop()
        with self.lock:
            self._pos = max(0.0, pos_s * self.sr)
        self.reached_end = False
        self.history.clear()
        self._click_at = -1
        self.stream = sd.OutputStream(samplerate=self.sr, channels=1, dtype='float32', blocksize=BLOCKSIZE,
                                      latency='low', callback=self._callback)
        self.stream.start()

    def _callback(self, outdata, frames, time_info, status):
        with self.lock:
            p, spd = self._pos, self._speed
            self.history.append((time_info.outputBufferDacTime, p, spd, frames))
        n = len(self.data)
        idx = p + np.arange(frames) * spd
        i0 = np.clip(idx.astype(np.int64), 0, n - 2)
        frac = idx - i0
        out = self.data[i0] * (1 - frac) + self.data[i0 + 1] * frac
        out[idx >= n - 1] = 0.0
        self._mix_click(out, p, spd, frames)
        outdata[:, 0] = np.clip(out, -1.0, 1.0)
        new_pos = p + frames * spd
        with self.lock:
            self._pos = min(new_pos, float(n - 1))
        if new_pos >= n - 1:
            self.reached_end = True
            raise sd.CallbackStop

    def _mix_click(self, out, p, spd, frames):
        """Continues a sounding click and starts one at the first tap inside this block (Player.run's rule)."""
        trig = -1
        clicks = self._clicks
        if self.click_on and len(clicks):
            k = np.searchsorted(clicks, p)
            if k < len(clicks) and clicks[k] < p + frames * spd:
                trig = int((clicks[k] - p) / spd)
        wave, c = self._click, self._click_at
        if c >= 0:
            m = min(frames if trig < 0 else trig, len(wave) - c)
            out[:m] += wave[c:c + m]
            c = c + frames if c + frames < len(wave) else -1
        if trig >= 0:
            m = min(frames - trig, len(wave))
            out[trig:trig + m] += wave[:m]
            c = frames - trig if frames - trig < len(wave) else -1
        self._click_at = c

    def active(self):
        return self.stream is not None and self.stream.active

    def heard_s(self, event_delay_s=0.0, calib_s=0.0, extrapolate=False):
        """The position (s) audible `event_delay_s + calib_s` before the current stream time (wall clock, so the
        playback speed is handled exactly); the stop position when stopped. Clamped to the blocks played so far
        unless `extrapolate`."""
        with self.lock:
            p, spd = self._pos, self._speed
            history = list(self.history)
        stream = self.stream
        try:
            pos = heard_position(p, spd, history, self.sr, stream.time - event_delay_s - calib_s, stream.latency,
                                 stream.active, extrapolate)
        except Exception:      # no stream, or a host API without stream time
            pos = p
        return pos / self.sr

    def tap_s(self, event_delay_s=0.0, calib_s=0.0):
        """The position (s) of a tap: the audible position `event_delay_s` (input queue) and `calib_s` (the user's
        calibrated tap delay; negative = taps early, which may need a position past the latest block) before now."""
        return self.heard_s(event_delay_s, calib_s, extrapolate=True)

    def stop(self):
        """Stops playback; the audible position becomes the position (and is returned, in s)."""
        if self.stream is not None:
            heard = self.heard_s()
            self.stream.stop()
            self.stream.close()
            self.stream = None
            with self.lock:
                self._pos = heard * self.sr
        return self.heard_s()


# ---------------------------------------------------------------------------------------------- opening a song
def load_song(cfg, lang, n):
    """Everything the tap window of song n needs (slow: meant for a background thread): the mono recording of the
    tapped language, its spectrogram, the lyric markers on its timeline and the texts of the GUI language `lang`,
    the tap file's path and its taps."""
    data = config.data_dir(cfg)
    rec = cfg['recordings']
    folder = data / rec['dir']
    mp3 = folder / rec['file_pattern'].format(lang=rec['language'], n=n)
    if not mp3.exists():
        raise FileNotFoundError(f'{mp3} is missing - download the resources first.')
    x, sr = sf.read(str(mp3), dtype='float32', always_2d=True)
    audio = np.ascontiguousarray(x.mean(axis=1), dtype=np.float32)
    rgb, hop_s, offset_s = spectro.spectrogram(audio, sr)
    markers, marker_lang = lyrics.song_markers(cfg, data, lang, n)
    path = tapfiles.marks_path(folder, rec['language'], n)
    taps = Taps(duration=len(audio) / sr)
    taps.load(path)
    return SimpleNamespace(n=n, lang=lang, audio=audio, sr=sr, rgb=rgb, hop_s=hop_s, offset_s=offset_s,
                           markers=markers, marker_lang=marker_lang, texts=lyrics.song_texts(data, lang, n),
                           path=path, taps=taps, score=beat_tightness.load_song_scores().get(n))


class ButtonDialog(tk.Toplevel):
    """A small modal question with buttons of its own labels (tkinter.messagebox has only fixed ones); `choice` is
    the label of the pressed button, None when the dialog was closed."""

    def __init__(self, parent, title, message, labels):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.choice = None
        ttk.Label(self, text=message, justify='left', padding=(16, 14, 16, 8)).pack(fill='x')
        row = ttk.Frame(self, padding=(12, 0, 12, 12))
        row.pack()
        self.buttons = {}
        for label in labels:
            b = ttk.Button(row, text=label, command=lambda lb=label: self.pick(lb))
            b.pack(side='left', padx=4)
            self.buttons[label] = b
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', lambda _e: self.destroy())
        self.buttons[labels[0]].focus_set()

    def pick(self, label):
        self.choice = label
        self.destroy()


def ask_buttons(parent, title, message, labels):
    """Shows a ButtonDialog and waits for it; returns the chosen label or None."""
    dlg = ButtonDialog(parent, title, message, labels)
    try:
        dlg.grab_set()
    except tk.TclError:          # the parent is not viewable (hidden test root)
        pass
    parent.wait_window(dlg)
    return dlg.choice


def confirm_start_over(parent, n, count):
    text = f'All {count} taps will be deleted (the file changes only when you press Save). Are you sure?'
    return ask_buttons(parent, f'Song {n}: start over', text, ('Delete', 'Cancel')) == 'Delete'


def choose_start(parent, n, taps):
    """How the tap window of song n opens: ('open', position, clear the taps) or None for "do not open". Without
    taps it opens at the start; otherwise, like the phone, Continue (RESUME_BACK_S before the last tap), Edit (at the
    start), Start over (after a confirmation) or Cancel."""
    if not taps.times:
        return 'open', 0.0, False
    k, last = len(taps.times), taps.times[-1]
    choice = ask_buttons(parent, f'Song {n}', f'Song {n}: {k} taps\nLast tap: {fmt_ms(last)}',
                         ('Continue', 'Edit', START_OVER, 'Cancel'))
    if choice == 'Continue':
        return 'open', taps.resume_pos(), False
    if choice == 'Edit':
        return 'open', 0.0, False
    if choice == START_OVER and confirm_start_over(parent, n, k):
        return 'open', 0.0, True
    return None


# ---------------------------------------------------------------------------------------------- the tap window
class TapWindow(tk.Toplevel):
    """The tap screen of one song (see the module docstring); `on_close(saved)` runs after the window is gone.
    `guard`: the output-device guard (None = no check, e.g. in tests); `calib_s` is the tap delay subtracted at every
    tap (s, positive = the user taps late): set by `output_ok` from the output's calibration and the song's beat
    tightness `score`, 0 without a guard."""

    def __init__(self, parent, settings, loaded, title, start_pos, clear, on_close, guard=None):
        super().__init__(parent, background=BG)
        self.settings, self.loaded, self.on_close, self.guard = settings, loaded, on_close, guard
        self.calib_s = 0.0
        self.score = getattr(loaded, 'score', None)      # the song's beat tightness (None: unknown)
        self.song_title = title
        self.n = loaded.n
        self.taps = loaded.taps
        if clear:
            self.taps.clear()
        self.player = TapPlayer(loaded.audio, loaded.sr)
        self.player.click_on = True
        self.player.set_clicks(self.taps.times)
        self.duration = self.player.duration()
        self.pos = max(0.0, min(start_pos, self.duration))
        self.scope = 0
        self.drag_x = None
        self.seeking = False
        self.seek_was_playing = False
        self.shown_line = None
        self.hint_job = None
        self.photo_size = None
        self.tall = None
        self.tiles_of = None     # the recording the tiles and `tall` were made from
        self.tile_k = None       # first tile on screen (for the trace)
        self.gc_pauses, self.gc_start = [], 0.0
        self.stall_stacks, self.last_tick = [], time.perf_counter()
        self.shown = None        # (position, time) of the previous frame while playing
        self.trace = [] if os.environ.get('SJJ_TAP_TRACE') else None     # (time, position, draw ms, speed) per frame
        self.tiles = {}          # tile number -> (PhotoImage, canvas item)
        self.closed = False
        self.title(f'Tap song {self.n}: {title}')
        self.transient(parent)
        place_window(self, settings, 'tap', 1200, 800)
        self.minsize(800, 500)
        self.build()
        self.protocol('WM_DELETE_WINDOW', self.back)
        self.bind('<Escape>', lambda _e: self.back())
        # Space must always mean "tap", regardless of which widget has the keyboard focus. A widget's own binding
        # (Button's space=invoke, Scale's keys) runs before the window's, so it is bound on every widget too, and
        # returns 'break' so that default behaviour never runs.
        for w in [self] + self.descendants():
            w.bind('<space>', self.on_space)
        try:
            self.grab_set()
        except tk.TclError:      # not viewable yet (hidden test root)
            pass
        self.focus_set()
        self.marks_changed()
        timer_resolution(True)
        self.old_priority = raise_priority(
            level=REALTIME_PRIORITY_CLASS if os.environ.get('SJJ_TAP_PRIORITY') == 'realtime' else HIGH_PRIORITY_CLASS)
        if self.trace is not None:
            gc.callbacks.append(self.on_gc)
            self.slow_calls = []
            self.untime_after = time_after_callbacks(self.slow_calls)
            threading.Thread(target=self.watch_stalls, args=(threading.get_ident(),), daemon=True).start()
        self.tick_job = self.after(FRAME_MS, self.tick)

    # ------------------------------------------------------------------ layout
    def build(self):
        self.build_bottom()
        self.build_canvas()
        self.build_bar(self.button_bar())

    def build_bottom(self):
        """The three lyric lines and the seek bar under the picture."""
        self.bottom = bottom = tk.Frame(self, background=PANEL)
        bottom.pack(side='bottom', fill='x')
        self.lyric_labels = []
        for size, colour, weight in ((12, DIM, 'normal'), (15, FG, 'bold'), (12, DIM, 'normal')):
            lb = tk.Label(bottom, text='', anchor='w', background=PANEL, foreground=colour,
                          font=('Segoe UI', size, weight))
            lb.pack(fill='x', padx=12)
            self.lyric_labels.append(lb)
        self.seek = ttk.Scale(bottom, orient='horizontal', from_=0.0, to=max(self.duration, 0.001),
                              command=self.on_seek)
        self.seek.pack(fill='x', padx=12, pady=(4, 10))
        self.seek.bind('<ButtonPress-1>', self.on_seek_press)
        self.seek.bind('<ButtonRelease-1>', self.on_seek_release)

    def build_canvas(self):
        self.canvas = tk.Canvas(self, background=BG, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.tap_items = []
        self.now_item = self.canvas.create_line(0, 0, 0, 0, fill=NOW_COLOUR, width=2)
        self.info_box = self.canvas.create_rectangle(0, 0, 0, 0, fill=PANEL, outline='')
        self.info_items = [self.canvas.create_text(10, 0, anchor='nw', fill=FG, font=MONO, text='')
                           for _ in range(4)]
        self.canvas.bind('<ButtonPress>', self.on_press)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<MouseWheel>', self.on_wheel)

    def button_bar(self):
        bar = tk.Frame(self.canvas, background=PANEL, padx=6, pady=6)
        bar.place(x=0, y=0)
        return bar

    @staticmethod
    def button(row, text, command):
        b = ttk.Button(row, text=text, command=command)
        b.pack(side='left', padx=2)
        return b

    def build_bar(self, bar):
        """The buttons of the song tap screen and the hint line."""
        r1, r2, r3 = (tk.Frame(bar, background=PANEL) for _ in range(3))
        for r in (r1, r2, r3):
            r.pack(anchor='w', pady=2)
        button = self.button
        button(r1, '◀ Back', self.back)
        self.play_btn = button(r1, 'Play', self.toggle_play)
        button(r1, 'Save', self.save)
        self.click_btn = button(r1, 'Click: on', self.toggle_click)
        tk.Label(r1, text='Speed', background=PANEL, foreground=FG).pack(side='left', padx=(10, 2))
        self.speed_scale = tk.Scale(r1, from_=SPEED_MIN, to=SPEED_MAX, resolution=SPEED_STEP, orient='horizontal',
                                    length=160, showvalue=True, command=self.on_speed, background=PANEL,
                                    foreground=FG, highlightthickness=0, troughcolor='#444')
        self.speed_scale.set(SPEED_MAX)
        self.speed_scale.pack(side='left')
        button(r2, 'Continue', self.continue_)
        button(r2, START_OVER, self.start_over)
        button(r2, '⏮', lambda: self.jump(-1))
        button(r2, '⏭', lambda: self.jump(1))
        button(r2, 'Delete', self.delete)
        self.scope_btn = button(r3, f'Scope: {SCOPES[0]}', self.cycle_scope)
        for ms in SHIFTS_MS:
            button(r3, f'{"+" if ms > 0 else "−"}{abs(ms)}', lambda ms=ms: self.shift(ms))
        self.hint_label = tk.Label(bar, text='', anchor='w', background=PANEL, foreground=SEL_COLOUR)
        self.hint_label.pack(fill='x')

    def descendants(self, w=None):
        out = []
        for c in (w or self).winfo_children():
            out += [c] + self.descendants(c)
        return out

    # ------------------------------------------------------------------ drawing
    def tick(self):
        started = self.last_tick = time.perf_counter()
        self.tick_job = None
        playing = self.playing()
        if playing and self.player.active():
            # the audio clock advances in coarse steps (a frame may see the same position twice, the next one a
            # jump): the picture follows the wall clock and is only pulled towards the audio position
            self.pos = smooth_pos(self.shown, started, self.player.heard_s(), self.player.speed)
            self.shown = (self.pos, started)
        else:
            self.shown = None
            if playing:
                self.player_ended()
        self.draw()
        if self.trace is not None and playing:
            self.trace.append((started, self.pos, (time.perf_counter() - started) * 1000, self.player.speed,
                               self.tile_k, self.shown_line))
        if playing:
            # paint now and wait for the screen's next refresh: the next frame is then computed right after a refresh,
            # so the scrolling is locked to the display and no frame is shown twice or skipped (judder)
            self.update_idletasks()
            if vsync_wait():
                self.tick_job = self.after(1, self.tick)
                return
        # keep the frame cadence even: the time spent drawing is part of the interval
        self.tick_job = self.after(max(1, FRAME_MS - int((time.perf_counter() - started) * 1000)), self.tick)

    def watch_stalls(self, main_id):  # pragma: no cover - trace only, a helper thread
        """Trace only: when the tick is more than 30 ms overdue while playing, takes the call stack of the main thread
        (once per stall) - Python code in it shows what blocks the loop, a bare `mainloop` means Tk / Windows did."""
        sampled = None
        while not getattr(self, 'trace_done', False):
            time.sleep(0.01)
            late = time.perf_counter() - self.last_tick
            if late > STALL_S and self.playing() and sampled != self.last_tick and len(self.stall_stacks) < 20:
                frame = sys._current_frames().get(main_id)
                if frame is not None:
                    sampled = self.last_tick
                    lines = traceback.format_stack(frame)[-12:]
                    self.stall_stacks.append((time.perf_counter(), [f'{late * 1000:.0f} ms overdue, stack:'] + lines))

    def on_gc(self, phase, info):
        """Trace only: records the collections of the garbage collector that take more than 3 ms."""
        now = time.perf_counter()
        if phase == 'start':
            self.gc_start = now
        elif (now - self.gc_start) * 1000 > 3:
            self.gc_pauses.append((self.gc_start, info['generation'], (now - self.gc_start) * 1000))

    def draw(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w > 1 and h > 1 and len(self.loaded.rgb):
            self.draw_spectrogram(w, h)
        line_x, px_per_s = w * spectro.LINE_FRAC, w / spectro.VISIBLE_S
        times = self.taps.times
        lo = bisect.bisect_left(times, self.pos - spectro.VISIBLE_S)
        hi = bisect.bisect_right(times, self.pos + spectro.VISIBLE_S)
        sel = -1 if self.playing() else self.taps.selected(self.pos)
        self.draw_tap_lines(lo, hi, sel, line_x, px_per_s, h)
        c.coords(self.now_item, line_x, 0, line_x, h)
        c.tag_raise(self.now_item)
        self.draw_info_box(sel, w, h)
        if not self.seeking:
            self.seek.set(self.pos)
        self.update_lyrics()

    def draw_tap_lines(self, lo, hi, sel, line_x, px_per_s, h):
        """Moves the canvas lines of the taps lo..hi-1 (the selected one thick), hides the unused ones."""
        c = self.canvas
        times = self.taps.times
        while len(self.tap_items) < hi - lo:
            self.tap_items.append(c.create_line(0, 0, 0, 0, fill=TAP_COLOUR))
        for k, item in enumerate(self.tap_items):
            i = lo + k
            if i >= hi:
                c.itemconfigure(item, state='hidden')
                continue
            x = line_x + (times[i] - self.pos) * px_per_s
            selected = i == sel
            c.coords(item, x, 0, x, h)
            c.itemconfigure(item, state='normal', fill=SEL_COLOUR if selected else TAP_COLOUR,
                            width=3 if selected else 1)

    def draw_info_box(self, sel, w, h):
        """The text box at the bottom: tap count, position and the last three taps."""
        c = self.canvas
        times = self.taps.times
        lines = [f'{len(times)} taps  {fmt_ms(self.pos)}' + (f'  ▶ #{sel + 1}' if sel >= 0 else '')]
        lines += [tap_line(i, times[i]) for i in range(max(0, len(times) - 3), len(times))]
        lh = 22
        top = h - lh * len(self.info_items) - 8
        c.coords(self.info_box, 0, top, w, h)
        for k, item in enumerate(self.info_items):
            c.coords(item, 10, top + 4 + k * lh)
            c.itemconfigure(item, text=lines[k] if k < len(lines) else '')
        c.tag_raise(self.info_box)
        for item in self.info_items:
            c.tag_raise(item)

    def draw_spectrogram(self, w, h):  # pragma: no cover - pixels only; the column mapping is tested in spectro
        """The spectrogram is cut into TILE_PX wide tiles (Tk images, made once, a few ahead of the "now" line); a
        frame only moves the few canvas items that are on screen, Tk blits them. Nothing is resampled per frame."""
        ld = self.loaded
        if self.photo_size != (w, h) or self.tiles_of is not ld:       # a new size or another recording (calibration)
            self._reset_tiles(w, h, ld)
        px_per_s = w / spectro.VISIBLE_S
        x0 = round(self.pos * px_per_s) - int(w * spectro.LINE_FRAC)       # song pixel at the canvas' left edge
        k_lo, k_hi = x0 // TILE_PX, (x0 + w - 1) // TILE_PX
        self.tile_k = k_lo
        for k in range(k_lo, k_hi + 1):                                    # what is on screen is made now
            if k not in self.tiles:
                self.make_tile(k, h, px_per_s)
        self._preload_tiles(h, px_per_s, k_lo, k_hi)
        c = self.canvas
        for k, (_photo, item) in self.tiles.items():
            if item is None:
                continue
            if k_lo <= k <= k_hi:
                c.coords(item, k * TILE_PX - x0, 0)
                c.itemconfigure(item, state='normal')
            else:
                c.itemconfigure(item, state='hidden')
        c.tag_lower('tile')

    def _reset_tiles(self, w, h, ld):  # pragma: no cover - pixels only
        c = self.canvas
        for _photo, item in self.tiles.values():
            if item is not None:
                c.delete(item)
        self.tiles.clear()
        if self.tall is None or self.tall.shape[0] != h or self.tiles_of is not ld:
            # the vertical stretch to the canvas height is done once per height
            # (frames, rows, 3) -> (h, frames + 1) of packed RGBX pixels, highest frequency on top
            flat = np.ascontiguousarray(ld.rgb.transpose(1, 0, 2)[::-1])
            stretched = np.asarray(Image.fromarray(flat).resize((flat.shape[1], h), Image.BILINEAR))
            packed = np.zeros((h, flat.shape[1] + 1), dtype=np.uint32)   # the last column is black (index -1)
            packed.view(np.uint8).reshape(h, -1, 4)[:, :-1, :3] = stretched
            self.tall = packed
        self.photo_size, self.tiles_of = (w, h), ld

    def _preload_tiles(self, h, px_per_s, k_lo, k_hi):  # pragma: no cover - pixels only
        """The rest of the song, nearest first, until the time budget is used up."""
        last = max(0, int(self.duration * px_per_s) // TILE_PX)
        deadline = time.perf_counter() + PRELOAD_S
        for d in range(1, last + 2):
            for k in (k_hi + d, k_lo - d):
                if 0 <= k <= last and k not in self.tiles:
                    if time.perf_counter() > deadline:
                        return
                    self.make_tile(k, h, px_per_s)

    def make_tile(self, k, h, px_per_s):  # pragma: no cover - pixels only
        ld = self.loaded
        cols = spectro.tile_columns(k, TILE_PX, px_per_s, len(ld.rgb), ld.hop_s, ld.offset_s)
        if (cols < 0).all():
            self.tiles[k] = (None, None)         # nothing to show: remembered so it is not tried again
            return
        img = Image.frombuffer('RGB', (TILE_PX, h), np.take(self.tall, cols, axis=1), 'raw', 'RGBX', 0, 1)
        photo = ImageTk.PhotoImage(img, master=self.canvas)           # not the default root: another may be current
        self.tiles[k] = (photo, self.canvas.create_image(0, 0, anchor='nw', image=photo, tags='tile'))

    def update_lyrics(self):
        markers, texts = self.loaded.markers, self.loaded.texts
        idx = lyrics.line_at(markers, self.pos)
        if idx == self.shown_line:
            return
        self.shown_line = idx

        def text(i):
            return texts.get(markers[i][0], '') if 0 <= i < len(markers) else ''

        if not markers or not texts:
            shown = ('', NO_SYNC if not markers else NO_TEXT, '')
        else:
            shown = (text(idx - 1), text(idx), text(idx + 1))
        for lb, t in zip(self.lyric_labels, shown):
            lb.configure(text=t)

    def hint(self, text):
        self.hint_label.configure(text=text)
        if self.hint_job is not None:
            self.after_cancel(self.hint_job)
        self.hint_job = self.after(HINT_MS, self.clear_hint)

    def clear_hint(self):
        self.hint_job = None
        self.hint_label.configure(text='')

    # ------------------------------------------------------------------ playback
    def playing(self):
        return self.player.stream is not None

    def start_play(self):
        if self.playing() or not self.output_ok():
            return
        if self.pos >= self.duration - END_RESTART_S:
            self.pos = 0.0
        self.player.play(self.pos)
        self.play_btn.configure(text='Stop')

    def stop_play(self):
        if self.playing():
            self.pos = self.player.stop()
        self.play_btn.configure(text='Play')

    def output_ok(self):
        """Whether the current audio output has a calibration (always, without a guard); asks for one otherwise.
        Called only while stopped: the check re-initialises PortAudio."""
        if self.guard is None:
            return True
        if self.guard.check():
            self.calib_s = calibration.tap_offset_ms(self.guard.entry, self.score) / 1000.0
            self.title(f'Tap song {self.n}: {self.song_title}  (taps corrected by {-self.calib_s * 1000:+.0f} ms, '
                       f'{self.guard.key})')
            return True
        self.require_calibration()
        return False

    def require_calibration(self):
        key = self.guard.key
        text = (f'The audio output is now\n{key}\nand it has no tap calibration yet. How late a tap lands depends on '
                'the output, so calibrate it before tapping (about 4 minutes).')
        if ask_buttons(self, 'Audio output changed', text, ('Calibrate', 'Cancel')) == 'Calibrate':
            self.guard.calibrate(self)

    def player_ended(self):
        """The stream stopped by itself; at the end of the song the position goes back to the start."""
        end = self.player.reached_end
        self.stop_play()
        if end:
            self.pos = 0.0

    def toggle_play(self):
        if self.playing():
            self.stop_play()
        else:
            self.start_play()

    def toggle_click(self):
        self.player.click_on = not self.player.click_on
        self.click_btn.configure(text='Click: on' if self.player.click_on else 'Click: off')

    def on_speed(self, value):
        self.player.speed = float(value)

    def on_seek(self, value):
        if self.seeking:
            self.pos = float(value)

    def on_seek_press(self, _event):
        self.seeking = True
        self.seek_was_playing = self.playing()
        self.stop_play()

    def on_seek_release(self, _event):
        self.seeking = False
        self.pos = float(self.seek.get())
        if self.seek_was_playing:
            self.start_play()

    # ------------------------------------------------------------------ tapping and moving
    def on_space(self, event):
        if self.playing():
            self.tap(event_delay_s(event.time))
        return 'break'

    def tap(self, delay_s=0.0):
        if self.taps.add(self.player.tap_s(delay_s, self.calib_s)) is not None:
            self.marks_changed()

    def on_press(self, event):
        if self.playing():
            self.tap(event_delay_s(event.time))
        else:
            self.drag_x = event.x
        return 'break'

    def on_drag(self, event):
        if self.playing() or self.drag_x is None:
            return
        w = max(1, self.canvas.winfo_width())
        self.move_to(self.pos - (event.x - self.drag_x) / (w / spectro.VISIBLE_S))
        self.drag_x = event.x

    def on_wheel(self, event):
        if not self.playing():
            self.move_to(self.pos + (WHEEL_S if event.delta < 0 else -WHEEL_S))

    def move_to(self, pos):
        self.pos = max(0.0, min(self.duration, pos))

    # ------------------------------------------------------------------ editing
    def marks_changed(self):
        self.player.set_clicks(self.taps.times)

    def editable(self):
        if self.playing():
            self.hint(EDIT_HINT)
            return False
        return True

    def continue_(self):
        if not self.playing():
            self.pos = self.taps.resume_pos()
            self.start_play()

    def start_over(self):
        if self.taps.times and ask_buttons(self, START_OVER,
                                           f'All {len(self.taps.times)} taps will be deleted. Are you sure?',
                                           ('Delete', 'Cancel')) != 'Delete':
            return
        self.stop_play()
        self.taps.clear()
        self.marks_changed()
        self.pos = 0.0
        self.start_play()

    def jump(self, direction):
        if not self.playing():
            self.pos = self.taps.jump(self.pos, direction)

    def cycle_scope(self):
        self.scope = (self.scope + 1) % len(SCOPES)
        self.scope_btn.configure(text=f'Scope: {SCOPES[self.scope]}')

    def delete(self):
        if not self.editable():
            return
        scope = SCOPES[self.scope]
        try:
            k = self.taps.count(scope, self.pos)
        except NoTap as e:
            self.hint(str(e))
            return
        if k == 0 or (scope != 'this' and ask_buttons(self, 'Delete', f'{k} taps will be deleted. Are you sure?',
                                                       ('Delete', 'Cancel')) != 'Delete'):
            return
        self.pos = self.taps.delete(scope, self.pos)
        self.marks_changed()

    def shift(self, ms):
        if not self.editable():
            return
        try:
            self.pos = self.taps.shift(SCOPES[self.scope], self.pos, ms)
        except NoTap as e:
            self.hint(str(e))
            return
        self.marks_changed()

    # ------------------------------------------------------------------ closing
    def save(self):
        self.stop_play()
        self.taps.save(self.loaded.path)
        self.close(True)

    def back(self):
        """Closes without saving; asks first when the taps were changed. Returns whether the window closed."""
        self.stop_play()
        if self.taps.dirty and ask_buttons(self, f'Song {self.n}', f'Discard the changes of song {self.n}?',
                                           ('Discard', 'Cancel')) != 'Discard':
            return False
        self.close(False)
        return True

    def close(self, saved):
        if self.closed:
            return
        self.closed = True
        timer_resolution(False)
        if self.old_priority is not None:
            raise_priority(self.old_priority)
        if self.trace is not None:
            self.trace_done = True
        if self.on_gc in gc.callbacks:
            gc.callbacks.remove(self.on_gc)
            self.untime_after()
        if self.trace:
            print(trace_report(self.trace, self.gc_pauses))
            print(f'  process priority class: {applied_priority and hex(applied_priority)} (0x80 high, 0x100 realtime)')
            for at, name, ms in self.slow_calls:
                print(f'  timer callback {at - self.trace[0][0]:6.2f} s  {ms:5.1f} ms  {name}')
            for at, stack in self.stall_stacks:
                print(f'  main thread {at - self.trace[0][0]:6.2f} s, {stack[0]}\n' + ''.join(stack[1:]))
        for job in (self.tick_job, self.hint_job):
            if job is not None:
                self.after_cancel(job)
        self.player.stop()
        save_window(self, self.settings, 'tap')
        self.grab_release()
        self.destroy()
        self.on_close(saved)
