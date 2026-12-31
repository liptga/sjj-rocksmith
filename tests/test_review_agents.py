"""The offline parts of tests/review_agents.py: reading docs/code-review-tasks.md (the steps, what an agent is shown,
the verify commands), ticking a step, and running a verify command. No claude call and no git command is made."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_agents as RA  # noqa: E402

DOC = """# Plan

## How to do a task

1. Read it.

## Tasks

- [x] 1. first thing
- [ ] 2. second thing
- [ ] 20. late thing
- [ ] 3. third thing

- [ ] X1. `pkg/model.py`
- [ ] X2. `pkg/text.py`
- [ ] A1. `Spec.java`

---

### Task 1. first thing

**Verify.** `python -m pytest tests/test_a.py -q`

---

### Task 2. second thing

Body of two.

**Verify.** By hand first, then
`python -m pytest tests/test_b.py -q -k "x or y"`, then `python tools/other.py`.

**Out of scope.** `python -m pytest tests/not_this.py`

---

### Task 3. third thing

**Verify.** Look at it.

---

### Task 20. late thing

**Verify.** `python -m pytest tests/test_c.py -q`

---

## E. Splitting

### How to do a move step

Move it.

### E1. the extractor

| X1 | model |

**Verify (every step).**
`python -m pytest tests -q -k "extract"`, then more.

### E3. the activity

**Verify (every step).** `cd android && ./gradlew testDebugUnitTest coverageCheck`

## Log

- 1: a helper was added
"""


@pytest.fixture
def plan(tmp_path, monkeypatch):
    p = tmp_path / 'plan.md'
    p.write_text(DOC, encoding='utf-8')
    monkeypatch.setattr(RA, 'PLAN', p)
    monkeypatch.setattr(RA, 'VERIFY', {})
    return p


def test_the_steps_are_read_in_the_order_of_the_list(plan):
    steps = RA.plan_steps()
    assert [s['id'] for s in steps] == ['1', '2', '20', '3', 'X1', 'X2', 'A1']
    assert [s['done'] for s in steps] == [True] + [False] * 6
    assert steps[4]['title'] == '`pkg/model.py`'


def test_show_of_a_task_has_the_how_to_the_task_and_the_log_only(plan):
    text = RA.show('2')
    assert '## How to do a task' in text
    assert 'Body of two.' in text
    assert 'a helper was added' in text
    assert 'Task 1.' not in text
    assert 'Task 3.' not in text
    assert 'Task 20.' not in text
    assert 'move step' not in text
    assert '---' not in text


def test_task_2_is_not_mistaken_for_task_20(plan):
    assert 'late thing' in RA.show('20')
    assert 'Body of two.' not in RA.show('20')


def test_show_of_a_split_step_adds_the_move_rules_and_its_plan(plan):
    text = RA.show('X2')
    assert 'How to do a move step' in text
    assert 'YOUR STEP IS X2' in text
    assert '### E1. the extractor' in text
    assert 'the activity' not in text
    assert 'a helper was added' in text


def test_the_verify_command_is_the_first_pytest_line_of_the_verify_paragraph(plan):
    assert RA.verify_commands('2') == ['python -m pytest tests/test_b.py -q -k "x or y"']
    assert RA.verify_commands('X1') == ['python -m pytest tests -q -k "extract"']
    assert RA.verify_commands('A1')[0][1:] == ['testDebugUnitTest', 'coverageCheck']


def test_a_step_without_a_verify_command_stops_the_driver(plan, monkeypatch):
    with pytest.raises(SystemExit, match='task 3'):
        RA.verify_commands('3')
    monkeypatch.setattr(RA, 'VERIFY', {'3': ['python tools/x.py']})
    assert RA.verify_commands('3') == ['python tools/x.py']


def test_expand_takes_ranges_inside_a_series_and_skips_ticked_steps(plan, capsys):
    steps = RA.plan_steps()
    assert RA.expand(['1-3', 'x1-x2', 'A1'], steps) == ['2', '3', 'X1', 'X2', 'A1']
    assert 'task 1: already ticked' in capsys.readouterr().out
    assert RA.expand(['2-20'], steps) == ['2', '20', '3']
    for bad in (['9'], ['2-X1'], ['X1-A1']):
        with pytest.raises(SystemExit):
            RA.expand(bad, steps)


def test_set_tick_ticks_exactly_one_line(plan):
    RA.set_tick('2')
    assert [s['done'] for s in RA.plan_steps()][:3] == [True, True, False]
    with pytest.raises(SystemExit):
        RA.set_tick('2')


def test_check_plan_accepts_a_log_entry_and_refuses_a_changed_list(plan):
    before = RA.plan_steps()
    plan.write_text(DOC + '- 2: another helper\n', encoding='utf-8')
    RA.check_plan(before)
    plan.write_text(DOC.replace('- [ ] 3. third thing\n', ''), encoding='utf-8')
    with pytest.raises(SystemExit, match='damaged'):
        RA.check_plan(before)
    plan.write_text(DOC.replace('### Task 3. third thing', '### Third thing'), encoding='utf-8')
    with pytest.raises(SystemExit):
        RA.check_plan(before)


def test_command_swaps_in_this_python_and_reads_the_must_fail_mark(monkeypatch):
    monkeypatch.setattr(RA, 'BASELINE_FAILS', ['tests/test_x.py::test_y'])
    argv, fail, cwd, _ = RA.command('python -m pytest tests/test_a.py -q -k "a or b"')
    assert argv == [sys.executable, '-m', 'pytest', 'tests/test_a.py', '-q', '-k', 'a or b', '--deselect',
                    'tests/test_x.py::test_y']
    assert not fail
    assert cwd == RA.ROOT
    argv, fail, _, _ = RA.command(['!', 'cmd', '/c', 'start.cmd'])
    assert argv == ['cmd', '/c', 'start.cmd']
    assert fail
    assert RA.command([RA.SA.gradlew(), 'testDebugUnitTest'])[2] == RA.ROOT / 'android'


def test_run_logged_judges_by_the_exit_code(tmp_path):
    good, bad = [sys.executable, '-c', 'print("fine")'], [sys.executable, '-c', 'import sys; print("oops"); sys.exit(3)']
    assert RA.run_logged(good, tmp_path / 'a.log')[0::2] == (True, 'fine')
    ok, how, out = RA.run_logged(bad, tmp_path / 'b.log')
    assert (ok, how, out) == (False, 'exit 3', 'oops')
    assert RA.run_logged(['!', *bad], tmp_path / 'c.log')[0] is True
    ok, how, _ = RA.run_logged(['!', *good], tmp_path / 'd.log')
    assert not ok
    assert 'must fail' in how
    assert RA.run_logged(['no-such-program-xyz'], tmp_path / 'e.log')[0] is False


def test_normalised_ignores_the_date_and_the_random_ids_of_musicxml_only(tmp_path):
    a, b, c = tmp_path / 'a.musicxml', tmp_path / 'b.musicxml', tmp_path / 'c.musicxml'
    ids = [bytes([ch]) * 32 for ch in b'abcd']
    doc = b'<x><encoding-date>%s</encoding-date><p id="P%s"/><i id="I%s"/><p id="P%s"/><part id="P%s"/><n id="P1"/></x>'
    a.write_bytes(doc % (b'2026-11-15', ids[0], ids[1], ids[2], ids[0]))
    b.write_bytes(doc % (b'2026-11-16', ids[3], ids[0], ids[1], ids[3]))
    c.write_bytes(doc % (b'2026-11-15', ids[0], ids[1], ids[2], ids[2]))        # the part refers to the other id
    assert RA.normalised(a) == RA.normalised(b) != RA.normalised(c)
    assert b'id="P1"' in RA.normalised(a)
    j = tmp_path / 'r.json'
    j.write_bytes(b'<encoding-date>1</encoding-date>')
    assert RA.normalised(j) == j.read_bytes()


def test_the_first_prompt_names_the_step_and_the_extra_checks_of_a_split_step(plan):
    assert '--show 2`' in RA.first_prompt('2')
    assert 'run_coverage' not in RA.first_prompt('2').split('verify commands for')[1]
    tail = RA.first_prompt('X1').split('verify commands for')[1]
    assert 'run_coverage.py' in tail
    assert 'identical' in tail


def test_manual_notes_are_per_step_or_per_series():
    assert RA.manual_of('G4') == RA.MANUAL['G']
    assert RA.manual_of('A6')
    assert RA.manual_of('X1') is None
