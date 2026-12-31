"""Reads the sheet-music SVGs of a .jwpub (one SVG per song, the same page graphics as the printed book) into the
objects `sjj_extract` works on, so that the PDF extractor can be reused. The SVGs are produced from the PDF pages:
every glyph is an outline `<symbol>` placed by `<use x= y=>`, so a glyph is known only by the shape of its outline.
`svg_glyphs.json` (not committed: it holds glyph data of the books' fonts), under the current program version's
generated-files directory (see dict_path/sjjrs.config.gen_dir), maps the shape hash of an outline to its font,
character and advance box; it is learned from the printed PDF pages (`--learn`), where the same glyphs sit at
known positions, and then applies to songs that exist only in the jwpub.
"""
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import config, sourcecache  # noqa: E402

NS = '{http://www.w3.org/2000/svg}'
XLINK = '{http://www.w3.org/1999/xlink}href'
NUM = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
CMD = re.compile(r'([MLCZHVmlczhv])([^MLCZHVmlczhv]*)')


def shape_hash(d):
    """Identity of a glyph outline: the path data as exported (the same glyph at the same size is exported with
    identical text in every file)."""
    return hashlib.md5(d.encode('utf-8')).hexdigest()[:12]


def _pairs(v, start=0):
    return [(v[i], v[i + 1]) for i in range(start, len(v), 2)]


def _path_cmd(cmd, v):
    """The subpath entries of one path command with its numbers v."""
    if cmd == 'M':
        return [('M', (v[0], v[1]))] + [('L', p) for p in _pairs(v, 2)]
    if cmd == 'L':
        return [('L', p) for p in _pairs(v)]
    if cmd == 'C':
        return [('C', (v[i], v[i + 1]), (v[i + 2], v[i + 3]), (v[i + 4], v[i + 5])) for i in range(0, len(v), 6)]
    if cmd == 'Z':
        return [('Z',)]
    raise ValueError(f'unsupported path command {cmd!r}')


def parse_path(d):
    """Absolute subpaths of an SVG path (M, L, C, Z only, as the export writes): a list of
    ('M', (x, y)), ('L', (x, y)), ('C', (x1, y1), (x2, y2), (x3, y3)), ('Z',)."""
    out = []
    for cmd, args in CMD.findall(d):
        out.extend(_path_cmd(cmd, [float(t) for t in NUM.findall(args)]))
    return out


def parse_matrix(t):
    if not t:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    m = re.match(r'\s*matrix\(([^)]*)\)', t)
    if m:
        a = [float(x) for x in NUM.findall(m.group(1))]
        return tuple(a)
    m = re.match(r'\s*translate\(([^)]*)\)', t)
    if m:
        a = [float(x) for x in NUM.findall(m.group(1))]
        return (1.0, 0.0, 0.0, 1.0, a[0], a[1] if len(a) > 1 else 0.0)
    raise ValueError(f'unsupported transform {t!r}')


def apply(m, p):
    a, b, c, d, e, f = m
    return (a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f)


def parse_styles(root):
    """CSS classes of the <style> block: name -> {property: value}."""
    css = {}
    for st in root.iter(NS + 'style'):
        for name, body in re.findall(r'\.(\w+)\{([^}]*)\}', st.text or ''):
            css[name] = props = {}
            for decl in body.split(';'):
                if ':' in decl:
                    key, value = decl.split(':', 1)
                    props[key] = value
    return css


def _symbol_hashes(root):
    syms = {}
    for s in root.iter(NS + 'symbol'):
        p = s.find(NS + 'path')
        syms[s.get('id')] = shape_hash(p.get('d')) if p is not None and p.get('d') else None       # no outline: a space
    return syms


def _path_element(el, css):
    """The path dict of one <path> element."""
    st = dict(css.get(el.get('class'), {}))
    if el.get('style'):
        st.update(p.split(':', 1) for p in el.get('style').split(';') if ':' in p)
    m = parse_matrix(el.get('transform'))
    if abs(m[0] - 0.998) < 0.0006 and abs(m[3] + 0.998) < 0.0006:
        m = (SX, m[1], m[2], -SY, m[4], m[5])        # the export prints the scale as .998, rounded to 3 places
    cmds = [(c[0],) + tuple(apply(m, p) for p in c[1:]) for c in parse_path(el.get('d'))]
    fill = st.get('fill') != 'none'            # no fill attribute: SVG's default black
    stroke = 'stroke' in st
    return {'cmds': cmds, 'fill': fill, 'stroke': stroke,
            'width': float(st.get('stroke-width', 0)) * abs(m[0]) if stroke else 0.0}


def parse_svg(text):
    """The graphics of one SVG: {'size': (w, h), 'glyphs': [(hash, x, y)], 'paths': [dict]} in document order.
    A path dict has 'cmds' (absolute, transformed), 'fill' and 'stroke' (bool) and 'width' (stroke width)."""
    root = ET.fromstring(text)
    css = parse_styles(root)
    syms = _symbol_hashes(root)
    vb = [float(x) for x in root.get('viewBox').split()]
    glyphs, paths = [], []
    for el in root.iter():
        tag = el.tag.replace(NS, '')
        if tag == 'use':
            h = syms.get(el.get(XLINK, '')[1:])
            if h:
                glyphs.append((h, float(el.get('x', 0)), float(el.get('y', 0))))
        elif tag == 'path' and el.get('d') and not _in_defs(el, root):
            paths.append(_path_element(el, css))
    return {'size': (vb[2], vb[3]), 'glyphs': glyphs, 'paths': paths}


_DEFS = {}


def _in_defs(el, root):
    """True for the outline paths inside <symbol> / <clipPath> (they are not drawn at their own coordinates)."""
    if not _DEFS or _DEFS.get('root') is not root:
        _DEFS.clear()
        _DEFS['root'] = root
        ids = set()
        for t in (NS + 'defs', NS + 'clipPath', NS + 'symbol'):
            for e in root.iter(t):
                for p in e.iter(NS + 'path'):
                    ids.add(id(p))
        _DEFS['ids'] = ids
    return id(el) in _DEFS['ids']


# ------------------------------------------------------------------------------------------------ learning

SX, SY = 0.99827, 0.998157   # the SVG is the PDF page scaled by this (measured on the glyph origins), then shifted (the pages are cropped)


def pdf_chars(page):
    """All non-space characters of a PDF page: (font, char, size, x, y, bbox) with the origin x, y."""
    out = []
    for b in page.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                for c in s['chars']:
                    if not c['c'].isspace():
                        out.append((s['font'], c['c'], s['size'], c['origin'][0], c['origin'][1], c['bbox']))
    return out


def _vote_offset(chars, free):
    """The (tx, ty) offset of the SVG glyphs against the PDF characters (most votes), or None without any vote."""
    import collections
    votes = collections.Counter((round((gx - SX * x) * 2) / 2, round((gy - SY * y) * 2) / 2)
                                for f, ch, sz, x, y, bb in chars[::max(1, len(chars) // 60)] for h, gx, gy in free)
    return max(votes, key=votes.get) if votes else None      # the first counted one on a tie


def _nearest_glyph(grid, used, x, y, tx, ty):
    """(error, glyph) of the nearest unused glyph around the PDF origin x, y, or None."""
    px, py = SX * x + tx, SY * y + ty
    best = None
    for dx in (-2, -1, 0, 1, 2):
        for dy in (-2, -1, 0, 1, 2):
            for g in grid.get((round(SX * x) + dx, round(SY * y) + dy), []):
                e = abs(g[1] - px) + abs(g[2] - py)
                if id(g) not in used and (best is None or e < best[0]):
                    best = (e, g)
    return best


def match_page(chars, glyphs, taken=None):
    """Matches the characters of a PDF page to glyphs of the SVG (a stack of pages): finds the offset by voting,
    then pairs every character with the nearest unused glyph. Returns (offset, [(char, glyph)], misses)."""
    taken = taken if taken is not None else set()
    free = [g for g in glyphs if id(g) not in taken]
    offset = _vote_offset(chars, free)
    if offset is None:
        return None, [], len(chars)
    tx, ty = offset
    grid = {}
    for g in free:
        grid.setdefault((round(g[1] - tx), round(g[2] - ty)), []).append(g)
    pairs, miss, used = [], 0, set()
    for ch in chars:
        _, _, _, x, y, _ = ch
        best = _nearest_glyph(grid, used, x, y, tx, ty)
        if best and best[0] < 2.0:
            used.add(id(best[1]))
            pairs.append((ch, best[1]))
        else:
            miss += 1
    taken.update(used)
    return (tx, ty), pairs, miss


def font_family(name):
    """'WtKnollTextMedium01Aig44' and '...01uaaAO' are subsets of one font."""
    return re.sub(r'01[A-Za-z0-9]{1,6}$', '', name)


MARKS = {'́': '´', '̈': '¨', '̋': '˝'}       # combining marks -> the spacing accent glyphs of the text fonts


def split_accent(ch, font):
    """('o', '¨') for a precomposed ö of a text font, else None."""
    import unicodedata
    if 'Mulberry' not in font and 'Knoll' not in font:
        return None
    d = unicodedata.normalize('NFD', ch)
    return (d[0], MARKS[d[1]]) if len(d) == 2 and d[1] in MARKS else None


def _match_song_pages(song, doc, svg, dic, taken):
    """Matches the pages of one song; fills `dic` and returns the precomposed letters still to resolve."""
    composed = []
    for pno in song.pages:
        _, pairs, _ = match_page(pdf_chars(doc[pno]), svg['glyphs'], taken)
        for (f, c, sz, x, y, bb), g in pairs:
            rel = tuple(round(v, 4) for v in (bb[0] - x, bb[1] - y, bb[2] - x, bb[3] - y))
            acc = split_accent(c, f)
            if acc:
                composed.append((f, c, acc, sz, rel, g))
            else:
                dic[g[0]][(font_family(f), c, round(sz, 4), rel)] += 1
    return composed


def _resolve_accent(item, svg, taken, dic):
    """Reads a precomposed letter as base letter + the nearest unmatched accent glyph above it."""
    f, c, (base, mark), sz, rel, g = item
    near = [a for a in svg['glyphs'] if id(a) not in taken and abs(a[1] - g[1]) < 0.9 * sz * SX and 0 < g[2] - a[2] < 1.3 * sz * SY]
    acc_g = min(near, key=lambda a: abs(a[1] - g[1]) + abs(a[2] - g[2]), default=None)
    if acc_g is None:          # the letter and its accent are one outline: keep the precomposed letter
        dic[g[0]][(font_family(f), c, round(sz, 4), rel)] += 1
        return
    taken.add(id(acc_g))
    dic[g[0]][(font_family(f), base, round(sz, 4), rel)] += 1
    # the zero-width accent glyph, with the box of the accents of the PDFs of the Hungarian edition
    box = (0.0, round(-0.7227 * sz, 4), round(0.0199 * sz, 4), round(0.194 * sz, 4))
    dic[acc_g[0]][(font_family(f), mark, round(sz, 4), box)] += 1


def learn_dictionary(lang, doc, songs, svgs, dic=None, log=print):
    """Adds the glyph shapes of one edition to `dic` ({hash: Counter of (font, char, size, bbox)}) by matching the
    characters of the printed PDF pages of every song (`songs`: the `Song`s of `sjj_extract.find_songs`) to the glyphs
    of its SVG (`svgs`: {song number: svg text}). A precomposed letter of the PDF (German ö) is a letter glyph plus a raised
    accent glyph in the SVG: the letter is read as the base letter and the nearest unmatched glyph above it as the accent."""
    import collections
    dic = dic if dic is not None else collections.defaultdict(collections.Counter)
    for song in songs:
        n = song.number
        if n not in svgs:
            continue
        svg = parse_svg(svgs[n])
        taken = set()
        for item in _match_song_pages(song, doc, svg, dic, taken):
            _resolve_accent(item, svg, taken, dic)
        unused = len(svg['glyphs']) - len(taken)
        if unused:
            log(f'{lang} {n}: {unused} SVG glyphs without a PDF character (printed twice on one spot)')
    return dic


def build_dictionary(counters):
    """{hash: [font, char, size, [dx0, dy0, dx1, dy1], [other fonts]]}: the most frequent reading of every shape. A
    shape that is read as two different characters is reported by `conflicts`."""
    import collections
    out, conflicts = {}, {}
    for h, c in counters.items():
        keys = collections.Counter()
        for (f, ch, sz, bb), n in c.items():
            keys[(f, ch, round(sz, 1))] += n
        (f, ch, sz), _ = keys.most_common(1)[0]
        if len({(k[0], k[1]) for k in keys}) > 1:
            conflicts[h] = dict(keys)
        bbs = collections.Counter()
        sizes = collections.Counter()
        for (f2, c2, sz2, bb), n in c.items():
            if (f2, c2, round(sz2, 1)) == (f, ch, sz):
                bbs[bb] += n
                sizes[sz2] += n
        # the same outline is printed by another font as well (a letter of the Times / Mulberry look-alikes): the span
        # that the glyph sits in decides
        alts = sorted({k[0] for k in keys if k[1] == ch and abs(k[2] - sz) < 0.05 and k[0] != f})
        out[h] = [f, ch, sizes.most_common(1)[0][0], list(bbs.most_common(1)[0][0]), alts]
    return out, conflicts


def dict_path(data=None):
    """Where the learned glyph dictionary of the current program version lives (data/V<version>/svg_glyphs.json)."""
    return config.gen_dir({'data_dir': str(data or DATA)}) / 'svg_glyphs.json'


def load_dictionary(path=None):
    return json.loads(Path(path or dict_path()).read_text(encoding='utf-8'))


# ------------------------------------------------------------------------- a PyMuPDF-like page for sjj_extract

ACCENTS = '´¨˝'


class SvgPage:
    """Looks like the parts of `pymupdf.Page` that `sjj_extract` uses (`get_text('rawdict' | 'dict')`, `get_drawings()`)
    for one SVG: the glyph outlines are read through the dictionary, a space is inserted where the PDF text layer has
    one (a word gap in the title and the references, the space that covers an accent), and the SVG's scale is undone."""

    def __init__(self, svg, dic, number=None):
        self.number = self.song = number
        self.unknown = collections_counter()
        last, glyphs, recent = None, [], collections_deque(maxlen=60)
        for h, gx, gy in svg['glyphs']:
            key = (h, round(gx, 2), round(gy, 2))
            e = dic.get(h)
            if e is None:
                self.unknown[h] += 1
                continue
            music = e[0].startswith('Opus') and 'Chords' not in e[0]
            # MuPDF's text extraction drops a glyph that repeats the previous one on the same spot; a text printed twice
            # (two voices' 'm. d.') is dropped as well
            if key == last or (not music and any(r[0] == h and abs(r[1] - gx) < 0.05 and abs(r[2] - gy) < 0.05 for r in recent)):
                continue
            last = key
            recent.append((h, gx, gy))
            glyphs.append((e, gx / SX, gy / SY))
        self._major_seventh(glyphs)
        self.spans = self._spans(glyphs)
        self.paths = svg['paths']

    @staticmethod
    def _major_seventh(glyphs):
        """The chord font prints 'ma' as the glyphs 'Œ' '„' and a minor 'm' as '‹': the two 'm' have one outline, but a
        'm' that is followed by the 'a' glyph '„' (and not by the 'dd' of 'add') is the first of 'ma'."""
        for i, (e, x, y) in enumerate(glyphs[:-1]):
            nxt = glyphs[i + 1][0][1]
            after = glyphs[i + 2][0][1] if i + 2 < len(glyphs) else ''
            if e[1] == '‹' and nxt == '„' and after != 'ˆ':
                glyphs[i] = ([e[0], 'Œ', e[2], e[3]] + list(e[4:]), x, y)

    @staticmethod
    def _char(e, x, y):
        _, ch, _, bb = e[:4]
        return {'c': ch, 'origin': (x, y), 'bbox': (x + bb[0], y + bb[1], x + bb[2], y + bb[3])}

    def _spans(self, glyphs):
        spans, cur, prev = [], None, None            # prev: the last real char
        for e, x, y in glyphs:
            f, ch, sz, _ = e[:4]
            if cur is not None and f != cur['font'] and cur['font'] in (e[4] if len(e) > 4 else ()):
                f = cur['font']                         # an outline that several fonts share: the one of the span
            c = self._char(e, x, y)
            text_font = 'Mulberry' in f or 'Knoll' in f
            opus = f.startswith('Opus') and 'Chords' not in f
            if 'Knoll' in f and ch in ACCENTS and prev is not None and abs(prev['origin'][1] - y) < 12 * sz / 9.7:
                self._cover_space(spans, cur, prev, c, (f, sz, x, y))
                cur = None
            acc = ch in ACCENTS and text_font          # an accent is drawn raised, on its own baseline
            self._unaccent(cur, f, sz, y, acc)
            cur = self._place(spans, cur, (f, sz, ch), (c, x, y), acc, opus)
            prev = c
        for s in spans:
            self._finish_span(s)
        return spans

    def _cover_space(self, spans, cur, prev, c, where):
        """The covering space the PDF has in front of an accent, from the end of the previous letter."""
        f, sz, x, y = where
        sp = {'c': ' ', 'origin': (prev['bbox'][2], prev['origin'][1]),
              'bbox': (prev['bbox'][2], c['bbox'][1], x, c['bbox'][3])}
        # (prev is set, so cur is too: every glyph leaves a span in cur)
        if cur['font'] == f and abs(cur['size'] - sz) < 0.05 and abs(cur["base"] - y) < 1.0 * sz:
            cur['chars'].append(sp)         # the PDF's covering space ends the span of the previous letters
        else:
            spans.append(self._span(f, sz, [sp]))

    @staticmethod
    def _unaccent(cur, f, sz, y, acc):
        if cur is not None and cur['accents_only'] and not acc and cur['font'] == f \
                and abs(cur['base'] - y) < 1.0 * sz:
            cur['base'] = y                        # the letter under the accent that heads the span
            cur['accents_only'] = False

    def _new_span(self, spans, f, sz, c, acc=None):
        cur = self._span(f, sz, [c])
        if acc is not None:
            cur['accents_only'] = acc
        spans.append(cur)
        return cur

    def _place(self, spans, cur, font, glyph, acc, opus):
        """Puts one glyph into the current span or starts a new one; returns the span that is current afterwards."""
        f, sz, ch = font
        c, x, y = glyph
        if opus or cur is None or cur['font'] != f or abs(cur['size'] - sz) > 0.05 \
                or abs(cur['base'] - y) > (1.0 * sz if acc else 0.05):
            return self._new_span(spans, f, sz, c, acc)
        end = cur['chars'][-1]['bbox'][2]
        gap = x - end
        if 'Mulberry' in f and (gap > 1.2 * sz or gap < -1.2 * sz):        # a new text run
            return self._new_span(spans, f, sz, c, acc)
        if 'Mulberry' in f and gap > 0.15 * sz:
            cur['chars'].append({'c': ' ', 'origin': (end, y), 'bbox': (end, c['bbox'][1], x, c['bbox'][3])})
        elif self._breaks_word(f, ch, cur) or (gap > 0.85 and 'Mulberry' not in f):
            # a hyphen is a span of its own, and a word starts after a punctuation mark (',nem')
            # (acc is False in a Knoll span: an accent there is always preceded by the covering space above)
            return self._new_span(spans, f, sz, c)
        cur['chars'].append(c)
        return cur

    @staticmethod
    def _breaks_word(f, ch, cur):
        if 'Knoll' not in f:
            return False
        last = cur['chars'][-1]['c']
        return ch in '-–' or last in '-–' or (last in ',;:!?.' and ch.isalpha())

    @staticmethod
    def _finish_span(s):
        s['text'] = ''.join(c['c'] for c in s['chars'])
        s['bbox'] = (min(c['bbox'][0] for c in s['chars']), min(c['bbox'][1] for c in s['chars']),
                     max(c['bbox'][2] for c in s['chars']), max(c['bbox'][3] for c in s['chars']))
        s['origin'] = s['chars'][0]['origin']

    @staticmethod
    def _span(font, size, chars):
        return {'font': font, 'size': size, 'chars': list(chars), 'base': chars[0]['origin'][1], 'accents_only': False}

    def get_text(self, mode='text'):
        import copy
        spans = copy.deepcopy(self.spans)
        if mode == 'dict':
            for s in spans:
                s.pop('chars')
        return {'blocks': [{'lines': [{'spans': spans}]}]}

    @staticmethod
    def _path_items(cmds, pymupdf):
        items, start, cur = [], None, None
        for c in cmds:
            if c[0] == 'M':
                start = cur = pymupdf.Point(c[1][0] / SX, c[1][1] / SY)
            elif c[0] == 'L':
                q = pymupdf.Point(c[1][0] / SX, c[1][1] / SY)
                items.append(('l', cur, q))
                cur = q
            elif c[0] == 'C':
                pts = [pymupdf.Point(v[0] / SX, v[1] / SY) for v in c[1:]]
                items.append(('c', cur, pts[0], pts[1], pts[2]))
                cur = pts[2]
            elif c[0] == 'Z' and start is not None and (cur.x != start.x or cur.y != start.y):
                items.append(('l', cur, start))
                cur = start
        return items

    @staticmethod
    def _path_type(p):
        curves = [c for c in p['cmds'] if c[0] == 'C']
        closed = any(c[0] == 'Z' for c in p['cmds'])
        if len(curves) >= 2 and closed and all(c[0] in 'MCZ' for c in p['cmds']):
            return 'fs'                  # a tie or slur (the export may draw its fill and its outline as two paths)
        if p['fill'] and p['stroke']:
            return 'fs'
        return 'f' if p['fill'] else 's'

    def get_drawings(self):
        import pymupdf
        return [{'items': self._path_items(p['cmds'], pymupdf), 'type': self._path_type(p),
                 'width': p["width"] / SX if p['stroke'] else None} for p in self.paths]


def collections_counter():
    import collections
    return collections.Counter()


def collections_deque(maxlen):
    import collections
    return collections.deque(maxlen=maxlen)


class SvgDoc(list):
    """One SvgPage per song (a song's SVG holds all its pages one below the other)."""


def jwpub_svgs(jwpub, db=None):
    """{song number: svg text} of a .jwpub (the song number is the ChapterNumber of the document that shows the SVG)."""
    import io
    import sqlite3
    import zipfile
    from sjjrs import jwpub_align
    jwpub = Path(jwpub)
    with zipfile.ZipFile(jwpub) as outer:
        inner = zipfile.ZipFile(io.BytesIO(outer.read('contents')))
    con = sqlite3.connect(str(jwpub_align.extract_db(jwpub, db)))
    rows = con.execute("select d.ChapterNumber, m.FilePath from Document d "
                       "join DocumentMultimedia dm on dm.DocumentId = d.DocumentId "
                       "join Multimedia m on m.MultimediaId = dm.MultimediaId "
                       "where m.MimeType like '%svg%' and d.ChapterNumber is not null order by 1").fetchall()
    con.close()
    return {n: inner.read(f).decode('utf-8') for n, f in rows}


def open_svg_doc(jwpub, db=None, dic=None, songs=None):
    """An `SvgDoc` with one page per song of the jwpub (all, or the numbers in `songs`)."""
    dic = dic if dic is not None else load_dictionary()
    doc = SvgDoc()
    for n, text in jwpub_svgs(jwpub, db).items():
        if songs is None or n in songs:
            doc.append(SvgPage(parse_svg(text), dic, n))
    return doc


REPORT_JSON = 'report.json'
DATA = Path(__file__).resolve().parent.parent / 'data'


def _learn_lang(lang, data):
    """The glyph readings of one edition: ({hash: Counter}, number of songs, messages), or None without its files."""
    import pymupdf
    import sjj_extract
    pdf, jw = data / f'sjjls_{lang}.pdf', data / 'jwpub' / f'sjj_{lang}.jwpub'
    if not (pdf.exists() and jw.exists()):
        return None
    doc = pymupdf.open(str(pdf))
    songs = sjj_extract.find_songs(doc)
    msgs = []
    part = learn_dictionary(lang, doc, songs, jwpub_svgs(jw), log=msgs.append)
    return part, len(songs), msgs


def dict_fresh(langs, data=None, out=None):
    """Whether the learned glyph dictionary at `out` (default dict_path(data)) already matches the current PDFs
    and jwpub files of `langs`, so learn() does not need to run again."""
    data = Path(data) if data else DATA
    return sourcecache.fresh(Path(out) if out else dict_path(data), _learn_sources(langs, data))


def _learn_sources(langs, data):
    sources = {}
    for lang in langs:
        pdf, jw = data / f'sjjls_{lang}.pdf', data / 'jwpub' / f'sjj_{lang}.jwpub'
        if pdf.exists() and jw.exists():
            sources[f'sjjls_{lang}.pdf'] = pdf
            sources[f'jwpub/sjj_{lang}.jwpub'] = jw
    return sources


def learn(langs, out=None, data=None, log=print, jobs=None):
    """Builds the glyph dictionary from the printed PDF and the jwpub of every language in `langs` (one process each)
    and writes it, stamped with the hash of the files it was learned from (see dict_fresh)."""
    import collections
    import concurrent.futures
    data = Path(data) if data else DATA
    out = Path(out) if out else dict_path(data)
    jobs = jobs or len(langs)
    if jobs > 1:
        with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
            results = list(pool.map(_learn_lang, langs, [data] * len(langs)))
    else:
        results = [_learn_lang(lang, data) for lang in langs]
    total = collections.defaultdict(collections.Counter)
    for lang, res in zip(langs, results):
        if res is None:
            log(f'{lang}: needs sjjls_{lang}.pdf and sjj_{lang}.jwpub in {data}, skipped')
            continue
        part, n_songs, msgs = res
        for m in msgs:
            log(m)
        for h, c in part.items():
            total[h].update(c)
        log(f'{lang}: {len(part)} glyph shapes from {n_songs} songs')
    dic, conflicts = build_dictionary(total)
    log(f'{len(dic)} shapes, {len(conflicts)} read as more than one character (the most frequent reading wins)')
    sourcecache.write(out, dic, _learn_sources(langs, data))
    return dic


def _extract_chunk(jwpub, out, numbers, dic_path=None):
    import sjj_extract
    dic = load_dictionary(dic_path) if dic_path else None
    sjj_extract.extract(open_svg_doc(jwpub, dic=dic), out, [str(n) for n in numbers])


def extract_parallel(jwpub, out, numbers, jobs=1, dic_path=None):
    """Extracts the songs `numbers` of a jwpub to MusicXML in `out` with `jobs` processes (every process reads the
    whole jwpub, then extracts its share) and writes one report.json. `dic_path`: the glyph dictionary to read
    (default dict_path(), i.e. the current program version's own)."""
    import concurrent.futures
    import shutil
    out = Path(out)
    numbers = list(numbers)
    jobs = max(1, min(jobs, len(numbers)))
    if jobs == 1:
        _extract_chunk(jwpub, out, numbers, dic_path)
        return
    parts = [out / f'part{i}' for i in range(jobs)]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        for f in [pool.submit(_extract_chunk, jwpub, str(d), numbers[i::jobs], dic_path) for i, d in enumerate(parts)]:
            f.result()
    report = []
    for d in parts:
        report += json.loads((d / REPORT_JSON).read_text(encoding='utf-8'))
        for f in d.glob('*.musicxml'):
            shutil.move(str(f), str(out / f.name))
        (d / REPORT_JSON).unlink()
        d.rmdir()
    report.sort(key=lambda r: r['number'])
    (out / REPORT_JSON).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')


def main(argv=None):
    import argparse
    import sjj_extract
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    lp = sub.add_parser('learn', help='build the glyph dictionary from the PDFs and jwpubs in data/')
    lp.add_argument('--langs', nargs='*', default=['H', 'E', 'X'])
    ep = sub.add_parser('extract', help='extract the songs of a jwpub to MusicXML')
    ep.add_argument('jwpub')
    ep.add_argument('-o', '--out', required=True)
    ep.add_argument('--songs', nargs='*')
    ep.add_argument('--jobs', type=int, default=config.default_jobs(), help='processes (each reads the whole jwpub first)')
    a = ap.parse_args(argv)
    if a.cmd == 'learn':
        learn(a.langs)
        return
    if a.jobs > 1:
        numbers = sjj_extract.parse_songs_arg(a.songs, 151)
        extract_parallel(a.jwpub, a.out, numbers, a.jobs)
        return
    # the whole jwpub is read even for a few songs: the chord note names (German H / B) are detected over all pages
    sjj_extract.extract(open_svg_doc(a.jwpub), a.out, a.songs)


if __name__ == '__main__':
    main()
