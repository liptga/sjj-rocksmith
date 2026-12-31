"""Mutation tests of sjjrs.arrange (step 01): build_lead_melody_chords, chord_melody_shapes, _pentatonic, _neighbours,
lick_paths."""
from types import SimpleNamespace

from sjjrs import arrange as AR


# --------------------------------------------------------------------------- build_lead_melody_chords

def _patched(monkeypatch, stops):
    calls = {}

    def melody_stops(song, chords):
        calls['chords'] = chords
        return [[a, b, list(c)] for a, b, c in stops]

    fold, shape, frets = AR._fold_stops, AR._stop_shape, AR.S2B.assign_frets

    def fold_stops(*args):
        calls['fold'] = args[1:]
        return fold(*args)

    def stop_shape(*args):
        calls.setdefault('shape', []).append(args[1:])
        return shape(*args)

    def assign_frets(pitches, tuning, max_fret):
        calls['frets'] = max_fret
        return frets(pitches, tuning, max_fret)

    monkeypatch.setattr(AR, '_melody_stops', melody_stops)
    monkeypatch.setattr(AR, '_fold_stops', fold_stops)
    monkeypatch.setattr(AR, '_stop_shape', stop_shape)
    monkeypatch.setattr(AR.S2B, 'assign_frets', assign_frets)
    return calls


def test_melody_chords_default_range_and_arguments(monkeypatch):
    calls = _patched(monkeypatch, [(0, 1, [52, 59]), (1, 2, [100])])        # 100: above the guitar, folded
    part = AR.build_lead_melody_chords(object())
    assert calls['chords'] is True
    assert calls['fold'] == (0, -1, 40, 64 + 22)
    assert calls['frets'] == 22
    assert calls['shape'] == [(AR.GUITAR_HIGH_TO_LOW, 22, True)] * 2
    assert part.info['folded'] == 1
    assert part.info['chords'] == 1
    assert part.info['notes'] == 1
    assert [r[:2] for r in part.regions] == [(0, 1)]
    assert (part.strums[0].start, part.strums[0].end) == (0, 1)


def test_melody_chords_highest_fret_counts_the_chord_frets(monkeypatch):
    _patched(monkeypatch, [(0, 1, [52, 59])])
    part = AR.build_lead_melody_chords(object(), 15)
    top = max(f for t in part.templates for f in t.frets)
    assert top > 0
    assert not part.notes
    assert part.info['highest_fret'] == top


# --------------------------------------------------------------------------- chord_melody_shapes

def test_chord_melody_shapes_open_string_counts_as_played():
    assert AR.chord_melody_shapes(52, {4}, 1, 12) == [(0, 7, -1, -1, -1, -1)]      # E2 open + E3 on the A string


def test_chord_melody_shapes_pool_reaches_two_octaves_down_from_the_low_string():
    shapes = AR.chord_melody_shapes(65, {4}, 1, 22)
    assert (0, 20, -1, -1, -1, -1) not in shapes                   # E2 is 25 semitones below F4: out of the pool
    assert all(AR.IV.GUITAR_TUNING[next(i for i, f in reversed(list(enumerate(s))) if f >= 0)]
               + s[next(i for i, f in reversed(list(enumerate(s))) if f >= 0)] == 65 for s in shapes)


def test_chord_melody_shapes_uses_the_given_tuning():
    drop = (39, 45, 50, 55, 59, 64)
    assert AR.chord_melody_shapes(51, {3}, 1, 12, drop) == [(0, 6, -1, -1, -1, -1)]
    assert AR.chord_melody_shapes(51, {3}, 1, 12) == []


# --------------------------------------------------------------------------- _pentatonic

def _song_with_key(**kw):
    return SimpleNamespace(measure_at=lambda t: SimpleNamespace(**kw))


def test_pentatonic_without_key_attribute_or_with_none_is_c_major():
    assert AR._pentatonic(_song_with_key(), 0) == {0, 2, 4, 7, 9}
    assert AR._pentatonic(_song_with_key(key=None), 0) == {0, 2, 4, 7, 9}


def test_pentatonic_wraps_modulo_twelve():
    assert AR._pentatonic(_song_with_key(key=3), 0) == {9, 11, 1, 4, 6}        # A major


# --------------------------------------------------------------------------- _neighbours

def test_neighbours():
    pitches = [60, 62, 64]
    assert AR._neighbours(pitches, 62) == [60, 64]
    assert AR._neighbours(pitches, 55) == [60]                  # nothing below: not the last pitch
    assert AR._neighbours(pitches, 60) == [62]
    assert AR._neighbours(pitches, 64) == [62]                  # nothing above
    assert AR._neighbours(pitches, 99) == [64]
    assert AR._neighbours([60, 64], 62) == [60, 64]
    assert AR._neighbours([60, 62, 62, 64], 62) == [60, 64]


# --------------------------------------------------------------------------- lick_paths

def _reference(pitches, starts, ends, n, repeat):
    out = []
    goals = {i for i, p in enumerate(pitches) if p in ends}

    def walk(idx, moves):
        if len(idx) == n:
            if idx[-1] in goals:
                cost = (sum(abs(m) == 2 for m in moves) + sum(a * b < 0 for a, b in zip(moves, moves[1:]))
                        + (0.5 if pitches[idx[-1]] == repeat else 0))
                out.append((cost, [pitches[i] for i in idx]))
            return
        for m in (-2, -1, 1, 2):
            j = idx[-1] + m
            if 0 <= j < len(pitches):
                walk(idx + [j], moves + [m])

    for a in starts:
        if a in pitches:
            walk([pitches.index(a)], [])
    return sorted(out, key=lambda c: c[0])


def test_lick_paths_equal_an_independent_enumeration_in_order():
    pitches = [60, 62, 64, 67, 69, 72, 74]
    for starts, ends, n, repeat in (([61, 64, 60], [67, 62, 99], 4, 67), ([74, 60], [60, 74, 64], 5, 74),
                                    ([60], [64], 3, None), ([72, 62], [69], 5, 69)):
        got = AR.lick_paths(pitches, starts, ends, n, repeat)
        assert got
        assert got == _reference(pitches, starts, ends, n, repeat)


def test_lick_paths_skip_an_unknown_start_and_keep_going():
    pitches = [60, 62, 64, 67, 69]
    assert AR.lick_paths(pitches, [61, 60], [64], 3) == [(0, [60, 62, 64])]
