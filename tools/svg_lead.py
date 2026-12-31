"""Glyph catalogue of the lead sheets (songs 152-164) of the jwpub SVGs.

The lead sheets are set in other fonts than songs 1-151, so the hash dictionary of `svg_score.py` knows none of their
outlines. The same letter also exists in many sizes (the engraver scales a line a little), and every size is another
outline. Here the outlines are therefore clustered by their SHAPE, independent of the scale: the path is normalised by the
larger side of its bounding box and two outlines with the same command sequence and control points that differ by less
than `TOL` are one cluster. The scale of a member (its bounding box over the one of the cluster's reference) is the font
size relative to the reference.
"""
import collections
import json
import operator
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import svg_score as ss
from sjjrs import config, sourcecache          # noqa: E402  (tools/ is on sys.path by the time svg_score is imported)

TOL = 0.02                 # max difference of a normalised control point inside a cluster
TOL_BOX = 0.06             # ... of the box's position against the glyph's origin over its extent (a half rest sits above its
                           # origin, a whole rest below it: the same rectangle)
RES = 64                   # side of the bitmaps that outlines are compared by


def read_shapes(text):
    """{symbol id: {'hash', 'd'}} and the uses [(hash, x, y)] of one SVG (a symbol without an outline is a space)."""
    root = ET.fromstring(text)
    shapes = {}
    for s in root.iter(ss.NS + 'symbol'):
        p = s.find(ss.NS + 'path')
        if p is not None and p.get('d'):
            shapes[s.get('id')] = p.get('d')
    uses = []
    for el in root.iter(ss.NS + 'use'):
        d = shapes.get(el.get(ss.XLINK, '')[1:])
        if d:
            uses.append((ss.shape_hash(d), float(el.get('x', 0)), float(el.get('y', 0))))
    return {ss.shape_hash(d): d for d in shapes.values()}, uses


def points(d):
    """All control points of an outline, in order, with the command letters: (signature, [(x, y)])."""
    sig, pts = [], []
    for c in ss.parse_path(d):
        sig.append(c[0])
        pts.extend(c[1:])
    return ''.join(sig), pts


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def normalise(d):
    """(signature, normalised points, (x0, y0, x1, y1), extent): points relative to the box's lower left corner over
    the larger side of the box, so the same shape at another size gives the same numbers."""
    sig, pts = points(d)
    x0, y0, x1, y1 = bbox(pts)
    ext = max(x1 - x0, y1 - y0) or 1.0
    return sig, [((x - x0) / ext, (y - y0) / ext) for x, y in pts], (x0, y0, x1, y1), ext


def same_shape(a, b, tol=TOL):
    if a[0] != b[0] or any(abs(p / a[3] - q / b[3]) > TOL_BOX for p, q in zip(a[2], b[2])):
        return False
    return all(abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol for p, q in zip(a[1], b[1]))


def cluster(shapes):
    """Groups {hash: d} into clusters of one shape: [[hash, ...]] with the largest member first (the most precise
    outline). Shapes are first bucketed by command signature, then compared pairwise with the cluster head."""
    norm = {h: normalise(d) for h, d in shapes.items()}
    buckets = collections.defaultdict(list)
    for h, n in norm.items():
        buckets[n[0]].append(h)
    out = []
    for hs in buckets.values():
        hs.sort(key=lambda h: -norm[h][3])
        groups = []
        for h in hs:
            for g in groups:
                if same_shape(norm[g[0]], norm[h]):
                    g.append(h)
                    break
            else:
                groups.append([h])
        out.extend(groups)
    return out


def staff_bands(parsed):
    """The staves of a parsed SVG (`svg_score.parse_svg`): [(top line y, bottom line y, x0, x1)] for every run of five
    long horizontal lines of equal spacing."""
    hl = []
    for p in parsed['paths']:
        pts = [c[1] for c in p['cmds'] if c[0] in 'ML']
        if len(pts) == 2 and abs(pts[0][1] - pts[1][1]) < 0.01 and abs(pts[1][0] - pts[0][0]) > 100:
            hl.append((pts[0][1], min(pts[0][0], pts[1][0]), max(pts[0][0], pts[1][0])))
    hl.sort()
    out = []
    for i in range(len(hl) - 4):
        run = hl[i:i + 5]
        sp = [run[k + 1][0] - run[k][0] for k in range(4)]
        if 2.5 < sp[0] < 6 and all(abs(v - sp[0]) < 0.3 for v in sp) and all(abs(r[1] - run[0][1]) < 2 for r in run):
            out.append((run[0][0], run[4][0], run[0][1], run[0][2]))
    return out


def in_staff(bands, x, y):
    """True if (x, y) lies inside a staff (its five lines and half a space around them)."""
    return any(t - 2 <= y <= b + 2 and x0 - 4 <= x <= x1 + 4 for t, b, x0, x1 in bands)


def build_catalogue(jwpubs, numbers=range(152, 165)):
    """The shapes of the songs `numbers` in the jwpubs {lang: path}, clustered over all languages together (the editions
    share their fonts, so a hash is the same glyph in every language): {'shapes': {hash: d},
    'uses': {hash: [[lang, song, x, y]]}, 'clusters': [{'members': [hash], 'uses': n}], 'bands': {(lang, song): staves}}."""
    shapes, uses, bands = {}, collections.defaultdict(list), {}
    for lang, path in jwpubs.items():
        svgs = ss.jwpub_svgs(path)
        for n in numbers:
            sh, us = read_shapes(svgs[n])
            shapes.update(sh)
            bands[(lang, n)] = staff_bands(ss.parse_svg(svgs[n]))
            for h, x, y in us:
                uses[h].append([lang, n, x, y])
    return {'shapes': shapes, 'uses': dict(uses), 'bands': bands,
            'clusters': [{'members': g, 'uses': sum(len(uses[h]) for h in g)} for g in cluster(shapes)]}


# ------------------------------------------------------------------------------------------------ text labels

# the fonts are the ones installed in Windows; under WSL (tests/run_mutation.sh, the coverage run) the same folder is mounted
FONT_DIR = Path('C:/Windows/Fonts') if os.name == 'nt' else Path('/mnt/c/Windows/Fonts')
# the candidate fonts of the lyrics (Carlito = Calibri metrics) and of the chords, titles and references (Liberation Serif = Times,
# Caladea = Cambria)
FONTS = {'Carlito': 'Carlito-Regular.ttf', 'Carlito-Italic': 'Carlito-Italic.ttf', 'Carlito-Bold': 'Carlito-Bold.ttf',
         'Carlito-BoldItalic': 'Carlito-BoldItalic.ttf', 'Serif': 'LiberationSerif-Regular.ttf',
         'Serif-Italic': 'LiberationSerif-Italic.ttf', 'Serif-Bold': 'LiberationSerif-Bold.ttf',
         'Serif-BoldItalic': 'LiberationSerif-BoldItalic.ttf', 'Caladea': 'Caladea-Regular.ttf',
         'Caladea-Italic': 'Caladea-Italic.ttf', 'Caladea-Bold': 'Caladea-Bold.ttf', 'Caladea-BoldItalic': 'Caladea-BoldItalic.ttf'}
CHARS = ('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789áéíóöőúüűÁÉÍÓÖŐÚÜŰäßÄ'
         '.,;:!?()-–—/#\'"„“”’‘')
EM = 256                   # pixel size the font glyphs are rendered at


def raster_outline(d, res=RES):
    """A bitmap (res x res, the larger side of the outline's box = res - 8) of an SVG outline: every subpath is filled and
    the fills are xor-ed, so holes (o, e, 4) stay open. Returns (bitmap, aspect = width / height)."""
    import numpy as np
    from PIL import Image, ImageDraw
    _, pts = points(d)
    x0, y0, x1, y1 = bbox(pts)
    ext = max(x1 - x0, y1 - y0) or 1.0
    k = (res - 8) / ext
    polys, cur, last = [], [], None
    for c in ss.parse_path(d):
        if c[0] == 'M':
            if len(cur) > 2:
                polys.append(cur)
            cur = [c[1]]
            last = c[1]
        elif c[0] == 'L':
            cur.append(c[1])
            last = c[1]
        elif c[0] == 'C':
            p0, p1, p2, p3 = last, c[1], c[2], c[3]
            for i in range(1, 9):
                t = i / 8
                u = 1 - t
                cur.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
            last = p3
    if len(cur) > 2:
        polys.append(cur)
    out = np.zeros((res, res), bool)
    for poly in polys:
        im = Image.new('1', (res, res), 0)
        ImageDraw.Draw(im).polygon([(4 + (x - x0) * k, 4 + (y - y0) * k) for x, y in poly], fill=1)
        out ^= np.asarray(im, bool)
    return out, (x1 - x0) / ((y1 - y0) or 1.0)


def raster_char(font_file, ch, res=RES):
    """The same kind of bitmap for a character of a TrueType font, with (aspect, advance / em, box of the ink in em units
    relative to the origin: (x0, y0, x1, y1) with y down)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(str(font_file), EM)
    box = f.getbbox(ch, anchor='ls')          # relative to the baseline origin, y down
    w, h = box[2] - box[0], box[3] - box[1]
    if w <= 0 or h <= 0:
        return None
    im = Image.new('L', (w + 2, h + 2), 0)
    ImageDraw.Draw(im).text((1 - box[0], 1 - box[1]), ch, font=f, fill=255, anchor='ls')
    a = np.asarray(im) > 127
    ys, xs = np.nonzero(a)
    ox, oy = 1 - box[0], 1 - box[1]                 # the origin in the image
    ink = (xs.min() - ox, ys.min() - oy, xs.max() + 1 - ox, ys.max() + 1 - oy)
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = (res - 8) / max(a.shape)
    sc = Image.fromarray((a * 255).astype('uint8')).resize((max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), Image.LANCZOS)
    out = np.zeros((res, res), bool)
    arr = np.asarray(sc) > 127
    out[4:4 + arr.shape[0], 4:4 + arr.shape[1]] = arr
    return out, a.shape[1] / a.shape[0], f.getlength(ch) / EM, tuple(v / EM for v in ink)


def components(bitmap):
    """Number of connected ink areas of a bitmap (i, j, !, :, ? have two)."""
    from scipy import ndimage
    return int(ndimage.label(bitmap)[1])


def iou(a, b):
    import numpy as np
    u = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / u) if u else 0.0


# ------------------------------------------------------------------------- labels from the text of the jwpub

SKIP_GLYPH = 0.7           # alignment cost of a glyph that has no letter in the text (a hyphen, a comma)
SKIP_LETTER = 1.2          # ... of a letter of the text that has no glyph
UNKNOWN = 0.5              # ... of pairing a glyph with a letter when nothing is known about the glyph


def rows(uses, min_glyphs=6):
    """The glyphs of every text row: {(lang, song, y): [hash by x]} for rows with at least `min_glyphs` glyphs (a baseline
    is shared by the glyphs of a line, the music glyphs sit on other y values)."""
    out = collections.defaultdict(list)
    for h, us in uses.items():
        for lang, song, x, y in us:
            out[(lang, song, round(y, 1))].append((x, h))
    return {k: [h for x, h in sorted(v)] for k, v in out.items() if len(v) >= min_glyphs}


def align(seq, text, cost):
    """Aligns the glyph sequence `seq` (cluster numbers) to a stretch of `text`: every glyph is paired with a letter or
    skipped, the stretch of the text is free. `cost(cluster)` gives an array over the characters of `text` (0 = may be this
    letter, 1 = is not). Returns (cost, [(glyph index, text index)])."""
    import numpy as np
    n, m = len(seq), len(text)
    j = np.arange(m + 1)
    D = np.zeros((n + 1, m + 1))
    C1 = np.zeros((n + 1, m + 1))
    C2 = np.zeros((n + 1, m + 1))
    D[0] = 0.0
    for i in range(1, n + 1):
        c1 = np.full(m + 1, np.inf)
        c1[1:] = D[i - 1, :-1] + cost(seq[i - 1])
        c2 = D[i - 1] + SKIP_GLYPH
        e = np.minimum(c1, c2)
        D[i] = np.minimum.accumulate(e - SKIP_LETTER * j) + SKIP_LETTER * j
        C1[i], C2[i] = c1, c2
    jj = int(np.argmin(D[n]))
    total = float(D[n, jj])
    pairs, i = [], n
    while i > 0:
        if jj > 0 and abs(D[i, jj] - C1[i, jj]) < 1e-9:
            pairs.append((i - 1, jj - 1))
            i, jj = i - 1, jj - 1
        elif abs(D[i, jj] - C2[i, jj]) < 1e-9:
            i -= 1
        else:
            jj -= 1
    return total, pairs[::-1]


def candidates(fonts=None, chars=None):
    """The rasterised characters of the candidate fonts: [(font, char, (bitmap, aspect, advance, box, ink areas))]."""
    out = []
    for name, f in (fonts or FONTS).items():
        for ch in (chars or CHARS):
            r = raster_char(FONT_DIR / f, ch)
            if r:
                out.append((name, ch, r + (components(r[0]),)))
    return out


def guess_clusters(cat, cands, top=6):
    """The best raster matches of the head outline of every cluster: [[(iou, font, char)] best first]."""
    out = []
    for cl in cat['clusters']:
        bm, asp = raster_outline(cat['shapes'][cl['members'][0]])
        parts = components(bm)
        sc = sorted(((iou(bm, b), name, ch) for name, ch, (b, a, adv, box, n) in cands
                     if (abs(asp - a) / max(asp, a) <= 0.35 or abs(asp - a) < 0.1) and n == parts), reverse=True)
        out.append(sc[:top])
    return out


MIN_VOTES = 2              # rows that must agree on a glyph's character
TEXT_MARKS = '.,;:!?()„“”’‘—–&'     # punctuation that has a glyph of its own in the lyrics (a hyphen divides syllables: none)


# the words of the directions inside the music (verse labels, the refrain, the capo): not in the jwpub's paragraphs
DIRECTIONS = {
    'H': 'Refrén Átvezetés 1. versszak 2. versszak 3. versszak 1. és 2. versszak Kápó a 1. érintőn Kápó a 2. érintőn '
         'Kápó a 3. érintőn Kápó az 5. érintőn Kápó a 4. érintőn',
    'E': 'Refrain Chorus Bridge Verse 1 Verse 2 Verse 3 Verses 1 & 2 Capo fret 1 Capo fret 2 Capo fret 3 Capo fret 4 Capo fret 5',
    'X': 'Refrain Chorus Bridge 1. Strophe 2. Strophe 3. Strophe 1. und 2. Strophe Kapo 1. Bund Kapo 2. Bund Kapo 3. Bund '
         'Kapo 4. Bund Kapo 5. Bund',
}


def _text_root(path):
    """The downloads root (data/) of a jwpub path data/jwpub/sjj_<lang>.jwpub."""
    return Path(path).parent.parent


def song_texts(jwpubs, numbers=range(152, 165), data=None):
    """{(lang, song): {'lyric': text, 'serif': text}}: the letters of the lyrics (the sans serif rows), and the song number
    with the title and the scripture reference (the serif rows: '#'-separated). The paragraphs come from the cached web
    text (webtext.load, under `data`, default the root of the jwpub paths), the titles from the jwpub's Document table."""
    import sqlite3
    from sjjrs import jwpub_align as ja, webtext
    out = {}
    for lang, path in jwpubs.items():
        root = data or _text_root(path)
        con = sqlite3.connect(str(ja.extract_db(path)))
        con.text_factory = lambda b: b.decode(errors='replace')
        for n in numbers:
            t = webtext.load(root, lang, n)
            if not t:
                con.close()
                raise FileNotFoundError(f'no web text of song {n} ({lang}); run: python tools/make_all.py {n} '
                                        f'--lang {lang} --from-step text --to-step text')
            title = con.execute('select Title from Document where ChapterNumber=?', (n,)).fetchone()[0]
            lyr = ''.join(ch for k, v in t.items() if k > 3 for ch in v if ch.isalnum() or ch in TEXT_MARKS)
            head = str(n) + ''.join(ch for ch in title if ch.isalnum())
            ref = ''.join(ch for ch in t.get(3, '') if ch.isalnum())
            words = ''.join(ch for ch in DIRECTIONS[lang] if ch.isalnum() or ch in TEXT_MARKS)
            out[(lang, n)] = {'lyric': f'{lyr}#{words}#', 'serif': f'{head}#{ref}#{words}#'}
        con.close()
    return out


def family(name):
    """'sans' for the lyric font (Carlito), 'serif' for the others of the candidate fonts."""
    return 'sans' if name.startswith('Carlito') else 'serif'


MARKS = ".,;:!?()-–—/'\"„“”’‘"
MARK_IOU = 0.85            # a glyph that looks like punctuation this well is labelled by its look alone


def is_mark(guess):
    """True if the best raster guess of a cluster is a punctuation mark that fits well."""
    return bool(guess) and guess[0][0] >= MARK_IOU and guess[0][2] in MARKS


def _row_votes(hs, full, h2c, prior, label, max_cost, votes):
    """Lines the glyph clusters `hs` of one row up with its text `full`; when the alignment is cheap enough every glyph
    votes for its character in `votes` and True is returned."""
    import numpy as np
    low = full.lower()
    arr = np.array(list(low))
    cache = {}

    def cost(cl):
        if cl not in cache:
            ref = {label[cl]} if cl in label else prior.get(cl)
            cache[cl] = np.full(len(arr), UNKNOWN) if ref is None else np.where(np.isin(arr, list(ref)), 0.0, 1.0)
        return cache[cl]
    seq = [h2c[h] for h in hs]
    total, pairs = align(seq, low, cost)
    if total / len(seq) >= max_cost:
        return False
    for gi, pj in pairs:
        votes[hs[gi]][full[pj]] += 1
    return True


def _top(counter):
    """(character, votes) of the most voted character of `counter` (the first counted one on a tie, as most_common(1))."""
    return max(counter.items(), key=operator.itemgetter(1))


def _labels_from_votes(votes, h2c, min_votes):
    """{cluster: lower-case character} of the characters that got at least `min_votes` votes."""
    per = collections.defaultdict(collections.Counter)
    for h, c in votes.items():
        for ch, k in c.items():
            per[h2c[h]][ch.lower()] += k
    return {cl: _top(c)[0] for cl, c in per.items() if _top(c)[1] >= min_votes}


def read_labels(cat, texts, guesses, rounds=4, max_cost=0.3, min_votes=MIN_VOTES, log=print):
    """Labels the clusters of text from the text of the jwpub: a row of glyphs that lines up with the text (the raster
    guesses are the first idea of what a glyph is, later the labels found so far) votes for its glyphs; returns
    {hash: Counter of characters} (with case) and {cluster: lower-case character}. The sans serif rows are lined up with the
    lyrics, the serif ones (chords, title, reference) with the title and the reference."""
    h2c = {h: i for i, c in enumerate(cat['clusters']) for h in c['members']}
    prior = {i: {c.lower() for v, f, c in g if v >= g[0][0] - 0.18} for i, g in enumerate(guesses) if g}
    rws = rows(cat['uses'])
    label, votes = {}, {}
    for r in range(rounds):
        votes = collections.defaultdict(collections.Counter)
        ok = 0
        for (lang, n, y), hs in sorted(rws.items()):
            fam = collections.Counter(family(guesses[h2c[h]][0][1]) for h in hs if guesses[h2c[h]])
            full = texts[(lang, n)]['lyric' if fam['sans'] >= fam['serif'] else 'serif']
            ok += _row_votes(hs, full, h2c, prior, label, max_cost, votes)
        label = _labels_from_votes(votes, h2c, min_votes)
        log(f'round {r}: {ok} of {len(rws)} rows lined up, {len(label)} clusters labelled')
    return dict(votes), label


LABELS_PATH = Path(__file__).resolve().parent / 'svg_lead_labels.json'
DATA = Path(__file__).resolve().parent.parent / 'data'
GUESS_MIN = 0.55           # raster match accepted as a label for a glyph that the text did not label


def catalogue_path(data=None):
    """Where the learned glyph catalogue of the current program version lives (data/V<version>/svg_glyphs_lead.json)."""
    return config.gen_dir({'data_dir': str(data or DATA)}) / 'svg_glyphs_lead.json'


def _catalogue_sources(jwpubs, labels_path, numbers=range(152, 165)):
    sources = {f'jwpub/sjj_{lang}.jwpub': Path(p) for lang, p in jwpubs.items() if Path(p).exists()}
    from sjjrs import webtext          # the cached page texts feed the labels: a refetched page invalidates the catalogue
    for lang, p in jwpubs.items():
        for n in numbers:
            tp = webtext.cache_path(_text_root(p), lang, n)
            if tp.exists():
                sources[f'text/{tp.name}'] = tp
    if Path(labels_path).exists():
        sources['svg_lead_labels.json'] = Path(labels_path)
    return sources


def catalogue_fresh(jwpubs, labels_path=LABELS_PATH, data=None, out=None):
    """Whether the learned glyph catalogue at `out` (default catalogue_path(data)) already matches the current
    jwpub files of `jwpubs` and the hand labels, so learn() does not need to run again."""
    return sourcecache.fresh(Path(out) if out else catalogue_path(data), _catalogue_sources(jwpubs, labels_path))


def resolve_hand(cat, h, entry, box):
    """Hand labels that depend on where a glyph is used: the round dot is an augmentation dot inside a staff and a full stop
    in a text; the quotes of one outline are low (opening, below the baseline) or high (closing)."""
    if entry['char'] == '™':
        inside = sum(in_staff(cat['bands'][(lang, n)], x, y) for lang, n, x, y in cat['uses'][h])
        if inside * 2 < len(cat['uses'][h]):
            return {'kind': 'text', 'char': '.'}
    if entry['char'] in '„”':
        return {'char': '„' if box[3] > 0 else '”'}
    return {}


def _label_entry(cat, h, i, g, box, votes, clusters, hand):
    """The label of shape `h` (cluster `i`, raster guess `g`) in the order described at `assemble`, or None."""
    if h in hand:
        entry = {'kind': hand[h][0], 'char': hand[h][1], 'src': 'hand'}
        entry.update(resolve_hand(cat, h, entry, box))
        return entry
    if is_mark(g):
        return {'kind': 'text', 'char': g[0][2], 'src': 'guess'}
    if h in votes and _top(votes[h])[1] >= max(MIN_VOTES, 0.8 * sum(votes[h].values())):
        return {'kind': 'text', 'char': _top(votes[h])[0], 'src': 'text'}
    if i in clusters:
        low = clusters[i]
        ch = next((c for v, f, c in g if c.lower() == low), low)
        return {'kind': 'text', 'char': ch, 'src': 'text'}
    if g and g[0][0] >= GUESS_MIN:
        return {'kind': 'text', 'char': g[0][2], 'src': 'guess'}
    return None


def _set_font(cat, h, entry, ext, best):
    """Sets the font and size of a text `entry` from the font candidate whose raster fits the shape best."""
    bm, _ = raster_outline(cat['shapes'][h])
    fonts = sorted(((iou(bm, b), name, box2) for name, b, a, box2 in best.get(entry['char'], [])), reverse=True)
    if fonts:
        ink = max(fonts[0][2][2] - fonts[0][2][0], fonts[0][2][3] - fonts[0][2][1])
        entry['font'], entry['size'] = fonts[0][1], round(ext / ink, 3) if ink else None


def assemble(cat, guesses, votes, clusters, hand, cands):
    """{hash: {'kind', 'char', 'src', 'font', 'size', 'box'}} for every shape of the catalogue. A label comes (in this order)
    from `hand` ({hash: [kind, char]}), from the text alignment (`votes` per hash, `clusters` per cluster) or from the raster
    guess; a shape without any stays out and is reported by the caller."""
    best = {}
    for name, ch, (b, a, adv, box, n) in cands:
        best.setdefault(ch, []).append((name, b, a, box))
    out = {}
    for i, cl in enumerate(cat['clusters']):
        g = guesses[i]
        for h in cl['members']:
            _, _, box, ext = normalise(cat['shapes'][h])
            entry = _label_entry(cat, h, i, g, box, votes, clusters, hand)
            if entry is None:
                continue
            entry['box'] = [round(v, 4) for v in box]
            entry['ext'] = round(ext, 4)
            entry['font'], entry['size'] = None, None
            if entry['kind'] != 'music':
                _set_font(cat, h, entry, ext, best)
            out[h] = entry
    return out


SCALE_PAIRS = 'cosuvwxz'    # letters whose capital is the small letter in a larger size
CAP_RATIO = 0.555           # glyph height over the font size that divides small (x-height 0.47) from capital (0.65)


def _row_sizes(cat, dic):
    """{(lang, song, rounded y): [font sizes]} of the reliably labelled glyphs (not scale pairs) of each text row."""
    rowsize = collections.defaultdict(list)
    for h, e in dic.items():
        if e['src'] != 'guess' and e['size'] and e['kind'] == 'text' and e['char'].lower() not in SCALE_PAIRS:
            for lang, n, x, y in cat['uses'][h]:
                rowsize[(lang, n, round(y, 1))].append(e['size'])
    return rowsize


def fix_case(cat, dic):
    """A letter that was labelled without a vote of its own (from its cluster or from the raster guess) may have the wrong
    case when its capital has the shape of its small letter ('o' and 'O', 'z' and 'Z'): the two differ only in size. It is
    capital if it is taller than `CAP_RATIO` of the font size of the other glyphs of the rows it is used in."""
    import statistics
    rowsize = _row_sizes(cat, dic)
    for h, e in dic.items():
        ch = e['char']
        if e['src'] == 'hand' or e['kind'] != 'text' or ch.lower() not in SCALE_PAIRS:
            continue
        near = [v for lang, n, x, y in cat['uses'][h] for v in rowsize.get((lang, n, round(y, 1)), [])]
        if not near:
            continue
        height = -e['box'][1] if e['box'][1] < 0 else e['ext']
        e['char'] = ch.upper() if height / statistics.median(near) > CAP_RATIO else ch.lower()


def fix_digit_one(cat, dic):
    """The digit 1 of the verse numbers ('1.') and the capital I of a serif face have one shape: an 'I' that stands right
    before a full stop in most of its uses is a '1'."""
    dots = collections.defaultdict(list)
    for h, e in dic.items():
        if e['kind'] == 'text' and e['char'] == '.':
            for lang, n, x, y in cat['uses'][h]:
                dots[(lang, n, round(y))].append(x)
    for h, e in dic.items():
        if e['src'] == 'hand' or e['kind'] != 'text' or e['char'] not in 'Il' or not (e['font'] or '').startswith(('Serif', 'Caladea')):
            continue
        us = cat['uses'][h]
        before = sum(any(0 < dx - x < e['ext'] * 1.2 for dx in dots[(lang, n, round(y))]) for lang, n, x, y in us)
        if before * 2 > len(us):
            e['char'] = '1'


_UNSET = object()


def learn(jwpubs, labels_path=LABELS_PATH, out=_UNSET, numbers=range(152, 165), log=print):
    """Builds the glyph catalogue of the lead sheets and writes it to `out` (default catalogue_path(); an
    explicit out=None writes nothing), stamped with the hash of the files it was learned from (see
    catalogue_fresh); returns it (hash -> entry) and the list of hashes that stay unknown."""
    if out is _UNSET:
        out = catalogue_path()
    elif out:
        out = Path(out)
    cat = build_catalogue(jwpubs, numbers)
    log(f'{len(cat["shapes"])} shapes in {len(cat["clusters"])} clusters')
    cands = candidates()
    guesses = guess_clusters(cat, cands)
    texts = song_texts(jwpubs, numbers)
    votes, clusters = read_labels(cat, texts, guesses, log=log)
    hand = json.loads(Path(labels_path).read_text(encoding='utf-8')) if Path(labels_path).exists() else {}
    dic = assemble(cat, guesses, votes, clusters, hand, cands)
    fix_case(cat, dic)
    fix_digit_one(cat, dic)
    unknown = [h for h in cat['shapes'] if h not in dic]
    log(f'{len(dic)} shapes labelled, {len(unknown)} unknown ({sum(len(cat["uses"][h]) for h in unknown)} of '
        f'{sum(len(u) for u in cat["uses"].values())} glyphs)')
    if out:
        sourcecache.write(out, dic, _catalogue_sources(jwpubs, labels_path))
    return dic, unknown, cat


if __name__ == '__main__':
    data = Path(__file__).resolve().parent.parent / 'data' / 'jwpub'
    learn({lang: data / f'sjj_{lang}.jwpub' for lang in 'HEX'})
