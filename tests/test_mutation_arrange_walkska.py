"""Mutation-killing tests of arrange.comp_dyads, in_reach, build_rhythm_walk_comp, ska_mode and ska_strokes."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from sjjrs import chords as CH

N = -1


def test_comp_dyads_exact_shapes_and_order():
    assert AR.comp_dyads({0, 4, 7}, 5) == [
        (N, N, N, 0, N, 0), (N, N, N, N, 1, 0), (N, N, N, 0, 1, N), (N, N, N, N, 1, 3), (N, N, N, N, 5, 3),
        (N, N, N, 5, N, 3), (N, N, N, 5, 5, N)]
    assert AR.comp_dyads({0, 4}) == [(N, N, N, N, 1, 0), (N, N, N, 5, 5, N), (N, N, N, N, 5, 8), (N, N, N, 9, N, 8)]
    assert AR.comp_dyads({0, 7}) == [(N, N, N, 0, 1, N), (N, N, N, N, 1, 3), (N, N, N, 5, N, 3), (N, N, N, 5, 8, N),
                                     (N, N, N, N, 8, 8)]
    full = AR.comp_dyads({0, 4, 7})                                  # frets up to 12 by default
    assert len(full) == 13
    assert full[-1] == (N, N, N, 12, N, 12)
    assert full[-3:-1] == [(N, N, N, 9, N, 8), (N, N, N, 9, 8, N)]


def test_comp_dyads_span_and_open_position_limits():
    assert (N, N, N, N, 0, 3) in AR.comp_dyads({7, 11})              # an open string with fret 3: the open position's end
    assert (N, N, N, 12, 12, N) in AR.comp_dyads({7, 11})
    assert (N, N, N, N, 8, 7) in AR.comp_dyads({7, 11})
    assert (N, N, N, N, 1, 5) not in AR.comp_dyads({0, 9})           # frets 1 and 5: four frets apart
    assert (N, N, N, N, 1, 4) in AR.comp_dyads({0, 8})               # frets 1 and 4: three apart, the limit


def test_in_reach_boundary_and_open_strings():
    assert AR.in_reach((N, N, N, 8, N, N), 3)
    assert not AR.in_reach((N, N, N, 9, N, N), 3)
    assert AR.in_reach((N, N, N, 0, N, N), 7)                       # an open string is never out of reach
    assert not AR.in_reach((N, N, N, N, 1, N), 7)                   # fret 1 is fretted


def _comp_song(monkeypatch, events, stab_results):
    """build_rhythm_walk_comp over scripted comp events and comp_stab answers; returns (part, comp_stab calls)."""
    spec = CH.make_spec(0, 0, '')
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [(Fr(0), Fr(8), spec, 'C')])
    monkeypatch.setattr(AR, 'comp_events', lambda song: events)
    calls, answers = [], iter(stab_results)

    def stab(pcs, hand, prev):
        calls.append((hand, prev))
        return next(answers)
    monkeypatch.setattr(AR, 'comp_stab', stab)
    return AR.build_rhythm_walk_comp(NS()), calls


def test_walk_comp_hand_and_voice_leading_state(monkeypatch):
    spec = CH.make_spec(0, 0, '')
    a, b = (N, N, N, 5, 5, 3), (N, N, N, 0, 1, N)
    ev = [(Fr(0), Fr(1), 'stab', None, spec, 'C'), (Fr(1), Fr(2), 'bass', 48, spec, 'C'),
          (Fr(2), Fr(3), 'stab', None, spec, 'C'), (Fr(3), Fr(4), 'stab', None, spec, 'C'),
          (Fr(4), Fr(5), 'stab', None, spec, 'C'), (Fr(5), Fr(6), 'stab', None, spec, 'C')]
    part, calls = _comp_song(monkeypatch, ev, [(a, 3), (a, 3), (b, 2), (None, 0), (a, 3)])
    assert calls[0] == (0, None)                                     # no bass note yet: hand 0, no previous stab
    hand = part.notes[0].fret
    assert calls[1:] == [(hand, a)] * 4          # the first triad is the previous stab; a two-tone one / a miss is not
    assert part.info['stabs'] == 4
    assert part.info['two_tone_stabs'] == 1
    assert part.info['missing_stabs'] == 1
    assert [s.region for s in part.strums] == [0, 1, 2, 3]           # each strum points at its own region
    assert [r[:2] for r in part.regions] == [(s.start, s.end) for s in part.strums]
    top = max([hand] + [f for t in part.templates for f in t.frets])
    assert part.info == {'notes': 1, 'stabs': 4, 'two_tone_stabs': 1, 'missing_stabs': 1,
                         'templates': len(part.templates), 'highest_fret': top}


def test_walk_comp_without_events_has_highest_fret_zero(monkeypatch):
    part, _ = _comp_song(monkeypatch, [], [])
    assert part.info == {'notes': 0, 'stabs': 0, 'two_tone_stabs': 0, 'missing_stabs': 0, 'templates': 0,
                         'highest_fret': 0}


def test_walk_comp_raises_the_fret_cap_one_fret_at_a_time(monkeypatch):
    spec = CH.make_spec(0, 0, '')
    caps = []
    real = AR.S2B.assign_frets
    monkeypatch.setattr(AR.S2B, 'assign_frets', lambda p, s, cap: caps.append(cap) or real(p, s, cap))
    _comp_song(monkeypatch, [(Fr(0), Fr(1), 'bass', 64, spec, 'C')], [])
    assert caps == [9]                                               # E4 on the G string: fret 9, not 10 (steps of 2)


def test_ska_mode_without_the_attribute_is_backbeat():
    assert AR.ska_mode(NS(first_ts=(4, 4))) == 'backbeat'


class _Bar:
    def __init__(self, ts, start, length, vidx):
        self.ts, self.start, self.length, self.vidx = ts, Fr(start), Fr(length), vidx
        self.end = self.start + self.length


def test_ska_strokes_pickup_only_with_more_than_one_bar():
    one = NS(measures=[_Bar((4, 4), 0, 1, 0)])                       # a lone short bar is no pickup: beat 1 (none)
    assert AR.ska_strokes(one, 'backbeat') == []
    two = NS(measures=[_Bar((4, 4), 0, 1, 0), _Bar((4, 4), 1, 4, 1)])
    assert [float(t) for t, _ in AR.ska_strokes(two, 'backbeat')] == [0, 2, 4]   # the pickup is beat 4, then 2 and 4


def test_ska_strokes_stay_inside_the_bar():
    bar = NS(measures=[_Bar((4, 4), 0, Fr(3, 2), 1)])                # the second beat's "and" would be the bar's end
    assert [float(t) for t, _ in AR.ska_strokes(bar, 'offbeat')] == [0.5]
