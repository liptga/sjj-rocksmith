"""Graphical front end of the whole pipeline (Tkinter; audio playback uses the project's own numpy/sounddevice/
soundfile dependencies, no extra packages).

Flow: accept the personal-use agreement -> Requirements (Wwise, .NET SDK, Git, Smart App Control; optionally a JDK and the
Android SDK, only for building the Android tap app) -> choose the language ->
"Download resources" (songbook PDF, JW Library file, recordings + their metadata) -> the song list appears ->
"START" runs tools/make_all.py (and the tap reports) -> "Open Rocksmith folder". A song's arrangement preview can be
played back (with pause/seek) from the "Playing Arrangement Preview" panel once its row's play icon is clicked. Clicking the
✔ / ✘ in a row's Tap File column opens the tap window of that song (tools/tap_marker.py: the recording is loaded in
a background thread, then Continue / Edit / Start over is asked when it already has taps); it is modal, and the
song list is refreshed when it closes. Before the first tap window on an audio output without a tap calibration the
calibration window opens (tools/tap_calibration.py); the "Calibration" button below the song list lists the
stored calibrations and calibrates the current output. The "Build" button next to "Android Tap app:" (enabled when the
optional JDK and Android SDK are found) builds the Android tap app once per program version (tools/build_apk.py) into
data/V<version>/apk/ and opens that folder; once built it says "Show" and only opens the folder.
"Export zip" / "Import zip" beside it move the tap files to / from the Android app: export puts
every tap file of data/mp3/ into the root of one zip, import writes the tap files of a zip's root there after a
confirmation that says how many existing files get overwritten.
"⚙ Packages" above START opens the modal package editor (sjjgui/packageeditor.py; its coverage texts come from the
generated reports of the selected language); saving a changed layout deletes
only the generated files of the changed packages (packageedit.changed_packages / files_to_delete, all languages of
this version: their projects, covers, vocals and psarc files; the shared variant files are kept), writes
data/packages.json and rebuilds the song list's package columns.

The work itself is done by the command line tools in separate processes; their output goes to the console at the
bottom. Settings (chosen tool locations, language) are kept in data/gui_settings.json.

    python tools/sjj_gui.py
"""
import json
import os
import queue
import re
import shutil  # noqa: F401  (tests patch g.shutil.which; same module object as in sjjgui.requirements)
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import sounddevice as sd  # noqa: F401  (tests patch g.sd.OutputStream; same module object as in sjjgui.player)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sjjrs import config, rsbuild, taphash  # noqa: E402
from sjjrs.winpos import center_on, place_window, save_window  # noqa: E402
import build_apk  # noqa: E402
import install_requirements  # noqa: E402
import tap_calibration  # noqa: E402
import tap_marker  # noqa: E402
from sjjrs import outputdev  # noqa: E402




LANGUAGES = {'H': 'Hungarian', 'E': 'English', 'X': 'German'}
PLATFORMS = {'pc': 'PC', 'mac': 'Mac'}                  # the Rocksmith package platforms (_p.psarc / _m.psarc)
INFO_TIP_MS = 500                                       # the delay of the tooltips (info icon, language marks)
READY_TIP = 'All resources of this language are downloaded.'
NOT_READY_TIP = 'Not (completely) downloaded yet: press "Download resources".'
SHORT_SCALE_INFO = (
    'Tick it if your bass has a short scale (about 30-32 inches). It changes only the bass arrangements; the guitar '
    'parts and the vocals stay the same.\n\n'
    '- Fretting: the bass parts are fretted for a hand that spans four frets everywhere. On a long-scale bass the frets '
    'below the 7th are wider apart, so there the hand spans only three and moves more often.\n'
    '- Fingering shown in Rocksmith: the bass parts that show the fretting fingers use one finger per fret instead of '
    'the 1-2-4 fingering a long-scale bass uses below the 7th fret.\n'
    '- High arpeggios (Bass: arpeggio, high octave): notes up to the 19th fret instead of the 21st; a higher note goes '
    'down an octave.\n\n'
    'Changing it regenerates the songs at the next START.')
ALL_SONGS = list(config.ALL_SONGS)

MAKE_ALL = 'make_all.py'

from sjjgui.settings import CLICK_EVENT, LICENSE, NOWIN, UI_FONT, Settings, license_page  # noqa: E402,F401
from sjjgui.requirements import (  # noqa: E402,F401
    MIN_DOTNET, MIN_WWISE, MIN_GIT, MIN_JDK, MAX_JDK, MIN_ANDROID_BUILD_TOOLS,
    MAX_ANDROID_BUILD_TOOLS, ANDROID_PLATFORM, JDK_GLOB, JDK_ROOTS, vtuple, vtext, find_dotnet,
    find_git, wwise_dirs, find_wwise, java_release_version, find_jdk, find_android_sdk, find_demucs,
    Requirement, WwiseRequirement, requirements)



from sjjgui.jobs import JobRunner, kill_tree  # noqa: E402,F401
from sjjgui.logfile import LogFile  # noqa: E402
from sjjgui.progressbar import ProgressBar  # noqa: E402
from sjjgui.songtable import SongTable  # noqa: E402
from sjjgui.songs import (  # noqa: E402,F401
    resources_ready, package_config, file_name_suffix, package_colours, arrangement_text, VOCAL_DESC,
    package_columns, package_popup_lines, package_popup_text, jwpub_titles, xml_titles, _apply_report, song_rows)
from sjjgui.tapzip import marks_dir, marks_name_re, export_taps, zip_taps, import_plan, import_taps  # noqa: E402,F401


from sjjgui.packageedit import changed_packages, files_to_delete, report_availability  # noqa: E402
from sjjgui.packageeditor import PackageEditorWindow  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjgui.player import fmt_mmss, CheckPlayer  # noqa: E402,F401
from sjjgui.playerpanel import PlayerPanel, PLAY_HINT  # noqa: E402


from sjjgui.dialogs import (  # noqa: E402,F401
    AGREEMENT, AGREEMENT_SIZE, AGREEMENT_MIN, agreement_dialog, URL_RE, info_segments, InfoDialog, PackagePopup, InstallDialog)


# ---------------------------------------------------------------------------------------------- application
class App:
    PLAY_HINT = PLAY_HINT
    TAP_HINT = "Click ✔ / ✘ in the Tap File column to tap or edit a song's note onsets."
    CONSOLE_MIN_LINES = 3          # the console never gets lower than this many lines
    BODY_MIN_H = 200               # the upper pane's minimum when the controls need less
    TREE_MIN_W = 500               # the song list's minimum width (narrower than its columns it scrolls sideways)
    STRETCH_MIN_W = 150            # the Title and Problems columns shrink down to this

    def __init__(self, root):
        self.root = root
        root.title(f'sjj-rocksmith (V{config.version()})')
        self.settings = Settings()
        self.logfile = LogFile(config.ROOT / 'data' / 'logs')      # what the console shows, for problem reports
        place_window(root, self.settings, 'main', 1280, 760)
        self.body_min_now = self.min_size = None                  # kept up to date by keep_controls_visible
        self.cfg = config.load()
        self.reqs = requirements()
        self.jobs = JobRunner(root.after, self.append_console, self.set_busy, self.tool_env, self.show_progress)
        self.busy = False
        self.finished = False
        self.lang = tk.StringVar(value='')
        self.last_lang = ''
        self.ready = False
        self.tap_loading = None                                 # song number whose tap window is being loaded
        self.tap_window = None
        self.calibrating = False                                # the tap calibration is loading or open
        self.guard = tap_calibration.OutputGuard(outputdev.store_path(self.cfg), self.settings)
        self.build_ui()
        root.after(100, self.pump_log)
        root.after(5000, self.auto_refresh)
        root.after(200, self.panel.player_tick)
        root.after(50, self.begin)
        self.keep_controls_visible()

    # ------------------------------------------------------------------ layout
    def build_ui(self):
        self.paned = tk.PanedWindow(self.root, orient='vertical', sashrelief='raised', sashwidth=6, bg='#ccc')
        self.paned.pack(fill='both', expand=True, padx=8, pady=8)

        self.body = body = ttk.Frame(self.paned)
        column = ttk.Frame(body, width=360)
        column.pack(side='left', fill='y', padx=(8, 8))
        column.pack_propagate(False)                            # fixed width; the height comes from the paned window
        left = self.controls = ttk.Frame(column)                # every control: its requested height must stay visible
        left.pack(fill='x')

        self.req_frame = ttk.LabelFrame(left, text='Requirements')
        self.req_frame.pack(fill='x')
        self.req_widgets = {}
        labels = {}
        for req in self.reqs:
            if not req.required and req.group not in labels:
                labels[req.group] = ttk.Label(self.req_frame, foreground='#777', text={
                    'android': 'Android app (optional):', 'demucs': 'Recording\'s bass (optional):'}[req.group])
                labels[req.group].pack(anchor='w', padx=6, pady=(6, 0))
            f = ttk.Frame(self.req_frame)
            f.pack(fill='x', padx=6, pady=3)
            mark = ttk.Label(f, text='...', width=2, font=(UI_FONT, 12, 'bold'))
            mark.pack(side='left')
            name = ttk.Label(f, text=req.name, wraplength=250)
            name.pack(side='left')
            info = ttk.Button(f, text='\u24d8', width=3, command=lambda r=req: InfoDialog(self, r))
            self.req_widgets[req.key] = (mark, name, info)
        self.btn_install = ttk.Button(self.req_frame, text='Install missing...', command=self.install_missing)

        self.lang_frame = ttk.LabelFrame(left, text='Language')
        self.lang_frame.pack(fill='x', pady=8)
        self.lang_buttons = []
        self.lang_marks, self.lang_tips = {}, {}              # per language: the downloaded mark and its tooltip
        for code, label in LANGUAGES.items():
            cell = ttk.Frame(self.lang_frame)
            cell.pack(side='left', padx=(8, 8), pady=2)
            b = ttk.Radiobutton(cell, text=label, value=code, variable=self.lang, command=self.language_chosen,
                                state='disabled')
            b.pack(side='left')
            self.lang_buttons.append(b)
            mark = self.lang_marks[code] = ttk.Label(cell, text='', font=(UI_FONT, 11, 'bold'), padding=(3, 0))
            mark.pack(side='left')
            mark.bind('<Enter>', lambda _e, c=code: self.schedule_info_tip(self.lang_marks[c], self.lang_tips.get(c)))
            mark.bind('<Leave>', lambda _e: self.hide_info_tip())

        style = ttk.Style()
        style.configure('Start.TButton', font=(UI_FONT, 16, 'bold'))
        # Treeview.Heading has no built-in disabled look, so the header checkbox stayed black while
        # busy even though clicks on it are ignored (toggle_all); grey it to match the greyed-out rows.
        style.map('Treeview.Heading', foreground=[('disabled', 'SystemGrayText')])
        download_row = ttk.Frame(left)
        download_row.pack(fill='x', pady=(0, 6))
        download_row.columnconfigure((0, 1), weight=1)          # not halves: the second text is much longer
        self.btn_download = ttk.Button(download_row, text='Download resources', state='disabled', command=self.download)
        self.btn_download.grid(row=0, column=0, sticky='nsew', padx=(0, 3), ipady=4)
        self.btn_check = ttk.Button(download_row, text='Generate Arrangement Preview', state='disabled',
                                    command=self.generate_check_track)
        self.btn_check.grid(row=0, column=1, sticky='nsew', padx=(3, 0), ipady=4)
        packages_row = ttk.Frame(left)
        packages_row.pack(fill='x', pady=(0, 6))
        self.btn_packages = ttk.Button(packages_row, text='⚙ Packages', command=self.open_package_editor)
        self.btn_packages.pack(side='left', ipady=2)
        ttk.Label(packages_row, text='Package for:').pack(side='left', padx=(16, 0))
        chosen = self.settings.get('platforms', ['pc'])
        self.platform_vars = {pf: tk.BooleanVar(value=pf in chosen) for pf in PLATFORMS}
        self.platform_buttons = []
        for pf, label in PLATFORMS.items():
            b = ttk.Checkbutton(packages_row, text=label, variable=self.platform_vars[pf], command=self.platforms_changed)
            b.pack(side='left', padx=(8, 0))
            self.platform_buttons.append(b)
        self.short_scale_var = tk.BooleanVar(value=bool(self.settings.get('bass_short_scale', False)))
        short_row = ttk.Frame(left)
        short_row.pack(fill='x', pady=(0, 6))
        self.btn_short_scale = ttk.Checkbutton(short_row, text='Short-scale bass', variable=self.short_scale_var,
                                               command=self.short_scale_changed)
        self.btn_short_scale.pack(side='left')
        self.short_scale_info = ttk.Label(short_row, text='ⓘ', cursor='hand2', takefocus=True, padding=(6, 0))
        self.short_scale_info.pack(side='left')
        self._info_tip = self._info_tip_job = self._info_popup = None
        self.short_scale_info.bind('<Enter>', lambda _e: self.schedule_info_tip())
        self.short_scale_info.bind('<Leave>', lambda _e: self.hide_info_tip())
        for ev in (CLICK_EVENT, '<Return>', '<space>', '<F1>'):
            self.short_scale_info.bind(ev, lambda _e: self.show_short_scale_info())
        self.platform_buttons.append(self.btn_short_scale)       # greyed while busy like the platform checkboxes
        start_row = ttk.Frame(left)
        start_row.pack(fill='x')
        start_row.columnconfigure((0, 1), weight=1, uniform='half')
        self.btn_start = ttk.Button(start_row, text='START', style='Start.TButton', state='disabled', command=self.start)
        self.btn_start.grid(row=0, column=0, sticky='nsew', padx=(0, 3), ipady=4)
        self.btn_open = ttk.Button(start_row, text='Open Rocksmith folder', state='disabled', command=self.open_folder)
        self.btn_open.grid(row=0, column=1, sticky='nsew', padx=(3, 0))

        self.panel = PlayerPanel(left, self.root.after, self.log, self.settings)

        right =ttk.LabelFrame(body, text='Songs')
        right.pack(side='left', fill='both', expand=True)
        self.packages = package_config(self.cfg)
        self.table = SongTable(right, *self.column_spec(), self.STRETCH_MIN_W, lambda: self.lang.get(),
                               lambda: self.busy, lambda: self.update_action_buttons(),
                               lambda row: self.open_tap_window(row), lambda row: self.play_row(row),
                               lambda n, package: self.show_package_popup(n, package))
        tap_row = ttk.Frame(right)
        tap_row.pack(side='bottom', fill='x', padx=4, pady=(2, 0))
        # the right-hand buttons first: in a narrow window the hint is clipped, not the buttons
        self.btn_import = ttk.Button(tap_row, text='Import zip', command=self.import_tap_zip)
        self.btn_import.pack(side='right')
        self.btn_export = ttk.Button(tap_row, text='Export zip', command=self.export_tap_zip)
        self.btn_export.pack(side='right', padx=(0, 4))
        self.btn_apk = ttk.Button(tap_row, text='Build', state='disabled', command=self.build_android_app)
        self.btn_apk.pack(side='right', padx=(0, 4))
        ttk.Label(tap_row, text='Android Tap app:').pack(side='right', padx=(12, 4))
        self.btn_calib = ttk.Button(tap_row, text='Calibration', command=self.show_calibrations)
        self.btn_calib.pack(side='right', padx=(8, 0))
        ttk.Label(tap_row, text=self.TAP_HINT, foreground='#555').pack(side='left')
        sb = ttk.Scrollbar(right, orient='vertical', command=self.tree.yview)
        xsb = ttk.Scrollbar(right, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=xsb.set)
        xsb.pack(side='bottom', fill='x')
        sb.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.table.bind_events()
        self.hint = ttk.Label(right, text='The song list appears when the resources are downloaded.', foreground='#555')
        self.hint.place(relx=0.5, rely=0.5, anchor='center')
        self.paned.add(body, minsize=200, stretch='always')

        self.console_frame = console_frame = ttk.Frame(self.paned)
        self.progress_bar = ProgressBar(console_frame)          # one line above the console, the window's full width
        self.progress_bar.pack(fill='x', pady=(0, 2))
        self.console = tk.Text(console_frame, height=11, bg='#111', fg='#ddd', insertbackground='#ddd',
                               font=('Consolas', 9), wrap='none', state='disabled')
        self.console.pack(fill='both', expand=True)
        c = self.console
        self.console_min_h = (self.CONSOLE_MIN_LINES * tkfont.Font(font=c['font']).metrics('linespace')
                              + 2 * (int(c['borderwidth']) + int(c['highlightthickness']) + int(c['pady']))
                              + self.progress_bar.winfo_reqheight() + 2)
        self.paned.add(console_frame, minsize=self.console_min_h)
        self.paned.bind('<Configure>', lambda _e: self.root.after_idle(self.fit_panes))

    def keep_controls_visible(self):
        """The upper pane never gets lower than the left-hand controls need (the sash stops there), the console
        keeps CONSOLE_MIN_LINES lines and the song list TREE_MIN_W pixels, and the window's minimum size follows
        them. Polled, because the controls' height changes with their texts (requirement states, the download and
        player hints) and Tk has no event for a changed requested size."""
        body_min = max(self.controls.winfo_reqheight(), self.BODY_MIN_H)
        if body_min != self.body_min_now:
            self.body_min_now = body_min
            self.paned.paneconfigure(self.body, minsize=body_min)
        tree_w = self.tree.winfo_width()
        if tree_w > 1:                                          # mapped: the fixed parts can be measured
            root = self.root
            extra_w = root.winfo_width() - tree_w
            extra_h = root.winfo_height() - self.body.winfo_height() - self.console_frame.winfo_height()
            size = (extra_w + self.TREE_MIN_W, extra_h + body_min + self.console_min_h)
            if extra_w >= 0 and extra_h >= 0 and size != self.min_size:      # a negative margin = the window and the
                # song list were read in different layout states (the resize is not laid out yet): measure again later
                self.min_size = size
                root.minsize(*size)
        self.fit_panes()
        self.root.after(250, self.keep_controls_visible)

    def fit_panes(self, _event=None):
        """A shrinking window takes its height from the console (the last pane) even below its minimum: move the
        sash up to give the console its lines back, as far as the controls above allow."""
        short = self.console_min_h - self.console_frame.winfo_height()
        spare = self.body.winfo_height() - (self.body_min_now or 0)
        if self.console_frame.winfo_height() > 1 and short > 0 and spare > 0:
            x, y = self.paned.sash_coord(0)
            self.paned.sash_place(0, x, y - min(short, spare))

    # ------------------------------------------------------------------ log
    @property
    def proc(self):
        return self.jobs.proc

    @proc.setter
    def proc(self, value):
        self.jobs.proc = value

    @property
    def log_q(self):
        return self.jobs.log_q

    @property
    def ui_q(self):
        return self.jobs.ui_q

    def log(self, text):
        self.jobs.log(text)

    def call_in_ui(self, fn):
        """Thread-safe: queues fn to be run by the Tk thread on the next pump_log (never call Tk from a worker)."""
        self.jobs.call_in_ui(fn)

    def callback_failed(self, exc, value, tb):
        """An unexpected error in the window itself: into the log file too, not only to the console of start.cmd."""
        text = ''.join(traceback.format_exception(exc, value, tb))
        print(text, file=sys.stderr)
        self.logfile.write('ERROR in the window:\n' + text)

    def append_console(self, line):
        self.logfile.write(line)
        self.console.configure(state='normal')
        self.console.insert('end', line.rstrip('\n') + '\n')
        self.console.see('end')
        self.console.configure(state='disabled')

    def pump_log(self):
        self.jobs.pump()

    # ------------------------------------------------------------------ start-up
    def begin(self):
        if not agreement_dialog(self.root, self.settings):      # asked at every start
            self.root.destroy()
            return
        self.log('Agreement accepted. Generated files are for personal use only and must not be shared.')
        self.check_requirements()

    def check_requirements(self):
        self.log('Checking the requirements...')
        for req in self.reqs:
            self._show_requirement(req)
        all_ok = self.required_ok()
        for b in self.lang_buttons:
            b.configure(state='normal' if all_ok else 'disabled')
        if not self.android_ok():
            missing = ', '.join(r.name for r in self.reqs if not r.required and r.group == 'android' and not r.ok)
            self.log(f'The Android app cannot be built: {missing} missing (not needed for the Rocksmith packages).')
        if not all(r.ok for r in self.reqs if r.group == 'demucs'):
            self.log('Demucs not found: the recording\'s bass arrangements are left out (optional, see its info icon).')
        if self.installable():
            self.btn_install.pack(fill='x', padx=6, pady=(4, 6))
        else:
            self.btn_install.pack_forget()
        if all_ok:
            self.log('All requirements are met. Choose a language.')
            self._restore_saved_language()
        else:
            self.lang.set('')
        self.language_chosen()

    def installable(self):
        """The missing requirements install_requirements.py can install: [(key, name, what it does, ticked)], the
        required ones ticked, and Demucs (optional, but the recording's bass arrangements need it)."""
        items = install_requirements.ITEMS
        return [(r.key, items[r.key]['name'], f"{items[r.key]['what']} ({items[r.key]['size']})",
                 r.required or r.key == 'demucs')
                for r in self.reqs if not r.ok and r.key in items]

    def install_missing(self):
        """The Install missing... button: what will be downloaded from where, then the ticked items are installed in
        the console and the requirements are checked again."""
        InstallDialog(self.root, self.installable(), self.run_install)

    def run_install(self, keys):
        self.run_jobs([('Install requirements', [HERE / 'install_requirements.py', *keys], False)],
                           lambda ok: self.check_requirements())

    def _show_requirement(self, req):
        """Check one requirement and update its row (mark, name, the choose-path button) and the console."""
        req.check(self.settings.get('path_' + req.key))
        mark, name, info = self.req_widgets[req.key]
        mark.configure(text='✔' if req.ok else '✘', foreground='#2e7d32' if req.ok else '#c62828')
        name.configure(text=req.status_text())
        if req.ok:
            info.pack_forget()
        else:
            info.pack(side='right')
        self.log('  ' + ('ok     ' if req.ok else 'MISSING ') + req.status_text())

    def _restore_saved_language(self):
        if not self.lang.get() and self.settings.get('lang') in LANGUAGES:
            self.lang.set(self.settings.get('lang'))

    def required_ok(self):
        """Every requirement of the Rocksmith pipeline is met (the Android ones are optional)."""
        return all(r.ok for r in self.reqs if r.required)

    def android_ok(self):
        """The optional Android build tools (JDK, Android SDK) are all there."""
        return all(r.ok for r in self.reqs if not r.required and r.group == 'android')

    def tool_env(self):
        """Environment for the pipeline: the locations found or chosen above."""
        env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
        by = {r.key: r for r in self.reqs}
        if by['wwise'].path:
            env['WWISEROOT'] = by['wwise'].path
        if by['dotnet'].path:
            env['PATH'] = str(Path(by['dotnet'].path).parent) + os.pathsep + env.get('PATH', '')
        if by['git'].path:
            env['PATH'] = str(Path(by['git'].path).parent) + os.pathsep + env.get('PATH', '')
        if by['jdk'].ok:
            env['JAVA_HOME'] = by['jdk'].path
            env['PATH'] = str(Path(by['jdk'].path) / 'bin') + os.pathsep + env.get('PATH', '')
        if by['demucs'].ok:
            env['SJJ_BEAT_PYTHON'] = by['demucs'].path          # read by make_all.beat_python before the config
        if by['android_sdk'].ok:
            env['ANDROID_HOME'] = env['ANDROID_SDK_ROOT'] = by['android_sdk'].path
        return env

    # ------------------------------------------------------------------ state
    def language_chosen(self):
        lang = self.lang.get()
        if lang != self.last_lang:
            self.stop_check_player()
            self.last_lang = lang
        has_lang = bool(lang) and self.required_ok()
        downloaded = {code: code in self.cfg['scores'] and resources_ready(self.cfg, code) for code in LANGUAGES}
        self.mark_languages(downloaded)
        ready = has_lang and downloaded[lang]
        if has_lang:
            self.settings.set('lang', lang)
        self.btn_download.configure(state='normal' if has_lang and not self.busy else 'disabled')
        self.ready = ready
        if ready:
            self.hint.place_forget()
            self.refresh_list()                                   # also updates btn_start/btn_check once rows exist
        else:
            self.hint.place(relx=0.5, rely=0.5, anchor='center')
            self.tree.delete(*self.tree.get_children())
            self.update_header_checkbox()
            self.update_action_buttons()
        self.update_open_button()
        self.update_apk_button()

    def mark_languages(self, downloaded):
        """Tick or cross every language's mark (and its tooltip) by whether its resources are downloaded."""
        for code, mark in self.lang_marks.items():
            ok = downloaded[code]
            mark.configure(text='✔' if ok else '✘', foreground='#2e7d32' if ok else '#c62828')
            self.lang_tips[code] = READY_TIP if ok else NOT_READY_TIP

    def update_apk_button(self):
        """"Build" needs only the optional Android tools, no language or downloaded resources; once this version's APK
        exists the button says "Show" and only opens its folder, which needs no tool."""
        built = build_apk.apk_path(self.cfg).exists()
        usable = (built or self.android_ok()) and not self.busy
        self.btn_apk.configure(text='Show' if built else 'Build', state='normal' if usable else 'disabled')
        for b in (self.btn_export, self.btn_import, self.btn_calib, self.btn_packages,
                  self.btn_install):                                  # need nothing but the folder
            b.configure(state='disabled' if self.busy else 'normal')

    def platforms(self):
        """The ticked package platforms ('pc', 'mac'), in the fixed PLATFORMS order."""
        return [pf for pf in PLATFORMS if self.platform_vars[pf].get()]

    def schedule_info_tip(self, widget=None, text=SHORT_SCALE_INFO):
        """Show a tooltip after INFO_TIP_MS over `widget` (by default the short-scale explanation on its info icon)."""
        self.hide_info_tip()
        if text:
            self._info_tip_job = self.root.after(INFO_TIP_MS, lambda: self.show_info_tip(widget, text))

    def show_info_tip(self, widget=None, text=SHORT_SCALE_INFO):
        self._info_tip_job = None
        icon = widget or self.short_scale_info
        self._info_tip = tip = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        tip.geometry(f'+{icon.winfo_rootx() + icon.winfo_width() + 4}+{icon.winfo_rooty()}')
        tk.Label(tip, text=text, justify='left', wraplength=420, background='#ffffe0', relief='solid',
                 borderwidth=1, padx=6, pady=4).pack()

    def hide_info_tip(self):
        if self._info_tip_job is not None:
            self.root.after_cancel(self._info_tip_job)
            self._info_tip_job = None
        if self._info_tip is not None:
            if self._info_tip.winfo_exists():
                self._info_tip.destroy()
            self._info_tip = None

    def show_short_scale_info(self):
        """The short-scale explanation in a small window with a Close button (a click, Enter, Space or F1 on the icon)."""
        self.hide_info_tip()
        self.close_info_popup()
        self._info_popup = top = tk.Toplevel(self.root)
        top.title('Short-scale bass')
        top.transient(self.root)
        ttk.Label(top, text=SHORT_SCALE_INFO, wraplength=460, justify='left', padding=12).pack()
        ttk.Button(top, text='Close', command=self.close_info_popup).pack(pady=(0, 10))
        top.bind('<Escape>', lambda _e: self.close_info_popup())
        center_on(top, self.root)

    def close_info_popup(self):
        if self._info_popup is not None:
            if self._info_popup.winfo_exists():
                self._info_popup.destroy()
            self._info_popup = None

    def short_scale_changed(self):
        self.settings.set('bass_short_scale', bool(self.short_scale_var.get()))

    def platforms_changed(self):
        self.settings.set('platforms', self.platforms())
        self.update_action_buttons()

    def update_action_buttons(self):
        """START and Generate Arrangement Preview both need every resource downloaded and >= 1 song selected; START also
        needs >= 1 package platform ticked (the arrangement preview builds no package)."""
        enabled = self.ready and not self.busy and bool(self.selected())
        self.btn_start.configure(state='normal' if enabled and self.platforms() else 'disabled')
        self.btn_check.configure(state='normal' if enabled else 'disabled')

    def update_open_button(self):
        folder = self.dlc_folder()
        has = bool(self.lang.get()) and folder.is_dir() and any(folder.glob('*.psarc'))
        self.btn_open.configure(state='normal' if has and not self.busy else 'disabled')

    def dlc_folder(self):
        return config.gen_dir(self.cfg) / self.cfg['rocksmith'].get('dlc_dir', 'dlc') / (self.lang.get() or 'H')

    COLUMNS_BEFORE = (('sel', '✓', 28), ('taps', 'Tap File', 60), ('play', 'Play', 50), ('n', '#', 40))
    COLUMNS_AFTER = (('title', 'Title', 230), ('arr', 'Arrangements', 140), ('status', 'Status', 70),
                     ('why', 'Problems', 260), ('debug', 'Debug', 60))
    PACKAGE_COLUMN_W = 46

    def column_spec(self):
        """(names, header texts, widths) of the song list's columns: one square column per configured package
        (named by its id, headed by its name) between the song number and the title."""
        pkg = tuple((pid, name, self.PACKAGE_COLUMN_W) for pid, name, _sq in package_columns(self.packages))
        return tuple(zip(*(self.COLUMNS_BEFORE + pkg + self.COLUMNS_AFTER)))

    @property
    def cols(self):
        return self.table.cols

    def reload_packages(self):
        """Read the package configuration again and, when its packages changed, rebuild the package columns (the
        package editor calls this after saving; refresh_list on every refresh, so a hand-edited file shows too).
        True when the columns were rebuilt."""
        old = package_columns(self.packages)
        self.packages = package_config(self.cfg)
        if package_columns(self.packages) == old:
            return False
        self.table.set_columns(*self.column_spec())
        return True

    def open_package_editor(self):
        """The modal package editor (not while a job, the tap window or a calibration runs); a confirmed changed
        layout is saved by save_packages."""
        if self.busy or self.tap_window is not None or self.calibrating:
            return
        self.reload_packages()                                  # the file may have been edited by hand meanwhile
        availability, missing = self.package_coverage_input()
        win = PackageEditorWindow(self.root, self.packages, self.settings, self.save_packages,
                                  availability=availability, missing=missing, active_file=PK.user_path(self.cfg))
        win.wait_window()

    def package_coverage_input(self):
        """The package editor's coverage input for the selected language: ({song number: set(variant keys)} from the
        generated reports, the listed song numbers without a report); (None, []) without a language."""
        lang = self.lang.get()
        if not lang:
            return None, []
        availability = report_availability(config.gen_dir(self.cfg), lang)
        return availability, sorted({r['n'] for r in getattr(self, 'rows', ())} - set(availability))

    def save_packages(self, cfg):
        """The package editor's confirmed save of the configuration `cfg` (the editor's result: new packages have
        their id, folder and DLC-key suffix): delete exactly the generated files of the packages that changed against
        the loaded configuration (packageedit.files_to_delete: projects, covers, vocals and psarc files in every
        language of this version; the variant files the packages share are kept, the next START regenerates what is
        missing), write the user's package file and refresh the song table. A file that cannot be deleted (in use) is
        reported, the save goes on."""
        gen = config.gen_dir(self.cfg)
        changed = changed_packages(self.packages, cfg)
        files = files_to_delete(self.packages, changed, gen, gen / self.cfg['rocksmith'].get('dlc_dir', 'dlc'))
        failed = []
        for f in files:
            try:
                f.unlink()
            except OSError:
                failed.append(f)
        if changed:
            self.log(f'Changed packages: {", ".join(pid for pid, _ in changed)}; '
                     f'deleted {len(files) - len(failed)} generated file(s).')
        path = PK.user_path(self.cfg)
        PK.save(cfg, path)
        self.log(f'Package configuration saved to {path}.')
        if failed:
            messagebox.showwarning('Packages', f'{len(failed)} generated file(s) could not be deleted (in use?), '
                                   f'e.g.\n{failed[0]}\n\nDelete them by hand.', parent=self.root)
        if self.ready:
            self.refresh_list()
        else:
            self.reload_packages()
        self.update_open_button()

    def refresh_list(self):
        lang = self.lang.get()
        if not lang:
            return
        if self.tap_window is not None or self.calibrating:
            # reading 164 songs and rebuilding the tree takes ~100 ms of the Tk loop, which would stop the scrolling
            # picture of the tap window; the list is refreshed when that window closes
            return
        self.reload_packages()
        self.rows = song_rows(self.cfg, lang, self.packages)
        sel = self.selected_by_lang.setdefault(lang, {r['n'] for r in self.rows})
        top = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(self.rows):
            tags = (r['status'], 'odd') if idx % 2 else (r['status'],)
            self.tree.insert('', 'end', iid=str(r['n']), tags=tags, values=(
                self.sel_char(r['n'] in sel), ('\u2714' if r['taps'] else '\u2718'),   # heavy check / ballot X
                ('\u25b6' if r['play'] else ''), r['n'],
                *(square if pid in r['pkg'] else '' for pid, _name, square in package_columns(self.packages)),
                r['title'], r['arr'],
                r['status'], r['why'], ('open' if r['debug'] else '')))
        self.tree.yview_moveto(top)
        self.update_header_checkbox()
        self.update_action_buttons()

    def show_package_popup(self, n, package):
        row = next((r for r in self.rows if r['n'] == n), None)
        if row is None:
            return
        PackagePopup(self, n, row['title'], package, row['parts'], row.get('dropped'))

    # ------------------------------------------------------------------ song selection
    @staticmethod
    def sel_char(on):
        return SongTable.sel_char(on)

    @property
    def tree(self):
        return self.table.tree

    @property
    def rows(self):
        return self.table.rows

    @rows.setter
    def rows(self, value):
        self.table.rows = value

    @property
    def selected_by_lang(self):
        return self.table.selected_by_lang

    def selected(self):
        return self.table.selected()

    def update_header_checkbox(self):
        return self.table.update_header_checkbox()

    def toggle_all(self):
        return self.table.toggle_all()

    def toggle_selected(self, n):
        return self.table.toggle_selected(n)

    def select_all(self):
        return self.table.select_all()

    def deselect_all(self):
        return self.table.deselect_all()

    def on_tree_click(self, ev):
        return self.table.on_tree_click(ev)

    def on_tree_motion(self, ev):
        return self.table.on_tree_motion(ev)

    def auto_refresh(self):
        # not while the tap window is open: the 164 file checks of resources_ready take 5-12 ms of the Tk loop,
        # enough to make the scrolling spectrogram miss a screen refresh every 5 s
        if self.tap_window is None and not self.calibrating and self.busy and self.lang.get() \
                and resources_ready(self.cfg, self.lang.get()):
            self.refresh_list()
        self.root.after(5000, self.auto_refresh)

    # ------------------------------------------------------------------ tap window
    def open_tap_window(self, row):
        """Loads song row['n'] for tapping in a background thread (the GUI is busy meanwhile, so no job can start),
        then asks how to start and opens the tap window."""
        n = row['n']
        if self.tap_loading is not None or self.tap_window is not None or self.calibrating:
            return
        if self.busy:
            self.log('A job is running; tap after it finished.')
            return
        self.stop_check_player()
        if not self.guard.check():                             # nothing plays now: the output can be re-read
            self.log(f'The audio output "{self.guard.key}" has no tap calibration yet: calibrate it first.')
            self.calibrate(then=lambda: self.open_tap_window(row))
            return
        self.log(f'Loading song {n} for tapping ...')
        self.tap_loading = n
        self.set_busy(True)
        cfg, lang = self.cfg, self.lang.get()

        def work():
            try:
                loaded, error = tap_marker.load_song(cfg, lang, n), None
            except Exception as e:                             # missing mp3, decoding failure, broken jwpub
                loaded, error = None, e
            self.call_in_ui(lambda: self.tap_song_loaded(row, loaded, error))

        threading.Thread(target=work, daemon=True).start()

    def tap_song_loaded(self, row, loaded, error):
        n = row['n']
        self.tap_loading = None
        self.set_busy(False)
        if error is not None:
            self.log(f'Song {n} cannot be opened for tapping: {error}')
            messagebox.showerror(f'Song {n}', f'The song cannot be opened for tapping:\n{error}')
            return
        start = tap_marker.choose_start(self.root, n, loaded.taps)
        if start is None:
            self.log(f'Song {n}: not opened.')
            return
        _, pos, clear = start
        self.tap_window = tap_marker.TapWindow(self.root, self.settings, loaded, row['title'], pos, clear,
                                               self.tap_window_closed, guard=self.guard)

    def tap_window_closed(self, saved):
        win, self.tap_window = self.tap_window, None
        self.refresh_list()
        if saved:
            self.log(f'Song {win.n}: tap file saved ({len(win.taps.times)} taps).')
        else:
            self.log(f'Song {win.n}: closed without saving.')

    # ------------------------------------------------------------------ tap calibration
    def calibrate(self, then=None):
        """Calibrates the current audio output (the GUI is busy meanwhile); `then()` runs after a saved one."""
        if self.calibrating or self.tap_window is not None:
            return
        self.stop_check_player()
        self.calibrating = True
        self.set_busy(True)
        self.log('Loading the tap calibration ...')

        def done(saved, win):
            self.calibrating = False
            self.set_busy(False)
            if saved:
                r = win.result
                self.log(f'Tap calibration saved for "{win.output_key}": {r["offset_ms"]:+.1f} ms '
                         f'(SE {r["se_ms"]:.1f} ms).')
                if then is not None:
                    then()
            elif isinstance(win, Exception):
                self.log(f'The tap calibration cannot be loaded: {win}')
            else:
                self.log('Tap calibration cancelled.')

        self.guard.calibrate(self.root, done)

    def show_calibrations(self):
        if self.busy or self.tap_window is not None or self.calibrating:
            return
        self.stop_check_player()                               # re-reading the output closes the streams
        self.guard.check()
        tap_calibration.CalibrationsDialog(self.root, self.guard.store, self.guard.key, self.calibrate)

    # ------------------------------------------------------------------ arrangement-preview player
    @property
    def check_player(self):
        return self.panel.check_player

    @property
    def player_paused(self):
        return self.panel.player_paused

    @player_paused.setter
    def player_paused(self, value):
        self.panel.player_paused = value

    @property
    def player_seen_active(self):
        return self.panel.player_seen_active

    @player_seen_active.setter
    def player_seen_active(self, value):
        self.panel.player_seen_active = value

    @property
    def scrubbing(self):
        return self.panel.scrubbing

    @scrubbing.setter
    def scrubbing(self, value):
        self.panel.scrubbing = value

    @property
    def play_frame(self):
        return self.panel.play_frame

    @property
    def play_info(self):
        return self.panel.play_info

    @property
    def play_time(self):
        return self.panel.play_time

    @property
    def play_scale(self):
        return self.panel.play_scale

    @property
    def play_pause_btn(self):
        return self.panel.play_pause_btn

    @property
    def play_stop_btn(self):
        return self.panel.play_stop_btn

    def play_row(self, row):
        return self.panel.play_row(row)

    def toggle_pause(self):
        return self.panel.toggle_pause()

    def stop_check_player(self):
        return self.panel.stop_check_player()

    def on_scale(self, value):
        return self.panel.on_scale(value)

    def on_scale_release(self, _event):
        return self.panel.on_scale_release(_event)

    def player_tick(self):
        return self.panel.player_tick()

    # ------------------------------------------------------------------ jobs
    def set_busy(self, busy):
        self.busy = busy
        self.tree.state(['disabled'] if busy else ['!disabled'])        # greys the checkboxes, matching the buttons
        for b in self.lang_buttons + self.platform_buttons:
            b.configure(state='disabled' if busy else 'normal')
        if busy:
            for b in (self.btn_download, self.btn_start, self.btn_check, self.btn_open, self.btn_apk, self.btn_export,
                      self.btn_import, self.btn_calib, self.btn_packages, self.btn_install):
                b.configure(state='disabled')
        else:
            self.language_chosen()

    def run_jobs(self, jobs, done):
        """jobs: list of (title, argv, fatal[, weight]). Runs them one after the other in a thread, output to the
        console; the progress bar above it follows (the weight is a job's share of the whole bar, default 1)."""
        self.progress_bar.start()

        def finished(ok):
            self.progress_bar.finish()
            if not ok and self.logfile.path:
                self.log(f'The log of this session: {self.logfile.path} - attach it when you report the problem.')
            done(ok)
        self.jobs.run_jobs(jobs, finished)

    def show_progress(self, fraction, text):
        self.progress_bar.show(fraction, text)

    def download(self):
        lang = self.lang.get()
        make_all = HERE / MAKE_ALL
        self.run_jobs([
            (f'Songbook PDF and JW Library file ({LANGUAGES[lang]})',
             [make_all, '--lang', lang, '--from-step', 'pdf', '--to-step', 'jwpub'], True, 1),
            ('Recordings, their metadata (markers, hashes) and the song texts of the EPUB',
             [make_all, '--lang', lang, '--from-step', 'mp3', '--to-step', 'text'], True, 4),
        ], lambda ok: (self.log('Resources are ready. The song list is on the right.' if ok else
                               'Download again later: finished files are kept.'), self.language_chosen()))

    def start(self):
        lang = self.lang.get()
        nums = sorted(self.selected())
        if not nums:
            messagebox.showinfo('Nothing selected', 'Select at least one song (checkbox column) before starting.')
            return
        if not self.platforms():
            messagebox.showinfo('No platform', 'Tick PC and/or Mac at "Package for" before starting.')
            return
        self.finished = False
        short = ['--bass-short-scale'] if self.short_scale_var.get() else []
        self.run_jobs([
            ('Pipeline: scores, alignment from the taps, checks, Rocksmith packages',
             [HERE / MAKE_ALL, f'--lang={lang}', f'--platforms={",".join(self.platforms())}', *short,
              *map(str, nums)], True),
        ], self.pipeline_done)

    def pipeline_done(self, ok):
        self.finished = ok
        self.refresh_list()
        self.update_open_button()
        if ok:
            self.log(f'Done. The Rocksmith packages are in {self.dlc_folder()} - copy them into the "dlc" folder of Rocksmith.')
            self.btn_open.configure(state='normal')

    def generate_check_track(self):
        """Only re-aligns the selected songs to their tap files and rebuilds the arrangement-preview audio, skipping the
        (slow) DLC-Builder checks and packaging - for listening again right after fixing a tap file."""
        lang = self.lang.get()
        nums = sorted(self.selected())
        if not nums:
            messagebox.showinfo('Nothing selected', 'Select at least one song (checkbox column) before starting.')
            return
        self.run_jobs([
            ('Arrangement preview: alignment from the taps', [HERE / MAKE_ALL, f'--lang={lang}', '--to-step', 'align',
                                                       *map(str, nums)], True),
        ], self.check_track_done)

    def check_track_done(self, ok):
        self.refresh_list()
        if ok:
            self.log('Arrangement previews are ready. Press the play icon in the song list to listen.')

    def build_android_app(self):
        """Builds the APK of the current program version once (tools/build_apk.py), then shows its folder; when it
        is already built only the folder is opened."""
        apk = build_apk.apk_path(self.cfg)
        if apk.exists():
            self.log(f'The Android app of this version is already built: {apk}')
            show_folder(apk.parent)
            return
        self.run_jobs([('Android app (APK)', [HERE / 'build_apk.py'], True)], self.android_app_done)

    def android_app_done(self, ok):
        apk = build_apk.apk_path(self.cfg)
        if ok and apk.exists():
            self.log(f'The Android app is ready: {apk} - copy it to the phone and open it there to install it.')
            show_folder(apk.parent)
            self.update_apk_button()
        else:
            self.log('The APK could not be built, see the messages above.')

    def export_tap_zip(self):
        """All tap files into one zip, e.g. to import them into the Android app."""
        downloads = Path.home() / 'Downloads'
        path = filedialog.asksaveasfilename(
            parent=self.root, title='Export the tap files', defaultextension='.zip',
            filetypes=[('Zip', '*.zip')], initialdir=downloads if downloads.is_dir() else Path.home(),
            initialfile=f'sjj_tap_files_{time.strftime("%Y%m%d_%H%M")}.zip')
        if not path:
            return
        try:
            n = export_taps(self.cfg, path)
        except OSError as e:
            messagebox.showerror('Export', f'The zip cannot be written:\n{e}', parent=self.root)
            return
        if n:
            self.log(f'{n} tap files exported to {path}')
        else:
            messagebox.showinfo('Export', f'There are no tap files in {marks_dir(self.cfg)} yet.', parent=self.root)

    def import_tap_zip(self):
        """The tap files in the root of a zip (e.g. the Android app's export) into the tap folder, after a
        confirmation that says how many existing files get overwritten."""
        path = filedialog.askopenfilename(parent=self.root, title='Import tap files',
                                          filetypes=[('Zip', '*.zip'), ('All', '*.*')])
        if not path:
            return
        try:
            taps = zip_taps(self.cfg, path)
        except (OSError, zipfile.BadZipFile) as e:
            messagebox.showerror('Import', f'The zip cannot be read:\n{e}', parent=self.root)
            return
        if not taps:
            messagebox.showinfo('Import', 'The root of the zip holds no tap files (sjjm_'
                                f'{self.cfg["recordings"]["language"]}_NNN_marks.txt).', parent=self.root)
            return
        existing, differ = import_plan(self.cfg, taps)
        text = (f'The zip holds {len(taps)} tap files.\n{len(existing)} existing tap files will be overwritten '
                f'({len(differ)} of them with different content).\n\nAre you sure?')
        if not messagebox.askyesno('Import', text, parent=self.root):
            return
        try:
            import_taps(self.cfg, taps)
        except OSError as e:
            messagebox.showerror('Import', f'The tap files cannot be written:\n{e}', parent=self.root)
            return
        self.log(f'{len(taps)} tap files imported from {path} ({len(existing)} overwritten, '
                 f'{len(differ)} of them changed).')
        self.refresh_list()

    def open_folder(self):
        folder = self.dlc_folder()
        if folder.is_dir():
            show_folder(folder)

    def on_close(self):
        if self.guard.window is not None and not self.guard.window.back():   # may be open over the tap window
            return
        if self.tap_window is not None and not self.tap_window.back():   # Back asks about unsaved taps
            return
        self.check_player.close()
        proc = self.proc   # the worker thread sets self.proc to None when the job ends
        if proc:
            if not messagebox.askyesno('Quit', 'A job is still running. Stop it and quit?'):
                return
            kill_tree(proc)
        save_window(self.root, self.settings, 'main')
        self.root.destroy()


def show_folder(folder):
    """Opens the folder in Explorer (the file manager elsewhere)."""
    os.startfile(folder) if hasattr(os, 'startfile') else webbrowser.open(Path(folder).as_uri())


def main():
    root = tk.Tk()
    app = App(root)
    root.protocol('WM_DELETE_WINDOW', app.on_close)
    root.report_callback_exception = app.callback_failed
    root.mainloop()
    app.logfile.close()


if __name__ == '__main__':
    main()
