"""Mutation step 17: build_song of leadsheet.py (the collaborators are replaced by synthetic fakes)."""
from fractions import Fraction as Fr

import pytest

import leadsheet as LS


def _ev(kind, char='h', flags=0, tie_stop=False, x=0):
    e = LS.Ev(kind, x, 0, char)
    e.flags = flags
    e.tie_stop = tie_stop
    return e


def _measure(events=(), ts=None, system=0):
    m = LS.Measure(0, 10, system)
    m.all_events = list(events)
    m.ts = ts
    return m


class _Rig:
    """Runs build_song with fake parse/solve/tie steps; `plan` has one entry per band: None (nothing parsed) or
    (measures, fifths, key_changes)."""

    def __init__(self, monkeypatch, plan):
        self.calls = {}
        self.plan = plan
        self.parsed, self.gl, self.lines, self.bq, self.crv = object(), object(), object(), object(), object()
        self.bands = [(i * 100, i * 100 + 40) for i in range(len(plan))]
        monkeypatch.setattr(LS.ss, 'parse_svg', lambda svg: self.parsed)
        monkeypatch.setattr(LS.svg_lead, 'staff_bands', lambda p: self.bands)
        monkeypatch.setattr(LS.lt, 'glyphs', lambda svg, dic: self.gl)
        monkeypatch.setattr(LS.lt, 'chord_rows', lambda svg, dic, with_x: 'chords')
        monkeypatch.setattr(LS, 'title_rows', lambda gl, bands: ('T', 'S'))
        monkeypatch.setattr(LS, 'vlines', lambda p: self.lines)
        monkeypatch.setattr(LS, 'quads', lambda p: self.bq)
        monkeypatch.setattr(LS, 'curves', lambda p: self.crv)
        monkeypatch.setattr(LS, 'german_names', lambda cd: ('german', cd))
        monkeypatch.setattr(LS, 'parse_system', self.parse_system)
        monkeypatch.setattr(LS, 'solve_system', self.solve_system)
        monkeypatch.setattr(LS, 'tie_notes', self.tie_notes)
        monkeypatch.setattr(LS, 'pitch_alter', lambda ms: None)
        monkeypatch.setattr(LS, 'attach_text', lambda *a: None)
        monkeypatch.setattr(LS, 'check_lengths', lambda s: None)

    def parse_system(self, parsed, gl, band, lines, bq, log, number):
        self.calls.setdefault('parse', []).append((parsed, gl, band, lines, bq, log, number))
        entry = self.plan[self.bands.index(band)]
        if entry is None:
            return [], {}
        ms, fifths, changes = entry
        return ms, {'fifths': fifths, 'key_changes': changes, 'sp': 10}

    def solve_system(self, ms, info, log, number):
        self.calls.setdefault('solve', []).append((ms, info, log, number))

    def tie_notes(self, systems, crv):
        self.calls['tie'] = (systems, crv)

    def build(self):
        self.song = LS.build_song('svg', {}, 7)
        return self.song


def test_build_song_hands_every_collaborator_its_arguments_and_collects_systems_and_keys(monkeypatch):
    s0 = [_measure(), _measure()]
    s1 = [_measure(), _measure()]
    s2 = [_measure()]
    rig = _Rig(monkeypatch, [(s0, 1, {}), None, (s1, 1, {1: 2}), (s2, 2, {})])
    song = rig.build()
    assert song.german == ('german', 'chords')
    assert (song.title, song.scripture) == ('T', 'S')
    for p in rig.calls['parse']:
        assert p[0] is rig.parsed
        assert p[1] is rig.gl
        assert p[3] is rig.lines
        assert p[4] is rig.bq
        assert p[5] is song.log
        assert p[6] == 7
    assert len(rig.calls['parse']) == 4                    # the empty band does not stop the later ones
    assert len(rig.calls['solve']) == 3
    for ms, info, log, number in rig.calls['solve']:
        assert log is song.log
        assert number == 7
    systems, crv = rig.calls['tie']
    assert crv is rig.crv
    assert len(systems) == 3
    assert song.bands is rig.bands
    assert song.system_bands == [0, 2, 3]
    assert [m.system for m in s1] == [2, 2]
    assert song.measures == s0 + s1 + s2
    # a key is only written where it changes, also after a change inside a system
    assert [m.key for m in s0 + s1 + s2] == [1, None, None, 2, None]


def test_build_song_assumes_4_4_without_a_time_signature(monkeypatch):
    ms = [_measure(), _measure()]
    song = _Rig(monkeypatch, [(ms, 0, {})]).build()
    assert song.log == ['song 7: no time signature found, assuming 4/4']
    assert [m.ts for m in ms] == [(4, 4), None]
    assert [m.ts_eff for m in ms] == [(4, 4), (4, 4)]


@pytest.mark.parametrize('sigs, ts, eff', [
    ([None, None, (3, 4), None], [(3, 4), None, (3, 4), None], [(3, 4)] * 4),
    ([(2, 4), (3, 4), None], [(2, 4), (3, 4), None], [(2, 4), (3, 4), (3, 4)]),
    ([(3, 4)], [(3, 4)], [(3, 4)]),
])
def test_build_song_first_measure_takes_the_first_time_signature(monkeypatch, sigs, ts, eff):
    ms = [_measure(ts=t) for t in sigs]
    song = _Rig(monkeypatch, [(ms, 0, {})]).build()
    assert [m.ts for m in ms] == ts
    assert [m.ts_eff for m in ms] == eff
    assert song.log == []


def test_build_song_picks_the_voice_that_makes_a_full_bar_for_slash_measures(monkeypatch):
    # o1 (no rests) is the first full voice
    n, s1, s2, r = _ev('note', '˙'), _ev('slash'), _ev('slash'), _ev('rest', 'Œ')
    ms = [_measure([n, s1, s2, r])]
    # o2 (no slashes)
    n2, r2, s3 = _ev('note', '˙'), _ev('rest', 'Ó'), _ev('slash')
    ms.append(_measure([n2, r2, s3]))
    # o3 (no notes)
    n3, r3, s4, s5 = _ev('note'), _ev('rest', 'Ó'), _ev('slash'), _ev('slash')
    ms.append(_measure([n3, r3, s4, s5]))
    # none is full: the voice without notes
    n4, s6 = _ev('note'), _ev('slash')
    ms.append(_measure([n4, s6]))
    # a whole-bar rest in a slash measure: the voice without the slashes is full
    w, s7 = _ev('rest', '∑'), _ev('slash')
    ms.append(_measure([w, s7]))
    _Rig(monkeypatch, [(ms, 0, {})]).build()
    assert ms[0].events == [n, s1, s2]
    assert ms[0].length == 4
    assert ms[1].events == [n2, r2]
    assert ms[1].length == 4
    assert ms[2].events == [r3, s4, s5]
    assert ms[2].length == 4
    assert ms[3].events == [s6]
    assert ms[3].length == 1
    assert ms[4].events == [w]
    assert ms[4].length == 4


def test_build_song_whole_bar_rest_sets_the_length_of_the_bar(monkeypatch):
    w, n = _ev('rest', '∑'), _ev('note')
    m = _measure([w, n])
    _Rig(monkeypatch, [([_measure(ts=(3, 4)), m], 0, {})]).build()
    assert m.length == 3
    assert m.events == [w, n]


def test_build_song_repairs_a_tied_head_of_the_second_measure(monkeypatch):
    tied = _ev('note', tie_stop=True, x=12)
    m = _measure([_ev('note', '˙'), tied, _ev('rest', '‰'), _ev('rest', 'Œ')])
    song = _Rig(monkeypatch, [([_measure(ts=(4, 4)), m], 0, {})]).build()
    assert tied.base == Fr(1, 2)
    assert m.length == 4
    assert song.log == ['song 7: measure 2: the tied note at x=12 is a eighth (printed without flag)']
