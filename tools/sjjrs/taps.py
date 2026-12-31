"""Hand-tapped note onsets: reading the tap files and assigning the taps to the notes of the score.

The tap window of the GUI (`tools/tap_marker.py`) and the Android app write one line per tap,
"<index>  <mm:ss.mmm>  (<seconds> s)", in singing order, one tap per distinct note onset. `load_taps` turns such a
file into one time per onset of the jwpub paragraphs of `NNN_paragraph_notes.json` (tools/jwpub_paragraph_notes.py),
repairing the stray taps that `sjjrs.tap_fix` can repair. Used by tools/tap_check.py (the report) and by the pipeline (sjjrs.tapsync).
"""
import re
from collections import namedtuple
from pathlib import Path

import numpy as np

from .tap_fix import fix_taps, onset_lines, repair_count

REC_LANG = 'H'          # the recordings (and so the tap files) are the same in every language; the Hungarian ones are used
MARK_RE = re.compile(r'\(([-0-9.]+)\s*s\)')

# raw: the taps as tapped (after dropping one extra tap, if any); taps: the repaired taps; fixes: what
# tap_fix / repair_count changed or reported; ulines: the paragraph lines with their distinct onsets; mapped: True when
# the taps did not fit this edition's notes and were carried over from the REC_LANG score by score position
Taps = namedtuple('Taps', 'raw taps fixes ulines mapped', defaults=(False,))
MAPPED_WHY = (f"this edition's melody differs from the {REC_LANG} score the taps were made on: its notes got their times "
              'from that score by score position')


def marks_path(marks_root, lang, n):
    return Path(marks_root) / f'sjjm_{lang}_{n:03d}_marks.txt'


def recording_path(folder, lang, n):
    return Path(folder) / f'sjjm_{lang}_{n:03d}.mp3'


def fmt_t(s):
    if s is None:
        return None
    m = int(s // 60)
    sec = s - 60 * m
    return f'{m:02d}:{sec:06.3f}'


def build_lines(paragraph_notes):
    """{verse: [line, ...]} of a paragraph-notes dict, in singing order."""
    by_verse = {}
    for ln in paragraph_notes['lines']:
        by_verse.setdefault(ln['verse'], []).append(ln)
    return by_verse


def parse_marks(path):
    """One float (seconds) per line, read from the tap file format "<index>  <mm:ss.mmm>  (<seconds> s)" -
    only the parenthesised seconds value is used."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f'{path} missing - tap the song\'s note onsets first: start.cmd, click ✔ / ✘ in the Tap File column '
            f'of the song (or use the Android app); one tap per note while listening, slow the playback down '
            f'if needed, then Save')
    times = []
    for line in path.read_text(encoding='utf-8').splitlines():
        m = MARK_RE.search(line)
        if m:
            times.append(float(m.group(1)))
    return times


def marks_text(taps):
    """Same format as the tap window (tools/tap_marker.py) writes (and parse_marks reads)."""
    return ''.join(f'{i:3d}  {fmt_t(t)}  ({t:.3f} s)\n' for i, t in enumerate(taps, 1))


def load_taps(n, paragraph_notes, path, reference=None):
    """The repaired taps of song `n` from the tap file `path`, one per distinct onset of the paragraphs of
    `paragraph_notes`. Each line of `paragraph_notes['lines']` gets an 'onsets' key. Exactly one extra tap in a
    paragraph is repaired; any other tap count mismatch raises a ValueError that names the paragraphs.

    `reference`: for another edition than REC_LANG, a function returning the REC_LANG paragraph notes of the song. Its
    melody may differ from the one the taps were made on (German 156 sings "Treu-e ge-sehn" with an extra sixteenth);
    when the taps do not fit this edition but fit the reference, `mapped_taps` carries them over by score position."""
    try:
        return _load_taps(n, paragraph_notes, path)
    except ValueError:
        if reference is None:
            raise
        try:
            ref = _load_taps(n, reference(), path)
        except (OSError, ValueError, KeyError, TypeError):   # no reference to fall back on, or it does not fit either
            ref = None
        if ref is None:
            raise
    return mapped_taps(paragraph_notes, ref)


def mapped_taps(paragraph_notes, ref):
    """`ref` (the Taps of the REC_LANG paragraph notes) carried over onto `paragraph_notes`: every distinct onset takes the
    time of the reference onset at the same score position q (the editions share the unfolded score positions), linearly
    interpolated between the neighbouring reference onsets where the reference has no note there."""
    ref_q = np.array([nt['q'] for ul in ref.ulines for nt in ul['notes']], float)
    ulines = onset_lines(paragraph_notes['lines'])
    for ln, ul in zip(paragraph_notes['lines'], ulines):
        ln['onsets'] = ul['notes']
    q = np.array([nt['q'] for ul in ulines for nt in ul['notes']], float)
    taps = [float(t) for t in np.interp(q, ref_q, np.asarray(ref.taps, float))]
    raw = [float(t) for t in np.interp(q, ref_q, np.asarray(ref.raw, float))]
    return Taps(raw, taps, ref.fixes, ulines, True)


def _load_taps(n, paragraph_notes, path):
    raw = parse_marks(path)
    ulines = onset_lines(paragraph_notes['lines'])
    for ln, ul in zip(paragraph_notes['lines'], ulines):
        ln['onsets'] = ul['notes']
    removed = []
    if len(raw) != sum(len(ul['notes']) for ul in ulines):
        try:
            raw, removed = repair_count(raw, ulines)
        except ValueError as e:
            raise ValueError(f'{path}: {e} (song {n}; tap exactly one note onset per position, in singing '
                             f'order - re-tap the song, or fix/trim the marks file)') from e
    taps, fixes = fix_taps(raw, ulines)
    return Taps(raw, taps, removed + fixes, ulines)
