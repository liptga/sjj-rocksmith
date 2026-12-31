"""Text spans of the PDF: chord-symbol normalisation (German/Hungarian note names), word splitting, accent
merging (the Hungarian fonts draw accents as separate glyphs), merging/deduplicating words and the two
known lyric typos of the source."""
import re

from sjjpdf.model import Word

# German/Hungarian note names (H = B natural, B = B flat) in the chord symbols; detected per PDF in main()
GERMAN_NOTE_NAMES = False


def _page_spans(page):
    """All spans of a PyMuPDF page's 'dict' text, in stream order."""
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            yield from l['spans']


def has_german_note_names(doc):
    """True if the chord symbols use the letter H (B natural), as in the Hungarian edition."""
    for page in doc:
        for sp in _page_spans(page):
            if 'PlainChords' in sp['font'] and re.search(r'(^|\s|/)H', sp['text']):
                return True
    return False


def norm_chord_text(t):
    """OpusPlainChords glyphs -> plain text. In the German-note-name editions (GERMAN_NOTE_NAMES, H = B
    natural) every upper-case B/H is remapped to B/Bb first; an already spelled-out 'Bb' is left alone."""
    if GERMAN_NOTE_NAMES:       # only chord roots and slash basses are upper-case B/H
        # B -> Bb (an already spelled-out 'Bb' stays), then H -> B
        t = re.sub(r'B(?![b¨])', 'Bb', t).replace('H', 'B')
    for a, b in (('Œ„', 'ma'), ('„ˆˆ', 'add'), ('“', 'sus'), ('‹', 'm'), ('º', 'dim'), ('°', 'dim'),
                 ('¨', 'b'), ('©', '#'), ('&', '+')):
        t = t.replace(a, b)
    return t


def split_span_words(span, split_gap=None):
    """Split a rawdict span into words (by spaces) with x extents. split_gap: also split between two letters
    that are further apart than this (a tightly set line may leave out the space: 'nem' 'gond-'), and around
    a hyphen glyph with no surrounding gap at all even between two letters of the SAME span (a word split
    across two notes, e.g. 'hosz-szan' for a digraph-doubled melisma) - the hyphen becomes its own one-char
    word, exactly as if it had been printed with spaces like the other hyphenated words are, so the existing
    standalone-hyphen handling in attach_text (hy_before/hy_after) applies uniformly."""
    out, cur = [], []
    for c in span['chars']:
        if c['c'].isspace():
            if cur:
                out.append(cur)
            cur = []
        elif split_gap is not None and c['c'] in '-–' and cur:
            out.append(cur)
            out.append([c])
            cur = []
        else:
            # the gap check used to require BOTH neighbours to be a letter ('nem' 'gond-') - but a missing
            # space before the pickup word of the NEXT printed line can just as well follow trailing
            # punctuation (e.g. "deeds,They", a comma then the new word with no space at all): confirmed by
            # a char-level PDF dump, the physical gap there (0.98pt) is itself bigger than split_gap, it is
            # simply measured from the comma's right edge instead of a letter's. Only the START of the new
            # word needs to be a letter - a genuine intra-word punctuation mark (an apostrophe in "Sov'reign")
            # is set with no extra gap at all, so it stays safely under split_gap and is never split.
            if (split_gap is not None and cur and c['c'].isalpha()
                    and c['bbox'][0] - cur[-1]['bbox'][2] > split_gap):
                out.append(cur)
                cur = []
            cur.append(c)
    if cur:
        out.append(cur)
    words = []
    for cs in out:
        txt = ''.join(c['c'] for c in cs)
        words.append(Word(txt, cs[0]['bbox'][0], cs[-1]['bbox'][2], cs[0]['origin'][1],
                          span['font'], span['size']))
    return words


def split_chord_tokens(word):
    """'D/F#Bm7' -> two chord words; positions interpolated over the characters."""
    t = norm_chord_text(word.text)
    # a new chord starts at an uppercase letter that follows a completed slash bass
    parts = re.findall(r'/?[A-G][b#]?(?:[^/A-G]|/(?![A-G]))*(?:/[A-G][b#]?)?', t)
    if len(parts) <= 1:
        return [Word(t, word.x0, word.x1, word.y)]
    total = sum(len(p) for p in parts)
    res, acc = [], 0
    for p in parts:
        a = word.x0 + (word.x1 - word.x0) * acc / total
        acc += len(p)
        b = word.x0 + (word.x1 - word.x0) * acc / total
        res.append(Word(p, a, b, word.y))
    return res


ACCENT_MAP = {
    '´': dict(zip('aeiouAEIOUı', 'áéíóúÁÉÍÓÚí')),
    '¨': {'o': 'ö', 'u': 'ü', 'O': 'Ö', 'U': 'Ü', 'a': 'ä', 'A': 'Ä'},
    '˝': {'o': 'ő', 'u': 'ű', 'O': 'Ő', 'U': 'Ű'},
}


def _raw_spans(raw):
    """All spans of a rawdict page, in stream order."""
    return [sp for b in raw['blocks'] for l in b.get('lines', []) for sp in l['spans']]


def _accent_target(sp, c, following):
    """The letter char among the next few chars that the accent glyph c belongs to, with its replacement, or
    None when there is none / the accent does not sit on it."""
    for _, c2 in following:
        if not c2['c'].isalpha():
            continue
        new = ACCENT_MAP[c['c']].get(c2['c'])
        cx = (c['bbox'][0] + c['bbox'][2]) / 2
        if new and c['bbox'][1] < c2['bbox'][3] and abs(cx - (c2['bbox'][0] + c2['bbox'][2]) / 2) < sp['size']:
            return c2, new
        return None
    return None


def _merge_accents(flat):
    """Put every accent into its letter; returns the ids of the accent chars to drop."""
    drop = set()
    for i, (sp, c) in enumerate(flat):
        if c['c'] not in ACCENT_MAP:
            continue
        hit = _accent_target(sp, c, flat[i + 1:i + 4])
        if hit:
            hit[0]['c'] = hit[1]
            drop.add(id(c))
    return drop


def _drop_positioning_spaces(flat, drop):
    """The accent is preceded by a wide space that covers it: a real word gap if the accented letter starts
    clearly after the previous letter, otherwise just kerning inside one word. Adds the kerning spaces to drop."""
    for i, ((_, c), (_, nxt)) in enumerate(zip(flat, flat[1:])):
        if c['c'].isspace() and id(nxt) in drop:
            prev = next((c0 for _, c0 in reversed(flat[:i]) if not c0['c'].isspace()), None)
            tgt = next(c2 for _, c2 in flat[i + 2:] if c2['c'].isalpha())
            if prev is not None and tgt['bbox'][0] - prev['bbox'][2] < 1.5:
                drop.add(id(c))


def _strip_dropped(spans, drop):
    """Remove the dropped chars from their spans and refresh the span's text, origin and bbox."""
    for sp in spans:
        if not any(id(c) in drop for c in sp['chars']):
            continue
        sp['chars'] = [c for c in sp['chars'] if id(c) not in drop]
        sp['text'] = ''.join(c['c'] for c in sp['chars'])
        if sp['chars']:
            sp['origin'] = sp['chars'][0]['origin']      # not the raised accent that headed the span
            sp['bbox'] = (min(c['bbox'][0] for c in sp['chars']), sp['bbox'][1],
                          max(c['bbox'][2] for c in sp['chars']), sp['bbox'][3])


def _can_rejoin(prev, nxt):
    """Whether two Mulberry spans around an emptied accent span continue one word."""
    return (prev is not None and nxt['chars'] and prev['font'] == nxt['font']
            and not prev['chars'][-1]['c'].isspace()
            and abs(prev['chars'][-1]['origin'][1] - nxt['chars'][0]['origin'][1]) < 0.6 * prev['size'])


def _rejoin_mulberry(spans):
    """A title, scripture reference or direction in a Mulberry font is cut into spans at an accent: the text
    before it, the accent, the text that starts with the accented letter. Rejoin them when no word gap is left
    ('(Jelen' + 'ések 4:11)', 'Refr' + 'én')"""
    mul = [sp for sp in spans if 'Mulberry' in sp['font']]
    for i, sp in enumerate(mul):
        if sp['chars'] or i == 0 or i + 1 >= len(mul):
            continue
        prev = next((q for q in reversed(mul[:i]) if q['chars']), None)
        nxt = mul[i + 1]
        if _can_rejoin(prev, nxt):
            prev['chars'] += nxt['chars']
            prev['text'] = ''.join(c['c'] for c in prev['chars'])
            prev['bbox'] = (prev['bbox'][0], min(prev['bbox'][1], nxt['bbox'][1]), nxt['bbox'][2],
                            max(prev['bbox'][3], nxt['bbox'][3]))
            nxt['chars'], nxt['text'] = [], ''


def fix_accents(raw):
    """Hungarian text fonts draw the accents as separate zero-width glyphs (own span, right before the
    letter they belong to), and the letter is often preceded by a space that overlaps it. Merge the
    accent into the letter and drop the positioning spaces. Works in place on a rawdict page."""
    spans = _raw_spans(raw)
    flat = [(sp, c) for sp in spans if 'Mulberry' in sp['font'] or 'Knoll' in sp['font']
            for c in sp['chars']]   # (span, char) in stream order, text fonts only
    drop = _merge_accents(flat)
    _drop_positioning_spaces(flat, drop)
    _strip_dropped(spans, drop)
    _rejoin_mulberry(spans)
    return raw


def merge_text_runs(words):
    """Words of one printed phrase that sit in different spans ('1.' 'versszak') are one text: the next word on the
    same baseline, in the same font, closer than a word space (they may overlap a little: a trailing space that covers an
    accent)."""
    out = []
    for w in words:
        o = out[-1] if out else None
        if o is not None and o.font == w.font and abs(o.size - w.size) < 0.05 and abs(o.y - w.y) < 0.6 \
                and -0.5 * w.size < w.x0 - o.x1 < 0.6 * w.size:
            out[-1] = Word(o.text + ' ' + w.text, o.x0, w.x1, o.y, o.font, o.size)
        else:
            out.append(w)
    return out


def dedupe_words(words):
    """Some chord symbols are printed twice on top of each other; keep one of them."""
    out = []
    for w in words:
        if not any(w.text == o.text and abs(w.x0 - o.x0) < 1.5 and abs(w.y - o.y) < 1.5 for o in out):
            out.append(w)
    return out


def merge_touching(words):
    """Pieces of one syllable that sit in different spans touch each other when a letter carries an accent
    (the piece starting with the accented letter belongs to the previous one)."""
    out = []
    for w in sorted(words, key=lambda w: (round(w.y), w.x0)):
        if out and abs(out[-1].y - w.y) < 0.6 and out[-1].font == w.font and w.x0 - out[-1].x1 < 0.8 \
                and not w.text[0].isascii():
            o = out[-1]
            out[-1] = Word(o.text + w.text, o.x0, max(o.x1, w.x1), o.y, o.font, o.size)
        else:
            out.append(w)
    return out


# Confirmed PDF-source typos: at these two exact (1-based page number,
# as Page.pno stores it - see main()'s `Page(doc[pno], pno + 1)` - lyric word) spots, the raw PDF text
# layer itself has a capital 'I' where a lowercase 'l' belongs - confirmed by dumping the raw rawdict
# char code (literally chr(0x49), not a font/cmap misread), and NOT a systematic font issue (a
# corpus-wide scan found every other capital-I lyric word in the book is a genuinely capitalized word,
# 'Isten'/'Itt'/'Ily'/...). Scoped to the page AND the exact text so this can never misfire on one of
# those legitimate words.
LYRIC_TYPOS = {(14, 'Ie'): 'le', (241, 'Iát'): 'lát'}
# the same two typos for a source without PDF page numbers (the jwpub SVGs, see svg_score.py): (song number, word)
LYRIC_TYPOS_BY_SONG = {(5, 'Ie'): 'le', (127, 'Iát'): 'lát'}


def fix_lyric_typos(words, pno, song=None):
    for w in words:
        fix = LYRIC_TYPOS.get((pno, w.text)) or LYRIC_TYPOS_BY_SONG.get((song, w.text))
        if fix:
            w.text = fix
    return words


def set_german_note_names(flag):
    """Set whether the chord symbols use German/Hungarian note names (read by norm_chord_text)."""
    global GERMAN_NOTE_NAMES
    GERMAN_NOTE_NAMES = flag
