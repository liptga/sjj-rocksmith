"""tools/tap_marker.py trace helpers: time_after_callbacks, TapWindow.watch_stalls and TapWindow.on_gc (synthetic: a fake
`time` module and plain namespaces as `self`, no Tk window)."""
import threading
import time
from types import SimpleNamespace

import pytest

tk = pytest.importorskip('tkinter')
pytest.importorskip('sounddevice')

import tap_marker as TM  # noqa: E402


class Clock:
    """A fake `time` module for tap_marker: perf_counter from a list (the last value repeats), sleep recorded."""

    def __init__(self, values=(10.0,), on_sleep=None):
        self.values, self.sleeps, self.on_sleep = list(values), [], on_sleep

    def perf_counter(self):
        return self.values.pop(0) if len(self.values) > 1 else self.values[0]

    def sleep(self, s):
        self.sleeps.append(s)
        if self.on_sleep:
            self.on_sleep(len(self.sleeps))


def test_time_after_callbacks_records_slow_callbacks(monkeypatch):
    seen = []

    def fake_after(self, ms, func=None, *args):
        seen.append((self, ms, func, args))
        return 'job'

    monkeypatch.setattr(tk.Misc, 'after', fake_after)
    calls = []
    undo = TM.time_after_callbacks(calls)
    try:
        assert tk.Misc.after is not fake_after
        # no callback (a plain delay): handed through with just (self, ms)
        assert tk.Misc.after('w', 5) == 'job'
        assert seen[-1] == ('w', 5, None, ())

        def slow(x):
            time.sleep(0.01)
            return x * 2

        assert tk.Misc.after('w', 7, slow, 'a', 'b') == 'job'
        _, ms, wrapper, args = seen[-1]
        assert ms == 7
        assert args == ('a', 'b')
        assert wrapper is not slow
        assert wrapper(21) == 42
        assert len(calls) == 1
        t0, name, took = calls[0]
        assert name == slow.__qualname__
        assert took >= 9
        assert abs(t0 - time.perf_counter()) < 5

        # fast callbacks are left out
        tk.Misc.after('w', 1, lambda: None)
        seen[-1][2]()
        assert len(calls) == 1

        # the tick (qualname ending '.tick') is left out even if slow; a bare name 'tick' is not
        def tick():
            time.sleep(0.01)
        tick.__qualname__ = 'TapWindow.tick'
        tk.Misc.after('w', 1, tick)
        seen[-1][2]()
        assert len(calls) == 1
        tick.__qualname__ = 'tick'
        tk.Misc.after('w', 1, tick)
        seen[-1][2]()
        assert len(calls) == 2
        assert calls[1][1] == 'tick'

        # an exception propagates and the call is still timed
        def boom():
            time.sleep(0.01)
            raise ValueError('x')
        tk.Misc.after('w', 1, boom)
        with pytest.raises(ValueError):
            seen[-1][2]()
        assert len(calls) == 3
        assert calls[2][1] == boom.__qualname__

        # an object without __qualname__ is named by its repr
        class NoName:
            def __call__(self):
                time.sleep(0.01)
        obj = NoName()
        tk.Misc.after('w', 1, obj)
        seen[-1][2]()
        assert calls[3][1] == repr(obj)
    finally:
        undo()
    assert tk.Misc.after is fake_after


def make_stall_window(last_tick, playing=True, stacks=()):
    return SimpleNamespace(last_tick=last_tick, playing=lambda: playing, stall_stacks=list(stacks))


def test_watch_stalls_samples_once_per_stall(monkeypatch):
    w = make_stall_window(9.5)

    def on_sleep(n):
        if n == 2:
            w.last_tick = 9.0               # a new stall
        if n >= 4:
            w.trace_done = True

    clock = Clock([10.0], on_sleep)
    monkeypatch.setattr(TM, 'time', clock)
    TM.TapWindow.watch_stalls(w, threading.get_ident())
    assert clock.sleeps == [0.01] * 4
    assert len(w.stall_stacks) == 2         # one sample per distinct last_tick
    t, lines = w.stall_stacks[0]
    assert t == 10.0
    assert lines[0] == '500 ms overdue, stack:'
    assert 1 < len(lines) <= 13
    assert w.stall_stacks[1][1][0] == '1000 ms overdue, stack:'


@pytest.mark.parametrize('kw', [
    dict(last_tick=9.99),                           # not late enough
    dict(last_tick=9.0, playing=False),             # not playing
    dict(last_tick=9.0, stacks=[(0, [])] * 20),     # enough samples already
])
def test_watch_stalls_no_sample(monkeypatch, kw):
    w = make_stall_window(**kw)
    n0 = len(w.stall_stacks)
    clock = Clock([10.0], lambda n: setattr(w, 'trace_done', n >= 2))
    monkeypatch.setattr(TM, 'time', clock)
    TM.TapWindow.watch_stalls(w, threading.get_ident())
    assert len(w.stall_stacks) == n0


def test_watch_stalls_unknown_thread_and_done(monkeypatch):
    w = make_stall_window(9.0)
    clock = Clock([10.0], lambda n: setattr(w, 'trace_done', n >= 2))
    monkeypatch.setattr(TM, 'time', clock)
    TM.TapWindow.watch_stalls(w, -12345)            # no such thread: no frame, no sample
    assert w.stall_stacks == []
    assert len(clock.sleeps) == 2
    w.trace_done = True                             # already done: returns without sleeping
    clock.sleeps.clear()
    TM.TapWindow.watch_stalls(w, -12345)
    assert clock.sleeps == []


def test_on_gc_records_long_pauses(monkeypatch):
    w = SimpleNamespace(gc_start=0.0, gc_pauses=[])
    clock = Clock([100.0])
    monkeypatch.setattr(TM, 'time', clock)
    TM.TapWindow.on_gc(w, 'start', {'generation': 2})   # start: only remembers the time
    assert w.gc_start == 100.0
    assert w.gc_pauses == []
    clock.values = [100.0045]
    TM.TapWindow.on_gc(w, 'stop', {'generation': 2})
    assert w.gc_start == 100.0
    assert len(w.gc_pauses) == 1
    start, gen, ms = w.gc_pauses[0]
    assert start == 100.0
    assert gen == 2
    assert ms == pytest.approx(4.5)
    clock.values = [100.002]                            # 2 ms: too short
    TM.TapWindow.on_gc(w, 'stop', {'generation': 1})
    assert len(w.gc_pauses) == 1


def test_time_after_callbacks_thresholds_and_self(monkeypatch):
    seen = []
    monkeypatch.setattr(tk.Misc, 'after', lambda self, ms, func=None, *a: seen.append((self, func)))
    calls = []
    undo = TM.time_after_callbacks(calls)
    try:
        for end in (0.0019995, 0.002, 0.0025):      # 1.9995 ms, exactly 2 ms, 2.5 ms
            monkeypatch.setattr(TM, 'time', Clock([0.0, end]))
            tk.Misc.after('w', 1, lambda: None)
            assert seen[-1][0] == 'w'               # `self` is handed on to the real after
            seen[-1][1]()
    finally:
        undo()
    assert len(calls) == 1
    assert calls[0][2] == pytest.approx(2.5)


def test_watch_stalls_threshold_and_frame(monkeypatch):
    import types
    # a stall of exactly STALL_S is not yet a stall
    monkeypatch.setattr(TM, 'STALL_S', 0.5)
    w = make_stall_window(0.5)
    monkeypatch.setattr(TM, 'time', Clock([1.0], lambda n: setattr(w, 'trace_done', n >= 2)))
    TM.TapWindow.watch_stalls(w, threading.get_ident())
    assert w.stall_stacks == []
    # the stack is taken of the frame of the given thread
    got = []
    monkeypatch.setattr(TM, 'traceback', SimpleNamespace(format_stack=lambda f: got.append(f) or ['x\n']))
    w = make_stall_window(0.0)
    monkeypatch.setattr(TM, 'time', Clock([1.0], lambda n: setattr(w, 'trace_done', n >= 1)))
    TM.TapWindow.watch_stalls(w, threading.get_ident())
    assert len(got) == 1
    assert isinstance(got[0], types.FrameType)
    assert w.stall_stacks[0][1] == ['1000 ms overdue, stack:', 'x\n']


def test_on_gc_threshold(monkeypatch):
    w = SimpleNamespace(gc_start=0.0, gc_pauses=[])
    clock = Clock([0.0])
    monkeypatch.setattr(TM, 'time', clock)
    TM.TapWindow.on_gc(w, 'start', {'generation': 0})
    for end in (0.0029985, 0.003, 0.0035):          # 2.9985 ms, exactly 3 ms, 3.5 ms
        clock.values = [end]
        TM.TapWindow.on_gc(w, 'stop', {'generation': 0})
    assert len(w.gc_pauses) == 1
    assert w.gc_pauses[0][2] == pytest.approx(3.5)
