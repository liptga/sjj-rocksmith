"""The text layer of the lead sheets (songs 152-164 of the jwpub SVGs): lyric lines and chord rows read through the glyph
catalogue `data/svg_glyphs_lead.json` (tools/svg_lead.py), and the check of the lyrics against the paragraphs of the jwpub.

    python tools/svg_lead_text.py            # every song in H, E, X: the jwpub paragraphs found in the lyric rows, the chord rows

A song's SVG is one tall page. Its staves are found by `svg_lead.staff_bands`; a sans-serif text row between the bottom of a
staff and the chord rows of the next one is a lyric row, the glyphs above a staff are chord rows (two of them: the capo
shapes and the sounding chords) and directions (`Refrén`, `Kápó a 2. é.`).
"""
import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sjjrs.textmatch import join_syllables  # noqa: E402
import svg_lead  # noqa: E402
import svg_score as ss  # noqa: E402

ROW_TOL = 0.2              # glyphs whose baselines differ by less are one text row
WORD_GAP = 2.0             # a gap before a letter/digit wider than this is a gap between words (letters of a word are up to 1.55
                           # apart; a tightly set word space can be as narrow as 2.3: English 157 "jus-tice and", German 156 "kann sie")
PUNCT_GAP = 2.5            # the same before a punctuation mark, which is set looser ("len!", "dir–" are one word)
LYRIC_ROOM = 22.0          # a text row this close above the top line of a staff belongs to the chords and directions of that staff
CHORD_DY = 2.6             # glyphs closer vertically belong to one chord row (a sharp or a flat is raised against its letter)
CHORD_GAP = 3.0            # glyphs of a chord row further apart than this are two chord symbols
ACCENT_MARKS = '´˝¨'
DEGREE = '°'               # the sign of a diminished chord
ACCENTED = {'´': dict(zip('aeiouAEIOU', 'áéíóúÁÉÍÓÚ')), '˝': dict(zip('ouOU', 'őűŐŰ')),
            '¨': dict(zip('aouAOU', 'äöüÄÖÜ'))}
VOLTA_NUMBER = re.compile(r'^\d+\.$')
_CHORD_NOTE = r'[A-H][#b]?'
_CHORD_SUS = r'(?:sus[24]?)?'
CHORD = re.compile(
    '^' + _CHORD_NOTE                    # root
    + r'(?:m|ma|dim|aug|\+|°)?'          # quality
    + r'(?:7|9|11|13|6|5)?'              # extension
    + _CHORD_SUS + r'(?:add\d+)?' + _CHORD_SUS   # suspension / added note / suspension
    + '(?:/' + _CHORD_NOTE + ')?$')      # bass note
LYRIC_MARKS = '-'


def word_gap(ch):
    """The gap wider than which the glyph `ch` starts a new word."""
    return WORD_GAP if ch.isalnum() else PUNCT_GAP


def glyphs(svg, dic):
    """[(x, y, entry)] of every glyph of the SVG text with its catalogue entry (the box is relative to the origin)."""
    _, uses = svg_lead.read_shapes(svg)
    return [(x, y, dic[h]) for h, x, y in uses]


def fuse_accents(row, accents):
    """The text row [(x, entry)] with every accent mark of `accents` [(x, mark)] put on the letter it sits above."""
    out = list(row)
    for ax, mark in accents:
        best = None
        for i, (x, e) in enumerate(out):
            if e['char'] in ACCENTED[mark] and x + e['box'][0] - 1.5 <= ax <= x + e['box'][2] + 1.5:
                d = abs(ax - (x + (e['box'][0] + e['box'][2]) / 2))
                if best is None or d < best[0]:
                    best = (d, i)
        if best is not None:
            x, e = out[best[1]]
            out[best[1]] = (x, dict(e, char=ACCENTED[mark][e['char']]))
    return out


def lyric_text(row):
    """The words of a lyric row [(x, entry)] (sorted by x): [(word, x0)]. The glyphs are cut at gaps wider than `word_gap`,
    except next to a hyphen; the syllables on both sides of a hyphen make one word (`textmatch.join_syllables`: a doubled
    digraph consonant is printed on both sides of the break). A 'ı' is an 'i'."""
    words, parts, cur, x0, last = [], [], '', None, None
    for x, e in row:
        ch = 'i' if e['char'] == 'ı' else e['char']
        gap = None if last is None else x + e['box'][0] - last
        if gap is not None and gap > word_gap(ch) and ch != '-' and not (parts and not cur):
            _finish_word(words, parts, cur, x0)
            parts, cur, x0 = [], '', None
        if x0 is None:
            x0 = x
        parts, cur = _add_glyph(parts, cur, ch)
        last = x + e['box'][2]
    _finish_word(words, parts, cur, x0)
    return [(w, x) for w, x in words if w]


def _finish_word(words, parts, cur, x0):
    """Appends the word made of the syllables `parts` + the open syllable `cur` to `words` (an empty word when there
    is none: the caller drops those)."""
    word = ''
    for p in parts + [cur]:
        word = join_syllables(word, p)
    words.append((word, x0))


def _add_glyph(parts, cur, ch):
    """(parts, cur) after the glyph `ch`: a hyphen closes the open syllable, any other glyph extends it."""
    if ch != '-':
        return parts, cur + ch
    if cur:
        parts = parts + [cur]
    return (parts or ['']), ''


def text_rows(items, tol=ROW_TOL):
    """{baseline: [(x, entry)]} of the text glyphs `items` [(x, y, entry)]: the glyphs whose baselines are within `tol`."""
    out = {}
    for y in sorted({y for x, y, e in items}):
        key = next((k for k in out if abs(k - y) < tol), None)
        out.setdefault(key if key is not None else y, [])
    for x, y, e in items:
        key = min(out, key=lambda k, y=y: abs(k - y))
        out[key].append((x, e))
    return {k: sorted(v, key=lambda t: t[0]) for k, v in out.items()}


def lyric_rows(svg, dic):
    """The lyric rows of a song in print order: [(y, [word])]. A lyric row is a row of text below a staff, and not within
    `LYRIC_ROOM` above the next one (the font of a glyph is only a guess of the catalogue: its shape counts)."""
    bands = svg_lead.staff_bands(ss.parse_svg(svg))
    gl = glyphs(svg, dic)
    text = [(x, y, e) for x, y, e in gl if e['kind'] == 'text']
    accents = [(x, y, e['char']) for x, y, e in text if e['char'] in ACCENT_MARKS]
    body = [(x, y, e) for x, y, e in text if e['char'] not in ACCENT_MARKS]
    out = []
    for y, row in text_rows(body).items():
        above = [b for b in bands if b[1] < y]
        below = [b for b in bands if b[0] > y]
        if not above or (below and below[0][0] - y < LYRIC_ROOM):
            continue
        if y - above[-1][1] > 60:
            continue
        near = [(x, m) for x, ay, m in accents if 0 < y - ay < 12]
        words = lyric_text(fuse_accents(row, near))
        if words:
            out.append((y, [w for w, _ in words]))
    return sorted(out)


def split_chord(token):
    """[text, chord] for a token that ends in a chord symbol glued to the text before it ('erinton' + 'Dm', the capo words or a
    verse number are set close to the first chord), else [token]."""
    if CHORD.match(token):
        return [token]
    for i in range(1, len(token)):
        if CHORD.match(token[i:]) and (token[i - 1].islower() or token[i - 1].isdigit() or token[i - 1] == '.'):
            return [token[:i], token[i:]]
    return [token] if token else []


def chord_rows(svg, dic, with_x=False):
    """The chord rows of a song: [(y, [symbol], text)] for the rows above a staff, with the sharps and flats (music glyphs) in the
    text. Every glyph group of the row must read as a chord symbol, except the words of the capo direction ('Kápó a 2. é.') that
    start the row: they are returned as `text`. With `with_x` every symbol is (symbol, x of its first glyph)."""
    bands = svg_lead.staff_bands(ss.parse_svg(svg))
    items = [(x, y, e) for x, y, e in glyphs(svg, dic)
             if (e['kind'] == 'text' and e['char'] not in ACCENT_MARKS and e['char'] != DEGREE) or e['char'] in '#b']
    degrees = [(x, y, e) for x, y, e in glyphs(svg, dic) if e['kind'] == 'text' and e['char'] == DEGREE]
    rows = _chord_groups(items)
    _attach_degrees(rows, degrees)
    out = []
    for y, row in sorted(rows.items()):
        if not any(0 < b[0] - y < LYRIC_ROOM for b in bands):
            continue
        parts = _row_parts(row)
        first = next((i for i, t in enumerate(parts) if CHORD.match(t[0])), None)
        if first is not None:
            # a volta number ('2.') can stand inside a row of capo shapes (song 153): it is read with its bracket instead
            parts = parts[:first] + [t for t in parts[first:] if not VOLTA_NUMBER.match(t[0])]
        if first is not None and all(CHORD.match(t[0]) for t in parts[first:]):
            symbols = parts[first:] if with_x else [t[0] for t in parts[first:]]
            out.append((y, symbols, ' '.join(t[0] for t in parts[:first])))
    return out


def _chord_groups(items):
    """{y: [(x, entry)]} of the glyphs `items` [(x, y, entry)] grouped into rows: the baselines less than CHORD_DY apart."""
    group, cur, prev = {}, None, None
    for y in sorted({round(y, 1) for x, y, e in items}):
        if prev is None or y - prev > CHORD_DY:
            cur = y
        group[y], prev = cur, y
    rows = collections.defaultdict(list)
    for x, y, e in items:
        rows[group[round(y, 1)]].append((x, e))
    return rows


def _attach_degrees(rows, degrees):
    """The degree sign of a diminished chord is raised above the letter: it joins the row it follows."""
    for dx, dy, de in degrees:
        near = [(abs(y - dy), y) for y, row in rows.items() for x, e in row if 0 < dx - (x + e['box'][2]) < CHORD_GAP and abs(y - dy) < 12]
        if near:
            rows[min(near)[1]].append((dx, de))


def _row_parts(row):
    """[(piece, x)] of a row [(x, entry)]: the glyph groups cut at gaps, each split by `split_chord`."""
    tokens, cur, last = [], [], None
    for x, e in sorted(row, key=lambda t: t[0]):
        if last is not None and (x - last > CHORD_GAP or cur[-1][0] == '.'):    # no chord symbol has a full stop
            tokens.append(cur)
            cur = []
        cur.append((e['char'], x))
        last = x + e['box'][2]
    parts = []
    for t in tokens + [cur]:
        text = ''.join(c for c, _ in t)
        for k, piece in enumerate(split_chord(text)):
            start = 0 if k == 0 else len(text) - len(piece)
            parts.append((piece, t[start][1]))
    return parts


def chord_systems(rows, bands):
    """The chord rows [(y, [symbol], text)] grouped by the staff below them: [[row]] in print order."""
    systems = collections.defaultdict(list)
    for row in rows:
        below = next((i for i, b in enumerate(bands) if b[0] > row[0]), None)
        systems[below].append(row)
    return [systems[k] for k in sorted(systems, key=lambda k: -1 if k is None else k)]


def chord_problems(svg, dic):
    """Messages about the chord rows of a song: a staff with more than two chord rows, or two rows (capo shapes above the sounding
    chords) with a different number of chords. An empty list is a good reading; no chord row at all is a problem as well."""
    bands = svg_lead.staff_bands(ss.parse_svg(svg))
    systems = chord_systems(chord_rows(svg, dic), bands)
    out = [] if systems else ['no chord rows']
    for rows in systems:
        counts = [len(r[1]) for r in rows]
        if len(rows) > 2 or len(set(counts)) > 1:
            out.append(f'y={rows[0][0]:.0f}: rows of {counts} chords')
    return out


def letters(text):
    """The letters and digits of a text, lower case (what the lyric rows and the paragraphs are compared by)."""
    return ''.join(ch for ch in unicodedata.normalize('NFC', text).lower() if ch.isalnum())


def paragraph_found(par, rows):
    """True if the letters `par` are printed in the lyric rows `rows` [letters]: all of it inside one row, or as the end of one
    row, whole rows, and the start of one row (a line broken at the end of a system)."""
    rows = [r for r in rows if r]
    if any(par in r for r in rows):
        return True

    def rest(p):
        return any((p.startswith(r) and rest(p[len(r):])) for r in rows) or any(r.startswith(p) for r in rows)

    return any(rest(par[k:]) for r in rows for k in range(1, len(par)) if r.endswith(par[:k]))


def lyric_paragraphs(paragraphs):
    """The sung lines of a song's jwpub paragraphs ({pid: text}): the first three are the number and title, the scripture and the
    first text; the refrain label and the closing reference are in brackets."""
    out = {}
    for pid, text in paragraphs.items():
        text = re.sub(r'^\s*\d+\.\s*', '', text.replace('\xa0', ' ')).strip()
        if pid > 3 and not re.fullmatch(r'\(.*\)', text):
            out[pid] = text
    return out


def check_song(svg, dic, paragraphs):
    """(found, missing): the lyric paragraphs of the song {pid: text} that are read from the lyric rows of the SVG, and those that
    are not."""
    rows = [letters(''.join(ws)) for _, ws in lyric_rows(svg, dic)]
    found, missing = [], []
    for pid, text in lyric_paragraphs(paragraphs).items():
        (found if paragraph_found(letters(text), rows) else missing).append(pid)
    return found, missing


def main():
    from sjjrs import webtext
    dic = json.loads(svg_lead.catalogue_path().read_text(encoding='utf-8'))
    root = Path(__file__).resolve().parent.parent / 'data'
    data = root / 'jwpub'
    bad = False
    for lang in 'HEX':
        svgs = ss.jwpub_svgs(data / f'sjj_{lang}.jwpub')
        for n in range(152, 165):
            paragraphs = webtext.load(root, lang, n)
            found, missing = check_song(svgs[n], dic, paragraphs)
            problems = chord_problems(svgs[n], dic)
            bad = bad or bool(missing or problems)
            print(f'{lang} {n}: {len(found)} lyric lines found, missing {missing}; chords: {problems or "ok"}')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
