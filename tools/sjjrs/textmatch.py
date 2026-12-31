"""Word-level matching of printed text (the jwpub paragraphs) to the words of the score.

A paragraph of the JW Library publication holds the exact printed text of one sung line; the score knows the
quarter position of every sung word (reassembled from the per-note syllables). `normalize_words` makes the two
texts comparable, `match_segments_to_words` finds the score words a text corresponds to, and
`match_paragraph_with_borrow` repairs the case of a refrain engraved only once. Used by
tools/jwpub_paragraph_notes.py and the integration test of the text match.
"""
import difflib
import re
import unicodedata

from .arrange import rs_text


PUNCT_ONLY = re.compile(r'^[-–"\'.,;:!?„”()]+$')
ZERO_WIDTH = '​‌‍﻿'          # zero-width space / ZWNJ / ZWJ / BOM-as-ZWNBSP


def normalize_words(text):
    """[word, ...] of a printed line or paragraph, normalized for an exact jwpub-text-vs-score-text
    comparison: strips a leading printed verse number, applies the Rocksmith display substitutions
    (arrange.rs_text, so the font's o"/u" -> o"/u" substitution does not count as a difference), and -
    crucially - de-hyphenates every word with the SAME digraph-aware join_syllables the extractor itself
    uses, not blind '-' deletion (which produces false mismatches from legitimate single-note hyphenated
    words like "hagy-lak")."""
    # fold every unicode space (not just '\xa0') to a plain one BEFORE rs_text, which maps any
    # character above U+00FF - including a narrow no-break space (U+202F) used to space out a
    # typeset ellipsis ("égbe. . .") - to '?'; done after, the dots would still split on
    # whitespace correctly but each '?' would already have corrupted the surrounding token. A zero-width
    # space/joiner (U+200B etc.) is not str.isspace() but still needs the same fold - the jwpub source
    # sometimes glues one directly against the next character with no visible gap at all (e.g. English
    # "hand" + U+200B + an em dash + "good", no real space anywhere around the dash).
    text = ''.join(' ' if ch.isspace() or ch in ZERO_WIDTH else ch for ch in text)
    text = text.lstrip('0123456789.) ').strip()
    # an en dash / em dash is always sentence-level punctuation (a reported-speech or parenthetical aside
    # marker, in both Hungarian and English), never a word-joining hyphen like a plain ASCII '-' - split it
    # into a real word boundary BEFORE rs_text, which would otherwise collapse it to the very same '-' a
    # genuine hyphenated compound uses, making the two indistinguishable and wrongly re-joining the words
    # on either side via join_syllables below (confirmed: "hand" + U+200B + an em dash + "good" normalizes
    # to "hand?good" without this fix; see "Dead end avoided").
    text = re.sub(r'[–—]', ' ', text)
    text = rs_text(text)
    out = []
    for w in text.split():
        if PUNCT_ONLY.match(w):
            continue
        parts = re.split(r'[-–]', w)
        merged = parts[0]
        for p in parts[1:]:
            if p:
                merged = join_syllables(merged, p)
        # trailing/leading sentence punctuation (a spaced-out ellipsis vs "...", "!" vs the sheet
        # music's own ".") is typesetting, not a textual difference worth failing the match over.
        merged = merged.strip('-–"\'.,;:!?„”()')
        if merged:
            out.append(merged.lower())
    return out


def fold(w):
    """Lowercase, accent-stripped, alphanumeric-only form of a word - robust to the small spelling slips
    the PDF extraction and the jwpub text can each make (e.g. 6s 1 vs 61, accent misreads)."""
    w = unicodedata.normalize('NFKD', w.lower())
    return ''.join(c for c in w if not unicodedata.combining(c) and c.isalnum())


DIGRAPHS = ('dzs', 'cs', 'gy', 'ly', 'ny', 'sz', 'ty', 'zs')     # longest first: 'dzs' must win over 'zs'


def join_syllables(a, b):
    """Join two hyphen-split syllables of one Hungarian word. A geminated (doubled) digraph consonant is
    conventionally hyphenated by repeating the WHOLE digraph on both sides of the break - a digraph may
    never itself be split across a hyphen - so e.g. "messze" is printed as "mesz-sze", not "mess-ze".
    Plain concatenation of such syllables therefore duplicates the digraph ("mesz" + "sze" -> "meszsze",
    one letter too many); detected by a syllable boundary where both sides touch on the same digraph, and
    fixed by dropping it from the end of `a` down to its first letter ("mesz"[:-1] + "sze" -> "messze")."""
    al, bl = a.lower(), b.lower()
    for d in DIGRAPHS:
        if al.endswith(d) and bl.startswith(d):
            return a[:-(len(d) - 1)] + b
    return a + b


def verse_words(song, verse):
    """[(q_start, q_end, word)] of one verse, on the virtual (score) timeline: whole words, reassembled
    straight from the score's own per-note syllabic markup (begin/middle/end/single), NOT from
    arrange.vocals_for_verse's Rocksmith-display text: that forces the last syllable physically printed on
    each engraved line to look like a word-end ('+', for the in-game lyric display, which deliberately
    breaks where the songbook does) even when the word - and so the matched text - actually continues
    across that line break (e.g. "mesz-" / "sze" -> "messze"). The display convention is correct for its
    own job; it is simply the wrong signal for the word boundary this function is after."""
    lv = song.line_verses()
    out, cur = [], None
    for ev in sorted(song.rh_events, key=lambda e: e.start):
        syl = song.verse_text(ev, verse, lv)
        if not syl:
            continue
        text, kind = syl
        text = rs_text(text.strip()).rstrip('-')
        if not text:
            continue
        if cur is None:
            cur = [float(ev.start), float(ev.end), text]
        else:
            cur[1] = float(ev.end)
            cur[2] = join_syllables(cur[2], text)
        if kind not in ('begin', 'middle'):
            out.append(tuple(cur))
            cur = None
    if cur:
        out.append(tuple(cur))
    return out


def match_segments_to_words(words, segments, repair=True):
    """For each of `segments` (dicts with a 'text' key, in time order), the score word-index
    range [i0, i1] (inclusive) it best matches in `words`, or None if no word of it could be matched at
    all (e.g. a blank or title-card segment). One global fuzzy alignment of the whole verse's word sequence
    against the concatenation of every segment's words, not an independent per-segment search: robust
    to an occasional misread word, not to a systematically wrong segment grouping .

    A `words` entry can itself hold more than one space-separated printed word: a word with no note of its
    own (an elided connector like "s" = "és") is printed under its nearest neighbour's note and stored as
    one combined string, e.g. "s mi" (see sjj_extract.py's attach_text, the pre/post placement block). Each
    entry is therefore split on whitespace into its own alignment tokens before matching - otherwise "s mi"
    folds to the single token "smi", which cannot match the SEGMENT text's own separate "s" and "mi" tokens
    at all, silently dropping the connector from every match it should be part of (confirmed on song 4
    pid 7: a line opening with "s mi" matched only from its third word on) - while still resolving back to the ORIGINAL
    `words` index, since that is the granularity every caller indexes by.

    A sub-token that is pure punctuation folds to '' (fold keeps only alnum characters) - these are dropped
    entirely rather than fed to SequenceMatcher as empty-string elements. Confirmed root cause of song 107
    pid 22/23's boundary overlap: verse 3's words[16] is ', népem' - a bundled entry whose leading ',' is
    the tail punctuation of pid 22's quote ("...Isten -,") but whose 'népem' is pid 23's own first word.
    Keeping the '' sub-token meant S held an ''/'nepem' pair at owner
    index 16 immediately next to a matching '' in O (the fold of pid 22's own trailing "-,"), right at the
    exact boundary between the two segments' own O ranges - SequenceMatcher spliced the two separately
    matching runs (pid 22's tail, pid 23's head) into ONE block through that '' <-> '' equality, so both
    segments' overlap check against that one block pulled in owner 16, extending pid 22's range forward
    into pid 23's and pid 23's range backward into pid 22's. An empty token carries no textual information
    to align on; dropping it removes the spurious splice without weakening any real match."""
    S, owner = [], []
    for wi, (_, _, w) in enumerate(words):
        for sub in w.split():
            f = fold(sub)
            if f:
                S.append(f)
                owner.append(wi)
    O, bounds = [], []
    for seg in segments:
        lo = len(O)
        O.extend(f for w in seg.get('text', '').split() if (f := fold(w)))
        bounds.append((lo, len(O)))
    S, first, last = merge_split_words(S, owner, set(O))
    out = list(_blocks_to_ranges(S, first, last, O, bounds))
    return repair_order(words, segments, out) if repair else out


def merge_split_words(tokens, owner, printed_set):
    """(tokens, first owner, last owner): two neighbouring score words (of different `words` entries) that together spell a word
    of the printed text ("újjá" + "teszem" for the printed "újjáteszem", an engraver's word space) become one token, so that
    the printed word can match; the match then reaches from the first word's index to the second's."""
    out, first, last = [], [], []
    i = 0
    while i < len(tokens):
        if (i + 1 < len(tokens) and owner[i + 1] != owner[i] and tokens[i] + tokens[i + 1] in printed_set
                and (tokens[i] not in printed_set or tokens[i + 1] not in printed_set)):
            out.append(tokens[i] + tokens[i + 1])
            first.append(owner[i])
            last.append(owner[i + 1])
            i += 2
        else:
            out.append(tokens[i])
            first.append(owner[i])
            last.append(owner[i])
            i += 1
    return out, first, last


def _blocks_to_ranges(s_words, first, last, o_words, bounds):
    blocks = difflib.SequenceMatcher(None, s_words, o_words, autojunk=False).get_matching_blocks()
    for lo, hi in bounds:
        idx = []
        for blk in blocks:                  # (the one size-0 block, the sentinel at the end, overlaps nothing)
            ov_lo, ov_hi = max(blk.b, lo), min(blk.b + blk.size, hi)
            if ov_lo < ov_hi:
                idx.append(first[blk.a + (ov_lo - blk.b)])
                idx.append(last[blk.a + (ov_hi - blk.b) - 1])
        yield (min(idx), max(idx)) if idx else None


def in_order(ranges):
    """Indexes of the largest set of ranges whose starts increase (a longest increasing subsequence): the segments the
    whole-verse alignment placed consistently."""
    best, prev = {}, {}
    for i, r in enumerate(ranges):
        if r is None:
            continue
        cand = [(best[j], j) for j in best if ranges[j][0] < r[0]]
        n, j = max(cand, default=(0, -1))
        best[i] = n + 1
        prev[i] = j
    ok = [i for i, r in enumerate(ranges) if r is not None]
    if not ok:
        return set()
    i = max(ok, key=lambda k: best[k])
    chain = set()
    while i != -1:
        chain.add(i)
        i = prev[i]
    return chain


def repair_order(words, segments, ranges):
    """The whole-verse alignment takes the FIRST of two identical stretches of text for both of two paragraphs, or the
    wrong one of a refrain that is sung several times (song 164: the refrain's last line placed at its first occurrence),
    or finds nothing for a paragraph that repeats the text of the one before it (song 157: the second ending). Every
    segment that is missing or out of order is matched again alone (together with an immediately preceding segment of the
    same text) inside the words between its consistent neighbours."""
    ok = in_order(ranges)
    out = list(ranges)
    texts = [[fold(w) for w in seg.get('text', '').split() if fold(w)] for seg in segments]
    i = 0
    while i < len(out):
        if i in ok:
            i += 1
            continue
        i = _redo_span(words, segments, out, ok, texts, i)
    return out


def _redo_span(words, segments, out, ok, texts, i):
    """Matches again the run of out-of-order segments starting at `i` (see repair_order), writes the new ranges into
    `out` and returns the index after the run."""
    j = i
    while j + 1 < len(out) and (j + 1) not in ok:
        j += 1
    a = i
    while (a - 1) in ok and texts[a - 1] == texts[i] and texts[i]:
        a -= 1                                            # the previous paragraph has the same words: redo both
    before = [out[k] for k in range(a) if k in ok]
    after = [out[k] for k in range(j + 1, len(out)) if k in ok]
    lo = before[-1][1] + 1 if before else 0
    hi = after[0][0] if after else len(words)
    if hi > lo:
        sub = match_segments_to_words(words[lo:hi], segments[a:j + 1], repair=False)
        for k, m in enumerate(sub, a):
            out[k] = (m[0] + lo, m[1] + lo) if m else None
    return j + 1


def match_paragraph_with_borrow(song, verse, words, text, q_lo, q_hi, orig=None):
    """(q0, q1, score_text, borrowed) for one jwpub paragraph's `text` against `verse`'s own `words`
    (verse_words(song, verse)), or None if no match at all (even augmented). `borrowed` is
    True when the match only succeeded after splicing in a sibling verse's own words from the (q_lo, q_hi)
    window - the stretch of the virtual timeline strictly between this verse's own neighbouring matched
    paragraphs, supplied by the caller (it knows the paragraph order; this function does not).

    `orig`, when given, is the caller's own already-computed (q0, q1, score_text) for this paragraph from
    its ORIGINAL batch match (match_segments_to_words over the whole verse's chunk of paragraphs together,
    which - unlike the single-paragraph match this function falls back to below - is constrained by every
    other paragraph's position too, and so is a much safer worst-case answer than re-matching this one
    paragraph alone from scratch): it is returned as-is (borrowed=False) whenever the borrow attempt does
    not recover `text` in full, instead of this function's own single-segment match, which - freed from
    its neighbours' constraints - can lock onto a plausible-looking but wrong stretch far away (confirmed
    on song 34 pid 23, which the single-segment match alone pulled text for from TWO paragraphs earlier).

    Why: a refrain shared verbatim by every verse is sometimes engraved only ONCE in the songbook (one
    lyric row, not song.n_verses stacked rows) - sjj_extract.py's attach_text numbers lyric rows by
    top-to-bottom position *within one engraved system*, with no memory of which verse a lone row belongs
    to, so such a row ends up attached to whichever verse number falls out of that local count (the
    song 34 case): the words are then missing entirely, not just
    misattributed, from every OTHER verse's own per-note lyrics, since nothing was printed on their own
    rows there at all.

    This is fixed here, narrowly, rather than by having verse_words borrow sibling words for every gap
    unconditionally: that was tried first and reverted (song 136) - a verse that simply has a DIFFERENT, shorter word at a position (a legitimate per-verse rhythm
    difference, not a dropped shared row) looks, at the single-note level, exactly like a dropped shared
    row; there is no score-only signal to tell the two apart. The jwpub paragraph's own known-correct text
    is the one ground truth that can: a borrow is only ever kept when it makes the match recover `text` in
    full (normalize_words equality), so a borrow that does not actually fix the specific problem it was
    tried for is simply discarded, and an already-correct match is never touched (the borrow is only
    attempted when the plain match fails to recover `text` in full)."""
    def try_match(ws):
        m = match_segments_to_words(ws, [{'text': text}])[0]
        if m is None:
            return None
        i0, i1 = m
        return float(ws[i0][0]), float(ws[i1][1]), ' '.join(w for _, _, w in ws[i0:i1 + 1])

    target = normalize_words(text)
    if orig and normalize_words(orig[2]) == target:
        return tuple(orig) + (False,)
    # two sibling verses can both reach the very same shared words at the very same notes (one directly,
    # one via song.verse_text's own same-printed-line fallback - e.g. song 7's
    # refrain, stored once under verse 1 and reached by verses 2 and 3 through that existing fallback
    # already, with nothing left to borrow there): kept as one candidate, not two, so a borrow does not
    # duplicate a word the plain match already has correctly.
    candidates = [w for v in range(1, song.n_verses + 1) if v != verse
                  for w in verse_words(song, v) if q_lo <= w[0] < q_hi]
    if candidates:
        # the SAME exact (q0, q1, text) can turn up twice - once from `words` itself (or from a second
        # sibling) and once more from a sibling reaching it through song.verse_text's own same-printed-
        # line fallback (e.g. song 7's refrain, stored once under verse 1 and
        # already reached by verses 2 and 3 through that fallback) - deduplicated before anything else, or
        # the duplicate survives into the joined score_text (the same refrain word twice).
        merged = [*{*words, *candidates}]
        # a borrowed word can also straddle the join between an own word this verse already has (e.g. song
        # 34 verse 1's own "len," note, the tail of a hyphenated word borrowed whole as "feddhetetlen,")
        # and the gap it is borrowed to fill - keeping both would duplicate that tail in the joined
        # score_text (".. feddhetetlen, len, ..."), so whichever span is fully contained in the other
        # (not just exactly equal) is dropped too - but ONLY when the contained span's own text is really
        # a fragment of the containing one's (a trailing substring once folded: "len" of "feddhetetlen"),
        # not just any two words that happen to overlap in TIME. Plain time-containment alone is too broad:
        # an elided connector with no note of its own (e.g. "s" = "és") is legitimately placed with a time
        # range nested inside its neighbour's sustained note ("él," spanning the same stretch as "s" - see
        # song 148 pid 11/38, where dropping "s" this way silently lost it from every borrowed match on
        # this song) even though the two are unrelated words, not one word split in two.
        def is_fragment(small, big):
            fs, fb = fold(small[2]), fold(big[2])
            return fs and fs != fb and fb.endswith(fs)
        kept = [w for w in merged if not any(
            a <= w[0] and w[1] <= b and (a, b) != (w[0], w[1]) and is_fragment(w, (a, b, t))
            for a, b, t in merged)]
        # first the words of the window between the neighbours only (plus an own word that touches it): matched over the whole
        # verse, a refrain that comes several times is found at its FIRST occurrence (song 154 verse 2,
        # song 164); the whole verse is the second try (own words before the window belong to
        # the paragraph, e.g. the start of a line whose refrain tail is borrowed), but a match that does not reach into the
        # window is another occurrence of the text and is dropped (the plain match of `orig` stays)
        # `merged` comes out of a set: words that start together (an own fragment "cso" and the borrowed whole word
        # "csoda.", song 141) must not be left in its order, which changes with the hash seed of the run. The longer
        # one first: the match then ends on the whole word and the fragment after it stays outside.
        everything = sorted(kept, key=lambda w: (w[0], -w[1], w[2]))
        for aug in ([w for w in everything if w[1] >= q_lo and w[0] < q_hi], everything):
            got = try_match(aug)
            if got and normalize_words(got[2]) == target and got[1] > q_lo and got[0] < q_hi:     # not far away from the window
                return got + (True,)
    return (tuple(orig) + (False,)) if orig else None
