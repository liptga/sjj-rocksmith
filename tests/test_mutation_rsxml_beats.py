"""Mutation step 63: Timeline.beat_seconds (which beats count, how they are laid out) and _link_legato."""
from types import SimpleNamespace

import pytest

from sjjrs import rsxml


def _timeline(bars, sung, time_at):
    segs = [SimpleNamespace(kind='verse', muted=False, pos=a, length=e - a) for a, e in sung]
    tl = object.__new__(rsxml.Timeline)
    tl.bars = bars
    tl.plan = SimpleNamespace(segments=segs, time_at=time_at)
    return tl


def _sq(p):
    return float(p) ** 2                      # the beat from p to p + 1 lasts 2p + 1 s


def test_short_bar_has_one_beat():
    times = {0: 0.0, 1: 1.0}
    tl = _timeline([{'pos': 0, 'len': 0.4, 'ts': (4, 4)}], [(0, 2)], lambda p: times.get(p, 3.0))
    assert tl.beat_seconds() == pytest.approx(1.0)          # max(1, 0): one beat, not two


def test_compound_bar_beat_layout():
    tl = _timeline([{'pos': 3, 'len': 3, 'ts': (6, 8)}], [(0, 20)], _sq)
    expected = ((4.5 ** 2 - 3 ** 2) + (6 ** 2 - 4.5 ** 2)) / 2      # two dotted-quarter pulses, at 3 and 4.5
    assert tl.beat_seconds() == pytest.approx(expected)


def _two_bars(sung):
    bars = [{'pos': 0, 'len': 4, 'ts': (4, 4)}, {'pos': 4, 'len': 4, 'ts': (4, 4)}]
    return _timeline(bars, sung, _sq).beat_seconds()


def test_sung_window_boundaries():
    assert _two_bars([(2, 4)]) == pytest.approx(6.0)          # beats at 2 and 3 only (lengths 5, 7)
    assert _two_bars([(2, 3.5)]) == pytest.approx(5.0)        # the beat at 3 ends after the window
    assert _two_bars([(3, 5)]) == pytest.approx(8.0)          # beats at 3, 4 (7, 9)
    a = 2 + 1e-6
    assert _two_bars([(a, 4)]) == pytest.approx(6.0)          # start tolerance: p == a - 1e-6 still counts
    e = 4 - 1e-6
    assert 2 + (e - 2) == e
    assert _two_bars([(2, e)]) == pytest.approx(6.0)          # end tolerance: p + pl == e + 1e-6 still counts
    assert _two_bars([(2, 1.5)]) is None                      # no whole beat inside: None


def test_link_legato_direction_and_window():
    def run(prev, cur):
        attrs, pts = {}, [(1.0, 9, 9)]
        rsxml._link_legato(attrs, SimpleNamespace(fret=prev), SimpleNamespace(fret=cur), pts)
        return attrs, pts[-1]
    assert run(3, 3)[0] == {'pullOff': 1, 'hopo': 1}
    assert run(3, 4)[0] == {'hammerOn': 1, 'hopo': 1}
    assert run(0, 2)[1] == (1.0, 9, 9)                       # an open string: no anchor change
    assert run(2, 0)[1] == (1.0, 9, 9)
    assert run(1, 3)[1] == (1.0, 1, 3)
    assert run(3, 1)[1] == (1.0, 1, 3)
    assert run(5, 7)[1] == (1.0, 5, 7)                       # difference 2, sum 12
    assert run(2, 5)[1] == (1.0, 2, 5)                       # difference exactly 3 fits
    assert run(2, 6)[1] == (1.0, 9, 9)                       # 4 does not
