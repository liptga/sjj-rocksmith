"""Mutation step 40: synth_part's dispatch and parameters, _normalised on an empty array."""
from types import SimpleNamespace

import numpy as np

from sjjrs import audio


def _run(monkeypatch, name, info=None):
    calls = []
    monkeypatch.setattr(audio, '_synth_notes', lambda out, sr, plan, part, *a: calls.append(('notes',) + a))
    monkeypatch.setattr(audio, '_synth_bass', lambda *a: calls.append(('bass',)))
    monkeypatch.setattr(audio, '_synth_guitar_copy', lambda *a: calls.append(('copy',)))
    monkeypatch.setattr(audio, '_synth_rhythm', lambda *a: calls.append(('rhythm',)))
    part = SimpleNamespace(name=name)
    if info is not None:
        part.info = info
    tl = SimpleNamespace(plan=SimpleNamespace(duration=1.0))
    out = audio.synth_part(part, tl, 10)
    assert len(out) == 30
    return calls


LEAD = ('notes', 3.0, 0, 0.22, 1.2, (1.0, 0.45, 0.25))
PLUCK = ('notes', 1.6, 0, 0.12, 2.6, (1.0, 0.4, 0.2))


def test_source_info_is_a_guitar_copy(monkeypatch):
    assert _run(monkeypatch, 'rhythm', {'source': 1}) == [('copy',)]
    assert _run(monkeypatch, 'lead', {'other': 1}) == [LEAD]


def test_lead_names(monkeypatch):
    for n in ('lead', 'lead_expr', 'lead_descant', 'lead_tremolo', 'lead_fills'):
        assert _run(monkeypatch, n) == [LEAD], n


def test_arp_names(monkeypatch):
    for n in ('rhythm_arp', 'rhythm_arp_expr', 'rhythm_roll'):
        assert _run(monkeypatch, n) == [PLUCK], n


def test_other_parts_strum_plus_notes(monkeypatch):
    assert _run(monkeypatch, 'rhythm') == [('rhythm',), PLUCK]
    assert _run(monkeypatch, 'bass') == [('bass',)]


def test_normalised_empty():
    assert len(audio._normalised(np.zeros(0))) == 0
