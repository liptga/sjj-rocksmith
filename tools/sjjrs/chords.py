"""Chord symbols -> guitar voicings, simplification and capo choice.

A chord symbol (root, bass, printed suffix such as 'm7', 'sus4', 'add9', '7b9') is turned into the set of
pitch classes it needs; `find_voicing` searches playable six-string shapes for it (open or barre, at most
four fingers, four frets wide) and `best_capo` finds the capo position where the chords of a song are easiest.
"""
import itertools
import re
from dataclasses import dataclass
from functools import lru_cache

OPEN = [40, 45, 50, 55, 59, 64]            # E2 A2 D3 G3 B3 E4, string 0 = low E (Rocksmith numbering)
NAMES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']


@dataclass(frozen=True)
class Spec:
    root: int                               # pitch classes 0-11
    bass: int
    tones: frozenset                        # all chord tones
    levels: tuple                           # required tones, most demanding first (full, third+seventh, third)
    quality: str = ''                       # printed suffix
    minor: bool = False

    def shifted(self, k):
        """The same chord seen from a capo at fret k (every pitch class k semitones lower)."""
        f = lambda p: (p - k) % 12
        return Spec(f(self.root), f(self.bass), frozenset(map(f, self.tones)),
                    tuple(frozenset(map(f, lv)) for lv in self.levels), self.quality, self.minor)


# --------------------------------------------------------------------------- chord symbol -> tones

def _split_quality(s):
    """Leading quality of a cleaned suffix -> (minor, third, fifth, seventh, rest)."""
    minor, third, fifth, seventh = False, 4, 7, None
    if m := re.match(r'dim|º|°', s):
        minor, third, fifth = True, 3, 6
        s = s[m.end():]
        if s.startswith('7'):
            seventh = 9
            s = s[1:]
    elif m := re.match(r'aug|\+', s):
        fifth = 8
        s = s[m.end():]
    elif m := re.match(r'm(?!a)', s):                          # also 'min': its 'in' is ignored later
        minor, third = True, 3
        s = s[m.end():]
    return minor, third, fifth, seventh, s


def _split_sus(s):
    """-> (suspended interval or None, rest)."""
    m = re.search(r'sus([24]?)', s)
    if not m:
        return None, s
    return (2 if m.group(1) == '2' else 5), s.replace(m.group(0), '', 1)


def _split_add(s):
    """-> (added intervals, rest)."""
    ext = set()
    if 'add' in s:
        for n in re.findall(r'add(\d+)', s):
            ext.add(5 if n in ('11', '4') else 2)       # add11/add4 the fourth, anything else (add9, add2) the ninth
        s = re.sub(r'add\d+', '', s)
    return ext, s


def _numbered_extension(s, seventh, ext, sixth):
    """Handle 13/11/9 (stacked extensions) or a plain 7 / 6 -> (seventh, ext, sixth)."""
    for num, add in (('13', {2, 9}), ('11', {2, 5}), ('9', {2})):
        if re.search(r'(?<![#b\d])' + num, s):
            return (10 if seventh is None else seventh), ext | add, sixth
    if re.search(r'7', s) and seventh is None:
        seventh = 10
    if re.search(r'(?<![#b\d/])6', s) or sixth:
        sixth = True
    return seventh, ext, sixth


def _alterations(s, fifth, ext):
    """Apply b5 #5 b9 #9 #11 b13 to the fifth and the extension set (modified in place) -> fifth."""
    for pat, val in (('b5', 6), ('#5', 8), ('\\+5', 8)):
        if re.search(pat, s):
            fifth = val
    for pat, val in (('b9', 1), ('#9', 3), ('#11', 6), ('b13', 8)):
        if re.search(pat, s):
            if val == 1:                                        # a flat ninth replaces the plain one
                ext.discard(2)
            ext.add(val)
    return fifth


def parse_suffix(suffix):
    """Printed chord suffix -> (minor?, {interval above root: role}); roles: root fifth third seventh color ext."""
    s = (suffix or '').replace('aˆˆ', 'add')
    s = re.sub(r'[()\s]', '', s)
    s = re.sub(r'[^0-9a-zA-Z#+/º°-]', '', s)
    minor, third, fifth, seventh, s = _split_quality(s)
    sus, s = _split_sus(s)
    if re.search(r'maj|ma(?!d)|M', s):
        seventh = 11
        s = re.sub(r'maj|ma(?!d)|M', '', s)
    ext, s = _split_add(s)
    sixth = '6/9' in s
    if sixth:
        ext = ext | {2}
        s = s.replace('6/9', '')
    seventh, ext, sixth = _numbered_extension(s, seventh, ext, sixth)
    fifth = _alterations(s, fifth, ext)
    if re.search(r'(?<=\d)\+', s):
        fifth = 8
    tones = {0: 'root', fifth: 'fifth', (sus if sus is not None else third): 'third'}
    if seventh is not None:
        tones[seventh] = 'seventh'
    if sixth:
        tones[9] = 'color'
    for e in ext:
        tones.setdefault(e, 'ext')
    if sus is None and (fifth == 8 or (fifth == 6 and not minor)):
        tones[fifth] = 'color'                                  # an altered fifth is the point of the chord
    return minor, tones


def make_spec(root_pc, bass_pc, suffix):
    minor, tones = parse_suffix(suffix)
    pc = lambda ivs: frozenset((root_pc + i) % 12 for i in ivs)
    third = [i for i, r in tones.items() if r == 'third']
    seventh = [i for i, r in tones.items() if r == 'seventh']
    color = [i for i, r in tones.items() if r in ('color', 'ext')]
    # the characteristic extension: 13th/6th, 11th, 9th (or altered ninth)
    pick = None
    for pref in (9, 5, 2, 1, 3, 8, 6):
        if pref in color:
            pick = pref
            break
    full = set(third) | set(seventh) | ({pick} if pick is not None else set())
    base = [pc(full), pc(set(third) | set(seventh)), pc(set(third))]
    levels = list(base)
    if bass_pc % 12 != root_pc % 12:                     # a slash chord: keep the bass note as long as possible
        levels = [lv | {bass_pc % 12} for lv in base] + base
    return Spec(root_pc % 12, bass_pc % 12, pc(tones) | {bass_pc % 12}, tuple(levels), suffix or '', minor)


def triad(spec):
    """Simplified chord: plain major/minor triad on the root, no bass note, no extensions."""
    dim = spec.quality.startswith(('dim', 'º', '°'))
    minor = spec.minor or dim
    third = 3 if minor else 4
    tones = frozenset((spec.root + i) % 12 for i in (0, third, 7))
    lv = (frozenset({(spec.root + third) % 12}),) * 3
    return Spec(spec.root, spec.root, tones, lv, 'm' if minor else '', minor)


def spec_name(spec):
    n = NAMES[spec.root] + spec.quality
    return n + ('/' + NAMES[spec.bass] if spec.bass != spec.root else '')


# --------------------------------------------------------------------------- voicing search

@dataclass
class Voicing:
    frets: tuple                            # per string (low E first): -1 muted, 0 open, n fretted (relative to capo)
    fingers: tuple
    cost: float
    barre: bool
    level: int = 0                          # 0 = chord as printed, 1 = without colour tone, 2 = without seventh, 3 = triad


def _evaluate(frets, spec, req):
    played = [i for i, f in enumerate(frets) if f >= 0]
    if len(played) < 3:
        return None
    lo, hi = played[0], played[-1]
    pcs = [(OPEN[i] + frets[i]) % 12 for i in played]
    if not req <= set(pcs):
        return None
    if spec.root not in pcs and spec.bass not in pcs:
        return None
    bass_ok = pcs[0] == spec.bass
    fretted = [(frets[i], i) for i in played if frets[i] > 0]
    barre, needed, pos = False, len(fretted), 0
    if fretted:
        w0 = min(f for f, _ in fretted)
        at = sorted(i for f, i in fretted if f == w0)
        # a barre is one finger across several strings: three or more strings at the lowest fret, two strings
        # with a gap between them, or whenever four fingers would not be enough
        wants = (len(at) >= 3 or (len(at) == 2 and at[1] - at[0] > 1 and all(frets[i] >= w0 for i in range(at[0], at[1] + 1)))
                 or (len(fretted) > 4 and len(at) >= 2))
        if wants and not any(frets[i] == 0 for i in range(at[0], at[-1] + 1)):
            barre = True
            needed = 1 + sum(1 for f, _ in fretted if f > w0)
        if needed > 4:
            return None
        pos = w0
    inner_mute = sum(1 for i in range(lo, hi + 1) if frets[i] < 0)
    cost = (1.0 * needed + 2.5 * barre + 0.25 * max(0, pos - 3) + 1.2 * inner_mute
            + 0.6 * (6 - len(played)) + (0 if bass_ok else 5.0) - 0.35 * sum(1 for f in frets if f == 0)
            + 0.05 * sum(f for f in frets if f > 0))
    return cost, barre


def _fingers(frets, barre):
    out = [-1] * 6
    fretted = sorted((f, i) for i, f in enumerate(frets) if f > 0)
    if not fretted:
        return tuple(out)
    w0, nxt = fretted[0][0], 1
    if barre:
        for f, i in fretted:
            if f == w0:
                out[i] = 1
        fretted = [(f, i) for f, i in fretted if f > w0]
        nxt = 2
    for f, i in fretted:
        out[i] = min(nxt, 4)
        nxt += 1
    return tuple(out)


def _fret_options(spec, w):
    """Per string the playable choices (muted, open, fretted inside the window [w, w + 3]) that are chord tones;
    the caller keeps the window below the highest fret."""
    opts = []
    for s in range(6):
        o = [-1]
        if OPEN[s] % 12 in spec.tones:
            o.append(0)
        o += [f for f in range(w, w + 4) if (OPEN[s] + f) % 12 in spec.tones]
        opts.append(o)
    return opts


@lru_cache(maxsize=None)
def _search(spec, req, max_fret):
    best = None
    for w in range(1, max_fret - 2):         # fretted notes inside the window [w, w + 3]
        for cur in itertools.product(*_fret_options(spec, w)):
            r = _evaluate(cur, spec, req)
            if r is not None and (best is None or r[0] < best[0]):
                best = (r[0], cur, r[1])
        if w >= 3 and best is not None and best[0] < 4:      # a cheap shape was found low on the neck
            break
    return best


@lru_cache(maxsize=None)
def _voicing(spec, max_fret):
    seen = set()
    cands = [(spec, lv) for lv in spec.levels] + [(triad(spec), triad(spec).levels[0])]
    for lvl, (sp, req) in enumerate(cands):
        if (sp, req) in seen:
            continue
        seen.add((sp, req))
        r = _search(sp, req, max_fret)
        if r is not None:
            cost, frets, barre = r
            return Voicing(frets, _fingers(frets, barre), cost + 0.8 * lvl, barre, lvl)
    return None


# --------------------------------------------------------------------------- strummed (textbook) voicing search
# A strumming hand sweeps across neighbouring strings, so a strummed shape plays contiguous strings only, has the root
# (or the printed bass) on its lowest string and all three triad tones; open strings belong to the open position.

STRUM_UNPLAYED = 1.2       # cost of a string the shape does not play (the general search: 0.6): a strummed chord rings full
OPEN_POSITION = 3          # a shape with open strings frets nothing above this fret (no open strings in a movable shape)
KEEP_SLACK = 0.5           # strummed_voicings: shapes this close to the cheapest one count as equally good


def triad_tones(spec):
    """Root, third (or the suspended tone) and fifth (perfect, else diminished, else augmented) of the chord."""
    fifth = [(spec.root + k) % 12 for k in (7, 6, 8) if (spec.root + k) % 12 in spec.tones][:1]
    return frozenset({spec.root, *fifth} | spec.levels[-1])


def _strummable(frets, spec):
    played = [i for i, f in enumerate(frets) if f >= 0]
    if len(played) < 3 or any(frets[i] < 0 for i in range(played[0], played[-1] + 1)):
        return False
    if 0 in frets and max(frets) > OPEN_POSITION:
        return False
    pcs = {(OPEN[i] + frets[i]) % 12 for i in played}
    return (OPEN[played[0]] + frets[played[0]]) % 12 == spec.bass and triad_tones(spec) <= pcs


def _strum_cost(frets, spec, req):
    """(cost, barre) of a strummable shape (the general cost with STRUM_UNPLAYED per unplayed string), else None."""
    if not _strummable(frets, spec):
        return None
    r = _evaluate(frets, spec, req)
    if r is None:
        return None
    return r[0] + (STRUM_UNPLAYED - 0.6) * sum(1 for f in frets if f < 0), r[1]


@lru_cache(maxsize=None)
def _strum_search(spec, req, max_fret):
    """Every strummable shape [(cost, frets, barre)], cheapest first."""
    found = {}
    for w in range(1, max_fret - 2):
        for cur in itertools.product(*_fret_options(spec, w)):
            r = _strum_cost(cur, spec, req)
            if r is not None:
                found.setdefault(cur, r)
        if w >= 3 and found and min(c for c, _ in found.values()) < 4:
            break
    return sorted((c, f, b) for f, (c, b) in found.items())


@lru_cache(maxsize=None)
def _strum_voicings(spec, max_fret):
    """The strummable voicings of the most demanding level that has any (as _voicing), cheapest first."""
    seen = set()
    cands = [(spec, lv) for lv in spec.levels] + [(triad(spec), triad(spec).levels[0])]
    for lvl, (sp, req) in enumerate(cands):
        if (sp, req) in seen:
            continue
        seen.add((sp, req))
        found = _strum_search(sp, req, max_fret)
        if found:
            return tuple(Voicing(frets, _fingers(frets, barre), cost + 0.8 * lvl, barre, lvl) for cost, frets, barre in found)
    return ()


def strummed_voicings(spec, capo=0, max_fret=12, slack=KEEP_SLACK):
    """The textbook strummed shapes for `spec` that cost at most `slack` more than the cheapest, cheapest first
    (frets relative to the capo); a caller picks among them, e.g. the one keeping fingers of the previous chord."""
    vs = _strum_voicings(spec.shifted(capo), max_fret)
    return [v for v in vs if v.cost <= vs[0].cost + slack]          # (vs is empty when nothing is strummable)


def find_voicing(spec, capo=0, max_fret=12, strummed=False):
    """Best playable shape for `spec`; fret numbers are relative to the capo. None if impossible. `strummed` searches
    only the textbook strummed shapes (strummed_voicings)."""
    if strummed:
        vs = strummed_voicings(spec, capo, max_fret, 0)
        return vs[0] if vs else None
    return _voicing(spec.shifted(capo), max_fret)


def absolute_frets(frets, capo):
    """Rocksmith encoding with a capo: open strings stay 0, fretted notes are absolute fret numbers."""
    return tuple(f + capo if f > 0 else f for f in frets)


def chord_cost(spec, capo=0):
    v = find_voicing(spec, capo)
    return 12.0 if v is None else v.cost


def best_capo(weighted_specs, max_capo=5, bias=0.7):
    """weighted_specs: [(Spec, weight)] -> (capo, average cost per capo position). A capo is only chosen when
    it makes the chords clearly easier (gain >= `bias` cost units per chord)."""
    tot = sum(w for _, w in weighted_specs) or 1.0
    costs = [sum(w * chord_cost(sp, c) for sp, w in weighted_specs) / tot for c in range(max_capo + 1)]
    best = min(range(len(costs)), key=lambda c: (costs[c] + 0.1 * c, c))
    if best != 0 and costs[0] - costs[best] < bias:
        best = 0
    return best, costs
