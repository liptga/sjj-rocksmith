"""Mutation-killing tests of arrange._octave_fills."""
from types import SimpleNamespace as NS

from sjjrs import arrange as AR

# events (start, end, midi): gaps and a short note make single windows fail one check each
EV = [(0, 1, 60), (1, 2, 61), (2, 3, 62), (4, 5, 63), (5, 6, 64), (6, 6.5, 65), (7, 8, 66), (8, 9, 67),
      (9, 10, 68), (10, 11, 69), (11, 12, 70), (12, 13, 71), (13, 14, 72)]
WINDOWS = [
    (0.5, 1),    # no event starts at a
    (2, 3),      # no event starts at b (the next one starts at 4)
    (6, 7),      # the event before b ends early (6.5)
    (9, 10),     # the chord region ends at 9.5, before b
    (10, 11),    # the melody moves inside the window
    (11, 12),    # valid
    (13, 14),    # b is the end of the last event: nothing starts at b
]


def _song(beat_seconds=None):
    def measure_at(t):
        assert t is not None
        return NS(ts=(4, 4), key=0)
    return NS(measure_at=measure_at, beat_seconds=beat_seconds)


def _tl():
    return [(0, 9.5, NS(bass=2, tones={2}), 'a'), (9.5, 20, NS(bass=7, tones={7}), 'b')]


def test_octave_fills_skips_every_bad_window_and_goes_on(monkeypatch):
    calls = []

    def fake(*args):
        calls.append(args)
        return None if args[-1] else ('fill', 0)

    monkeypatch.setattr(AR, 'line_end_windows', lambda song: WINDOWS)
    monkeypatch.setattr(AR, 'funk_fill', fake)
    song, tl, mel = _song(), _tl(), [(10.2, 10.5, 60)]
    out = AR._octave_fills(song, EV, tl, mel)
    root = AR._walk_pitch(7)
    # event 10 (start 11) holds the fill up to event 11; sixteenths first, then the eighths fallback
    assert out == {10: (11, ('fill', 0))}
    assert len(calls) == 2
    for call, flag in zip(calls, (True, False)):
        assert call[0] is song
        assert call[1] is tl[1][2]
        assert call[2] == root
        assert call[3] == 71
        assert call[4:7] == (11, 12, mel)
        assert call[7] is flag


def test_octave_fills_no_eighth_fallback_when_sixteenths_do_not_fit(monkeypatch):
    calls = []
    monkeypatch.setattr(AR, 'line_end_windows', lambda song: [(11, 12)])
    monkeypatch.setattr(AR, 'funk_fill', lambda *args: calls.append(args))     # always None
    # a sixteenth of 0.1 s is too short: the first call is already in eighths, the second would repeat it
    assert AR._octave_fills(_song(0.4), EV, _tl(), []) == {}
    assert [c[7] for c in calls] == [False]
