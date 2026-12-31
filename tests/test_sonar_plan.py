"""The offline parts of tests/sonar_plan.py and tests/sonar_agents.py: grouping the issues into steps, the plan document
(render / read back / show) and the driver's small helpers. Nothing here talks to the Sonar server."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sonar_agents as SA  # noqa: E402
import sonar_plan as SP  # noqa: E402


def issue(rule, file, line, impact='MEDIUM', key=None):
    return {'key': key or f'{rule}-{file}-{line}', 'rule': rule, 'file': file, 'line': line, 'message': f'msg {line}',
            'impact': impact}


def test_the_steps_run_from_productive_to_test_code_and_from_high_to_low_impact():
    issues = [issue('python:S9073', 'tests/test_a.py', 3), issue('python:S1481', 'tools/a.py', 5, 'LOW'),
              issue('python:S117', 'tools/b.py', 9, 'MEDIUM'), issue('python:S3776', 'tools/c.py', 1, 'HIGH')]
    steps = SP.build_steps(issues)
    assert [(s['phase'], s['rule']) for s in steps] == [
        ('A', 'python:S3776'), ('B', 'python:S117'), ('C', 'python:S1481'), ('D', 'python:S9073')]
    assert [s['no'] for s in steps] == [1, 2, 3, 4]


def test_a_step_is_capped_by_issues_and_files_and_never_mixes_rules():
    many = [issue('python:S117', f'tools/f{i}.py', 1) for i in range(5)]        # 5 files: at most MAX_FILES per step
    steps = SP.build_steps(many)
    assert [len(s['files']) for s in steps] == [SP.MAX_FILES, 2]
    one_file = [issue('python:S117', 'tools/a.py', n) for n in range(SP.DEFAULT_CAP + 1)]
    assert [len(s['issues']) for s in SP.build_steps(one_file)] == [SP.DEFAULT_CAP, 1]
    cx = [issue('python:S3776', 'tools/a.py', n, 'HIGH') for n in range(5)]
    assert [len(s['issues']) for s in SP.build_steps(cx)] == [2, 2, 1]           # complexity: two functions per step
    mixed = SP.build_steps([issue('python:S117', 'tools/a.py', 1), issue('python:S1481', 'tools/a.py', 2)])
    assert len(mixed) == 2


def test_test_phase_rules_take_many_files_in_one_step():
    steps = SP.build_steps([issue('python:S9073', f'tests/test_{i}.py', 1) for i in range(10)])
    assert len(steps) == 1
    assert len(steps[0]['files']) == 10


def test_the_verify_command_names_the_tests_that_import_the_module(tmp_path):
    (tmp_path / 'test_one.py').write_text('from textmatch import x\n', encoding='utf-8')
    (tmp_path / 'test_two.py').write_text('import sjjrs.textmatch\n', encoding='utf-8')
    (tmp_path / 'test_three.py').write_text('# textmatch only in a comment\n', encoding='utf-8')
    (tmp_path / 'test_textmatch_extra.py').write_text('', encoding='utf-8')
    tests = sorted(tmp_path.glob('test_*.py'))
    assert SP.related_tests(['tools/sjjrs/textmatch.py'], tests) == [
        'tests/test_one.py', 'tests/test_textmatch_extra.py', 'tests/test_two.py']
    step = {'files': ['tools/sjjrs/textmatch.py']}
    assert SP.verify_command(step, tests) == (
        'python -m pytest -q -x tests/test_one.py tests/test_textmatch_extra.py tests/test_two.py')
    fallback = SP.verify_command({'files': ['tools/nothing.py']}, tests)
    assert fallback == SP.full_suite_command()
    assert fallback.startswith('python -m pytest -q -x -m "not network and not slow" -n 4 ')
    assert '--ignore=tests/test_sjj_gui.py' in fallback
    assert SP.verify_command({'files': ['android/app/src/main/java/A.java']}) == (
        'cd android && ./gradlew testDebugUnitTest')
    assert SP.verify_command({'files': ['tests/test_x.py']}) == 'python -m pytest -q -x tests/test_x.py'


@pytest.fixture
def plan_text(monkeypatch):
    monkeypatch.setattr(SP, 'project', lambda: 'proj')
    issues = [issue('python:S117', 'tools/a.py', 4, 'MEDIUM'), issue('java:S1659', 'android/A.java', 7, 'LOW'),
              issue('python:S9073', 'tests/test_a.py', 2)]
    return SP.render(issues, {'python:S117': 'naming', 'java:S1659': 'one per line', 'python:S9073': 'split'}, None, [])


def test_the_plan_can_be_read_back(plan_text):
    steps = SP.plan_steps(plan_text)
    assert [(s['no'], s['done'], s['rule'], s['files']) for s in steps] == [
        (1, False, 'python:S117', ['tools/a.py']), (2, False, 'java:S1659', ['android/A.java']),
        (3, False, 'python:S9073', ['tests/test_a.py'])]
    assert steps[1]['verify'] == 'cd android && ./gradlew testDebugUnitTest'
    assert '3 issues in 3 steps' in plan_text
    assert plan_text.rstrip().endswith('- Step 0 (plan): nothing yet.')


def test_show_prints_the_how_to_the_step_and_the_log_only(plan_text):
    out = SP.show(2, plan_text)
    assert '## How to do a step' in out
    assert '### Step 2:' in out
    assert '## Log' in out
    assert '### Step 1:' not in out
    assert '### Step 3:' not in out
    assert '## Phases' not in out
    with pytest.raises(SystemExit):
        SP.show(9, plan_text)


def test_the_log_survives_a_regeneration(plan_text, monkeypatch):
    old = SP.log_section(plan_text) + '- Step 1: renamed foo to bar\n'
    new = SP.render([issue('python:S117', 'tools/a.py', 4)], {}, old, [])
    assert new.rstrip().endswith('- Step 1: renamed foo to bar')


def test_ticking_a_step_changes_only_its_list_line(plan_text, tmp_path, monkeypatch):
    f = tmp_path / 'plan.md'
    f.write_text(plan_text, encoding='utf-8')
    monkeypatch.setattr(SA, 'PLAN', f)
    SA.set_tick(2, True)
    assert [s['done'] for s in SP.plan_steps(f.read_text(encoding='utf-8'))] == [False, True, False]
    SA.set_tick(2, False)
    assert f.read_text(encoding='utf-8') == plan_text
    with pytest.raises(SystemExit):
        SA.set_tick(9, True)


def test_the_driver_picks_the_next_unticked_steps():
    steps = {1: {'done': True}, 2: {'done': False}, 3: {'done': False}, 4: {'done': False}}
    assert SA.next_steps(2, steps) == [2, 3]
    assert SA.parse_numbers(['1-3'], steps) == [2, 3]
    with pytest.raises(SystemExit):
        SA.parse_numbers(['9'], steps)


def test_the_verify_command_of_a_python_step_deselects_the_baseline_failures():
    argv, cwd, _ = SA.verify_argv('python -m pytest -q -x -m "not network and not slow"')
    assert argv[0] == sys.executable
    assert argv[1:4] == ['-m', 'pytest', '-q']
    assert 'not network and not slow' in argv
    assert argv.count('--deselect') == len(SA.BASELINE_FAILS)
    assert cwd == SA.ROOT
    argv, cwd, _ = SA.verify_argv('cd android && ./gradlew testDebugUnitTest')
    assert argv[1] == 'testDebugUnitTest'
    assert cwd == SA.ROOT / 'android'


def test_the_summary_line_of_an_answer():
    assert SA.summary('done\nSUMMARY: renamed it') == 'renamed it'
    assert SA.summary('no summary here') == 'no summary here'
    assert SA.summary('') == ''


def test_html_of_a_rule_description_becomes_text():
    assert SP.strip_html('<p>Use <code>x</code> &amp; y</p><ul><li>one</li><li>two</li></ul>') == 'Use x & y\n- one\n- two'


def test_transient_claude_errors_are_recognised():
    assert SA.transient('Failed to authenticate. API Error: 403 Attention Required! | Cloudflare')
    assert SA.transient('API Error: 529 overloaded_error')
    assert not SA.transient('Error: Reached max budget')


def test_a_dropped_anchor_bracket_is_repaired_before_the_structure_check(plan_text, tmp_path, monkeypatch):
    f = tmp_path / 'plan.md'
    f.write_text(plan_text.replace('<a id="step-2"></a>', '<a id="step-2"</a>'), encoding='utf-8')
    monkeypatch.setattr(SA, 'PLAN', f)
    SA.check_plan()
    assert f.read_text(encoding='utf-8') == plan_text
    f.write_text(plan_text.replace('## Log', '## Lug'), encoding='utf-8')
    with pytest.raises(SystemExit):
        SA.check_plan()
