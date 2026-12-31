"""Mutation-killing tests of mutation step 16: sjjpdf.song (span scan, signature changes, alters), sjjrs.arrange
(walking bass), sjjrs.rsxml (hand window) and validate (barring, PDF counts), with tiny synthetic inputs."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from music21 import meter, note, stream

import validate as V
from sjjpdf import song as SG
from sjjpdf.m21out import KS_ALTER
from sjjrs import arrange as AR
from sjjrs import rsxml


# ---------------------------------------------------------------- sjjpdf.song

def test_scan_span_returns_the_footer_tagged_foot():
    s = {'font': 'MulberryTextRegular', 'size': 8.0, 'text': ' (See also 12) ', 'chars': []}
    assert SG._scan_span(s, [], []) == ('foot', '(See also 12)')


def _system(pno):
    st = NS(top=100.0, bottom=120.0, sp=2.0)
    return NS(page=NS(pno=pno), st=[st, st])


def _measure():
    return NS(events=['e'], key=None, ts=None)


def test_parse_systems_records_only_real_signature_changes(monkeypatch):
    out = iter([
        ([_measure(), _measure()], {'key': {(0, 0): 0, (1, 1): 5}, 'ts': {(0, 0): (3, 4)}}),
        ([_measure(), _measure()], {'key': {(0, 0): 2, (0, 1): -1}, 'ts': {(0, 0): (3, 4), (0, 1): (4, 4)}}),
    ])
    monkeypatch.setattr(SG, 'parse_system', lambda s, log: next(out))
    ms, meta = SG._parse_systems([_system(1), _system(2)], [])
    assert [m.ts for m in ms] == [(3, 4), None, None, (4, 4)]      # a restated 3/4 at the next line is no change
    assert [m.key for m in ms] == [0, None, 2, -1]                  # the lower staff's key (5) is ignored
    assert [m.page for m in ms] == [1, 1, 2, 2]
    assert len(meta) == 2


def _head(dia, acc=None, x=0.0):
    return NS(dia=dia, acc=acc, x=x, alter='unset')


def test_accidentals_hold_per_staff_within_the_measure():
    sharp0, later0, other1 = _head(3, 1), _head(3), _head(3)
    rest_head = _head(3, -1)
    m = NS(key=None, events=[
        NS(staff=0, is_rest=False, onset=Fr(0), x=10.0, heads=[sharp0]),
        NS(staff=1, is_rest=False, onset=Fr(1), x=20.0, heads=[other1]),
        NS(staff=0, is_rest=True, onset=Fr(1), x=21.0, heads=[rest_head]),
        NS(staff=0, is_rest=False, onset=Fr(2), x=30.0, heads=[later0]),
    ])
    SG._assign_alters([m])
    assert m.key_eff == 0                                           # no key signature: C major
    assert (sharp0.alter, later0.alter) == (1, 1)                   # the sharp holds on its staff
    assert other1.alter == KS_ALTER[0][3] == 0                     # not on the other staff
    assert rest_head.alter == 'unset'


def test_assign_alters_defaults_to_no_key_and_follows_changes():
    a, b = _head(3), _head(3)
    m1 = NS(key=None, events=[NS(staff=0, is_rest=False, onset=None, x=0.0, heads=[a])])
    m2 = NS(key=1, events=[NS(staff=0, is_rest=False, onset=None, x=0.0, heads=[b])])
    SG._assign_alters([m1, m2])
    assert (m1.key_eff, m2.key_eff) == (0, 1)
    assert (a.alter, b.alter) == (KS_ALTER[0][3], KS_ALTER[1][3])
    assert a.alter != b.alter                                       # F vs F#


# ---------------------------------------------------------------- sjjrs.arrange

def test_walk_other_falls_back_to_the_perfect_fifth():
    assert AR._walk_other(NS(root=0, bass=0, tones={0, 4}), 28) == 35       # no fifth among the tones
    assert AR._walk_other(NS(root=0, bass=0, tones={0, 3, 6}), 28) == 34    # diminished fifth


def test_walk_region_approaches_the_next_root():
    p, sp, ap = AR._walk_region([0, 1, 2], 3, 28, 35, 33)
    assert (p, sp, ap) == ([28, 35, 32], [(0, 1), (1, 2), (2, 3)], 1)        # a half step below a higher root
    assert AR._walk_region([0, 1], 2, 30, 37, 30)[0] == [30, 31]            # not higher: from above
    assert AR._walk_region([0, 1], 2, 30, 37, 29)[0] == [30, 30]
    assert AR._walk_region([0], 2, 30, 37, 33) == ([30], [(0, 2)], 0)       # one beat: no approach
    assert AR._walk_region([0, 1, 2], 3, 28, 35, None)[0::2] == ([28, 35, 28], 0)


# ---------------------------------------------------------------- sjjrs.rsxml

def test_new_window_tie_break():
    spans = [(0.0, 5, 6)]                                            # windows 3, 4 and 5 all hold frets 5-6
    assert rsxml._new_window(spans, 0, None) == 3                    # the lowest one
    assert rsxml._new_window(spans, 0, 8) == 4                       # coming down: one fret below the span


# ---------------------------------------------------------------- validate

def _part(lengths, ts=None):
    p = stream.Part()
    for k, ql in enumerate(lengths):
        m = stream.Measure(number=k + 1)
        if ts and k == 0:
            m.append(meter.TimeSignature(ts))
        m.append(note.Note('C4', quarterLength=ql))
        p.append(m)
    return p


def test_measure_lengths_without_time_signature_are_none():
    lens, ts_list = V._measure_lengths_and_bars([_part([1, 2])])
    assert lens == [[1, 2]]
    assert ts_list == [None, None]
    assert V._measure_lengths_and_bars([_part([3], '3/4')])[1] == [3]


def test_barring_issues():
    four = [Fr(4)] * 6
    assert V._barring_issues([[Fr(1), 4, 3, 1, 4, 2]], four) == []          # pickup, a split bar, short last bar
    assert V._barring_issues([[4, 3, 4, 4]], four) == ['m2: short 3 < 4']
    assert V._barring_issues([[4, 5, 4]], four) == ['m2: too long 5 > 4']
    assert V._barring_issues([[4, 4], [4, 3]], four) == ['m2: staves differ 4 vs 3']


def test_count_pdf_page_sums_over_the_systems(monkeypatch):
    monkeypatch.setattr(V.X, 'in_sys', lambda s, y: s.y0 <= y < s.y1)
    systems = [NS(y0=0, y1=100, st=(NS(top=20, bottom=40), NS(top=60))),
               NS(y0=100, y1=200, st=(NS(top=120, bottom=140), NS(top=160)))]
    page = NS(chords=[NS(y=10), NS(y=110), NS(y=130)],
              lyrics=[NS(y=50, text='la'), NS(y=150, text='lu'), NS(y=150, text='-'), NS(y=150, text='–,')])
    assert V._count_pdf_page(page, systems) == (2, 2)
