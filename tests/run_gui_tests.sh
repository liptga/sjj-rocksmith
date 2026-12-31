#!/usr/bin/env bash
# The GUI tests (tests/test_sjj_gui.py, tests/test_tap_marker.py) under Xvfb in WSL / Linux: a virtual display without a
# window manager, so no windows flash up on the desktop, the user's clipboard stays alone and the window-geometry tests
# are exact (a real window manager resizes asynchronously, late under load).
#
#   tests/run_gui_tests.sh            # both test files
#   tests/run_gui_tests.sh -k clip    # extra pytest arguments are passed on
#
# Dies with the list of what to install when something is missing. VENV (default ~/venv) is a virtualenv with
# requirements.txt, mido and pytest.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${VENV:-$HOME/venv}"

missing=()
command -v xvfb-run >/dev/null || missing+=("xvfb xauth")
command -v python3 >/dev/null && python3 -c 'import tkinter' 2>/dev/null || missing+=("python3-tk")
ldconfig -p | grep -q libportaudio || missing+=("libportaudio2")      # the sounddevice package loads it on import
if [ ${#missing[@]} -gt 0 ]; then
  echo "The GUI tests need: ${missing[*]}" >&2
  echo "Install them with:  sudo apt install ${missing[*]}" >&2
  exit 1
fi
if [ ! -f "$VENV/bin/activate" ]; then
  echo "No virtualenv at $VENV (set VENV=...). Create one with:" >&2
  echo "  python3 -m venv $VENV && $VENV/bin/pip install -r $SRC/requirements.txt mido pytest" >&2
  exit 1
fi
source "$VENV/bin/activate"
python -c 'import tkinter' 2>/dev/null || {
  echo "The virtualenv $VENV cannot import tkinter: recreate it from the system python3 after 'sudo apt install python3-tk'." >&2
  exit 1
}

cd "$SRC"
# two tests only work on the Windows desktop (the zoomed window state does not exist in X11's Tk)
export PYTHONDONTWRITEBYTECODE=1
xvfb-run -a python -m pytest -q -p no:cacheprovider tests/test_sjj_gui.py tests/test_tap_marker.py \
  --deselect tests/test_sjj_gui.py::test_save_window_remembers_zoomed_state_without_its_bogus_geometry "$@"
