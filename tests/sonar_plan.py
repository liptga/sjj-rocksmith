"""Builds docs/sonar-smells-plan.md from the open code smells of the local SonarQube server, and talks to the server.

    python tests/sonar_plan.py                      # write docs/sonar-smells-plan.md (refuses to overwrite it)
    python tests/sonar_plan.py --force              # regenerate it; the '## Log' section is kept, the ticks are lost
    python tests/sonar_plan.py --show 12            # what an agent needs for step 12: how-to, the step, the Log
    python tests/sonar_plan.py --live 12            # the issues step 12 still has open on the server (right now)
    python tests/sonar_plan.py --rule python:S3776  # the full description of a rule, with examples
    python tests/sonar_plan.py --scan               # run the scanner and wait until the server has the result
    python tests/sonar_plan.py --transition KEY falsepositive "why"    # or: accept / wontfix

The plan is ONE document: the steps run from the important to the unimportant (productive code before test code, then
Sonar's impact HIGH, MEDIUM, LOW, INFO), each step is small enough for an agent with an empty context, and a Log at the
end carries what a step must tell the steps after it. tests/sonar_agents.py works through it with headless Claude Code
agents (see its docstring). Server address and project key come from sonar-project.properties, the token from
$SONAR_TOKEN or the file .sonar-token (both are local and gitignored).
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / 'docs' / 'sonar-smells-plan.md'
KEYS = ROOT / 'data' / 'sonar_plan_keys.json'     # step number -> issue keys of the plan (local, gitignored)
PROPS = ROOT / 'sonar-project.properties'
TESTS_DIR = ROOT / 'tests'
LOG_HEADING = '## Log'

IMPACT_ORDER = ['BLOCKER', 'HIGH', 'MEDIUM', 'LOW', 'INFO']
LEGACY_IMPACT = {'BLOCKER': 'BLOCKER', 'CRITICAL': 'HIGH', 'MAJOR': 'MEDIUM', 'MINOR': 'LOW', 'INFO': 'INFO'}
PHASES = {'A': 'productive code, impact HIGH (and BLOCKER)', 'B': 'productive code, impact MEDIUM',
          'C': 'productive code, impact LOW and INFO', 'D': 'test code'}

# issues per step, files per step (a rule that is not listed: DEFAULT_CAP issues in at most MAX_FILES files)
DEFAULT_CAP, MAX_FILES = 10, 3
CAPS = {'python:S3776': 2, 'java:S3776': 2,            # every function is a small refactoring of its own
        'python:S9073': 40, 'python:S8997': 20}        # mechanical test edits: many per step, any number of files
UNLIMITED_FILES = {'python:S9073', 'python:S8997'}
MAX_RELATED_TESTS = 40

RECIPES = {
    'python:S3776': 'Lower the cognitive complexity to 15 or less WITHOUT changing behaviour: early `return` / `continue` '
                    'guard clauses instead of nesting, extract the inner blocks into well-named private helper functions '
                    '(pass what they need, return what they produce), replace boolean flag juggling by a direct return. '
                    'Keep the public name and signature. Do not move code across modules.',
    'java:S3776': 'Lower the cognitive complexity to 15 or less WITHOUT changing behaviour: guard clauses, extract inner '
                  'blocks into private methods. Keep package-private / public signatures (the tests call them).',
    'python:S3358': 'Replace the nested conditional expression by an `if / elif / else` (assign to a variable) or by a '
                    'small helper function.',
    'java:S3358': 'Replace the nested ternary by an `if / else if / else` or a small private method.',
    'python:S1515': 'The lambda / inner function reads a loop variable late. Bind it at definition time '
                    '(`lambda x=x: ...`, or `functools.partial`) when it is called after the loop moved on; if it is '
                    'called inside the same iteration, still bind it: the behaviour is the same and the issue goes away.',
    'java:S1659': 'One variable declaration per line: split `int a, b;` into `int a;` and `int b;` (keep initialisers).',
    'python:S5778': 'In `with pytest.raises(...)` keep ONLY the one call that is expected to raise: compute the arguments '
                    '(and everything else that could raise) before the `with` block.',
    'java:S5778': 'In `assertThrows` / the try block keep only the one invocation that must throw; compute the '
                  'arguments before.',
    'python:S1481': 'Remove the unused local variable (keep the right-hand side as a statement only when it has a side '
                    'effect); a loop / unpacking target that is not needed becomes `_`.',
    'java:S1481': 'Remove the unused local variable (keep the call when it has a side effect).',
    'python:S1172': 'Remove the unused parameter and fix every caller (grep tools/, tests/, docs/, android/). When the '
                    'signature is imposed from outside (a callback, an override, a protocol, a pytest fixture) keep it and '
                    'resolve the issue on the server instead: `python tests/sonar_plan.py --transition KEY falsepositive '
                    '"why"` (the key comes from `--live`).',
    'java:S1172': 'Remove the unused parameter and fix every caller (also in src/test). When the signature is imposed '
                  '(an interface / listener / override) keep it and resolve the issue on the server (`--transition`).',
    'python:S117': 'Rename the local variable / parameter to snake_case (`[a-z_][a-z0-9_]*`) everywhere in the function; '
                   'for a parameter also every caller that passes it by keyword.',
    'python:S1542': 'Rename the function to snake_case and fix every reference (grep tools/, tests/, docs/, README*).',
    'python:S1845': 'Rename one of the two names so they no longer differ only in capitalisation, and fix every use '
                    '(grep the whole repository, including tests and docs).',
    'java:S1845': 'Rename one of the two names so they no longer differ only in capitalisation, and fix every use '
                  '(src/main and src/test).',
    'python:S1192': 'Define a module-level constant (UPPER_CASE, named for the meaning, not for the text) next to the '
                    'other constants and use it for every occurrence in the file.',
    'java:S1192': 'Define a `private static final String` constant named for the meaning and use it for every '
                  'occurrence in the class.',
    'java:S112': 'Throw a specific exception (`IOException`, `IllegalArgumentException`, `IllegalStateException`, or a '
                 'small custom one) instead of `Exception`; adjust `throws` clauses so it still compiles. Tests that '
                 'catch `Exception` keep working; tests that assert the type need the new one.',
    'python:S112': 'Raise a specific exception (`ValueError`, `RuntimeError`, `OSError`, a small custom class) instead '
                   'of `Exception`; check the callers / tests that catch or assert it.',
    'java:S1186': 'Add a nested comment saying why the method is empty (an intentionally empty callback), or implement it.',
    'python:S1186': 'Add a docstring / comment saying why the body is empty, or implement it.',
    'java:S2925': 'Do not `Thread.sleep` in a test: wait for the condition with a short polling loop with a deadline, or '
                  'let Robolectric run the looper (`shadowOf(Looper.getMainLooper()).idle()`). When the test really '
                  'measures elapsed time and a sleep is the point, resolve the issue on the server with a reason.',
    'java:S1168': 'Return an empty array / collection instead of `null` and check the callers that test for `null`.',
    'python:S3415': 'Assertion arguments: put the expected value and the actual value in the order the file mostly uses '
                    '(Sonar names it in the message).',
    'java:S3415': 'JUnit order is `assertEquals(expected, actual)`: swap the two arguments.',
    'python:S6035': 'Replace the single-character alternation `(a|b|c)` by a character class `[abc]`.',
    'python:S6353': 'Use the shorter regex form Sonar names (`\\d` for `[0-9]`, `+` / `*` / `?` for `{1,}` etc.).',
    'java:S6353': 'Use the shorter regex form Sonar names (`\\d` for `[0-9]`, ...).',
    'python:S7498': 'Write `{}` / `[]` / `()` instead of `dict()` / `list()` / `tuple()` for the empty literal.',
    'python:S7494': 'Use a comprehension (`{x for x in ...}`, `[x for x in ...]`) instead of `set(gen)` / `list(gen)`.',
    'python:S7496': 'Remove the redundant `list(...)` / `set(...)` / `dict(...)` around a literal or comprehension.',
    'python:S7500': 'Replace the copy-only comprehension by `list(x)` / `dict(x)` / `set(x)`.',
    'python:S7504': 'Remove the needless `list(...)` around an iterable you only iterate over.',
    'python:S7517': 'Iterate with `for key, value in d.items()` instead of indexing `d[key]`.',
    'python:S7519': 'Use `dict.fromkeys(keys, value)`.',
    'python:S8513': 'Use `s.startswith((a, b))` / `s.endswith((a, b))` instead of `or`-ing several calls.',
    'python:S8786': 'Rewrite the regular expression so it cannot backtrack non-linearly (no nested / overlapping '
                    'quantifiers; use an anchored, possessive-like form or split it); keep the matches identical.',
    'python:S9084': 'Use a plain `import pytest` and write `pytest.raises` / `pytest.mark...` / `pytest.fixture` at every '
                    'use in the file (no `from pytest import ...`, no `import pytest as ...`).',
    'python:S8997': 'Replace the manual set-up / restore of attributes, environment variables or module state by the '
                    '`monkeypatch` fixture (`monkeypatch.setattr`, `setenv`, `setitem`); the test then takes '
                    '`monkeypatch` as a parameter. Keep what the test checks.',
    'python:S9073': 'Split `assert A and B` into two `assert` statements (keep the message on the right one). Leave '
                    '`or` conditions and single comparisons alone. Do not change what is asserted.',
    'python:S9100': 'A pytest fixture without teardown should `return` its value instead of `yield`ing it.',
    'python:S1066': 'Merge the nested `if` into one condition with `and` (`&&`), keeping the evaluation order.',
    'python:S1871': 'The two branches are identical: merge their conditions (or drop one branch).',
    'java:S1871': 'The two branches are identical: merge their conditions (or drop one branch).',
    'python:S125': 'Delete the commented-out code (keep real explanations).',
    'java:S125': 'Delete the commented-out code (keep real explanations).',
    'python:S3626': 'Remove the redundant `return` / `continue` / `pass`.',
    'python:S1940': 'Write the negated comparison directly (`a != b` instead of `not a == b`).',
    'python:S5727': 'The comparison to `None` is constant: remove it or fix the logic if the check was meant for '
                    'something else (read the code around it first).',
    'python:S107': 'Too many parameters: bundle related ones into a small dataclass / NamedTuple or a dict only if '
                   'that makes callers simpler; otherwise resolve the issue on the server (`--transition`).',
    'python:S108': 'Add a comment saying why the block is empty, or implement it.',
    'java:S108': 'Add a nested comment saying why the block is empty.',
    'java:S1141': 'Move the inner try-catch into a private method.',
    'java:S2143': 'Use `java.time` (Instant, Duration, LocalDate...) instead of `java.util.Date` / `Calendar`; watch '
                  'the minSdk of the app (java.time needs API 26 or desugaring: check android/app/build.gradle).',
    'java:S2479': 'Write the whitespace / control character in the literal as an escape sequence (`\\t`).',
    'java:S3457': 'Fix the format string (matching number of arguments, `%n` instead of `\\n` where it is a format).',
    'python:S3457': 'Fix the format string (matching number of arguments / placeholders).',
    'java:S9142': 'Hoist the expensive preparation (a `Pattern.compile`, a `MessageDigest.getInstance`, ...) out of the '
                  'loop into a local or a static constant.',
    'python:S6729': 'Use `np.nonzero(cond)` instead of `np.where(cond)`.',
    'java:S135': 'Reduce the number of `break` / `continue` statements in the loop to one.',
    'java:S1066': 'Merge the nested `if` into one condition with `&&`.',
    'python:S5843': 'Simplify the regular expression (split it, use named parts / `re.VERBOSE`) without changing '
                    'what it matches.',
    'java:S5843': 'Simplify the regular expression (split it into parts) without changing what it matches.',
}

GENERIC_RECIPE = ('No ready-made recipe: read the rule (`python tests/sonar_plan.py --rule KEY`), fix the code the '
                  'way the rule asks without changing behaviour, and when the rule is wrong for this code resolve '
                  'the issue on the server (`--transition KEY falsepositive "why"`).')


# --- the server -----------------------------------------------------------------------------------------------

def props() -> dict[str, str]:
    out = {}
    if PROPS.exists():
        for ln in PROPS.read_text(encoding='utf-8').splitlines():
            if ln.strip() and not ln.lstrip().startswith('#') and '=' in ln:
                k, _, v = ln.partition('=')
                out[k.strip()] = v.strip()
    return out


def host() -> str:
    return props().get('sonar.host.url', 'http://localhost:9000').rstrip('/')


def project() -> str:
    return props().get('sonar.projectKey', 'sjj-rocksmith')


def token() -> str:
    if t := os.environ.get('SONAR_TOKEN'):
        return t.strip()
    f = ROOT / '.sonar-token'
    if f.exists():
        return f.read_text(encoding='utf-8').strip()
    raise SystemExit('no Sonar token: set SONAR_TOKEN or put it into the file .sonar-token')


def api(path: str, params: dict | None = None, post: bool = False) -> dict:
    url = f'{host()}/api/{path}'
    data = None
    if params:
        q = urllib.parse.urlencode(params, doseq=True)
        if post:
            data = q.encode()
        else:
            url += '?' + q
    req = urllib.request.Request(url, data=data)
    req.add_header('Authorization', 'Basic ' + base64.b64encode(f'{token()}:'.encode()).decode())
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    return json.loads(body) if body else {}


def impact_of(issue: dict) -> str:
    imp = [i['severity'] for i in issue.get('impacts') or []]
    if imp:
        return min(imp, key=lambda s: IMPACT_ORDER.index(s) if s in IMPACT_ORDER else 99)
    return LEGACY_IMPACT.get(issue.get('severity', 'MAJOR'), 'MEDIUM')


def fetch_issues(rules: list[str] | None = None, files: list[str] | None = None,
                 keys: list[str] | None = None) -> list[dict]:
    """The open code smells (rule, file, line, message, impact), optionally of some rules / files only."""
    base = {'componentKeys': project(), 'types': 'CODE_SMELL', 'issueStatuses': 'OPEN,CONFIRMED', 'ps': 500}
    if rules:
        base['rules'] = ','.join(rules)
    if files:
        base['componentKeys'] = ','.join(f'{project()}:{f}' for f in files)
    out, page = [], 1
    for chunk in ([keys[i:i + 300] for i in range(0, len(keys), 300)] if keys else [None]):
        if chunk:
            base = {'issues': ','.join(chunk), 'issueStatuses': 'OPEN,CONFIRMED', 'ps': 500}
        out += _pages(base)
    return out


def _pages(base: dict) -> list[dict]:
    out, page = [], 1
    while True:
        d = api('issues/search', {**base, 'p': page})
        for i in d['issues']:
            out.append({'key': i['key'], 'rule': i['rule'], 'file': i['component'].split(':', 1)[1],
                        'line': i.get('line') or 0, 'message': i['message'], 'impact': impact_of(i)})
        if page * base['ps'] >= d['total'] or not d['issues']:
            return out
        page += 1


def live_issues(step: dict) -> list[dict]:
    """The issues of a plan step that are still open on the server: by the issue keys the plan was generated with,
    or (no key file) by rule and files, which also catches the issues of other steps in the same files."""
    keys = json.loads(KEYS.read_text(encoding='utf-8')).get(str(step['no'])) if KEYS.exists() else None
    if keys:
        return fetch_issues(keys=keys)
    return fetch_issues([step['rule']], step['files'])


def rule_info(key: str) -> dict:
    return api('rules/show', {'key': key})['rule']


def strip_html(s: str) -> str:
    s = re.sub(r'<(br|/p|/li|/h\d|/pre)[^>]*>', '\n', s)
    s = re.sub(r'<li[^>]*>', '- ', s)
    return re.sub(r'\n{3,}', '\n\n', html.unescape(re.sub(r'<[^>]+>', '', s))).strip()


def rule_text(key: str) -> str:
    r = rule_info(key)
    parts = [f'{key}: {r["name"]}']
    if r.get('htmlDesc'):
        parts.append(strip_html(r['htmlDesc']))
    for sec in r.get('descriptionSections') or []:
        parts.append(f'[{sec["key"]}]\n' + strip_html(sec['content']))
    return '\n\n'.join(parts)


def scan(timeout: int = 600) -> None:
    """Runs the scanner (it reads sonar-project.properties) and waits until the server has processed the report."""
    if not PROPS.exists():
        raise SystemExit('sonar-project.properties is missing (what it holds: "Local setup" in this script)')
    npx = shutil.which('npx')
    if not npx:
        raise SystemExit('npx not found: install Node.js (the scanner is run with `npx @sonar/scan`)')
    env = dict(os.environ, SONAR_TOKEN=token())
    r = subprocess.run([npx, '--yes', '@sonar/scan'], cwd=ROOT, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode:
        raise SystemExit('the Sonar scan failed:\n' + (r.stdout + r.stderr)[-1500:])
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = api('ce/component', {'component': project()})
        cur = d.get('current') or {}
        if not d.get('queue') and cur.get('status') in ('SUCCESS', 'FAILED', 'CANCELED'):
            if cur['status'] != 'SUCCESS':
                raise SystemExit(f'the server could not process the report: {cur["status"]}')
            return
        time.sleep(3)
    raise SystemExit('the server did not finish processing the report in time')


# --- grouping the issues into steps ---------------------------------------------------------------------------

def is_test_file(path: str) -> bool:
    return path.startswith('tests/') or '/src/test/' in path


def phase_of(issue: dict) -> str:
    if is_test_file(issue['file']):
        return 'D'
    return {'BLOCKER': 'A', 'HIGH': 'A', 'MEDIUM': 'B'}.get(issue['impact'], 'C')


def build_steps(issues: list[dict]) -> list[dict]:
    """Steps in the order of the plan: phase, impact, rule, file, line. A step has one rule, a few files."""
    order = sorted(issues, key=lambda i: (phase_of(i), IMPACT_ORDER.index(i['impact']), i['rule'], i['file'], i['line']))
    steps: list[dict] = []
    for i in order:
        cur = steps[-1] if steps else None
        cap = CAPS.get(i['rule'], DEFAULT_CAP)
        fits = (cur and cur['phase'] == phase_of(i) and cur['impact'] == i['impact'] and cur['rule'] == i['rule']
                and len(cur['issues']) < cap
                and (i['file'] in cur['files'] or i['rule'] in UNLIMITED_FILES or len(cur['files']) < MAX_FILES))
        if not fits:
            cur = {'no': len(steps) + 1, 'phase': phase_of(i), 'impact': i['impact'], 'rule': i['rule'],
                   'files': [], 'issues': []}
            steps.append(cur)
        if i['file'] not in cur['files']:
            cur['files'].append(i['file'])
        cur['issues'].append(i)
    return steps


def related_tests(files: list[str], all_tests: list[Path] | None = None) -> list[str]:
    """The Python test files that import a module of the step (or carry its name), or the test file itself."""
    tests = all_tests if all_tests is not None else sorted(TESTS_DIR.glob('test_*.py'))
    out: set[str] = set()
    for f in files:
        if f.endswith('conftest.py'):
            continue  # holds no tests, but affects all of them: no related subset
        if f.startswith('tests/'):
            out.add(f)
            continue
        stem = re.escape(Path(f).stem)
        pat = re.compile(rf'(?m)^[ \t]*(?:from[ \t]+(?:sjjrs\.)?{stem}\b|import[ \t]+(?:sjjrs\.)?{stem}\b'
                         rf'|from[ \t]+sjjrs[ \t]+import[ \t]+[^\n]*\b{stem}\b)')
        for t in tests:
            if stem in t.stem or pat.search(t.read_text(encoding='utf-8', errors='replace')):
                out.add(f'tests/{t.name}')
    return sorted(out)


def full_suite_command() -> str:
    """The whole suite in parallel (about a minute) and without the tests that open windows: those must never run on the
    Windows desktop (they run under Xvfb, see tests/run_mutation.sh)."""
    window_tests = sorted(p.name for p in TESTS_DIR.glob('test_*.py')
                          if re.search(r'sjj_gui|packageedit|tap_marker|tap_calib', p.name))
    return ('python -m pytest -q -x -m "not network and not slow" -n 4 '
            + ' '.join(f'--ignore=tests/{n}' for n in window_tests))


def verify_command(step: dict, all_tests: list[Path] | None = None) -> str:
    files = step['files']
    if files[0].endswith('.java'):
        return 'cd android && ./gradlew testDebugUnitTest'
    tests = related_tests(files, all_tests)
    if not tests or len(tests) > MAX_RELATED_TESTS:
        return full_suite_command()
    return 'python -m pytest -q -x ' + ' '.join(tests)


# --- the document ---------------------------------------------------------------------------------------------

HEAD = """# Sonar code smells: fix plan

Generated by `python tests/sonar_plan.py` from the open code smells of the local SonarQube server on {date}
(project `{project}`). {n} issues in {k} steps: {prod} in productive code (`tools/`, `android/app/src/main`) and
{test} in test code. The steps run from the important to the unimportant: phase A (productive code, impact HIGH), B (MEDIUM),
C (LOW / INFO), then D (test code, which is last on purpose: it is the safety net of all the other phases).

Every step is written so that it can be done with an empty context from this document alone. After every step there is
one commit. The Log at the end of the document is how a step tells the steps after it what they must know.

Driver: `python tests/sonar_agents.py --next 4` works through the unticked steps with headless Claude Code agents
(one fresh agent per step, see the docstring of `tests/sonar_agents.py`); by hand, do the steps in order.

## Baseline (when the plan was generated)

- Sonar: {smells} code smells open. The server reports no bugs, vulnerabilities or security hotspots; this plan covers only the code smells.
- `python -m pytest` has 3 tests that fail without any relation to this work (two real-data checks on song 141 whose
  jw.org text changed, `tests/test_integration_score.py`, and the window-size test
  `tests/test_sjj_gui.py::test_the_controls_and_three_console_lines_always_stay_visible`). A step is not blamed for them.
- Python coverage 99 %, Android 99 % (JaCoCo): refactorings are protected by a dense test suite, including the
  `tests/test_mutation_*.py` files that pin exact behaviour. Do not weaken or delete a test to make a step pass.

## How to do a step

1. Read this whole section, the **Log** at the end (what the earlier steps found: renamed functions, new helpers,
   traps) and your step: `python tests/sonar_plan.py --show N` prints exactly these three (the document is too long to
   read as a whole). `CLAUDE.md` applies (code, comments, docs in English).
2. For each issue of the step find the code. The line numbers in the step are those of the generation time; earlier steps
   move lines, so locate the issue by its message and the surrounding code, or ask the server what is open right now:
   `python tests/sonar_plan.py --live N` (prints `file:line  message  [issue key]`). An issue that is not listed there
   any more is already fixed: skip it.
3. Fix the issue the way the step's **Recipe** says. Read the full rule with `python tests/sonar_plan.py --rule KEY` when the
   recipe is not enough. Fix the cause in the code, never silence it: no `# NOSONAR`, no `noqa`, no disabling a rule.
4. Behaviour must not change (this is a clean-up plan). When a name or signature changes, grep the whole repository for the
   old name (`tools/`, `tests/`, `android/`, `docs/`, `README*.md`, `.claude/skills/`, `CLAUDE.md`) and fix every use. In the
   test phase D only the tests change, never the code under test.
5. When an issue cannot or should not be fixed (the rule is wrong for this code, the signature is imposed from outside),
   resolve it on the server: `python tests/sonar_plan.py --transition KEY falsepositive "reason"` (or `accept` for a
   deliberate trade-off). Write each such decision into the step's Outcome.
6. Verify with the step's **Verify** command (only the tests that touch the changed files; the full suites run at the end
   of a phase). Android: `cd android && ./gradlew testDebugUnitTest` (set `ANDROID_HOME` to the SDK if Gradle cannot find
   it; the Windows default is `%LOCALAPPDATA%\\Android\\Sdk`). All of it must pass, except the baseline failures above.
7. Write the Outcome of the step (what changed, anything left and why), tick the step in the list, add to the **Log** what
   the following steps must take into account (only that: a renamed function, a new shared helper, a trap, a
   decision). No log entry is needed when nothing of it concerns a later step.
8. Commit all changes with the message `Sonar step N: <one line>` (the driver does steps 6 and 8 by itself).

After a few steps the server is scanned again (`python tests/sonar_plan.py --scan`, about two minutes) so that the fixed
issues close; the driver does that after every batch and gives an agent the issues that are still open in its files.

Local setup (nothing of it is committed): `sonar-project.properties` with `sonar.projectKey`, `sonar.host.url`,
`sonar.sources=tools,android/app/src/main`, `sonar.tests=tests,android/app/src/test`, the coverage report paths
(`coverage.xml`, `android/app/build/reports/jacoco/coverageReport/coverageReport.xml`), and the token in `.sonar-token`.

## Phases

{phases}

## Steps

{index}

{steps}
{log}"""


def render_step(s: dict, rules: dict[str, str], all_tests: list[Path] | None = None) -> str:
    key = s['rule']
    n = len(s['issues'])
    files = ', '.join(f'`{f}`' for f in s['files'])
    lines = [f'<a id="step-{s["no"]}"></a>', f'### Step {s["no"]}: `{key}` in {files} ({n} issue{"s" if n > 1 else ""})', '',
             f'- Phase {s["phase"]} ({PHASES[s["phase"]]}), impact {s["impact"]}',
             f'- Rule: {rules.get(key, key)}',
             f'- Scope: `{key}` in {files}',
             f'- Verify: `{verify_command(s, all_tests)}`',
             f'- Recipe: {RECIPES.get(key) or GENERIC_RECIPE}', '',
             'Issues when the plan was generated (the lines move; see "How to do a step", 2):', '',
             '| file | line | message |', '|---|---|---|']
    for i in s['issues']:
        lines.append(f'| `{i["file"]}` | {i["line"]} | {i["message"].replace("|", "/")} |')
    lines += ['', '#### Outcome', '', '_(the step writes here what it changed, what is left and why)_', '']
    return '\n'.join(lines)


def render(issues: list[dict], rules: dict[str, str], old_log: str | None = None, all_tests: list[Path] | None = None) -> str:
    steps = build_steps(issues)
    index = '\n'.join(
        f'- [ ] [Step {s["no"]}](#step-{s["no"]}) `{s["rule"]}` in {", ".join(f"`{f}`" for f in s["files"])}: '
        f'{len(s["issues"])} issue(s), phase {s["phase"]}' for s in steps)
    per_phase = {p: [s for s in steps if s['phase'] == p] for p in PHASES}
    phases = '\n'.join(
        f'- **{p}** {PHASES[p]}: ' + (f'steps {ss[0]["no"]}-{ss[-1]["no"]}, {sum(len(s["issues"]) for s in ss)} issues'
                                      if ss else 'nothing')
        for p, ss in per_phase.items())
    log = old_log or (f'{LOG_HEADING}\n\n'
                      'One bullet per step that has something to tell the later steps: `- Step N: ...`. '
                      'Newest at the bottom.\n\n- Step 0 (plan): nothing yet.\n')
    test = sum(len(s['issues']) for s in per_phase['D'])
    return HEAD.format(date=time.strftime('%Y-%m-%d'), project=project(), n=len(issues), k=len(steps),
                       prod=len(issues) - test, test=test, smells=len(issues), phases=phases, index=index,
                       steps='\n'.join(render_step(s, rules, all_tests) for s in steps), log=log)


def show(no: int, text: str | None = None) -> str:
    """How to do a step + step `no` + the Log: all that an agent with an empty context has to read."""
    text = PLAN.read_text(encoding='utf-8') if text is None else text
    a, b = text.find('## How to do a step'), text.find('## Phases')
    block = next((x for x in re.split(r'(?m)^(?=<a id="step-\d+"></a>)', text) if x.startswith(f'<a id="step-{no}"></a>')), None)
    if block is None or a < 0 or b < 0:
        raise SystemExit(f'no step {no} in {PLAN}')
    block = block.split('\n' + LOG_HEADING)[0].rstrip() + '\n'
    return text[a:b].rstrip() + '\n\n' + block + '\n' + (log_section(text) or '')


def log_section(text: str) -> str | None:
    i = text.find('\n' + LOG_HEADING)
    return text[i + 1:] if i >= 0 else None


# --- reading the plan (used by sonar_agents.py) ---------------------------------------------------------------

INDEX_LINE = re.compile(r'^- \[(?P<done>[ x])\] \[Step (?P<no>\d+)\]')


def plan_steps(text: str | None = None) -> list[dict]:
    """The steps of the document: number, ticked, rule, files, verify command."""
    text = PLAN.read_text(encoding='utf-8') if text is None else text
    done = {int(m['no']): m['done'] == 'x' for ln in text.splitlines() if (m := INDEX_LINE.match(ln))}
    out = []
    for block in re.split(r'(?m)^(?=<a id="step-\d+"></a>)', text):
        m = re.match(r'<a id="step-(\d+)"></a>', block)
        if not m:
            continue
        no = int(m[1])
        scope = re.search(r'^- Scope: `([^`]+)` in (.+)$', block, re.M)
        verify = re.search(r'^- Verify: `([^`]+)`', block, re.M)
        out.append({'no': no, 'done': done.get(no, False), 'rule': scope[1], 'files': re.findall(r'`([^`]+)`', scope[2]),
                    'verify': verify[1]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--force', action='store_true', help='overwrite the plan (the Log is kept, the ticks are lost)')
    ap.add_argument('--show', type=int, metavar='N', help='print how-to + step N + the Log (what an agent reads)')
    ap.add_argument('--live', type=int, metavar='N', help='the issues step N has open on the server now')
    ap.add_argument('--rule', metavar='KEY', help='print the description of a rule')
    ap.add_argument('--scan', action='store_true', help='run the scanner and wait for the server')
    ap.add_argument('--transition', nargs=3, metavar=('KEY', 'STATE', 'COMMENT'),
                    help='resolve an issue: falsepositive / wontfix / accept, with a comment')
    a = ap.parse_args(argv)
    if a.rule:
        print(rule_text(a.rule))
        return 0
    if a.scan:
        scan()
        print('scanned')
        return 0
    if a.transition:
        key, state, comment = a.transition
        api('issues/add_comment', {'issue': key, 'text': comment}, post=True)
        d = api('issues/do_transition', {'issue': key, 'transition': state}, post=True)
        print(d['issue']['rule'], d['issue'].get('issueStatus'))
        return 0
    if a.show:
        print(show(a.show))
        return 0
    if a.live:
        st = next((s for s in plan_steps() if s['no'] == a.live), None)
        if not st:
            raise SystemExit(f'no step {a.live} in {PLAN}')
        for i in sorted(live_issues(st), key=lambda i: (i['file'], i['line'])):
            print(f'{i["file"]}:{i["line"]}  {i["message"]}  [{i["key"]}]')
        return 0
    old_log = None
    if PLAN.exists():
        if not a.force:
            raise SystemExit(f'{PLAN} exists: --force regenerates it (the Log is kept, the ticks are lost)')
        old_log = log_section(PLAN.read_text(encoding='utf-8'))
    issues = fetch_issues()
    rules = {k: f'{rule_info(k)["name"]}' for k in sorted({i['rule'] for i in issues})}
    PLAN.write_text(render(issues, rules, old_log), encoding='utf-8')
    KEYS.parent.mkdir(exist_ok=True)
    KEYS.write_text(json.dumps({str(s['no']): [i['key'] for i in s['issues']] for s in build_steps(issues)}), encoding='utf-8')
    print(f'{PLAN.relative_to(ROOT)}: {len(issues)} issues, {len(build_steps(issues))} steps')
    return 0


if __name__ == '__main__':
    sys.exit(main())
