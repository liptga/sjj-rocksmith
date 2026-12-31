"""Mutation-killing tests of arrange.harmonic_sets, harmonic_strikes, comp_beats and comp_events."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from sjjrs.score import Chord


def _song(ts, bars, length=None, chords=(), pickup=None):
    """A synthetic song of `bars` bars of the time signature `ts`; `pickup` replaces the first bar's length."""
    full = Fr(ts[0] * 4, ts[1])
    ms, t = [], Fr(0)
    for k in range(bars):
        ln = pickup if k == 0 and pickup is not None else full
        ms.append(NS(ts=ts, vidx=0, start=t, end=t + ln, length=ln))
        t += ln
    song = NS(measures=ms, length=Fr(t if length is None else length), first_ts=ts)
    song.measure_at = lambda x: next(m for m in ms if m.start <= x < m.end)
    song.chords = [Chord(Fr(c), r, r, '', str(r)) for c, r in chords]
    return song


# --------------------------------------------------------------------------- harmonic_sets


def test_harmonic_sets_order_prev_and_higher_strings():
    # frets 4 and 9 sound the same: the one nearer to the previous strike first (4 without one)
    assert [f[0] for f, _p in AR.harmonic_sets(frozenset({1, 5, 8}), 1)] == [4, 9]
    assert [f[0] for f, _p in AR.harmonic_sets(frozenset({1, 5, 8}), 1, prev=12)] == [9, 4]
    # nothing else decides (no root among the pcs, three strings, fret 12): the higher strings first
    top = [f for f, _p in AR.harmonic_sets(frozenset(range(12)), 0)[:4]]
    assert top == [(-1, -1, -1, 12, 12, 12), (-1, -1, 12, 12, 12, -1), (-1, 12, 12, 12, -1, -1),
                   (12, 12, 12, -1, -1, -1)]


# --------------------------------------------------------------------------- harmonic_strikes


def test_harmonic_strikes_threshold_is_two_bars_of_the_meter():
    song = _song((3, 4), 8)                       # bars of 3 beats, starts 0, 3, 6, ...
    assert AR.harmonic_strikes(song, Fr(0), Fr(6)) == [0]             # exactly two bars: no restrike
    assert AR.harmonic_strikes(song, Fr(0), Fr(7)) == [0, 6]          # a bit more: the bar after next
    assert AR.harmonic_strikes(song, Fr(2), Fr(8)) == [2]             # six beats from mid-bar: still no restrike
    assert AR.harmonic_strikes(song, Fr(0), Fr(20)) == [0, 6, 12, 18]    # every second bar, not every third


def test_harmonic_strikes_keeps_clear_of_the_last_half_beat():
    song = _song((3, 4), 8)
    assert AR.harmonic_strikes(song, Fr(0), Fr(13, 2)) == [0]         # the bar line is exactly half a beat before the end
    assert AR.harmonic_strikes(song, Fr(0), Fr(61, 10)) == [0]        # less than half a beat before the end
    assert AR.harmonic_strikes(song, Fr(0), Fr(15, 2)) == [0, 6]      # well over half a beat before the end


# --------------------------------------------------------------------------- comp_beats


def test_comp_beats_pickup_counts_from_its_end():
    song = _song((4, 4), 2, pickup=Fr(3))         # a pickup of three beats, then a full bar
    beats = AR.comp_beats(song)
    assert beats[:3] == [(0, 1, False), (1, 1, True), (2, 1, False)]      # beats 2, 3 (bass), 4 of the bar
    assert [(t, b) for t, _l, b in beats[3:]] == [(3, True), (4, False), (5, True), (6, False)]


def test_comp_beats_single_short_bar_is_not_a_pickup():
    song = _song((4, 4), 1, pickup=Fr(3))
    assert [(t, b) for t, _l, b in AR.comp_beats(song)] == [(0, True), (1, False), (2, True)]


def test_comp_beats_two_bar_song_with_pickup():
    song = _song((4, 4), 2, pickup=Fr(1))
    assert [(t, b) for t, _l, b in AR.comp_beats(song)] == [(0, False), (1, True), (2, False), (3, True), (4, False)]


# --------------------------------------------------------------------------- comp_events


def _kinds(ev):
    return [(t, k) for t, _e, k, *_ in ev]


def test_comp_events_inner_beats_window():
    # one region [1/2, 13/4): the beats 1 and 3 lie within half a beat of the start / a quarter beat of the end
    song = _song((4, 4), 1, length=Fr(13, 4), chords=[(Fr(1, 2), 0)])
    ev = AR.comp_events(song)
    assert _kinds(ev) == [(Fr(1, 2), 'bass'), (2, 'bass')]
    assert [e[1] for e in ev] == [2, Fr(13, 4)]


def test_comp_events_stabs_and_approach_note_to_the_next_bass():
    song = _song((4, 4), 2, chords=[(0, 0), (4, 7)])           # C, G: two bars
    ev = AR.comp_events(song)
    assert _kinds(ev[:4]) == [(0, 'bass'), (1, 'stab'), (2, 'bass'), (3, 'stab')]
    root, nxt = AR._walk_pitch(0), AR._walk_pitch(7)
    assert ev[0][3] == root + 12
    assert ev[2][3] == (nxt - 1 if nxt > root else nxt + 1) + 12       # the last bass beat leads to the G
    assert ev[4][3] == nxt + 12                                         # the G region starts on its root
    assert ev[1][3] is None
    assert ev[1][1] == 2
    assert ev[3][1] == 4         # a stab lasts one pulse at most
