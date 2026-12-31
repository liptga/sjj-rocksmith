"""The song sections (verse, chorus, bridge, pre-chorus, outro and their modulated forms) on the virtual timeline.

Two sources: the section words the score prints above a bar (`SongScore.section_words`: Refrén / Chorus / Refrain,
Átvezetés / Bridge / Zwischenteil, ..., read by `score._read_directions` on every pass) and, as the fallback for a
score without them, the label paragraphs of the song text ('(REFRÉN)', '(CHORUS)', ...: not sung, so they have no
marker and sit between the paragraph ids of the matched lines). Where both exist they must agree; a disagreement is
reported (the song report's `why`).

`song_sections` gives the section list: [(virtual position, name)], a step function that starts at 0; `in_segment`
cuts it to one plan segment for rsxml. A new section also starts at every jump back of a repeat (a new pass); a verse,
chorus or bridge whose key signature at its start differs from that of the first one of its name is its `mod` form.
Every name is one DLC Builder accepts (`DLC_NAMES`; any other name fails the build).
"""
import bisect
import re
from fractions import Fraction as Fr

# Rocksmith2014.NET AttributesCreation.getSectionUIName: the only section names DLC Builder accepts
DLC_NAMES = frozenset((
    'intro', 'verse', 'chorus', 'prechorus', 'postchorus', 'bridge', 'prebrdg', 'postbrdg', 'interlude', 'transition',
    'outro', 'breakdown', 'buildup', 'hook', 'head', 'melody', 'riff', 'solo', 'ambient', 'vamp', 'variation', 'fadein',
    'fadeout', 'silence', 'tapping', 'preverse', 'postvs', 'modverse', 'modchorus', 'modbridge', 'noguitar'))

# the section words of the three editions (casefolded, numbers, dots and parentheses removed)
WORDS = {
    'refrén': 'chorus', 'chorus': 'chorus', 'refrain': 'chorus',
    'átvezetés': 'bridge', 'bridge': 'bridge', 'zwischenteil': 'bridge',
    'előrefrén': 'prechorus', 'pre-chorus': 'prechorus', 'prechorus': 'prechorus',
    'befejezés': 'outro', 'ending': 'outro', 'schluss': 'outro', 'schlussteil': 'outro',
}
VERSE_WORDS = frozenset(('versszak', 'verse', 'verses', 'strophe'))     # '1. versszak', 'Verses 1 2', '1. und2. Strophe'
MOD = {'verse': 'modverse', 'chorus': 'modchorus', 'bridge': 'modbridge'}
COMPARED = frozenset(('chorus', 'bridge', 'prechorus'))               # the names both sources can carry
_LABEL = re.compile(r'\(([^()]*)\)')


def section_name(word):
    """The section name of a word printed in the score ('Refrén', '2. versszak', ...), None for any other word."""
    tokens = re.sub(r'[\d.()]', ' ', word).casefold().split()
    if not tokens:
        return None
    if any(t in VERSE_WORDS for t in tokens):
        return 'verse'
    return WORDS.get(' '.join(tokens))


def text_label(text):
    """The section name of a label paragraph of the song text ('(REFRÉN)', '(1. CHORUS)'), None for any other one
    (a sung line, a Bible reference)."""
    m = _LABEL.fullmatch(text.strip())
    name = section_name(m.group(1)) if m else None
    return name if name != 'verse' else None


def text_marks(lines, texts):
    """[(virtual position, name)] from the song text: a label paragraph starts its section at the first matched line
    after it (an unmatched line passes the label on), and the first line of a new verse starts a verse. A line whose
    paragraph is not in the text (a marker past its end) is skipped. lines: the paragraph-notes lines
    (jwpub_paragraph_notes); texts: {paragraph id: text} (webtext.load)."""
    out, prev_pid, prev_verse, pending = [], -1, None, None
    pids = sorted(texts)
    for ln in lines:
        pid = ln['mepsParagraphId']
        if pid not in texts:
            continue
        labels = [text_label(texts[p]) for p in pids if prev_pid < p < pid]
        pending = next((x for x in reversed(labels) if x), pending)
        prev_pid = pid
        if ln.get('q0') is None:
            continue
        q0 = Fr(ln['q0']).limit_denominator(96)          # the score's positions are such fractions (score.frac)
        if prev_verse is not None and ln['verse'] != prev_verse:
            out.append((q0, 'verse'))                    # a label left over from the verse before is dropped
        elif pending:
            out.append((q0, pending))
        pending, prev_verse = None, ln['verse']
    return out


def _bar_index(song, q):
    """Index of the first virtual measure that starts at or after q (where rsxml puts a section that starts at q)."""
    return bisect.bisect_left([vm.start for vm in song.measures], q)


def _measure_at(song, q):
    """The virtual measure that holds position q (the last one for a position at or after the end)."""
    starts = [vm.start for vm in song.measures]
    return song.measures[max(0, bisect.bisect_right(starts, q) - 1)]


def _steps(song, marks, label_at):
    """The section list from the marks [(q, name)] (each starts a section) and the candidates of the measures: the
    first one, every jump back (a new pass; it starts a section too) and every jump forward, where label_at(vm)
    names the section in effect; a forward jump is dropped when it does not change the name. A section whose key at
    its start differs from that of the first section of its name is the modulated form (a key change inside a section,
    song 155's verses, is not a modulation)."""
    cands, prev = [], None
    for vm in song.measures:
        back = prev is not None and vm.orig <= prev.orig
        if prev is None or back or vm.orig != prev.orig + 1:
            cands.append((vm.start, label_at(vm), prev is None or back))
        prev = vm
    cands += [(q, name, True) for q, name in marks]
    cands.sort(key=lambda c: c[0])                       # stable: a mark at a measure start overrides its candidate
    first_key, out = {}, []
    for q, name, forced in cands:
        key = _measure_at(song, q).key
        if first_key.setdefault(name, key) != key:
            name = MOD.get(name, name)
        if out and _bar_index(song, out[-1][0]) == _bar_index(song, q):
            out[-1] = (out[-1][0], name)                 # both start at the same bar line (rsxml): the later wins
        elif forced or not out or out[-1][1] != name:
            out.append((q, name))
    return out


def score_sections(song):
    """The section list from the score's section words; a jump back or forward takes the name of the last word
    before the measure jumped to in the printed score (none: verse)."""
    words = song.section_words
    printed = sorted({(orig, off, name) for _, orig, off, name in words})

    def label_at(vm):
        before = [name for orig, off, name in printed if (orig, off) <= (vm.orig, 0)]
        return before[-1] if before else 'verse'
    return _steps(song, [(q, name) for q, _, _, name in words], label_at)


def text_sections(song, marks):
    """The section list from the text marks (text_marks): a jump takes the name of the last mark before it (a new
    verse has its own mark at its first line, song 155's repeated chorus the chorus label just before the jump)."""
    def label_at(vm):
        before = [name for q, name in marks if q <= vm.start]
        return before[-1] if before else 'verse'
    return _steps(song, marks, label_at)


def mismatch(song, score, text):
    """A report line when the score's words and the text labels name a chorus, bridge or pre-chorus at different
    bars (a name is compared only when both sources have it), else None. score: [(q, name)]; text: text_marks."""
    def bars(marks):
        return {(name, _bar_index(song, q)) for q, name in marks if name in COMPARED}
    a, b = bars(score), bars(text)
    both = {name for name, _ in a} & {name for name, _ in b}
    a, b = {x for x in a if x[0] in both}, {x for x in b if x[0] in both}
    if a == b:
        return None

    def where(i):
        return f'bar {song.measures[i].orig + 1}' if i < len(song.measures) else 'the end'

    parts = [f'only the {who} marks ' + ', '.join(dict.fromkeys(      # passes of one printed bar are named once
        f'{name} at {where(i)}' for name, i in sorted(items, key=lambda x: x[1])))
        for who, items in (('score', a - b), ('song text', b - a)) if items]
    return 'sections of the score and the song text differ: ' + '; '.join(parts)


def song_sections(song, lines=(), texts=None):
    """(section list, source, why) of a song: the score's words when it prints a section other than a verse, else the
    text labels when there are any, else the score (verses, passes and key changes only). source: 'score' / 'text';
    why: [the mismatch line] or []."""
    score = [(q, name) for q, _, _, name in song.section_words]
    text = text_marks(lines, texts or {})
    diff = mismatch(song, score, text)
    why = [diff] if diff else []
    if text and not any(name != 'verse' for _, name in score):
        return text_sections(song, text), 'text', why
    return score_sections(song), 'score', why


def in_segment(steps, a, b):
    """[(q, name)] of the sections of a segment from a to b: the one in effect at a (verse before the first), then
    every one that starts inside."""
    at_a = [name for q, name in steps if q <= a]
    return [(a, at_a[-1] if at_a else 'verse')] + [(q, name) for q, name in steps if a < q < b]
