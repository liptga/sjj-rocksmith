"""An auto-hiding scrollbar (vertical or horizontal) for any window of the program.

`AutoScrollbar` is a `ttk.Scrollbar` that removes itself from the grid while its widget shows everything (the visible
fraction is (0, 1)) and puts itself back as soon as something does not fit. The widget calls the scrollbar's `set`
through its `yscrollcommand` (`xscrollcommand` for a horizontal one) whenever its view or its size changes, and
`attach` also re-reads the fraction after every resize of the widget (a resized `tk.Text` may report only an
intermediate fraction), so the scrollbar follows the resizing of the window. `scrolled_text` builds the usual case: a
frame holding a `tk.Text` and the scrollbar beside it; `scrolled(parent, cls, ...)` the same for any scrollable widget
(e.g. a `ttk.Treeview`), optionally with a horizontal scrollbar under it.
"""
import tkinter as tk
from tkinter import ttk


def fits(first, last):
    """True when the visible fraction (first, last) of a scrollable widget covers all of it."""
    return float(first) <= 0.0 and float(last) >= 1.0


class AutoScrollbar(ttk.Scrollbar):
    """A grid-managed scrollbar that is shown only while its widget's content does not fit."""

    def set(self, first, last):
        if fits(first, last):
            self.grid_remove()                       # keeps the grid options for the next grid()
        else:
            self.grid()
        super().set(first, last)

    def refresh(self, widget):
        """Show or hide by the widget's current visible fraction (ignored once the widget is gone)."""
        if widget.winfo_exists():
            self.set(*(widget.xview() if str(self.cget('orient')) == 'horizontal' else widget.yview()))

    @property
    def shown(self):
        return bool(self.winfo_manager())


def attach(widget, row=0, column=1, orient='vertical'):
    """Give `widget` (already gridded in its parent) an auto-hiding scrollbar in the grid cell (`row`, `column`) of
    the same parent; returns the scrollbar. A horizontal one (`orient='horizontal'`) usually goes to (1, 0)."""
    horizontal = orient == 'horizontal'
    bar = AutoScrollbar(widget.master, orient=orient, command=widget.xview if horizontal else widget.yview)
    bar.grid(row=row, column=column, sticky='ew' if horizontal else 'ns')
    bar.grid_remove()                                # hidden until the widget reports that it does not fit
    widget.configure(**{'xscrollcommand' if horizontal else 'yscrollcommand': bar.set})
    # a resized tk.Text does not always report its final fraction (it may stop at an intermediate one), so after
    # every resize the fraction is read again once the geometry has settled
    widget.bind('<Configure>', lambda _e: widget.after_idle(bar.refresh, widget), add='+')
    return bar


def scrolled_text(parent, **options):
    """A frame with a `tk.Text` (created with `options`) that fills it and an auto-hiding scrollbar on its right;
    returns (frame, text, scrollbar). The caller packs or grids the frame."""
    frame = ttk.Frame(parent)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    text = tk.Text(frame, **options)
    text.grid(row=0, column=0, sticky='nsew')
    return frame, text, attach(text)


def scrolled(parent, cls, horizontal=False, **options):
    """A frame with a `cls` widget (created with `options`) that fills it, an auto-hiding vertical scrollbar on its
    right and, with `horizontal`, an auto-hiding horizontal one under it; returns (frame, widget, vertical bar,
    horizontal bar or None). The caller packs or grids the frame."""
    frame = ttk.Frame(parent)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    widget = cls(frame, **options)
    widget.grid(row=0, column=0, sticky='nsew')
    return frame, widget, attach(widget), attach(widget, 1, 0, 'horizontal') if horizontal else None
