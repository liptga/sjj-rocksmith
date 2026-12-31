---
name: testing
description: Details of the test suite (tests/, pyproject.toml, tests/run_coverage.py, tests/run_mutation.sh, android/app/src/test/). Covers the coverage targets and current numbers, how real_data/slow tests use the gitignored testData/ folder instead of data/, the Android JUnit/Robolectric/JaCoCo setup, mutation-testing scores and triage history, and the list of bugs the test suite has already found and fixed. Load when running or writing tests, checking coverage, running mutation testing, or deciding whether to add tests for new code.
---

# Tests

`python tests/run_coverage.py` runs everything and enforces the targets of `[tool.sjj.coverage]`: **>= 90 % line and
>= 80 % branch coverage of `tools/`** (current 94.2 % / 90.9 %, 1092 tests, about 5 minutes; RsBuild is F#, the Android app is Java). Keep these targets when
changing code; new code comes with tests. Fast tests only: `pytest -m "not slow and not real_data"` (about 30 s).

The PC tap window is tested in parts: `test_tapedit.py` (the editing model),
`test_lyrics.py` (markers, retime, borrowed-language fallback, media cache; `fetch_media_info` faked),
`test_spectro.py`, `test_tap_marker.py` (`TapPlayer` with a `FakeStream`, `load_song`, `choose_start` and the
`TapWindow` in a hidden Tk root with synthetic events), `test_sjj_gui.py` (optional Android requirements, opening
the tap window, the APK button) and `test_build_apk.py` (Gradle faked; the real build is never run by the tests).

Tests never read or write the real, gitignored `data/` folder (so a test run can never collide with your own
generated files): synthetic fixtures use `tmp_path`, and the `real_data`/`slow` tests that need the real PDFs/jwpub/page-text caches (`sjjm_*_text.json`)
(`test_extract_pdf.py`, `test_integration_score.py`, `test_integration_svg.py`, `test_integration_svg_lead.py`,
`test_integration_svg_leadsheets.py`, `test_integration_leadsheet_pipeline.py`) work entirely in the gitignored
`testData/` folder instead (`conftest.py`'s `DATA`, redefined per-module the same way): they download/extract/learn
into it when missing, exactly as the real pipeline does into `data/`, so repeated runs stay fast; delete `testData/`
any time to force a clean re-run.

**Installation test** (`tests/sandbox/`, README "Installation test"): `python tests/sandbox/run_sandbox.py [--items ...]`
starts Windows Sandbox (Pro/Enterprise, the feature on) with the release zip of `dist/`; `bootstrap.ps1`
runs `start.cmd --cli --help` answering "Y" (its offer to install winget, which the Sandbox lacks, and Python), `tools/install_requirements.py` and
`check_requirements.py` (the window's finders); the host script waits for `out/done` and judges `out/result.json` +
`requirements.json` (`testData/sandbox/<time>/`). Manual, never in `run_coverage.py`; only its verdict/config logic is
unit-tested (`test_run_sandbox.py`). `install_requirements.py` itself is tested with faked commands and downloads.

**Android app** (`android/app/src/test/`, JUnit 4 + Robolectric 4.18 + JaCoCo, JDK 17): `cd android && ./gradlew coverageCheck` enforces the
same `min_line` / `min_branch` (build.gradle reads them from `pyproject.toml`); current 99.8 % / 97.6 %, 168 tests, about 35 s. Shadows
stand in for `AudioTrack`, `MediaExtractor` / `MediaCodec`; the network is a fake `URLStreamHandlerFactory` (`Fixtures.installWeb`), the
Downloads provider a fake `ContentProvider` (`FilesTest.FakeMedia`). Test dependencies need `android.useAndroidX=true`; the JaCoCo exec file
appends, so `rm -r app/build/outputs/unit_test_code_coverage` for a clean figure. Known quirk, not a bug for the real 44.1/48 kHz files:
`spectrogram` throws for sample rates below about 10 kHz (the top rows lie above Nyquist). New app code comes with tests.

`tests/test_svg_score.py` tests the SVG reader on synthetic SVGs; `tests/test_integration_svg.py` (`real_data`, about 6 minutes) requires the
jwpub-SVG route to give MusicXML identical to the PDF route for songs 1-151 in H, E and X (one reviewed difference: German song 71 has another
scripture reference in the jwpub). It compares against `testData/V<version>/musicxml_<lang>` (extracted there by the
test itself when missing/short), so after a change of `sjj_extract.py` just run it again - no manual regeneration step.
Synthetic fixtures (`tests/conftest.py`: `build_score`, `custom_score`, `synth_pieces`, `make_plan`, `synthetic_taps`)
replace the copyrighted material; `test_extract_pdf.py` and `test_integration_score.py` (marker `real_data`) use the real PDFs,
jwpub files and markers, downloaded/extracted into `testData/` and skipped (or, for `test_integration_score.py`,
downloaded on the spot) without them. The integration test checks, for all three editions (H, E, X): the extraction
against the PDF (`validate.py`), the jwpub text against the score text, verse consistency (`check_verse_notes`), that every sung
note is in exactly one paragraph (so one tap per onset is well defined) and the H/E cross-check (only song 24 m7 differs, a
hidden half rest). After an extractor change regenerate `data/V<version>/musicxml_<lang>` (the real pipeline's own output) and
compare: the Hungarian output must stay identical for the tapped songs (a changed onset count invalidates a tap file).

GUI tests under Xvfb: `wsl -d Ubuntu-24.04 -- bash tests/run_gui_tests.sh` runs `tests/test_sjj_gui.py` and
`tests/test_tap_marker.py` on a virtual display without a window manager (no windows flash up on the desktop, the
geometry tests are exact; the `~/venv` of WSL needs `requirements.txt`, mido, pytest). It stops with the missing apt
packages (`xvfb xauth python3-tk libportaudio2`) if something is not installed. The tests never touch the real
clipboard (the copy-button test mocks it); the window-layout test waits for a steady layout (`settle`).

Mutation testing: `tests/run_mutation.sh` (WSL, mutmut 3; needs the sources as `src/`, the script does that) mutates every
module of `tools/` (`[tool.mutmut] source_paths = ["tools/"]`); `FRESH=1` forgets the previous results. The WSL venv also
needs `mido` (only `make_calibration` uses it, it is not in requirements.txt). The script copies a fresh tree each time (a
deleted test once lingered in `~/sjj-mut` and failed the stats run), adds the git-tracked `data/` files (the committed beat
tightness files are read by a test) and runs mutmut under `xvfb-run` (WSL needs `sudo apt install xvfb xauth`). Two tests
are always deselected (only on the Windows desktop: the real git checkout of `make_release`, the zoomed window state of
`sjj_gui`); without Xvfb also the six that measure window geometry (`ONLY_WINDOWS` / `GEOMETRY` in the script). Lesson
(2026-11-11): on WSLg's display the window manager places and sizes the windows asynchronously; alone the GUI tests
passed 10 of 10 times, but under the load of a mutation run a geometry test or a cell click (`Treeview.identify_*` on a
not yet laid out window) failed the clean run now and then, so `click_cell` in `test_sjj_gui.py` uses a fixed fake cell
layout and the geometry tests need Xvfb. The clean run is the first thing to check when every mutant "survives".
Lesson: a test that patches
`func.__defaults__` does not reach the function under mutmut (its trampoline wraps it) - look the dependency up at call
time instead (`beat_tightness.drums_stem`'s `separate=None`).

Android: `cd android && ./gradlew mutationTest` (PIT 1.17, STRONGER mutators, report `android/app/build/reports/pitest/`;
`-PpitClasses=hu.sjj.tapmarker.Jwpub*`, `-PpitThreads=N`). The Gradle PIT plugins do not work here
(`pl.droidsonroids.pitest` 0.2.19 needs Java 21, 0.2.18 throws an NPE with AGP 8.5; the project now uses AGP 9.5.1, Gradle 9.9.1, PIT 1.30.2, compileSdk/targetSdk 36), so the task calls PIT's command
line with the classpath of `testDebugUnitTest`, but with javac's class folder instead of `classes.jar` (PIT only mutates
classes found in folders) and the test classes excluded from mutation. Robolectric works with it; needs `ANDROID_HOME`.

Full run of 2026-11-09 (Python 45952 mutants, about 4.5 hours with 10 workers; Android 1860, about 32 minutes):
Python 66.4 % killed (30453 killed + 47 timeouts, 7684 survived, 7767 "no tests" - 4973 of them `sjj_extract.py`, run only
by the real_data tests, and the whole of `tap_report_leads`, `validate`, `review_crops`); Android 72.4 % (1306 + 40
timeouts, 488 survived, 25 without coverage; MainActivity 69.7 %). `python tests/mutation_report.py --mutmut-dir ~/sjj-mut`
(run it inside WSL - over `\wsl.localhost` it is far too slow, the mutated sjj_extract.py is 44 MB) writes
`docs/mutation-report.md` and `docs/mutation-steps/step-NN.md`: about 45 mutants per step, each a one-line diff with its
source line and the step's own re-run command, so that a step can be done in a fresh context; "first tests" steps list
functions no fast test runs. Decision: `sjj_extract` gets synthetic fast tests (the hint is in the generator,
`UNTESTED_HINTS`). Equivalent mutants go into `docs/mutation-equivalent.md`, which the generator reads, so a regenerated
report does not list them again. That work list (211 steps) was worked through 2026-11-10..13 by
`tests/mutation_agents.py` (headless Sonnet agents per batch of 4 steps; the driver re-runs the mutants in WSL / PIT,
ticks and commits) and then deleted (git history: the commit before "Remove the finished mutation work list"); afterwards
99.5 % line / 98.6 % branch coverage. It found no real bug in `tools/` or the app - the program code changes were dead
code, always-true/false conditions and simplifications - but made nearly every line checked by a test that notices a
change. Driver lessons: GUI geometry tests need Xvfb in WSL, module state changed by a test must be restored
(`monkeypatch.setattr`), PIT needs `ANDROID_HOME`, the agent prompt goes on stdin (32K command-line limit), and an
interrupted batch is committed before `--verify`. The earlier per-module triage (taps 93 %, tapsync 88 %, ...; `tests/test_mutation_*.py`
pin exact values for arrange, chords, tap_fix, plan and textmatch) found mostly equivalent survivors: dict key strings,
`np.asarray` dtype arguments, rounding digits; `score2bass.py`'s GP5/MusicXML survivors were library round-trip
equivalences, found by writing each mutated variant and reading the file back.

Bugs found by the tests and fixed: tied chords duplicated their second pitch (`score.py`), a score without notes crashed instead
of exiting with a message (`score2bass.py`, back when it still wrote GP5 files), JSON files written/read
without UTF-8 (`download_mp3.py`, `sjj_extract.py`, `validate.py`, ...), and (integration test) stale `musicxml_E`, the
English lyric placement of stacked verses (`sjj_extract.stack_consensus`); the GUI's START button passed the selected
song numbers right after `make_all.py`'s `--lang` (which takes `nargs='*'`), so argparse's own ambiguity resolution
swallowed the song numbers into the language list too (`sjj_gui.start`, fixed with `--lang=<code>`).
