"""The performance plan: which parts of the score are played in which order, and the beat grid that maps score
positions to times in the recording. Built from the tapped note times by sjjrs.tapsync."""
from dataclasses import dataclass, field
from fractions import Fraction as Fr

import numpy as np


@dataclass
class Segment:
    kind: str                              # intro | verse | interlude | outro
    a: Fr                                  # virtual (score) start
    b: Fr                                  # virtual end
    verse: int = 0
    pos: float = 0.0                       # performance position of the start (quarters)
    muted: bool = False                    # keep the bars and beat lines, but chart no notes in it

    @property
    def length(self):
        return float(self.b - self.a)


@dataclass
class Plan:
    segments: list
    pos: np.ndarray                        # performance positions of the beat grid (quarters)
    times: np.ndarray                      # their times in the recording (seconds)
    duration: float                        # length of the recording
    report: dict = field(default_factory=dict)

    def time_at(self, p):
        """Time (s) of a performance position; extrapolated with the first / last beat interval."""
        p = np.asarray(p, dtype=float)
        t = np.interp(p, self.pos, self.times)
        lo, hi = p < self.pos[0], p > self.pos[-1]
        if np.any(lo):
            sl = (self.times[1] - self.times[0]) / (self.pos[1] - self.pos[0])
            t = np.where(lo, self.times[0] + (p - self.pos[0]) * sl, t)
        if np.any(hi):
            sh = (self.times[-1] - self.times[-2]) / (self.pos[-1] - self.pos[-2])
            if sh < 1e-3:                    # a degenerate (flat or inverted) tail of the beat grid would
                sh = 1e-3                     # otherwise freeze time_at() for any p beyond it - an infinite
            t = np.where(hi, self.times[-1] + (p - self.pos[-1]) * sh, t)    # loop for rsxml.Timeline's while
        return t

    def perf_pos(self, k, q):
        s = self.segments[k]
        return s.pos + (float(q) - float(s.a))


def grid_positions(segs):
    """Beat grid in performance coordinates: every quarter of each segment from its start, plus its end."""
    pts = []
    for s in segs:
        n = int(np.floor(s.length + 1e-9))
        pts += [s.pos + j for j in range(n + 1)]
        pts.append(s.pos + s.length)
    pts = sorted({round(p, 6) for p in pts})
    return np.array(pts)
