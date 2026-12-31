"""Mutation step 39: sjjrs.audio (_note_tone tremolo, _synth_notes, _synth_bass, _synth_guitar_copy, _synth_rhythm)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import audio as A  # noqa: E402
from sjjrs import chords as CH  # noqa: E402


def _plan(times=()):
    return NS(segments=[NS(muted=False, a=0, b=1000, pos=0)], time_at=lambda p: p, times=times)


def _part(frets, start, end, capo=0, **st_kw):
    strum = NS(start=start, end=end, chord=0, **st_kw)
    return NS(strums=[strum], templates={0: NS(frets=frets)}, capo=capo, open=[40, 45, 50, 55, 59, 64], notes=[]), strum


@pytest.fixture
def calls(monkeypatch):
    rec = {'tone': [], 'strum': [], 'glide': [], 'notes': []}
    monkeypatch.setattr(A, '_tone', lambda out, sr, t0, dur, midi, amp, decay, harm=None, **kw:
                        rec['tone'].append((t0, dur, midi, amp, decay, harm)))
    monkeypatch.setattr(A, '_strum_tone', lambda out, sr, t0, dur, midi, amp, decay, harm, st, glide=0:
                        rec['strum'].append((t0, dur, midi, amp, decay, harm, st, glide)))

    def glide(part, st, fr, length, dur):
        rec['glide'].append((fr, length, dur))
        return dur, 0
    monkeypatch.setattr(A, '_strum_glide', glide)
    monkeypatch.setattr(A, '_synth_notes', lambda *a: rec['notes'].append(a))
    return rec


# ---------------------------------------------------------------- tremolo

def test_tremolo_strike_count_and_arguments(calls):
    nt = NS(tremolo=True)
    harm = (1.0, 0.1)
    step = 0.75 / 4
    A._note_tone(None, 100, 1.0, step, 60, 0.3, 2.0, harm, nt, 0.75)            # one step long: one strike
    assert len(calls['tone']) == 1
    calls['tone'].clear()
    A._note_tone(None, 100, 1.0, 1.5 * step, 60, 0.3, 2.0, harm, nt, 0.75)      # 1.5 steps: still one
    assert len(calls['tone']) == 1
    calls['tone'].clear()
    A._note_tone(None, 100, 1.0, 3.5 * step, 60, 0.3, 2.0, harm, nt, 0.75)
    assert [round(c[0], 6) for c in calls['tone']] == [1.0, round(1.0 + step, 6), round(1.0 + 2 * step, 6)]
    assert all(c[5] == harm for c in calls['tone'])                              # harm passed on


def test_tremolo_last_strike_is_clipped_to_the_remainder(calls):
    step = 0.75 / 4
    A._note_tone(None, 100, 0.0, 2 * step - 1e-11, 60, 0.3, 2.0, (1.0,), NS(tremolo=True), 0.75)
    assert len(calls['tone']) == 2
    assert calls['tone'][1][1] < step - 5e-12                                    # dur - k*step, not dur + k*step


def test_synth_notes_passes_the_plans_beat(monkeypatch):
    seen = []
    monkeypatch.setattr(A, '_note_tone', lambda *a: seen.append(a[-1]))
    nt = NS(start=0, end=1, midi=60)
    A._synth_notes(None, 100, _plan((0.0, 1.0, 2.0, 3.0)), NS(notes=[nt]), 2.5, 0, 0.1, 1.0, (1.0,))
    assert seen == [1.0]


# ---------------------------------------------------------------- bass / guitar copy

def test_bass_strum_glide_length_is_the_strum_length(calls):
    part, _ = _part([-1, 2, -1, -1, -1, -1], 1, 3)
    A._synth_bass(None, 100, _plan(), part)
    assert calls['glide'] == [(2, 2, 2)]


def test_guitar_copy_notes_arguments(calls):
    part, _ = _part([-1] * 6, 0, 1)
    plan = _plan()
    A._synth_guitar_copy('o', 100, plan, part)
    assert calls['notes'] == [('o', 100, plan, part, 2.5, 0, 0.12, 2.6, (1.0, 0.4, 0.2))]


def test_guitar_copy_strum_strings_and_tone(calls):
    part, st = _part([0, 1, -1, -1, -1, 3], 1, 2)
    A._synth_guitar_copy(None, 100, _plan(), part)
    assert [c[2] for c in calls['strum']] == [40, 46, 67]                        # open + fret; -1 skipped, 0 played
    t0, dur, midi, amp, decay, harm, s, gl = calls['strum'][0]
    assert (t0, dur, amp, decay, harm, s, gl) == (1, 1, 0.1, 2.2, (1.0, 0.4, 0.2), st, 0)
    assert calls['glide'][0] == (0, 1, 1)


def test_guitar_copy_strum_duration_limit(calls):
    part, _ = _part([0, -1, -1, -1, -1, -1], 1, 4)
    A._synth_guitar_copy(None, 100, _plan(), part)
    assert calls['glide'][0] == (0, 3, 2.5)
    calls['glide'].clear()
    part, _ = _part([0, -1, -1, -1, -1, -1], 1, 2)
    A._synth_guitar_copy(None, 100, _plan(), part)
    assert calls['glide'][0] == (0, 1, 1)


# ---------------------------------------------------------------- rhythm

def test_rhythm_harmonic_strum(calls):
    part, st = _part([-1, 12, 7, -1, -1, -1], 1, 4, capo=2, harmonic=True)
    A._synth_rhythm(None, 100, _plan(), part)
    assert len(calls['strum']) == 2                                              # continue, not break
    (t0, dur, midi, amp, decay, harm, s, gl), second = calls['strum']
    assert t0 == pytest.approx(1 + 0.012)
    assert dur == 1.6
    assert amp == 0.07
    assert midi == CH.OPEN[1] + 2 + 12
    assert second[2] == CH.OPEN[2] + 2 + 19
    assert second[0] == pytest.approx(1 + 0.024)
    assert (decay, harm, s) == (A.HARMONIC_DECAY, A.HARMONIC_HARM, st)
    assert calls['glide'] == []


def test_rhythm_harmonic_duration_is_the_shorter_of_strum_and_cap(calls):
    part, _ = _part([12, -1, -1, -1, -1, -1], 1, 2, harmonic=True)
    A._synth_rhythm(None, 100, _plan(), part)
    assert calls['strum'][0][1] == 1


def test_rhythm_plain_strum_glide_length_shrinks_with_the_string(calls):
    part, _ = _part([-1, 0, 2, -1, -1, -1], 1, 3, capo=1)
    A._synth_rhythm(None, 100, _plan(), part)
    assert calls['glide'][0][1] == pytest.approx(2 - 0.012)
    assert calls['glide'][1][1] == pytest.approx(2 - 0.024)
