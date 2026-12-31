"""Mutation step 08: sjjpdf.m21out details (beam groups, printed accidentals, voice offsets and gaps)."""
from fractions import Fraction as Fr

from sjjpdf import m21out
from test_mutation_sjj_extract_m21_build import ev, head, measures_of, meas, song

import sjj_extract as X


def test_a_beamed_quarter_does_not_open_a_beam_group():
    q = ev(0, [head(30)], base=Fr(1), beam_key='k')
    e1 = ev(1, [head(31)], base=Fr(1, 2), beam_key='k')
    e2 = ev(Fr(3, 2), [head(32)], base=Fr(1, 2), beam_key='k')
    assert m21out._beam_groups([q, e1, e2]) == [[e1, e2]]
    h = ev(0, [head(30)], base=Fr(2), beam_key='k')     # a half note neither
    assert m21out._beam_groups([h, e1, e2]) == [[e1, e2]]


def test_printed_accidentals_are_shown_and_implied_ones_hidden():
    flat = m21out._m21_head(head(30, alter=-1, acc=-1))
    nat = m21out._m21_head(head(30, alter=0, acc=0))
    sharp = m21out._m21_head(head(30, alter=1, acc=1))
    key_sharp = m21out._m21_head(head(30, alter=1))
    plain = m21out._m21_head(head(30))
    assert (flat.pitch.accidental.name, flat.pitch.accidental.displayStatus) == ('flat', True)
    assert (nat.pitch.accidental.name, nat.pitch.accidental.displayStatus) == ('natural', True)
    assert (sharp.pitch.accidental.name, sharp.pitch.accidental.displayStatus) == ('sharp', True)
    assert (key_sharp.pitch.accidental.name, key_sharp.pitch.accidental.displayStatus) == ('sharp', False)
    assert plain.pitch.accidental is None


def test_voice_offsets_keep_triplets_exact_and_skip_overlaps():
    a = ev(0, [head(30)], base=Fr(1, 2), tuplet=(3, 2))
    b = ev(Fr(1, 3), [head(31)], base=Fr(1, 2), tuplet=(3, 2))
    late = ev(Fr(1, 2), [head(32)], base=Fr(1, 2))      # overlaps b: skipped
    c = ev(Fr(2, 3), [head(33)], base=Fr(1, 2), tuplet=(3, 2))
    d = ev(2, [head(34)])
    sc = X.build_m21(song(), [meas([a, b, late, c, d], ts=(4, 4))], {})
    (v,) = measures_of(sc, 'RH')[0].voices
    got = [(e.offset, e.quarterLength, e.isRest) for e in v.notesAndRests]
    assert got == [(0.0, Fr(1, 3), False), (Fr(1, 3), Fr(1, 3), False), (Fr(2, 3), Fr(1, 3), False),
                   (1.0, 1.0, True), (2.0, 1.0, False), (3.0, 1.0, True)]
    assert not hasattr(late, 'm21')
