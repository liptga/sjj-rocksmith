"""Remembered position and size of the Tk windows (the main window and the tap window), kept by key in the GUI's
settings (data/gui_settings.json), and centering a small popup over its parent window (center_on)."""
import tkinter as tk


def place_window(win, settings, key, w, h):
    """The window's own last position and size (however it was left), or centered on the screen at (w, h) the
    first time it is ever shown. The maximized ("zoomed") state is restored separately from the saved geometry,
    since Tk/Windows reports a bogus, offset geometry for a window that is actually zoomed (applying it as a
    plain geometry would show the window shifted instead of maximized)."""
    saved = settings.get(f'geometry_{key}')
    if saved:
        try:
            win.geometry(saved)
        except tk.TclError:
            saved = None
    if not saved:
        x, y = (win.winfo_screenwidth() - w) // 2, (win.winfo_screenheight() - h) // 2
        win.geometry(f'{w}x{h}+{max(x, 0)}+{max(y, 0)}')
    if settings.get(f'state_{key}') == 'zoomed':
        win.state('zoomed')


def save_window(win, settings, key):
    state = win.state()
    settings.set(f'state_{key}', state)
    if state != 'zoomed':
        settings.set(f'geometry_{key}', win.geometry())


def center_on(win, parent):
    """Place the small window `win` at the centre of `parent` (instead of the window manager's default, the top left
    of the screen), kept on the screen."""
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    x = min(max(x, 0), max(win.winfo_screenwidth() - w, 0))
    y = min(max(y, 0), max(win.winfo_screenheight() - h, 0))
    win.geometry(f'+{x}+{y}')
