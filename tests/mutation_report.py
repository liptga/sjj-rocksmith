"""Turn the results of a full mutation run into docs/mutation-report.md and docs/mutation-steps/step-NN.md.

The report is a work list for killing the surviving mutants one step at a time, each step small enough to be
done in a fresh context: a step file names the module, the functions, the exact re-run command and every
surviving mutant as a one-line diff with its source line.

    python tests/mutation_report.py --mutmut-dir \\\\wsl.localhost\\Ubuntu-24.04\\home\\<user>\\sjj-mut

Inputs: the mutmut 3 work folder of tests/run_mutation.sh (its mutants/**/*.py.meta hold the exit code of every
mutant, mutants/**/*.py the original and the mutated functions) and the PIT report of the Android app
(android/app/build/reports/pitest/mutations.xml, written by `./gradlew mutationTest`). Either may be left out.
"""
from __future__ import annotations

import argparse
import ast
import datetime
import difflib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from os.path import commonprefix
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEP_SIZE = 45          # aim for about this many surviving mutants per step
MAX_DIFF = 170          # characters of a one-line diff

# mutmut 3's exit codes (mutmut/stats.py); timeouts count as killed
PY_STATUS = {1: 'killed', 3: 'killed', 0: 'survived', 5: 'no tests', 33: 'no tests', 34: 'skipped',
             35: 'suspicious', 36: 'timeout', -24: 'timeout', 24: 'timeout', 152: 'timeout', 255: 'timeout',
             -11: 'segfault', -9: 'segfault', 37: 'caught by type check', None: 'not checked'}
PY_TODO = ('survived', 'no tests', 'suspicious', 'segfault', 'not checked', 'skipped')
JAVA_TODO = ('SURVIVED', 'NO_COVERAGE', 'RUN_ERROR', 'MEMORY_ERROR', 'NOT_STARTED')
KEY = re.compile(r'^(?P<mod>.+?)\.x(?P<sep>_|ǁ)(?P<rest>.+)__mutmut_(?P<n>\d+)$')


@dataclass
class Mutant:
    name: str            # mutmut key or PIT id
    module: str          # python module / java class
    function: str        # function, Class.method
    status: str
    line: int | None = None
    diff: str = ''
    fline: int | None = None       # first line of the function


@dataclass
class Step:
    tool: str            # 'python' / 'android'
    module: str
    functions: list[str] = field(default_factory=list)
    mutants: list[Mutant] = field(default_factory=list)
    untested: bool = False         # a step of functions no fast test runs (the job: a first test)


def short(text: str) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= MAX_DIFF else text[:MAX_DIFF - 1] + '…'


# --- python (mutmut) ----------------------------------------------------------------------------------------

def split_key(key: str) -> tuple[str, str, str]:
    """mutmut key -> (module, function shown, mangled function name without the __mutmut_N suffix)."""
    m = KEY.match(key)
    if not m:
        return key.rsplit('.', 1)[0], key, key
    rest = m['rest']
    shown = rest.replace('ǁ', '.').strip('.') if m['sep'] == 'ǁ' else rest
    return m['mod'], shown, 'x' + m['sep'] + rest


def function_sources(path: Path) -> dict[str, tuple[int, list[str]]]:
    """name -> (first line, source lines) of every function (also methods, nested ones) of a file."""
    text = path.read_text(encoding='utf-8')
    lines = text.splitlines()
    out = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.setdefault(node.name, (node.lineno, lines[node.lineno - 1:node.end_lineno]))
    return out


def original_lines(src: Path) -> dict[str, tuple[int, list[str]]]:
    """'func' / 'Class.method' -> (first line, lines) in the real tools/ source."""
    text = src.read_text(encoding='utf-8')
    lines = text.splitlines()
    out = {}

    def visit(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.setdefault(prefix + node.name, (node.lineno, lines[node.lineno - 1:node.end_lineno]))
            elif isinstance(node, ast.ClassDef):
                visit(node.body, prefix + node.name + '.')
    visit(ast.parse(text).body, '')
    return out


def one_line_diff(orig: list[str], mut: list[str]) -> tuple[str, int | None]:
    """'old  →  new' of a mutated function and the index (in orig) of the first changed line."""
    body_o, body_m = orig[1:], mut[1:]          # the def lines differ in the name only (or a default)
    if orig[0].split('(', 1)[-1] != mut[0].split('(', 1)[-1]:
        body_o, body_m = orig, mut
    first, minus, plus = None, [], []
    sm = difflib.SequenceMatcher(a=body_o, b=body_m, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        if first is None:
            first = i1 + (len(orig) - len(body_o) and 1)
        minus += [s.strip() for s in body_o[i1:i2]]
        plus += [s.strip() for s in body_m[j1:j2]]
    if body_o is orig:
        minus = [re.sub(r'^def \w+', 'def', s) for s in minus]
        plus = [re.sub(r'^def \w+', 'def', s) for s in plus]
    old, new = ' / '.join(minus), ' / '.join(plus)
    if len(old) + len(new) > MAX_DIFF - 10 and old and new:
        # a long line: only the changed part, in ⟨⟩, with a little context
        i = len(commonprefix([old, new]))
        j = len(commonprefix([old[i:][::-1], new[i:][::-1]]))
        ctx = 35
        left = ('…' if i > ctx else '') + old[max(0, i - ctx):i]
        right = old[len(old) - j:len(old) - j + ctx] + ('…' if j > ctx else '')
        return short(f'{left}⟨{old[i:len(old) - j]}⟩{right}  →  ⟨{new[i:len(new) - j]}⟩'), first
    return short(f"{old or '(nothing)'}  →  {new or '(removed)'}"), first


def python_mutants(work: Path) -> list[Mutant]:
    mutants = []
    src_root = work / 'mutants' / 'src'
    for meta in sorted(src_root.rglob('*.py.meta')):
        codes = json.loads(meta.read_text(encoding='utf-8'))['exit_code_by_key']
        mutated = meta.with_suffix('')                       # mutants/src/x.py
        rel = mutated.relative_to(src_root)
        real = ROOT / 'tools' / rel
        funcs = function_sources(mutated) if any(PY_STATUS.get(c, 'suspicious') in PY_TODO
                                                 for c in codes.values()) else {}
        origs = original_lines(real) if funcs and real.exists() else {}
        for key, code in codes.items():
            status = PY_STATUS.get(code, 'suspicious')
            module, shown, mangled = split_key(key)
            mt = Mutant(key, module, shown, status)
            if status in PY_TODO:
                n = key.rsplit('_', 1)[-1]
                orig, mut = funcs.get(mangled + '__mutmut_orig'), funcs.get(f'{mangled}__mutmut_{n}')
                if orig and mut:
                    mt.diff, idx = one_line_diff(orig[1], mut[1])
                    start = origs.get(shown, (None,))[0]
                    mt.fline = start
                    if start is not None and idx is not None:
                        mt.line = start + idx
            mutants.append(mt)
    return mutants


# --- android (PIT) ------------------------------------------------------------------------------------------

def java_mutants(xml: Path, src: Path) -> list[Mutant]:
    lines_by_file = {}
    out = []
    for m in ET.parse(xml).getroot().iter('mutation'):
        cls = m.findtext('mutatedClass')
        outer = cls.split('$', 1)[0].rsplit('.', 1)[-1]
        path = src / (m.findtext('mutatedClass').split('$', 1)[0].replace('.', '/') + '.java')
        if path not in lines_by_file:
            lines_by_file[path] = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
        line = int(m.findtext('lineNumber'))
        code = lines_by_file[path][line - 1].strip() if 0 < line <= len(lines_by_file[path]) else ''
        inner = cls.split('$', 1)[1] + '.' if '$' in cls else ''
        method = m.findtext('mutatedMethod')
        mutator = m.findtext('mutator').rsplit('.', 1)[-1]
        key = f'{outer}.{inner}{method} ~ {mutator} ~ {" ".join(code.split())}'
        out.append(Mutant(key, outer, inner + method, m.get('status'), line, short(m.findtext('description'))))
    return out


# --- known equivalent mutants -------------------------------------------------------------------------------

EQUIV_FILE = 'mutation-equivalent.md'
EQUIV_LINE = re.compile(r'^\s*-\s+`([^`]+)`')


def equivalents(path: Path) -> set[str]:
    """The mutant names / keys listed as ``- `name` - reason`` in docs/mutation-equivalent.md."""
    if not path.exists():
        return set()
    return {m[1].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m := EQUIV_LINE.match(line))}


def mark_equivalent(mutants: list[Mutant], known: set[str], todo) -> int:
    n = 0
    for m in mutants:
        if m.status in todo and m.name in known:
            m.status = 'equivalent'
            n += 1
    return n


UNTESTED_FUNCS = 15     # functions per "write a first test" step

# module -> decision about its untested functions, shown in its "first tests" steps and in the report
UNTESTED_HINTS = {
    'sjj_extract': (
        '**Decision: synthetic tests for every function.** sjj_extract.py is checked note for note against the '
        'real PDFs, but only by the `real_data` tests, which mutmut does not run (they need the gitignored, '
        'copyrighted testData/ and take minutes per mutant). So the functions get fast tests on hand-made input '
        'instead: a few glyphs / vector lines / text spans built in the test (like `tests/test_svg_score.py` does '
        'for the SVG reader, or `tests/test_stack_consensus.py`), checked against the exact expected result. '
        'Never copy material from a real PDF into a test.'),
}


def untested_steps(mutants: list[Mutant]) -> list[Step]:
    """The functions whose mutants no fast test reaches, a step per UNTESTED_FUNCS functions of a module."""
    by_mod = defaultdict(lambda: defaultdict(list))
    for m in mutants:
        if m.status == 'no tests':
            by_mod[m.module][m.function].append(m)
    steps = []
    for module in sorted(by_mod, key=lambda k: (-sum(map(len, by_mod[k].values())), k)):
        funcs = by_mod[module]
        order = sorted(funcs, key=lambda f: (funcs[f][0].fline or 0, f))
        for i in range(0, len(order), UNTESTED_FUNCS):
            st = Step('python', module, order[i:i + UNTESTED_FUNCS], untested=True)
            st.mutants = [x for f in st.functions for x in funcs[f]]
            steps.append(st)
    return steps


# --- steps --------------------------------------------------------------------------------------------------

def make_steps(tool: str, mutants: list[Mutant], todo) -> list[Step]:
    """One step per module, a big module split at function boundaries, small ones merged (the survivors; the
    'no tests' mutants of Python get untested_steps instead)."""
    by_mod = defaultdict(lambda: defaultdict(list))
    for m in mutants:
        if m.status in todo and m.status != 'no tests':
            by_mod[m.module][m.function].append(m)
    steps = []
    for module in sorted(by_mod, key=lambda k: (-sum(map(len, by_mod[k].values())), k)):
        funcs = by_mod[module]
        cur = Step(tool, module)
        for fn in sorted(funcs, key=lambda f: (min((x.line or 0) for x in funcs[f]), f)):
            ms = sorted(funcs[fn], key=lambda x: (x.line or 0, x.name))
            if len(ms) > 2 * STEP_SIZE:
                # a huge function: its own steps, in source order, about STEP_SIZE mutants each
                if cur.mutants:
                    steps.append(cur)
                    cur = Step(tool, module)
                parts = -(-len(ms) // STEP_SIZE)
                size = -(-len(ms) // parts)
                for p in range(parts):
                    chunk = ms[p * size:(p + 1) * size]
                    lines = [x.line for x in chunk if x.line]
                    where = f', L{min(lines)}-{max(lines)}' if lines else ''
                    steps.append(Step(tool, module, [f'{fn} (part {p + 1}/{parts}{where})'], chunk))
                continue
            if cur.mutants and len(cur.mutants) + len(funcs[fn]) > STEP_SIZE:
                steps.append(cur)
                cur = Step(tool, module)
            cur.functions.append(fn)
            cur.mutants += sorted(funcs[fn], key=lambda x: (x.line or 0, x.name))
        steps.append(cur)
    # merge the small steps (whole small modules) so that a step is never a handful of mutants
    merged, small = [], None
    for s in steps:
        if len(s.mutants) >= STEP_SIZE // 3:
            merged.append(s)
            continue
        if small and len(small.mutants) + len(s.mutants) <= STEP_SIZE:
            if s.module not in small.module.split(', '):
                small.module += ', ' + s.module
            small.functions += [f'{s.module.rsplit(".", 1)[-1]}: {f}' for f in s.functions]
            small.mutants += s.mutants
        else:
            small = Step(tool, s.module, [f'{s.module.rsplit(".", 1)[-1]}: {f}' for f in s.functions], s.mutants)
            merged.append(small)
    return merged


def py_rerun(step: Step) -> str:
    names = sorted({m.name.rsplit('__mutmut_', 1)[0] + '__mutmut_*' for m in step.mutants})
    pats = ' '.join(f'"{n}"' for n in names)
    return f'tests/run_mutation.sh {pats}' if len(pats) < 900 else \
        'tests/run_mutation.sh ' + ' '.join(f'"{m}.*"' for m in sorted({x.module for x in step.mutants}))


def java_rerun(step: Step) -> str:
    classes = ','.join(sorted({f'hu.sjj.tapmarker.{m}*' for m in {x.module for x in step.mutants}}))
    return f'cd android && ./gradlew mutationTest -PpitClasses={classes}'


def source_link(step: Step, m: Mutant) -> str:
    if m.line is None:
        return ''
    if step.tool == 'python':
        mod = m.module
        path = f'tools/{mod.replace(".", "/")}.py'
    else:
        path = f'android/app/src/main/java/hu/sjj/tapmarker/{m.module}.java'
    return f'[L{m.line}](../../{path}#L{m.line})'


HOW_KILL = [
    '1. Read the functions below in the source, and their tests (`grep` the function name in `tests/` or '
    '`android/app/src/test/`).',
    '2. For every mutant decide: **kill** it (a test that fails on the mutant and passes on the original: an exact '
    'value, a boundary, a branch not yet taken) or call it **equivalent** (no input can tell the two apart). Do not '
    'bend the program to kill a mutant; but when a mutant shows dead or redundant code, simplifying the code is the '
    'better fix.',
    "3. New Python tests go next to the module's existing tests (or `tests/test_mutation_<module>.py`), fast and "
    'synthetic (never `data/`); Android tests into the matching `*Test.java`. Keep the coverage targets '
    '(`python tests/run_coverage.py`, `cd android && ./gradlew coverageCheck`).',
]
HOW_UNTESTED = [
    '1. No fast test runs these functions (they may be run only by the `real_data`/`slow` tests, or by none). '
    'Read each function and decide: a fast, synthetic test that calls it (tmp_path, small hand-made inputs, '
    'fakes for the network / audio / GUI, never `data/`), or - for a pure command-line wrapper or a one-off '
    'research script - say in the outcome why it stays untested.',
    "2. Tests go next to the module's existing tests (or a new `tests/test_<module>.py`). Keep the coverage "
    'targets (`python tests/run_coverage.py`).',
]


def write_step(path: Path, no: int, step: Step):
    tool = 'Python (mutmut)' if step.tool == 'python' else 'Android (PIT)'
    rerun = py_rerun(step) if step.tool == 'python' else java_rerun(step)
    counts = Counter(m.status for m in step.mutants)
    what = ', '.join(f'{v} {k}' for k, v in counts.items())
    title = f'first tests for {step.module}' if step.untested else step.module
    how = HOW_UNTESTED if step.untested else HOW_KILL
    out = [f'# Mutation step {no:02d}: {title}', '',
           f'{tool}, {len(step.mutants)} mutants ({what}).', '']
    if step.untested and step.module in UNTESTED_HINTS:
        out += ['> ' + UNTESTED_HINTS[step.module], '']
    out += ['## How to do this step (fresh context)', ''] + how
    out += [f"{len(how) + 1}. Re-run just this step's mutants:", '',
            '   ```', f'   {rerun}', '   ```', '',
            '   Python: in WSL from the repository (`wsl -d Ubuntu-24.04`, then `cd /mnt/c/...`); the diff of a '
            "mutant: `tests/mutation_survivors.sh '<name regex>'`. Android: the result is "
            '`android/app/build/reports/pitest/index.html` (or `python tests/mutation_report.py --out <tmp dir>` '
            'for a step list of it).',
            f'{len(how) + 2}. Mutants that cannot be killed: add them to '
            f'[docs/{EQUIV_FILE}](../{EQUIV_FILE}) (`` - `<mutant>` - why ``; the generator then counts them as '
            'done). Write a short outcome at the end of this file, tick the step in '
            '[docs/mutation-report.md](../mutation-report.md) and commit.', '']
    if step.untested:
        out += ['## Functions', '', '| function | source | mutants |', '|---|---|---|']
        funcs = defaultdict(list)
        for m in step.mutants:
            funcs[m.function].append(m)
        for f in step.functions:
            first = funcs[f][0]
            link = source_link(step, Mutant('', first.module, f, '', first.fline)) if first.fline else ''
            out.append(f'| `{f}` | {link} | {len(funcs[f])} |')
    else:
        out += ['## Functions', ''] + [f'- `{f}`' for f in step.functions]
        out += ['', '## Mutants', '', '| mutant | status | source | change |', '|---|---|---|---|']
        for m in step.mutants:
            name = m.name.replace('|', '\\|')
            diff = m.diff.replace('|', '\\|') or '(no diff found)'
            diff = f'`{diff}`' if step.tool == 'python' else diff
            out.append(f'| `{name}` | {m.status} | {source_link(step, m)} | {diff} |')
    out += ['', '## Outcome', '', '_(fill in: killed by which tests / equivalent and why / left untested and why)_', '']
    path.write_text('\n'.join(out), encoding='utf-8', newline='\n')


def summary_rows(mutants: list[Mutant], killed: tuple, timeout: tuple) -> list[str]:
    by = defaultdict(Counter)
    for m in mutants:
        by[m.module][m.status] += 1
    rows = []
    tot = Counter()
    for mod in sorted(by):
        c = by[mod]
        tot.update(c)
        rows.append(row(mod, c, killed, timeout))
    rows.append(row('**total**', tot, killed, timeout))
    return rows


def row(name, c: Counter, killed, timeout) -> str:
    n = sum(c.values())
    k = sum(c[s] for s in killed)
    t = sum(c[s] for s in timeout)
    e = c['equivalent']
    rest = n - k - t - e
    pct = 100 * (k + t) / (n - e) if n - e else 0
    other = ', '.join(f'{v} {s}' for s, v in sorted(c.items()) if s not in killed + timeout + ('equivalent',))
    return f'| {name} | {n} | {k} | {t} | {e} | {rest} | {pct:.1f} % | {other} |'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--mutmut-dir', type=Path, help='work folder of tests/run_mutation.sh (e.g. via \\\\wsl.localhost)')
    ap.add_argument('--pit-xml', type=Path, default=ROOT / 'android/app/build/reports/pitest/mutations.xml')
    ap.add_argument('--out', type=Path, default=ROOT / 'docs')
    ap.add_argument('--skip-unchecked', action='store_true',
                    help='leave out the mutants mutmut never ran (a run limited to the changed functions)')
    ap.add_argument('--note', action='append', default=[], help='a paragraph about the run for the report')
    args = ap.parse_args(argv)

    py = python_mutants(args.mutmut_dir) if args.mutmut_dir else []
    if args.skip_unchecked:
        py = [m for m in py if m.status != 'not checked']
    java = java_mutants(args.pit_xml, ROOT / 'android/app/src/main/java') if args.pit_xml.exists() else []
    known = equivalents(ROOT / 'docs' / EQUIV_FILE)
    n_eq = mark_equivalent(py, known, PY_TODO) + mark_equivalent(java, known, JAVA_TODO)
    steps = make_steps('python', py, PY_TODO) + make_steps('android', java, JAVA_TODO) + untested_steps(py)

    step_dir = args.out / 'mutation-steps'
    step_dir.mkdir(parents=True, exist_ok=True)
    for old in step_dir.glob('step-*.md'):
        old.unlink()
    for no, s in enumerate(steps, 1):
        write_step(step_dir / f'step-{no:02d}.md', no, s)

    today = datetime.date.today().isoformat()
    head = ('| module | mutants | killed | timeout | equivalent | to do | killed+timeout | to do by status |\n'
            '|---|---|---|---|---|---|---|---|')
    out = ['# Mutation testing report', '',
           f'Full run of {today}: every module of `tools/` (mutmut 3, `tests/run_mutation.sh`, the fast tests: '
           '`not slow and not real_data`) and every class of the Android app (PIT 1.17, STRONGER mutators, '
           '`cd android && ./gradlew mutationTest`). Timeouts count as killed; the percentage leaves the known '
           'equivalent mutants out. Generated by `tests/mutation_report.py` (the command is at the top of that '
           'file); regenerate it after a new full run - that rewrites the step files, so lasting decisions go into '
           f'[{EQUIV_FILE}]({EQUIV_FILE}) ({n_eq} mutants of this run are listed there).', '']
    for mod, hint in UNTESTED_HINTS.items():
        if any(s.untested and s.module == mod for s in steps):
            out += [f'`{mod}`: {hint}', '']
    for note in args.note:
        out += [note, '']
    out += ['## How to use it', '',
            'Each step below is a self-contained work item for a fresh context: "open docs/mutation-steps/step-NN.md '
            'and do it". The file says which functions to read, how to re-run only its mutants and lists every mutant '
            'still alive as a one-line diff with a link to the source line. The steps are independent; tick one here '
            'when it is done. The **first tests** steps are functions that no fast test runs at all: there the job '
            'is a first test (their mutants are counted, not listed - the re-run after the test shows the survivors).',
            '']
    if py:
        out += ['## Python (mutmut)', '', head] + summary_rows(py, ('killed',), ('timeout',)) + ['']
    if java:
        out += ['## Android (PIT)', '', head] + summary_rows(java, ('KILLED',), ('TIMED_OUT',)) + ['']
    out += ['## Steps', '']
    section = None
    for no, s in enumerate(steps, 1):
        sec = 'First tests (Python functions no fast test runs)' if s.untested else \
            'Python survivors' if s.tool == 'python' else 'Android survivors'
        if sec != section:
            out += (['', f'### {sec}', ''] if section else [f'### {sec}', ''])
            section = sec
        c = Counter(m.status for m in s.mutants)
        what = ', '.join(f'{v} {k.lower()}' for k, v in c.items())
        funcs = ', '.join(s.functions[:6]) + (f' (+{len(s.functions) - 6})' if len(s.functions) > 6 else '')
        out.append(f'- [ ] [Step {no:02d}](mutation-steps/step-{no:02d}.md) `{s.module}`: {what} - {funcs}')
    out.append('')
    (args.out / 'mutation-report.md').write_text('\n'.join(out), encoding='utf-8', newline='\n')
    print(f'{len(py)} python, {len(java)} android mutants, {n_eq} known equivalent, {len(steps)} steps -> '
          f'{args.out / "mutation-report.md"}')


if __name__ == '__main__':
    main()
