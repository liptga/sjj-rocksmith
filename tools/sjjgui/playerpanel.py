"""The "Playing Arrangement Preview" panel of the main window: info label, track list, the two volumes (the recording and the
part = metronome + instrument, remembered in the window's settings), time, seek scale, pause and stop buttons.

`PlayerPanel` owns these widgets and the `CheckPlayer` (sjjgui/player.py); the window passes in the parent frame,
the root's `after`, a `log(text)` callable and its settings instead of the whole `App`.
"""
from pathlib import Path
from tkinter import ttk

from sjjgui.player import fmt_mmss, CheckPlayer, MAX_GAIN, PART_GAIN, RECORDING_GAIN
from sjjgui.settings import CLICK_EVENT
from sjjrs import variants as VR

PLAY_HINT = 'Press the play icon in the row of an already built song to listen to its arrangement preview.'

TRACK_LABELS = {'vocals': 'lyrics timing'}          # the vocals check: syllable blips over the recording


# (label, settings key, default gain, CheckPlayer setter) of the two volume scales
VOLUMES = (('Recording', 'recording_volume', RECORDING_GAIN, 'set_recording_gain'),
           ('Part', 'part_volume', PART_GAIN, 'set_part_gain'))


def recording_file(n, first):
    """The recording's check file of song n beside `first`, or None (a generation that mixed it into the tracks)."""
    f = Path(first).parent / f'{n:03d}_check_recording.mp3'
    return f if f.exists() else None


def check_tracks(n, first):
    """(label, path) of every arrangement preview of song n built next to `first` (its lead arrangement preview): the arrangement
    variants in the registry's order, then the vocals (as lyrics timing); `first` itself leads the list when it is not among them."""
    folder = Path(first).parent
    tracks = []
    for key in [*VR.VARIANTS, 'vocals']:
        f = folder / f'{n:03d}_check_{key}.mp3'
        if f.exists():
            tracks.append((TRACK_LABELS.get(key, key.replace('_', ' ')), f))
    if not any(f == Path(first) for _label, f in tracks):
        tracks.insert(0, ('lead', Path(first)))
    return tracks


class PlayerPanel:
    PLAY_HINT = PLAY_HINT

    def __init__(self, parent, after, log, settings):
        self.after = after
        self.log = log
        self.settings = settings
        self.check_player = CheckPlayer()
        self.recording = None                                  # the recording's file of the song being played
        self.player_paused = False
        self.player_seen_active = False
        self.scrubbing = False
        self.play_frame = ttk.LabelFrame(parent, text='Playing Arrangement Preview')
        self.play_frame.pack(fill='x', pady=(8, 0))
        self.play_info = ttk.Label(self.play_frame, text=self.PLAY_HINT, wraplength=330, foreground='#555')
        self.play_info.pack(fill='x', padx=6, pady=(6, 4))
        self.tracks = []                                       # (label, path) of the song being played
        self.track_box = ttk.Combobox(self.play_frame, state='disabled', height=25)
        self.track_box.pack(fill='x', padx=6, pady=(0, 4))
        self.track_box.bind('<<ComboboxSelected>>', self.on_track_selected)
        self.volume_scales = {}                                # settings key -> scale (percent)
        for label, key, default, setter in VOLUMES:
            self.add_volume_scale(label, key, default, getattr(self.check_player, setter))
        ctrl = ttk.Frame(self.play_frame)
        ctrl.pack(fill='x', padx=6, pady=(0, 6))
        self.play_time = ttk.Label(ctrl, text='00:00 / 00:00', width=12)
        self.play_time.pack(side='left')
        self.play_scale = ttk.Scale(ctrl, from_=0, to=1, orient='horizontal', command=self.on_scale)
        self.play_scale.pack(side='left', fill='x', expand=True, padx=6)
        self.play_scale.bind(CLICK_EVENT, lambda e: setattr(self, 'scrubbing', True))
        self.play_scale.bind('<ButtonRelease-1>', self.on_scale_release)
        self.play_pause_btn = ttk.Button(ctrl, text='⏸', width=3, command=self.toggle_pause)
        self.play_pause_btn.pack(side='left', padx=(0, 3))
        self.play_stop_btn = ttk.Button(ctrl, text='■', width=3, command=self.stop_check_player)
        self.play_stop_btn.pack(side='left')
        self.set_player_controls_state('disabled')

    def add_volume_scale(self, label, key, default, set_gain):
        """A 0 - 100 % scale that sets one of the player's volumes at once; saved when the mouse or a key is let go."""
        try:
            percent = float(self.settings.get(key, default * 100))
        except (TypeError, ValueError):
            percent = default * 100
        percent = max(0.0, min(percent, MAX_GAIN * 100))
        row = ttk.Frame(self.play_frame)
        row.pack(fill='x', padx=6, pady=(0, 2))
        ttk.Label(row, text=f'\U0001F50A {label}', width=12).pack(side='left')
        value = ttk.Label(row, width=5, anchor='e')
        value.pack(side='right')

        def apply(v):
            set_gain(float(v) / 100)
            value.configure(text=f'{round(float(v))}%')

        scale = ttk.Scale(row, from_=0, to=MAX_GAIN * 100, orient='horizontal', value=percent, command=apply)
        scale.pack(side='left', fill='x', expand=True, padx=6)
        apply(percent)
        for event in ('<ButtonRelease>', '<KeyRelease>'):
            scale.bind(event, lambda _e: self.settings.set(key, round(scale.get())))
        self.volume_scales[key] = scale

    def set_player_controls_state(self, state):
        self.play_scale.configure(state=state)
        self.play_pause_btn.configure(state=state)
        self.play_stop_btn.configure(state=state)
        self.track_box.configure(state='readonly' if state == 'normal' else 'disabled')

    def play_row(self, row):
        try:
            self.recording = recording_file(row['n'], row['play'])
            self.check_player.load(row['play'], self.recording)
            self.check_player.play()
        except Exception as e:                                 # decoding failure, missing file
            self.log(f'cannot play song {row["n"]}: {e}')
            return
        self.player_paused = False
        self.player_seen_active = False
        self.play_pause_btn.configure(text='⏸')
        self.play_scale.configure(to=max(self.check_player.duration(), 0.01))
        self.play_scale.set(0)
        self.set_player_controls_state('normal')
        self.play_info.configure(text=f'{row["n"]} - {row["title"]}' if row['title'] else str(row['n']))
        self.tracks = check_tracks(row['n'], row['play'])
        self.track_box.configure(values=[label for label, _f in self.tracks])
        self.track_box.current(next(i for i, (_l, f) in enumerate(self.tracks) if f == Path(row['play'])))
        self.log(f'Playing: lead arrangement preview of song {row["n"]}')

    def on_track_selected(self, _event=None):
        """Switches to the chosen arrangement's arrangement preview at the same position, keeping the pause state."""
        i = self.track_box.current()
        if i < 0 or self.check_player.path is None:
            return
        label, path = self.tracks[i]
        pos = self.check_player.position()
        try:
            self.check_player.load(path, self.recording)
        except Exception as e:                                 # decoding failure, deleted file
            self.log(f'cannot play {label}: {e}')
            self.stop_check_player()
            return
        self.check_player.seek(pos)
        self.player_seen_active = False
        self.play_scale.configure(to=max(self.check_player.duration(), 0.01))
        self.play_scale.set(self.check_player.position())
        if not self.player_paused:
            self.check_player.play()
        self.log(f'Playing: {label} arrangement preview')

    def toggle_pause(self):
        if self.check_player.path is None:
            return
        if self.player_paused:
            self.check_player.play()
            self.player_paused = False
            self.play_pause_btn.configure(text='⏸')
        else:
            self.check_player.pause()
            self.player_paused = True
            self.play_pause_btn.configure(text='▶')

    def stop_check_player(self):
        self.check_player.close()
        self.player_paused = False
        self.player_seen_active = False
        self.play_pause_btn.configure(text='⏸')
        self.play_scale.configure(to=1)
        self.play_scale.set(0)
        self.play_time.configure(text='00:00 / 00:00')
        self.play_info.configure(text=self.PLAY_HINT)
        self.tracks = []
        self.track_box.configure(values=[])
        self.track_box.set('')
        self.set_player_controls_state('disabled')

    def on_scale(self, value):
        if self.scrubbing:
            self.check_player.seek(float(value))

    def on_scale_release(self, _event):
        self.scrubbing = False
        self.check_player.seek(self.play_scale.get())

    def player_tick(self):
        cp = self.check_player
        if cp.path is not None:
            if cp.active():
                self.player_seen_active = True
            elif self.player_seen_active and not self.player_paused:
                self.stop_check_player()                       # the stream finished by itself
            if cp.path is not None:                            # stop_check_player() may have just cleared it
                pos, dur = cp.position(), cp.duration()
                if not self.scrubbing:
                    self.play_scale.set(pos)
                self.play_time.configure(text=f'{fmt_mmss(pos)} / {fmt_mmss(dur)}')
        self.after(200, self.player_tick)
