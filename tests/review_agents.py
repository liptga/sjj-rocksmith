"""Work through docs/code-review-tasks.md with headless Claude Code agents, one fresh context per step.

That list is finished and removed (it is in the git history); a new list in the same format can be put in its place.

    python tests/review_agents.py 1 4-6 X1 G1-G3     # these steps (a-b: a range inside one series)
    python tests/review_agents.py --next 5           # the next 5 unticked steps, in the order of the document
    python tests/review_agents.py --next 5 --dry-run # only print the prompts and the verify commands
    python tests/review_agents.py --show X3          # what the agent of a step reads
    python tests/review_agents.py --finish X1 X2-X10 # X1 was left uncommitted by a run that stopped: verify, commit, go on
    python tests/review_agents.py --list / --status / --report

The steps are the tasks 1-21 of the document and the split steps X1-X10, G1-G9, A1-A7 of its group E. For every
step a fresh agent (default model: sonnet) reads `--show ID` (how to do a task, the task, the Log) and does it; then
THIS script runs the step's verify commands. When one fails, the same agent session is resumed with the failure (up
to --retries times). A passing step is ticked in the document and committed (one commit per step). The agents never
commit and never tick.

Verify commands: the `python -m pytest ...` command of the step's **Verify** paragraph, or the entry of VERIFY below
for the steps that need something else (start.cmd, dotnet, pip, gradle). On top of that:
- X steps (the split of tools/sjj_extract.py): the H edition is extracted before and after the step and the two
  outputs must be identical, apart from music21's date and random ids (needs the gitignored data/sjjls_H.pdf;
  skipped without it);
- X and G steps: the whole suite with the coverage targets (tests/run_coverage.py) after every step;
- the other Python steps: the whole suite once, at the end of the run (--no-full switches both off).
What only a person can check (the window, the phone, Rocksmith) is printed as a MANUAL line and listed at the end.

Each claude call is logged as one JSON line (cost, tokens, turns) to data/review_agents.jsonl, the verify output to
data/review_agents/.
"""
from __future__ import annotations

import argparse
import hashlib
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
import sonar_agents as SA  # noqa: E402  (the claude executable, transient errors, the commit: the same as there)

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / 'docs' / 'code-review-tasks.md'
LOG = ROOT / 'data' / 'review_agents.jsonl'
LOGDIR = ROOT / 'data' / 'review_agents'
LOG_HEADING = '## Log'

BASELINE_FAILS: list[str] = []      # tests that fail before any step: deselected in every pytest verify

ALLOWED = [*SA.ALLOWED, 'Bash(dotnet build:*)', 'Bash(cmd /c:*)', 'Bash(diff:*)', 'Bash(mkdir:*)', 'Bash(git mv:*)',
           'Bash(git show:*)', 'Bash(find:*)']
DISALLOWED = SA.DISALLOWED

INDEX_LINE = re.compile(r'(?m)^- \[(?P<done>[ x])\] (?P<id>\d+|[XGA]\d+)\. (?P<title>.+)$')
SERIES = {'X': 'E1', 'G': 'E2', 'A': 'E3'}          # split steps -> their section of group E
COVERAGE = [sys.executable, 'tests/run_coverage.py', '-q', '-p', 'no:cacheprovider']
START_CMD = ['cmd', '/c', r'.\start.cmd', '--cli']    # `.\`: with NoDefaultCurrentDirectoryInExePath=1 cmd skips the cwd

# Steps whose verify is not (only) the pytest command of their Verify paragraph. An entry is a list of commands: a
# string (split like a shell line) or an argument list; a leading '!' means the command must FAIL.
VERIFY: dict[str, list] = {
    '2': [['!', *START_CMD, '--from-step', 'nosuchstep'],                        # the exit code reaches the caller
          [*START_CMD, '--to-step', 'setup', *map(str, range(1, 12))]],          # more than nine arguments
    '3': ['dotnet build -c Release tools/RsBuild'],
    '11': ['python -m pip install --dry-run -r requirements.txt',
           'python -m pytest -q -x -m "not slow and not real_data and not network" -p no:cacheprovider'],
    '20': [['!', *START_CMD, '--from-step', 'nosuchstep'], [*START_CMD, '--to-step', 'setup', '1']],
    '21': [[sys.executable, '-c', "import json; json.load(open('sjj_config.json', encoding='utf-8'))"],
           'python -m pytest tests/test_make_all.py tests/test_build_dlc.py tests/test_make_release.py -q'],
}
WINDOWS_ONLY = {'2', '20'}

MANUAL = {
    '2': 'run `start.cmd --cli --help` in a console window and read the output',
    '4': 'start.cmd: START on a few songs, close the window, answer Yes; no python / dotnet / ffmpeg of the job is left',
    '9': 'python tools/make_all.py --to-step setup twice: the second run does not rebuild RsBuild',
    '10': 'point RS2014NET at an empty folder path and run the setup step: the clone is at the pinned commit',
    '13': 'the agent compared the reports of one real song before and after: read its summary',
    '15': 'python tools/sjj_rs.py 24 25 --jobs 1 twice: the second run prints (unchanged) and takes about a second',
    '20': 'start.cmd without arguments opens the window from .venv; a second start runs no pip',
    'G': 'start.cmd: the song list shows, an arrangement preview plays, a tap window opens and closes, START on one song works',
    'A6': 'build the app and try it on a phone: open a song, play, tap, pause, edit a tap, reopen, calibrate',
    'A7': 'build the app and try it on a phone: the scrolling spectrogram, tapping on it, selecting and editing a tap',
}

FIRST = """You are doing {what} of docs/code-review-tasks.md (the tasks of a code review, one small step at a time; fresh
context; CLAUDE.md applies). First run `python tests/review_agents.py --show {id}`: it prints how to do a task, your
task and the Log of the earlier steps. Do not read the whole document. Follow what it prints, with these changes:
- Do NOT commit, do NOT tick the step, do NOT run the whole test suite or tests/run_coverage.py: the driver runs the
  verify commands after you (listed below; you may run the short ones yourself), ticks the step and commits. When one
  fails you are resumed with its output.
- Work only on your step. In docs/code-review-tasks.md the only thing you may change is the Log at its end: add a
  bullet `- {id}: ...` ONLY when a later step must know something (a renamed function, a new shared helper, a
  function that went to another module than planned, a trap).
- First confirm that the code still looks the way the task describes it. When it does not (already fixed, or the
  description is wrong), change nothing and say so in your summary.
- Never weaken or delete a test, never silence a failure. A test that pinned the old wrong behaviour may be changed;
  name it in your summary.
- Checks that need a person (a window, a phone, Rocksmith) are not yours: skip them.
- Keep tool output short.
The driver's verify commands for this step:
{verify}
End your answer with a single line `SUMMARY: <one sentence in English>`."""

VERIFY_FAILED = """A verify command of {what} failed (`{cmd}`, {how}). The end of its output:

{out}

Fix the cause and keep the rules of the step (the tests were green before your change). Do not commit.
End your answer with a single line `SUMMARY: <one sentence in English>`."""


# --- the document ---------------------------------------------------------------------------------------------

def plan_text() -> str:
    return PLAN.read_text(encoding='utf-8')


def section(text: str, heading: str, level: str = '###') -> str:
    """The text from a heading line that starts with `heading` to the next heading of the same or a higher level."""
    m = re.search(rf'(?m)^{re.escape(heading)}.*$', text)
    if not m:
        raise SystemExit(f'docs/{PLAN.name}: the heading "{heading}" was not found')
    stop = r'(?m)^#{2,3} ' if level == '###' else r'(?m)^## '
    end = re.search(stop, text[m.end():])
    body = text[m.start():m.end() + end.start()] if end else text[m.start():]
    return re.sub(r'\n---\s*$', '\n', body.rstrip() + '\n')


def task_section(text: str, sid: str) -> str:
    return section(text, f'### {SERIES[sid[0]]}. ' if sid[0] in SERIES else f'### Task {sid}. ')


def plan_steps(text: str | None = None) -> list[dict]:
    text = plan_text() if text is None else text
    return [{'id': m['id'], 'done': m['done'] == 'x', 'title': m['title'].strip()} for m in INDEX_LINE.finditer(text)]


def what(sid: str) -> str:
    return f'split step {sid}' if sid[0] in SERIES else f'task {sid}'


def show(sid: str, text: str | None = None) -> str:
    text = plan_text() if text is None else text
    parts = [section(text, '## How to do a task', '##')]
    if sid[0] in SERIES:
        parts += [section(text, '### How to do a move step'),
                  f'YOUR STEP IS {sid} of the plan below: its row of the table, the notes that name it, and the rules '
                  f'of the whole plan. The other rows are done by other agents.\n']
    parts += [task_section(text, sid), section(text, LOG_HEADING, '##')]
    return '\n'.join(parts)


def pytest_of(body: str) -> str | None:
    """The first `python -m pytest ...` command of the Verify paragraph of a section."""
    m = re.search(r'\*\*Verify.*?(?=\n\n|\Z)', body, re.S)
    cmd = re.search(r'`(python -m pytest [^`]+)`', m[0].replace('\n', ' ')) if m else None
    return cmd[1] if cmd else None


def verify_commands(sid: str, text: str | None = None) -> list:
    text = plan_text() if text is None else text
    if sid in VERIFY:
        return VERIFY[sid]
    if sid[0] == 'A':
        return [[SA.gradlew(), 'testDebugUnitTest', 'coverageCheck']]
    cmd = pytest_of(task_section(text, sid))
    if not cmd:
        raise SystemExit(f'{what(sid)}: no `python -m pytest` command in its Verify paragraph and no VERIFY entry')
    return [cmd]


def series(sid: str) -> str:
    return sid[0] if sid[0] in SERIES else ''


def number(sid: str) -> int:
    return int(sid.lstrip('XGA'))


def expand(args: list[str], steps: list[dict]) -> list[str]:
    ids = [s['id'] for s in steps]
    out = []
    for a in args:
        lo, _, hi = a.upper().partition('-')
        if lo not in ids or (hi and hi not in ids):
            raise SystemExit(f'no step {a} in the document (see --list)')
        if hi and series(lo) != series(hi):
            raise SystemExit(f'{a}: a range must stay inside one series (1-21, X, G or A)')
        if hi:                                   # by number, in the order of the document (20 is listed after 11)
            out += [i for i in ids if series(i) == series(lo) and number(lo) <= number(i) <= number(hi)]
        else:
            out.append(lo)
    done = {s['id'] for s in steps if s['done']}
    for i in out:
        if i in done:
            print(f'{what(i)}: already ticked, skipped')
    return [i for i in dict.fromkeys(out) if i not in done]


def set_tick(sid: str):
    text, n = re.subn(rf'(?m)^- \[ \] ({re.escape(sid)}\. )', r'- [x] \1', plan_text())
    if n != 1:
        raise SystemExit(f'{what(sid)}: its line in the task list was not found')
    PLAN.write_text(text, encoding='utf-8', newline='\n')


def check_plan(before: list[dict]):
    """An agent edits the Log of the document: stop when it changed the task list or removed a section."""
    text = plan_text()
    if plan_steps(text) != before or LOG_HEADING not in text:
        raise SystemExit(f'docs/{PLAN.name} was damaged by the last agent (the task list or the Log heading changed): '
                         f'see git diff; the work is left uncommitted')
    for s in before:
        task_section(text, s['id'])


# --- verify ---------------------------------------------------------------------------------------------------

def command(spec) -> tuple[list[str], bool, Path, dict]:
    """(argument list, must it fail, working directory, environment) of a verify entry."""
    argv = shlex.split(spec) if isinstance(spec, str) else list(spec)
    fail = argv[0] == '!'
    argv = argv[1:] if fail else argv
    env, cwd = dict(os.environ), ROOT
    if argv[0] == 'python':
        argv[0] = sys.executable
    if argv[:3] == [sys.executable, '-m', 'pytest']:
        for t in BASELINE_FAILS:
            argv += ['--deselect', t]
    if 'gradlew' in argv[0]:
        cwd = ROOT / 'android'
        sdk = Path(os.environ.get('LOCALAPPDATA', '')) / 'Android' / 'Sdk'     # Android Studio's default location
        if not env.get('ANDROID_HOME') and not env.get('ANDROID_SDK_ROOT') and sdk.is_dir():
            env['ANDROID_HOME'] = str(sdk)
    return argv, fail, cwd, env


def text_of(spec) -> str:
    return spec if isinstance(spec, str) else ' '.join(spec)


def run_logged(spec, log: Path, timeout: int = 7200) -> tuple[bool, str, str]:
    """Runs one verify entry; (passed, how it ended, the end of its output)."""
    argv, fail, cwd, env = command(spec)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as f:
        try:
            rc = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                timeout=timeout).returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            rc = f'not run: {e}'
    out = '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-60:])[-5000:]
    ok = (rc != 0) if fail else (rc == 0)
    if 'is not recognized as an internal or external command' in out:     # cmd did not find the program at all
        ok, rc = False, 'not run: the command was not found'
    how = f'exit {rc}' + (', but it must fail: a wrong argument has to end with an error exit code' if fail else '')
    return ok, how, out


# The split of sjj_extract.py must not change a byte of its output: the H edition before and after the step.
EXTRACT_PDF = ROOT / 'data' / 'sjjls_H.pdf'
EXTRACT_BEFORE = LOGDIR / 'extract_before'
EXTRACT_AFTER = LOGDIR / 'extract_after'


def sources_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / 'tools').rglob('*.py')):
        h.update(p.relative_to(ROOT).as_posix().encode() + b'\0' + p.read_bytes())
    return h.hexdigest()


def extract_to(folder: Path) -> tuple[bool, str]:
    shutil.rmtree(folder, ignore_errors=True)
    ok, how, out = run_logged([sys.executable, 'tools/sjj_extract.py', str(EXTRACT_PDF), '-o', str(folder)],
                              LOGDIR / f'{folder.name}.log')
    return ok, f'{how}\n{out}'


def extract_before():
    """The reference output, made from the clean tree before the agent starts (kept while the sources do not change)."""
    stamp = EXTRACT_BEFORE / 'sources.sha256'
    if not EXTRACT_PDF.exists() or (stamp.exists() and stamp.read_text() == sources_hash()):
        return
    print('  extracting the H edition as the reference of the comparison...', flush=True)
    ok, out = extract_to(EXTRACT_BEFORE)
    if not ok:
        raise SystemExit(f'the reference extraction failed before the step started:\n{out}')
    stamp.write_text(sources_hash())


def normalised(path: Path) -> bytes:
    """The file without what differs between two runs of the same code: music21 writes the day of the run and random
    part / instrument ids (P<32 hex digits>, I<32 hex digits>) into every MusicXML file."""
    data = path.read_bytes()
    if path.suffix != '.musicxml':
        return data
    seen: dict[bytes, bytes] = {}
    data = re.sub(rb'"([PI])[0-9a-f]{32}"', lambda m: seen.setdefault(m[0], b'"%s%d"' % (m[1], len(seen))), data)
    return re.sub(rb'<encoding-date>[^<]*</encoding-date>', b'', data)


def extract_same() -> tuple[bool, str, str]:
    cmd = f'python tools/sjj_extract.py {EXTRACT_PDF.relative_to(ROOT).as_posix()} -o <folder>, compared with the output before the step'
    if not EXTRACT_PDF.exists():
        print(f'  verify  SKIPPED: {EXTRACT_PDF.name} is not there, the output comparison was not made', flush=True)
        return True, cmd, ''
    ok, out = extract_to(EXTRACT_AFTER)
    if not ok:
        return False, cmd, out
    names = lambda d: sorted(p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file() and p.name != 'sources.sha256')
    a, b = names(EXTRACT_BEFORE), names(EXTRACT_AFTER)
    diff = [n for n in a if n in b and normalised(EXTRACT_BEFORE / n) != normalised(EXTRACT_AFTER / n)]
    missing, extra = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    if diff or missing or extra:
        return False, cmd, (f'{len(diff)} files differ: {diff[:10]}; missing: {missing[:10]}; new: {extra[:10]}\n'
                            f'compare {EXTRACT_BEFORE} with {EXTRACT_AFTER}')
    shutil.rmtree(EXTRACT_BEFORE)                # the new output is the reference of the next step
    EXTRACT_AFTER.rename(EXTRACT_BEFORE)
    (EXTRACT_BEFORE / 'sources.sha256').write_text(sources_hash())
    return True, cmd, ''


def run_verify(sid: str, a, tag: str) -> tuple[bool, str, str, str]:
    """All verify commands of a step, stopping at the first failure: (passed, command, how it ended, output)."""
    specs = list(verify_commands(sid))
    if sid in WINDOWS_ONLY and os.name != 'nt':
        print(f'  verify  SKIPPED: {what(sid)} is checked with start.cmd, which needs Windows', flush=True)
        specs = []
    if sid[0] in 'XG' and not a.no_full:
        specs.append(COVERAGE)
    for k, spec in enumerate(specs):
        ok, how, out = run_logged(spec, LOGDIR / f'{sid}_{tag}_{k}.log')
        print(f'  verify  {sid}: {"ok" if ok else "FAILED"} ({text_of(spec)[:100]})', flush=True)
        if not ok:
            return False, text_of(spec), how, out
    if sid[0] == 'X':
        ok, cmd, out = extract_same()
        if not ok:
            print(f'  verify  {sid}: FAILED (the extracted MusicXML changed)', flush=True)
            return False, cmd, 'the output differs', out
    return True, '', '', ''


# --- claude ---------------------------------------------------------------------------------------------------

def claude(prompt: str, a, sid: str, phase: str, session: str | None = None) -> dict:
    cmd = [SA.claude_exe(), '-p', '--model', a.model, '--output-format', 'json', '--permission-mode', 'acceptEdits',
           '--max-budget-usd', str(a.budget), '--allowedTools', *ALLOWED, '--disallowedTools', *DISALLOWED]
    if a.effort:
        cmd += ['--effort', a.effort]
    if session:
        cmd += ['--resume', session]
    t0 = time.time()
    for attempt in range(1, SA.RETRIES + 1):
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', input=prompt)
        try:
            res = json.loads(p.stdout)
        except json.JSONDecodeError:
            res = {'is_error': True, 'result': (p.stdout + p.stderr)[-2000:]}
        if not res.get('is_error') or attempt == SA.RETRIES or not SA.transient(res.get('result') or ''):
            break
        wait = 60 * attempt
        print(f'  transient error ({(res.get("result") or "")[:80]!r}), retrying in {wait} s', flush=True)
        time.sleep(wait)
    rec = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'step': sid, 'phase': phase, 'model': a.model,
           'seconds': round(time.time() - t0), 'cost_usd': res.get('total_cost_usd'), 'turns': res.get('num_turns'),
           'usage': res.get('usage'), 'session': res.get('session_id'), 'error': res.get('is_error'),
           'summary': SA.summary(res.get('result') or '')}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(f'  {phase:7} {sid}: ${rec["cost_usd"] or 0:.2f}, {rec["turns"]} turns, {rec["seconds"]} s'
          f'{"  ERROR" if rec["error"] else ""} - {rec["summary"]}', flush=True)
    if rec['error']:
        raise SystemExit(f'claude call failed ({(res.get("result") or "")[-300:]!r}); the work is left uncommitted '
                         'for review (git diff), the step stays unticked')
    return rec


# --- one step -------------------------------------------------------------------------------------------------

def first_prompt(sid: str) -> str:
    lines = [f'- {text_of(s)}' for s in verify_commands(sid)]
    if sid[0] in 'XG':
        lines.append('- python tests/run_coverage.py (the whole suite with the coverage targets)')
    if sid[0] == 'X':
        lines.append('- the extraction of data/sjjls_H.pdf, whose output must be identical to the one before your step')
    return FIRST.format(what=what(sid), id=sid, verify='\n'.join(lines))


def manual_of(sid: str) -> str | None:
    return MANUAL.get(sid) or MANUAL.get(sid[0])


def do_step(sid: str, a, manual: list[str], finish: bool = False):
    """finish: the work of the step is already in the working tree (a run that stopped): no first agent call."""
    before = plan_steps()
    title = next(s['title'] for s in before if s['id'] == sid)
    print(f'{what(sid)}: {title}', flush=True)
    if finish:
        old = [r for r in records() if r['step'] == sid and r['session'] and not r['error']]
        if not old:
            raise SystemExit(f'--finish: no earlier agent call of {what(sid)} in {LOG.name}')
        rec = last = {'session': old[-1]['session'], 'summary': old[0]['summary']}
    else:
        if sid[0] == 'X':
            extract_before()
        rec = last = claude(first_prompt(sid), a, sid, 'write')
    for attempt in range(a.retries + 1):
        ok, cmd, how, out = run_verify(sid, a, f'v{attempt}')
        if ok:
            break
        if attempt == a.retries:
            raise SystemExit(f'{what(sid)}: the verify still fails after {a.retries} retries; the work is left '
                             f'uncommitted (git diff), see {LOGDIR}')
        last = claude(VERIFY_FAILED.format(what=what(sid), cmd=cmd, how=how, out=out), a, sid, f'fix{attempt + 1}',
                      last['session'])
    check_plan(before)
    set_tick(sid)
    prefix = f'Split step {sid}' if sid[0] in SERIES else f'Review task {sid}'
    SA.commit(f'{prefix}: {last["summary"] or rec["summary"]}',
              f'{what(sid).capitalize()} of docs/{PLAN.name}: {title}.\n{rec["summary"]}', a.model)
    if note := manual_of(sid):
        manual.append(f'{sid}: {note}')
        print(f'  MANUAL  {sid}: {note}', flush=True)


# --- progress -------------------------------------------------------------------------------------------------

def records() -> list[dict]:
    return [json.loads(ln) for ln in LOG.read_text(encoding='utf-8').splitlines()] if LOG.exists() else []


def report():
    per: dict[str, dict] = {}
    for r in records():
        d = per.setdefault(r['step'], {'cost': 0.0, 'turns': 0, 'calls': 0, 'seconds': 0})
        d['cost'] += r['cost_usd'] or 0
        d['turns'] += r['turns'] or 0
        d['seconds'] += r['seconds'] or 0
        d['calls'] += 1
    for sid, d in per.items():
        print(f'{sid:>4}: ${d["cost"]:.2f} in {d["calls"]} calls, {d["turns"]} turns, {d["seconds"] / 60:.0f} min')
    print(f'total: ${sum(d["cost"] for d in per.values()):.2f} for {len(per)} steps')


def status():
    steps = plan_steps()
    done = sum(s['done'] for s in steps)
    bar = '#' * round(30 * done / len(steps)) + '.' * (30 - round(30 * done / len(steps)))
    print(f'[{bar}] {done}/{len(steps)} steps ticked, next: '
          + (', '.join([s['id'] for s in steps if not s['done']][:8]) or 'nothing'))
    recs = records()
    if recs:
        print(f'so far: ${sum(r["cost_usd"] or 0 for r in recs):.2f} in {len(recs)} claude calls; last: '
              f'{recs[-1]["step"]} {recs[-1]["phase"]} - {recs[-1]["summary"][:100]}')


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('steps', nargs='*', help='step ids (7, X3, ...); a-b = a range inside one series')
    ap.add_argument('--next', type=int, help='take the next N unticked steps of the document')
    ap.add_argument('--show', metavar='ID', help='print how-to + the step + the Log (what an agent reads)')
    ap.add_argument('--list', action='store_true', help='the steps and their verify commands')
    ap.add_argument('--finish', action='store_true',
                    help='the first given step was left uncommitted by a run that stopped: verify the working tree '
                         'as it is (resuming its agent on a failure), tick and commit, then go on')
    ap.add_argument('--retries', type=int, default=2, help='agent rounds when a verify command fails')
    ap.add_argument('--no-full', action='store_true', help='do not run the whole suite (tests/run_coverage.py)')
    ap.add_argument('--model', default='sonnet')
    ap.add_argument('--effort', help='low / medium / high (default: the model default)')
    ap.add_argument('--budget', type=float, default=10.0, help='USD limit of one claude call')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--report', action='store_true', help='sum up data/review_agents.jsonl')
    ap.add_argument('--status', action='store_true', help='progress of the document')
    a = ap.parse_args(argv)
    if a.report:
        return report()
    if a.status:
        return status()
    steps = plan_steps()
    if a.show:
        return print(show(a.show.upper()))
    if a.list:
        for s in steps:
            print(f'[{"x" if s["done"] else " "}] {s["id"]:>3}  {s["title"][:80]}')
            for spec in verify_commands(s['id']):
                print(f'         verify: {text_of(spec)[:150]}')
        return None
    ids = [s['id'] for s in steps if not s['done']][:a.next] if a.next else expand(a.steps, steps)
    if not ids:
        raise SystemExit('no steps given (or all of them are ticked)')
    if a.dry_run:
        for sid in ids:
            print(f'--- {what(sid)}\n{first_prompt(sid)}\n')
        return None
    dirty = subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if bool(dirty) != a.finish:
        raise SystemExit('--finish: the working tree is clean, there is nothing to finish' if a.finish else 'the working tree is not clean: commit, stash or ignore first (every step is committed with '
                         'git add -A, which would take untracked files along)')
    manual: list[str] = []
    for k, sid in enumerate(ids):
        do_step(sid, a, manual, finish=a.finish and k == 0)
    rc = 0
    if not a.no_full and any(sid[0] not in 'XGA' for sid in ids):
        ok, how, out = run_logged(COVERAGE, LOGDIR / 'full_suite.log')
        print(f'whole suite with coverage after the run: {"ok" if ok else "FAILED (" + how + ")"}', flush=True)
        if not ok:
            print(out)
            rc = 1
    if manual:
        print('\nLeft for a person to check:\n' + '\n'.join(f'- {m}' for m in manual))
    return rc


if __name__ == '__main__':
    sys.exit(main())
