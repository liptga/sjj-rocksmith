"""Work through the mutation steps (docs/mutation-steps/) with headless Claude Code agents, one fresh context per step group.

    python tests/mutation_agents.py 185 189 110-112          # these groups (a-b: one agent for the steps a..b)
    python tests/mutation_agents.py --next 6                 # the next 6 unticked groups of docs/mutation-report.md
    python tests/mutation_agents.py --next 6 --dry-run       # only print the groups and prompts

The agents never run mutmut / PIT themselves (a re-run takes many minutes, and waiting would cost tokens): for a batch
of groups (--per-run, default 4) every agent first writes its tests and the step's outcome, then this script re-runs
the mutants of the whole batch at once. A step with nothing left alive is confirmed and ticked by the script itself
(no agent call: resuming a session after the long re-run costs a full cache rebuild); otherwise the agent (the same
session, resumed) gets the mutants still alive, and after the last round it updates the outcome and ticks the step. The script commits once per batch. Each claude call is logged as one JSON
line (cost, tokens, turns) to data/mutation_agents.jsonl; --report sums that log up per group.

Without --next, groups are taken as given. With --next, consecutive steps that are parts of one function
("part k/n") share an agent, up to --max-group steps.
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutation_report as MR  # noqa: E402

ROOT = MR.ROOT
STEPS = ROOT / 'docs' / 'mutation-steps'
REPORT = ROOT / 'docs' / 'mutation-report.md'
EQUIV = ROOT / 'docs' / MR.EQUIV_FILE
LOG = ROOT / 'data' / 'mutation_agents.jsonl'
DISTRO = 'Ubuntu-24.04'
STEP_LINE = re.compile(r'^- \[(?P<done>[ x])\] \[Step (?P<no>\d+)\]\([^)]*\) `(?P<mod>[^`]+)`: (?P<rest>.*)$')
PART = re.compile(r' - (?P<fn>\S+) \(part \d+/\d+')

ALLOWED = ['Read', 'Edit', 'Write', 'Glob', 'Grep',
           'Bash(python:*)', 'Bash(python -m pytest:*)', 'Bash(git diff:*)', 'Bash(git status:*)', 'Bash(git log:*)',
           'Bash(grep:*)', 'Bash(sed -n:*)', 'Bash(ls:*)', 'Bash(head:*)', 'Bash(tail:*)', 'Bash(cat:*)', 'Bash(wc:*)',
           'Bash(cd android && ./gradlew:*)', 'Bash(./gradlew:*)']
DISALLOWED = ['Agent', 'WebSearch', 'WebFetch', 'PowerShell']

FIRST = """You are doing mutation-testing step{s} {files} of this repository (fresh context; CLAUDE.md applies).
Read the step file{s} and follow "How to do this step", with these changes:
- Do NOT run tests/run_mutation.sh, mutmut or `gradlew mutationTest` yourself, and do NOT commit. After you, the driver
  script re-runs the mutants and resumes this session with the ones still alive.
- Kill a mutant with a fast, synthetic test that pins real behaviour (an exact result, a boundary, an untaken branch).
  Group related mutants into a few meaningful tests rather than one test per mutant.
- Call a mutant equivalent only when no input can tell it apart (e.g. a changed default that is always overwritten
  before use, a constant that only reaches a log line or a picture); add it to docs/mutation-equivalent.md with a short
  reason. When a mutant shows dead or redundant code, simplifying the code is the better fix.
- Run only the test files you touched (`python -m pytest -q -x tests/<file>`, Android: `cd android && ./gradlew
  testDebugUnitTest --tests <class>`); not the full suite or the coverage run. Keep tool output short.
- The mutants are re-run with a newer pytest in WSL: do not pass nested lists / tuples / dicts to pytest.approx
  (compare element by element), and no Windows-only behaviour in the tests. The re-run uses another test order:
  change module-level state only with monkeypatch.setattr (restored after the test), also state the code under
  test sets itself (pin it with monkeypatch.setattr first).
- Before you finish, write the outcome under '## Outcome' at the end of each step file (replace the placeholder):
  which tests kill which mutants, which are equivalent and why, which are left and why. Do not tick the step: the
  driver ticks it once the re-run confirms it.
End your answer with a single line `SUMMARY: <one sentence in English>`."""

AGAIN = """The re-run of the mutants is done. Still alive (not listed in docs/mutation-equivalent.md), {n} mutant(s):

{alive}

Kill them, or add the truly equivalent ones to docs/mutation-equivalent.md with a reason. Same rules as before; do not
commit, do not run mutmut. {final}
End your answer with a single line `SUMMARY: <one sentence in English>`."""

VERIFY = """{first}

This step was worked on before (see the Outcome at the end of the step file and the tests it names), but the re-runs
of that time were broken and never tested the mutants, so the outcome was never checked. A real re-run now shows
{n} mutant(s) still alive (not listed in docs/mutation-equivalent.md):

{alive}

Work on these. Entries of this step in docs/mutation-equivalent.md that were written because the broken re-run seemed
to show mutants alive: keep only the truly equivalent ones. Rewrite the Outcome to what holds now."""

FINAL_NOTE = ("This is the last round: afterwards bring the '## Outcome' of each step file up to date (say which "
              "changes of this round were not re-run) and tick the step(s) in docs/mutation-report.md.")
MORE_NOTE = "Bring the '## Outcome' of each step file up to date; another re-run follows after you."


# --- steps and groups -----------------------------------------------------------------------------------------

def report_steps() -> list[dict]:
    out = []
    for line in REPORT.read_text(encoding='utf-8').splitlines():
        if m := STEP_LINE.match(line):
            pm = PART.search(m['rest'])
            out.append({'no': int(m['no']), 'done': m['done'] == 'x', 'module': m['mod'],
                        'part_of': pm['fn'] if pm else None})
    return out


def next_groups(n: int, max_group: int) -> list[list[int]]:
    groups, cur = [], []
    for s in [s for s in report_steps() if not s['done']]:
        if cur and s['part_of'] and s['part_of'] == cur[-1]['part_of'] and s['module'] == cur[-1]['module'] \
                and len(cur) < max_group:
            cur.append(s)
            continue
        if cur:
            groups.append([x['no'] for x in cur])
            if len(groups) == n:
                return groups
        cur = [s]
    if cur and len(groups) < n:
        groups.append([x['no'] for x in cur])
    return groups


def parse_groups(args: list[str], keep_done: bool = False) -> list[list[int]]:
    done = set() if keep_done else {s['no'] for s in report_steps() if s['done']}
    out = []
    for a in args:
        lo, _, hi = a.partition('-')
        wanted = range(int(lo), int(hi or lo) + 1)
        steps = [n for n in wanted if n not in done]
        if len(steps) < len(wanted):
            print(f'{a}: skipping the steps already ticked in the report')
        if steps:
            out.append(steps)
    return out


def step_file(no: int) -> Path:
    return STEPS / f'step-{no:02d}.md'


def step_info(no: int) -> dict:
    """The re-run command of a step: python glob patterns or the PIT classes, plus the listed mutant names."""
    text = step_file(no).read_text(encoding='utf-8')
    names = re.findall(r'^\| `([^`]+)` \|', text, flags=re.M)
    if m := re.search(r'^\s*tests/run_mutation\.sh (.+)$', text, flags=re.M):
        return {'tool': 'python', 'patterns': re.findall(r'"([^"]+)"', m[1]), 'names': names}
    if m := re.search(r'-PpitClasses=(\S+)', text):
        return {'tool': 'android', 'classes': m[1].split(','), 'names': names}
    raise SystemExit(f'step {no}: no re-run command found')


# --- running the mutants --------------------------------------------------------------------------------------

def wsl_path(p: Path) -> str:
    s = str(p.resolve())
    return f'/mnt/{s[0].lower()}{s[2:]}'.replace('\\', '/')


def wsl_home() -> str:
    return subprocess.run(['wsl', '-d', DISTRO, '--', 'bash', '-lc', 'echo $HOME'], capture_output=True, text=True,
                          check=True).stdout.strip()


def run_python(patterns: list[str], log: Path):
    cmd = f'cd {wsl_path(ROOT)} && tests/run_mutation.sh ' + ' '.join(f'"{p}"' for p in patterns)
    with log.open('w', encoding='utf-8') as f:
        rc = subprocess.run(['wsl', '-d', DISTRO, '--', 'bash', '-lc', cmd], stdout=f, stderr=subprocess.STDOUT).returncode
    check_run(log, rc, ('failed to collect stats', 'clean tests failed'))
    if 'Running mutation testing' not in log.read_text(encoding='utf-8', errors='replace'):
        check_run(log, 1, ())        # mutmut stopped before testing any mutant


def check_run(log: Path, rc: int, bad: tuple[str, ...]):
    """A re-run that did not test the mutants (a failing clean test run, a crash) would leave the old results in
    place, which the agents would then take for the new ones: stop instead."""
    text = log.read_text(encoding='utf-8', errors='replace')
    hit = next((b for b in bad if b in text), None)
    if rc or hit:
        failed = [ln for ln in text.splitlines() if ln.startswith(('FAILED', 'ERROR'))][:5]
        raise SystemExit(f'the mutant re-run failed (exit {rc}{", " + hit if hit else ""}); see {log}\n' +
                         '\n'.join(failed) + '\nthe batch is left uncommitted; fix the tests (they must pass in WSL '
                         'too) and start again')


def run_android(classes: list[str], log: Path):
    gradlew = str(ROOT / 'android' / ('gradlew.bat' if os.name == 'nt' else 'gradlew'))
    env = dict(os.environ)
    sdk = Path(os.environ.get('LOCALAPPDATA', '')) / 'Android' / 'Sdk'   # Android Studio's default location
    if not env.get('ANDROID_HOME') and not env.get('ANDROID_SDK_ROOT') and sdk.is_dir():
        env['ANDROID_HOME'] = str(sdk)       # Gradle stops with "SDK location not found" without it
    with log.open('w', encoding='utf-8') as f:
        rc = subprocess.run([gradlew, 'mutationTest', f'-PpitClasses={",".join(sorted(set(classes)))}'],
                            cwd=ROOT / 'android', stdout=f, stderr=subprocess.STDOUT, env=env).returncode
    check_run(log, rc, ('BUILD FAILED',))


def python_alive(work: Path, patterns: list[str], known: set[str]) -> list[MR.Mutant]:
    """The mutants matching the patterns still to do, with their one-line diffs (the meta files of their modules only)."""
    src_root = work / 'mutants' / 'src'
    modules = {re.split(r'\.x[_ǁ]', p)[0] for p in patterns}
    out = []
    for mod in sorted(modules):
        meta = src_root / (mod.replace('.', '/') + '.py.meta')
        if not meta.exists():
            continue
        codes = json.loads(meta.read_text(encoding='utf-8'))['exit_code_by_key']
        todo = [k for k, c in codes.items() if MR.PY_STATUS.get(c, 'suspicious') in MR.PY_TODO and k not in known
                and any(fnmatch.fnmatchcase(k, p) for p in patterns)]
        if not todo:
            continue
        funcs = MR.function_sources(meta.with_suffix(''))
        for key in todo:
            _, shown, mangled = MR.split_key(key)
            mt = MR.Mutant(key, mod, shown, MR.PY_STATUS.get(codes[key], 'suspicious'))
            orig, mut = funcs.get(mangled + '__mutmut_orig'), funcs.get(f'{mangled}__mutmut_{key.rsplit("_", 1)[-1]}')
            if orig and mut:
                mt.diff, _ = MR.one_line_diff(orig[1], mut[1])
            out.append(mt)
    return out


def android_alive(names: list[str], known: set[str]) -> list[MR.Mutant]:
    xml = ROOT / 'android/app/build/reports/pitest/mutations.xml'
    wanted = set(names)
    return [m for m in MR.java_mutants(xml, ROOT / 'android/app/src/main/java')
            if m.status in MR.JAVA_TODO and m.name not in known and (not wanted or m.name in wanted)]


def describe(alive: list[MR.Mutant]) -> str:
    return '\n'.join(f'- `{m.name}` ({m.status}): {m.diff}' for m in alive)


# --- claude ---------------------------------------------------------------------------------------------------

def claude_exe() -> str:
    if exe := os.environ.get('CLAUDE_EXE') or shutil.which('claude'):
        return exe
    found = sorted(glob.glob(str(Path.home() / '.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*')),
                   key=os.path.getmtime)
    if not found:
        raise SystemExit('claude CLI not found: put it on PATH or set CLAUDE_EXE')
    return found[-1]


def claude(prompt: str, a, group: list[int], phase: str, session: str | None = None) -> dict:
    cmd = [claude_exe(), '-p', '--model', a.model, '--output-format', 'json', '--permission-mode', 'acceptEdits',
           '--max-budget-usd', str(a.budget), '--allowedTools', *ALLOWED, '--disallowedTools', *DISALLOWED]
    if a.effort:
        cmd += ['--effort', a.effort]
    if session:
        cmd += ['--resume', session]
    t0 = time.time()
    # the prompt goes on stdin: a long survivor list as an argument breaks the 32K Windows command-line limit (WinError 206)
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', input=prompt)
    try:
        res = json.loads(p.stdout)
    except json.JSONDecodeError:
        res = {'is_error': True, 'result': (p.stdout + p.stderr)[-2000:]}
    rec = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'group': group, 'phase': phase, 'model': a.model,
           'seconds': round(time.time() - t0), 'cost_usd': res.get('total_cost_usd'), 'turns': res.get('num_turns'),
           'usage': res.get('usage'), 'session': res.get('session_id'), 'error': res.get('is_error'),
           'summary': summary(res.get('result') or '')}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(f'  {phase:6} steps {label(group)}: ${rec["cost_usd"] or 0:.2f}, {rec["turns"]} turns, {rec["seconds"]} s'
          f'{"  ERROR" if rec["error"] else ""} - {rec["summary"]}', flush=True)
    if rec['error']:
        # a usage limit, a budget stop or a crash: the agent's edits may be half done, so nothing is committed
        raise SystemExit(f'claude call failed ({(res.get("result") or "")[-300:]!r}); the batch is left uncommitted '
                         'for review (git diff), the step stays unticked')
    return rec


def summary(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.startswith('SUMMARY:')]
    return lines[-1][8:].strip() if lines else text.strip().splitlines()[-1][:200] if text.strip() else ''


def label(group: list[int]) -> str:
    return str(group[0]) if len(group) == 1 else f'{group[0]}-{group[-1]}'


# --- one batch ------------------------------------------------------------------------------------------------

def rerun(batch: list[dict], round_no: int, home: str):
    py = sorted({p for g in batch if g['info']['tool'] == 'python' for p in g['info']['patterns']})
    java = [c for g in batch if g['info']['tool'] == 'android' for c in g['info']['classes']]
    logdir = LOG.parent / 'mutation_agents'
    logdir.mkdir(exist_ok=True)
    tag = '_'.join(label(g['steps']) for g in batch)
    t0 = time.time()
    if py:
        run_python(py, logdir / f'mutmut_{tag}_r{round_no}.log')
    if java:
        run_android(java, logdir / f'pit_{tag}_r{round_no}.log')
    known = MR.equivalents(EQUIV)
    work = Path(rf'\\wsl.localhost\{DISTRO}' + home.replace('/', '\\') + r'\sjj-mut')
    for g in batch:
        i = g['info']
        g['alive'] = (python_alive(work, i['patterns'], known) if i['tool'] == 'python'
                      else android_alive(i['names'], known))
    print(f'  re-run {round_no} ({round(time.time() - t0)} s): ' +
          ', '.join(f'{label(g["steps"])}: {len(g["alive"])} alive' for g in batch), flush=True)


def do_batch(groups: list[list[int]], a, home: str, verify: bool = False):
    """verify: the steps were done before without a working re-run: re-run first, then a fresh agent per step that
    still has mutants alive (its tick is taken back until the step is confirmed)."""
    batch = []
    for steps in groups:
        infos = [step_info(n) for n in steps]
        tools = {i['tool'] for i in infos}
        if len(tools) > 1:
            raise SystemExit(f'steps {steps}: python and android steps in one group')
        info = {'tool': tools.pop(), 'patterns': [p for i in infos for p in i.get('patterns', [])],
                'classes': [c for i in infos for c in i.get('classes', [])], 'names': [n for i in infos for n in i['names']]}
        files = ', '.join(f'docs/mutation-steps/{step_file(n).name}' for n in steps)
        batch.append({'steps': steps, 'info': info, 'prompt': FIRST.format(s='s' if len(steps) > 1 else '', files=files)})
    if a.dry_run:
        for g in batch:
            print(f'--- steps {label(g["steps"])} ({g["info"]["tool"]})\n{g["prompt"]}\n')
        return
    for g in batch:
        g['session'], g['summaries'] = None, []
        if verify:
            continue
        rec = claude(g['prompt'], a, g['steps'], 'write')
        g['session'], g['summaries'] = rec['session'], [rec['summary']]
    open_groups = batch
    for r in range(1, a.reruns + 1):
        rerun(open_groups, r, home)
        nxt = []
        for g in open_groups:
            if not g['alive']:
                confirm(g['steps'], r)
                continue
            last = r == a.reruns
            final = FINAL_NOTE if last else MORE_NOTE
            if g['session'] is None:            # verify: a fresh agent with the real survivors
                untick(g['steps'])
                rec = claude(VERIFY.format(first=g['prompt'], n=len(g['alive']), alive=describe(g['alive'])) +
                             '\n' + final, a, g['steps'], 'verify')
                g['session'] = rec['session']
            else:
                rec = claude(AGAIN.format(n=len(g['alive']), alive=describe(g['alive']), final=final),
                             a, g['steps'], f'fix{r}', g['session'])
            g['summaries'].append(rec['summary'])
            if not last:
                nxt.append(g)
        open_groups = nxt
        if not open_groups:
            break
    commit(batch)


def untick(steps: list[int]):
    text = REPORT.read_text(encoding='utf-8')
    for n in steps:
        text = re.sub(rf'^- \[x\] (\[Step 0*{n}\]\()', r'- [ ] \1', text, flags=re.M)
    REPORT.write_text(text, encoding='utf-8')


def confirm(steps: list[int], round_no: int):
    """The re-run left nothing alive: note it under the step's outcome and tick the step in the report."""
    note = (f'Confirmed by re-run {round_no} on {time.strftime("%Y-%m-%d")}: no mutant of this step is left alive '
            '(the rest are listed in docs/mutation-equivalent.md).')
    for n in steps:
        f = step_file(n)
        f.write_text(f.read_text(encoding='utf-8').rstrip('\n') + f'\n\n{note}\n', encoding='utf-8')
    text = REPORT.read_text(encoding='utf-8')
    for n in steps:
        text = re.sub(rf'^- \[ \] (\[Step 0*{n}\]\()', r'- [x] \1', text, flags=re.M)
    REPORT.write_text(text, encoding='utf-8')
    print(f'  done   steps {label(steps)}: confirmed and ticked', flush=True)


def commit(batch: list[dict]):
    subprocess.run(['git', 'add', '-A', '--', '.', ':!dist'], cwd=ROOT, check=True)      # the release zips of dist/ are the release script's
    if subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=ROOT).returncode == 0:
        print('  nothing to commit')
        return
    body = '\n'.join(f'- Step {label(g["steps"])}: ' + ' '.join(s for s in g.get('summaries', []) if s)
                     for g in batch)
    msg = (f'Mutation steps {", ".join(label(g["steps"]) for g in batch)}\n\n{body}\n\n'
           'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n')
    subprocess.run(['git', 'commit', '-q', '-F', '-'], cwd=ROOT, input=msg, text=True, encoding='utf-8', check=True)
    print('  committed: ' + subprocess.run(['git', 'log', '--oneline', '-1'], cwd=ROOT, capture_output=True,
                                           text=True).stdout.strip(), flush=True)


def report():
    per = {}
    for ln in LOG.read_text(encoding='utf-8').splitlines():
        rec = json.loads(ln)
        d = per.setdefault(label(rec['group']), {'steps': len(rec['group']), 'cost': 0.0, 'turns': 0, 'calls': 0})
        d['cost'] += rec['cost_usd'] or 0
        d['turns'] += rec['turns'] or 0
        d['calls'] += 1
    for k, d in per.items():
        print(f'steps {k:>8}: ${d["cost"]:.2f} in {d["calls"]} calls, {d["turns"]} turns -> '
              f'${d["cost"] / d["steps"]:.2f} per step')


def read_run_log(path: Path) -> list[str]:
    """The console log of a run (Tee-Object of Windows PowerShell writes UTF-16)."""
    if not path.exists():
        return []
    raw = path.read_bytes()
    enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'
    return raw.decode(enc, errors='replace').splitlines()


def status(since: str | None):
    """Progress: ticked steps, the current batch, cost and an estimate of the time left."""
    steps = report_steps()
    done = sum(s['done'] for s in steps)
    left = len(steps) - done
    recs = [json.loads(ln) for ln in LOG.read_text(encoding='utf-8').splitlines()] if LOG.exists() else []
    if since:
        recs = [r for r in recs if r['time'] >= since]
    cost = sum(r['cost_usd'] or 0 for r in recs)
    lines = read_run_log(LOG.parent / 'mutation_agents' / 'run.log')
    batch = next((ln for ln in reversed(lines) if ln.startswith('batch:')), '-')
    last = next((ln.strip() for ln in reversed(lines) if ln.strip()), '-')
    bar = '#' * round(30 * done / len(steps)) + '.' * (30 - round(30 * done / len(steps)))
    out = [f'[{bar}] {done}/{len(steps)} steps ticked ({100 * done / len(steps):.0f} %), {left} left',
           f'current {batch}', f'last line: {last[:160]}']
    if recs:
        t0 = time.mktime(time.strptime(recs[0]['time'], '%Y-%m-%d %H:%M:%S'))
        hours = (time.time() - t0) / 3600
        ticked = len({n for r in recs for n in r['group']} & {s['no'] for s in steps if s['done']})
        out.append(f'this run: {hours:.1f} h, {ticked} steps ticked, ${cost:.2f}' +
                   (f', about {left * hours / ticked:.0f} h and ${left * cost / ticked:.0f} to go' if ticked else ''))
    print('\n'.join(out))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):          # the agents' summaries hold characters a Windows code page lacks
        stream.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('groups', nargs='*', help='step numbers; a-b = one agent for the steps a..b')
    ap.add_argument('--next', type=int, help='take the next N unticked groups of the report')
    ap.add_argument('--max-group', type=int, default=3, help='with --next: most parts of one function per agent')
    ap.add_argument('--per-run', type=int, default=4, help='groups whose mutants are re-run together')
    ap.add_argument('--reruns', type=int, default=2, help='mutant re-runs per batch (each followed by an agent round)')
    ap.add_argument('--model', default='sonnet')
    ap.add_argument('--effort', help='low / medium / high (default: the model default)')
    ap.add_argument('--budget', type=float, default=5.0, help='USD limit of one claude call')
    ap.add_argument('--verify', action='store_true',
                    help='the given steps were done without a working re-run: re-run them, fresh agents for the survivors')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--report', action='store_true', help='sum up data/mutation_agents.jsonl')
    ap.add_argument('--status', action='store_true', help='progress of the running batch run (see --since)')
    ap.add_argument('--since', help='with --status: count the log from this time on ("YYYY-MM-DD HH:MM:SS")')
    a = ap.parse_args(argv)
    if a.report:
        return report()
    if a.status:
        return status(a.since)
    groups = next_groups(a.next, a.max_group) if a.next else parse_groups(a.groups, keep_done=a.verify)
    if not groups:
        raise SystemExit('no steps given')
    if not a.dry_run and subprocess.run(['git', 'status', '--porcelain', '--', '.', ':!dist'], cwd=ROOT, capture_output=True,
                                        text=True).stdout.strip():
        raise SystemExit('the working tree is not clean: commit or stash first (each batch is committed with git add -A)')
    home = '' if a.dry_run else wsl_home()
    for i in range(0, len(groups), a.per_run):
        part = groups[i:i + a.per_run]
        print(f'batch: {", ".join(label(g) for g in part)}', flush=True)
        do_batch(part, a, home, verify=a.verify)


if __name__ == '__main__':
    main()
