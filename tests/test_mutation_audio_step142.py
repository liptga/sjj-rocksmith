"""Mutation step 142: sjjrs.audio.synth_part (the arguments of every _tone call per part kind)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import audio as A  # noqa: E402
from sjjrs import chords as CH  # noqa: E402


def _tl():
    seg = NS(a=0, b=100, pos=0, muted=False)
    plan = NS(duration=30, segments=[seg], time_at=lambda p: p)
    return NS(plan=plan)


def _render(part, monkeypatch):
    calls = []
    monkeypatch.setattr(A, '_tone', lambda *a, **kw: calls.append((a[2:], kw)))
    A.synth_part(part, _tl(), 100)
    return calls


def _check(call, t0, dur, midi, amp, decay, harm):
    args, kw = call
    assert args[0] == pytest.approx(t0)
    assert args[1] == pytest.approx(dur)
    assert args[2] == midi
    assert args[3] == pytest.approx(amp)
    assert args[4] == pytest.approx(decay)
    assert set(kw) <= {'harm', 'glide'}
    assert not kw.get('glide')                                 # no chord slide here
    assert len(kw['harm']) == len(harm)
    for got, want in zip(kw['harm'], harm):
        assert got == pytest.approx(want)


def _notes():
    return [NS(start=1, end=2, midi=40), NS(start=3, end=20, midi=50)]


def test_bass_notes_and_strums(monkeypatch):
    tpl = NS(frets=[-1, 0, 3])
    part = NS(name='bass', notes=_notes(), strums=[NS(start=5, end=6, chord=0), NS(start=7, end=20, chord=0)],
              templates=[tpl], open=[28, 33, 38])
    c = _render(part, monkeypatch)
    assert len(c) == 2 + 4
    _check(c[0], 1, 1, 52, 0.30, 1.8, (1.0, 0.35))
    _check(c[1], 3, 2.5, 62, 0.30, 1.8, (1.0, 0.35))
    # strums: string 0 (fret -1) skipped; open string (fret 0) and fret 3 sound
    _check(c[2], 5, 1, 33 + 0 + 12, 0.22, 1.8, (1.0, 0.35))
    _check(c[3], 5, 1, 38 + 3 + 12, 0.22, 1.8, (1.0, 0.35))
    _check(c[4], 7, 2.5, 33 + 12, 0.22, 1.8, (1.0, 0.35))
    _check(c[5], 7, 2.5, 38 + 3 + 12, 0.22, 1.8, (1.0, 0.35))


def test_lead_notes(monkeypatch):
    c = _render(NS(name='lead', notes=_notes(), strums=[]), monkeypatch)
    assert len(c) == 2
    _check(c[0], 1, 1, 40, 0.22, 1.2, (1.0, 0.45, 0.25))
    _check(c[1], 3, 3.0, 50, 0.22, 1.2, (1.0, 0.45, 0.25))


def test_rhythm_strums(monkeypatch):
    tpl = NS(frets=[-1, 0, 1, 3])
    part = NS(name='rhythm1', notes=[], strums=[NS(start=5, end=6, chord=0), NS(start=7, end=20, chord=0)],
              templates=[tpl], capo=2)
    c = _render(part, monkeypatch)
    assert len(c) == 6
    h = (1.0, 0.4, 0.2)
    # fret -1 skipped; open string uses the capo; fret 1 and 3 are played as written; strings staggered 12 ms
    _check(c[0], 5.012, 1, CH.OPEN[1] + 2, 0.07, 2.6, h)
    _check(c[1], 5.024, 1, CH.OPEN[2] + 1, 0.07, 2.6, h)
    _check(c[2], 5.036, 1, CH.OPEN[3] + 3, 0.07, 2.6, h)
    _check(c[3], 7.012, 1.6, CH.OPEN[1] + 2, 0.07, 2.6, h)
    _check(c[4], 7.024, 1.6, CH.OPEN[2] + 1, 0.07, 2.6, h)
    _check(c[5], 7.036, 1.6, CH.OPEN[3] + 3, 0.07, 2.6, h)
