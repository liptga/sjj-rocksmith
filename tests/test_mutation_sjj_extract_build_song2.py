"""Mutation-step 209 (second round): build_song of tools/sjj_extract.py - the arguments it hands to its helpers,
several systems and pages, the order of key / time-signature changes, trailing empty bars and the re-solving of
unpaired partial bars (solve_measure is replaced by a scripted stub)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import sjj_extract as X
import sjjpdf.song as SG


def ev(x=0.0, dia=10, staff=0, base=Fr(1), acc=None, onset=None, nheads=1):
    e = X.Event(staff, x, base=base)
    e.up = True
    e.onset = onset
    e.heads = [SimpleNamespace(dia=dia, acc=acc, alter=0, x=x + 10 * i, ev=e, kind='q') for i in range(nheads)]
    return e


def mk_system(pno=0, size1=30):
    st0 = X.Staff(X.Glyph('&', 50, 100, 20, 'M'), 0)
    st1 = X.Staff(X.Glyph('?', 50, 160, size1, 'M'), 1)
    page = SimpleNamespace(pno=pno, curves=[], lyrics=[])
    return X.System(page, st0, st1, 0)


class Rig:
    """Fakes Page / find_systems / parse_system / attach_* and records how build_song calls them."""

    def __init__(self, monkeypatch, pages, parsed, solve=None):
        # pages: {pno: [system, ...]}; parsed: {id(system): (measures, info)}
        self.calls = []
        self.cache = {}
        self.pages = pages
        self.parsed = parsed
        monkeypatch.setattr(SG, 'Page', lambda pg, no: SimpleNamespace(pno=no - 1, args=(pg, no)))
        monkeypatch.setattr(SG, 'find_systems', self.find_systems)
        monkeypatch.setattr(SG, 'parse_system', self.parse_system)
        monkeypatch.setattr(SG, 'attach_curves', lambda *a: self.calls.append(('curves', a)))
        monkeypatch.setattr(SG, 'attach_text', lambda *a: self.calls.append(('text', a)) or 4)
        if solve:
            monkeypatch.setattr(SG, 'solve_measure', solve)

    def find_systems(self, P, sid):
        self.calls.append(('find', P.args, sid))
        return list(self.pages[P.pno])

    def parse_system(self, s, log):
        self.calls.append(('parse', s, log))
        return self.parsed[id(s)]

    def run(self, pages=(0,)):
        self.log = []
        song = X.Song(12, 't', list(pages))
        self.song = song
        doc = {p: 'D%d' % p for p in pages}
        return X.build_song(doc, song, self.cache, self.log)


def stub_solve(record):
    def solve(m, ts_len, hw, log, tag):
        record.append((m, ts_len, hw, tag))
        m.length, m.ok = ts_len, True
        return 'A'
    return solve


def test_build_song_hands_exact_arguments_to_helpers(monkeypatch):
    s1, s2, s3 = mk_system(0), mk_system(0), mk_system(1)
    a1, a2 = X.Measure(0, 0, 100, events=[ev(10)]), X.Measure(0, 100, 200, events=[ev(110)])
    b1 = X.Measure(1, 0, 100, events=[ev(10)])
    c1, c2, c3 = (X.Measure(2, 0, 100, events=[ev(10)]), X.Measure(2, 100, 200, events=[ev(110)]),
                  X.Measure(2, 200, 300, events=[ev(210)]))
    parsed = {
        id(s1): ([a1, a2], {'key': {(0, 0): 2, (0, 1): 3, (1, 1): 5, (0, 2): 6}, 'ts': {(0, 0): (3, 8), (0, 2): (9, 8)}}),
        id(s2): ([b1], {'key': {(0, 0): 3}, 'ts': {}}),
        # the same signature on both staves, the bass staff first by column: columns count, not staves
        id(s3): ([c1, c2, c3], {'key': {(0, 0): 3}, 'ts': {(0, 2): (2, 2), (1, 1): (2, 2)}}),
    }
    record = []
    rig = Rig(monkeypatch, {0: [s1, s2], 1: [s3]}, parsed, stub_solve(record))
    measures, meta = rig.run(pages=(0, 1))
    assert measures == [a1, a2, b1, c1, c2, c3]
    # Page(doc[pno], pno + 1) is cached under the page number; find_systems gets that page and the running system id
    assert rig.cache[0].args == ('D0', 1)
    assert rig.cache[1].args == ('D1', 2)
    assert set(rig.cache) == {0, 1}
    assert [c[1:] for c in rig.calls if c[0] == 'find'] == [(('D0', 1), 0), (('D1', 2), 2)]
    assert [(c[1], c[2]) for c in rig.calls if c[0] == 'parse'] == [(s1, rig.log), (s2, rig.log), (s3, rig.log)]
    # key: set by the first system, by a later system only when it differs, by a mid-system change of staff 0 only
    assert [m.key for m in measures] == [2, 3, None, None, None, None]
    # time signatures: ignored beyond the last bar, the first of two equal ones (by column) wins
    assert [m.ts for m in measures] == [(3, 8), None, None, None, (2, 2), None]
    assert [m.ts_eff for m in measures] == [(3, 8)] * 4 + [(2, 2)] * 2
    # the solver gets the bar length, the first system's treble-staff half width and a tag with song / bar / page
    assert [r[1] for r in record] == [Fr(3, 2)] * 4 + [Fr(4)] * 2
    assert all(r[2] == s1.st[0].hw for r in record)
    assert s1.st[0].hw != s1.st[1].hw
    assert [r[3] for r in record] == ['song 12 m1 (p0)', 'song 12 m2 (p0)', 'song 12 m3 (p0)', 'song 12 m4 (p1)',
                                      'song 12 m5 (p1)', 'song 12 m6 (p1)']
    # the box above / below the staves uses each staff's own spacing
    assert a1.ybox == (s1.st[0].top - 6 * s1.st[0].sp, s1.st[1].bottom + 5 * s1.st[1].sp)
    assert s1.st[0].sp != s1.st[1].sp
    # attach_curves / attach_text get everything, in order, and the verse count is passed on
    systems = [s1, s2, s3]
    sys_meta = [(s1, [a1, a2]), (s2, [b1]), (s3, [c1, c2, c3])]
    assert ('curves', (sys_meta,)) in rig.calls
    assert ('text', (systems, sys_meta, rig.log, rig.song)) in rig.calls
    assert meta['verses'] == 4
    assert meta['systems'] == 3
    assert meta['labels']['A'] == 6


def test_build_song_trailing_empty_bars(monkeypatch):
    s = mk_system()
    m1, e1, e2 = X.Measure(0, 0, 100, events=[ev(10)]), X.Measure(0, 100, 150), X.Measure(0, 150, 200)
    info = {'key': {}, 'ts': {(0, 0): (4, 4)}}
    rig = Rig(monkeypatch, {0: [s]}, {id(s): ([m1, e1, e2], info)}, stub_solve([]))
    assert rig.run()[0] == [m1]
    # a lone empty bar stays (the system is not dropped)
    s = mk_system()
    lone = X.Measure(0, 0, 100)
    rig = Rig(monkeypatch, {0: [s]}, {id(s): ([lone], info)}, stub_solve([]))
    assert rig.run()[0] == [lone]


def test_build_song_unpaired_partial_bars_are_resolved(monkeypatch):
    s = mk_system()
    lengths = [2, None, 1, 2, 2, 5, 4, 1, 4, 1, 4, 1]
    n = len(lengths)
    ms = [X.Measure(0, 100 * i, 100 * i + 100, events=[ev(100 * i + 10, onset=Fr(0)), ev(100 * i + 50, onset=Fr(1))])
          for i in range(n)]
    info = {'key': {}, 'ts': {(0, 0): (4, 4)}}
    # the re-solve of bar index -> (length, ok) it leaves behind
    outcome = {2: (Fr(3), True), 7: (Fr(4), True), 9: (Fr(4), False)}
    index = {id(m): i for i, m in enumerate(ms)}
    second = []
    state = {}

    def solve(m, tl, hw, log, tag):
        i = index[id(m)]
        if tag == '':                                          # the re-solve of an unpaired bar
            second.append((i, tl, hw, m.edge, log))
            state[i] = (list(m.events), [(e, list(e.heads), e.onset, e.voice, e.base) for e in m.events], m.length, m.ok)
            m.length, m.ok = outcome[i]
            for e in m.events:
                e.onset, e.voice, e.base = Fr(7), 4, Fr(9)
                for h in e.heads:
                    h.ev = None
                e.heads = []
            m.events = []
            return 'A'
        m.length, m.ok = (Fr(lengths[i]) if lengths[i] is not None else None), True
        log.append('%s: doubtful' % tag)
        return 'A'

    monkeypatch.setattr(SG, 'solve_measure', solve)
    heads = {}
    for m in ms:
        for e in m.events:
            heads[e] = list(e.heads)
    rig = Rig(monkeypatch, {0: [s]}, {id(s): (ms, info)}, solve)
    measures, meta = rig.run()
    # exactly the middle bars that are short, whose neighbours do not complete them, are solved again as full bars
    assert [c[0] for c in second] == [2, 7, 9]
    assert all(c[1] == Fr(4) and c[2] == s.st[0].hw and c[3] is False for c in second)
    assert all(c[4] is not rig.log for c in second)          # the re-solve logs into a scratch list
    assert meta['labels']['A'] == n
    # a failed re-solve (other length, or not ok) puts the bar back exactly as it was
    for i in (2, 9):
        m = ms[i]
        events, saved, length, ok = state[i]
        assert m.events == events
        assert (m.length, m.ok) == (length, ok)
        for e, hs, on, v, b in saved:
            assert (e.heads, e.onset, e.voice, e.base) == (hs, on, v, b)
            assert all(h.ev is e for h in e.heads)
    # a successful one keeps the new result and drops only that bar's doubtful-rhythm line from the log
    assert ms[7].length == Fr(4)
    assert ms[7].ok is True
    assert ms[7].events == []
    assert 'song 12 m8 (p0): doubtful' not in rig.log
    assert 'song 12 m7 (p0): doubtful' in rig.log
    assert 'song 12 m9 (p0): doubtful' in rig.log
    assert len(rig.log) == n - 1


def test_build_song_accidental_memo_order_and_staves(monkeypatch):
    s = mk_system()
    # the sharp sits on the later x but the earlier onset: it is read first; the other staff does not share the memo
    late_sharp = ev(50, dia=10, acc=1, onset=Fr(0))
    early_x = ev(10, dia=10, onset=Fr(1))
    other_staff = ev(30, dia=10, staff=1, onset=Fr(2))
    # a chord: heads are read from the left
    chord = ev(70, dia=13, onset=Fr(3), nheads=2)
    chord.heads[1].acc = 1
    chord.heads[1].dia = 13
    chord.heads[0].x, chord.heads[1].x = 90, 80          # the head with the accidental is the left one
    for e in (other_staff, chord):
        for h in e.heads:
            h.alter = 9                                  # every head is rewritten, on both staves
    m = X.Measure(0, 0, 100, events=[early_x, late_sharp, other_staff, chord])
    info = {'key': {(0, 0): 0}, 'ts': {(0, 0): (4, 4)}}
    rig = Rig(monkeypatch, {0: [s]}, {id(s): ([m], info)}, stub_solve([]))
    rig.run()
    assert late_sharp.heads[0].alter == 1
    assert early_x.heads[0].alter == 1
    assert other_staff.heads[0].alter == 0
    assert chord.heads[1].alter == 1
    assert chord.heads[0].alter == 1
