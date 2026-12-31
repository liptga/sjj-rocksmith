"""The tap calibration of the PC tap window: how late the user taps on the current audio output.

The pieces of `calibration/` (tools/make_calibration.py: a click track and
three short orchestral pieces with exactly known note onsets) are played on the same tap screen as the songs
(`CalibrationWindow` is a `tap_marker.TapWindow` with the editing buttons replaced by the calibration flow). There is
no listening run: the picture of the piece is on the screen, Play (or Space) starts it from the beginning and every
tap counts at once; speed is 1.00 and the click at taps is off. Every piece can be started over as often as wished
(the piece buttons 1..n, Again, Stop); a piece that reaches its end keeps its taps as its result and the next piece
without a result comes up. The taps are recorded raw (no calibration applied, only the input-queue delay of Tk is
removed, like for the songs). When every piece has a result `sjjrs.calibration.overall` gives the offset; the result
screen shows it (ms, positive = the user taps late), its standard error and the per-piece numbers next to each
piece's beat tightness. "Repeat failing pieces" takes the failing pieces (or all of them) up again, "Back to the
pieces" returns to the pieces with all results kept; "Save" stores the result under the output's key
(`sjjrs.outputdev`, data/tap_calibration.json) and is offered only when the result is good (`ok`).

`OutputGuard` ties it to the tap window: `check()` reads the current output key (re-initialising PortAudio, so only
while nothing plays) and tells whether it has a stored calibration; `calibrate(parent, on_done)` loads the material
(once, in a background thread) and opens the calibration window. The main window opens the calibration before the
first tap window of an output without a calibration, and `TapWindow` checks the output before every Play.
`CalibrationsDialog` lists the stored calibrations and starts a new one for the current output (the "Calibration"
button of the main window).

The tap window applies the stored calibration to the taps of songs (`tap_marker.TapWindow.output_ok`, step 7 of the
plan: the song's beat tightness line or the single offset, `sjjrs.calibration.tap_offset_ms`).
"""
import datetime
import json
import platform
import queue
import threading
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

import numpy as np
import soundfile as sf

import tap_marker as TM
from sjjrs import calibration, config, outputdev, spectro
from sjjrs.tapedit import Taps
from sjjrs.taps import parse_marks

CAL_DIR = config.ROOT / 'calibration'
BG, PANEL, FG, DIM = TM.BG, TM.PANEL, TM.FG, TM.DIM
_material = {}          # folder -> loaded pieces (decoded once per program run)


def machine_name():
    """The model of this computer (e.g. 'Dell Inc. Latitude 5410'), else its network name."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\BIOS') as k:
            maker = winreg.QueryValueEx(k, 'SystemManufacturer')[0]
            model = winreg.QueryValueEx(k, 'SystemProductName')[0]
        return ' '.join(f'{maker} {model}'.split())
    except Exception:      # pragma: no cover - not Windows, or no BIOS entry
        return platform.node() or 'unknown'


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def load_material(folder=CAL_DIR):
    """The calibration pieces in play order (slow: meant for a background thread; cached per folder). Each piece
    looks like what `tap_marker.load_song` returns, plus stem, title, the tap instruction, the beat score and the
    reference onsets."""
    if folder in _material:
        return _material[folder]
    doc = json.loads((folder / 'calibration.json').read_text(encoding='utf-8'))
    pieces = []
    for p in doc['pieces']:
        stem = p['stem']
        x, sr = sf.read(str(folder / f'{stem}.mp3'), dtype='float32', always_2d=True)
        audio = np.ascontiguousarray(x.mean(axis=1), dtype=np.float32)
        rgb, hop_s, offset_s = spectro.spectrogram(audio, sr)
        pieces.append(SimpleNamespace(
            n=0, stem=stem, title=p['title'], tap=p['tap'], beat=(p.get('beat') or {}).get('score'),
            ref=parse_marks(folder / f'{stem}_marks.txt'), audio=audio, sr=sr, rgb=rgb, hop_s=hop_s,
            offset_s=offset_s, markers=[], marker_lang='', texts={}, path=None, taps=Taps(duration=len(audio) / sr)))
    _material[folder] = pieces
    return pieces


def run_in_thread(parent, work, done):
    """Runs work() in a thread and done(result, error) back in the Tk thread (the thread only fills a queue, which
    the Tk thread polls: a worker thread must not call Tk methods such as `after`)."""
    box = queue.Queue()

    def run():
        try:
            box.put((work(), None))
        except Exception as e:             # missing or broken calibration file
            box.put((None, e))

    def poll():
        try:
            result, error = box.get_nowait()
        except queue.Empty:
            parent.after(20, poll)
            return
        done(result, error)

    parent.after(0, poll)
    threading.Thread(target=run, daemon=True).start()


def fmt_offset(ms):
    return '-' if ms is None else f'{ms:+.1f} ms'


# ---------------------------------------------------------------------------------------------- the guard
class OutputGuard:
    """Which audio output the taps are made on, whether it has a calibration, and starting one."""

    def __init__(self, store, settings, key_fn=outputdev.current_key, folder=CAL_DIR):
        self.store, self.settings, self.key_fn, self.folder = store, settings, key_fn, folder
        self.key = None          # the output found by the latest check
        self.entry = None        # its stored calibration (None: none)
        self.window = None       # the open CalibrationWindow
        self.loading = False

    def check(self):
        """Reads the current output (re-initialises PortAudio: only while nothing plays); True when it has a
        calibration."""
        self.key = self.key_fn()
        self.entry = outputdev.get(self.store, self.key)
        return self.entry is not None

    def busy(self):
        return self.loading or self.window is not None

    def calibrate(self, parent, on_done=None):
        """Loads the calibration material and opens the calibration window for the current output over `parent`;
        `on_done(saved, window_or_error)` runs when it is closed (or could not be opened)."""
        if self.busy():
            return
        self.loading = True
        if self.key is None:
            self.check()

        def loaded(pieces, error):
            self.loading = False
            if error is not None:
                TM.ask_buttons(parent, 'Tap calibration', f'The calibration material cannot be loaded:\n{error}',
                               ('OK',))
                if on_done:
                    on_done(False, error)
                return

            def closed(saved):
                win, self.window = self.window, None
                if saved:
                    self.check()
                if on_done:
                    on_done(saved, win)

            self.window = CalibrationWindow(parent, self.settings, pieces, self.key, self.store, closed,
                                            key_fn=self.key_fn)

        run_in_thread(parent, lambda: load_material(self.folder), loaded)


# ---------------------------------------------------------------------------------------------- the window
class CalibrationWindow(TM.TapWindow):
    """The calibration flow on the tap screen (see the module docstring); `on_close(saved)` after it is gone,
    `result` holds the last computed calibration."""

    def __init__(self, parent, settings, pieces, output_key, store, on_close, key_fn=None):
        self.pieces, self.output_key, self.store, self.key_fn = pieces, output_key, store, key_fn
        self.index = 0                             # the piece on the screen
        self.results = {}                          # stem -> calibration.piece_result of its latest complete run
        self.result = None
        self.result_frame = None
        self.shown_text = None
        self.piece_btns = []
        super().__init__(parent, settings, pieces[0], '', 0.0, False, on_close)
        self.title(f'Tap calibration - {output_key}')
        self.seek.state(['disabled'])
        self.bind('<Destroy>', self.on_destroy, add='+')
        self.set_piece(0)

    def on_destroy(self, event):
        """Destroyed together with the window under it (not by `close`): stop and report a cancelled calibration."""
        if event.widget is not self or self.closed:
            return
        self.closed = True
        for job in (self.tick_job, self.hint_job):
            if job is not None:
                self.after_cancel(job)
        self.player.stop()
        self.on_close(False)

    # ------------------------------------------------------------------ layout
    def build_bar(self, bar):
        row = tk.Frame(bar, background=PANEL)
        row.pack(anchor='w', pady=2)
        self.button(row, '◀ Cancel', self.back)
        self.play_btn = self.button(row, '▶ Tap', self.toggle_play)
        self.again_btn = self.button(row, 'Again', self.again)
        tk.Label(row, text='Piece', background=PANEL, foreground=FG).pack(side='left', padx=(12, 4))
        self.piece_btns = [self.button(row, str(i + 1), lambda i=i: self.select(i)) for i in range(len(self.pieces))]
        self.hint_label = tk.Label(bar, text='', anchor='w', background=PANEL, foreground=TM.SEL_COLOUR)
        self.hint_label.pack(fill='x')

    def update_lyrics(self):
        """The lyric lines show where the calibration is and what to do."""
        p = self.loaded
        done = '   (done - tap it again to replace it)' if p.stem in self.results else ''
        text = (f'Piece {self.index + 1} of {len(self.pieces)}'
                + (f'   (beat tightness {p.beat:.0f})' if p.beat is not None else '') + done,
                p.title, f'{p.tap} - Space or a mouse button, from the start to the end.')
        if text == self.shown_text:
            return
        self.shown_text = text
        for lb, t in zip(self.lyric_labels, text):
            lb.configure(text=t)

    def show_phase(self):
        self.play_btn.configure(text='Stop' if self.playing() else '▶ Tap')
        for i, btn in enumerate(self.piece_btns):      # [n] is the piece on the screen, a check mark: it has a result
            mark = ' ✓' if self.pieces[i].stem in self.results else ''
            btn.configure(text=f'[{i + 1}]{mark}' if i == self.index else f'{i + 1}{mark}')
        self.shown_text = None
        self.update_lyrics()

    # ------------------------------------------------------------------ the flow
    def set_piece(self, index):
        """Prepares piece `index` (stopped, at its start, without taps)."""
        self.player.stop()
        self.index = index
        p = self.loaded = self.pieces[index]
        self.player = TM.TapPlayer(p.audio, p.sr)
        self.duration = self.player.duration()
        self.seek.configure(to=max(self.duration, 0.001))
        self.reset_phase()

    def select(self, index):
        """Goes to piece `index`, at its start; a running run is dropped, the results of the pieces are kept."""
        self.stop_play()
        self.set_piece(index)

    def reset_phase(self):
        """Back to the start of the current run (its taps are dropped)."""
        self.pos = 0.0
        self.taps = Taps(duration=self.duration)
        self.marks_changed()
        self.show_phase()

    def output_ok(self):
        """The calibration belongs to one output: a changed output starts it again for the new one."""
        if self.key_fn is None:
            return True
        key = self.key_fn()
        if key == self.output_key:
            return True
        self.output_key = key
        self.title(f'Tap calibration - {key}')
        self.results.clear()
        self.set_piece(0)
        TM.ask_buttons(self, 'Audio output changed', f'The audio output is now\n{key}\n'
                       'The calibration starts again for this output.', ('OK',))
        return False

    def start_play(self):
        self.pos = 0.0
        super().start_play()
        self.show_phase()

    def stop_play(self):
        super().stop_play()
        self.show_phase()

    def toggle_play(self):
        if self.playing():
            self.stop_play()
            self.reset_phase()
        else:
            self.start_play()

    def on_space(self, event):
        """Space starts the piece when it is stopped (taps count from the first one on), else it taps."""
        if not self.playing():
            self.start_play()
            return 'break'
        return super().on_space(event)

    def again(self):
        """Restarts the current run from the start."""
        self.stop_play()
        self.reset_phase()
        self.start_play()

    def player_ended(self):
        end = self.player.reached_end
        self.stop_play()
        if not end:                          # the stream stopped by itself before the end: run it again
            self.reset_phase()
            return
        p = self.loaded
        self.results[p.stem] = calibration.piece_result(self.taps.times, p.ref, p.beat)
        todo = [i for i in range(len(self.pieces)) if self.pieces[i].stem not in self.results]
        if todo:                             # the next piece without a result (after this one, else from the start)
            self.set_piece(next((i for i in todo if i > self.index), todo[0]))
        else:
            self.show_result()

    # the picture does not move by hand and the seek bar is only a progress bar during a calibration
    def on_drag(self, event):
        """Dragging the picture is disabled during a calibration."""
        # intentionally empty: overrides the tap window's handler to switch it off

    def on_wheel(self, event):
        """Scrolling the picture is disabled during a calibration."""
        # intentionally empty: overrides the tap window's handler to switch it off

    def on_seek_press(self, _event):
        """Seeking is disabled: the seek bar only shows progress."""
        # intentionally empty: overrides the tap window's handler to switch it off

    def on_seek_release(self, _event):
        """Seeking is disabled: the seek bar only shows progress."""
        # intentionally empty: overrides the tap window's handler to switch it off

    # ------------------------------------------------------------------ the result
    def show_result(self):
        stems = [p.stem for p in self.pieces if p.stem in self.results]
        self.result = r = calibration.overall({s: self.results[s] for s in stems})
        self.canvas.pack_forget()
        self.bottom.pack_forget()
        f = self.result_frame = tk.Frame(self, background=BG, padx=24, pady=16)
        f.pack(fill='both', expand=True)

        def label(text, size=12, colour=FG, weight='normal'):
            lb = tk.Label(f, text=text, background=BG, foreground=colour, font=('Segoe UI', size, weight),
                          justify='left', anchor='w')
            lb.pack(fill='x', pady=2)
            return lb

        label(f'Output: {self.output_key}', 11, DIM)
        self.offset_label = label('no usable piece' if r['offset_ms'] is None else
                                  f'Your tap delay: {r["offset_ms"]:+.0f} ms', 28, FG, 'bold')
        if r['offset_ms'] is not None:
            label(f'standard error {r["se_ms"]:.1f} ms, {r["n_matched"]} taps matched  '
                  '(positive: you tap after the note, negative: before it)', 11, DIM)
        cols = ('piece', 'beat', 'taps', 'matched', 'coverage', 'median', 'mad', 'se', 'ok')
        heads = ('Piece', 'Beat', 'Taps', 'Matched', 'Coverage', 'Median', 'MAD', 'SE', 'Valid')
        self.table = ttk.Treeview(f, columns=cols, show='headings', height=len(self.pieces), selectmode='none')
        for c, h in zip(cols, heads):
            self.table.heading(c, text=h)
            self.table.column(c, width=170 if c == 'piece' else 80, anchor='w' if c == 'piece' else 'center')
        for p in self.pieces:
            q = r['pieces'].get(p.stem)
            if q is not None:
                self._insert_piece_row(p, q)
        self.table.pack(fill='x', pady=(12, 8))
        self.status_label = label(self._result_status(r), 12, FG if r['ok'] else TM.SEL_COLOUR)
        if r['fit']:
            label(f'The delay depends on the beat tightness: {r["fit"]["a"]:+.0f} ms '
                  f'{r["fit"]["b"] * 100:+.0f} ms per 100 points.', 11, DIM)
        self._result_buttons(f, r)
        for w in [f] + self.descendants(f):
            w.bind('<space>', lambda _e: 'break')

    def _result_buttons(self, f, r):
        row = tk.Frame(f, background=BG)
        row.pack(anchor='w', pady=(12, 0))
        self.repeat_btn = self.button(row, 'Repeat failing pieces' if r['failing'] else 'Repeat all pieces',
                                      self.repeat)
        self.pieces_btn = self.button(row, 'Back to the pieces', self.to_pieces)
        self.save_btn = self.button(row, 'Save', self.save)
        self.button(row, 'Cancel', self.back)
        if r['ok']:
            self.repeat_btn.pack_forget()
        else:
            self.save_btn.state(['disabled'])

    def _insert_piece_row(self, p, q):
        def ms(v):
            return '-' if v is None else f'{v:.1f}'
        self.table.insert('', 'end', iid=p.stem, values=(
            p.title, '-' if q['beat'] is None else f'{q["beat"]:.0f}', q['n_taps'],
            f'{q["n_matched"]} / {q["n_ref"]}', f'{q["coverage"] * 100:.0f} %', fmt_offset(q['median_ms']),
            ms(q['mad_ms']), ms(q['se_ms']), 'yes' if q['valid'] else 'NO'))

    def _result_status(self, r):
        if r['ok']:
            return 'The calibration is good. Save stores it for this output.'
        why = []
        if r['failing']:
            names = ', '.join(p.title for p in self.pieces if p.stem in r['failing'])
            why.append(f'not tapped steadily or completely enough: {names} (a piece needs '
                       f'{calibration.MIN_COVERAGE * 100:.0f} % of its notes and at most '
                       f'{calibration.MAX_MAD_MS:.0f} ms MAD)')
        if r['se_ms'] is not None and r['se_ms'] > calibration.MAX_SE_MS:
            why.append(f'the standard error is above {calibration.MAX_SE_MS:.0f} ms')
        return 'Not good enough yet - ' + '; '.join(why or ['no piece could be used']) + '.'

    def to_pieces(self, index=0):
        """Leaves the result screen for the pieces (all results are kept) and goes to piece `index`."""
        self.result = None
        self.result_frame.destroy()
        self.result_frame = None
        self.bottom.pack(side='bottom', fill='x')
        self.canvas.pack(fill='both', expand=True)
        self.select(index)

    def repeat(self):
        """Takes the failing pieces up again (all of them when none failed but the result is still too uncertain):
        their results are dropped, so the flow goes through them again."""
        failing = self.result['failing'] if self.result['failing'] else [p.stem for p in self.pieces]
        for stem in failing:
            self.results.pop(stem, None)
        self.to_pieces(next(i for i, p in enumerate(self.pieces) if p.stem in failing))

    def save(self):
        if self.result is None or not self.result['ok']:
            return
        outputdev.put(self.store, self.output_key,
                      calibration.entry(self.result, now(), config.version(), machine_name()))
        self.close(True)

    def back(self):
        """Cancels the calibration (asks first once something was tapped). Returns whether the window closed."""
        was_playing = self.playing()
        self.stop_play()
        if (self.results or self.taps.times) and TM.ask_buttons(
                self, 'Tap calibration', 'Cancel the calibration? Its taps are lost.',
                ('Cancel calibration', 'Go on')) != 'Cancel calibration':
            if was_playing:
                self.reset_phase()
            return False
        self.close(False)
        return True

    def close(self, saved):
        """Closes the window; a tap window it was opened over gets its modal grab back."""
        parent = self.master
        super().close(saved)
        if isinstance(parent, TM.TapWindow) and not parent.closed:
            try:
                parent.grab_set()
            except tk.TclError:      # not viewable (hidden test root)
                pass
            parent.focus_set()


# ---------------------------------------------------------------------------------------------- the list
class CalibrationsDialog(tk.Toplevel):
    """The stored calibrations of this computer (one per audio output) and a button that calibrates the current
    output; `on_calibrate()` runs after the dialog closed itself for that."""

    def __init__(self, parent, store, current_key, on_calibrate):
        super().__init__(parent)
        self.title('Tap calibrations')
        self.transient(parent)
        self.on_calibrate = on_calibrate
        ttk.Label(self, text='Taps are made late (or early) by an amount that depends on you and on the audio output. '
                  'Every output is calibrated once; the tap window asks for it when the output has none.',
                  wraplength=620, justify='left', padding=(12, 10, 12, 4)).pack(fill='x')
        ttk.Label(self, text=f'Current output: {current_key}', padding=(12, 0, 12, 6)).pack(fill='x')
        cols = ('key', 'offset', 'se', 'date')
        self.table = ttk.Treeview(self, columns=cols, show='headings', height=6, selectmode='none')
        for c, h, w in zip(cols, ('Output', 'Tap delay', 'SE', 'Date'), (330, 90, 70, 150)):
            self.table.heading(c, text=h)
            self.table.column(c, width=w, anchor='w' if c == 'key' else 'center')
        self.table.tag_configure('current', font=('Segoe UI', 9, 'bold'))
        for key, e in sorted(outputdev.load(store).items()):
            se = e.get('se_ms')
            self.table.insert('', 'end', values=(key, fmt_offset(e.get('offset_ms')),
                                                 '-' if se is None else f'{se:.1f} ms', e.get('date', '')),
                              tags=('current',) if key == current_key else ())
        self.table.pack(fill='both', expand=True, padx=12)
        row = ttk.Frame(self, padding=12)
        row.pack()
        self.calibrate_btn = ttk.Button(row, text='Calibrate the current output', command=self.calibrate)
        self.calibrate_btn.pack(side='left', padx=4)
        ttk.Button(row, text='Close', command=self.destroy).pack(side='left', padx=4)
        self.bind('<Escape>', lambda _e: self.destroy())

    def calibrate(self):
        self.destroy()
        self.on_calibrate()
