"""Mutation-killing tests of arrange._boomchick_strokes, _add_boomchick, _boomchick_shape, carter_run_pitches,
carter_run_frets and _carter_run."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from sjjrs import chords as CH

C_MAJOR = {0, 2, 4, 5, 7, 9, 11}


# --------------------------------------------------------------------------- _boomchick_strokes

def _grid(nb, subs):
    """The finger grid of a bar of nb pulses with `subs` strokes per pulse, one stroke every half unit."""
    return [(Fr(k, 2), nb, k, subs) for k in range(nb * subs)]


def test_strokes_of_a_compound_bar_use_every_stroke():
    song = NS()                                            # no `slashes` attribute at all
    got = AR._boomchick_strokes(song, _grid(2, 3), Fr(0), Fr(3))
    assert got == [(Fr(0), 'B'), (Fr(1, 2), 'c'), (Fr(1), 'c'), (Fr(3, 2), 'F'), (Fr(2), 'c'), (Fr(5, 2), 'c')]


def test_strokes_of_a_simple_bar_use_the_pulses_only():
    song = NS()
    assert AR._boomchick_strokes(song, _grid(4, 2), Fr(0), Fr(4)) == [(Fr(0), 'B'), (Fr(1), 'c'), (Fr(2), 'F'),
                                                                      (Fr(3), 'c')]
    # a region starting off the pulses: the first bass stroke is the root
    assert AR._boomchick_strokes(song, _grid(4, 2), Fr(1, 2), Fr(4)) == [(Fr(1, 2), 'c'), (Fr(1), 'c'), (Fr(2), 'B'),
                                                                         (Fr(3), 'c')]


def test_strokes_follow_the_slashes():
    song = NS(slashes=[(Fr(3, 2), Fr(5, 2))])
    got = AR._boomchick_strokes(song, _grid(4, 2), Fr(0), Fr(4))
    assert got == [(Fr(0), 'B'), (Fr(1), 'c'), (Fr(3, 2), 'c'), (Fr(3), 'c')]    # pulse 2 lies inside the slash
    song = NS(slashes=[(Fr(4), Fr(5))])                                          # a slash starting at the end
    assert AR._boomchick_strokes(song, _grid(4, 2), Fr(0), Fr(4))[-1] == (Fr(3), 'c')


# --------------------------------------------------------------------------- _add_boomchick

def test_add_boomchick_notes_and_strums():
    part = AR.Part('x', 6, capo=2)
    part.regions.append((Fr(0), Fr(2), 0))
    strokes = [(Fr(0), 'B'), (Fr(1, 2), 'c'), (Fr(1), 'F'), (Fr(3, 2), 'F')]
    AR._add_boomchick(part, strokes, Fr(2), 7, (0, 3), (1, 0), 2)
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in part.notes] == [
        (Fr(0), Fr(1, 2), 45, 0, 5), (Fr(1), Fr(3, 2), 47, 1, 0), (Fr(3, 2), Fr(2), 47, 1, 0)]
    assert [(s.start, s.end, s.chord, s.region) for s in part.strums] == [(Fr(1, 2), Fr(1), 7, 0)]
    part = AR.Part('x', 6)
    AR._add_boomchick(part, [(Fr(0), 'F')], Fr(1), 0, (0, 3), (2, 4), 0)
    assert (part.notes[0].midi, part.notes[0].fret) == (54, 4)


# --------------------------------------------------------------------------- _boomchick_shape

def test_boomchick_shape_names_capo_and_strummed_voicing():
    c = CH.make_spec(0, 0, '')
    part = AR.Part('x', 6)
    v, cid, bass, alt, chick = AR._boomchick_shape(part, {}, c, 'X', 0)
    assert v.frets == (-1, 3, 2, 0, 1, 0)
    assert (cid, bass, alt, chick) == (0, 1, (0, 3), 1)
    assert [t.name for t in part.templates] == ['X', 'X']             # capo 0: the given name
    g = CH.make_spec(7, 7, '')
    part = AR.Part('x', 6)
    v, *_ = AR._boomchick_shape(part, {}, g, 'G', 0)
    assert v.frets == (3, 2, 0, 0, 0, 3)                              # the strummed shape, not the plain voicing
    part = AR.Part('x', 6, capo=2)
    v, cid, bass, alt, chick = AR._boomchick_shape(part, {}, c, 'X', 2)
    assert v.frets == (-1, 1, 0, 3, 3, 1)                             # searched with the capo
    assert [t.name for t in part.templates] == ['Bb', 'Bb']           # capo: the name of the shifted chord


def test_boomchick_shape_keeps_the_barre_on_both_templates():
    f = CH.make_spec(5, 5, 'm')                                       # Fm: a barre shape
    part = AR.Part('x', 6)
    v, *_ = AR._boomchick_shape(part, {}, f, 'F', 0)
    assert v.barre is True
    assert [t.barre for t in part.templates] == [True, True]


# --------------------------------------------------------------------------- carter_run_pitches

def test_carter_run_pitches_reach_and_steps():
    whole = {0, 2, 4, 6, 8, 10}
    assert AR.carter_run_pitches(40, 48, whole) is None               # eight semitones: out of reach
    assert AR.carter_run_pitches(40, 46, whole) == [40, 42, 44]
    assert AR.carter_run_pitches(43, 48, {7, 9, 0}) is None           # a 3-semitone gap is no scale step
    chromatic = set(range(12))
    assert AR.carter_run_pitches(48, 52, chromatic) == [48, 49, 50, 51]
    assert AR.carter_run_pitches(48, 53, chromatic) is None           # five notes: too many


# --------------------------------------------------------------------------- carter_run_frets

def test_carter_run_frets_position_window():
    assert AR.carter_run_frets([41], (-1, 5, 5, 0, -1, -1), 0) is None       # an open string does not widen the window
    assert AR.carter_run_frets([41], (-1, 1, 5, 5, -1, -1), 0) == [(0, 1)]   # fret 1 does
    assert AR.carter_run_frets([47], (-1, 5, 5, 0, -1, -1), 0) == [(0, 7)]   # exactly the upper bound
    assert AR.carter_run_frets([43], (0, 0, 0, -1, -1, -1), 0) is None       # nothing fretted: window 0..2


# --------------------------------------------------------------------------- _carter_run

def test_carter_run_lengths_and_windows(monkeypatch):
    monkeypatch.setattr(AR, '_key_scale', lambda song, t: C_MAJOR)

    def run(frets, old_string, new_string, new_fret, s, e, capo=0):
        a = (Fr(s), Fr(e), NS(frets=frets), old_string)
        nf = tuple(new_fret if i == new_string else -1 for i in range(6))
        b = (Fr(e), Fr(e) + 4, NS(frets=nf), new_string)
        return AR._carter_run(NS(), a, b, capo, {Fr(e)})

    two = (-1, 0, 2, 2, 1, 0)                                        # A -> C: [45, 47]
    assert run(two, 1, 1, 3, 0, 1) == [(Fr(0), Fr(1, 2), 1, 0), (Fr(1, 2), Fr(1), 1, 2)]
    assert run(two, 1, 1, 3, Fr(1, 4), 1) is None                    # shorter than one beat
    three = (3, 2, 0, 0, 0, 3)                                       # G -> C: [43, 45, 47]
    assert run(three, 0, 1, 3, 0, 2) == [(Fr(0), Fr(1), 0, 3), (Fr(1), Fr(3, 2), 1, 0), (Fr(3, 2), Fr(2), 1, 2)]
    assert run(three, 0, 1, 3, Fr(1, 2), 2) is None                  # 3/2 is less than two beats
    four = (-1, 3, 2, 0, 1, 0)                                       # C -> G: [48, 50, 52, 53]
    got = run(four, 1, 3, 0, 0, 2)
    assert [t for t, _, _, _ in got] == [Fr(0), Fr(1, 2), Fr(1), Fr(3, 2)]
    assert [z for _, z, _, _ in got] == [Fr(1, 2), Fr(1), Fr(3, 2), Fr(2)]
    # with a capo the new bass note carries it too: G (43) on string 0 fret 1 -> C (48) on string 1 fret 1
    capo = (1, 0, 0, 2, 3, 1)
    assert run(capo, 0, 1, 1, 0, 2, capo=2) is not None
    assert [(st, r) for _, _, st, r in run(capo, 0, 1, 1, 0, 2, capo=2)] == [(0, 1), (0, 3), (1, 0)]
