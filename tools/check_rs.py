"""Structural checks of the generated Rocksmith XML files (what DLC Builder would choke on).

    python tools/check_rs.py data/rs/H            # all songs
    python tools/check_rs.py data/rs/H/136        # one song folder
Checks: well-formed XML; beat lines, notes, chords, anchors, phrase iterations and sections in time order
and inside the song; chord ids / phrase ids exist; frets and strings in range; hand shapes contain their
chords; the vocals are in time order with non-empty lyrics.
Technique rules: the checks of DLC Builder's `InstrumentalChecker.fs` (Rocksmith2014.NET) that the generated
techniques can trip, with its exact conditions and its integer-millisecond times (HopoIntoSameNote,
PositionShiftIntoPullOff, TechniqueNoteWithoutSustain, FingerChangeDuringSlide, the LinkNext rules,
FingeringAnchorMismatch, BarreOverOpenStrings, DoubleHarmonic, SeventhFretHarmonicWithSustain,
NaturalHarmonicWithBend, MutedStringInNonMutedChord: a chord without fretHandMute with some but not all chord notes
muted; a fret-hand-muted note or chord is otherwise accepted as DLC Builder accepts it); each error names the rule as DLC Builder does. Two rules of this program on top: a natural
harmonic only at a fret where the string has one (`NATURAL_HARMONIC_FRETS`, NotANaturalHarmonicFret) and slap / pop
(`slap`, `pluck` not -1) only in a bass arrangement (SlapPopNotOnBass).
"""
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

CHORD_PATH = 'chords/chord'   # the chords of a level, as an ElementTree path


def _check_notes(lvl, max_string, t0, length):
    """(errors, note times) of the single notes of a level."""
    errs, times = [], []
    for n in lvl.findall('notes/note'):
        t = float(n.get('time'))
        times.append(t)
        if not 0 <= int(n.get('string')) <= max_string:
            errs.append(f'string {n.get("string")} at {t:.2f}')
        if not 0 <= int(n.get('fret')) <= 24:
            errs.append(f'fret {n.get("fret")} at {t:.2f}')
        if t < t0 or t > length:
            errs.append(f'note outside the song at {t:.2f}')
        if float(n.get('sustain')) < 0:
            errs.append(f'negative sustain at {t:.2f}')
    if times != sorted(times):
        errs.append('notes not in time order')
    return errs, times


def _check_one_chord(c, t, n_templates, capo):
    errs = []
    if not 0 <= int(c.get('chordId')) < n_templates:
        errs.append(f'chordId {c.get("chordId")} at {t:.2f} has no template')
    cn = c.findall('chordNote')
    if len(cn) < 2:
        errs.append(f'chord with {len(cn)} notes at {t:.2f}')
    for x in cn:
        f = int(x.get('fret'))
        if not 0 <= f <= 24 or (0 < f < capo):
            errs.append(f'chord fret {f} (capo {capo}) at {t:.2f}')
    return errs


def _check_chords(lvl, capo, t0, length, n_templates):
    """(errors, chord times) of the chords of a level."""
    errs, ctimes = [], []
    for c in lvl.findall(CHORD_PATH):
        t = float(c.get('time'))
        ctimes.append(t)
        errs += _check_one_chord(c, t, n_templates, capo)
        if t < t0 or t > length:
            errs.append(f'chord outside the song at {t:.2f}')
    if ctimes != sorted(ctimes):
        errs.append('chords not in time order')
    return errs, ctimes


def _check_hand_shapes(lvl, events):
    errs = []
    for h in lvl.findall('handShapes/handShape'):
        a, b = float(h.get('startTime')), float(h.get('endTime'))
        if a >= b:
            errs.append(f'hand shape {a:.2f}-{b:.2f}')
        if not any(a - 1e-3 <= t <= b for t in events):                     # an arpeggio's hand shape holds notes
            errs.append(f'hand shape at {a:.2f} holds no chord or note')
    return errs


def _check_anchors(lvl, events):
    errs = []
    anc = [float(a.get('time')) for a in lvl.findall('anchors/anchor')]
    if anc != sorted(anc):
        errs.append('anchors not in time order')
    first_event = min(events) if events else None
    if anc and first_event is not None and anc[0] > first_event + 1e-3:
        errs.append('the first anchor comes after the first note')
    return errs


def _check_phrases_sections(r):
    errs = []
    pi = [(float(p.get('time')), int(p.get('phraseId'))) for p in r.findall('phraseIterations/phraseIteration')]
    n_phr = len(r.findall('phrases/phrase'))
    if any(b[0] <= a[0] for a, b in zip(pi, pi[1:])):
        errs.append('phrase iterations not increasing')
    if any(not 0 <= i < n_phr for _, i in pi):
        errs.append('phrase id out of range')
    sec = [(s.get('name'), float(s.get('startTime'))) for s in r.findall('sections/section')]
    if any(b[1] <= a[1] for a, b in zip(sec, sec[1:])):
        errs.append('sections not increasing')
    if not sec or sec[-1][0] != 'noguitar':
        errs.append('the last section is not noguitar')
    return errs


def _check_counts(lvl):
    errs = []
    for key in ('notes', 'chords', 'anchors', 'handShapes'):
        node = lvl.find(key)
        if node is not None and int(node.get('count')) != len(list(node)):
            errs.append(f'{key} count attribute is wrong')
    return errs


def _check_beats(eb, length):
    errs = []
    if any(b[0] <= a[0] for a, b in zip(eb, eb[1:])):
        errs.append('beat lines not increasing')
    ms = [m for _, m in eb if m > 0]
    if ms != list(range(1, len(ms) + 1)):
        errs.append('measure numbers are not 1, 2, 3 ...')
    if eb[-1][0] < length - 3:
        errs.append(f'beat lines end {length - eb[-1][0]:.1f} s before the song ends')
    return errs


def _ms(text):
    """An XML time in seconds -> integer milliseconds (DLC Builder's time codes)."""
    return round(float(text) * 1000)


def _int(el, key, default):
    return int(float(el.get(key, default)))


@dataclass
class _Note:
    """A note or chord note with the fields the technique rules read (times in ms)."""
    t: int
    string: int
    fret: int
    sus: int
    hopo: bool
    pull: bool
    link: bool
    slide: int
    unpitch: int
    vibrato: bool
    tremolo: bool
    bends: list
    harmonic: bool = False
    pinch: bool = False
    bend: bool = False                 # the bend attribute (IsBend)
    slap_pop: bool = False             # slap or pluck (pop) not -1

    def slide_end(self):
        """getFretOrSlideEndFret: the fret a (pitched or unpitched) slide ends on, else the fret."""
        if self.slide != -1:
            return self.slide
        return self.unpitch if self.unpitch != -1 else self.fret


def _note(n, t=None):
    """A note or chordNote element -> _Note; a chordNote without its own time takes the chord's (`t`)."""
    bends = [(_ms(b.get('time')), float(b.get('step'))) for b in n.findall('bendValues/bendValue')]
    return _Note(_ms(n.get('time')) if n.get('time') else t, _int(n, 'string', 0), _int(n, 'fret', 0),
                 _ms(n.get('sustain', '0')), bool(_int(n, 'hammerOn', 0) or _int(n, 'pullOff', 0)),
                 bool(_int(n, 'pullOff', 0)), bool(_int(n, 'linkNext', 0)), _int(n, 'slideTo', -1),
                 _int(n, 'slideUnpitchTo', -1), bool(_int(n, 'vibrato', 0)), bool(_int(n, 'tremolo', 0)), bends,
                 bool(_int(n, 'harmonic', 0)), bool(_int(n, 'harmonicPinch', 0)), float(n.get('bend', 0)) != 0,
                 _int(n, 'slap', -1) != -1 or _int(n, 'pluck', -1) != -1)


@dataclass
class _Level:
    """One level and the arrangement-wide parts the technique rules need."""
    notes: list            # [_Note]
    chords: list           # [(time ms, chordId, [_Note], linkNext)]
    anchors: list          # [(time ms, fret, width)]
    shapes: list           # [(start ms, chordId)]
    templates: list        # [(frets[6], fingers[6])]
    phrase_iters: list     # [(time ms, phrase name)]


def _level(r, lvl):
    names = [p.get('name', '') for p in r.findall('phrases/phrase')]
    chords = []
    for c in lvl.findall(CHORD_PATH):
        t = _ms(c.get('time'))
        chords.append((t, _int(c, 'chordId', 0), [_note(x, t) for x in c.findall('chordNote')],
                       bool(_int(c, 'linkNext', 0))))
    return _Level(
        [_note(n) for n in lvl.findall('notes/note')], chords,
        [(_ms(a.get('time')), _int(a, 'fret', 1), _int(a, 'width', 4)) for a in lvl.findall('anchors/anchor')],
        [(_ms(h.get('startTime')), _int(h, 'chordId', 0)) for h in lvl.findall('handShapes/handShape')],
        [([_int(ct, f'fret{i}', -1) for i in range(6)], [_int(ct, f'finger{i}', -1) for i in range(6)])
         for ct in r.findall('chordTemplates/chordTemplate')],
        [(_ms(p.get('time')), names[int(p.get('phraseId'))] if 0 <= int(p.get('phraseId')) < len(names) else '')
         for p in r.findall('phraseIterations/phraseIteration')])


def _at(t):
    return f'at {t / 1000:.3f}'


def _anchor_at(lv, t):
    """Anchors.FindByTime: the anchor exactly at `t`, or None."""
    return next((a for a in lv.anchors if a[0] == t), None)


def _active_anchor(lv, t):
    """tryFindActiveAnchor: the last anchor at or before `t`; the first one when all come later; None without any."""
    if not lv.anchors:
        return None
    before = [a for a in lv.anchors if a[0] <= t]
    return before[-1] if before else lv.anchors[0]


def _linked_to_chord(lv, note):
    end = note.t + note.sus
    return any(t == end and cn and any(x.string == note.string for x in cn) for t, _, cn, _ in lv.chords)


def _next_on_string(lv, i, note):
    """tryFindNextNoteOnSameString: after index `i` in the list, or (i = -1, a chord note) the first later one."""
    if i == -1:
        return next((n for n in lv.notes if n.t > note.t and n.string == note.string), None)
    return next((n for n in lv.notes[i + 1:] if n.string == note.string), None)


def _check_link_next(lv, i, note):
    """checkLinkNext: the rule a LinkNext note breaks, or None."""
    if _linked_to_chord(lv, note):
        return f'NoteLinkedToChord {_at(note.t)}'
    nxt = _next_on_string(lv, i, note)
    if nxt is None:
        return f'LinkNextMissingTargetNote {_at(note.t)}'
    if nxt.t - (note.t + note.sus) > 1:
        return f'IncorrectLinkNext {_at(note.t)}'
    if note.fret != nxt.fret:
        return _link_next_fret_error(note, nxt)
    if note.bends:
        first = nxt.bends[0][1] if nxt.bends and nxt.t == nxt.bends[0][0] else 0.0
        if note.bends[-1][1] != first:
            return f'LinkNextBendMismatch {_at(nxt.t)}'
    return None


def _link_next_fret_error(note, nxt):
    """The rule a LinkNext note breaks when its fret differs from the next note's, or None (a matching slide)."""
    slide_to = note.unpitch if note.slide == -1 else note.slide
    if slide_to == nxt.fret:
        return None
    return f'LinkNextSlideMismatch {_at(note.t)}' if slide_to != -1 else f'LinkNextFretMismatch {_at(nxt.t)}'


def _previous_on_string(notes, i):
    """findPreviousNoteOnSameString: (the previous note on the string or None, whether a note on another string
    lies between); notes at the same time as note `i` are skipped."""
    note, between = notes[i], False
    for n in reversed(notes[:i]):
        if n.t == note.t:
            continue
        if n.string != note.string:
            between = True
            continue
        return n, between
    return None, between


def _previous_chord_fret(lv, string, t):
    """findPreviousChordUsingSameString: (chord time, the fret it leaves on `string`) of the last earlier chord whose
    template uses the string, or None."""
    for ct, cid, cn, _ in reversed(lv.chords):
        if ct < t and 0 <= cid < len(lv.templates) and lv.templates[cid][0][string] > -1:
            own = next((x.slide_end() for x in cn if x.string == string), None)
            return ct, own if own is not None else lv.templates[cid][0][string]
    return None


def _hopo_into_same_note(lv, i, note):
    if not note.hopo:
        return False
    prev, between = _previous_on_string(lv.notes, i)
    if between:                                         # no false positives for "hammer-ons from nowhere"
        return False
    chord = _previous_chord_fret(lv, note.string, note.t) if 0 <= note.string < 6 else None
    if prev is None:
        return chord is not None and chord[1] == note.fret
    if chord is not None and chord[0] > prev.t:
        return chord[1] == note.fret
    return prev.slide_end() == note.fret


def _finger(anchor, fret):
    """accountForAnchorWidth: a fret relative to the anchor -> finger 1-4."""
    return min(4, max(1, 1 + fret - (anchor[2] - 4)))


def _finger_change_during_slide(lv, note):
    if note.slide == -1:
        return False
    end_anchor, active = _anchor_at(lv, note.t + note.sus), _active_anchor(lv, note.t)
    if end_anchor is None or active is None:
        return False
    if end_anchor[2] != active[2] and end_anchor[2] > 4 and note.slide != end_anchor[1] + end_anchor[2]:
        return False                                    # the finger cannot be determined
    start, end = _finger(active, note.fret - active[1]), _finger(end_anchor, note.slide - end_anchor[1])
    from_low_position = active[1] == 1 and active[1] - end < 0
    return not from_low_position and start != end


def _position_shift_into_pull_off(lv, t, notes):
    at = _anchor_at(lv, t)
    return at is not None and _active_anchor(lv, t - 10) != at and any(n.pull and n.fret > 0 for n in notes)


def _without_sustain(n):
    return n.sus < 5 and (n.tremolo or n.vibrato or n.slide != -1 or n.unpitch != -1)


def _phrase_change_on_sustain(lv, note):
    return any(note.t < t <= note.t + note.sus and not name.startswith('mover') for t, name in lv.phrase_iters)


# the frets of a string's natural harmonics (the 3.2 fret one is written at 3)
NATURAL_HARMONIC_FRETS = frozenset((3, 4, 5, 7, 9, 12, 16, 19, 24))


def check_note_flags(n, bass):
    """The harmonic and slap / pop rules of one note or chord note (`bass`: a bass arrangement)."""
    errs = []
    if n.harmonic and n.pinch:
        errs.append(f'DoubleHarmonic {_at(n.t)}')
    if n.harmonic and n.fret == 7 and n.sus > 0:
        errs.append(f'SeventhFretHarmonicWithSustain {_at(n.t)}')
    if n.harmonic and n.bend:
        errs.append(f'NaturalHarmonicWithBend {_at(n.t)}')
    if n.harmonic and n.fret not in NATURAL_HARMONIC_FRETS:
        errs.append(f'NotANaturalHarmonicFret {_at(n.t)}')
    if n.slap_pop and not bass:
        errs.append(f'SlapPopNotOnBass {_at(n.t)}')
    return errs


def _check_technique_note(lv, i, n):
    errs = []
    if n.link and n.unpitch != -1:
        errs.append(f'UnpitchedSlideWithLinkNext {_at(n.t)}')
    if n.link and _phrase_change_on_sustain(lv, n):
        errs.append(f'PhraseChangeOnLinkNextNote {_at(n.t)}')
    if n.link and (e := _check_link_next(lv, i, n)):
        errs.append(e)
    if _hopo_into_same_note(lv, i, n):
        errs.append(f'HopoIntoSameNote {_at(n.t)}')
    if _finger_change_during_slide(lv, n):
        errs.append(f'FingerChangeDuringSlide {_at(n.t)}')
    if _position_shift_into_pull_off(lv, n.t, [n]):
        errs.append(f'PositionShiftIntoPullOff {_at(n.t)}')
    if _without_sustain(n):
        errs.append(f'TechniqueNoteWithoutSustain {_at(n.t)}')
    return errs


def _check_technique_chord(lv, t, cn, link):
    errs = []
    if any(x.link and x.unpitch != -1 for x in cn):
        errs.append(f'UnpitchedSlideWithLinkNext {_at(t)}')
    if any(_without_sustain(x) for x in cn):
        errs.append(f'TechniqueNoteWithoutSustain {_at(t)}')
    errs += [e for x in cn if x.link and (e := _check_link_next(lv, -1, x))]
    if cn and _position_shift_into_pull_off(lv, t, cn):
        errs.append(f'PositionShiftIntoPullOff {_at(t)}')
    if link and not any(x.link for x in cn):
        errs.append(f'MissingLinkNextChordNotes {_at(t)}')
    return errs


def _last_anchor_at_or_before(lv, t):
    before = [a for a in lv.anchors if a[0] <= t]
    return before[-1] if before else None


def _same_anchor_with_first_finger(lv, shape, anchor):
    if shape is None or not 0 <= shape[1] < len(lv.templates):
        return False
    return 1 in lv.templates[shape[1]][1] and _last_anchor_at_or_before(lv, shape[0]) == anchor


def _fingering_anchor_mismatch(lv, i):
    """Whether the hand shape `i` frets the anchor without the 1st finger or the thumb (and no neighbour helps)."""
    start, cid = lv.shapes[i]
    anchor = _last_anchor_at_or_before(lv, start)
    if anchor is None or not 0 <= cid < len(lv.templates):
        return False
    frets, fingers = lv.templates[cid]
    if any(f in (0, 1) for f in fingers):
        return False
    if not any(fr == anchor[1] and fi != -1 for fr, fi in zip(frets, fingers)):
        return False
    prev = lv.shapes[i - 1] if i > 0 else None
    nxt = lv.shapes[i + 1] if i + 1 < len(lv.shapes) else None
    return not (_same_anchor_with_first_finger(lv, prev, anchor) or _same_anchor_with_first_finger(lv, nxt, anchor))


def _check_fingering_anchor(lv):
    """FingeringAnchorMismatch: a hand shape without the 1st finger or the thumb that frets the anchor fret, unless a
    neighbouring hand shape on the same anchor uses the 1st finger."""
    return [f'FingeringAnchorMismatch {_at(start)}' for i, (start, _) in enumerate(lv.shapes)
            if _fingering_anchor_mismatch(lv, i)]


def barre_over_open_strings(frets, fingers):
    """BarreOverOpenStrings: a finger of a chord template on two or more strings (a barre) with an open string between
    them."""
    for finger in range(1, 5):
        strings = [i for i, f in enumerate(fingers) if f == finger]
        if len(strings) >= 2 and 0 in frets[strings[0]:strings[-1] + 1]:
            return True
    return False


def muted_string_in_non_muted_chord(c):
    """MutedStringInNonMutedChord: the chord element `c` is not fret-hand muted, yet some (not all) of its chord notes
    are (`mute`)."""
    muted = [_int(x, 'mute', 0) == 1 for x in c.findall('chordNote')]
    return _int(c, 'fretHandMute', 0) != 1 and any(muted) and not all(muted)


def check_techniques(r, lvl, bass=False):
    """The InstrumentalChecker rules of one level (see the module docstring); `bass`: a bass arrangement (slap / pop)."""
    lv = _level(r, lvl)
    errs = []
    for i, n in enumerate(lv.notes):
        errs += _check_technique_note(lv, i, n) + check_note_flags(n, bass)
    for t, cid, cn, link in lv.chords:
        errs += _check_technique_chord(lv, t, cn, link)
        if 0 <= cid < len(lv.templates) and barre_over_open_strings(*lv.templates[cid]):
            errs.append(f'BarreOverOpenStrings {_at(t)}')
    errs += [f'MutedStringInNonMutedChord {_at(_ms(c.get("time")))}' for c in lvl.findall(CHORD_PATH)
             if muted_string_in_non_muted_chord(c)]
    return errs + _check_fingering_anchor(lv)


def check_instrument(path):
    r = ET.parse(path).getroot()
    length = float(r.find('songLength').text)
    capo = int(r.find('capo').text)
    kind = path.stem.split('_', 1)[1]
    max_string = 3 if kind.startswith('bass') else 5
    eb = [(float(e.get('time')), int(e.get('measure'))) for e in r.findall('ebeats/ebeat')]
    if not eb:
        return ['no beat lines']
    errs = _check_beats(eb, length)
    t0 = eb[0][0]
    lvl = r.find('levels/level')
    n_templates = len(r.findall('chordTemplates/chordTemplate'))
    note_errs, times = _check_notes(lvl, max_string, t0, length)
    chord_errs, ctimes = _check_chords(lvl, capo, t0, length, n_templates)
    errs += note_errs + chord_errs
    errs += _check_hand_shapes(lvl, ctimes + times)
    errs += _check_anchors(lvl, times + ctimes)
    errs += _check_phrases_sections(r)
    return errs + _check_counts(lvl) + check_techniques(r, lvl, max_string == 3)


def check_vocals(path):
    errs = []
    r = ET.parse(path).getroot()
    v = r.findall('vocal')
    if int(r.get('count')) != len(v):
        errs.append('vocal count attribute is wrong')
    t = [float(x.get('time')) for x in v]
    if t != sorted(t):
        errs.append('vocals not in time order')
    for x in v:
        if not x.get('lyric'):
            errs.append(f'empty lyric at {x.get("time")}')
        if any(ord(c) > 255 for c in x.get('lyric')):
            errs.append(f'character outside Latin-1 in {x.get("lyric")!r}')
        if float(x.get('length')) <= 0:
            errs.append(f'length {x.get("length")} at {x.get("time")}')
    return errs


def check_packages(folder, cfg=None):
    """Two equivalent arrangements in one package of the song in `folder` (sjjrs.equivalence on the written XMLs of
    each package's resolved slots, by its NNN_report.json and the package configuration `cfg`, default the effective
    one): one line per such pair. Without a report nothing is checked."""
    import json
    from sjjrs import equivalence as EQ
    from sjjrs import packages as PK
    folder = Path(folder)
    reports = sorted(folder.glob('[0-9][0-9][0-9]_report.json'))
    if not reports:
        return []
    rep = json.loads(reports[0].read_text(encoding='utf-8'))
    n = int(reports[0].name[:3])
    cfg = PK.load() if cfg is None else cfg
    resolved = PK.resolve(cfg, PK.available(rep.get('parts') or {}, rep.get('dropped')))
    keys, errs = {}, []
    for pid, slots in resolved.items():
        by_key = {}
        for e in (e for es in slots.values() for e in es):
            path = folder / f'{n:03d}_{e["variant"]}.xml'
            if path.exists():
                if path not in keys:
                    keys[path] = EQ.key(path)
                by_key.setdefault(keys[path], []).append(e['variant'])
        errs += [f'package {pid}: {" and ".join(vs)} are the same arrangement' for vs in by_key.values() if len(vs) > 1]
    return errs


def _folder_errors(f):
    """All problems of one song folder (instrument/vocals files, the packages, the ogg)."""
    errs = []
    for p in sorted(f.glob('[0-9][0-9][0-9]_*.xml')):   # not the showlights file DLC Builder writes
        try:
            e = check_vocals(p) if '_vocals' in p.stem else check_instrument(p)
        except Exception as ex:
            e = [f'cannot read: {ex!r}']
        errs += [f'{p.name}: {x}' for x in e[:5]]
    try:
        errs += check_packages(f)
    except Exception as ex:
        errs.append(f'packages: cannot check: {ex!r}')
    if not any(f.glob('*.ogg')):
        errs.append('no ogg')
    return errs


def main():
    root = Path(sys.argv[1])
    folders = [root] if any(root.glob('*_lead.xml')) else sorted(p for p in root.iterdir() if p.is_dir())
    bad = 0
    for f in folders:
        errs = _folder_errors(f)
        if errs:
            bad += 1
            print(f.name, *errs[:8], sep='\n   ')
    print(f'{len(folders)} folders checked, {bad} with problems')


if __name__ == '__main__':
    main()
