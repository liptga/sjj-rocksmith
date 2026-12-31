"""The window's dialogs: the first-start agreement (its text gets an auto-hiding scrollbar, `sjjgui.autoscroll`; in
English, Hungarian or German, `sjjgui.agreement_texts`),
the install help of a requirement, the package popup, the confirmation of the automatic install."""
import re
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from sjjrs.winpos import place_window, save_window
from sjjgui.agreement_texts import LANGUAGE_LABEL, LANGUAGES, TEXTS, default_language
from sjjgui.autoscroll import scrolled_text
from sjjgui.settings import CLICK_EVENT, UI_FONT, license_page
from sjjgui.songs import package_popup_lines

AGREEMENT = TEXTS['en']['text']                    # the English text (the other languages: sjjgui.agreement_texts)

AGREEMENT_SIZE = (720, 640)          # first-time size of the agreement window
AGREEMENT_MIN = (640, 600)           # also enlarges the 640x520 remembered by older versions


def agreement_dialog(root, settings, lang=None):
    """Modal agreement; returns True when accepted. It opens in the language of Windows (English unless that is
    Hungarian or German); the dropdown below the text switches the text, the title, the link and the buttons."""
    dlg = tk.Toplevel(root)
    lang = lang or default_language()
    t = TEXTS[lang]
    dlg.title(t['title'])
    place_window(dlg, settings, 'agreement', AGREEMENT_SIZE[0], AGREEMENT_SIZE[1])
    dlg.minsize(*AGREEMENT_MIN)
    dlg.transient(root)
    dlg.grab_set()
    result = {'ok': False, 'lang': lang}
    # the bottom rows are packed first: when the window is small, the text shrinks (it scrolls), never the buttons
    bar = ttk.Frame(dlg)
    bar.pack(side='bottom', fill='x', padx=10, pady=(4, 10))
    agree = tk.BooleanVar()
    check = ttk.Checkbutton(dlg, variable=agree, command=lambda: accept.configure(state='normal' if agree.get() else 'disabled'),
                            text=t['check'])
    check.pack(side='bottom', anchor='w', padx=12, pady=4)
    link = ttk.Label(dlg, text=t['link'], foreground='#0563c1', cursor='hand2', font=(UI_FONT, 10, 'underline'))
    link.bind(CLICK_EVENT, lambda _e: webbrowser.open(license_page(result['lang']).resolve().as_uri()))
    link.pack(side='bottom', anchor='w', padx=12)
    pick = ttk.Frame(dlg)
    pick.pack(side='bottom', fill='x', padx=12, pady=(2, 6))
    ttk.Label(pick, text=LANGUAGE_LABEL).pack(side='left')
    language = ttk.Combobox(pick, state='readonly', width=12, values=list(LANGUAGES.values()))
    language.set(LANGUAGES[lang])
    language.pack(side='left', padx=8)
    # the scrollbar beside the text is shown only while the text does not fit the window
    frame, text, dlg.scrollbar = scrolled_text(dlg, wrap='word', padx=10, pady=10, font=(UI_FONT, 10), height=10)
    text.insert('1.0', t['text'])
    text.configure(state='disabled')
    frame.pack(fill='both', expand=True, padx=10, pady=(10, 4))
    dlg.text = text

    def close():
        save_window(dlg, settings, 'agreement')
        dlg.destroy()

    def accept_click():
        result['ok'] = True
        close()

    accept = ttk.Button(bar, text=t['accept'], state='disabled', command=accept_click)
    accept.pack(side='right')
    decline = ttk.Button(bar, text=t['decline'], command=close)
    decline.pack(side='right', padx=6)

    def change_language(_event=None):
        new = next(code for code, name in LANGUAGES.items() if name == language.get())
        result['lang'] = new
        t = TEXTS[new]
        dlg.title(t['title'])
        link.configure(text=t['link'])
        check.configure(text=t['check'])
        accept.configure(text=t['accept'])
        decline.configure(text=t['decline'])
        text.configure(state='normal')
        text.delete('1.0', 'end')
        text.insert('1.0', t['text'])
        text.configure(state='disabled')

    language.bind('<<ComboboxSelected>>', change_language)
    dlg.protocol('WM_DELETE_WINDOW', close)
    root.wait_window(dlg)
    return result['ok']


URL_RE = re.compile(r'https?://[^\s)]+[^\s).,;:]')


def info_segments(text):
    """Split a requirement's install help into ('text' | 'url' | 'command', str) pieces, one list per line: a
    line indented by four spaces is a command (gets a copy button), URLs inside the other lines are links."""
    lines = []
    for line in text.split('\n'):
        if line.startswith('    ') and line.strip():
            lines.append([('command', line.strip())])
            continue
        parts, at = [], 0
        for m in URL_RE.finditer(line):
            if m.start() > at:
                parts.append(('text', line[at:m.start()]))
            parts.append(('url', m.group()))
            at = m.end()
        if at < len(line):
            parts.append(('text', line[at:]))
        lines.append(parts)
    return lines


class InfoDialog(tk.Toplevel):
    """How to install a missing requirement, with a chooser for its location. Links in the help open in the
    browser; every command has a small button that copies it to the clipboard."""

    def __init__(self, app, req):
        super().__init__(app.root)
        self.title(req.name)
        self.transient(app.root)
        self.geometry('620x440')
        ttk.Label(self, text=req.status_text(), font=(UI_FONT, 10, 'bold'), wraplength=580).pack(anchor='w', padx=12, pady=(12, 6))
        bar = ttk.Frame(self)
        bar.pack(side='bottom', fill='x', padx=12, pady=12)
        self.text = self.help_text(req.info)
        self.text.pack(fill='both', expand=True, padx=12)
        ttk.Button(bar, text='Close', command=self.destroy).pack(side='right')
        if req.choose:                                          # a setting (Smart App Control) has no location
            ttk.Button(bar, text='Choose location...', command=lambda: self.choose(app, req)).pack(side='left')
        ttk.Button(bar, text='Check again', command=lambda: (app.check_requirements(), self.destroy())).pack(side='left', padx=6)

    def help_text(self, info):
        text = tk.Text(self, wrap='word', relief='flat', font=(UI_FONT, 9), background=self.cget('background'),
                       cursor='arrow', height=1)
        text.tag_configure('url', foreground='#0b57d0', underline=True)
        text.tag_configure('command', font=('Consolas', 9))
        text.tag_bind('url', '<Enter>', lambda _e: text.configure(cursor='hand2'))
        text.tag_bind('url', '<Leave>', lambda _e: text.configure(cursor='arrow'))
        self.copy_buttons, self.links = [], []
        for i, parts in enumerate(info_segments(info)):
            if i:
                text.insert('end', '\n')
            for kind, piece in parts:
                if kind == 'url':
                    tag = f'url{len(self.links)}'                    # own tag per link for its click binding
                    self.links.append(piece)
                    text.insert('end', piece, ('url', tag))
                    text.tag_bind(tag, CLICK_EVENT, lambda _e, u=piece: self.open_link(u))
                elif kind == 'command':
                    btn = ttk.Button(text, text='Copy', width=7)       # before the command: never wraps away
                    btn.configure(command=lambda c=piece, b=btn: self.copy(c, b))
                    text.window_create('end', window=btn, padx=12, pady=2)
                    text.insert('end', piece, 'command')
                    self.copy_buttons.append(btn)
                else:
                    text.insert('end', piece)
        text.configure(state='disabled')
        return text

    def open_link(self, url):
        webbrowser.open(url)

    def copy(self, command, button):
        self.clipboard_clear()
        self.clipboard_append(command)
        button.configure(text='Copied')
        self.after(1500, lambda: button.winfo_exists() and button.configure(text='Copy'))

    def choose(self, app, req):
        p = (filedialog.askdirectory(title=req.hint, parent=self) if req.choose == 'dir'
             else filedialog.askopenfilename(title=req.hint, parent=self, filetypes=[('Program', '*.exe'), ('All', '*.*')]))
        if p:
            app.settings.set('path_' + req.key, str(Path(p)))
            app.check_requirements()
            self.destroy()


class PackagePopup(tk.Toplevel):
    """Rich-text popup for a package's arrangement list (`package_popup_lines`): the Lead/Rhythm/Bass/Vocal
    labels in bold, the description after them in plain text. A plain `tkinter.Text` with tags renders this
    without any extra dependency (no HTML engine needed for text this simple)."""

    def __init__(self, app, n, title, package, parts, dropped=None):
        super().__init__(app.root)
        lines = package_popup_lines(n, title, package, parts, app.packages, dropped)
        self.title(lines[1][1])                                         # '<name> package'
        self.transient(app.root)
        w, h = 560, 360
        x, y = (self.winfo_screenwidth() - w) // 2, (self.winfo_screenheight() - h) // 2
        self.geometry(f'{w}x{h}+{max(x, 0)}+{max(y, 0)}')
        text = tk.Text(self, wrap='word', padx=12, pady=10, font=(UI_FONT, 10), relief='flat',
                        background=self.cget('background'))
        text.tag_configure('heading', font=(UI_FONT, 12, 'bold'))
        text.tag_configure('bold', font=(UI_FONT, 10, 'bold'))
        for i, (label, rest) in enumerate(lines):
            if label:
                text.insert('end', f'{label} ', 'bold')
                text.insert('end', rest + '\n')
            elif i == 0:
                text.insert('end', rest + '\n', 'heading')
            elif i == 1:
                text.insert('end', rest + '\n', 'bold')
            else:
                text.insert('end', rest + '\n')
        text.configure(state='disabled')
        text.pack(fill='both', expand=True, padx=10, pady=(10, 4))
        ttk.Button(self, text='Close', command=self.destroy).pack(pady=(0, 10))


INSTALL_NOTE = (
    'Everything is downloaded from the places listed above and installed without further questions: winget accepts '
    'the packages\' licences on your behalf. {admin} Wwise itself needs your own free Audiokinetic account, so only its '
    'runtimes are installed and its download page opens. The Android SDK is installed only when you tick it: ticking it '
    'accepts its licence. The output goes to the console below.')


class InstallDialog(tk.Toplevel):
    """Asks which missing requirements to install by themselves (install_requirements.py): one tick box per item, with
    what it downloads and from where; the required ones and Demucs are ticked, the other optional ones not. `on_install(keys)` gets the
    ticked items once Install is pressed."""

    def __init__(self, root, items, on_install):
        """items: [(key, name, description, ticked)] in the order of the requirement rows."""
        import install_requirements as IR
        super().__init__(root)
        self.title('Install missing requirements')
        self.transient(root)
        self.on_install = on_install
        self.vars = {}
        ttk.Label(self, text='These will be downloaded and installed:', font=(UI_FONT, 10, 'bold')).pack(
            anchor='w', padx=12, pady=(12, 6))
        bar = ttk.Frame(self)
        bar.pack(side='bottom', fill='x', padx=12, pady=12)
        ttk.Label(self, text=INSTALL_NOTE.format(admin=IR.ADMIN), wraplength=640, foreground='#555').pack(
            side='bottom', anchor='w', padx=12)
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True, padx=12)
        for key, name, description, ticked in items:
            self.vars[key] = tk.BooleanVar(value=ticked)
            ttk.Checkbutton(body, text=name, variable=self.vars[key], command=self.update_button).pack(anchor='w')
            ttk.Label(body, text=description, wraplength=600, foreground='#333').pack(anchor='w', padx=(24, 0),
                                                                                    pady=(0, 8))
        self.btn_install = ttk.Button(bar, text='Install', command=self.install)
        self.btn_install.pack(side='right')
        ttk.Button(bar, text='Cancel', command=self.destroy).pack(side='right', padx=6)
        self.update_button()
        self.update_idletasks()                      # as high as all the items need, within the screen
        height = min(max(560, self.winfo_reqheight()), self.winfo_screenheight() - 80)
        self.geometry(f'680x{height}')

    def chosen(self):
        return [k for k, v in self.vars.items() if v.get()]

    def update_button(self):
        self.btn_install.configure(state='normal' if self.chosen() else 'disabled')

    def install(self):
        keys = self.chosen()
        self.destroy()
        self.on_install(keys)
