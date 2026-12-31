#!/usr/bin/env bash
# Mutation testing with mutmut (Linux / WSL). mutmut wants the sources in src/, so the project is copied to
# a work folder (default ~/sjj-mut) with tools/ renamed to src/ and the data/ folder left out.
#
#   tests/run_mutation.sh            # copy, mutate, run, print the surviving mutants
#   tests/run_mutation.sh "sjjrs.chords*"   # only the mutants matching a pattern (a full run takes about an hour)
#   FRESH=1 tests/run_mutation.sh   # forget the previous results first
#   JOBS=8 / JOBS_PERCENT=100 tests/run_mutation.sh   # workers: an exact number / a percentage of the logical processors (default 150)
#   tests/run_mutation.sh results    # only print the results of the last run
# Needs a virtualenv with requirements.txt, mido, pytest, pytest-xdist and mutmut>=3 (VENV, default ~/venv), and
# Xvfb (sudo apt install xvfb xauth) for the GUI tests that measure window geometry (left out without it).
set -euo pipefail
# Workers: JOBS if given, else the number of logical processors (JOBS_PERCENT of it, default 150: a worker
# is not busy all the time - the main process, process start-up and I/O leave gaps that the extra workers fill).
JOBS="${JOBS:-$(( $(nproc) * ${JOBS_PERCENT:-150} / 100 ))}"
[ "$JOBS" -ge 1 ] || JOBS=1
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${WORK:-$HOME/sjj-mut}"
source "${VENV:-$HOME/venv}/bin/activate"
if [ "${1:-}" != "results" ]; then
  PATTERNS=("$@")
  mkdir -p "$WORK"
  # a fresh copy each time (a deleted test must not linger), only the mutants/ folder of mutmut is kept
  find "$WORK" -mindepth 1 -maxdepth 1 ! -name mutants -exec rm -rf {} +
  (cd "$SRC" && tar --exclude=./data --exclude=./.git --exclude=./output --exclude=./mutants --exclude=./experiments --exclude='./.venv*' \
      --exclude='__pycache__' --exclude=tools/RsBuild/bin --exclude=tools/RsBuild/obj \
      --exclude=./testData --exclude=android/app/build --exclude=android/.gradle --exclude=./coverage.json -cf - .) | (cd "$WORK" && tar xf -)
  # the git-tracked files of data/ (beat tightness, tap and hash files) are read by tests
  (cd "$SRC" && git -c safe.directory='*' ls-files -z data | tar --null -T - -cf -) | (cd "$WORK" && tar xf -)
  cd "$WORK"
  # the cover is drawn with the Windows fonts; the Linux fallback (DejaVu) is wider and fails the fit tests of the cover
  if [ -f /mnt/c/Windows/Fonts/arialbd.ttf ]; then
    mkdir -p xdg/fonts
    ln -sf /mnt/c/Windows/Fonts/arialbd.ttf /mnt/c/Windows/Fonts/seguisym.ttf xdg/fonts/
    export XDG_DATA_HOME="$WORK/xdg"
  fi
  mv tools src
  sed -i 's#"tools/#"src/#g; s#pythonpath = \["tools"\]#pythonpath = ["src"]#; s#^source = \["tools"\]#source = ["src"]#' pyproject.toml
  # the tests also read the top-level run files, calibration/ and android/ (release, calibration and APK tests)
  sed -i 's#also_copy = .*#also_copy = ["tests/", "sjj_config.json", "pyproject.toml", "src/", "data/", "VERSION", "LICENSE.md", "LICENSE.hu.md", "LICENSE.de.md", "README.md", "README.hu.md", "README.de.md", "start.cmd", "requirements.txt", "calibration/", "android/", "CHANGELOG.md", "docs/"]#' pyproject.toml
  # tests that only work on the Windows desktop of the repository: a real git checkout (the work copy has no .git), the zoomed window state
  # (X11's Tk has none)
  ONLY_WINDOWS="test_make_release.py::test_release_files_of_the_real_repository
                test_make_release.py::test_pages_of_the_real_repository
                test_listening_guide.py::test_the_release_does_not_ship_the_tool
                test_gitignore_text.py::test_cached_song_text_is_gitignored
                test_webtext.py::test_cache_file_is_gitignored
                test_sjj_gui.py::test_save_window_remembers_zoomed_state_without_its_bogus_geometry"
  # tests that measure real window geometry: under Xvfb (no window manager) they are exact; on WSLg's display the
  # window manager moves and sizes the windows asynchronously, late under the load of a mutation run, so without
  # Xvfb they are left out too and their functions are covered by the other tests only
  GEOMETRY="test_sjj_gui.py::test_place_window_centers_on_the_screen_the_first_time
            test_sjj_gui.py::test_place_window_restores_a_previously_saved_geometry
            test_sjj_gui.py::test_save_window_records_its_own_current_geometry
            test_sjj_gui.py::test_agreement_dialog_buttons_fit_even_with_an_old_small_remembered_size
            test_sjj_gui.py::test_the_controls_and_three_console_lines_always_stay_visible
            test_tap_marker.py::test_dragging_and_the_wheel_move_while_stopped"
  if command -v xvfb-run >/dev/null; then
    RUN=(xvfb-run -a); SKIP="$ONLY_WINDOWS"
  else
    echo "xvfb-run not found (sudo apt install xvfb xauth): the window-geometry tests are left out" >&2
    RUN=(); SKIP="$ONLY_WINDOWS $GEOMETRY"
  fi
  DESELECT=''
  for t in $SKIP; do
    DESELECT+="\"--deselect\", \"tests/$t\", "
  done
  sed -i "s#^pytest_add_cli_args = \[#pytest_add_cli_args = [$DESELECT#" pyproject.toml
  # FRESH=1 throws away the results of the previous run (a full, clean run)
  [ "${FRESH:-}" = 1 ] && rm -rf mutants
  # mutmut copies tests/ into mutants/ over the old copy without deleting anything: a test file that was renamed or
  # removed in the repository would keep running there (and fail the clean run), so the copy starts empty
  rm -rf mutants/tests
  # mutmut keeps which tests cover which function between runs; tests added since then would never run for the mutants
  # (they all survive), so the test-to-function map is collected again every time
  rm -f mutants/mutmut-stats.json
  "${RUN[@]}" mutmut run --max-children "$JOBS" "${PATTERNS[@]}"
fi
cd "$WORK"
mutmut results
