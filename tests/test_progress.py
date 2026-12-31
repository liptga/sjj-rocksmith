"""sjjrs/progress.py: the `##PROGRESS` lines the tools print for the window's progress bar, and how a parent hands
its child a part of the bar."""
import pytest

from sjjrs import progress


def test_nothing_is_printed_without_a_window(capsys):
    progress.report(0.5, 'x', env={})
    assert capsys.readouterr().out == ''
    assert not progress.enabled({})
    env = {'A': '1'}
    assert progress.child_env(env, 0.2, 0.4, 'x') is env           # unchanged: no window listens


def test_a_report_is_mapped_into_the_tools_part_of_the_bar(capsys):
    env = {progress.ENV_VAR: '0.2:0.6'}
    progress.report(0.5, 'song 3 (3/6)', env=env)
    assert capsys.readouterr().out == '##PROGRESS 0.4000 song 3 (3/6)\n'
    progress.report(2.0, env=env)                                   # clamped to the end of its part
    assert capsys.readouterr().out == '##PROGRESS 0.6000\n'
    progress.report(-1, 'a', env=env)
    assert capsys.readouterr().out == '##PROGRESS 0.2000 a\n'


def test_the_parents_label_comes_before_the_tools_text(capsys):
    env = {progress.ENV_VAR: '0:1', progress.LABEL_VAR: 'Step 2/4: Recordings'}
    progress.report(0.25, 'recording 7 (1/4)', env=env)
    assert capsys.readouterr().out == '##PROGRESS 0.2500 Step 2/4: Recordings - recording 7 (1/4)\n'
    progress.report(0.5, env=env)
    assert capsys.readouterr().out == '##PROGRESS 0.5000 Step 2/4: Recordings\n'


@pytest.mark.parametrize('value', ['', 'x', '0.5', '0.6:0.2', '-0.1:0.5', '0.2:1.5', '0.1:0.2:0.3'])
def test_an_invalid_window_means_the_whole_bar(value):
    assert progress.window({progress.ENV_VAR: value}) == (0.0, 1.0)
    assert progress.window({}) == (0.0, 1.0)


def test_parts_nest(monkeypatch):
    base = {progress.ENV_VAR: '0.2:0.6'}
    step = progress.child_env(base, 0.5, 1.0, 'Step 2/2')            # the second half of the parent's part: 0.4..0.6
    assert progress.window(step) == pytest.approx((0.4, 0.6))
    assert step[progress.LABEL_VAR] == 'Step 2/2'
    assert progress.window(progress.child_env(step, 0.0, 0.5)) == pytest.approx((0.4, 0.5))
    assert progress.LABEL_VAR not in progress.child_env(base, 0, 1)
    monkeypatch.setenv(progress.LABEL_VAR, 'old')                    # so that monkeypatch removes it again afterwards
    monkeypatch.setenv(progress.ENV_VAR, '0:0.5')
    progress.enter(0.5, 1.0, 'x')                                    # the process's own environment
    assert progress.window() == pytest.approx((0.25, 0.5))
    assert progress.label() == 'x'


def test_parse_takes_the_progress_lines_only():
    assert progress.parse('##PROGRESS 0.4000 Step 2/4: Recordings - recording 7\n') == (
        0.4, 'Step 2/4: Recordings - recording 7')
    assert progress.parse('##PROGRESS 1') == (1.0, '')
    assert progress.parse('##PROGRESS 7.5 over') == (1.0, 'over')
    for line in ('hello', '  ## PROGRESS 0.5 x', '##PROGRESS x', '##PROGRESSIVE 0.5', ''):
        assert progress.parse(line) is None
