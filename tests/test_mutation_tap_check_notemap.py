"""Mutation tests of tap_check._plot_notemap: the exact matplotlib calls (recorded by a fake pyplot)."""
import tap_check


class _Rec:
    def __init__(self, calls, name):
        self._calls, self._name = calls, name

    def __getattr__(self, attr):
        def call(*a, **kw):
            self._calls.append((self._name + '.' + attr, a, kw))
        return call


class _FakePlt:
    def __init__(self):
        self.calls = []
        self.fig = None

    def subplots(self, *a, **kw):
        self.calls.append(('subplots', a, kw))
        self.fig = _Rec(self.calls, 'fig')
        return self.fig, _Rec(self.calls, 'ax')

    def close(self, *a, **kw):
        self.calls.append(('close', a, kw))


def _run(monkeypatch, raw_times, next_marker, note_times=(1.0, 2.0, 3.0)):
    fake = _FakePlt()
    monkeypatch.setattr(tap_check, 'plt', fake)
    notes = [{'q': 0.0}, {'q': 1.0}, {'q': 2.0}]
    tap_check._plot_notemap(notes, list(note_times), 0.5, next_marker, 'out.png', raw_times)
    return fake


def test_notemap_all_calls(monkeypatch):
    fake = _run(monkeypatch, [1.0, 2.5, 3.0], 4.0)
    assert fake.calls[-1][1] == (fake.fig,)
    assert fake.calls[-1][2] == {}
    assert fake.calls[:-1] == [
        ('subplots', (), dict(figsize=(6.5, 3.2), dpi=150)),
        ('ax.plot', ([1.0, 2.0, 3.0], [0.0, 1.0, 2.0], 'o-'), dict(color='#06c', label='note onset (corrected)')),
        ('ax.plot', ([2.5], [1.0], 'x'), dict(color='#d33', ms=9, mew=2, label='raw tap')),
        ('ax.axvline', (0.5,), dict(color='#d33', ls='--', lw=1.2, label='raw marker (jw.org)')),
        ('ax.axvline', (4.0,), dict(color='#999', ls='--', lw=1.0, label='next marker (jw.org)')),
        ('ax.set_xlabel', ('t (s)',), dict(fontsize=9)),
        ('ax.set_ylabel', ('score (quarters)',), dict(fontsize=9)),
        ('ax.tick_params', (), dict(labelsize=8)),
        ('ax.legend', (), dict(fontsize=7, loc='best')),
        ('fig.tight_layout', (), dict(pad=0.4)),
        ('fig.savefig', ('out.png',), {}),
    ]


def test_notemap_without_raw_and_next(monkeypatch):
    names = [c[0] for c in _run(monkeypatch, None, None).calls]
    assert names.count('ax.plot') == 1
    assert names.count('ax.axvline') == 1
    # raw taps equal to the corrected ones: nothing moved, no raw-tap series
    names = [c[0] for c in _run(monkeypatch, [1.0, 2.0, 3.0], None).calls]
    assert names.count('ax.plot') == 1


def test_notemap_moved_threshold(monkeypatch):
    # a difference of exactly 1e-6 is not "moved" (strictly greater is required); 2e-6 is
    fake = _run(monkeypatch, [0.0, 2.0, 3.0], None, note_times=(1e-6, 2.0, 3.0))
    assert [c[0] for c in fake.calls].count('ax.plot') == 1
    fake = _run(monkeypatch, [0.0, 2.0, 3.0], None, note_times=(2e-6, 2.0, 3.0))
    plots = [c for c in fake.calls if c[0] == 'ax.plot']
    assert plots[1][1] == ([0.0], [0.0], 'x')
