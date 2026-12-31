"""Mutation-killing tests of arrange._approach_chord, _add_bossa, triad_shapes, triad_fingers and _harmonic_rank."""
from fractions import Fraction as Fr

from sjjrs import arrange as AR
from sjjrs import chords as CH


def test_approach_chord_template_strum_region_and_cut_notes():
    capo = 2
    spec = CH.make_spec(0, 0, '')
    nxt = {'sp': spec, 'fingers': (1, 2, 3, 4, 1, 2), 'barre': True}
    part = AR.Part('x', 6, capo=capo)
    part.templates.append(AR.Template('old', (-1,) * 6, (-1,) * 6))
    part.regions.append((Fr(1), Fr(4), 0))
    part.strums.append(AR.Strum(Fr(3), Fr(4), 0, 0))
    N = AR.Note
    part.notes = [N(Fr(2), Fr(4), 40, 0, 5),             # fretted above the capo, rings over the strum: cut
                  N(Fr(2), Fr(4), 40, 0, capo),           # fret == capo: kept
                  N(Fr(2), Fr(4), 40, 0, 0),              # open: kept
                  N(Fr(3), Fr(4), 40, 0, 5),              # starts with the strum: kept
                  N(Fr(2), Fr(3), 40, 0, 5),              # ends where the strum starts (nothing to cut)
                  N(Fr(7, 2), Fr(5), 40, 0, 5),           # starts after the strum: kept
                  N(Fr(1, 2), Fr(4), 40, 0, 5)]           # starts before the region: kept
    AR._approach_chord(part, {}, nxt, ((-1, -1, 4, 0, 2, 3), -1), capo)
    tpl = part.templates[-1]
    assert tpl.frets == (-1, -1, 4, 0, 2, 3)
    assert tpl.fingers == (-1, -1, 3, 4, 1, 2)             # -1 only on muted strings; an open string keeps its finger
    assert tpl.barre is True
    assert tpl.name == CH.spec_name(spec.shifted(capo - 1))
    assert part.regions == [(Fr(1), Fr(3), 0), (Fr(3), Fr(4), 1)]
    st = part.strums[-1]
    assert (st.start, st.end, st.chord, st.region, st.slide_to) == (3, 4, 1, 1, -1)
    assert [n.end for n in part.notes] == [3, 4, 4, 4, 3, 5, 4]


def _bossa_shape():
    absf = (-1, -1, 3, 2, 0, 3)
    return ('C', absf, (1, 2, 3, 4, 1, 2), True)


def test_add_bossa_thumb_notes_get_the_capo_and_the_finger_only_on_the_shapes_fret():
    capo = 2
    thumb = {'a': (2, 3), 'b': (2, 1), 'o': (1, 0)}      # fret 3 + capo = 5 (moved), 1 + capo = 3 (the shape's), 0 open
    part = AR.Part('x', 6, capo=capo)
    hits = [(Fr(0), 'a', False), (Fr(1), 'b', False), (Fr(2), 'o', False)]
    AR._add_bossa(part, {}, hits, Fr(3), thumb, [3, 4], _bossa_shape(), capo)
    assert [(n.start, n.end, n.midi, n.string, n.fret, n.finger) for n in part.notes] == [
        (0, 1, CH.OPEN[2] + capo + 3, 2, 5, -1),
        (1, 2, CH.OPEN[2] + capo + 1, 2, 3, 3),
        (2, 3, CH.OPEN[1] + capo, 1, 0, -1)]
    assert not part.strums


def test_add_bossa_chords_frets_fingers_barre_and_length():
    capo = 2
    thumb = {'a': (2, 3), 'b': (2, 1)}
    part = AR.Part('x', 6, capo=capo)
    part.regions.append((Fr(0), Fr(2), 0))
    AR._add_bossa(part, {}, [(Fr(0), 'a', True), (Fr(1, 4), None, True), (Fr(1), 'b', True)], Fr(2), thumb, [3, 4],
                  _bossa_shape(), capo)
    first, second, third = (part.templates[st.chord] for st in part.strums)
    # the thumb 'a' moves string 2 to fret 5 (no finger); the treble strings keep the shape; the rest is not played
    assert first.frets == (-1, -1, 5, 2, 0, -1)
    assert first.fingers == (-1, -1, -1, 4, 1, -1)
    assert second.frets == (-1, -1, -1, 2, 0, -1)
    assert second.fingers == (-1, -1, -1, 4, 1, -1)
    assert third.frets == (-1, -1, 3, 2, 0, -1)
    assert third.fingers == (-1, -1, 3, 4, 1, -1)
    assert first.barre is True
    assert [(st.start, st.end, st.region) for st in part.strums] == [
        (0, Fr(1, 4), 0), (Fr(1, 4), Fr(3, 4), 0), (1, Fr(3, 2), 0)]


def test_add_bossa_a_muted_string_has_no_finger_and_no_barre_is_kept():
    part = AR.Part('x', 6, capo=0)
    absf = (3, -1, -1, 2, -1, -1)                         # a muted string with a finger in the tuple
    AR._add_bossa(part, {}, [(Fr(0), None, True)], Fr(1), {}, [0, 3], ('C', absf, (1, 2, 3, 4, 1, 2), False), 0)
    t = part.templates[0]
    assert t.frets == (3, -1, -1, 2, -1, -1)
    assert t.fingers == (1, -1, -1, 4, -1, -1)
    assert t.barre is False


def test_triad_shapes_span_open_position_and_order():
    assert (-1, -1, -1, 5, 2, 2) in AR.triad_shapes({0, 1, 6})           # a span of exactly TRIAD_SPAN is allowed
    assert (-1, -1, -1, 3, 1, 0) in AR.triad_shapes({0, 4, 10})          # an open string up to CH.OPEN_POSITION
    assert (-1, -1, -1, 4, 5, 0) not in AR.triad_shapes({0, 4, 9, 5})    # ... but not above it
    out = AR.triad_shapes({0, 1, 2, 3, 6})
    assert out != sorted(out)                                            # the order is the neck position, not tuples
    assert out == sorted(out, key=lambda fr: (max(fr), sum(fr), fr))


def test_triad_fingers_fourth_finger_is_the_limit():
    assert AR.triad_fingers((-1, -1, -1, 1, 3, 6)) == ((-1, -1, -1, 1, 3, 4), False)


def test_harmonic_rank_treats_frets_4_and_9_alike():
    assert AR._harmonic_rank(12, None) == (0, 12)
    assert AR._harmonic_rank(5, None) == (2, 5)
    assert AR._harmonic_rank(4, None) == (3, 4)
    assert AR._harmonic_rank(9, None) == (3, 9)
    assert AR._harmonic_rank(9, 7) == (3, 2)
