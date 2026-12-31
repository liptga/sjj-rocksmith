"""Lyrics, chord symbols and other texts: lyric rows, refrain pickups, the stacked-verse consensus, syllable
placement on the note columns, chord-symbol and other texts (`attach_text`) and `onset_at_x`."""
import re
from collections import defaultdict
from fractions import Fraction as Fr

from sjjpdf.curves import ev_center
from sjjpdf.page import in_sys


def _lyric_words(s):
    st0, st1 = s.st
    return [w for w in s.page.lyrics if in_sys(s, w.y) and st0.bottom < w.y < st1.top]


def _number_lyric_rows(words):
    """Group a system's lyric words into printed rows by y, then number each row top-to-bottom
    (1, 2, ...), except a row sitting about equidistant between the row above and below it, which is
    shared by every verse (v=0; e.g. a "Je-" leading into a chorus). Returns (ys, number, k): ys are the
    y-clusters, one per row in row order; number maps row index -> verse number (0 or 1..k); k is the
    count of own-numbered rows found.

    Same-row clustering tolerance is scaled to the lyric font (fsz), not the staff's own geometry
    (st0.sp, a much smaller, unrelated unit): a word that leads into the next printed row can be
    engraved appended to the tail of the row above it at a slightly different baseline (e.g. the
    refrain's opening "O," glued onto the end of the preceding verse line to save a line - song 149), a
    few points off but nowhere near the ~1.15*fsz of a genuinely new row; clustering it by st0.sp
    (< ~1.5pt) missed it and counted it as its own row, which then shifted every real row below it up by
    one verse number."""
    fsz = max((w.size for w in words), default=9.7)
    ys = []
    for y in sorted({round(w.y, 1) for w in words}):
        if ys and y - ys[-1][-1] < 0.35 * fsz:
            ys[-1].append(y)
        else:
            ys.append([y])
    cy = [sum(g) / len(g) for g in ys]
    number, k = {}, 0
    for i, c in enumerate(cy):
        gap_up = c - cy[i - 1] if i > 0 else 99
        gap_dn = cy[i + 1] - c if i + 1 < len(cy) else 99
        if gap_up < 0.75 * 1.15 * fsz and gap_dn < 0.75 * 1.15 * fsz:
            number[i] = 0
        else:
            k += 1
            number[i] = k
    return ys, number, k


def share_refrain_pickup(events, hw, nlines):
    """A sentence-opening syllable printed in only ONE verse's row, on a note where no other verse has a
    syllable, right after every other verse's text has ended with a full stop, is the pickup of the
    refrain that follows every verse: song 7's "A" under "don." is sung after "id." and "gyunk." too. The
    engraving prints it once, and by its y it falls into one row; give it to all verses."""
    with_lyrics = sorted((e for e in events if e.lyrics), key=lambda e: ev_center(e, hw))
    for k, e in enumerate(with_lyrics):
        if len(e.lyrics) != 1:
            continue
        (only_v, (txt, syl)), = e.lyrics.items()
        if only_v == 0 or not txt[:1].isupper():
            continue
        if _other_verses_ended(with_lyrics, k, only_v, nlines):
            _spread_refrain(with_lyrics, k, only_v, nlines)


def _other_verses_ended(with_lyrics, k, only_v, nlines):
    """True when every other verse's last text before note k ended with a full stop."""
    for v in range(1, nlines + 1):
        if v == only_v:
            continue
        before = [p for p in with_lyrics[:k] if v in p.lyrics]
        if not before or before[-1].lyrics[v][0].rstrip('”"')[-1:] not in ('.', '!', '?'):
            return False
    return True


def _spread_refrain(with_lyrics, k, only_v, nlines):
    """The refrain's first words are printed in that one row as well, up to where the other
    verses' own text takes over again; give them to all verses. Note k itself has only verse only_v's text."""
    for e2 in with_lyrics[k:]:
        if set(e2.lyrics) != {only_v}:
            return
        lyr = e2.lyrics[only_v]
        for v in range(1, nlines + 1):
            e2.lyrics[v] = lyr


STACK_DX = 7.0           # stacked verse words start at most this far apart (pt) ...
STACK_OVERLAP = 0.6      # ... and overlap by this share of the shorter one


def stack_consensus(staged, cand, lcost):
    """Verse texts printed one under the other sit on the same note: the words of different verses that stand in
    one column (their x extents coincide) get one note. The DP places every verse on its own, and a long word
    whose centre lies nearer to the next note (song 24 "stands" / "news" with the second voice's note below)
    can land on another note than its siblings; the note with the lowest summed cost wins for the whole column
    if the move keeps the order of the words of that verse. `staged`: [(verse, tokens, {token index: event})]."""
    members = [(vi, i, toks[i]) for vi, (_, toks, put) in enumerate(staged) for i in put]
    members.sort(key=lambda m: m[2]['w'].x0)
    index = {id(e): k for k, e in enumerate(cand)}
    for col in _stack_columns(members):
        _consensus_column(col, staged, cand, index, lcost)


def _joins_column(cur, m):
    """True when member m (verse, index, token) stands in the column cur: another verse, same x extent."""
    w = m[2]['w']
    return bool(cur) and all(c[0] != m[0] for c in cur) and all(
        abs(c[2]['w'].x0 - w.x0) <= STACK_DX and
        min(c[2]['w'].x1, w.x1) - max(c[2]['w'].x0, w.x0) >= STACK_OVERLAP * min(c[2]['w'].x1 - c[2]['w'].x0, w.x1 - w.x0)
        for c in cur)


def _stack_columns(members):
    """Group the x-sorted members into columns of two or more words of different verses."""
    columns, cur = [], []
    for m in members:
        if _joins_column(cur, m):
            cur.append(m)
        else:
            if len(cur) > 1:
                columns.append(cur)
            cur = [m]
    if len(cur) > 1:
        columns.append(cur)
    return columns


def _consensus_column(col, staged, cand, index, lcost):
    """Move the column's words onto the note with the lowest summed cost, where the word order allows."""
    slots = {id(staged[vi][2][i]): staged[vi][2][i] for vi, i, _ in col}
    if len(slots) < 2:
        return

    def total(e):
        return sum(lcost(t, e) for _, _, t in col)
    best = min(slots.values(), key=lambda e: (total(e), e.voice, index[id(e)]))
    if total(best) == float('inf'):
        return
    for vi, i, t in col:
        put = staged[vi][2]
        if put[i] is best or lcost(t, best) > 30:
            continue
        before = max((index[id(e)] for k, e in put.items() if k < i), default=-1)
        after = min((index[id(e)] for k, e in put.items() if k > i), default=len(cand))
        if before < index[id(best)] < after:
            put[i] = best


def takes_hyphen(text):
    """True if a standalone '-' after this word token continues it into the next note: the token ends in a
    letter, or in an elision apostrophe (German "ew’ - ges" is the one word "ew’ges")."""
    return bool(text) and (text[-1].isalpha() or text[-1] in "’'")


def _strip_fused_hyphens(text):
    """(text, hy_before, hy_after): `text` without a hyphen / en dash fused to its start or end; only a plain
    hyphen-minus counts as a word continuation."""
    hy_before = hy_after = False
    if len(text) > 1 and text[0] in '-–':
        hy_before = text[0] == '-'
        text = text[1:]
    if len(text) > 1 and text[-1] in '-–':
        hy_after = text[-1] == '-'
        text = text[:-1]
    return text, hy_before, hy_after


def _lyric_tokens(ws):
    """Word tokens of one verse line (sorted by x) with the hyphen glyphs folded into hy_before / hy_after."""
    toks = []
    for w in ws:
        if w.text in ('-', '–'):
            # only a plain hyphen-minus ever splits one word across two notes in this font
            # ("nin - csen", "mond - ta", with or without surrounding space tokens) - an en
            # dash is always sentence punctuation (a reported-speech aside, "...!" – mondta –,)
            # even when it sits right next to a letter ("ezt – kérdi"), so it must never
            # set hy_after/hy_before: doing so would chain unrelated words into one fake
            # multi-syllable word with no space between them.
            if w.text == '-' and toks and takes_hyphen(toks[-1]['text']):
                toks[-1]['hy_after'] = True
            continue
        if set(w.text) <= {'_'}:
            continue
        # the PDF's own hyphen glyph is sometimes fused into the neighbouring word's own text
        # span (no gap between them in the PDF's character stream) instead of being its own
        # token, e.g. "ma-" or "-adsz" - stripped here and folded into hy_before/hy_after exactly
        # like a standalone '-' token would be, so a word split this way is not mistaken for two
        # separate (and so individually unmatchable) words. An en dash fused the same way (e.g.
        # a closing quote glued to "...!”–") is still stripped so it does not litter the lyric
        # text, but - per the plain-hyphen-only rule above - never treated as a continuation.
        text, hy_before, hy_after = _strip_fused_hyphens(w.text)
        if toks and not any(ch.isalnum() for ch in text):
            # what is left of an en dash with punctuation ("szólt –, és": the narrator's aside
            # inside a quotation) has no note of its own - it stays with the word before it
            toks[-1]['text'] += text
            continue
        toks.append({'w': w, 'text': text, 'hy_before': hy_before, 'hy_after': hy_after})
    return toks


def _pending_hyphen_of(v, pending_hyphen):
    """Whether the first token of verse `v` continues a word split across the line break before it."""
    if v != 0:
        return pending_hyphen.get(v, False)
    # a lone shared row (v=0, see shared_lone_row in attach_text) has no verse number of its
    # own to look up: its real pickup word sits on whichever ONE verse's own row ended
    # with a hyphen on the immediately preceding system (song 148's "Meg-", attached to
    # verse 2's own row purely by horizontal proximity, continuing into this shared
    # row's "-mented,..."). Any verse's own pending
    # hyphen here is safe to treat as this row's: a plain verse row and a shared row
    # never both end a system (the clustering in _number_lyric_rows only ever produces
    # one or the other), so at most one verse can have a hyphen pending at this point.
    pend = any(pending_hyphen.values())
    pending_hyphen.clear()
    return pend


def _syllable_kind(before, after):
    """Syllable kind from "a hyphen precedes" / "a hyphen follows"."""
    if before:
        return 'middle' if after else 'end'
    return 'begin' if after else 'single'


def _set_syllables(toks, v, pending_hyphen):
    """Give every token its syllable kind (single / begin / middle / end) and record the verse's pending hyphen."""
    for i, t in enumerate(toks):     # a hyphen embedded at the START of a token (e.g. "-adsz") is
        if t['hy_before'] and i > 0:  # the SAME glyph as a hyphen at the END of the PREVIOUS one
            toks[i - 1]['hy_after'] = True        # ("meg" + "-adsz"): the previous token continues
    for i, t in enumerate(toks):
        pend = toks[i - 1]['hy_after'] if i > 0 else _pending_hyphen_of(v, pending_hyphen)
        t['syl'] = _syllable_kind(t['hy_before'] or pend, t['hy_after'])
    if toks:
        pending_hyphen[v] = toks[-1]['hy_after']


def _note_candidates(ms, hw):
    """One melody note per (measure, onset) slot, left to right."""
    # one slot per note position (measure, onset): a second voice with a note at the same moment
    # (the accompaniment under the melody) is NOT a second place to put a syllable - letting the DP
    # use it put the second word of "s meny" / "s min" on the lower voice's note instead of sharing
    # the melody note with the elided "s" (songs 19, 45, 50, 55, 98, ...). A notehead shifted
    # sideways by a collision still counts as the same slot, which an x-based key would miss.
    slots = {}
    for mi, m in enumerate(ms):
        for e in m.events:
            if e.onset is None or e.staff != 0 or e.is_rest:
                continue
            key = (mi, e.onset)
            if key not in slots or e.voice < slots[key].voice:
                slots[key] = e
    return sorted(slots.values(), key=lambda e: ev_center(e, hw))


def _make_lcost(hw):
    """The cost function of placing syllable token t on note e."""
    inf = float('inf')

    def lcost(t, e):
        # lyrics are centred under a note, except that a syllable at the end of a phrase (after a
        # hyphen) is set flush left with the note: "tés," and the wider "gyunk;" of song 2 both start
        # at x0 = 404.5 under the same note, but the centre of the wider word lies closer to the next
        # note, so the centre alone put "gyunk;" on a note half a quarter later
        if t['text'] in ('s', 'S'):
            return inf      # the elided "és" never has a note of its own, see the unplaced-word rule
        ec = ev_center(e, hw)
        d = min(abs(ec - t['w'].cx), abs(ec - (t['w'].x0 + 3.0)) if t['syl'] in ('middle', 'end') else inf)
        return d + (0 if e.voice == 1 else 3)
    return lcost


def _fill_placement_table(toks, cand, lcost):
    """The DP tables (cost f, choice how) of `_place_syllables`."""
    n, mm, inf = len(toks), len(cand), float('inf')
    f = [[0.0] * (mm + 1)] + [[inf] * (mm + 1) for _ in range(n)]
    how = [[None] * (mm + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(mm + 1):
            best, h = f[i - 1][j] + 31, 'skip'      # syllable stays unplaced
            if j > 0:
                c = lcost(toks[i - 1], cand[j - 1])
                if c <= 30 and f[i - 1][j - 1] + c < best:
                    best, h = f[i - 1][j - 1] + c, 'put'
                if f[i][j - 1] < best:
                    best, h = f[i][j - 1], 'next'
            f[i][j], how[i][j] = best, h
    return how


def _place_syllables(toks, cand, lcost):
    """Order-preserving DP: {token index: note event} for the tokens that get a note of their own."""
    # syllables are placed on notes in order (a greedy nearest-note grab lets one shifted
    # syllable push all the following ones off their notes)
    how = _fill_placement_table(toks, cand, lcost)
    i, j, put = len(toks), len(cand), {}
    while i > 0:
        h = how[i][j]
        if h == 'put':
            put[i - 1] = cand[j - 1]
            i, j = i - 1, j - 1
        elif h == 'next':
            j -= 1
        else:
            i -= 1
    return put


def _stage_verse(v, ws, cand, lcost, pending_hyphen):
    """Tokenise one verse line and place its syllables: the (verse, tokens, placement) triple of `staged`."""
    ws.sort(key=lambda w: w.x0)
    toks = _lyric_tokens(ws)
    _set_syllables(toks, v, pending_hyphen)
    return (v, toks, _place_syllables(toks, cand, lcost))


def _unplaced_neighbour_gaps(toks, i, put):
    """(gap to the nearest placed token before, index of it, gap to the one after, index of it) for unplaced token i."""
    inf = float('inf')
    w = toks[i]['w']
    p_ = max((k for k in put if k < i), default=None)
    q_ = min((k for k in put if k > i), default=None)
    gp = w.x0 - toks[p_]['w'].x1 if p_ is not None else inf
    gq = toks[q_]['w'].x0 - w.x1 if q_ is not None else inf
    return gp, p_, gq, q_


def _write_verse_lyrics(v, toks, put, nlines, log, where):
    """Write the placed syllables onto their notes; a word without a note joins its nearest placed neighbour."""
    # a word without a note of its own (elided "s" = "és" in "s ne-") is sung on the same note as
    # its horizontally nearest neighbour: print both under that note
    pre, post = defaultdict(list), defaultdict(list)
    for i, t in enumerate(toks):
        if i in put:
            continue
        gp, p_, gq, q_ = _unplaced_neighbour_gaps(toks, i, put)
        if min(gp, gq) == float('inf'):
            log.append(f'{where}: lyric "{t["text"]}" (v{v}) not placed')
        elif gq <= gp:
            pre[q_].append(t['text'])
        else:
            post[p_].append(t['text'])
    for i, e in put.items():
        t = toks[i]
        txt = ' '.join(pre[i] + [t['text']] + post[i])
        for vv in ([v] if v else range(1, nlines + 1)):
            e.lyrics[vv] = (txt, t['syl'])


def _attach_chord_symbols(s, ms, hw):
    for w in s.page.chords:
        if not in_sys(s, w.y) or w.y > s.st[0].top:
            continue
        m = next((m for m in ms if m.x0 - 3 <= w.cx < m.x1 + 1), None)
        if m is None:
            continue
        onset = onset_at_x(m, w.cx, hw)
        m.chords.append((onset, w.text))


def _is_other_text(s, w):
    """True when the word `w` is a candidate for a text mark (volta number, 'Chorus', ...) of system `s`."""
    if not in_sys(s, w.y) or w.y < s.top:
        return False
    if 'Mulberry' not in w.font and 'MEPS' not in w.font and 'Times' not in w.font:
        return False
    return not (w.text.startswith('(') or w.size > 11)


def _measure_of_text(ms, w):
    """The measure of `ms` under the word `w`, or the nearest end measure when it lies outside all of them."""
    m = next((m for m in ms if m.x0 - 3 <= w.x0 + 1 < m.x1 + 1), None)
    if m is None:
        m = ms[-1] if w.x0 > ms[-1].x0 else ms[0]
    return m


def _volta_of_text(page, w, m):
    """(numbers, x_end) of a volta bracket whose number is the word `w`, or None when `w` is no volta number."""
    if not ('Times' in w.font and re.match(r'^[\d.\s,]+$', w.text)):
        return None
    nums = [int(n) for n in re.findall(r'\d+', w.text)]
    # bracket extent: horizontal line just above the number
    hl = [l for l in page.hlines if l.w > 0.5 and abs(l.y0 - (w.y - 9.5)) < 6 and l.x0 - 6 < w.x0 < l.x1]
    x_end = max((l.x1 for l in hl), default=m.x1)
    return (nums, x_end)


def _attach_other_texts(s, ms, hw):
    P = s.page
    for w in P.texts:
        if not _is_other_text(s, w):
            continue
        stf = s.staff_of(w.y)
        m = _measure_of_text(ms, w)
        volta = _volta_of_text(P, w, m)
        if volta is not None:
            m.volta = volta
            continue
        onset = onset_at_x(m, w.x0 + 2, hw)
        m.texts.append((stf.idx, onset, w.text, 'above' if w.y < stf.mid else 'below'))


def _group_by_verse(words, ys, number):
    by_line = defaultdict(list)
    for w in words:
        li = next(i for i, grp in enumerate(ys) if round(w.y, 1) in grp)    # ys holds these same rounded values
        by_line[number[li]].append(w)
    return by_line


def attach_text(systems, sys_meta, log, song):
    """Place every lyric syllable on its note, verse by verse, across all systems of a song. See the inline
    comments below for the subtle cases this handles: shared refrain rows, a syllable split across a line
    break, elided words with no note of their own, and verses stacked in one column (`stack_consensus`)."""
    # lyric lines are numbered by their order (top to bottom) inside each system. A lone row that
    # follows a system with more than one row is the refrain: its text is identical regardless of which
    # verse precedes it, so the engraving only needs to print it once, with no sibling rows beside it to
    # pair it up with via the usual "shared line" check (both neighbours close) below. Recognizing it as
    # "every verse" (v=0) needs the song's TRUE verse count, which is only known once every system has
    # been scanned - this quick pre-pass (grouping only, no note placement) gets it up front (see song
    # 148, where "Meg-" / "mented," splits across a page break into a 3-row system and a lone 1-row
    # system: without this, the lone row's words get numbered "verse 1" by sheer row position instead of
    # being shared by all 3 verses, which also shifts the OTHER two verses' own refrain text to the
    # wrong verse number wherever it is engraved on its own 1-row system too).
    total_nverses = max((_number_lyric_rows(_lyric_words(s))[2] for s, _ in sys_meta), default=0)

    nverses = 0
    max_lines_sys = 0
    # a hyphen at the very end of a printed line's own text has no following token to attach to within
    # that system (the continuation is the next system's first word) - tracked per verse number across
    # systems so a word split across a line break (e.g. "mesz-" / "sze") is not misread as two separate
    # words ('begin'+'single' instead of 'begin'+'end').
    pending_hyphen = {}
    prev_k = None
    for s, ms in sys_meta:
        hw = s.st[0].hw
        # melody candidates: treble, voice 1, notes
        tre = [e for m in ms for e in m.events if e.onset is not None and e.staff == 0 and not e.is_rest]
        words = _lyric_words(s)
        ys, number, k = _number_lyric_rows(words)
        # a line printed half-way between two verse lines is shared by all verses (e.g. "Je-"
        # leading into a chorus); it gets verse number 0 = "every verse" - the lone-refrain-row case
        # above is the same idea, just recognized by context (see total_nverses) instead of geometry.
        shared_lone_row = k == 1 and prev_k is not None and prev_k > 1    # so total_nverses > 1 too
        if shared_lone_row:
            number[0] = 0
        nlines = total_nverses if shared_lone_row else max(k, 1)
        prev_k = k
        by_line = _group_by_verse(words, ys, number)
        max_lines_sys = max(max_lines_sys, k)
        nverses = max(nverses, k)
        cand = _note_candidates(ms, hw)
        lcost = _make_lcost(hw)
        staged = [_stage_verse(v, ws, cand, lcost, pending_hyphen) for v, ws in by_line.items()]
        stack_consensus(staged, cand, lcost)
        where = f'song {song.number} p{s.page.pno}'
        for v, toks, put in staged:
            _write_verse_lyrics(v, toks, put, nlines, log, where)
        if nlines > 1:
            share_refrain_pickup(tre, hw, nlines)
        _attach_chord_symbols(s, ms, hw)
        _attach_other_texts(s, ms, hw)
    song.max_lines = max_lines_sys
    return nverses


def onset_at_x(m, x, hw):
    evs = [e for e in m.events if e.onset is not None]
    if not evs:
        return Fr(0)
    cols = sorted({(round(e.x, 1), e.onset) for e in evs})
    best = min(cols, key=lambda c: abs(c[0] + hw / 2 - x))
    if abs(best[0] + hw / 2 - x) < 6:
        return best[1]
    # interpolate between neighbouring columns, snap to eighths
    left = [c for c in cols if c[0] + hw / 2 <= x]
    right = [c for c in cols if c[0] + hw / 2 > x]
    if left and right:
        (xa, ta), (xb, tb) = max(left), min(right)
        if xb > xa and tb > ta:
            t = ta + (tb - ta) * Fr(x - (xa + hw / 2)).limit_denominator(64) / Fr(xb - xa).limit_denominator(64)
            return Fr(round(t * 2), 2)
        return ta
    return best[1]
