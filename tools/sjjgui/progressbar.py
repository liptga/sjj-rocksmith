"""The progress bar of the main window: one line above the console, over the window's full width. It shows what the
program is doing (left), how far the whole job of the button is (the filled part and the percent) and the time: how long
it has been running and an estimate of what is left (right). The tools report with `##PROGRESS` lines (sjjrs/progress.py);
`JobRunner` hands them to `ProgressBar.show`. No other part of the window is touched, so it is tested on its own."""
import time
import tkinter as tk
from tkinter import font as tkfont

BAR_BG, BAR_FILL, BAR_TEXT = '#e3e3e3', '#8ec1f0', '#102030'
MIN_FRACTION_FOR_ETA = 0.02          # before this the estimate would be a wild guess
MIN_SECONDS_FOR_ETA = 5


def clock(seconds):
    """m:ss, or h:mm:ss from an hour."""
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def remaining(fraction, elapsed):
    """The estimated seconds left, from the pace so far; None while too little has been done to tell."""
    if fraction >= 1.0:
        return 0.0
    if fraction < MIN_FRACTION_FOR_ETA or elapsed < MIN_SECONDS_FOR_ETA:
        return None
    return elapsed * (1.0 - fraction) / fraction


def rough(seconds):
    """'about 45 s' / 'about 12 min' / 'about 1 h 20 min': coarse, an estimate must not look exact."""
    if seconds < 90:
        return f'{max(5, round(seconds / 5) * 5)} s'
    if seconds < 3600:
        return f'{round(seconds / 60)} min'
    minutes = round(seconds / 60 / 5) * 5
    return f'{minutes // 60} h {minutes % 60:02d} min'


def times_text(fraction, elapsed):
    """The right-hand text: percent, the elapsed time and the estimate (once there is one)."""
    text = f'{int(fraction * 100)} %   {clock(elapsed)} elapsed'
    left = remaining(fraction, elapsed)
    if left is not None and fraction < 1.0:
        text += f'   about {rough(left)} left'
    return text


def fit(font, text, width):
    """`text` cut with an ellipsis so that it is at most `width` pixels wide in `font`."""
    if font.measure(text) <= width:
        return text
    while text and font.measure(text + '...') > width:
        text = text[:-1]
    return text + '...' if text else ''


class ProgressBar(tk.Canvas):
    HEIGHT = 22

    def __init__(self, parent, clock_fn=time.time):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, bg=BAR_BG)
        self.font = tkfont.nametofont('TkDefaultFont')
        self.clock_fn = clock_fn
        self.fraction = 0.0
        self.text = 'Ready'
        self.started = None            # when the running job began (None: nothing runs)
        self.stopped_at = None         # the elapsed time of a finished job stays on the bar
        self.bind('<Configure>', lambda _e: self.redraw())
        self.redraw()

    def start(self):
        """A new job begins: back to 0 %, the clock starts."""
        self.fraction, self.text = 0.0, 'Starting...'
        self.started, self.stopped_at = self.clock_fn(), None
        self.redraw()
        self.after(1000, self.tick)

    def finish(self):
        """The job has ended: the clock stops, the bar keeps its last state."""
        if self.started is not None:
            self.stopped_at = self.clock_fn() - self.started
        self.started = None
        self.redraw()

    def show(self, fraction, text):
        """fraction: 0..1 of the whole job (None: keep it); text: what the program is doing now."""
        if fraction is not None:
            self.fraction = min(1.0, max(0.0, fraction))
        self.text = text
        self.redraw()

    def elapsed(self):
        if self.started is not None:
            return self.clock_fn() - self.started
        return self.stopped_at

    def tick(self):
        """The time moves on once a second, also while a long step reports nothing."""
        if self.started is not None:
            self.redraw()
            self.after(1000, self.tick)

    def redraw(self):
        self.delete('all')
        width, height = max(self.winfo_width(), 1), self.HEIGHT
        self.create_rectangle(0, 0, width * self.fraction, height, fill=BAR_FILL, width=0)
        elapsed = self.elapsed()
        right = times_text(self.fraction, elapsed) if elapsed is not None else f'{int(self.fraction * 100)} %'
        self.create_text(width - 6, height / 2, text=right, anchor='e', fill=BAR_TEXT, font=self.font)
        room = width - self.font.measure(right) - 24
        self.create_text(6, height / 2, text=fit(self.font, self.text, room), anchor='w', fill=BAR_TEXT, font=self.font)
