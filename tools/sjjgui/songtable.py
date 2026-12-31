"""The song list of the window: the tree view, the selection per language, the header checkbox, click and hover handling.

`SongTable` owns `tree`, `rows` and `selected_by_lang`; the window (`App`) fills the tree (`refresh_list`) and hands the
rows over by assigning `rows`. Everything the table needs from the window is passed to the constructor as callables."""
import webbrowser
from pathlib import Path
from tkinter import ttk

from sjjgui.settings import CLICK_EVENT


class SongTable:
    def __init__(self, parent, cols, heads, widths, stretch_min_w, get_lang, is_busy, on_selection_changed,
                 open_tap_window, play_row, show_package_popup):
        self.cols = cols
        self.get_lang = get_lang
        self.is_busy = is_busy
        self.on_selection_changed = on_selection_changed
        self.open_tap_window = open_tap_window
        self.play_row = play_row
        self.show_package_popup = show_package_popup
        self.rows = []
        self.selected_by_lang = {}                              # lang -> set of selected song numbers
        self.stretch_min_w = stretch_min_w
        self.tree = tree = ttk.Treeview(parent, columns=cols, show='headings', selectmode='browse')
        self.set_columns(cols, heads, widths)
        tree.tag_configure('ok', foreground='#2e7d32')
        tree.tag_configure('check', foreground='#ef6c00')
        tree.tag_configure('error', foreground='#c62828')
        tree.tag_configure('no taps', foreground='#888888')
        tree.tag_configure('stale taps', foreground='#6a1b9a')
        tree.tag_configure('odd', background='#e8e8e8')

    def set_columns(self, cols, heads, widths):
        """(Re)define the columns: names, header texts and widths (the package columns follow the package
        configuration). The rows have to be inserted again afterwards."""
        self.cols = tuple(cols)
        tree = self.tree
        tree.configure(columns=self.cols, displaycolumns='#all')
        for c, h, w in zip(self.cols, heads, widths):
            stretch = c in ('title', 'why')
            tree.heading(c, text=h)
            # the two text columns shrink down to stretch_min_w, the others keep their width; when the list is
            # narrower than that it scrolls sideways
            tree.column(c, width=w, minwidth=self.stretch_min_w if stretch else w, anchor='w' if stretch
                        else 'center', stretch=stretch)
        tree.heading('sel', command=self.toggle_all)           # tri-state select-all/none, replaces the old buttons

    def bind_events(self):
        self.tree.bind(CLICK_EVENT, self.on_tree_click)
        self.tree.bind('<Motion>', self.on_tree_motion)
        self.tree.bind('<Leave>', lambda _e: self.tree.configure(cursor=''))

    # ------------------------------------------------------------------ song selection
    @staticmethod
    def sel_char(on):
        return '☑' if on else '☐'                    # checked / empty checkbox

    def selected(self):
        return self.selected_by_lang.setdefault(self.get_lang(), {r['n'] for r in self.rows})

    def update_header_checkbox(self):
        """The 'sel' column header mirrors the row checkboxes: all/none/some selected (tri-state)."""
        if not self.rows:
            char = '☐'
        else:
            n_sel = len(self.selected() & {r['n'] for r in self.rows})
            if n_sel == len(self.rows):
                char = '☑'
            elif n_sel == 0:
                char = '☐'
            else:
                char = '⊟'
        self.tree.heading('sel', text=char)

    def toggle_all(self):
        """Header checkbox: selects all when not everything is selected yet, else clears the selection."""
        if self.is_busy() or not self.rows:
            return
        if self.selected() >= {r['n'] for r in self.rows}:
            self.deselect_all()
        else:
            self.select_all()

    def toggle_selected(self, n):
        sel = self.selected()
        sel.symmetric_difference_update({n})
        self.tree.set(str(n), 'sel', self.sel_char(n in sel))
        self.update_header_checkbox()
        self.on_selection_changed()

    def select_all(self):
        self.selected_by_lang[self.get_lang()] = {r['n'] for r in self.rows}
        for r in self.rows:
            self.tree.set(str(r['n']), 'sel', self.sel_char(True))
        self.update_header_checkbox()
        self.on_selection_changed()

    def deselect_all(self):
        self.selected_by_lang[self.get_lang()] = set()
        for r in self.rows:
            self.tree.set(str(r['n']), 'sel', self.sel_char(False))
        self.update_header_checkbox()
        self.on_selection_changed()

    # ------------------------------------------------------------------ mouse
    def tree_col_name(self, x):
        """The name (from self.cols) of the column under screen x, or None outside any column."""
        col = self.tree.identify_column(x)
        return self.cols[int(col[1:]) - 1] if col.startswith('#') else None

    def on_tree_click(self, ev):
        if self.tree.identify_region(ev.x, ev.y) != 'cell':
            return
        name = self.tree_col_name(ev.x)
        iid = self.tree.identify_row(ev.y)
        row = next((r for r in self.rows if str(r['n']) == iid), None)
        if not row:
            return
        if name == 'sel':
            if not self.is_busy():
                self.toggle_selected(row['n'])
        elif name == 'taps':
            self.open_tap_window(row)
        elif name == 'play' and row['play']:
            self.play_row(row)
        elif name in row['pkg']:                                # a package column holding this song's package
            self.show_package_popup(row['n'], name)
        elif name == 'debug' and row['debug']:
            webbrowser.open(Path(row['debug']).resolve().as_uri())

    def on_tree_motion(self, ev):
        """A package square and the Tap File mark show the hand cursor, like a link, so it is obvious they can be
        clicked."""
        clickable = False
        if self.tree.identify_region(ev.x, ev.y) == 'cell':
            name = self.tree_col_name(ev.x)
            iid = self.tree.identify_row(ev.y)
            row = next((r for r in self.rows if str(r['n']) == iid), None)
            clickable = bool(row and (name == 'taps' or name in row['pkg']))
        self.tree.configure(cursor='hand2' if clickable else '')
