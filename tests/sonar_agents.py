"""Work through the steps of docs/sonar-smells-plan.md with headless Claude Code agents, one fresh context per step.

    python tests/sonar_agents.py 12 15-17          # these steps (a-b: the steps a..b, one agent each)
    python tests/sonar_agents.py --next 8          # the next 8 unticked steps of the plan
    python tests/sonar_agents.py --next 8 --dry-run   # only print the prompts and the verify commands
    python tests/sonar_agents.py --status / --report  # progress / cost of the runs so far

For every step: a fresh agent reads `python tests/sonar_plan.py --show N` (how to do a step, the step, the Log) and fixes
the issues of the step; then THIS script runs the step's Verify command (the tests that touch the changed files). When
it fails, the same agent session is resumed with the failure (up to --retries times). A passing step is ticked in the
plan and committed (one commit per step, `Sonar step N: ...`). The agents never commit, never scan and never run the
full test suites.

After every batch of --per-run steps the script scans the project again (python tests/sonar_plan.py --scan, a couple of
minutes) and looks up what is still open of the batch's issues. The agent of such a step is resumed with those issues
(up to --reruns rounds, each followed by a verify, a commit and a scan); what is still open after that is only
reported (resolve it with `python tests/sonar_plan.py --transition ...` or fix it by hand).

Each claude call is logged as one JSON line (cost, tokens, turns) to data/sonar_agents.jsonl.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sonar_plan as SP  # noqa: E402

ROOT = SP.ROOT
PLAN = SP.PLAN
LOG = ROOT / 'data' / 'sonar_agents.jsonl'
LOGDIR = ROOT / 'data' / 'sonar_agents'

# tests that fail for reasons unrelated to this work (see "Baseline" in the plan): not held against a step
BASELINE_FAILS: list[str] = []      # tests that fail before any step (none at present)

ALLOWED = ['Read', 'Edit', 'Write', 'Glob', 'Grep',
           'Bash(python:*)', 'Bash(python -m pytest:*)', 'Bash(git diff:*)', 'Bash(git status:*)', 'Bash(git log:*)',
           'Bash(git grep:*)', 'Bash(grep:*)', 'Bash(sed -n:*)', 'Bash(ls:*)', 'Bash(head:*)', 'Bash(tail:*)',
           'Bash(cat:*)', 'Bash(wc:*)', 'Bash(cd android && ./gradlew:*)', 'Bash(./gradlew:*)']
DISALLOWED = ['Bash(python -m pytest:*sjj_gui*)', 'Bash(python -m pytest:*packageedit*)', 'Bash(python -m pytest:*tap_marker*)',
              'Bash(python -m pytest:*tap_calib*)', 'Agent', 'WebSearch', 'WebFetch', 'PowerShell', 'Bash(git commit:*)', 'Bash(git add:*)',
              'Bash(git push:*)', 'Bash(git reset:*)', 'Bash(git checkout:*)', 'Bash(git stash:*)']
CO_AUTHOR = {'sonnet': 'Claude Sonnet 5.5', 'opus': 'Claude Opus 5.5', 'haiku': 'Claude Haiku 5.5'}

FIRST = """You are doing step {no} of docs/sonar-smells-plan.md (a plan that fixes SonarQube code smells one small step at a
time; fresh context; CLAUDE.md applies). First run `python tests/sonar_plan.py --show {no}`: it prints "How to do a step",
your step and the Log of the earlier steps. Follow it, with these changes:
- Do NOT commit, do NOT run the Sonar scan, do NOT run the full test suites, and do NOT tick the step: the driver runs the
  step's Verify command after you (you may run it yourself, it is short), ticks the step and commits. When it fails you
  are resumed with its output.
- Work only on the issues of your step. Do not edit the other steps of the plan.
- Behaviour must not change. Never silence an issue with NOSONAR / noqa and never weaken or delete a test.
- Write the Outcome of your step in docs/sonar-smells-plan.md (replace the placeholder: what you changed, what is left and
  why, every issue you resolved on the server with `--transition`). Add a bullet `- Step {no}: ...` to the Log at the end
  of that file ONLY when a later step must know something (a renamed function, a new shared helper, a trap).
- Never run the test files that open windows yourself (`tests/test_sjj_gui*.py`, `test_packageedit*.py`, `test_tap_marker*.py`,
  `test_tap_calibration.py`): they would appear on the user's Windows desktop. The driver runs them under Xvfb after you.
- Keep tool output short.
End your answer with a single line `SUMMARY: <one sentence in English>`."""

VERIFY_FAILED = """The Verify command of step {no} failed (`{cmd}`, exit {rc}). The end of its output:

{out}

Fix the cause (the failing tests were green before your change, except the baseline failures of the plan, which the driver
already deselects) and keep the rules of the step. Do not commit. Update the Outcome if the change differs from it.
End your answer with a single line `SUMMARY: <one sentence in English>`."""

STILL_OPEN = """The server was scanned again. Of the issues of step {no} these are still open ({n}):

{issues}

Fix them (the line numbers are current), or resolve the ones that are really false positives / deliberate with
`python tests/sonar_plan.py --transition KEY falsepositive "reason"` and note it in the Outcome. Same rules as before:
no commit, no scan, behaviour unchanged. {more}
End your answer with a single line `SUMMARY: <one sentence in English>`."""


# --- steps ----------------------------------------------------------------------------------------------------

def steps_by_no() -> dict[int, dict]:
    return {s['no']: s for s in SP.plan_steps()}


def parse_numbers(args: list[str], all_steps: dict[int, dict]) -> list[int]:
    out = []
    for a in args:
        lo, _, hi = a.partition('-')
        for n in range(int(lo), int(hi or lo) + 1):
            if n not in all_steps:
                raise SystemExit(f'no step {n} in the plan')
            if all_steps[n]['done']:
                print(f'step {n}: already ticked, skipped')
            else:
                out.append(n)
    return out


def next_steps(n: int, all_steps: dict[int, dict]) -> list[int]:
    return [no for no, s in all_steps.items() if not s['done']][:n]


def check_plan():
    """An agent edits the plan (Outcome, Log): stop when it broke the structure (a step block the driver cannot read)."""
    text = PLAN.read_text(encoding='utf-8')
    fixed = re.sub(r'<a id="step-(\d+)"\s*</a>', r'<a id="step-\1"></a>', text)     # agents drop the ">" now and then
    if fixed != text:
        PLAN.write_text(fixed, encoding='utf-8')
        text = fixed
    listed = len(re.findall(r'(?m)^- \[[ x]\] \[Step \d+\]', text))
    if len(SP.plan_steps(text)) != listed or text.count('<a id="step-') != listed or SP.LOG_HEADING not in text:
        raise SystemExit('the plan document is damaged by the last agent (a step list line, an anchor or the Log was '
                         'changed): see git diff docs/sonar-smells-plan.md; the work is left uncommitted')


def set_tick(no: int, done: bool):
    text = PLAN.read_text(encoding='utf-8')
    a, b = ('[ ]', '[x]') if done else ('[x]', '[ ]')
    text, n = re.subn(rf'(?m)^- \{a} (\[Step {no}\]\()', rf'- {b} \1', text)
    if n != 1:
        raise SystemExit(f'step {no}: the list line of the plan was not found')
    PLAN.write_text(text, encoding='utf-8')


# --- verify ---------------------------------------------------------------------------------------------------

def gradlew() -> str:
    return str(ROOT / 'android' / ('gradlew.bat' if os.name == 'nt' else 'gradlew'))


def verify_argv(cmd: str) -> tuple[list[str], Path, dict]:
    """The command of a step's Verify line as an argument list, its working directory and environment."""
    env = dict(os.environ)
    if 'gradlew' in cmd:
        sdk = Path(os.environ.get('LOCALAPPDATA', '')) / 'Android' / 'Sdk'     # Android Studio's default location
        if not env.get('ANDROID_HOME') and not env.get('ANDROID_SDK_ROOT') and sdk.is_dir():
            env['ANDROID_HOME'] = str(sdk)
        return [gradlew(), 'testDebugUnitTest'], ROOT / 'android', env
    argv = shlex.split(cmd)
    if argv[0] == 'python':
        argv[0] = sys.executable
    for t in BASELINE_FAILS:
        argv += ['--deselect', t]
    return argv, ROOT, env


WINDOW_TESTS = re.compile(r'(sjj_gui|packageedit|tap_marker|tap_calib)[^/\\]*\.py')   # tests that open real windows
WSL_VENV = '~/venv'                                      # the Linux virtualenv of tests/run_mutation.sh
WSL_ONLY_WINDOWS = ['test_make_release.py::test_release_files_of_the_real_repository',      # as in run_mutation.sh
                    'test_make_release.py::test_pages_of_the_real_repository',
                    'test_listening_guide.py::test_the_release_does_not_ship_the_tool',
                    'test_gitignore_text.py::test_cached_song_text_is_gitignored',
                    'test_webtext.py::test_cache_file_is_gitignored',
                    'test_sjj_gui.py::test_save_window_remembers_zoomed_state_without_its_bogus_geometry']


def split_window_tests(argv: list[str]) -> tuple[list[str], list[str]]:
    """(the Windows part of a pytest argv, the test files that open windows). Window tests must never run on the Windows
    desktop: they are taken out of the argument list (named files and `--ignore=` entries alike) and run under Xvfb."""
    if 'pytest' not in argv:
        return argv, []
    keep, windows = [], []
    for a in argv:
        m = WINDOW_TESTS.search(a)
        if m and (a.startswith('--ignore=') or a.startswith('tests/') or a.startswith('tests\\')):
            f = 'tests/' + Path(a.split('=', 1)[-1]).name
            if f not in windows:
                windows.append(f)
            if not a.startswith('--ignore='):
                continue
        keep.append(a)
    return keep, windows


def wsl_window_argv(windows: list[str]) -> list[str]:
    """The pytest run of the window tests in WSL under xvfb-run (the repository is read in place through /mnt/c)."""
    drive = ROOT.drive.rstrip(':').lower()
    root = f'/mnt/{drive}/' + ROOT.as_posix().split(':/', 1)[-1]
    deselect = ' '.join(f'--deselect tests/{t}' for t in WSL_ONLY_WINDOWS)
    script = (f'source {WSL_VENV}/bin/activate && cd "{root}" && PYTHONDONTWRITEBYTECODE=1 xvfb-run -a '
              f'python -m pytest -q -x -p no:cacheprovider {deselect} {" ".join(windows)}')
    return ['wsl', '-e', 'bash', '-lc', script]


def run_verify(step: dict, tag: str) -> tuple[int, str]:
    argv, cwd, env = verify_argv(step['verify'])
    argv, windows = split_window_tests(argv)
    LOGDIR.mkdir(parents=True, exist_ok=True)
    log = LOGDIR / f'step_{step["no"]:03d}_{tag}.log'
    runs = [(argv, cwd, env)]
    if windows:
        runs.append((wsl_window_argv(windows), ROOT, env))
    rc = 0
    with log.open('w', encoding='utf-8') as f:
        for a, c, e in runs:
            if a is argv and not [x for x in a[3:] if not x.startswith('-')] and windows and 'pytest' in a and \
                    not any(x.startswith('--ignore=') or x == '-m' for x in a):
                continue                          # only window tests were named: nothing left for Windows
            f.write('$ ' + ' '.join(a)[:300] + '\n')
            f.flush()
            r = subprocess.run(a, cwd=c, env=e, stdout=f, stderr=subprocess.STDOUT, timeout=3600).returncode
            rc = rc or r
            if rc:
                break
    text = log.read_text(encoding='utf-8', errors='replace')
    return rc, '\n'.join(text.splitlines()[-60:])[-5000:]


# --- claude ---------------------------------------------------------------------------------------------------

def claude_exe() -> str:
    if exe := os.environ.get('CLAUDE_EXE') or shutil.which('claude'):
        return exe
    found = sorted(glob.glob(str(Path.home() / '.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*')),
                   key=os.path.getmtime)
    if not found:
        raise SystemExit('claude CLI not found: put it on PATH or set CLAUDE_EXE')
    return found[-1]


def summary(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.startswith('SUMMARY:')]
    return lines[-1][8:].strip() if lines else text.strip().splitlines()[-1][:200] if text.strip() else ''


RETRIES = 5                                  # claude calls that fail with a transient error (Cloudflare, overload, network)
TRANSIENT = ('Cloudflare', 'Failed to authenticate', 'overloaded', 'rate limit', 'timed out', 'ECONNRESET', '502', '503',
             '529')


def transient(text: str) -> bool:
    return any(t.lower() in text.lower() for t in TRANSIENT)


def claude(prompt: str, a, no: int, phase: str, session: str | None = None) -> dict:
    cmd = [claude_exe(), '-p', '--model', a.model, '--output-format', 'json', '--permission-mode', 'acceptEdits',
           '--max-budget-usd', str(a.budget), '--allowedTools', *ALLOWED, '--disallowedTools', *DISALLOWED]
    if a.effort:
        cmd += ['--effort', a.effort]
    if session:
        cmd += ['--resume', session]
    t0 = time.time()
    # the prompt goes on stdin: a long issue list as an argument would break the 32K Windows command-line limit
    for attempt in range(1, RETRIES + 1):
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', input=prompt)
        try:
            res = json.loads(p.stdout)
        except json.JSONDecodeError:
            res = {'is_error': True, 'result': (p.stdout + p.stderr)[-2000:]}
        if not res.get('is_error') or attempt == RETRIES or not transient(res.get('result') or ''):
            break
        wait = 60 * attempt
        print(f'  transient error ({(res.get("result") or "")[:80]!r}), retrying in {wait} s', flush=True)
        time.sleep(wait)
    rec = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'step': no, 'phase': phase, 'model': a.model,
           'seconds': round(time.time() - t0), 'cost_usd': res.get('total_cost_usd'), 'turns': res.get('num_turns'),
           'usage': res.get('usage'), 'session': res.get('session_id'), 'error': res.get('is_error'),
           'summary': summary(res.get('result') or '')}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(f'  {phase:7} step {no}: ${rec["cost_usd"] or 0:.2f}, {rec["turns"]} turns, {rec["seconds"]} s'
          f'{"  ERROR" if rec["error"] else ""} - {rec["summary"]}', flush=True)
    if rec['error']:
        # a usage limit, a budget stop or a crash: the edits may be half done, so nothing is committed
        raise SystemExit(f'claude call failed ({(res.get("result") or "")[-300:]!r}); the work is left uncommitted '
                         'for review (git diff), the step stays unticked')
    return rec


# --- git ------------------------------------------------------------------------------------------------------

def commit(title: str, body: str, model: str) -> bool:
    subprocess.run(['git', 'add', '-A', '--', '.', ':!dist'], cwd=ROOT, check=True)
    if subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=ROOT).returncode == 0:
        print('  nothing to commit')
        return False
    msg = f'{title}\n\n{body}\n\nCo-Authored-By: {CO_AUTHOR.get(model, model)} <noreply@anthropic.com>\n'
    subprocess.run(['git', 'commit', '-q', '-F', '-'], cwd=ROOT, input=msg, text=True, encoding='utf-8', check=True)
    print('  committed: ' + subprocess.run(['git', 'log', '--oneline', '-1'], cwd=ROOT, capture_output=True,
                                           text=True).stdout.strip(), flush=True)
    return True


# --- one step, one batch --------------------------------------------------------------------------------------

def verified(step: dict, a, session: str, tag: str) -> dict:
    """Runs the Verify command; on a failure resumes the agent (up to --retries times). Returns the last record."""
    rec = {'session': session, 'summary': ''}
    for attempt in range(a.retries + 1):
        rc, out = run_verify(step, f'{tag}{attempt}')
        print(f'  verify  step {step["no"]}: {"ok" if rc == 0 else "FAILED"} ({step["verify"][:90]})', flush=True)
        if rc == 0:
            return rec
        if attempt == a.retries:
            raise SystemExit(f'step {step["no"]}: the Verify command still fails after {a.retries} retries; the work is '
                             f'left uncommitted (git diff), see {LOGDIR}')
        rec = claude(VERIFY_FAILED.format(no=step['no'], cmd=step['verify'], rc=rc, out=out), a, step['no'],
                     f'fix{attempt + 1}', rec['session'])
    return rec


def do_step(step: dict, a) -> str:
    rec = claude(FIRST.format(no=step['no']), a, step['no'], 'write')
    last = verified(step, a, rec['session'], 'v')
    check_plan()
    set_tick(step['no'], True)
    commit(f'Sonar step {step["no"]}: {last["summary"] or rec["summary"]}',
           f'Step {step["no"]} of docs/sonar-smells-plan.md: {step["rule"]} in {", ".join(step["files"])}.\n'
           f'{rec["summary"]}', a.model)
    return rec['session']


def remaining(step: dict) -> list[dict]:
    return sorted(SP.live_issues(step), key=lambda i: (i['file'], i['line']))


def follow_up(batch: list[dict], sessions: dict[int, str], a):
    """Scan, and give the agent of every step that still has open issues another round (up to --reruns)."""
    for r in range(1, a.reruns + 2):
        print(f'  scanning ({r})...', flush=True)
        SP.scan()
        left = {s['no']: remaining(s) for s in batch}
        print('  open after the scan: ' + ', '.join(f'step {n}: {len(v)}' for n, v in left.items()), flush=True)
        todo = [s for s in batch if left[s['no']]]
        if not todo:
            return
        if r > a.reruns:
            for s in todo:
                print(f'  step {s["no"]}: {len(left[s["no"]])} issue(s) stay open:')
                for i in left[s['no']]:
                    print(f'    {i["file"]}:{i["line"]}  {i["message"]}  [{i["key"]}]')
            return
        for s in todo:
            lines = '\n'.join(f'- {i["file"]}:{i["line"]}  {i["message"]}  [key {i["key"]}]' for i in left[s['no']])
            more = 'Another scan follows after you.' if r < a.reruns else 'This is the last round.'
            rec = claude(STILL_OPEN.format(no=s['no'], n=len(left[s['no']]), issues=lines, more=more), a, s['no'],
                         f'again{r}', sessions[s['no']])
            sessions[s['no']] = rec['session']
            last = verified(s, a, rec['session'], f'a{r}_')
            commit(f'Sonar step {s["no"]}: follow-up {r}', last['summary'] or rec['summary'], a.model)


def last_session(no: int) -> str | None:
    return next((r['session'] for r in reversed(records()) if r['step'] == no and r['session'] and not r['error']), None)


def fix_open(numbers: list[int], all_steps: dict[int, dict], a):
    """Steps that were committed but still have open issues (e.g. a follow-up call failed): another agent round each,
    in the step's last session when it is known, then a scan."""
    batch = [all_steps[n] for n in numbers]
    sessions = {}
    for s in batch:
        left = remaining(s)
        if not left:
            print(f'step {s["no"]}: nothing open')
            continue
        lines = '\n'.join(f'- {i["file"]}:{i["line"]}  {i["message"]}  [key {i["key"]}]' for i in left)
        prompt = STILL_OPEN.format(no=s['no'], n=len(left), issues=lines, more='A scan follows after you.')
        session = last_session(s['no'])
        if not session:                      # no session to resume: a fresh agent needs the rules of a first call
            prompt = FIRST.format(no=s['no']) + '\n\nThe step was done before; only this is left.\n\n' + prompt
        if a.dry_run:
            print(f'--- step {s["no"]} (session {session})\n{prompt}\n')
            continue
        rec = claude(prompt, a, s['no'], 'reopen', session)
        sessions[s['no']] = rec['session']
        last = verified(s, a, rec['session'], 'o')
        check_plan()
        commit(f'Sonar step {s["no"]}: remaining issues', last['summary'] or rec['summary'], a.model)
    if sessions and not a.no_scan:
        follow_up([s for s in batch if s['no'] in sessions], sessions, a)


def do_batch(numbers: list[int], all_steps: dict[int, dict], a):
    batch = [all_steps[n] for n in numbers]
    if a.dry_run:
        for s in batch:
            print(f'--- step {s["no"]}: {s["rule"]} in {", ".join(s["files"])}\nverify: {s["verify"]}\n'
                  f'{FIRST.format(no=s["no"])}\n')
        return
    sessions = {s['no']: do_step(s, a) for s in batch}
    if not a.no_scan:
        follow_up(batch, sessions, a)


# --- progress -------------------------------------------------------------------------------------------------

def records() -> list[dict]:
    return [json.loads(ln) for ln in LOG.read_text(encoding='utf-8').splitlines()] if LOG.exists() else []


def report():
    per: dict[int, dict] = {}
    for r in records():
        d = per.setdefault(r['step'], {'cost': 0.0, 'turns': 0, 'calls': 0})
        d['cost'] += r['cost_usd'] or 0
        d['turns'] += r['turns'] or 0
        d['calls'] += 1
    for no, d in sorted(per.items()):
        print(f'step {no:>4}: ${d["cost"]:.2f} in {d["calls"]} calls, {d["turns"]} turns')
    print(f'total: ${sum(d["cost"] for d in per.values()):.2f} for {len(per)} steps')


def status(since: str | None):
    steps = SP.plan_steps()
    done = sum(s['done'] for s in steps)
    recs = [r for r in records() if not since or r['time'] >= since]
    cost = sum(r['cost_usd'] or 0 for r in recs)
    bar = '#' * round(30 * done / len(steps)) + '.' * (30 - round(30 * done / len(steps)))
    print(f'[{bar}] {done}/{len(steps)} steps ticked ({100 * done / len(steps):.0f} %), {len(steps) - done} left')
    if recs:
        t0 = time.mktime(time.strptime(recs[0]['time'], '%Y-%m-%d %H:%M:%S'))
        ticked = len({r['step'] for r in recs if r['phase'] == 'write'})
        hours = (time.time() - t0) / 3600
        print(f'this run: {hours:.1f} h, {ticked} steps done, ${cost:.2f}' +
              (f', about {(len(steps) - done) * hours / ticked:.0f} h and ${(len(steps) - done) * cost / ticked:.0f} to go'
               if ticked else '') + f'; last: step {recs[-1]["step"]} {recs[-1]["phase"]} - {recs[-1]["summary"][:100]}')


def main(argv=None):
    sys.stdout.reconfigure(errors='replace')      # an agent's summary may hold characters the console code page lacks
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('steps', nargs='*', help='step numbers; a-b = the steps a..b')
    ap.add_argument('--next', type=int, help='take the next N unticked steps of the plan')
    ap.add_argument('--per-run', type=int, default=4, help='steps after which the project is scanned again')
    ap.add_argument('--reruns', type=int, default=1, help='agent rounds for the issues that stay open after a scan')
    ap.add_argument('--retries', type=int, default=2, help='agent rounds when the Verify command fails')
    ap.add_argument('--fix-open', action='store_true',
                    help='the given (already committed) steps still have open issues: another agent round for them')
    ap.add_argument('--no-scan', action='store_true', help='no scan / follow-up after a batch')
    ap.add_argument('--model', default='sonnet')
    ap.add_argument('--effort', help='low / medium / high (default: the model default)')
    ap.add_argument('--budget', type=float, default=3.0, help='USD limit of one claude call')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--report', action='store_true', help='sum up data/sonar_agents.jsonl')
    ap.add_argument('--status', action='store_true', help='progress of the plan (see --since)')
    ap.add_argument('--since', help='with --status: count the log from this time on ("YYYY-MM-DD HH:MM:SS")')
    a = ap.parse_args(argv)
    if a.report:
        return report()
    if a.status:
        return status(a.since)
    all_steps = steps_by_no()
    if a.fix_open:
        numbers = [n for g in a.steps for n in range(int(g.partition('-')[0]), int(g.partition('-')[2] or g.partition('-')[0]) + 1)]
        if not a.dry_run and subprocess.run(['git', 'status', '--porcelain', '--', '.', ':!dist'], cwd=ROOT, capture_output=True,
                                            text=True).stdout.strip():
            raise SystemExit('the working tree is not clean: commit or stash first')
        return fix_open(numbers, all_steps, a)
    numbers = next_steps(a.next, all_steps) if a.next else parse_numbers(a.steps, all_steps)
    if not numbers:
        raise SystemExit('no steps given')
    if not a.dry_run and subprocess.run(['git', 'status', '--porcelain', '--', '.', ':!dist'], cwd=ROOT, capture_output=True,
                                        text=True).stdout.strip():
        raise SystemExit('the working tree is not clean: commit or stash first (every step is committed with git add -A)')
    for i in range(0, len(numbers), a.per_run):
        part = numbers[i:i + a.per_run]
        print(f'batch: {", ".join(map(str, part))}', flush=True)
        do_batch(part, steps_by_no(), a)


if __name__ == '__main__':
    main()
