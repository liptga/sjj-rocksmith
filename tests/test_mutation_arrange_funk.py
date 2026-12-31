"""Mutation-killing tests of arrange.line_end_windows and arrange.funk_fill."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR


def _windows_song(measures, lines):
    return NS(measures=[NS(start=Fr(a), end=Fr(b), ts=ts) for a, b, ts in measures], lines=lines)


def test_line_end_windows_skips_lines_outside_and_at_the_start():
    bars = [(0, 4, (4, 4)), (4, 8, (4, 4))]
    # a line end past the song is skipped (no StopIteration) and does not stop the later lines
    assert AR.line_end_windows(_windows_song(bars, [(0, 100), (0, 4)])) == [(3, 4)]
    # a line end at 0 belongs to no bar (a bar owns (start, end])
    assert AR.line_end_windows(_windows_song(bars, [(0, 0), (0, 8)])) == [(7, 8)]


def test_line_end_windows_once_per_bar_and_only_where_the_pulse_fits():
    bars = [(0, 4, (4, 4)), (4, 8, (4, 4))]
    assert AR.line_end_windows(_windows_song(bars, [(0, 3), (0, 4), (4, 8)])) == [(3, 4), (7, 8)]
    # a bar of exactly one pulse still has its window, a shorter one (a pickup) has none
    assert AR.line_end_windows(_windows_song(bars + [(8, 9, (4, 4))], [(0, 9)])) == [(8, 9)]
    assert AR.line_end_windows(_windows_song(bars + [(8, Fr(17, 2), (4, 4))], [(0, Fr(17, 2))])) == []
    assert AR.line_end_windows(_windows_song(bars + [(8, Fr(17, 2), (4, 4))], [(0, 4), (0, Fr(17, 2))])) == [(3, 4)]


def _fill(root, nxt, tones, a, b, sixteenths, mel=()):
    song = NS(measure_at=lambda t: NS(key=0))      # the key of C
    r = AR.funk_fill(song, NS(tones=tones), root, nxt, a, b, list(mel), sixteenths)
    return None if r is None else ([m for _s, _e, m in r[0]], r[1])


def test_funk_fill_passing_tones_exact_sequences():
    # F passes between the octave and the chord tones; the melody's note sounding at the slot (not before it) blocks it
    mel = [(Fr(13, 4), Fr(7, 2), 60)]
    assert _fill(36, 28, {0, 10, 4, 7}, 3, 6, True, mel) == ([48, 46, 43, 41, 40, 38, 36, 35, 34, 33, 31, 29], 4)
    assert _fill(30, 28, {2, 11, 7}, 3, 5, True) == ([42, 40, 38, 36, 35, 33, 31, 29], 3)
    assert _fill(38, 24, {9, 2, 5}, 3, 6, True) == ([50, 48, 45, 43, 41, 40, 38, 36, 33, 31, 29, 25], 5)
    # the step below the previous note (-1 first, then -2) must lie one or two semitones above the next chord tone
    assert _fill(30, 28, {0, 9, 5}, 3, 5, True) is None


def test_funk_fill_passing_only_on_weak_sixteenths_not_in_the_last_slots():
    assert _fill(30, 28, {2, 11, 7}, 3, 5, False) == ([42, 38, 35, 29], 0)          # eighths: chord tones only
    assert _fill(28, 28, {0, 4, 7}, 3, Fr(15, 4), True) == ([40, 36, 29], 0)        # three slots: no passing tone
