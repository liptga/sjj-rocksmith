"""The tap list of the tap window: adding, selecting, shifting, deleting and jumping between taps (no Tk, no audio).

A port of the editing rules of the Android tap screen (`MainActivity.mark`, `selectedMark`, `scopeRange`,
`shiftMarks`, `deleteMarks`, `jump`, `resume`, `restart`, `loadMarks`, `persist`), so the PC window and the phone edit
a tap file the same way. Every time is in seconds; `pos` is the playback position under the green "now" line.
Whether editing is allowed at all (only while playback is stopped) is the window's business, not this module's.
"""
import bisect
from pathlib import Path

from .taps import marks_text, parse_marks

DOUBLE_TAP_S = 0.02     # a tap this close to an existing one is a double tap and is ignored
SELECT_S = 0.5          # the tap nearest to the line within this distance is the selected one
RESUME_BACK_S = 2.0     # "Continue" starts this much before the last tap
MIN_GAP_S = 0.001       # a shifted tap never gets closer than this to its neighbour
SCOPES = ('this', 'this+next', 'all')


class NoTap(Exception):
    """The scope acts on the selected tap, but no tap lies within SELECT_S of the line."""


class Taps:
    """The ascending tap times of one song; `dirty` tells whether they differ from the tap file."""

    def __init__(self, times=(), duration=0.0):
        self.times = sorted(times)
        self.duration = duration
        self.dirty = False

    def add(self, t):
        """Inserts a tap in time order and returns its index, or None for a double tap."""
        at = bisect.bisect_left(self.times, t)
        if (at > 0 and t <= self.times[at - 1] + DOUBLE_TAP_S) or \
                (at < len(self.times) and t >= self.times[at] - DOUBLE_TAP_S):
            return None
        self.times.insert(at, t)
        self.dirty = True
        return at

    def selected(self, pos):
        """Index of the tap nearest to `pos` within SELECT_S, or -1."""
        best, best_d = -1, SELECT_S
        for i, t in enumerate(self.times):
            d = abs(t - pos)
            if d < best_d:
                best, best_d = i, d
        return best

    def scope_range(self, scope, pos):
        """(first, last) index the scope acts on; None for an empty list. Raises NoTap when the scope needs a
        selected tap and there is none."""
        if not self.times:
            return None
        if scope == 'all':
            return 0, len(self.times) - 1
        sel = self.selected(pos)
        if sel < 0:
            raise NoTap('Drag the view so that a tap lies on the green line.')
        return sel, sel if scope == 'this' else len(self.times) - 1

    def count(self, scope, pos):
        """How many taps the scope acts on (for the confirmation text)."""
        r = self.scope_range(scope, pos)
        return 0 if r is None else r[1] - r[0] + 1

    def shift(self, scope, pos, ms):
        """Moves the taps of the scope by `ms` milliseconds, never past the neighbouring taps or the ends of the song.
        Returns the new position: the selected tap's new time (it stays under the line), else `pos`."""
        r = self.scope_range(scope, pos)
        if r is None:
            return pos
        first, last = r
        sel = self.selected(pos)
        lo = self.times[first - 1] + MIN_GAP_S if first > 0 else 0.0
        hi = self.times[last + 1] - MIN_GAP_S if last < len(self.times) - 1 else self.duration
        dt = max(lo - self.times[first], min(hi - self.times[last], ms / 1000.0))
        for i in range(first, last + 1):
            self.times[i] += dt
        self.dirty = True
        return self.times[sel] if sel >= 0 else pos

    def delete(self, scope, pos):
        """Deletes the taps of the scope and returns the new position: unchanged for 'this', otherwise the last
        remaining tap before them (0 when none), ready to continue tapping from there."""
        r = self.scope_range(scope, pos)
        if r is None:
            return pos
        first, last = r
        del self.times[first:last + 1]
        self.dirty = True
        if scope == 'this':
            return pos
        return self.times[first - 1] if first > 0 else 0.0

    def jump(self, pos, direction):
        """The previous (direction < 0) or next tap's time; `pos` when there is none that way."""
        if direction > 0:
            return next((t for t in self.times if t > pos + MIN_GAP_S), pos)
        return next((t for t in reversed(self.times) if t < pos - MIN_GAP_S), pos)

    def resume_pos(self):
        """Where "Continue" starts: RESUME_BACK_S before the last tap (0 when there is none)."""
        return max(0.0, self.times[-1] - RESUME_BACK_S) if self.times else 0.0

    def clear(self):
        """"Start over": no taps left; the tap file changes only when the list is saved."""
        self.times = []
        self.dirty = True

    def load(self, path):
        """Reads the tap file (a missing file is an empty list); the list is not dirty afterwards."""
        self.times = sorted(parse_marks(path)) if Path(path).exists() else []
        self.dirty = False

    def save(self, path):
        """Writes the tap file, or deletes it when no tap is left."""
        path = Path(path)
        if self.times:
            path.write_text(marks_text(self.times), encoding='utf-8')
        else:
            path.unlink(missing_ok=True)
        self.dirty = False

