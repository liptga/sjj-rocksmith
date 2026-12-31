"""Song model: the extracted MusicXML as events on one continuous ("virtual") timeline.

Repeat signs and volta brackets are unfolded into the order in which the measures are played; every
virtual measure remembers its pass number, which selects the verse text of repeated sections. All offsets
are quarter notes from the start of the first measure (a pickup measure starts at 0).
"""
import json
import re
from dataclasses import dataclass, field
from fractions import Fraction as Fr
from pathlib import Path

from music21 import bar, chord, converter, expressions, harmony, key, layout, meter, note, spanner, stream, tempo

from . import sections, song_fixes


def frac(x):
    return Fr(x).limit_denominator(96)


@dataclass
class VMeasure:
    vidx: int
    orig: int                      # index in the printed score
    start: Fr                      # virtual offset
    length: Fr
    ts: tuple                      # (numerator, denominator)
    key: int                       # sharps (negative = flats)
    sys_start: bool                # a printed line starts here
    pass_no: int                   # pass through a repeated section (0 = not repeated)

    @property
    def end(self):
        return self.start + self.length


SENTENCE_END = '.!?;:'                           # a syllable ending with one of these closes a sentence


@dataclass
class Ev:
    start: Fr
    end: Fr
    pitches: tuple                 # MIDI numbers
    staff: int                     # 0 = right hand, 1 = left hand
    voice: int
    measure: int                   # virtual measure index
    lyrics: dict = field(default_factory=dict)      # verse number -> (text, syllabic)
    slur: bool = False             # a right-hand slur leads into it: legato from the previous note of its slur
    slur_lh: bool = False          # the same for a left-hand slur (kept apart; not used by any arrangement yet)
    fermata: bool = False          # a fermata on it (or on a tie continuation folded into it)
    melisma: bool = False          # a melody note without a syllable right after a sung one (see SongScore._mark_melismas)


@dataclass
class Chord:
    start: Fr
    root: int                      # pitch class
    bass: int
    suffix: str
    name: str                      # as printed, e.g. 'Bbmaj7/D'


def bar_length(ts):
    return Fr(ts[0] * 4, ts[1])


def pulse_length(ts):
    """Length of one beat for the beat lines / strumming: dotted quarter in compound meters, else a quarter."""
    return Fr(3, 2) if ts[1] == 8 and ts[0] % 3 == 0 and ts[0] > 3 else Fr(1)


def tempo_mark_beat_seconds(sc, ts):
    """Seconds per beat (`pulse_length` of the time signature `ts`) of the first metronome mark of the parsed score
    `sc`, None when it has none (the book's scores carry no tempo mark today)."""
    for mm in sc.recurse().getElementsByClass(tempo.MetronomeMark):
        spq = mm.secondsPerQuarter()
        if spq:
            return float(spq * pulse_length(ts))
    return None


def _repeat_sections(meta):
    """[(first measure, last measure)] of the repeated sections of `meta` (see play_order)."""
    sections, start = [], 0
    for i, (left, times, _) in enumerate(meta):
        if left:
            start = i
        if times:
            sections.append((start, i))
    return sections


def _after_repeat(i, times, start, cur, done):
    """(pass number, next measure index) after measure i, which has a right repeat of `times` (0 = none)."""
    if not times:
        return cur, i + 1
    k = done.get(i, 0) + 1
    if k < times:
        done[i] = k
        return k + 1, start
    return 1, i + 1


def play_order(meta):
    """meta: [(left_repeat, right_repeat_times, bracket_numbers or None)] -> [(measure index, pass number)].
    The pass number is 0 outside repeated sections and 1, 2, ... inside them."""
    sections = _repeat_sections(meta)
    inside = lambda i: any(s <= i <= e for s, e in sections)
    order, i, start, cur, done = [], 0, 0, 1, {}
    while i < len(meta):
        left, times, brk = meta[i]
        if left:
            start = i
        if brk is not None and cur not in brk:
            i += 1
            continue
        if brk is None and not inside(i):
            cur = 1          # past the last volta of a group: a later repeat with voltas starts at its first ending (song 155)
        order.append((i, cur if inside(i) else 0))
        cur, i = _after_repeat(i, times, start, cur, done)
    return order


def locate_song(data, lang, n):
    """(MusicXML path, report dict) of song n: songs 1-151 are in `musicxml_<lang>` (sjj_extract.py, report.json), the
    lead sheets 152-164 in `musicxml_lead_<lang>` (leadsheet.py, report_lead.json)."""
    data = Path(data)
    for folder, report in ((f'musicxml_{lang}', 'report.json'), (f'musicxml_lead_{lang}', 'report_lead.json')):
        found = next((data / folder).glob(f'{n:03d}_*.musicxml'), None)
        if found is not None:
            reports = {r['number']: r for r in json.loads((data / folder / report).read_text(encoding='utf-8'))}
            return found, reports[n]
    raise FileNotFoundError(f'no MusicXML of song {n} ({lang}) in {data}')


def _voice_of(el):
    """The numeric voice id of a note/chord (1 where it has none)."""
    vo = el.getContextByClass(stream.Voice)
    return int(vo.id) if vo is not None and str(vo.id).isdigit() else 1


def _tie_of(el, pm):
    """The tie type ('start'/'stop'/'continue') of pitch `pm` of a note or chord, None where it is not tied."""
    if isinstance(el, note.Note):
        return el.tie.type if el.tie else None
    return next((n.tie.type for n in el.notes if n.pitch.midi == pm and n.tie), None)


def _has_fermata(el):
    """True where the note or chord carries a fermata (music21 reads a chord's fermata into the chord's own list)."""
    return any(isinstance(x, expressions.Fermata) for x in el.expressions)


def _slurred_ids(part, bundle):
    """ids of the notes/chords of `part` that a slur leads into (every spanned element but the first). A MusicXML
    part with two staves comes back from music21 as two PartStaffs whose slurs all sit in the first one's spanner
    `bundle`, so only the slurs whose notes are all in `part` count for it (a cross-staff slur counts for neither)."""
    if part is None:
        return set()
    own = {id(e) for e in part.recurse().getElementsByClass((note.Note, chord.Chord))}
    out = set()
    for s in bundle.getByClass(spanner.Slur):
        els = s.getSpannedElements()
        if all(id(e) in own for e in els):
            out |= {id(e) for e in els[1:]}
    return out


class SongScore:
    """A song of the book. `lh_events` is empty for a lead sheet (one staff: melody and chord symbols only), see
    `is_lead_sheet`: the lowest voice does not exist there, bass parts come from the chords or the melody."""

    def __init__(self, xml_path, report=None):
        self.path = Path(xml_path)
        self.number = int(self.path.name[:3])
        edition = re.fullmatch(r'musicxml(?:_lead)?_(\w+)', self.path.parent.name)
        self.lang = edition.group(1) if edition else None          # the edition, from the folder locate_song finds it in
        self.report = report or {}
        self.title = self.report.get('title') or self.path.stem[4:].replace('_', ' ')
        sc = converter.parse(str(self.path))
        parts = list(sc.parts)
        self.rh = parts[0]
        self.lh = parts[1] if len(parts) > 1 else None
        self.is_lead_sheet = self.lh is None
        self.stem_grid = None       # the recording's bass stem per virtual beat (stembass.virtual_grid), set by sjj_rs
        self.bass_short_scale = False  # the user's bass has a short scale: fingered bass parts one finger per fret (sjj_rs)
        self.pick_direction = False  # lead_expr writes pick directions (config rocksmith.pick_direction_song), sjj_rs
        self._build()
        # seconds per beat (pulse): the recording's (rsxml.Timeline.beat_seconds), set by sjj_rs; this fallback (a
        # song without taps, tests) is the score's tempo mark, else None, which a tempo-dependent builder treats as slow
        self.beat_seconds = tempo_mark_beat_seconds(sc, self.first_ts)

    # ------------------------------------------------------------------ structure
    def _build(self):
        mrh = list(self.rh.getElementsByClass(stream.Measure))
        mlh = list(self.lh.getElementsByClass(stream.Measure)) if self.lh is not None else []
        n = len(mrh)
        # repeat structure of the printed score
        brackets = self._volta_brackets()
        meta = [self._repeat_meta(m, brackets) for m in mrh]
        self.has_repeat = any(t for _, t, _ in meta)
        order = play_order(meta) if self.has_repeat else [(i, 0) for i in range(n)]
        self._build_measures(order, self._measure_info(mrh))
        # events and chord symbols, measure instance by measure instance
        self.rh_events, self.lh_events, self.chords = [], [], []
        self.slashes, self._capos, self.section_words = [], [], []
        self._slurred = {0: _slurred_ids(self.rh, self.rh.spannerBundle),
                         1: _slurred_ids(self.lh, self.rh.spannerBundle)}
        for staff, part_measures, store in ((0, mrh, self.rh_events), (1, mlh, self.lh_events)):
            if not part_measures:
                continue
            open_ties = {}
            for vm in self.measures:
                self._read_measure(part_measures[vm.orig], vm, staff, store, open_ties)
        self.chords.sort(key=lambda c: c.start)
        self._apply_syllabic_fixes()
        self._mark_melismas()
        self.lines = self._lines()

    @staticmethod
    def _repeat_meta(m, brackets):
        """(repeat start on the left, repeat count on the right, volta passes) of printed measure `m`."""
        left = isinstance(m.leftBarline, bar.Repeat) and m.leftBarline.direction == 'start'
        rb = m.rightBarline
        times = (rb.times or 2) if isinstance(rb, bar.Repeat) and rb.direction == 'end' else 0
        return left, times, brackets.get(m.number)

    def _apply_syllabic_fixes(self):
        fixes = song_fixes.SYLLABIC_FIXES.get(self.number, {}).get(self.lang, {})
        for ev in self.rh_events:
            for (verse, q), kind in fixes.items():
                if float(ev.start) == q and verse in ev.lyrics:
                    ev.lyrics[verse] = (ev.lyrics[verse][0], kind)

    def _melody_onsets(self):
        """[(melody event, sung)] of the right hand in time order: at every onset where the highest sounding note
        starts, the event holding it, and whether any event starting there carries a syllable. (Voice ids are not
        stable here: music21 numbers the voices per measure, so the melody is the top note, as in arrange.)"""
        by_start = {}
        for ev in self.rh_events:
            by_start.setdefault(ev.start, []).append(ev)
        out = []
        for t, starting in sorted(by_start.items()):
            top = max(p for e in self.rh_events if e.start <= t < e.end for p in e.pitches)
            holder = next((e for e in starting if top in e.pitches), None)
            if holder is not None:
                out.append((holder, any(e.lyrics for e in starting)))
        return out

    def _mark_melismas(self):
        """Flags `Ev.melisma`: a melody note without a syllable in any verse that follows a sung melody note directly
        (no rest between). Tie continuations are no events, so they are never flagged. The lead sheets print no
        slurs: this is their only legato source, and on the four-part scores a cross-check of the slurs.
        Rests are no events, so "directly" is blind to a melody that rests: a lower voice's note that starts where the
        melody phrase ended is then the top note, and not a melisma. Two cases are left out (audit of the H book): the next melody onset comes while the note still sounds (a higher
        voice enters over it: an under-voice), and a drop of a fourth or more (5+ semitones) after a syllable that ends a
        sentence (a new phrase of another voice, not a melisma leap)."""
        onsets = self._melody_onsets()
        prev, prev_sung = None, False
        for i, (ev, sung) in enumerate(onsets):
            ev.melisma = not sung and prev_sung and prev.end == ev.start
            if ev.melisma:
                under_voice = i + 1 < len(onsets) and onsets[i + 1][0].start < ev.end
                new_phrase = max(ev.pitches) - max(prev.pitches) <= -5 and prev.lyrics and all(
                    text[-1:] and text[-1] in SENTENCE_END for text, _syl in prev.lyrics.values())
                if under_voice or new_phrase:
                    ev.melisma = False
            prev, prev_sung = ev, sung

    def _volta_brackets(self):
        """{measure number: set of the passes it is played in} of the volta brackets (read ones and the song fixes)."""
        brackets = {}
        for b in self.rh.recurse().getElementsByClass(spanner.RepeatBracket):
            nums = {int(part) for part in re.findall(r'\d+', str(b.number))}
            # music21 reads a bracket of more than two measures as its first and last measure only (song 154: m22-25
            # came back as m22 and m25, and m23-24 were sung in both passes): the bracket holds every measure between
            spanned = [el.number for el in b.getSpannedElements() if isinstance(el, stream.Measure)]
            for number in range(min(spanned), max(spanned) + 1) if spanned else ():
                brackets[number] = nums
        for number, passes in song_fixes.VOLTA_BRACKETS.get(self.number, {}).items():
            brackets.setdefault(number, passes)
        return brackets

    @staticmethod
    def _measure_info(mrh):
        """Per printed measure: (length, time signature, key, line start)."""
        ts, ks, info = (4, 4), 0, []
        for m in mrh:
            for t in m.getElementsByClass(meter.TimeSignature):
                ts = (t.numerator, t.denominator)
            for k in m.getElementsByClass(key.KeySignature):
                ks = k.sharps
            sysstart = any(s.isNew for s in m.getElementsByClass(layout.SystemLayout))
            info.append((frac(m.duration.quarterLength), ts, ks, sysstart))
        return info

    def _build_measures(self, order, info):
        """The virtual measures (`self.measures`) of the play order, and `length`, `pickup`, `first_ts`."""
        self.measures, t, prev = [], Fr(0), None
        for v, (i, pn) in enumerate(order):
            ln, ts_, ks_, sysstart = info[i]
            if prev is not None and i <= prev:
                sysstart = True                                   # jump back of a repeat: a new text line starts
            # a jump forward over a first ending keeps the line: its text goes on in the second ending (song 153: "tu-" in
            # the measure before the brackets, "dom." in the second ending)
            self.measures.append(VMeasure(v, i, t, ln, ts_, ks_, sysstart or v == 0, pn))
            t += ln
            prev = i
        self.length = t
        self.pickup = self.measures[0].length if (self.measures[0].length < bar_length(self.measures[0].ts)
                                                  and len(self.measures) > 1) else Fr(0)
        self.first_ts = self.measures[0].ts

    def _read_directions(self, m, vm):
        """The section words of the score (`section_words`: (virtual position, printed measure, offset in it, section
        name), on every pass, see sjjrs.sections) and, on lead sheets, the rhythm slashes (the written rests marked by
        a 'slash' direction) and the capo words."""
        texts = [(frac(x.getOffsetInHierarchy(m)), str(x.content)) for x in m.recurse().getElementsByClass(expressions.TextExpression)]
        self.section_words += [(vm.start + off, vm.orig, off, name) for off, c in texts
                               if (name := sections.section_name(c))]
        at = {off for off, c in texts if c == 'slash'}
        for r in m.recurse().getElementsByClass(note.Rest):
            off = frac(r.getOffsetInHierarchy(m))
            if off in at:
                self.slashes.append((vm.start + off, vm.start + off + frac(r.duration.quarterLength)))
        self._capos += [int(c[5:]) for _, c in texts if re.fullmatch(r'Capo \d+', c)]

    @property
    def printed_capos(self):
        """The capo frets the lead sheet prints, the most frequent first (equal counts: the lower fret first); a song can
        change the capo (song 156)."""
        return sorted(set(self._capos), key=lambda c: (-self._capos.count(c), c))

    @property
    def printed_capo(self):
        """The most frequent printed capo fret, None where there is none."""
        return (self.printed_capos or [None])[0]

    def _read_measure(self, m, vm, staff, store, open_ties):
        if staff == 0:
            self._read_directions(m, vm)
        els = sorted(m.recurse().getElementsByClass((note.Note, chord.Chord, harmony.ChordSymbol)),
                     key=lambda e: e.getOffsetInHierarchy(m))
        # (voice, offset, pitch) of every tie continuation of this measure: a voice that continues its own tie
        # here keeps it (song 39: a unison note of the other voice must not take over the chord's tie)
        own_stops = self._own_stops(els, m)
        extended = {}                             # id(tied event) -> the onset where an element of this measure continued it
        for el in els:
            off = frac(el.getOffsetInHierarchy(m))
            if isinstance(el, harmony.ChordSymbol):
                if staff == 0:
                    self._add_chord(el, vm.start + off)
                continue
            ql = frac(el.duration.quarterLength)
            if ql == 0:
                continue
            self._read_element(el, off, ql, vm, staff, store, open_ties, own_stops, extended)

    def _read_element(self, el, off, ql, vm, staff, store, open_ties, own_stops, extended):
        vid = _voice_of(el)
        pitches = [p.midi for p in el.pitches]
        start, end = vm.start + off, vm.start + off + ql
        # a tied-continuation note is normally just a sustain of the SAME sung syllable, with no
        # text of its own - but the engraver sometimes ties purely for pitch/duration while a NEW
        # syllable is still sung at the tie point (e.g. "...majd," tied into "s" at the same pitch);
        # merging it into the previous event would
        # silently drop that syllable's own text, so a tied note carrying its own lyric text is
        # kept as its own event instead of being folded into the sustain.
        has_text = any(ly.text for ly in el.lyrics)
        new = [pm for pm in pitches
               if not self._continues_tie(el, pm, vid, off, start, end, has_text, open_ties, own_stops, extended)]
        if not new:
            return
        ev = Ev(start, end, tuple(sorted(new)), staff, vid, vm.vidx,
                slur=staff == 0 and id(el) in self._slurred[0], slur_lh=staff == 1 and id(el) in self._slurred[1],
                fermata=_has_fermata(el))
        self._add_lyrics(ev, el)
        store.append(ev)
        for pm in new:
            if _tie_of(el, pm) in ('start', 'continue'):
                open_ties[(vid, pm)] = ev

    @staticmethod
    def _own_stops(els, m):
        return {(_voice_of(el), frac(el.getOffsetInHierarchy(m)), pm)
                for el in els if not isinstance(el, harmony.ChordSymbol)
                for pm in (p.midi for p in el.pitches) if _tie_of(el, pm) in ('stop', 'continue')}

    @staticmethod
    def _add_lyrics(ev, el):
        for ly in el.lyrics:
            if ly.text:
                ev.lyrics[int(ly.number or 1)] = (ly.text, ly.syllabic or 'single')

    @staticmethod
    def _continues_tie(el, pm, vid, off, start, end, has_text, open_ties, own_stops, extended):
        """True where pitch `pm` of `el` only continues an open tie (the earlier event is extended, nothing new)."""
        tie = _tie_of(el, pm)
        tkey = (vid, pm)
        if tkey not in open_ties and tie in ('stop', 'continue'):
            # the tie may change voice: song 139's last melody note is a voice-1 whole note tied into
            # the closing chord, which is written as one voice-2 chord; continue a same-pitch tie of
            # another voice that ends exactly here and is not continued by that voice itself
            tkey = next((k for k, ev_ in open_ties.items() if k[1] == pm and ev_.end == start
                         and (k[0], off, pm) not in own_stops), tkey)
        prev = open_ties.get(tkey)
        # a chord event continued at this onset by another pitch (of this element, or of another voice
        # when the voices split at the tie - song 39) is continued by this pitch too, to the longer end
        if (has_text or prev is None or not (prev.end == start or extended.get(id(prev)) == start)
                or tie not in ('stop', 'continue')):
            return False
        prev.end = max(prev.end, end)          # not extended yet: prev.end == start <= end
        prev.fermata = prev.fermata or _has_fermata(el)      # a fermata on the tied-to note holds the whole note
        extended[id(prev)] = start
        if tie == 'stop':
            del open_ties[tkey]
        return True

    def _add_chord(self, cs, start):
        try:
            root = cs.root().pitchClass
            bass = cs.bass().pitchClass if cs.bass() is not None else root
        except Exception:
            return
        suffix = cs.chordKindStr or ''
        rn = cs.root().name.replace('-', 'b')
        name = rn + suffix + (('/' + cs.bass().name.replace('-', 'b')) if bass != root else '')
        if self.chords and self.chords[-1].start == start:
            self.chords.pop()                                       # two symbols at one place: keep the last
        self.chords.append(Chord(start, root, bass, suffix, name))

    def _lines(self):
        """Printed lines of one pass: [(start, end)] on the virtual timeline."""
        out = []
        for vm in self.measures:
            if vm.sys_start:
                out.append([vm.start, vm.end])
            else:
                out[-1][1] = vm.end
        return [tuple(x) for x in out]

    # ------------------------------------------------------------------ queries
    @property
    def n_verses(self):
        return max(1, int(self.report.get('lyric_lines') or self.report.get('verses') or 1))

    def line_of(self, q):
        for i, (a, b) in enumerate(self.lines):
            if a <= q < b:
                return i
        return len(self.lines) - 1

    def measure_at(self, q):
        for vm in self.measures:
            if vm.start <= q < vm.end:
                return vm
        return self.measures[-1]

    def verse_text(self, ev, verse, line_verses):
        """(text, syllabic) the event sings in `verse`: for a line that has no text of that verse (a chorus
        printed once) the text of verse 1; in repeated sections the verse is the pass number."""
        vm = self.measures[ev.measure]
        v = vm.pass_no or verse
        li = self.line_of(ev.start)
        if v not in line_verses[li]:
            v = min(line_verses[li]) if line_verses[li] else v          # verse 1 where there is one: verses start at 1
        return ev.lyrics.get(v)

    def line_verses(self):
        """Per printed line the set of verse numbers that have text."""
        lv = [set() for _ in self.lines]
        for ev in self.rh_events:
            lv[self.line_of(ev.start)] |= set(ev.lyrics)
        return lv
