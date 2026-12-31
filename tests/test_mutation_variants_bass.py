"""Mutation-killing tests of variants._bassline_builder, _bass_builder and _bass (arguments passed on, fields set)."""
from sjjrs import arrange, variants as V


def test_bassline_builder_passes_song_source_key(monkeypatch):
    calls = []
    monkeypatch.setattr(arrange, 'build_bassline', lambda *a, **k: calls.append((a, k)) or 'part')
    assert V._bassline_builder('src', 'k')('song') == 'part'
    assert calls == [(('song', 'src', 'k'), {})]


def test_bass_builder_passes_song_and_variant(monkeypatch):
    calls = []
    monkeypatch.setattr(arrange, 'build_bass', lambda *a, **k: calls.append((a, k)) or 'part')
    assert V._bass_builder('kk')('song') == 'part'
    assert calls == [(('song',), {'variant': 'kk'})]


def test_bass_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(arrange, 'build_bass', lambda *a, **k: calls.append((a, k)) or 'part')

    def avail(_song):
        return False

    v = V._bass('kk', (1, 2), 'desc', 'h', 'e', 'x', sections=True, available=avail, tone='t')
    assert (v.key, v.instrument, v.description) == ('kk', 'bass', 'desc')
    assert v.intro == {'H': 'h', 'E': 'e', 'X': 'x'}
    assert v.xml_slot is None
    assert v.bass == (1, 2)
    assert v.sections is True
    assert v.available is avail
    assert v.default_tone == 't'
    assert v.tone == 't'
    assert v.build('song') == 'part'
    assert calls == [(('song',), {'variant': 'kk'})]
    d = V._bass('k2', None, 'd', 'h', 'e', 'x')
    assert d.sections is False
    assert d.available is V._always
    assert d.default_tone is None
    assert d.tone == V.DEFAULT_TONES['bass']
