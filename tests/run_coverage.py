#!/usr/bin/env python3
"""Run the test suite with coverage and enforce the project targets.

    python tests/run_coverage.py [pytest arguments]

The targets live in pyproject.toml ([tool.sjj.coverage]): line coverage >= min_line and branch coverage
>= min_branch, measured over tools/ (the Python code; tools/RsBuild is F#). coverage.py's own --fail-under
mixes lines and branches into one number, so the two are checked separately here.
"""
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def targets():
    cfg = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    c = cfg['tool']['sjj']['coverage']
    return float(c['min_line']), float(c['min_branch'])


def percentages(totals):
    """(line %, branch %) from the 'totals' of coverage.py's JSON report."""
    lines = 100.0 * totals['covered_lines'] / max(1, totals['num_statements'])
    branches = 100.0 * totals['covered_branches'] / max(1, totals['num_branches'])
    return lines, branches


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT).returncode


def sonar_paths(xml):
    """coverage.py writes file names relative to its source folder (`tools`); SonarQube resolves them against the
    project root, so without the prefix it finds none of the files and shows about 0 % coverage."""
    text = xml.read_text(encoding='utf-8')
    text = re.sub(r'(<class [^>]*filename=")(?!tools/)', r'\g<1>tools/', text)
    xml.write_text(re.sub(r'<source>.*?</source>', lambda _: f'<source>{ROOT}</source>', text), encoding='utf-8')


def main(argv):
    min_line, min_branch = targets()
    for stale in ROOT.glob('.coverage*'):
        stale.unlink()
    rc = run([sys.executable, '-m', 'coverage', 'run', '-m', 'pytest', *argv])
    run([sys.executable, '-m', 'coverage', 'combine', '--quiet'])
    run([sys.executable, '-m', 'coverage', 'json', '-q', '-o', 'coverage.json'])
    run([sys.executable, '-m', 'coverage', 'xml', '-q', '-o', 'coverage.xml'])      # for SonarQube
    sonar_paths(ROOT / 'coverage.xml')
    run([sys.executable, '-m', 'coverage', 'report', '--skip-covered'])
    totals = json.loads((ROOT / 'coverage.json').read_text(encoding='utf-8'))['totals']
    lines, branches = percentages(totals)
    print(f'\nline coverage   {lines:5.1f} %  (target {min_line:g} %)')
    print(f'branch coverage {branches:5.1f} %  (target {min_branch:g} %)')
    ok = rc == 0 and lines >= min_line and branches >= min_branch
    print('OK' if ok else 'FAILED: failing tests or coverage below the target')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
