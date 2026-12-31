---
name: gui-window
description: Details of the Tkinter desktop window (start.cmd, tools/sjj_gui.py, tests/test_sjj_gui.py). Covers the screen flow (agreement -> requirements -> language -> download -> song list -> START -> open DLC folder), window geometry persistence (place_window/save_window, the maximized-state bug fix), the busy-state checkbox/treeview fix, and the START button's song-selection bug fix. Also the optional Android requirements (JDK, SDK), the Build Android app button, the tap window opened from the Tap File column, the configurable package columns and the package editor. Load when changing or debugging the GUI window, its flow, window placement/sizing, or the song-list/checkbox behavior.
---

# Window (`start.cmd`, `tools/sjj_gui.py`)

`start.cmd` checks Python 3.11+, installs `requirements.txt`, opens the Tkinter window (`--cli` runs
`make_all.py`). Flow: personal-use agreement (shown at every start; its "Read the full license" link writes
LICENSE.md into `data/LICENSE.html` with `license_page()` and opens it in the browser, since a .md file would not
open there) -> Requirements (no DLC Builder row: the pipeline builds its libraries from source;
Wwise 2021.1.0.7575, .NET SDK 10.0.402 = the versions we use, and Git 2.x, which make_all.py's setup step needs
to clone Rocksmith2014.NET - `tool_env()` puts the found git.exe's folder on PATH; and the Smart App Control row, a Windows
setting read from the registry (`SmartAppControl`: met unless it is on, no location chooser); info dialog with install help and a location
chooser, stored in the settings) -> language -> Download resources (`make_all.py --from-step pdf --to-step
jwpub`, then `mp3`; the job runs on through the `text` step, and the resources check also needs the song text files) -> song list from `data/V<version>/rs/<lang>/NNN/NNN_report.json`, the DLC folder and
the manifest (play = `NNN_check_lead.mp3` via ffmpeg -> wav -> winsound; debug = always the song's own
`data/V<version>/tap_check/<lang>/NNN/index.html`, no fallback to a shared index) -> START (`make_all.py`, whose
align step also writes those debug pages) -> open `data/V<version>/dlc/<lang>`. The main window's
title bar shows the program version. Jobs run as subprocesses; their output is the console.

Optional requirements: `Requirement(required=False, maximum=...)` rows under "Android app (optional):" - a
Java 17-21 JDK (`find_jdk`, `JDK_ROOTS`) and the Android SDK with platform 36 / build-tools 36 (`find_android_sdk`; Install missing... installs it with Google's
command line tools, no Android Studio, `install_requirements.install_android_sdk`).
`App.required_ok()` (only the required rows) enables the language buttons, `App.android_ok()` the **Build** button next
to "Android Tap app:" below the song list (`update_apk_button`: it says **Show**, needing no tools, once the APK exists); `tool_env()` passes `JAVA_HOME` / `ANDROID_HOME` to the jobs. The button
runs `tools/build_apk.py` (once per version, into `data/V<version>/apk/`) and opens that folder (`show_folder`).

Tap window: a click on the ✔ / ✘ of the **Tap File** column (`on_tree_click` -> `open_tap_window`) sets the GUI
busy, loads the song in a thread (`tap_marker.load_song`), asks `tap_marker.choose_start` (Continue / Edit / Start
over / Cancel when the song has taps) and opens the modal `tap_marker.TapWindow`; `tap_window_closed(saved)`
refreshes the list. A click while busy or with a tap window open/loading is ignored; closing the main window first
closes the tap window (`TapWindow.back()` returns False when the user cancels the discard question, and then the
main window stays open too). Tap calibration (`tools/tap_calibration.py`):
`App.guard` (`OutputGuard`) is checked in `open_tap_window` - an output without a stored calibration opens the
`CalibrationWindow` first (`App.calibrate(then=...)`, GUI busy and `calibrating` set meanwhile) and the tap window
follows a saved one; `TapWindow` gets the guard and checks it before every Play. The **Calibration** button next to
the Tap File hint opens `CalibrationsDialog`; closing the main window cancels an open calibration first (it may be open
over the tap window). Tests use a fake `key_fn` and a temporary store - never the real `data/tap_calibration.json`.
Next to the Tap File hint, "Android Tap app: Export zip / Import zip" move the tap
files to / from the phone in its zip format (the files in the zip's root; `export_taps`, `zip_taps`, `import_plan`
- which existing files get overwritten and which of them change, shown in the confirmation - and `import_taps`);
disabled while a job runs. The window is described in `docs/wireframe-tapping.md`, the editing model in the
`tap-marking-checks` skill.

The per-song checkbox column blocked toggling while a job ran (`on_tree_click`'s own `self.busy` check) but
did not look disabled, since a plain `ttk.Treeview` only greys out when its own ttk state is set;
`set_busy` now also does `self.tree.state(['disabled'] / ['!disabled'])`, matching the other controls. The
main window and the personal-use agreement dialog each remember their own last position and size
(`place_window`/`save_window`, keyed by name in `gui_settings.json`); the first time either is shown (no
saved geometry yet) it is centered on the screen instead. Saving the main window's `geometry()` while it
was maximized recorded a bogus, offset size/position (Tk/Windows reports one for a zoomed window), so
reopening showed it shifted instead of maximized; `save_window` now records the maximized ("zoomed")
`state()` separately and skips the geometry save in that case, and `place_window` re-applies
`state('zoomed')` after restoring the last normal geometry. Minimum sizes (`keep_controls_visible`, polled
every 250 ms because Tk has no event for a changed *requested* size, and the controls' height changes with
their texts): the left-hand controls sit in an inner frame (`self.controls`) whose `winfo_reqheight()` is the
upper pane's `minsize` (so the sash stops there), the console pane's `minsize` is `CONSOLE_MIN_LINES` text
lines, and `root.minsize` is those plus the measured fixed parts, with the song list at least `TREE_MIN_W`
wide (the Title/Problems columns shrink to `STRETCH_MIN_W`, below that the list scrolls sideways). A shrinking
`tk.PanedWindow` takes the height from its last pane even below that pane's `minsize`, so `fit_panes` (on the
paned window's `<Configure>`) moves the sash back up. The START button's second job
(`tap_check.py --with-marks`) ran over every tapped song regardless of the checkbox selection, since
`--with-marks` built its own song list from every `_marks.txt` file and ignored the `songs` positional
entirely; it now intersects that list with any song numbers also given, and the GUI passes the selection to
it too. `tests/test_sjj_gui.py`.

## Package platforms
A "Package for" frame (PC / Mac checkbuttons, `PLATFORMS`, saved as `platforms` in `data/gui_settings.json`, default PC)
sits above Generate Arrangement Preview. START needs >= 1 ticked (`update_action_buttons`, a guard in `start()`) and passes
`--platforms=pc,mac` to `make_all.py`; the arrangement preview builds no package, so it ignores them.

A **Short-scale bass** checkbutton (`App.short_scale_var` / `btn_short_scale`, setting `bass_short_scale`, off by default)
sits under the platform frame, is greyed while busy like the platforms (it is in `platform_buttons`) and START passes
`--bass-short-scale` when it is on; a test fake of `App` that calls `start` needs `short_scale_var`. The wireframe
callout is 9a.

## Package columns and the package editor
The song table has one column per configured colour package (`sjjgui.songs`: `package_config(cfg)` reads the user's
`data/packages.json` anew on every call and falls back to the built-in default when it is broken; `package_columns`,
`package_colours` (which packages a song has, from the `.psarc` title suffixes; the longest folded suffix wins),
`song_rows`, `package_popup_lines/text` for the click popup `PackagePopup`). `App.packages` is the effective
configuration; `App.reload_packages()` (also called by `refresh_list`) rebuilds the columns through
`SongTable.set_columns` only when the package list changed, and `App.cols` is a property of the table. Package
column names are the package ids, so an id must never equal a fixed column name (sel, taps, play, n, title, arr,
status, why, debug). The default set has 16 packages, so the song table has 16 package columns (46 px each, 1674 px
in all, fits 1920 px); long names such as Lavender are cut in the header.

The **⚙ Packages** button (`App.btn_packages`, right above START; disabled with the other buttons by `set_busy` /
`update_apk_button`) calls `App.open_package_editor()`: a no-op while busy, tapping or calibrating; it reloads the
file and opens the modal `sjjgui.packageeditor.PackageEditorWindow(master, cfg, settings, on_save, availability=,
missing=)` (geometry key `geometry_packages`; `App.package_coverage_input()` gives the variants of every song report of
the chosen language and the songs without one, for the per-slot coverage), whose Tk-free model is
`sjjgui.packageedit.PackageEditor` (index-based slot entries, `rows()` -> `Row` tuples, reach/reserve, `unfinished()`
for a new package without a unique name / colour, validation `errors()`, `changed()`; refused edits raise
`EditError`). The window has a name entry, a colour rectangle (`pick_colour` -> `colorchooser.askcolor`, too-close
colours refused), a read-only "Over 5 arrangements, drop the bonus of" drop-down (`drop_combo`, Package box row 5, the
folder / file-key label moved to row 6; model `drop_bonus` / `set_drop_bonus`, compared by its effective value; the
dropped bonus makes its slot's coverage read "only 1 arrangement"), tone info popups, a tone on every row (`default_tone` tag = grey row), and asks `ask_discard` on
Cancel while a package is unfinished. The window writes nothing itself: Save validates, closes when unchanged, writes
without a question when only names / the order changed (`packageedit.changed_packages` empty), else asks `ask_save`
(`save_message` lists the changed packages and why) and calls `App.save_packages(cfg)`, which unlinks only
`packageedit.files_to_delete` of the changed packages (their projects, covers, vocals and psarc files, every
language; failures = a warning, the save still goes on), `packages.save`s the user file and refreshes the list (or
`reload_packages`). The song table shows a package's name in the header and `songs.nearest_square(rgb)` in the cells.
**Load...** / **Save as...** (bottom left) call the model's `load_file` / `export_file` (own layouts in any file of
schema version 2; Save as refuses the active file passed in as `active_file`; folder remembered in `packages_dir`).
Message boxes are `packageeditor.messagebox.*` (monkeypatched in tests). The editor offers no vocals slot: every
package always has the vocals (user decision 2026-11-26).

## Arrangement-preview playback
The arrangement previews carry no recording: `sjjgui.player.CheckPlayer.load(part, recording=None)` mixes
`NNN_check_recording.mp3` in its callback (`RECORDING_GAIN` 0.7, `PART_GAIN` 1.0, `MAX_GAIN` 1.0); `PlayerPanel` keeps
the two volumes as percent under `recording_volume` / `part_volume` in `data/gui_settings.json`. The tap debug page
(`tap_check.PLAYER_JS`) does the same with two synced `audio` elements.

## Left column layout
Language radios in one row, each with a ✔ / ✘ downloaded mark and tooltip (`lang_marks`, `lang_tips`, computed for all three
languages in `language_chosen`; the tooltip is `schedule_info_tip(widget, text)`); then rows: Download resources |
Generate Arrangement Preview; ⚙ Packages + "Package for" PC / Mac; Short-scale bass; START | Open Rocksmith folder; the player.

Since decision 24: the default is 17 packages (no Black / Sky); a row carries
the report's `dropped`, and `songs.package_popup_lines` / `PackagePopup` take it, so the popup shows the kept stand-in;
the editor's availability comes from `packageedit.report_availability` (`PK.Available`).

## Log file
`App.append_console` also writes to `data/logs/sjj_<date>_<time>.log` (`sjjgui/logfile.py`: made with the first line, newest 20 kept,
home folder as `~`, write errors ignored); `App.callback_failed` adds the tracebacks of Tk callbacks.

## Progress bar
`sjjgui/progressbar.py` (`ProgressBar`, a canvas) is packed above the console inside `console_frame`; its height is part of
`console_min_h`. `App.run_jobs` starts and finishes its clock. The tools print `##PROGRESS <fraction> <text>`
(`sjjrs/progress.py`), `JobRunner._run_one` takes these lines out of the console text. A job is `(title, argv, fatal[, weight])`;
the weight is its share of the bar. Left text, percent, elapsed time, estimate (`remaining`: linear, from 2 % and 5 s on).
