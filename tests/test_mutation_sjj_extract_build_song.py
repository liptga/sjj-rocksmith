"""Mutation-step 209: build_song of tools/sjj_extract.py with faked page / system parsing (hand-made measures)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import sjj_extract as X
import sjjpdf.song as SG


def ev(x=0.0, dia=10, staff=0, base=Fr(1), acc=None):
    e = X.Event(staff, x, base=base)
    e.up = True
    e.heads = [SimpleNamespace(dia=dia, acc=acc, alter=0, x=x, ev=e, kind='q')]
    return e


def mk_system(pno=0):
    st0 = X.Staff(X.Glyph('&', 50, 100, 20, 'M'), 0)
    st1 = X.Staff(X.Glyph('?', 50, 160, 20, 'M'), 1)
    page = SimpleNamespace(pno=pno, curves=[], lyrics=[])
    return X.System(page, st0, st1, 0)


def run_build(monkeypatch, s, ms, info):
    monkeypatch.setattr(SG, 'Page', lambda pg, no: SimpleNamespace(pno=no - 1))
    monkeypatch.setattr(SG, 'find_systems', lambda P, sid: [s] if sid == 0 else [])
    monkeypatch.setattr(SG, 'parse_system', lambda sy, log: (ms, info))
    monkeypatch.setattr(SG, 'attach_curves', lambda *a: None)
    monkeypatch.setattr(SG, 'attach_text', lambda *a: 3)
    log = []
    res = X.build_song({0: 0}, X.Song(12, 't', [0]), {}, log)
    return res, log


def bar(x0, n=2, **kw):
    return X.Measure(0, x0, x0 + 100, events=[ev(x0 + 10 + 20 * i, **kw) for i in range(n)])


def test_build_song_keys_time_signatures_and_flags(monkeypatch):
    s = mk_system()
    m1, m2, m3 = bar(0), bar(100), bar(200)
    trailing = X.Measure(0, 300, 320)                            # only a courtesy signature: dropped
    info = {'key': {(0, 0): -2, (0, 2): 1, (1, 1): 5}, 'ts': {(0, 0): (2, 4), (0, 2): (3, 4), (1, 1): (7, 8)}}
    (measures, meta), log = run_build(monkeypatch, s, [m1, m2, m3, trailing], info)
    assert measures == [m1, m2, m3]
    assert (m1.key, m2.key, m3.key) == (-2, None, 1)             # a bass-staff change does not count
    assert (m1.ts, m2.ts, m3.ts) == ((2, 4), (7, 8), (3, 4))     # time signatures count from either staff
    assert [m.ts_eff for m in measures] == [(2, 4), (7, 8), (3, 4)]
    assert [m.key_eff for m in measures] == [-2, -2, 1]
    assert [(m.idx_in_sys, m.page) for m in measures] == [(0, 0), (1, 0), (2, 0)]
    assert [m.edge for m in measures] == [True, False, True]
    assert m1.ybox == (s.st[0].top - 6 * s.st[0].sp, s.st[1].bottom + 5 * s.st[1].sp)
    assert meta['verses'] == 3
    assert meta['systems'] == 1
    assert sum(meta['labels'].values()) == 3


def test_build_song_default_time_signature_and_empty(monkeypatch):
    s = mk_system()
    m1 = bar(0, n=4)
    (measures, meta), log = run_build(monkeypatch, s, [m1], {'key': {}, 'ts': {}})
    assert m1.ts == (4, 4)
    assert m1.length == Fr(4)
    assert log == ['song 12: no time signature found, assuming 4/4']
    res, log = run_build(monkeypatch, mk_system(), [], {'key': {}, 'ts': {}})
    assert res == (None, None)


def test_build_song_key_fallback_to_bass_staff_and_unchanged_key(monkeypatch):
    s = mk_system()
    m1, m2 = bar(0, n=4), bar(100, n=4)
    info = {'key': {(1, 0): 2, (0, 1): 2}, 'ts': {(0, 0): (4, 4), (0, 1): (4, 4)}}
    (measures, meta), log = run_build(monkeypatch, s, [m1, m2], info)
    assert m1.key == 2
    assert m2.key is None
    assert m1.ts == (4, 4)
    assert m2.ts is None
    # the first system sets the key even when it is 0
    s = mk_system()
    m1 = bar(0, n=4)
    run_build(monkeypatch, s, [m1], {'key': {}, 'ts': {(0, 0): (4, 4)}})
    assert m1.key == 0


def test_build_song_accidentals_follow_the_bar(monkeypatch):
    s = mk_system()
    a, b, c = ev(10, dia=10, acc=1), ev(30, dia=10), ev(50, dia=13)
    d = ev(70, dia=10, acc=0)
    m1 = X.Measure(0, 0, 100, events=[a, b, c, d])
    e = ev(110, dia=10)
    m2 = X.Measure(0, 100, 200, events=[e, ev(130, dia=1), ev(150, dia=1), ev(170, dia=1)])
    info = {'key': {(0, 0): 1}, 'ts': {(0, 0): (4, 4)}}
    run_build(monkeypatch, s, [m1, m2], info)
    # key of one sharp: F# (dia 3 % 7 == 3 -> letter F) ; dia 10 is letter 3 (F) -> sharp from the key
    assert a.heads[0].alter == 1
    assert b.heads[0].alter == 1
    assert d.heads[0].alter == 0
    assert c.heads[0].alter == X.KS_ALTER[1][13 % 7]
    assert e.heads[0].alter == X.KS_ALTER[1][10 % 7]             # the memo does not cross the bar line
