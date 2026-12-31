"""The package editor window: the modal tk.Toplevel of docs/package-editor-wireframe.md on top of the model
sjjgui.packageedit.PackageEditor.

The window only renders the model and forwards events to it: every edit goes through the model, after which the
package tree is rebuilt (the model is small) with its open / selected state restored. Left: the registry's variants
with the number of their default tone (a drag source with info popups and tooltips) and the numbered tone catalogue
with each tone's short description (its `title`) and an info icon (tooltip on hover, popup on click / Enter / F1 with
the title, description and style); a tone dragged onto a variant row sets the tone of that slot entry. Right: a
toolbar, the package tree (package -> Lead / Rhythm / Bass slot -> one row per slot entry {variant, tone}, the first two
rows of a slot green = they reach a song, the rest yellow = reserves; the Tone column shows every entry's tone number and
name, grey when it is the variant's default tone - a ttk.Treeview colours whole rows, so the whole row is grey then;
a variant dropped on a slot that has it already is added again with another tone) and the selected package's details
(the Name entry with a red line of what the package still lacks under it, title suffix and heading per edition, the
colour rectangle right of them, the drop-down of the instrument whose bonus goes when a song would get more than
PK.MAX_ARRANGEMENTS arrangements (Rocksmith shows at most five and crashes over that; with a grey hint saying so), the
folder / file key line below). Bottom: Reset to default, Minimum, Load..., Save as..., the reason in red why
Save is disabled (an unfinished package, PackageEditor.unfinished()), Cancel, Save.

Coverage: given the variant availability of the songs of the language selected in the main window
(packageedit.report_availability, passed in by sjj_gui.py), every slot row says in how many songs it gets two
arrangements ("✔ 2 arrangements in all N songs", green) or not ("⚠ only 1 arrangement in K songs", orange) and every
entry row in how many songs it is used ("used in K songs" / "never used"); recomputed on every refresh (after every
edit). The songs without a report are named in the tooltip of the slot and entry rows' description. Without a
language (availability None) no coverage is shown.

The colour rectangle (a tk.Frame holding a tk.Canvas) shows the package colour with its hex code, or a hatched
"Pick a colour" while a new package has none; hovering it switches a blue frame and the "Click to change" hint, and a
click / Space / Enter opens tkinter.colorchooser.askcolor. A colour too close to another package's is refused with the
model's message and the chooser opens again.

Closing: Cancel, Escape and the window's close button discard the editing copy. While a package is unfinished the
"not finished" question comes first (ask_discard: "Discard and close" / "Back to the editor", the latter the default);
otherwise "Discard your changes?" when something changed.

Drag and drop needs no Tk DnD library: a press records the source, a motion of a few pixels starts the drag (a small
borderless window follows the pointer), the target is the package-tree row under the pointer (identify_row of the
visible, possibly scrolled part), and the release calls the model. A drag held near the tree's top or bottom edge
scrolls it a row at a time (edge_scroll). The tree and the two lists have auto-hiding scrollbars (sjjgui.autoscroll:
vertical ones for all three, a horizontal one under the tree when its columns no longer fit). Saving: errors are listed in one message box; an unchanged result just closes; a result in which no
package's generated files change (packageedit.changed_packages() is empty: only names or the order changed) goes to
`on_save` without a question; otherwise the confirmation (ask_save: "Save and delete" / "Cancel") lists the changed
packages with their reasons and names the kept ones, and "Save and delete" hands the result to `on_save` (the main
window deletes the changed packages' files, writes data/packages.json and refreshes its columns).

Own layouts: Load... replaces the editing copy with a chosen package file (nothing is written until Save), Save as...
writes the editing copy to a chosen file and leaves the program's own file alone (that one is refused: it is written by
Save only, which also deletes the outdated files). Save as... is the only thing here that writes a file. Both
file dialogs start in the folder used last (setting `packages_dir`).
"""
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from sjjgui.autoscroll import scrolled
from sjjgui.packageedit import EditError, PackageEditor, availability, changed_packages, coverage
from sjjgui.settings import UI_FONT
from sjjrs import packages as PK
from sjjrs import variants as VR
from sjjrs.winpos import center_on, place_window, save_window

INST_LABELS = {'lead': 'Lead', 'rhythm': 'Rhythm', 'bass': 'Bass'}
REACH_BG, RESERVE_BG, EMPTY_FG = '#d6f0d6', '#fbf0c0', '#909090'
DRAG_START = 5                                  # pixels the pointer moves before a press becomes a drag
TOOLTIP_MS = 500
NO_DROP = 'no' if sys.platform == 'win32' else 'X_cursor'
STATE_ENABLED = '!disabled'                     # ttk state flag that enables a widget
EMPTY_SLOT = "(empty - uses the first package's)"
NAME_LABELS = {'title_suffix': 'Title suffix', 'heading': 'Intro heading'}
DROP_LABEL = f'Over {PK.MAX_ARRANGEMENTS} arrangements, drop the bonus of'
DROP_HINT = (f'Rocksmith shows at most {PK.MAX_ARRANGEMENTS} arrangements of a song and crashes over that; '
             'this matters only when every instrument gets two.')
STYLE = 'Packages.Treeview'
EV_ESCAPE = '<Escape>'
EV_RETURN = '<Return>'
EV_PRESS = '<ButtonPress-1>'
EV_LEAVE = '<Leave>'
SLOT_PREFIX = 'slot:'
FILE_TYPES = [('Package files', '*.json'), ('All files', '*.*')]
DIR_SETTING = 'packages_dir'                    # the folder Load... / Save as... used last


NO_COLOUR = '#c0c0c0'                            # the swatch of a package without a colour
ERROR_FG = '#c62828'                             # what a package still lacks; why Save is disabled
HOVER = '#1e6fd9'                                # the colour rectangle's frame while hovered / focused
COLOUR_BOX = (112, 100)                          # width, height of the colour rectangle in pixels
NEW_ROW = '(new package - needs a name and a colour)'
DEFAULT_TONE_FG = '#808080'                      # an entry playing its variant's own default tone
COVER_OK, COVER_WARN = '#1e6b1e', '#c26a00'      # a slot with two arrangements in every song / not
ARR_INFO, TONE_INFO, DESC = '#2', '#4', '#2'     # the info columns of the two lists, the tree's description column
TREE_MINWIDTH = (160, 200)                       # the package tree's name / description columns shrink down to these
EDGE_SCROLL = 14                                 # a drag this close to the tree's top / bottom edge scrolls it
EDGE_SCROLL_MS = 80                              # ... one row per this many milliseconds


def rgb_hex(rgb):
    return '#%02x%02x%02x' % tuple(rgb)


def variant_info(key, tone_numbers):
    """The info text of variant `key`: description, availability rule and default tone number."""
    v = VR.VARIANTS[key]
    rule = availability(key) or 'every song'
    return (f'{key} ({INST_LABELS[v.instrument]})\n\n{v.description}\n\nAvailable: {rule}\n'
            f'Default tone: {tone_numbers.get(v.tone, "?")} ({v.tone})')


def tone_info(name, entry, number):
    """The info text of catalogue tone `name`: number, name and title, the description and the style."""
    head = f'Tone {number}: {name}' + (f' - {entry["title"]}' if entry.get('title') else '')
    parts = [head, entry.get('description', '')]
    style = entry.get('style')
    if style and f'Style: {style}' not in parts[1]:
        parts.append(f'Style: {style}')
    parts.append(f'Instrument: {entry["instrument"]}')
    return '\n\n'.join(p for p in parts if p)


def songs(n):
    return f'{n} song' + ('' if n == 1 else 's')


def song_ranges(numbers):
    """Song numbers as a short list: [1, 2, 3, 7] -> '1-3, 7'."""
    out = []
    for n in sorted(numbers):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ', '.join(str(a) if a == b else f'{a}-{b}' for a, b in out)


def coverage_text(cov, total):
    """A slot row's coverage text and its tag ('cover_ok' / 'cover_warn'; None without generated songs)."""
    if not total:
        return 'no song generated yet', None
    if cov.two == total:
        return f'✔ 2 arrangements in all {songs(total)}', 'cover_ok'
    parts = ([f'only 1 arrangement in {songs(cov.one)}'] if cov.one else []) + (
        [f'no arrangement in {songs(cov.none)}'] if cov.none else [])
    return '⚠ ' + ', '.join(parts), 'cover_warn'


def used_text(n):
    return f'used in {songs(n)}' if n else 'never used'


def parse_item(item):
    """A package-tree item id -> ('pkg', pid) / ('slot', pid, inst) / ('var', pid, inst, index) or None."""
    if not item:
        return None
    parts = item.split(':')
    if parts[0] == 'var':
        return 'var', parts[1], parts[2], int(parts[3])
    return tuple(parts)


def capitalised(text):
    return text[:1].upper() + text[1:]


def unfinished_message(model, unfinished):
    """The "not finished" question: names every unfinished package (model.unfinished() pairs) and what it lacks."""
    labels = [f'"{model.label(pid)}"' for pid, _ in unfinished]
    if len(unfinished) == 1:
        kind = 'new package' if model.is_new(unfinished[0][0]) else 'package'
        head = f'The {kind} {labels[0]} is not finished'
        lines = [f'  • {capitalised(what)}' for what in unfinished[0][1]]
    else:
        head = f'The packages {", ".join(labels[:-1])} and {labels[-1]} are not finished'
        lines = [f'  • {model.label(pid)}: {what}' for pid, missing in unfinished for what in missing]
    return (f'{head}, so the changes cannot be saved like this.\n\nEvery package needs a name and a colour no other '
            'package has:\n' + '\n'.join(lines) + '\n\nDiscard all your changes and close the editor?')


class QuestionDialog(tk.Toplevel):
    """A modal question with two buttons named `yes` and `no` (texts); the default button (`default_yes`) stands
    rightmost and has the focus; Escape and the close button answer no. `answer` is True after the yes button."""

    def __init__(self, master, title, message, yes, no, default_yes):
        super().__init__(master)
        self.answer = False
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        ttk.Label(self, text=message, wraplength=520, justify='left').pack(padx=14, pady=(14, 8), anchor='w')
        row = ttk.Frame(self)
        row.pack(fill='x', padx=14, pady=(0, 12))
        self.yes_button = ttk.Button(row, text=yes, command=self.yes, default='active' if default_yes else 'normal')
        self.no_button = ttk.Button(row, text=no, command=self.no, default='normal' if default_yes else 'active')
        first, second = (self.yes_button, self.no_button) if default_yes else (self.no_button, self.yes_button)
        first.pack(side='right')
        second.pack(side='right', padx=6)
        self.protocol('WM_DELETE_WINDOW', self.no)
        self.bind(EV_ESCAPE, lambda _e: self.no())
        for button in (self.yes_button, self.no_button):
            button.bind(EV_RETURN, lambda _e, b=button: b.invoke())
        first.focus_set()
        center_on(self, master)
        try:
            self.grab_set()
        except tk.TclError:                       # not viewable yet (e.g. a hidden test root)
            pass

    def yes(self):
        self.answer = True
        self.destroy()

    def no(self):
        self.answer = False
        self.destroy()


class DiscardDialog(QuestionDialog):
    """The modal "not finished" question with the buttons "Discard and close" and "Back to the editor" (the default:
    Escape and the close button go back too). `answer` is True after Discard."""

    def __init__(self, master, message):
        super().__init__(master, 'Packages', message, 'Discard and close', 'Back to the editor', default_yes=False)
        self.discard_button, self.back_button = self.yes_button, self.no_button

    def discard(self):
        self.yes()

    def back(self):
        self.no()


def ask_discard(parent, message):
    """Show the "not finished" question over `parent` and wait; True = discard and close."""
    dialog = DiscardDialog(parent, message)
    dialog.wait_window()
    return dialog.answer


def ask_save(parent, message):
    """Show the save confirmation (save_message) over `parent` and wait; True = "Save and delete" (the default)."""
    dialog = QuestionDialog(parent, 'Package layout changed', message, 'Save and delete', 'Cancel', default_yes=True)
    dialog.wait_window()
    return dialog.answer


def _names(cfg):
    return {p['id']: p['name'] for p in cfg['packages']}


def save_message(old_cfg, new_cfg, changed):
    """The save confirmation of the wireframe: the changed packages (packageedit.changed_packages() pairs over the
    loaded and the saved configuration) with their reasons, the kept ones by name, and "Save and delete?"."""
    names = {**_names(old_cfg), **_names(new_cfg)}
    ids = {pid for pid, _ in changed}
    total = len(new_cfg['packages']) + sum(1 for _, why in changed if why == 'removed')
    lines = [f'  • {names[pid]} - {why}' for pid, why in changed]
    kept = [p['name'] for p in new_cfg['packages'] if p['id'] not in ids]
    head = f'{len(changed)} of {total} packages have changed' if total > 1 else 'The package has changed'
    return (f'{head}. Their generated Rocksmith files (all languages) are deleted, the others are kept:\n\n'
            + '\n'.join(lines) + f'\n\nKept: {", ".join(kept) or "none"}. The arrangement files the packages share are '
            'kept as well; an arrangement no package used before is generated by the next START.\n\n'
            'The next START rebuilds only these packages. Save and delete?')


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class PackageEditorWindow(tk.Toplevel):
    """The modal editor over `master`. `cfg` = the effective package configuration, `settings` = the window settings
    (geometry), `on_save(cfg)` = called with the edited configuration (packageedit.PackageEditor.result()) once the user
    confirmed the deletion of the changed packages' files (or nothing but names / the order changed), `availability` =
    {song number:
    set(variant keys)} of the main window's language for the coverage texts (None: no coverage shown), `missing` = the
    song numbers without a report (named in the coverage tooltip), `active_file` = the program's package file (Save as...
    refuses it). The caller waits with wait_window()."""

    def __init__(self, master, cfg, settings, on_save, availability=None, missing=(), active_file=None):
        super().__init__(master)
        self.active_file = active_file
        self.model, self.settings, self.on_save = PackageEditor(cfg), settings, on_save
        self.availability, self.missing_songs, self.cover = availability, sorted(missing), None
        self.title('Packages')
        self.transient(master)
        place_window(self, settings, 'packages', 1180, 720)
        self._press = self._drag = self._tip = self._tip_job = self._tip_item = self._popup = None
        self._pointer = self._scroll_job = None
        self._swatches = {}
        self.detail_pid = None
        self._build()
        self.refresh()
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        self.bind(EV_ESCAPE, self.on_escape)
        try:
            self.grab_set()
        except tk.TclError:                       # not viewable yet (e.g. a hidden test root)
            pass

    # --- layout ----------------------------------------------------------------------------------------------------

    def _build(self):
        style = ttk.Style(self)
        style.map(STYLE, background=[('selected', '#3a78c8')], foreground=[('selected', 'white')])
        bottom = ttk.Frame(self)
        bottom.pack(side='bottom', fill='x', padx=8, pady=8)
        ttk.Button(bottom, text='Reset to default', command=self.reset).pack(side='left')
        ttk.Button(bottom, text='Minimum', command=self.minimum).pack(side='left', padx=(6, 0))
        self.load_button = ttk.Button(bottom, text='Load...', command=self.load_file)
        self.load_button.pack(side='left', padx=(6, 0))
        self.save_as_button = ttk.Button(bottom, text='Save as...', command=self.save_as)
        self.save_as_button.pack(side='left', padx=(6, 0))
        self.save_button = ttk.Button(bottom, text='Save', command=self.save, default='active')
        self.save_button.pack(side='right')
        ttk.Button(bottom, text='Cancel', command=self.cancel).pack(side='right', padx=6)
        self.reason = ttk.Label(bottom, foreground=ERROR_FG)
        self.reason.pack(side='right', padx=6)
        pane = ttk.PanedWindow(self, orient='horizontal')
        pane.pack(fill='both', expand=True, padx=8, pady=(8, 0))
        left, right = ttk.Frame(pane), ttk.Frame(pane)
        pane.add(left, weight=1)
        pane.add(right, weight=3)
        self._build_left(left)
        self._build_right(right)

    def _build_left(self, left):
        ttk.Label(left, text='Arrangements', font=(UI_FONT, 10, 'bold')).pack(anchor='w')
        frame, self.arr, self.arr_scroll, _ = scrolled(left, ttk.Treeview, columns=('tone', 'info'), show='tree',
                                                       selectmode='browse', style=STYLE)
        self.arr.column('tone', width=30, stretch=False, anchor='center')
        self.arr.column('info', width=28, stretch=False, anchor='center')
        numbers = self.model.tone_numbers()
        for inst in VR.INSTRUMENTS:
            self.arr.insert('', 'end', f'inst:{inst}', text=INST_LABELS[inst], open=True)
            for key in VR.of(inst):
                self.arr.insert(f'inst:{inst}', 'end', f'arr:{key}', text=key,
                                values=(numbers.get(VR.VARIANTS[key].tone, '?'), 'ⓘ'))
        frame.pack(fill='both', expand=True)
        ttk.Label(left, text='Tones', font=(UI_FONT, 10, 'bold')).pack(anchor='w', pady=(8, 0))
        frame, self.tones, self.tones_scroll, _ = scrolled(left, ttk.Treeview, columns=('num', 'name', 'what', 'info'),
                                                           show='headings', selectmode='browse', height=10,
                                                           style=STYLE)
        for col, text, width in (('num', '#', 30), ('name', 'Tone', 120), ('what', 'Sound', 150), ('info', '', 28)):
            self.tones.heading(col, text=text)
            self.tones.column(col, width=width, stretch=col in ('name', 'what'),
                              anchor='center' if col in ('num', 'info') else 'w')
        frame.pack(fill='x')
        for widget, kind in ((self.arr, 'arr'), (self.tones, 'tone')):
            widget.bind(EV_PRESS, self.on_press, add='+')
            widget.bind('<B1-Motion>', self.on_motion)
            widget.bind('<ButtonRelease-1>', self.on_release)
            widget.bind(EV_RETURN, lambda _e, w=widget: self.info_popup(w.focus()))
            widget.bind('<F1>', lambda _e, w=widget: self.info_popup(w.focus()))
        for widget in (self.arr, self.tones):
            widget.bind('<Motion>', self.on_hover)
            widget.bind(EV_LEAVE, lambda _e: self.hide_tip())

    def _build_right(self, right):
        bar = ttk.Frame(right)
        bar.pack(fill='x')
        self.buttons = {}
        for name, text, cmd in (('add', 'Add package', self.add_package), ('remove', 'Remove package',
                                self.remove_package), ('up', 'Up', lambda: self.shift(-1)),
                                ('down', 'Down', lambda: self.shift(1)), ('remove_var', 'Remove variant',
                                self.remove_selected_variant), ('default_tone', 'Default tone', self.default_tone)):
            self.buttons[name] = ttk.Button(bar, text=text, command=cmd)
            self.buttons[name].pack(side='left', padx=(0, 4))
        self.count = ttk.Label(bar)
        self.count.pack(side='right')
        frame, self.tree, self.tree_scroll, self.tree_xscroll = scrolled(right, ttk.Treeview, horizontal=True,
                                                                         columns=('tone', 'desc'), selectmode='browse',
                                                                         style=STYLE)
        self.tree.heading('#0', text='Package / slot / variant')
        self.tree.heading('tone', text='Tone')
        self.tree.heading('desc', text='Description')
        self.tree.column('#0', width=260)
        self.tree.column('tone', width=170, stretch=False, anchor='w')
        self.tree.column('desc', width=380)
        self.tree.tag_configure('reach', background=REACH_BG)
        self.tree.tag_configure('reserve', background=RESERVE_BG)
        self.tree.tag_configure('empty', foreground=EMPTY_FG)
        self.tree.tag_configure('default_tone', foreground=DEFAULT_TONE_FG)
        self.tree.tag_configure('cover_ok', foreground=COVER_OK)
        self.tree.tag_configure('cover_warn', foreground=COVER_WARN)
        self.tree.column('#0', minwidth=TREE_MINWIDTH[0])         # narrower than these together: the horizontal bar
        self.tree.column('desc', minwidth=TREE_MINWIDTH[1])
        frame.pack(fill='both', expand=True, pady=6)
        self.line = tk.Frame(self.tree, height=2, background='#1e6fd9')
        for seq, fn in ((EV_PRESS, self.on_press), ('<B1-Motion>', self.on_motion),
                        ('<ButtonRelease-1>', self.on_release), ('<Button-3>', self.on_right_click),
                        ('<<TreeviewSelect>>', self.on_select), ('<<TreeviewOpen>>', self.on_toggle),
                        ('<<TreeviewClose>>', self.on_toggle), ('<Delete>', self.on_delete),
                        ('<Control-Up>', lambda _e: self.shift(-1)), ('<Control-Down>', lambda _e: self.shift(1)),
                        ('<Motion>', self.on_hover), (EV_LEAVE, lambda _e: self.hide_tip())):
            self.tree.bind(seq, fn, add='+' if seq == EV_PRESS else '')
        self._build_details(right)

    def _build_details(self, right):
        """Name (row 0) with the line of what is missing under it (1), the edition headers (2), title suffix and
        heading per edition (3, 4), the colour rectangle in column 4 spanning rows 0-4, the drop-bonus drop-down with
        its hint (5), the folder / file key (6)."""
        box = ttk.LabelFrame(right, text='Package')
        box.pack(fill='x')
        ttk.Label(box, text='Name').grid(row=0, column=0, sticky='w', padx=6)
        self.name_var = tk.StringVar(self)
        self.name_entry = ttk.Entry(box, textvariable=self.name_var, width=24)
        self.name_entry.grid(row=0, column=1, columnspan=3, sticky='we', padx=2, pady=2)
        for seq in ('<FocusOut>', EV_RETURN):
            self.name_entry.bind(seq, lambda _e: self.apply_package_name())
        self.missing = ttk.Label(box, foreground=ERROR_FG)
        self.missing.grid(row=1, column=1, columnspan=3, sticky='w', padx=2)
        self.name_vars = {}
        for col, ed in enumerate(PK.EDITIONS, 1):
            ttk.Label(box, text=ed).grid(row=2, column=col, sticky='w')
        for row, field in enumerate(NAME_LABELS, 3):
            ttk.Label(box, text=NAME_LABELS[field]).grid(row=row, column=0, sticky='w', padx=6)
            for col, ed in enumerate(PK.EDITIONS, 1):
                var = self.name_vars[field, ed] = tk.StringVar(self)
                entry = ttk.Entry(box, textvariable=var, width=24)
                entry.grid(row=row, column=col, sticky='we', padx=2, pady=2)
                for seq in ('<FocusOut>', EV_RETURN):
                    entry.bind(seq, lambda _e, f=field, e=ed: self.apply_name(f, e))
        self._hover = False
        self._box_bg = self.cget('background')
        self.colour_box = tk.Frame(box, cursor='hand2', takefocus=1, highlightthickness=2,
                                   highlightbackground=self._box_bg, highlightcolor=HOVER)
        self.colour_box.grid(row=0, column=4, rowspan=5, sticky='n', padx=6, pady=4)
        self.colour_canvas = tk.Canvas(self.colour_box, width=COLOUR_BOX[0], height=COLOUR_BOX[1],
                                       highlightthickness=0, cursor='hand2')
        self.colour_canvas.pack()
        for widget in (self.colour_box, self.colour_canvas):
            widget.bind('<Enter>', lambda _e: self.colour_hover(True))
            widget.bind(EV_LEAVE, lambda _e: self.colour_hover(False))
            widget.bind('<Button-1>', self.on_colour_key)
        for seq in ('<space>', EV_RETURN):
            self.colour_box.bind(seq, self.on_colour_key)
        ttk.Label(box, text=DROP_LABEL).grid(row=5, column=0, columnspan=2, sticky='w', padx=6)
        self.drop_var = tk.StringVar(self)
        self.drop_combo = ttk.Combobox(box, textvariable=self.drop_var, state='readonly', width=10,
                                       values=[INST_LABELS[i] for i in VR.INSTRUMENTS])
        self.drop_combo.grid(row=5, column=2, sticky='w', padx=2, pady=2)
        self.drop_combo.bind('<<ComboboxSelected>>', lambda _e: self.apply_drop_bonus())
        self.drop_hint = ttk.Label(box, text=DROP_HINT, foreground='#777777', wraplength=360)
        self.drop_hint.grid(row=5, column=3, columnspan=2, sticky='w', padx=6)
        self.key_label = ttk.Label(box, foreground='#777777')
        self.key_label.grid(row=6, column=0, columnspan=5, sticky='w', padx=6, pady=(2, 4))

    # --- rendering -------------------------------------------------------------------------------------------------

    def swatch(self, rgb):
        """A 12x12 image of a package colour (kept referenced; set as the package row's image); grey while a new
        package has no colour yet."""
        colour = rgb_hex(rgb) if rgb is not None else NO_COLOUR
        if colour not in self._swatches:
            img = tk.PhotoImage(master=self, width=12, height=12)
            img.put(colour, to=(0, 0, 12, 12))
            self._swatches[colour] = img
        return self._swatches[colour]

    def draw_colour(self, rgb):
        """Draw the colour rectangle: the colour with its hex code at the top (and "Click to change" while hovered),
        or hatched with a red dashed frame and "Pick a colour" while the package has no colour."""
        c = self.colour_canvas
        c.delete('all')
        w, h = COLOUR_BOX
        if rgb is None:
            c.configure(background='white')
            for x in range(-h, w, 10):
                c.create_line(x, h, x + h, 0, fill='#d0d0d0', tags='hatch')
            c.create_rectangle(2, 2, w - 2, h - 2, outline=ERROR_FG, dash=(4, 3))
            c.create_text(w // 2, h // 2, text='Pick a\ncolour', fill=ERROR_FG, justify='center', tags='hint')
            return
        fg = '#000000' if PK.luminance(rgb) > PK.LIGHT_LUMINANCE else '#ffffff'
        c.configure(background=rgb_hex(rgb))
        c.create_text(w // 2, 10, text=rgb_hex(rgb).upper(), fill=fg, font=(UI_FONT, 8), tags='hex')
        if self._hover:
            c.create_text(w // 2, h // 2 + 6, text='Click to change', fill=fg, tags='hint')

    def colour_hover(self, on):
        """<Enter> / <Leave> of the colour rectangle: the blue frame and the "Click to change" hint."""
        self._hover = on
        self.colour_box.configure(highlightbackground=HOVER if on else self._box_bg)
        if self.detail_pid in self.model.ids():
            self.draw_colour(self.model.package(self.detail_pid)['rgb'])

    def update_status(self):
        """The red line of what the detail package lacks, and Save / Save as... disabled with the reason while a
        package is unfinished."""
        unfinished = self.model.unfinished()
        own = dict(unfinished).get(self.detail_pid, [])
        self.missing.configure(text='. '.join(capitalised(m) for m in own) + ('.' if own else ''))
        if unfinished:
            pid, missing = unfinished[0]
            more = f' (and {len(unfinished) - 1} more)' if len(unfinished) > 1 else ''
            self.reason.configure(text=f'Cannot save: "{self.model.label(pid)}" - {missing[0]}{more}')
            self.save_button.state(['disabled'])
            self.save_as_button.state(['disabled'])
        else:
            self.reason.configure(text='')
            self.save_button.state([STATE_ENABLED])
            self.save_as_button.state([STATE_ENABLED])

    def refresh(self, select=None):
        """Rebuild the tone list and the package tree from the model, keeping the open / selected rows."""
        numbers = self.model.tone_numbers()
        self._fill_tones(numbers)
        self.cover = None if self.availability is None else coverage(self.model.cfg, self.availability)
        known = self.tree.get_children()
        opened = {i for i in self._all_items() if self.tree.item(i, 'open')} if known else None
        select = select or (self.tree.selection() or (None,))[0]
        self.tree.delete(*known)
        for p in self.model.packages:
            self._insert_package(p, opened)
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
            self.tree.focus(select)
            self.tree.see(select)
        n = len(self.model.packages)
        self.count.configure(text=f'{n} package' + ('s' if n != 1 else ''))
        self.on_select()

    def _fill_tones(self, numbers):
        self.tones.delete(*self.tones.get_children())
        for name, entry in self.model.cfg['tones'].items():
            self.tones.insert('', 'end', f'tone:{name}', values=(numbers[name], name, entry.get('title', ''), 'ⓘ'))

    def _insert_package(self, p, opened):
        """Insert a package row with its slots; `opened` is the set of open rows, None to open everything."""
        pid = p['id']
        self.tree.insert('', 'end', f'pkg:{pid}', text=p['name'] or NEW_ROW, image=self.swatch(p['rgb']),
                         values=('', self._package_desc(p)), open=opened is None or f'pkg:{pid}' in opened)
        for inst in VR.INSTRUMENTS:
            sid = f'slot:{pid}:{inst}'
            self.tree.insert(f'pkg:{pid}', 'end', sid, text=INST_LABELS[inst],
                             open=opened is None or sid in opened)
            rows = self.model.rows(pid, inst)
            for i, row in enumerate(rows):
                desc = self._row_desc(rows, i)
                if self.cover is not None:
                    desc += ' · ' + used_text(self.cover[pid][inst].used[i])
                self.tree.insert(sid, 'end', f'var:{pid}:{inst}:{i}', text=row.variant,
                                 tags=(row.reach,) + (('default_tone',) if row.default else ()),
                                 values=(f'{row.number} {row.tone}', desc))
            self._slot_text(sid)

    def _all_items(self, parent=''):
        for i in self.tree.get_children(parent):
            yield i
            yield from self._all_items(i)

    @staticmethod
    def _package_desc(p):
        return f'{p["heading"]["H"]} -{p["title_suffix"]["H"] or " (no suffix)"}'

    @staticmethod
    def _row_desc(rows, i):
        """main / bonus for the rows that reach a song (1st / 2nd when a variant of the slot is conditional),
        reserve for the rest."""
        if rows[i].reach != 'reach':
            return 'reserve'
        conditional = any(availability(r.variant) for r in rows)
        return (('1st', '2nd') if conditional else ('main', 'bonus'))[i]

    def _slot_text(self, sid):
        """A slot row's description: the empty-slot note or, while collapsed, its entries inline with their tone
        numbers; then the coverage text (coloured by the row's tag)."""
        _, pid, inst = parse_item(sid)
        rows = self.model.rows(pid, inst)
        if not rows:
            parts = [EMPTY_SLOT]
        else:
            parts = [] if self.tree.item(sid, 'open') else [', '.join(f'{r.variant} {r.number}' for r in rows)]
        tag = None
        if self.cover is not None and pid in self.cover:
            text, tag = coverage_text(self.cover[pid][inst], len(self.availability))
            parts.append(text)
        if not rows:
            tags = ('empty',)
        elif tag:
            tags = (tag,)
        else:
            tags = ()
        self.tree.item(sid, values=('', ' · '.join(parts)), tags=tags)

    def on_toggle(self, _event=None):
        item = self.tree.focus()
        if item.startswith(SLOT_PREFIX):
            self.after_idle(lambda: self.tree.exists(item) and self._slot_text(item))

    # --- selection and details -------------------------------------------------------------------------------------

    def selected(self):
        return parse_item((self.tree.selection() or ('',))[0])

    def selected_package(self):
        sel = self.selected()
        return sel[1] if sel else None

    def selected_variant(self):
        """(pid, instrument, entry index) of the selected variant row, or None."""
        sel = self.selected()
        if not sel or sel[0] != 'var':
            return None
        return sel[1:]

    def on_select(self, _event=None):
        """Show the selected package's details and enable the toolbar buttons that apply."""
        pid = self.selected_package() or (self.model.ids() or [None])[0]
        self.detail_pid = pid
        p = self.model.package(pid)
        if self.model.is_new(pid):
            key = (f'{self.model.planned_key(pid)} (given when the package is first saved)' if p['name'].strip()
                   else '(made from the name when the package is first saved)')
        else:
            key = (f'{p["folder"] or "-"}, DLC-key suffix {p["dlc_suffix"] or "-"} (fixed when the package was '
                   'created; renaming does not change it)')
        self.key_label.configure(text=f'Folder / file key: {key}')
        self.name_var.set(p['name'])
        self.drop_var.set(INST_LABELS[self.model.drop_bonus(pid)])
        self.draw_colour(p['rgb'])
        self.update_status()
        for (field, ed), var in self.name_vars.items():
            var.set(p[field][ed])
        var_sel = self.selected_variant()
        self._enable('remove', len(self.model.packages) > 1)
        self._enable('remove_var', var_sel is not None)
        self._enable('default_tone', var_sel is not None and self.model.override(*var_sel) is not None)

    def _enable(self, name, on):
        self.buttons[name].state([STATE_ENABLED] if on else ['disabled'])

    def apply_name(self, field, edition):
        """Copy a details field into the model (on focus-out / Enter) and update the package row's text."""
        pid = self.detail_pid
        if pid is None or pid not in self.model.ids():
            return
        text = self.name_vars[field, edition].get()
        if self.model.package(pid)[field][edition] != text:
            self.model.set_name(pid, field, edition, text)
            self.tree.item(f'pkg:{pid}', values=('', self._package_desc(self.model.package(pid))))

    def apply_package_name(self):
        """Copy the Name field into the model (on focus-out / Enter) and update the package row's text."""
        pid = self.detail_pid
        if pid is None or pid not in self.model.ids():
            return
        name = self.name_var.get()
        if self.model.package(pid)['name'] != name:
            self.model.set_package_name(pid, name)
            self.tree.item(f'pkg:{pid}', text=name or NEW_ROW)
            if self.model.is_new(pid):                # the texts the name filled in, the planned key
                self.on_select()
            else:
                self.update_status()

    def apply_drop_bonus(self):
        """Copy the drop-bonus drop-down's choice (a display name of INST_LABELS) into the model."""
        pid = self.detail_pid
        if pid is None or pid not in self.model.ids():
            return
        inst = {label: i for i, label in INST_LABELS.items()}[self.drop_var.get()]
        if self.model.drop_bonus(pid) != inst:
            self.model.set_drop_bonus(pid, inst)
            self.refresh()                       # the coverage texts follow the drop

    def on_colour_key(self, _event=None):
        self.pick_colour()
        return 'break'

    def pick_colour(self):
        """Open the colour chooser for the detail package; a colour too close to another package's is refused with
        the model's message and the chooser opens again. Returns whether a colour was set."""
        pid = self.detail_pid
        if pid is None or pid not in self.model.ids():
            return False
        rgb = self.model.package(pid)['rgb']
        initial = rgb_hex(rgb) if rgb is not None else None
        while True:
            chosen, _hex = colorchooser.askcolor(initialcolor=initial, title=f'Colour of "{self.model.label(pid)}"',
                                                 parent=self)
            if chosen is None:
                return False
            chosen = [int(round(v)) for v in chosen]
            try:
                self.model.set_rgb(pid, chosen)
            except EditError as e:
                messagebox.showerror('Packages', str(e), parent=self)
                initial = rgb_hex(chosen)
                continue
            self.refresh()
            return True

    # --- edits -----------------------------------------------------------------------------------------------------

    def edit(self, fn, *args, select=None):
        """Run a model edit; a refused one is shown as an error. Rebuilds the tree afterwards."""
        try:
            result = fn(*args)
        except EditError as e:
            messagebox.showerror('Packages', str(e), parent=self)
            return None
        self.refresh(select)
        return result

    def add_package(self):
        try:
            pid = self.model.add_package(after=self.selected_package())
        except EditError as e:                     # pragma: no cover - add_package refuses nothing
            messagebox.showerror('Packages', str(e), parent=self)
            return
        self.refresh(f'pkg:{pid}')
        self.name_entry.focus_set()

    def remove_package(self, pid=None):
        pid = pid or self.selected_package()
        if pid and messagebox.askyesno('Packages', f'Remove the package {pid!r}?', parent=self):
            self.edit(self.model.remove_package, pid)

    def shift(self, delta):
        """Move the selected variant (inside its slot) or package up (-1) / down (+1)."""
        var = self.selected_variant()
        if var:
            pid, inst, i = var
            at = self.edit(self.model.shift_entry, pid, inst, i, delta)
            self.refresh(f'var:{pid}:{inst}:{at}')
        elif self.selected_package():
            pid = self.selected_package()
            self.edit(self.model.shift_package, pid, delta, select=f'pkg:{pid}')
        return 'break'

    def remove_selected_variant(self):
        var = self.selected_variant()
        if var:
            pid, inst, i = var
            self.edit(self.model.remove_entry, pid, inst, i, select=f'slot:{pid}:{inst}')

    def default_tone(self):
        """Give the selected entry its variant's default tone."""
        var = self.selected_variant()
        if var:
            self.edit(self.model.default_entry_tone, *var, select=f'var:{var[0]}:{var[1]}:{var[2]}')

    def on_delete(self, _event=None):
        sel = self.selected()
        if sel and sel[0] == 'var':
            self.remove_selected_variant()
        elif sel and sel[0] == 'pkg':
            self.remove_package(sel[1])
        return 'break'

    # --- drag and drop ---------------------------------------------------------------------------------------------

    def source_of(self, widget, item):
        """The drag source of a row: ('arr', key), ('tone', name), ('var', pid, inst, entry index, key), ('pkg', pid)
        or None."""
        if not item:
            return None
        kind, _, rest = item.partition(':')
        if widget is self.arr and kind == 'arr':
            return 'arr', rest
        if widget is self.tones and kind == 'tone':
            return 'tone', rest
        if widget is self.tree:
            sel = parse_item(item)
            if sel[0] == 'var':
                return 'var', *sel[1:], self.model.slot(sel[1], sel[2])[sel[3]]['variant']
            if sel[0] == 'pkg':
                return sel
        return None

    def drop_action(self, source, item):
        """The edit dropping `source` on package-tree row `item` makes (a callable), or None when refused."""
        target = parse_item(item)
        if not source or not target:
            return None
        if source[0] == 'pkg':
            return (lambda: self.edit(self.model.move_package, source[1], self.model.ids().index(target[1]),
                                      select=f'pkg:{source[1]}')) if target[0] == 'pkg' else None
        if source[0] == 'tone':
            if target[0] != 'var':
                return None
            pid, inst, i = target[1:]
            if source[1] not in self.model.tones_for(inst):
                return None
            return lambda: self.edit(self.model.set_entry_tone, pid, inst, i, source[1], select=item)
        key = source[1] if source[0] == 'arr' else source[4]
        inst = VR.VARIANTS[key].instrument
        pid = target[1]
        if target[0] != 'pkg' and target[2] != inst:
            return None
        index = target[3] if target[0] == 'var' else None
        if source[0] == 'arr':
            return lambda: self._drop_variant(self.model.insert_entry, pid, inst, key, index)
        return lambda: self._drop_variant(self.model.move_entry, source[1], inst, source[3], pid, index, dest=pid)

    def _drop_variant(self, fn, *args, dest=None):
        pid, inst = (dest or args[0]), args[1]
        at = self.edit(fn, *args)
        self.refresh(f'var:{pid}:{inst}:{at}')

    def target_at(self, x_root, y_root):
        """The package-tree row under the pointer (of the visible, possibly scrolled part), or None."""
        if self.winfo_containing(x_root, y_root) not in (self.tree, self.line):
            return None
        return self.tree.identify_row(y_root - self.tree.winfo_rooty()) or None

    def edge_scroll(self, x_root, y_root):
        """-1 / 1 while the pointer is over the package tree's column within EDGE_SCROLL pixels of the top of its rows
        (on the heading or just above the tree, too) / of its bottom edge (or just below it), else 0."""
        tree = self.tree
        x, y = x_root - tree.winfo_rootx(), y_root - tree.winfo_rooty()
        if not 0 <= x < tree.winfo_width():
            return 0
        if -EDGE_SCROLL <= y < EDGE_SCROLL or 'heading' in (tree.identify_region(x, y),
                                                             tree.identify_region(x, y - EDGE_SCROLL)):
            return -1
        height = tree.winfo_height()
        return 1 if height - EDGE_SCROLL <= y < height + EDGE_SCROLL else 0

    def _edge_tick(self):
        """While a drag stays at an edge of the tree: scroll one row, update the target, and come back."""
        self._scroll_job = None
        delta = self.edge_scroll(*self._pointer) if self._drag is not None and self._pointer else 0
        if not delta:
            return
        self.tree.yview_scroll(delta, 'units')
        self._update_target(*self._pointer)
        self._scroll_job = self.after(EDGE_SCROLL_MS, self._edge_tick)

    def _update_target(self, x_root, y_root):
        """The cursor and the insertion line for the drop target under the pointer."""
        item = self.target_at(x_root, y_root)
        allowed = self.drop_action(self._press[0], item) is not None
        self.configure(cursor='' if allowed else NO_DROP)
        self._show_line(item if allowed else None)

    def on_press(self, event):
        widget = event.widget
        item = widget.identify_row(event.y)
        if self._info_cell(widget, item, widget.identify_column(event.x)):
            self.info_popup(item)
            self._press = None
            return
        source = self.source_of(widget, item)
        self._press = (source, event.x_root, event.y_root) if source else None

    def on_motion(self, event):
        if not self._press:
            return
        source, x0, y0 = self._press
        if not self._drag:
            if abs(event.x_root - x0) < DRAG_START and abs(event.y_root - y0) < DRAG_START:
                return
            self._drag = tk.Toplevel(self)
            self._drag.overrideredirect(True)
            ttk.Label(self._drag, text=source[-1] if source[0] != 'pkg' else source[1], relief='solid',
                      padding=(6, 2)).pack()
        self._drag.geometry(f'+{event.x_root + 12}+{event.y_root + 8}')
        self._pointer = event.x_root, event.y_root
        self._update_target(*self._pointer)
        if self._scroll_job is None and self.edge_scroll(*self._pointer):
            self._scroll_job = self.after(EDGE_SCROLL_MS, self._edge_tick)

    def _show_line(self, item):
        """The blue insertion line: above a variant row, below a slot / package row; hidden for None."""
        box = self.tree.bbox(item) if item else ''
        if not box:
            self.line.place_forget()
            return
        _, y, _w, h = box
        self.line.place(x=0, y=y if item.startswith('var:') else y + h - 2, relwidth=1)

    def on_release(self, event):
        press, dragging = self._press, self._drag is not None
        self.end_drag()
        if press and dragging:
            action = self.drop_action(press[0], self.target_at(event.x_root, event.y_root))
            if action:
                action()

    def end_drag(self):
        """Forget the press and remove the drag window, cursor and insertion line."""
        self._press = self._pointer = None
        if self._scroll_job is not None:
            self.after_cancel(self._scroll_job)
            self._scroll_job = None
        if self._drag is not None:
            self._drag.destroy()
            self._drag = None
        self.configure(cursor='')
        self.line.place_forget()

    # --- context menu ----------------------------------------------------------------------------------------------

    def context_menu(self, item):
        """The context menu of a package-tree row (not posted)."""
        menu = tk.Menu(self, tearoff=0)
        sel = parse_item(item)
        if sel[0] == 'var':
            pid, inst, i = sel[1:]
            key = self.model.slot(pid, inst)[i]['variant']
            menu.add_command(label='Move up', command=lambda: self.shift(-1))
            menu.add_command(label='Move down', command=lambda: self.shift(1))
            menu.add_command(label='Remove from slot', accelerator='Del', command=self.remove_selected_variant)
            tones = tk.Menu(menu, tearoff=0)
            numbers = self.model.tone_numbers()
            for name in self.model.tones_for(inst):
                title = self.model.cfg['tones'][name].get('title', '')
                tones.add_command(label=f'{numbers[name]}  {name}' + (f'  ({title})' if title else ''),
                                  command=lambda t=name: self.edit(self.model.set_entry_tone, pid, inst, i, t, select=item))
            menu.add_cascade(label='Set tone', menu=tones)
            menu.add_command(label='Default tone', command=self.default_tone)
            menu.add_command(label=f'About {key}', command=lambda: self.info_popup(f'arr:{key}'))
        elif sel[0] == 'pkg':
            menu.add_command(label='Add package', command=self.add_package)
            menu.add_command(label='Remove package', command=lambda: self.remove_package(sel[1]),
                             state='normal' if len(self.model.packages) > 1 else 'disabled')
            menu.add_command(label='Change colour...', command=lambda: self.change_colour(sel[1]))
            menu.add_command(label='Move up', command=lambda: self.shift(-1))
            menu.add_command(label='Move down', command=lambda: self.shift(1))
        else:
            menu.add_command(label='Remove all variants',
                             command=lambda: self.edit(self.model.clear_slot, sel[1], sel[2], select=item))
        return menu

    def change_colour(self, pid):
        """The package context menu's "Change colour...": select the package and open the colour chooser."""
        self.refresh(f'pkg:{pid}')
        return self.pick_colour()

    def on_right_click(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.tree.focus(item)
            self.context_menu(item).tk_popup(event.x_root, event.y_root)

    # --- info popups and tooltips ----------------------------------------------------------------------------------

    def info_text(self, item):
        """The info text of an arrangement or tone row, or None."""
        kind, _, name = (item or '').partition(':')
        numbers = self.model.tone_numbers()
        if kind == 'arr':
            return variant_info(name, numbers)
        if kind == 'tone' and name in self.model.cfg['tones']:
            return tone_info(name, self.model.cfg['tones'][name], numbers[name])
        return None

    def info_popup(self, item):
        """A small window with the info text of an arrangement or tone row and a Close button, centred on the editor."""
        text = self.info_text(item)
        if text is None:
            return
        self.close_popup()
        self._popup = top = tk.Toplevel(self)
        top.title(item.partition(':')[2])
        top.transient(self)
        ttk.Label(top, text=text, wraplength=420, justify='left', padding=12).pack()
        ttk.Button(top, text='Close', command=self.close_popup).pack(pady=(0, 10))
        top.bind(EV_ESCAPE, lambda _e: self.close_popup())
        center_on(top, self)

    def close_popup(self):
        if self._popup is not None:
            if self._popup.winfo_exists():
                self._popup.destroy()
            self._popup = None
            return True
        return False

    def _info_cell(self, widget, item, column):
        """Whether (row, column) is the info icon of an arrangement or tone row."""
        return ((widget is self.arr and item.startswith('arr:') and column == ARR_INFO)
                or (widget is self.tones and item.startswith('tone:') and column == TONE_INFO))

    def missing_text(self):
        """The coverage tooltip: the songs without a report (left out of the counts), or None."""
        if self.cover is None or not self.missing_songs:
            return None
        return (f'Not counted: {songs(len(self.missing_songs))} of this language have no generated report yet '
                f'({song_ranges(self.missing_songs)}).')

    def tip_text(self, item):
        """The tooltip of a row: the info text of an arrangement / tone, the missing songs of a slot / entry row."""
        if (item or '').startswith((SLOT_PREFIX, 'var:')):
            return self.missing_text()
        return self.info_text(item)

    def on_hover(self, event):
        """Schedule the tooltip over an info icon of the two lists, or over the description of a slot / entry row of
        the tree while songs lack a report; hide it elsewhere."""
        widget = event.widget
        item, column = widget.identify_row(event.y), widget.identify_column(event.x)
        if widget is self.tree:
            show = item.startswith((SLOT_PREFIX, 'var:')) and column == DESC and self.missing_text() is not None
        else:
            show = self._info_cell(widget, item, column)
        if not show or item != self._tip_item:
            self.hide_tip()
        if show and self._tip is None and self._tip_job is None:
            self._tip_item = item
            self._tip_job = self.after(TOOLTIP_MS, lambda: self.show_tip(item, event.x_root, event.y_root))

    def show_tip(self, item, x, y):
        self._tip_job = None
        self._tip_item = item
        self._tip = tk.Toplevel(self)
        self._tip.overrideredirect(True)
        self._tip.geometry(f'+{x + 14}+{y + 10}')
        tk.Label(self._tip, text=self.tip_text(item), justify='left', wraplength=380, background='#ffffe0',
                 relief='solid', borderwidth=1, padx=6, pady=4).pack()

    def hide_tip(self):
        self._tip_item = None
        if self._tip_job is not None:
            self.after_cancel(self._tip_job)
            self._tip_job = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    # --- closing ---------------------------------------------------------------------------------------------------

    def on_escape(self, _event=None):
        """Escape cancels a drag, else closes a popup, else cancels the editor."""
        if self._drag is not None or self._press:
            self.end_drag()
        elif not self.close_popup():
            self.cancel()

    def _apply_all_names(self):
        self.apply_package_name()
        for field, ed in self.name_vars:
            self.apply_name(field, ed)

    def close(self):
        self.hide_tip()
        self.close_popup()
        self.end_drag()
        save_window(self, self.settings, 'packages')
        self.destroy()

    def cancel(self):
        """Discard the editing copy: with an unfinished package after the "not finished" question, else after
        "Discard your changes?" when something changed."""
        self._apply_all_names()
        unfinished = self.model.unfinished()
        if unfinished:
            if ask_discard(self, unfinished_message(self.model, unfinished)):
                self.close()
            return
        if not self.model.changed() or messagebox.askyesno('Packages', 'Discard your changes?', parent=self):
            self.close()

    def reset(self):
        if messagebox.askyesno('Packages', 'Replace the packages with the built-in default? Nothing is written '
                               'until Save.', parent=self):
            self.model.reset_to_default()
            self.refresh()

    def minimum(self):
        """Minimum: one package with the basic lead, rhythm and bass - the least disk space and time."""
        if messagebox.askyesno('Packages', 'Replace the packages with the minimum: one package with the basic lead, '
                               'rhythm and bass arrangement? It needs the least disk space and time. Nothing is '
                               'written until Save.', parent=self):
            self.model.reset_to_minimum()
            self.refresh()

    def _initial_dir(self):
        folder = self.settings.get(DIR_SETTING)
        if not folder and self.active_file:
            folder = str(Path(self.active_file).parent)
        return folder if folder and os.path.isdir(folder) else None

    def load_file(self):
        """Load...: replace the editing copy with a chosen package file, after a question when there are changes that
        would be lost. Nothing is written until Save."""
        self._apply_all_names()
        if self.model.changed() and not messagebox.askyesno('Packages', 'Replace your unsaved changes with a package '
                                                            'file?', parent=self):
            return
        path = filedialog.askopenfilename(parent=self, title='Load packages', filetypes=FILE_TYPES,
                                          initialdir=self._initial_dir())
        if not path:
            return
        try:
            self.model.load_file(path)
        except EditError as e:
            messagebox.showerror('Packages', f'The file cannot be loaded:\n\n{e}', parent=self)
            return
        self.settings.set(DIR_SETTING, str(Path(path).parent))
        self.refresh()

    def save_as(self):
        """Save as...: write the editing copy to a chosen package file; the editor stays open and the program's own
        packages are not changed."""
        self._apply_all_names()
        errors = self.model.errors()
        if errors:
            messagebox.showerror('Packages', 'The packages cannot be saved:\n\n' + '\n'.join(errors), parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title='Save packages as', filetypes=FILE_TYPES,
                                            defaultextension='.json', initialdir=self._initial_dir(),
                                            initialfile='my-packages.json')
        if not path:
            return
        if self.active_file and _same_file(path, self.active_file):
            messagebox.showerror('Packages', f'{path} is the file the program works with. The Save button writes it; '
                                 'choose another name.', parent=self)
            return
        try:
            self.model.export_file(path)
        except EditError as e:
            messagebox.showerror('Packages', str(e), parent=self)
            return
        self.settings.set(DIR_SETTING, str(Path(path).parent))

    def save(self):
        """Validate; close when unchanged; hand the result to on_save without a question when no package's generated
        files change (only names / the order did), else after the save confirmation listing the changed packages."""
        self._apply_all_names()
        errors = self.model.errors()
        if errors:
            messagebox.showerror('Packages', 'The packages cannot be saved:\n\n' + '\n'.join(errors), parent=self)
            return
        if not self.model.changed():
            self.close()
            return
        result = self.model.result()
        changed = changed_packages(self.model.saved, result)
        if changed and not ask_save(self, save_message(self.model.saved, result, changed)):
            return
        self.on_save(result)
        self.close()
