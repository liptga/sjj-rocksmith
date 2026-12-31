"""Per-song exceptions of the pipeline (strategy pattern): every step has a default strategy, and a song whose printed
structure the default cannot read has its own strategy in a table here, keyed by song number.

* `verse_plan(song, markers, texts)`: how the jwpub paragraphs (the API markers) are cut into verses and which part of the
  score each verse is matched against. Default: `default_verse_plan` (a verse per printed "N. " number, else an equal split).
  Song 156 has its own: `plan_156`.
* `VOLTA_BRACKETS`: volta brackets that the MusicXML lacks (measure number -> the passes it is played in), added before the
  score is unfolded (`SongScore._build`). None at present.

A new exception goes into one of the tables with a comment that says what the sheet prints and why the default fails.
"""
import re
from dataclasses import dataclass
from typing import Optional

VERSE_NUMBER = re.compile(r'\s*\d+\.\s')


@dataclass(frozen=True)
class VersePlan:
    """One verse of the jwpub: its paragraphs `markers`, reported as verse `verse`, matched against the words of the score's
    verse `text_verse` within the virtual quarters [q_lo, q_hi) (q_hi None = to the end)."""
    verse: int
    markers: list
    text_verse: int
    q_lo: float = 0.0
    q_hi: Optional[float] = None


def equal_chunks(markers, texts, n_verses):
    """[[marker, ...], ...], one list per verse: normally an equal split of `markers` (every verse has the
    same number of printed lines), but some songs print one extra (or one fewer) jwpub paragraph in a
    single verse - a short half-line that the jw.org recording happens to mark as its own paragraph only
    there (songs 19, 65, 148: e.g. two short half-lines are two separate
    paragraphs in verse 2 of song 19 where every other verse has ONE paragraph in that spot) - so an equal
    split is wrong for them. Each verse's own text in this songbook always starts with its printed "N. "
    number; using those as chunk boundaries instead
    handles an uneven line count correctly. Falls back to the equal split whenever that does not cleanly
    find exactly one boundary per verse (e.g. a song whose verses are not numbered in the text at all),
    so it never regresses a song the equal split already handles. None when neither works."""
    starts = [i for i, (pid, _, _) in enumerate(markers) if VERSE_NUMBER.match(texts.get(pid, ''))]
    if len(starts) == n_verses and starts[0] == 0:
        bounds = starts + [len(markers)]
        return [markers[bounds[i]:bounds[i + 1]] for i in range(n_verses)]
    if len(markers) % n_verses:
        return None
    lpv = len(markers) // n_verses
    return [markers[(v - 1) * lpv: v * lpv] for v in range(1, n_verses + 1)]


def default_verse_plan(song, markers, texts):
    """[VersePlan, ...] of the verses of the sheet, or None when the markers do not divide into them."""
    if song.n_verses <= 0 or not markers:
        return None
    chunks = equal_chunks(markers, texts, song.n_verses)
    return None if chunks is None else [VersePlan(v, c, v) for v, c in enumerate(chunks, 1)]


PLAN_156_VERSE_3 = 30            # 0-based printed measure where verse 3 starts ("Vár rám egy szép, új világ")


def plan_156(song, markers, texts):
    """Song 156: the sheet prints the first two verses once each under a repeat sign with voltas (pass 1, pass 2) and the
    rest once, with text shared by both rows (the bridge, verse 3 from printed measure 31, its chorus and the closing line).
    The jwpub has three numbered verses (+ closing line) and textless markers for the instrumental parts. Verse 1 = the first
    pass, verse 2 (with the bridge) = the second pass and the tail up to verse 3, verse 3 and the closing line = the rest;
    every part is matched within its own window of the score. The windows are read from the unfolded measures (the start of
    pass 2, the virtual start of verse 3's measure), not written down as quarters: they moved when the voltas were read."""
    texted = [m for m in markers if texts.get(m[0])]
    starts = [i for i, (pid, _, _) in enumerate(texted) if VERSE_NUMBER.match(texts[pid])]
    if len(starts) != 3 or starts[0] != 0:
        return None
    pass_2 = next((float(m.start) for m in song.measures if m.pass_no == 2), None)
    verse_3 = next((float(m.start) for m in song.measures if m.orig == PLAN_156_VERSE_3), None)
    if pass_2 is None or verse_3 is None:
        return None
    bounds = starts + [len(texted)]
    chunks = [texted[bounds[i]:bounds[i + 1]] for i in range(3)]
    return [VersePlan(1, chunks[0], 1, 0.0, pass_2),
            VersePlan(2, chunks[1], 2, pass_2, verse_3),
            VersePlan(3, chunks[2], 2, verse_3, None)]


VERSE_PLANS = {156: plan_156}


def verse_plan(song, markers, texts):
    """The verse plan of the song: its own strategy when it has one, else the default."""
    return VERSE_PLANS.get(song.number, default_verse_plan)(song, markers, texts)


# Volta brackets that the MusicXML lacks (a measure number -> the passes it is played in). Empty since the lead-sheet extractor
# reads every bracket by its line and number (tools/leadsheet.py volta_marks; song 157 had its first ending added here).
VOLTA_BRACKETS = {}


# Song 156: the Hungarian verse 2 prints "hor-gony-volt." (a hyphen too many after "gony"), so the syllable marks join two words
# ("horgonyvolt."). Edition -> (verse, virtual quarter of the note) -> the syllabic mark it must have: "gony" ends its word, "volt." is
# a word of its own. Keyed by edition: the same notes carry the German "bei-spiel-haft.", which the fix would tear apart.
SYLLABIC_FIXES = {156: {'H': {(2, 101.5): 'end', (2, 102.0): 'single'}}}
