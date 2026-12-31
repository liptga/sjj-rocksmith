"""Progress reports of the command line tools to the window (tools/sjj_gui.py), over the output pipe they already have.

A tool prints a line `##PROGRESS <fraction> <text>`; the window's JobRunner takes it out of the console text and moves the
progress bar. `fraction` is the part of the WHOLE job of the button that is done (0..1), so a tool that runs inside
another one reports in the window the parent gave it: the environment variable SJJ_PROGRESS_RANGE = "lo:hi" says which
part of the whole job this process is, and `report()` maps the tool's own fraction (0..1) into it. A parent hands its
children their part with `child_env()`; the chain composes: the window gives make_all the part of a button's job,
make_all gives every step a part of it, and a step's tool (sjj_rs, build_dlc, ...) reports its songs inside that.

Nothing is printed when the variable is not set (a tool started from the command line keeps its output as it was).
`SJJ_PROGRESS_LABEL` carries what the parent is doing ("Step 3/12: Recordings"); `report()` puts the tool's own text
after it.
"""
import os
import re

ENV_VAR = 'SJJ_PROGRESS_RANGE'
LABEL_VAR = 'SJJ_PROGRESS_LABEL'
PREFIX = '##PROGRESS'

_LINE = re.compile(rf'{PREFIX} (\d+(?:\.\d+)?)(?: (.*))?$')


def enabled(env=None):
    """Whether a window listens: the progress range is set."""
    return ENV_VAR in (os.environ if env is None else env)


def window(env=None):
    """(lo, hi): the part of the whole job that this process is; (0, 1) when it is not set or not valid."""
    try:
        lo, hi = (float(x) for x in (os.environ if env is None else env).get(ENV_VAR, '').split(':'))
    except ValueError:
        return 0.0, 1.0
    return (lo, hi) if 0.0 <= lo <= hi <= 1.0 else (0.0, 1.0)


def absolute(fraction, env=None):
    """The fraction of this process's own work (0..1) as a fraction of the whole job."""
    lo, hi = window(env)
    return lo + (hi - lo) * min(1.0, max(0.0, fraction))


def label(env=None):
    return (os.environ if env is None else env).get(LABEL_VAR, '')


def report(fraction, text='', env=None):
    """Tells the window how far this process is (own fraction 0..1) and what it is doing; no-op without a window."""
    if not enabled(env):
        return
    text = ' - '.join(t for t in (label(env), text) if t)
    print(f'{PREFIX} {absolute(fraction, env):.4f} {text}'.rstrip(), flush=True)


def child_env(env, lo, hi, text=''):
    """A copy of `env` for a child that does the part lo..hi (own fractions) of this process's work; `text` becomes the
    label the child's reports start with. Without a window `env` is returned unchanged."""
    if not enabled(env):
        return env
    out = dict(env)
    out[ENV_VAR] = f'{absolute(lo, env):.6f}:{absolute(hi, env):.6f}'
    if text:
        out[LABEL_VAR] = text
    return out


def enter(lo, hi, text=''):
    """The same for this process's own environment (and the in-process code that reports): narrows the window."""
    os.environ.update(child_env(os.environ, lo, hi, text))


def parse(line):
    """(fraction, text) of a `##PROGRESS` line, else None (an ordinary console line)."""
    m = _LINE.match(line.strip())
    return None if m is None else (min(1.0, float(m.group(1))), m.group(2) or '')
