"""Data model of the PDF extraction: constants, glyph/word/line primitives, staves, events, measures, systems, songs."""
from dataclasses import dataclass, field
from fractions import Fraction as Fr

LETTERS = 'CDEFGAB'
HEAD_KIND = {'œ': 'q', '˙': 'h', 'w': 'w'}
REST_DUR = {'Ó': Fr(2), 'Œ': Fr(1), '‰': Fr(1, 2), '≈': Fr(1, 4), '∑': None}
ACC = {'b': -1, '#': 1, 'n': 0}
FLAGS = {'j': ('up', 1), 'J': ('down', 1), 'r': ('up', 2), 'R': ('down', 2)}


# ============================================================================ primitives

@dataclass(eq=False)
class Glyph:
    ch: str
    x: float
    y: float
    size: float
    font: str
    used: bool = False


@dataclass(eq=False)
class Word:
    text: str
    x0: float
    x1: float
    y: float
    font: str = ''
    size: float = 0

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2


@dataclass(eq=False)
class Line:
    x0: float
    y0: float
    x1: float
    y1: float
    w: float


@dataclass(eq=False)
class Beam:
    x0: float
    x1: float
    ya: float      # centre-line y at x0
    yb: float      # centre-line y at x1

    def y_at(self, x):
        if self.x1 - self.x0 < 1e-6:
            return self.ya
        t = min(1, max(0, (x - self.x0) / (self.x1 - self.x0)))
        return self.ya + t * (self.yb - self.ya)


@dataclass(eq=False)
class Curve:
    xa: float
    ya: float
    xb: float
    yb: float
    up: bool       # arches upwards (above the notes)


# ============================================================================ staff / system

class Staff:
    def __init__(self, g, idx):
        self.idx = idx                       # staff index: treble (RH) first, bass (LH) second
        self.cl = 'G' if g.ch == '&' else 'F'
        self.size = g.size
        self.sp = g.size / 4
        self.hw = 0.341 * g.size
        self.yref = g.y
        self.clef_x = g.x
        if self.cl == 'G':
            self.top, self.bottom, self.refnum = g.y - 3 * self.sp, g.y + self.sp, 4 * 7 + 4
        else:
            self.top, self.bottom, self.refnum = g.y - self.sp, g.y + 3 * self.sp, 3 * 7 + 3
        self.mid = (self.top + self.bottom) / 2
        self.x0 = g.x - 15
        self.x1 = 999

    def pos(self, y):
        return round((self.yref - y) / (self.sp / 2))

    def dia(self, y):
        return self.refnum + self.pos(y)

    def dist(self, y):
        if self.top <= y <= self.bottom:
            return 0
        return min(abs(y - self.top), abs(y - self.bottom))


FLAT_ORDER = [6, 2, 5, 1, 4, 0, 3]       # B E A D G C F  (letter indexes)
SHARP_ORDER = [3, 0, 4, 1, 5, 2, 6]      # F C G D A E B
KS_T_FLAT = [6 + 28, 2 + 35, 5 + 28, 1 + 35, 4 + 28, 0 + 35, 3 + 28]
KS_T_SHARP = [3 + 35, 0 + 35, 4 + 35, 1 + 35, 5 + 28, 2 + 35, 6 + 28]


@dataclass(eq=False)
class Head:
    g: Glyph
    kind: str
    dia: int
    x: float
    y: float
    acc: int | None = None          # explicit accidental (-1, 0, +1) or None
    acc_paren: bool = False
    ev: object = None
    alter: int = 0
    tie_start: bool = False
    tie_stop: bool = False


@dataclass(eq=False)
class Event:
    staff: int
    x: float                         # anchor: left edge of the main notehead column / rest
    heads: list = field(default_factory=list)
    rest: str | None = None
    rest_y: float = 0
    up: bool | None = None
    stem: Line | None = None
    base: Fr = Fr(1)
    dots: int = 0
    tuplet: tuple | None = None
    beam_key: object = None
    measure: int = -1
    voice: int = 1
    onset: Fr | None = None
    whole_measure: bool = False
    fermata: str | None = None
    arpeggio: bool = False
    caesura: bool = False
    tenuto: bool = False
    lyrics: dict = field(default_factory=dict)   # verse -> (text, syllabic)
    sys_id: int = 0
    width: float = 5.8

    @property
    def dur(self):
        d = self.base * (2 - Fr(1, 2 ** self.dots))
        if self.tuplet:
            d = d * self.tuplet[1] / self.tuplet[0]
        return d

    @property
    def is_rest(self):
        return self.rest is not None


@dataclass(eq=False)
class Measure:
    sys_id: int
    x0: float
    x1: float
    events: list = field(default_factory=list)
    left_bar: str = 'none'
    right_bar: str = 'regular'
    key: int | None = None        # key change at this measure (fifths)
    ts: tuple | None = None       # time signature change at this measure
    length: Fr | None = None
    volta: list | None = None
    texts: list = field(default_factory=list)      # (staff, x, text, placement)
    chords: list = field(default_factory=list)     # (x, text)
    ok: bool = True
    notes: list = field(default_factory=list)


class System:
    def __init__(self, page, treble, bass, sys_id):
        self.page = page
        self.st = [treble, bass]
        self.id = sys_id
        self.top = treble.top - 14 * treble.sp
        self.bottom = bass.bottom + 9 * bass.sp

    def staff_of(self, y):
        return min(self.st, key=lambda s: s.dist(y))


# ============================================================================ song assembly

class Song:
    def __init__(self, number, title, pages):
        self.number, self.title, self.pages = number, title, pages
        self.scripture = ''
        self.footer = ''
