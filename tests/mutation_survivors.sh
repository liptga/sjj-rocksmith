#!/usr/bin/env bash
# Show the surviving mutants whose name matches a regex, as short diffs (after tests/run_mutation.sh).
#   tests/mutation_survivors.sh '^sjjrs\.chords\.x__evaluate'
set -uo pipefail
source "${VENV:-$HOME/venv}/bin/activate"
cd "${WORK:-$HOME/sjj-mut}"
mutmut results 2>/dev/null | sed -E 's/^ +//; s/: .*//' | grep -E "$1" | while read -r name; do
  echo "### $name"
  mutmut show "$name" 2>/dev/null | grep -E '^[-+][^-+]'
done
