"""Background jobs of the window: the log queue, the queue of calls for the Tk thread, the job runner thread and the
kill of a running job's process tree. No widgets: the console text and the busy state are reached through the
callables handed to `JobRunner`, so it can be tested without a window."""
import os
import queue
import signal
import subprocess
import sys
import threading

from sjjrs import config, progress
from sjjgui.settings import NOWIN


def kill_tree(proc):
    """Ends a job process together with its children (the sjj_rs worker pool, dotnet, ffmpeg, Demucs).
    Windows: taskkill /T /F; elsewhere: SIGTERM to the process group (the job is started in its own session).
    Falls back to proc.terminate(); a process that has already ended is left alone."""
    if proc.poll() is not None:
        return
    if os.name == 'nt':
        try:
            if subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True,
                              creationflags=NOWIN).returncode == 0:
                return
        except OSError:
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            return
        except OSError:
            pass
    proc.terminate()


class JobRunner:
    """after(ms, fn): schedules fn in the Tk thread; append(text): adds a line to the console; set_busy(bool);
    tool_env(): the environment of the job processes; show_progress(fraction, text): moves the progress bar (called in
    the Tk thread; the tools' `##PROGRESS` lines, sjjrs/progress.py, never reach the console)."""

    def __init__(self, after, append, set_busy, tool_env, show_progress=None):
        self.after = after
        self.append = append
        self.set_busy = set_busy
        self.tool_env = tool_env
        self.show_progress = show_progress
        self.log_q = queue.Queue()
        self.ui_q = queue.Queue()        # callables that worker threads want run in the Tk thread
        self.proc = None

    def log(self, text):
        self.log_q.put(text)

    def call_in_ui(self, fn):
        """Thread-safe: queues fn to be run by the Tk thread on the next pump (never call Tk from a worker)."""
        self.ui_q.put(fn)

    def pump(self):
        try:
            while True:
                self.append(self.log_q.get_nowait())
        except queue.Empty:
            pass
        try:
            while True:
                self.ui_q.get_nowait()()
        except queue.Empty:
            pass
        self.after(100, self.pump)

    def progress(self, fraction, text):
        """Thread-safe: the progress bar shows `fraction` (0..1 of the whole run of the button) and `text`."""
        if self.show_progress:
            self.call_in_ui(lambda: self.show_progress(fraction, text))

    @staticmethod
    def windows(jobs):
        """The part (lo, hi) of the whole progress bar of each job: in proportion to its weight, the optional 4th
        element of the job (default 1)."""
        weights = [job[3] if len(job) > 3 else 1 for job in jobs]
        total = sum(weights) or 1
        out, done = [], 0
        for w in weights:
            out.append((done / total, (done + w) / total))
            done += w
        return out

    def run_jobs(self, jobs, done):
        """jobs: list of (title, argv, fatal[, weight]). Runs them one after the other in a thread, output to the
        console; the progress bar shows how much of the whole list is done (a job's weight is its share of it)."""
        self.set_busy(True)
        env = self.tool_env()
        windows = self.windows(jobs)

        def work():
            ok = True
            for job, (lo, hi) in zip(jobs, windows):
                title, argv, fatal = job[:3]
                self.log(f'\n=== {title}')
                self.progress(lo, title)
                rc = self._run_one(argv, env, (lo, hi))
                if rc:
                    self.log(f'--- "{title}" ended with errors (exit code {rc})')
                    if fatal:
                        ok = False
                        break
                else:
                    self.progress(hi, title)
            self.proc = None
            self.call_in_ui(lambda: self.jobs_done(ok, done))

        threading.Thread(target=work, daemon=True).start()

    def _run_one(self, argv, env, window=(0.0, 1.0)):
        """Runs one job's script, its output to the console; returns the exit code (1 when it cannot be started).
        `window` is the part of the progress bar that this job is: the tool maps its own progress into it."""
        env = {**env, progress.ENV_VAR: f'{window[0]:.6f}:{window[1]:.6f}'}
        try:
            self.proc = subprocess.Popen([sys.executable, '-u', *map(str, argv)], cwd=config.ROOT, env=env,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         encoding='utf-8', errors='replace', creationflags=NOWIN,
                                         **({} if os.name == 'nt' else {'start_new_session': True}))
            for line in self.proc.stdout:
                report = progress.parse(line)
                if report:
                    self.progress(*report)
                else:
                    self.log(line)
            return self.proc.wait()
        except OSError as e:
            self.log(f'cannot run: {e}')
            return 1

    def jobs_done(self, ok, done):
        self.set_busy(False)
        self.log('Finished.' if ok else 'Stopped because of an error, see the messages above.')
        if ok:
            self.progress(1.0, 'Done')
        elif self.show_progress:
            self.show_progress(None, 'Stopped because of an error')
        done(ok)
