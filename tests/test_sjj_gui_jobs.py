"""tools/sjj_gui.py: InfoDialog.choose, App job runner and the small callbacks
(run on fake `self` objects, no Tk window needed)."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sjj_gui as g  # noqa: E402
import sjjgui.requirements  # noqa: E402


# ------------------------------------------------------------------ InfoDialog.choose
def test_info_dialog_choose_dir_and_file(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(g.filedialog, 'askdirectory', lambda **k: seen.append(('dir', k)) or str(tmp_path))
    monkeypatch.setattr(g.filedialog, 'askopenfilename', lambda **k: seen.append(('file', k)) or str(tmp_path / 'a.exe'))
    sets, checks = [], []
    app = SimpleNamespace(settings=SimpleNamespace(set=lambda k, v: sets.append((k, v))),
                          check_requirements=lambda: checks.append(1))
    dlg = SimpleNamespace(destroyed=0)
    dlg.destroy = lambda: setattr(dlg, 'destroyed', dlg.destroyed + 1)
    g.InfoDialog.choose(dlg, app, SimpleNamespace(choose='dir', hint='Pick it', key='jdk'))
    assert seen[-1] == ('dir', {'title': 'Pick it', 'parent': dlg})
    assert sets == [('path_jdk', str(tmp_path))]
    assert checks == [1]
    assert dlg.destroyed == 1
    g.InfoDialog.choose(dlg, app, SimpleNamespace(choose='file', hint='Pick exe', key='git'))
    kind, kw = seen[-1]
    assert kind == 'file'
    assert kw == {'title': 'Pick exe', 'parent': dlg, 'filetypes': [('Program', '*.exe'), ('All', '*.*')]}
    assert sets[-1] == ('path_git', str(tmp_path / 'a.exe'))
    assert dlg.destroyed == 2


def test_info_dialog_choose_cancelled_changes_nothing(monkeypatch):
    monkeypatch.setattr(g.filedialog, 'askdirectory', lambda **k: '')
    app = SimpleNamespace(settings=SimpleNamespace(set=lambda k, v: pytest.fail('set')),
                          check_requirements=lambda: pytest.fail('check'))
    dlg = SimpleNamespace(destroy=lambda: pytest.fail('destroy'))
    g.InfoDialog.choose(dlg, app, SimpleNamespace(choose='dir', hint='h', key='k'))


# ------------------------------------------------------------------ App.begin
def make_begin_app(accepted, monkeypatch):
    log = []
    app = SimpleNamespace(root=SimpleNamespace(destroy=lambda: log.append('destroy')), settings=object(),
                          log=lambda t: log.append(t), check_requirements=lambda: log.append('check'))
    args = []
    monkeypatch.setattr(g, 'agreement_dialog', lambda root, settings: args.append((root, settings)) or accepted)
    return app, log, args


def test_begin_accepted_logs_and_checks(monkeypatch):
    app, log, args = make_begin_app(True, monkeypatch)
    g.App.begin(app)
    assert args == [(app.root, app.settings)]
    assert log == ['Agreement accepted. Generated files are for personal use only and must not be shared.', 'check']


def test_begin_declined_destroys_the_window_only(monkeypatch):
    app, log, _ = make_begin_app(False, monkeypatch)
    g.App.begin(app)
    assert log == ['destroy']


# ------------------------------------------------------------------ App.run_jobs
class FakeProc:
    def __init__(self, lines, rc):
        self.stdout, self.rc = lines, rc

    def wait(self):
        return self.rc


def make_job_app():
    """A JobRunner whose collaborators write into one event list (the console, set_busy, jobs_done)."""
    ev, busy = [], []
    runner = g.JobRunner(lambda ms, fn: ev.append(('after', ms)), ev.append, busy.append, lambda: {'E': '1'})
    runner.proc = 'old'
    runner.busy_calls = busy
    runner.call_in_ui = lambda fn: (ev.append('ui'), fn())
    runner.jobs_done = lambda ok, done: ev.append(('done', ok, done))
    runner.log = lambda t: ev.append(t)
    return runner, ev


class SyncThread:
    started = []

    def __init__(self, target, daemon=None):
        self.target, self.daemon = target, daemon

    def start(self):
        SyncThread.started.append(self.daemon)
        self.target()


def test_run_jobs_runs_each_job_with_its_arguments_and_logs_failures(monkeypatch, tmp_path):
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.threading, 'Thread', SyncThread)
    monkeypatch.setattr(SyncThread, 'started', [])
    popens = []
    results = iter([(['a\n', 'b\n'], 0), (['x\n'], 3), (['y\n'], 0)])

    def popen(argv, **kw):
        popens.append((argv, kw))
        lines, rc = next(results)
        return FakeProc(lines, rc)

    monkeypatch.setattr(g.subprocess, 'Popen', popen)
    app, ev = make_job_app()
    done = object()
    app.run_jobs([('One', ['s1.py', 5], True), ('Two', ['s2.py'], False), ('Three', ['s3.py'], True)], done)
    assert app.busy_calls == [True]
    assert SyncThread.started == [True]
    assert popens[0][0] == [sys.executable, '-u', 's1.py', '5']
    assert popens[0][1] == {'cwd': tmp_path, 'env': {'E': '1', 'SJJ_PROGRESS_RANGE': '0.000000:0.333333'}, 'stdout': subprocess.PIPE,
                            'stderr': subprocess.STDOUT, 'text': True, 'encoding': 'utf-8', 'errors': 'replace',
                            'creationflags': g.NOWIN, **({} if os.name == 'nt' else {'start_new_session': True})}
    assert ev == ['\n=== One', 'a\n', 'b\n', '\n=== Two', 'x\n', '--- "Two" ended with errors (exit code 3)',
                  '\n=== Three', 'y\n', 'ui', ('done', True, done)]
    assert app.proc is None


def test_run_jobs_stops_after_a_fatal_failure_and_survives_oserror(monkeypatch, tmp_path):
    monkeypatch.setattr(g.threading, 'Thread', SyncThread)
    calls = []

    def popen(argv, **kw):
        calls.append(argv[2])
        if argv[2] == 'bad.py':
            raise OSError('boom')
        return FakeProc([], 1)

    monkeypatch.setattr(g.subprocess, 'Popen', popen)
    app, ev = make_job_app()
    app.run_jobs([('Bad', ['bad.py'], False), ('Fatal', ['f.py'], True), ('Never', ['n.py'], True)], 'd')
    assert calls == ['bad.py', 'f.py']
    assert ev == ['\n=== Bad', 'cannot run: boom', '--- "Bad" ended with errors (exit code 1)',
                  '\n=== Fatal', '--- "Fatal" ended with errors (exit code 1)', 'ui', ('done', False, 'd')]


# ------------------------------------------------------------------ small callbacks
def test_pump_appends_the_log_lines_before_running_the_ui_calls_and_reschedules():
    ev = []
    runner = g.JobRunner(lambda ms, fn: ev.append(('after', ms, fn)), lambda t: ev.append(('line', t)), None, None)
    runner.call_in_ui(lambda: ev.append('ui'))
    runner.log('a\n')
    runner.log('b\n')
    runner.pump()
    assert ev == [('line', 'a\n'), ('line', 'b\n'), 'ui', ('after', 100, runner.pump)]


def test_app_delegates_the_job_attributes_to_its_runner():
    runner = g.JobRunner(None, None, None, None)
    app = SimpleNamespace(jobs=runner)
    runner.proc = 'p'
    assert g.App.proc.fget(app) == 'p'
    g.App.proc.fset(app, None)
    assert runner.proc is None
    assert g.App.log_q.fget(app) is runner.log_q
    assert g.App.ui_q.fget(app) is runner.ui_q
    g.App.log(app, 'x')
    assert runner.log_q.get_nowait() == 'x'
    called = []
    g.App.call_in_ui(app, lambda: called.append(1))
    runner.ui_q.get_nowait()()
    assert called == [1]


def test_jobs_done_messages_and_callback():
    log, dones, busy = [], [], []
    runner = g.JobRunner(None, None, busy.append, None)
    runner.log = log.append
    runner.jobs_done(True, dones.append)
    runner.jobs_done(False, dones.append)
    assert busy == [False, False]
    assert dones == [True, False]
    assert log == ['Finished.', 'Stopped because of an error, see the messages above.']


def test_download_jobs_and_done_messages(monkeypatch):
    log, chosen, captured = [], [], []
    app = SimpleNamespace(lang=SimpleNamespace(get=lambda: 'E'), log=log.append,
                          language_chosen=lambda: chosen.append(1),
                          run_jobs=lambda jobs, done: captured.append((jobs, done)))
    g.App.download(app)
    jobs, done = captured[0]
    ma = g.HERE / 'make_all.py'
    assert jobs == [('Songbook PDF and JW Library file (English)',
                     [ma, '--lang', 'E', '--from-step', 'pdf', '--to-step', 'jwpub'], True, 1),
                    ('Recordings, their metadata (markers, hashes) and the song texts of the EPUB',
                     [ma, '--lang', 'E', '--from-step', 'mp3', '--to-step', 'text'], True, 4)]       # the weights: the share of the bar
    done(True)
    done(False)
    assert log == ['Resources are ready. The song list is on the right.', 'Download again later: finished files are kept.']
    assert chosen == [1, 1]


def test_pipeline_done(tmp_path):
    ev, btn = [], []
    app = SimpleNamespace(finished=None, refresh_list=lambda: ev.append('refresh'),
                          update_open_button=lambda: ev.append('update'), log=ev.append,
                          dlc_folder=lambda: tmp_path,
                          btn_open=SimpleNamespace(configure=lambda **k: btn.append(k)))
    g.App.pipeline_done(app, False)
    assert app.finished is False
    assert ev == ['refresh', 'update']
    assert btn == []
    ev.clear()
    g.App.pipeline_done(app, True)
    assert app.finished is True
    assert btn == [{'state': 'normal'}]
    assert ev == ['refresh', 'update',
                  f'Done. The Rocksmith packages are in {tmp_path} - copy them into the "dlc" folder of Rocksmith.']


def test_check_track_done():
    ev = []
    app = SimpleNamespace(refresh_list=lambda: ev.append('refresh'), log=ev.append)
    g.App.check_track_done(app, False)
    assert ev == ['refresh']
    g.App.check_track_done(app, True)
    assert ev == ['refresh', 'refresh', 'Arrangement previews are ready. Press the play icon in the song list to listen.']


def test_open_folder_only_when_it_exists(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(g, 'show_folder', shown.append)
    g.App.open_folder(SimpleNamespace(dlc_folder=lambda: tmp_path / 'missing'))
    assert shown == []
    g.App.open_folder(SimpleNamespace(dlc_folder=lambda: tmp_path))
    assert shown == [tmp_path]


def test_main_builds_the_app_and_runs_the_loop(monkeypatch):
    ev = []

    class Root:
        def protocol(self, name, fn):
            ev.append(('protocol', name, fn))

        def mainloop(self):
            ev.append('mainloop')

    root = Root()
    app = SimpleNamespace(on_close=lambda: None, callback_failed=lambda *a: None,
                          logfile=SimpleNamespace(close=lambda: ev.append('log closed')))
    monkeypatch.setattr(g.tk, 'Tk', lambda: root)
    monkeypatch.setattr(g, 'App', lambda r: ev.append(('app', r)) or app)
    g.main()
    assert ev == [('app', root), ('protocol', 'WM_DELETE_WINDOW', app.on_close), 'mainloop', 'log closed']
    assert root.report_callback_exception is app.callback_failed


class KillProc:
    def __init__(self, finished=False):
        self.pid, self.finished, self.terminated = 4242, finished, 0

    def poll(self):
        return 0 if self.finished else None

    def terminate(self):
        self.terminated += 1


def test_kill_tree_on_windows_runs_taskkill_for_the_whole_tree(monkeypatch):
    calls = []
    monkeypatch.setattr(g.os, 'name', 'nt')
    monkeypatch.setattr(g.subprocess, 'run',
                        lambda argv, **kw: calls.append((argv, kw)) or SimpleNamespace(returncode=0))
    proc = KillProc()
    g.kill_tree(proc)
    assert calls == [(['taskkill', '/T', '/F', '/PID', '4242'], {'capture_output': True, 'creationflags': g.NOWIN})]
    assert proc.terminated == 0


@pytest.mark.parametrize('failure', ['rc', 'oserror'])
def test_kill_tree_on_windows_falls_back_to_terminate(monkeypatch, failure):
    def run(argv, **kw):
        if failure == 'oserror':
            raise OSError('no taskkill')
        return SimpleNamespace(returncode=128)

    monkeypatch.setattr(g.os, 'name', 'nt')
    monkeypatch.setattr(g.subprocess, 'run', run)
    proc = KillProc()
    g.kill_tree(proc)
    assert proc.terminated == 1


def test_kill_tree_elsewhere_signals_the_process_group(monkeypatch):
    sent = []
    monkeypatch.setattr(g.os, 'name', 'posix')
    monkeypatch.setattr(g.os, 'getpgid', lambda pid: pid + 1, raising=False)
    monkeypatch.setattr(g.os, 'killpg', lambda pgid, sig: sent.append((pgid, sig)), raising=False)
    proc = KillProc()
    g.kill_tree(proc)
    assert sent == [(4243, g.signal.SIGTERM)]
    assert proc.terminated == 0


def test_kill_tree_elsewhere_falls_back_to_terminate(monkeypatch):
    def killpg(pgid, sig):
        raise ProcessLookupError

    monkeypatch.setattr(g.os, 'name', 'posix')
    monkeypatch.setattr(g.os, 'getpgid', lambda pid: pid, raising=False)
    monkeypatch.setattr(g.os, 'killpg', killpg, raising=False)
    proc = KillProc()
    g.kill_tree(proc)
    assert proc.terminated == 1


def test_kill_tree_leaves_a_finished_process_alone(monkeypatch):
    monkeypatch.setattr(g.subprocess, 'run', lambda *a, **k: pytest.fail('must not run'))
    proc = KillProc(finished=True)
    g.kill_tree(proc)
    assert proc.terminated == 0


def test_on_close_kills_the_job_tree(monkeypatch):
    killed, ev = [], []
    proc = object()
    app = SimpleNamespace(guard=SimpleNamespace(window=None), tap_window=None, proc=proc,
                          check_player=SimpleNamespace(close=lambda: None), settings={},
                          root=SimpleNamespace(destroy=lambda: ev.append('destroy')))
    monkeypatch.setattr(g, 'kill_tree', killed.append)
    monkeypatch.setattr(g, 'save_window', lambda *a: None)
    monkeypatch.setattr(g.messagebox, 'askyesno', lambda *a: False)
    g.App.on_close(app)
    assert killed == []
    assert ev == []
    monkeypatch.setattr(g.messagebox, 'askyesno', lambda *a: True)
    g.App.on_close(app)
    assert killed == [proc]
    assert ev == ['destroy']


# ------------------------------------------------------------------ App.platforms_changed / App.run_jobs
def _var(on):
    return SimpleNamespace(get=lambda: on)


def test_platforms_changed_saves_the_ticked_platforms_in_order_and_updates_the_buttons():
    saved, ev = {}, []
    app = SimpleNamespace(settings=SimpleNamespace(set=saved.__setitem__),
                          update_action_buttons=lambda: ev.append('buttons'))
    app.platforms = lambda: g.App.platforms(app)
    app.platform_vars = {'mac': _var(True), 'pc': _var(True)}
    g.App.platforms_changed(app)
    assert saved == {'platforms': ['pc', 'mac']}
    assert ev == ['buttons']
    app.platform_vars = {'mac': _var(True), 'pc': _var(False)}
    g.App.platforms_changed(app)
    assert saved == {'platforms': ['mac']}
    assert ev == ['buttons', 'buttons']


def test_app_run_jobs_hands_the_jobs_and_the_callback_to_the_job_runner():
    calls, bar = [], []
    app = SimpleNamespace(jobs=SimpleNamespace(run_jobs=lambda jobs, done: calls.append((jobs, done))),
                          progress_bar=SimpleNamespace(start=lambda: bar.append('start'),
                                                       finish=lambda: bar.append('finish')))
    jobs, done_calls = [('T', ['a.py'], True)], []
    assert g.App.run_jobs(app, jobs, done_calls.append) is None
    assert len(calls) == 1
    assert calls[0][0] is jobs
    assert bar == ['start']                                        # the bar starts with the jobs ...
    calls[0][1](True)
    assert bar == ['start', 'finish']                              # ... stops when they are done, then the callback
    assert done_calls == [True]

    logged = []
    app.log = logged.append
    app.logfile = SimpleNamespace(path=None)
    calls[0][1](False)
    assert logged == []                                            # no log file: nothing to attach
    app.logfile.path = 'logs/x.log'
    calls[0][1](False)
    assert logged == ['The log of this session: logs/x.log - attach it when you report the problem.']
    assert done_calls == [True, False, False]

    shown = []
    app.progress_bar.show = lambda fraction, text: shown.append((fraction, text))
    g.App.show_progress(app, 0.5, 'x')
    assert shown == [(0.5, 'x')]


# ------------------------------------------------------------------ progress bar
def test_windows_split_the_bar_by_the_weights_of_the_jobs():
    assert g.JobRunner.windows([('a', [], True), ('b', [], True)]) == [(0.0, 0.5), (0.5, 1.0)]
    assert g.JobRunner.windows([('a', [], True, 1), ('b', [], True, 3)]) == [(0.0, 0.25), (0.25, 1.0)]
    assert g.JobRunner.windows([]) == []


def test_progress_lines_move_the_bar_and_stay_out_of_the_console(monkeypatch, tmp_path):
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.threading, 'Thread', SyncThread)
    lines = ['hello\n', '##PROGRESS 0.2500 Step 1/2: x - song 3 (1/4)\n', 'bye\n', '##PROGRESS 0.5000 half\n']
    monkeypatch.setattr(g.subprocess, 'Popen', lambda argv, **kw: FakeProc(lines, 0))
    app, ev = make_job_app()
    shown = []
    app.show_progress = lambda fraction, text: shown.append((fraction, text))
    app.run_jobs([('Only', ['s.py'], True)], 'd')
    assert shown == [(0.0, 'Only'), (0.25, 'Step 1/2: x - song 3 (1/4)'), (0.5, 'half'), (1.0, 'Only')]
    assert [e for e in ev if isinstance(e, str) and e.startswith('##')] == []
    assert 'hello\n' in ev and 'bye\n' in ev


def test_a_failed_job_leaves_the_bar_where_it_was(monkeypatch, tmp_path):
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.threading, 'Thread', SyncThread)
    monkeypatch.setattr(g.subprocess, 'Popen', lambda argv, **kw: FakeProc(['##PROGRESS 0.3 x\n'], 2))
    runner = g.JobRunner(lambda ms, fn: None, lambda t: None, lambda b: None, lambda: {})
    shown = []
    runner.show_progress = lambda fraction, text: shown.append((fraction, text))
    runner.call_in_ui = lambda fn: fn()
    runner.log = lambda t: None
    runner.run_jobs([('Bad', ['b.py'], True)], lambda ok: None)
    assert shown == [(0.0, 'Bad'), (0.3, 'x'), (None, 'Stopped because of an error')]     # the fraction stays
    runner.jobs_done(True, lambda ok: None)
    assert shown[-1] == (1.0, 'Done')


def test_without_a_bar_the_progress_lines_are_just_dropped():
    runner = g.JobRunner(lambda ms, fn: None, lambda t: None, lambda b: None, lambda: {})
    runner.progress(0.5, 'x')                                       # no show_progress: nothing happens


def test_an_error_of_the_window_itself_goes_into_the_log_file(capsys):
    written = []
    app = SimpleNamespace(logfile=SimpleNamespace(write=written.append))
    try:
        raise ValueError('boom')
    except ValueError as e:
        g.App.callback_failed(app, type(e), e, e.__traceback__)
    assert written[0].startswith('ERROR in the window:\nTraceback')
    assert 'ValueError: boom' in written[0]
    assert 'ValueError: boom' in capsys.readouterr().err
