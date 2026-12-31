"""The one song-selection parser of every script: '136 1-20' -> [136, 1, 2, ..., 20].

Standard library only: beat_tightness.py runs in the Demucs venv, which lacks the other dependencies.
"""
import re

_RANGE = re.compile(r'(\d+)(?:-(\d+))?')


def parse(args):
    """['136', '1-20'] -> [136, 1, 2, ..., 20]: in the given order, repeats kept. Raises ValueError with a
    message for the user on anything that is not N or N-M with 1 <= N <= M."""
    out = []
    for a in args:
        m = _RANGE.fullmatch(a.strip())
        if not m:
            raise ValueError(f'"{a}" is not a song number or a range (examples: 24, 1-20)')
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) is not None else lo
        if lo < 1:
            raise ValueError(f'"{a}": song numbers start at 1')
        if hi < lo:
            raise ValueError(f'the range "{a}" runs backwards')
        out.extend(range(lo, hi + 1))
    return out
