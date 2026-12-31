"""Mutation tests of sjjrs.variants._bassline (the guitar copy of a bass variant)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))

from sjjrs import arrange, variants  # noqa: E402


def test_bassline_defaults_and_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(arrange, 'build_bassline', lambda song, source, key: calls.append((song, source, key)) or 'part')
    v = variants._bassline('k1', 'src1', 'desc', 'h', 'e', 'x')
    assert v.key == 'k1'
    assert v.instrument == 'rhythm'
    assert v.description == 'desc'
    assert v.intro == {'H': 'h', 'E': 'e', 'X': 'x'}
    assert v.sections is True
    assert v.available is variants._always
    assert v.default_tone is None
    assert v.tone == variants.DEFAULT_TONES['rhythm']
    assert v.build('song') == 'part'
    assert calls == [('song', 'src1', 'k1')]


def test_bassline_explicit_arguments():
    def avail(_song):
        return False
    v = variants._bassline('k2', 's', 'd', 'h', 'e', 'x', tone='lead_jazz', available=avail, instrument='lead')
    assert v.instrument == 'lead'
    assert v.available is avail
    assert v.default_tone == 'lead_jazz'
    assert v.tone == 'lead_jazz'
    assert v.sections is True
