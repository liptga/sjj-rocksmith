# Main window - wireframe and interactions

**English** | [Magyar](wireframe-main.hu.md) | [Deutsch](wireframe-main.de.md)

The wireframe is `docs/wireframe-main.html` (open it in a browser; hover or click a red marker for its callout, the
two buttons above the window switch it between "Resources downloaded" and "Before the download"). This file describes
what every part does. The code is `App` in `tools/sjj_gui.py`, with the song list in `tools/sjjgui/songtable.py`, the
arrangement-preview panel in `tools/sjjgui/playerpanel.py`, the requirement checks in `tools/sjjgui/requirements.py`, the
row contents in `tools/sjjgui/songs.py` and the dialogs in `tools/sjjgui/dialogs.py`.

## Screen flow

1. **Agreement -> Requirements -> Language -> Download resources -> Song list -> START -> Open Rocksmith folder.**
   At every start the personal-use agreement comes first ([wireframe-agreement.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.html));
   declining it ends the program. Then the requirements are checked; when every required one is met, the language
   buttons are enabled (the last chosen language is restored). A language whose resources are not downloaded yet
   enables only "Download resources"; once they are there the song list appears, START builds the selected songs and
   "Open Rocksmith folder" shows the built packages, to be copied into the game's `dlc` folder.

## Callouts of the window

2. **Title and window size** - "sjj-rocksmith (V&lt;version&gt;)". The window is 1280 x 760 the first time; its position,
   size and maximized state are saved on close and restored at the next start (`place_window` / `save_window`, key
   `main`). Its minimum size follows the controls: the upper part is never lower than the left-hand column needs, the
   song list never narrower than 500 px, the console never lower than three lines.
3. **Requirements** - one row per requirement: Audiokinetic Wwise, .NET SDK, Git (DLC Builder itself is not needed). A green
   ✔ and the name with the version found, or a red ✘ and what is wrong ("not found", "too old", "too new", "version
   unknown", each with the version needed). The last required row, **Smart App Control**, is a Windows setting, not a
   program: met when it is off, in evaluation mode or not on this Windows, red when it is on (it would block the
   package builder; its info says why and how to turn it off). Every result is also written to the console. While a row that
   `tools/install_requirements.py` can install is red, an **Install missing...** button sits at the bottom of the box: it
   lists every such item with what it downloads, from where and how big (the required ones and Demucs ticked, the other
   optional ones not) and installs the ticked ones in the console; then the rows are checked again. Wwise itself (the user's own
   Audiokinetic account) is never installed by it; the Android SDK (without Android Studio) only when ticked, which
   accepts its licence.
4. **Android app (optional)** - the Java JDK and the Android SDK (build-tools) rows, below a grey label. They are only
   needed for building the Android tap app; a missing one never blocks the Rocksmith pipeline (its text ends in "- optional,
   only for the Android app", and the console says the app cannot be built).
   **Recording's bass (optional)** - the Demucs (Python venv) row: the `python.exe` of `beat.python` (or one chosen
   with the button) that can import demucs, librosa and soundfile. Without it the recording's bass arrangements
   (`bass_stem`, `rhythm_stembass`) are left out; its info text explains Demucs, the install lines (CPU and CUDA) and
   what is missing without it. START never waits for it; a chosen Python reaches the pipeline as `SJJ_BEAT_PYTHON`.
5. **Info button ⓘ** - only on a row that is not met. Opens the requirement's info dialog (callout 24).
6. **Language** - Hungarian, English, German in one row. Disabled until every required requirement is met. Choosing
   one stops the arrangement-preview player when the language changes, remembers the choice and shows that language's song list
   (or the "not downloaded" state).
7. **Downloaded marks** - after each language a green ✔ (every resource of it is downloaded) or a red ✘; a tooltip on
   hover says which: "All resources of this language are downloaded." or "Not (completely) downloaded yet: press
   "Download resources"."
8. **Download resources** | **Generate Arrangement Preview** (one row) - the first runs `make_all.py` from the `pdf` to the
   `jwpub` step (the songbook PDF and the JW Library file) and then from `mp3` to `text` (the recordings, their
   metadata and the song texts); finished files are kept, so a failed download can simply be started again. The second
   only re-aligns the selected songs to their tap files and rebuilds the arrangement-preview audio (`make_all.py --to-step
   align`), skipping the slow checks and packaging: for listening again right after fixing a tap file. It needs the
   resources and at least one selected song.
9. **⚙ Packages** and **Package for** (one row) - ⚙ Packages opens the modal package editor
   ([package-editor-wireframe.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.html)); its coverage texts come from the generated reports
   of the chosen language. Saving a changed layout deletes only the generated files of the changed packages, writes the
   user's package file and rebuilds the package columns (callout 18). Disabled while a job, the tap window or a
   calibration runs. Package for: PC and/or Mac (the `_p.psarc` / `_m.psarc` packages), remembered. START needs at
   least one.
9a. **Short-scale bass** - for a bass with a short scale (off by default, remembered, greyed while a job runs; `make_all.py --bass-short-scale`): the bass parts are fretted for a hand that spans four frets also below the 7th fret (else three), and the fingered ones (`bass_melody_expr`, `bass_arp`) write one finger per fret instead of Simandl's 1-2-4 there; the high arpeggios go up to the 19th fret (else the 21st). The ⓘ icon next to it explains this (a tooltip on hover, a small window with a Close button on a click, Enter, Space or F1). Changing it regenerates the songs.

11. **START** | **Open Rocksmith folder** (one row) - START runs the whole pipeline (`make_all.py --lang=<lang>
    --platforms=<platforms> <songs>`: scores, alignment from the taps, checks, Rocksmith packages) for the selected
    songs. It needs the resources, at least one selected song and one platform (otherwise a message box, callout 26).
    Finished steps are skipped, so only what is missing or changed is made. Open Rocksmith folder opens
    `data/V<version>/dlc/<lang>/` in Explorer; it is enabled when that holds a `.psarc`. After a successful START the
    console says where the packages are.
13. **Playing Arrangement Preview** - the play icon of a song row (callout 17) plays its lead arrangement preview; the label shows the song's number and title, a drop-down list of every arrangement's arrangement preview of the song (a choice
    switches track at the same position, keeping the pause state), two volume scales (0 - 100 %, each with a speaker icon): **Recording**
    (70 % at first) and **Part** (the metronome and the synthesized instrument, 100 % at first), which act at once,
    are kept when the track changes and are remembered - turn the part up and the recording down to hear the
    arrangement better, or the part to 0 to hear the recording alone - then the time, a seek scale, pause /
    resume and stop. The track list, the seek scale and the buttons are disabled while nothing plays. A song
    generated by an older version has no separate recording file: its track plays alone.
14. **Build** / **Show** (below the song list, between "Android Tap app:" and Export zip) - builds the Android tap app
    once per program version (`tools/build_apk.py`, into `data/V<version>/apk/`) and opens its folder. Build is enabled
    when the optional JDK and Android SDK are found (disabled in the wireframe: the JDK is missing). Once the app is
    built the button says Show, needs no tools and only opens the folder.

### The song list

One row per song (1-164) of the chosen language. The row colour is its status: green `ok`, orange `check`, red
`error`, grey `no taps`, purple `stale taps`; every second row has a grey background.

15. **Checkbox column** - which songs START and Generate Arrangement Preview work on (all at first, kept per language). The
    header is a tri-state checkbox (☐ none, ☑ all, ⊟ some); a click selects all, or clears the selection when all are
    selected. Greyed out while a job runs.
16. **Tap File** - ✔ when the song has a tap file, ✘ when not; a click (hand cursor) opens the song's tap window: the
    recording is loaded in the background, then Continue / Edit / Start over is asked when it already has taps. On an
    audio output without a tap calibration the calibration window opens first. See the tapping wireframe
    ([wireframe-tapping.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.html)). The list is refreshed when the tap window closes.
17. **Play** - ▶ when the song's arrangement preview exists (not for stale taps); a click plays it in the panel (callout 13).
18. **Package columns** - one column per configured package, in configuration order, headed by the package's name (the
    wireframe shows the built-in default set: Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate). A cell shows the
    Unicode coloured square nearest to the package's colour when that package's `.psarc` of the song is in the DLC
    folder (empty for stale taps). A click on a square (hand cursor) opens the package popup (callout 25).
19. **Title, Arrangements, Status, Problems** - the title (dummies in the wireframe), the arrangement counts of the
    song's report ("lead, 9*rhythm, 8*bass, vocal": the variants the pipeline made), the status and the reasons of a
    `check` / `error` / `no taps` / `stale taps` status. Title and Problems stretch with the window; the list scrolls
    sideways when it is narrower than its columns.
20. **Debug** - "open" when the song's tap check page exists; a click opens it in the browser.
21. **Below the list** - the hint "Click ✔ / ✘ in the Tap File column ...", **Calibration** (lists the stored tap
    calibrations per audio output and calibrates the current one; tapping wireframe), and "Android Tap app:"
    **Export zip** (every tap file into the root of one zip, file dialog first) / **Import zip** (the tap files of a
    zip's root, after the confirmation of callout 27).

### Console

22. **Sash** - drag it to share the height between the upper part and the console; a shrinking window takes the
    height from the console only down to its three lines.
23. **Console** - every message of the window (requirement results, which job runs, where the result is) and the
    output of the command line tools it runs, which run as separate processes one after the other. While a job runs
    the window is busy: every button but the info buttons, the language and platform choices and the checkboxes are
    disabled; the list refreshes itself every 5 s. The text is also saved with times in `data/logs/sjj_<date>_<time>.log`
    (`tools/sjjgui/logfile.py`); after a failed job the console names the file.

## Dialogs

24. **Requirement info** (`InfoDialog`, 620 x 440, title = the requirement's name) - the status line in bold, the
    install help (links open in the browser, every command line has a Copy button that copies it and shows "Copied"
    for 1.5 s), **Choose location...** (not on the Smart App Control row; a file or folder dialog; a chosen path is remembered and the requirements are
    checked again), **Check again** and **Close**.
25. **Package popup** (`PackagePopup`, 560 x 360, title "&lt;name&gt; package") - "Song N - title", the package's name,
    then each arrangement this package plays for the song (Lead, Bonus Lead, Rhythm, Bonus Rhythm, Bass, Bonus Bass,
    with the description of its variant) and Vocal; the labels are bold. **Close**.

### Message boxes

26. **Nothing selected** (START or Generate Arrangement Preview without a selected song) and **No platform** (START without
    PC or Mac).
27. **Export / Import** - Export: a save dialog (default `sjj_tap_files_<date>_<time>.zip` in Downloads), then an info
    box when there are no tap files or an error box when the zip cannot be written. Import: an open dialog, an error
    box for an unreadable zip, an info box when its root holds no tap file, else the Yes / No question of how many
    existing tap files are overwritten (and how many of them differ).
28. **Packages** - after a package editor save, when some generated files of a changed package could not be deleted
    (in use); the save goes on.
29. **Song N** - the song cannot be opened for tapping (missing or undecodable recording); the error is also logged.
30. **Quit** - closing the window while a job runs: Yes stops the job's whole process tree and closes the window, No
    keeps it. An open tap or calibration window is asked first about its unsaved taps.
31. **Install missing requirements** (`InstallDialog`, 680 x 560, the **Install missing...** button) - one tick box per missing
    requirement that can be installed by the program, with what it downloads and from where and its size; the required ones
    and Demucs are ticked, the other optional ones (Java JDK, Android SDK) not. Below, a note that everything is installed
    without further questions (winget accepts the licences, some installers ask for administrator rights, Wwise itself needs
    the user's own account, ticking the Android SDK accepts its licence). **Install** (disabled while nothing is ticked) runs
    the installation in the console and checks the requirements again; **Cancel**.

## No copyrighted content

Every song title in the wireframe is a dummy ("Song title 001", ...), and the status texts are the program's own. It
contains no lyric and no text, logo or image of jw.org; `tests/test_wireframes.py` checks this for every wireframe.

---

If the wireframe changes, all three languages must be updated: `wireframe-main.html`, `.hu.html`, `.de.html` and their `.md`, `.hu.md`, `.de.md` files.

## Progress bar

32. **Progress bar** - one line above the console, over the window's full width, for every job of **Download resources**,
    **Generate Arrangement Preview** and **START** (and the installers). Left: what the program is doing, e.g. "Step 10/12:
    Arrangements from the taps - song 62 (60/164)"; the filled part and the percent show how much of the WHOLE job of the
    button is done; right: how long it has been running and, once a few percent are done, a rough estimate of what is
    left. The command line tools report their progress with `##PROGRESS <fraction> <text>` lines on their output
    (`tools/sjjrs/progress.py`), which `JobRunner` takes out of the console text; a tool maps its own progress into the
    part of the bar its parent gave it (`SJJ_PROGRESS_RANGE`). Every tool counts the songs it has to do, so inside a step
    the bar is exact; the shares of the steps are estimates from one measured full run (`STEP_FIXED`, `STEP_PER_SONG` in
    `tools/make_all.py`). Started from the command line the tools print no such lines.
