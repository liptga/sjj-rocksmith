# sjj-rocksmith – project summary for Claude Code

Talk to the user in Hungarian. README, code, comments and this file are always written in English.
The README exists in three languages: `README.md` (English, the source), `README.hu.md` and `README.de.md`; every
README change must be made in all three, and each links to the other two at the top.
The program itself is free and distributable (release zips: GitHub releases); nothing from jw.org, nothing generated from
it and no Rocksmith audio/video recordings may be shared. The git repository contains code, docs, and the tap
files only: `data/` (except the tap and hash files), PDFs, audio and generated MusicXML/GP5 files are
gitignored (copyrighted, must not be distributed).

## Goal
Play the songs of the "Sing Out Joyfully" to Jehovah songbook (sjjls-E, large print, 151 songs) on bass guitar
in Rocksmith 2014 Remastered (CDLC). Lead and rhythm guitar parts and lyrics may follow later.

This file is a short map of what exists and why - the "how" (geometry, algorithms, exact thresholds) lives in
each module's own docstring and inline comments, or in the skill a section below points to, not repeated here.

## What is done and working

### 1. Score extraction from the PDF → MusicXML (`tools/sjj_extract.py`)
Parses the Sibelius PDF/SVG export (font glyphs + vector lines, no image recognition) into MusicXML for all
three editions (H/E/X) and the lead sheets (songs 152-164); validated note-for-note against the PDF and
cross-checked between editions. See the `score-extraction` skill for the geometry/rhythm-solver internals,
the validation numbers and the lead-sheet pipeline.
The extractor is the package `tools/sjjpdf/` (`model`, `text`, `page`, `events`, `rhythm`, `curves`, `lyrics`, `m21out`,
`song`, in pipeline order, each importing only the ones before it); `sjj_extract.py` keeps the command line and a facade.

### 2. Bass-fretting algorithms (`tools/score2bass.py`)
Two algorithms the Rocksmith bass arrangements are built from: `bass_voice` and `assign_frets` (the
minimal-hand-movement Viterbi fret search used in section 4); `tools/sjjrs/arrange.py` imports them
directly. See the module's own docstring for how this was trimmed down from a standalone score-to-GP5-tab
tool (git history, first commit) once the Rocksmith pipeline could do the whole job on its own.

### 3. Recordings (`tools/download_mp3.py`)
Downloads `data/mp3/sjjm_H_###.mp3` + `manifest.json` (with per-line "markers") for songs 1-164 from the
jw.org media API; see the module's own docstring for the details. **Hash files** (`sjjrs/mp3hash.py`,
`tools/mp3_hashes.py`, also self-documented): a changed mp3 warns that the taps made on it may no longer
fit. The recordings are NOT identical between languages (English: 138 of 151 songs differ in length by up
to 5.5 s, German: 39), so the Hungarian recordings and the taps made on them are used for every edition
(decision 2026-11-03, README "Which recording").
**Song texts** (`tools/sjjrs/webtext.py`, the `text` step): the printed lines of every song come from the language's
EPUB (`data/epub/sjj_<lang>.epub`, one download; songs the EPUB lacks, H 159-164, and the ones listed in config `text.page_songs`, H 35, whose EPUB line break is wrong, from their public page), cached as `data/mp3/sjjm_<lang>_NNN_text.json` (gitignored, copyrighted; the Android app has a twin,
`WebText.java`). The jwpub stays only the source of the lead-sheet SVG graphics and the song titles
(decision 2026-11-24, `docs/technicalDecisions.md`).

### 4. Rocksmith arrangements for every song (tap-driven) (`tools/sjj_rs.py`, package `tools/sjjrs/`)
Builds the Rocksmith arrangements (lead, rhythm and bass variants, registry `tools/sjjrs/variants.py`) + vocals per
song from the hand taps, with colour packages, capo suggestions and synthesized check audio; `python tools/sjj_rs.py 24
1-23` or `--all --jobs 4`. The colour-package layout is configuration (`tools/sjjrs/packages.py`): the user's
`data/packages.json` (`rocksmith.packages_file`, gitignored) or the built-in `tools/sjjrs/packages_default.json`
(decisions 13 and 14 of `docs/technicalDecisions.md`): named packages with free RGB colours (no palette), slots of
`{variant, tone}` entries, a built-in catalogue of 22 tones; the user file holds only the packages; the default is 17 style packages. Equivalent arrangements (same
instrument, notes, techniques and fingering; tone ignored) are dropped per song in every generation
(`sjjrs/equivalence.py`, decision 24). `tests/regress_rs.py`
compares five songs against a baseline (the projects differ since the tone catalogue). See the `rocksmith-arrangements` skill for the module map, the tap-to-timing pipeline,
the judging thresholds and known limits.

### 5. Batch packaging (`tools/make_projects.py`, `tools/build_dlc.py`, `tools/RsBuild/`)
`RsBuild` (F#) drives DLC Builder's `ReleasePackageBuilder` headlessly to turn the generated `.rs2dlc`
projects into `.psarc` packages; `build_dlc.py [songs]` rewrites, builds and moves them to
`data/V<version>/dlc/<lang>/`. See the `dlc-packaging` skill for the build details and the two lessons
about ID-regeneration confirmation and parallel-build grouping.

### 6. One-command pipeline (`tools/make_all.py`, `sjj_config.json`, `tools/sjjrs/config.py`)
`python tools/make_all.py [songs] [--lang H] [--from-step X --to-step Y] [--force] [--config file]` runs
setup through build end to end (incl. the `text` step: the EPUB, config key `text`; and the `beat` step: the committed per-recording beat tightness files
`data/mp3/sjjm_H_NNN_beat.json` of `tools/beat_tightness.py`, Demucs venv only for missing / outdated ones), skipping
finished steps and raising `Stop` with the config entry to fix on
failure. See the `pipeline-make-all` skill for the step list, config keys and lessons learned.

### 6b. Window (`start.cmd`, `tools/sjj_gui.py`)
A Tkinter window wraps the whole pipeline (agreement -> requirements -> language -> download -> song list
-> START -> open DLC folder); jobs run as subprocesses with console output. The "⚙ Packages" button opens the package
editor (`tools/sjjgui/packageeditor.py`, model `packageedit.py`; named packages, free colours, a tone per arrangement); saving deletes only the changed packages' files and the next START regenerates only those (decision 14 of `docs/technicalDecisions.md`). Every window has an annotated picture, `docs/wireframe-*.html` / `.md` and `docs/package-editor-wireframe.*`, linked from the READMEs and shipped in the release zip. Each exists in three languages (`X.html`/`X.md` English, `X.hu.*`, `X.de.*`; the picture keeps the program's English texts, only the explanations are translated - except the agreement window, the one window the program itself shows in all three languages (`tools/sjjgui/agreement_texts.py`): its `.hu.` / `.de.` pictures show the Hungarian / German texts; the READMEs link their own language): **a change to a wireframe, or to the page of the default packages (`docs/default-packages.html`, also `.hu.` / `.de.`), must be made in all three languages**. The progress bar above the console
(`tools/sjjgui/progressbar.py`) follows the `##PROGRESS` lines of the tools (`tools/sjjrs/progress.py`). The Tap File column opens the tap
window; optional JDK / Android SDK rows enable a Build Android app button (`tools/build_apk.py`). See the
`gui-window` skill for the screen flow and the window-geometry/busy-state/song-selection bug fixes.

### 6c. Program version and the per-version generated directory (`VERSION`, `tools/sjjrs/config.py`)
Everything the program generates (MusicXML, `rs/`, `dlc/`, learned caches) lives under `data/V<version>/`,
separate from downloads (`data/`) and the hand-made tap files, so bumping `VERSION` always regenerates
fresh output. See the `version-gen-dir` skill for the `gen_dir`/`data_dir` split and the psarc-naming rule.

The overview diagram of the READMEs (`docs/overview.puml` -> `overview.png`) also exists in `overview.hu.*` and `overview.de.*` (box and legend texts translated, same layout); a change must be made in all three. Render with `@startuml overview_hu` names and rename the output to `overview.hu.png` (a name with a dot makes PlantUML overwrite `overview.png`).

### 7. Tests (`tests/`, `pyproject.toml`)
`python tests/run_coverage.py` enforces >= 90% line / 80% branch coverage of `tools/`; the Android app has
its own JUnit/Robolectric/JaCoCo suite. The installation test of a release zip on a fresh Windows (start.cmd's
winget Python, `tools/install_requirements.py`) runs in Windows Sandbox: `tests/sandbox/run_sandbox.py` (README "Installation
test"). Mutation testing: `tests/run_mutation.sh` (all of `tools/`, mutmut in WSL, GUI tests under Xvfb) and
`./gradlew mutationTest` (Android, PIT); `tests/mutation_report.py` turns them into `docs/mutation-report.md`, a work list
of small steps (`docs/mutation-steps/`, worked through by `tests/mutation_agents.py`, deleted when done; the lasting part
is `docs/mutation-equivalent.md`) for killing the survivors. See the
`testing` skill for the coverage numbers, the real_data/testData split and the mutation-testing history.

SonarQube (local server, `sonar-project.properties` and `.sonar-token` are gitignored): the open code smells are worked through
by `docs/sonar-smells-plan.md` (generated by `tests/sonar_plan.py`; ordered steps, a Log section at its end; deleted when done); `tests/sonar_agents.py`
runs the steps with headless agents, one commit per step, a re-scan after every batch. See the docstrings of both scripts.

Code review: `tests/review_agents.py` works through a task list `docs/code-review-tasks.md` the same way (one fresh agent per
step, the driver verifies, ticks and commits); the list of the review of 2026-11-15 is done and deleted. See its docstring.

Finished plans, reports and work lists are deleted from `docs/` (they stay in the git history): what is left there is the
user documentation of the release, `technicalDecisions.md`, `android-tap-marker.md`, `mutation-equivalent.md` and the
diagram sources. What lasts of a plan goes into `technicalDecisions.md`, a skill or a docstring; do not refer to a plan file.

### 8. Hand-tapped note onsets and the checks of the score
The tap window of the GUI (`tools/tap_marker.py`, the phone's tap screen on the PC) and the Android app let the
user tap note onsets by ear; `tools/tap_check.py` reports how well the generated parts line up with the
recording. See the `tap-marking-checks` skill for the stray-tap repair rule, the paragraph-id alignment caveat
and the dropped alignment routes. The tap calibration plays the committed
material of `calibration/` (synthesized pieces + exact reference taps, regenerated by `tools/make_calibration.py`).
The offset computation is `tools/sjjrs/calibration.py` with a Java twin (`Calibration.java`); both pass the shared
vectors of `calibration/test_vectors.json`. Calibrations are stored per audio output device: the key and the store are
`tools/sjjrs/outputdev.py` (`data/tap_calibration.json`, machine-specific, gitignored) and `CalibrationStore.java`
(SharedPreferences). The PC calibration flow is `tools/tap_calibration.py` (a `TapWindow` subclass; mandatory before
tapping on an output without a calibration, checked before every Play), the Android one `CalibrationFlow.java` (the
calibration pieces are packaged as APK assets by `app/build.gradle`). Both apps save song taps corrected:
`calibration.tap_offset_ms` / `Calibration.tapOffsetMs` take the output's calibration and the song's beat tightness score
(`calibration/song_beat_scores.json`, written by `tools/beat_tightness.py --song-scores` and the `beat` step). The existing tap files were migrated once to absolute times with
the measured calibrations (the one-off script was removed after use, see the git history).

### 9. Releases (`tools/make_release.py`, `dist/`, `CHANGELOG.md`)
`python tools/make_release.py` zips the git-tracked files the program needs (the Python files found by following
start.cmd's scripts' imports and script/data-file names, Android sources without tests, tracked `data/`, top-level
run files; every `.md` is shipped only as a generated `.html` page, `tools/md2html.py`; the `.md` files link the `docs/*.html` pictures by their
GitHub Pages address, `PAGES_URL`, which the pages turn back to relative links; Pages serves the root of the public repository's `main` (our local branch `public`), `.nojekyll`) into
`dist/sjj-rocksmith-<version>.zip`, then tags `v<version>` (no commit of the zip, `dist/` is gitignored; no push). It needs
a `## <version>` section in `CHANGELOG.md` (newest first), a clean tree and an unreleased version. A new runtime file that is reached neither by an
import nor by a string literal naming it next to the referring file will be missed - check the zip's file list.

### 10. Private and public repository (`tests/publish_public.py`)
Work happens on `main`, pushed to the private repository (remote `origin`, `sjj-rocksmith-private`). The public one (remote
`public`, `sjj-rocksmith`) gets the local branch `public`: no shared history, one starting commit with the content of 1.7.0,
then selected commits of `main` copied one by one (`--pick`, `--push`, `--release` = draft GitHub release; `--setup` installs the pre-push guard, once per clone).
**Never merge the two branches, never push `main` or `--tags` to `public`.** See the script's docstring.

## Possible next steps
- Verify a few built packages in Rocksmith (`data/V<version>/dlc/H/`) (capo, rhythm strumming feel, vocals font).
- Check by ear in Rocksmith that the migrated phone (S22) songs are no longer early; optionally re-tap one tapped song
  with the new apps (taps saved corrected) and compare it with its migrated file.
- Interludes (songs 17, 57, 81) are only reported; the intro is never charted.
- Dynamic difficulty is left to DLC Builder (single difficulty level written). Strumming patterns other than one
  strum per beat, arpeggios; a second capo-free "easy" lead.

## Environment
- Python 3.11+, `pip install -r requirements.txt` (the bundled ffmpeg of `imageio-ffmpeg` encodes OGG/MP3;
  soundfile's own Vorbis writer crashes on this machine)
- Helper tools: see the `score-extraction` skill (`render.py`, `review_crops.py`, `find_suspects.py`,
  `compare_editions.py`) and `tools/check_rs.py` (Rocksmith XML structure)
- The user works on Windows: EOF, DLC Builder (Wwise needed), Rocksmith 2014 Remastered
