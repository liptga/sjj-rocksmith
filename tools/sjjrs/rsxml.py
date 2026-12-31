"""Rocksmith 2014 files: the timeline (bars, beat lines, count-in), instrument arrangement XML and vocals XML.

The Rocksmith audio is the recording with `shift` seconds of silence in front, so that the first (empty)
count-in bar starts at LEAD seconds; every time written to the XML files is a recording time plus `shift`.
A chord gets a sustain only on the bass or in a part with `sustain` set (rhythm_voices: a held voice shape).
The technique flags of arrange.Note / arrange.Strum are written as DLC Builder (Rocksmith2014.XML) writes them:
palmMute="1" (a palm-muted strum: on the chord and on every chordNote), harmonic="1" (a natural harmonic at the fret
touched; one at the 7th fret gets no sustain: SeventhFretHarmonicWithSustain), tremolo="1" (always with a sustain:
TechniqueNoteWithoutSustain), slap="1" and pluck="1" (the pop; both -1 when off); a harmonic strum (Strum.harmonic,
rhythm_harmonics) writes harmonic="1" on every chordNote (the 7th-fret ones without sustain); the arrangement
properties palmMutes, harmonics, tremolo and slapPop are 1 when a note (or strum) uses the technique. All flags off: the XML is unchanged.
A chord slide (Strum.slide_to, a fret offset) is written as DLC Builder accepts it without a link: slideTo = fret +
offset on every fretted chordNote (an open string, or one whose target would not be above the capo, keeps -1) with a
sustain over the strum (TechniqueNoteWithoutSustain), no linkNext; the next strum is struck as a chord of its own.
(A linked chord slide, linkNext on the chord and its chordNotes, needs single notes as its targets: DLC Builder's
checkLinkNext looks for the next *note* on each string, and removeUnnecessaryNotes drops targets without sustain.)
The arrangement property slides is 1 when a note or a chord note slides.
The fret-hand mute, as Rocksmith2014.XML writes it: a dead note (Note.mute) gets mute="1" and no sustain (it keeps its
fret and may be slapped / popped or accented); a scratch strum (Strum.mute, a chicken scratch) gets fretHandMute="1" on
the chord and mute="1" with no sustain (and no slide) on EVERY chordNote (DLC Builder's MutedStringInNonMutedChord: a
chord with only some strings muted is an error, BasicFixes drops those notes). The chord keeps the shape's own
template: neither DLC Builder nor the SNG conversion has a separate muted template, and fretHandMuteTemplates is
neither read nor written by it (written empty here). The arrangement property fretHandMutes is 1 when a note or a
strum is muted.
"""
import datetime
import re
from xml.sax.saxutils import escape

import numpy as np

from . import sections as SECTIONS
from .score import bar_length, pulse_length

LEAD = 6.0                                  # the count-in bar starts here (s)
BOOK = ('Songbook', 'Songbook')             # (artist, album) when the caller has none (sjj_rs.py reads the jwpub's)


def rs_title(number, title):
    from .arrange import rs_text
    return f'{number:03d} - {rs_text(title)}'


# --------------------------------------------------------------------------- timeline

def perf_bars(song, plan):
    """Bars of the performance: [(position, length, (num, den))]. The pickup of a verse completes the last,
    shorter bar of the section before it, so the bar grid stays regular."""
    pieces = []
    for si, seg in enumerate(plan.segments):
        for vm in song.measures:
            a, b = max(vm.start, seg.a), min(vm.end, seg.b)
            if b <= a:
                continue
            pieces.append({'pos': seg.pos + float(a - seg.a), 'len': float(b - a), 'ts': vm.ts, 'first': a == seg.a})
    bars = []
    for pc in pieces:
        B = float(bar_length(pc['ts']))
        if (bars and pc['first'] and pc['len'] < B - 1e-6 and bars[-1]['len'] < B - 1e-6
                and abs(bars[-1]['len'] + pc['len'] - B) < 1e-6
                and abs(bars[-1]['pos'] + bars[-1]['len'] - pc['pos']) < 1e-6):
            bars[-1]['len'] = B
            continue
        bars.append({'pos': pc['pos'], 'len': pc['len'], 'ts': pc['ts']})
    if bars:
        B = float(bar_length(bars[0]['ts']))
        if bars[0]['len'] < B - 1e-6:                      # a leading pickup is the end of a bar
            bars[0]['pos'] -= B - bars[0]['len']
            bars[0]['len'] = B
    return bars


class Timeline:
    def __init__(self, song, plan, lead=LEAD):
        self.song, self.plan = song, plan
        bars = perf_bars(song, plan)
        ts0 = bars[0]['ts']
        B0 = float(bar_length(ts0))
        bars.insert(0, {'pos': bars[0]['pos'] - B0, 'len': B0, 'ts': ts0})            # the empty count-in bar
        self.shift = lead - float(plan.time_at(bars[0]['pos']))
        self.audio_len = plan.duration + self.shift
        end = bars[-1]['pos'] + bars[-1]['len']
        ts = bars[-1]['ts']
        max_bars = len(bars) + int(self.audio_len / 0.5) + 1000     # generous but finite: a degenerate beat
        while float(plan.time_at(end)) + self.shift < self.audio_len + 0.5:            # keep the beats going
            if len(bars) > max_bars:          # grid tail (time_at stops advancing) must never spin forever
                raise ValueError(f'Timeline: more than {max_bars} trailing bars - the beat grid is degenerate')
            ln = float(bar_length(ts))
            bars.append({'pos': end, 'len': ln, 'ts': ts})
            end += ln
        self.bars = bars
        self.pos_end = end
        self.bar_pos = np.array([b['pos'] for b in bars])

    def t(self, pos):
        return float(self.plan.time_at(pos)) + self.shift

    def bar_index(self, pos):
        return int(max(0, np.searchsorted(self.bar_pos, pos + 1e-6, side='right') - 1))

    def bar_start_after(self, pos):
        """Time of the first bar line at or after `pos` (a pickup belongs to the phrase before it)."""
        i = self.bar_index(pos)
        if abs(self.bars[i]['pos'] - pos) > 1e-6 and i + 1 < len(self.bars):
            i += 1
        return self.t(self.bars[i]['pos'])

    def ebeats(self):
        """[(time, measure number or -1)]: one beat line per pulse (a dotted quarter in compound meters)."""
        out = []
        for k, b in enumerate(self.bars):
            pl = float(pulse_length(b['ts']))
            n = max(1, int(round(b['len'] / pl)))
            for j in range(n):
                out.append((self.t(b['pos'] + j * pl), k + 1 if j == 0 else -1))
        return out

    def beat_positions(self):
        out = []
        for b in self.bars:
            pl = float(pulse_length(b['ts']))
            n = max(1, int(round(b['len'] / pl)))
            out += [b['pos'] + j * pl for j in range(n)]
        return out

    def beat_seconds(self):
        """The recording's tempo: the median length in seconds of a beat (a pulse, see `ebeats`) over the sung part
        (the plan's unmuted verse segments, whose tempo the taps measure); None when that has no whole beat."""
        sung = [(s.pos, s.pos + s.length) for s in self.plan.segments if s.kind == 'verse' and not s.muted]
        lens = []
        for b in self.bars:
            pl = float(pulse_length(b['ts']))
            for j in range(max(1, int(round(b['len'] / pl)))):
                p = b['pos'] + j * pl
                if any(a - 1e-6 <= p and p + pl <= e + 1e-6 for a, e in sung):
                    lens.append(float(self.plan.time_at(p + pl) - self.plan.time_at(p)))
        return float(np.median(lens)) if lens else None


def seg_events(items, plan, get_start, get_end):
    """Map virtual-timeline items to performance positions: yields (segment index, item, pos start, pos end)."""
    for si, seg in enumerate(plan.segments):
        if seg.muted:
            continue
        for it in items:
            s, e = get_start(it), get_end(it)
            if seg.a <= s < seg.b:
                yield si, it, seg.pos + float(s - seg.a), seg.pos + float(min(e, seg.b) - seg.a)


# --------------------------------------------------------------------------- common XML pieces

def _f(x):
    return f'{x:.3f}'


def _note_attrs(**kw):
    d = {'linkNext': 0, 'accent': 0, 'bend': 0, 'fret': 0, 'hammerOn': 0, 'harmonic': 0, 'hopo': 0, 'ignore': 0, 'leftHand': -1, 'mute': 0,
             'palmMute': 0, 'pluck': -1, 'pullOff': 0, 'slap': -1, 'slideTo': -1, 'string': 0, 'sustain': '0.000', 'tremolo': 0,
             'harmonicPinch': 0, 'pickDirection': 0, 'rightHand': -1, 'slideUnpitchTo': -1, 'tap': 0, 'vibrato': 0}
    d.update(kw)
    order = ['time', 'linkNext', 'accent', 'bend', 'fret', 'hammerOn', 'harmonic', 'hopo', 'ignore', 'leftHand',
             'mute', 'palmMute', 'pluck', 'pullOff', 'slap', 'slideTo', 'string', 'sustain', 'tremolo',
             'harmonicPinch', 'pickDirection', 'rightHand', 'slideUnpitchTo', 'tap', 'vibrato']
    return ' '.join(f'{k}="{d[k]}"' for k in order if k in d)


def _anchors(points, slides=None):
    """points: [(time, fret)] or [(time, lowest, highest)] (a chord shape's fretted span) sorted -> [(time, fret)]
    where the 4-fret window of the hand has to move.

    slides: {time as written: (from fret, to fret)} of the slide targets (`_slide_targets`): the hand slides with the
    finger, so at the target the window moves by the slide's distance (DLC Builder's FingerChangeDuringSlide).

    A window holds a point when it covers the whole span: a double stop at frets 3 and 5 (song 140, bass_melody_chords)
    needs the window 2-5 or 3-6, not 1-4 that holds only its lowest fret. A new window is the one (among those holding
    the point) that covers the longest run of the points that follow, so the hand starts where the whole passage lies
    (song 144: frets 2-5 from the first note, not 1-4 and a shift at the first fret 5); this greedy choice also gives
    the fewest window moves. Ties keep the old rule: one fret below a note under the window, the lowest window from
    fret 1 otherwise."""
    spans = [(p[0], p[1], p[-1]) for p in points if p[-1] > 0]
    spans = [(t, lo if lo > 0 else hi, hi) for t, lo, hi in spans]

    out, cur = [], None
    for i, (t, lo, hi) in enumerate(spans):
        if slides and cur is not None and _f(t) in slides:
            src, dst = slides[_f(t)]
            cur = dst - src + cur
            out.append((t, cur))
        elif cur is None or not _window_holds(cur, lo, hi):
            cur = _new_window(spans, i, cur)
            out.append((t, cur))
    return out


def _window_holds(c, lo, hi):
    return c <= lo and hi <= c + 3


def _new_window(spans, i, cur):
    """The window (lowest fret) to start at span i, when the hand's window `cur` (or None) does not hold it."""
    _t, lo, hi = spans[i]
    cands = range(max(1, hi - 3), lo + 1) or range(lo, lo + 1)   # a span wider than the window: from its lowest
    # moving down: near one fret below the span; else the lowest window that holds it
    default = max(1, lo - 1) if cur is not None and lo < cur else cands[0]

    def run(c):
        n = 0
        while i + n < len(spans) and _window_holds(c, *spans[i + n][1:]):
            n += 1
        return n
    return max(cands, key=lambda c: (run(c), -abs(c - default)))


def _increasing(items, time_of):
    """The items whose time is strictly greater than that of the last kept one."""
    kept, last = [], -1.0
    for it in items:
        if time_of(it) > last + 1e-6:
            kept.append(it)
            last = time_of(it)
    return kept


def _line_phrases(tl, seg, song):
    """(time, phrase name) of every song line that overlaps the segment."""
    base = {'intro': 'intro', 'verse': 'line', 'interlude': 'inter', 'outro': 'outro'}[seg.kind]
    out = []
    for li, (a, b) in enumerate(song.lines):
        if b <= seg.a or a >= seg.b:
            continue
        pos = seg.pos + float(max(a, seg.a) - seg.a)
        out.append((tl.bar_start_after(pos), f'{base}{li + 1}'))
    return out


def _structure(tl, song, song_sections=None):
    """phrases, phraseIterations and sections of the arrangement. song_sections: the song's section list
    (sjjrs.sections.song_sections) to split every verse segment by, or None for one section per segment."""
    plan = tl.plan
    names, pits = [], []
    sections = []

    def phrase(name):
        if name not in names:
            names.append(name)
        return names.index(name)

    pits.append((tl.t(tl.bars[0]['pos']), phrase('COUNT')))
    for seg in plan.segments:
        if song_sections is not None and seg.kind == 'verse':
            sections += [(name, tl.bar_start_after(seg.pos + float(q - seg.a)))
                         for q, name in SECTIONS.in_segment(song_sections, seg.a, seg.b)]
        else:
            sections.append((seg.kind, tl.bar_start_after(seg.pos)))
        pits += [(t, phrase(name)) for t, name in _line_phrases(tl, seg, song)]
    end_t = tl.bar_start_after(plan.segments[-1].pos + plan.segments[-1].length)
    pits.append((end_t, phrase('END')))
    clean = _increasing(pits, lambda x: x[0])
    secs, number = [], {}
    for k, (name, t) in enumerate(sections):
        t0 = tl.t(tl.bars[0]['pos']) if k == 0 else t
        number[name] = number.get(name, 0) + 1
        secs.append((name, number[name], t0))
    # the first section starts with the count-in; sections need increasing, distinct times
    dedup = _increasing(sorted(secs, key=lambda x: x[2]), lambda x: x[2])
    dedup.append(('noguitar', 1, end_t))
    return names, clean, dedup


def _head(arr_name, title, sort_title, book, tl, capo, props, avg_tempo, tuning=(0,) * 6):
    artist, album = book
    now = datetime.datetime.now().strftime('%m-%d-%y %H:%M')
    return f'''<?xml version="1.0" encoding="utf-8"?>
<song version="8">
  <title>{escape(title)}</title>
  <arrangement>{arr_name}</arrangement>
  <part>1</part>
  <offset>{-LEAD:.3f}</offset>
  <centOffset>0</centOffset>
  <songLength>{_f(tl.audio_len)}</songLength>
  <songNameSort>{escape(sort_title)}</songNameSort>
  <startBeat>{_f(LEAD)}</startBeat>
  <averageTempo>{avg_tempo:.3f}</averageTempo>
  <tuning {' '.join(f'string{i}="{t}"' for i, t in enumerate(tuning))} />
  <capo>{capo}</capo>
  <artistName>{escape(artist)}</artistName>
  <artistNameSort>{escape(artist)}</artistNameSort>
  <albumName>{escape(album)}</albumName>
  <albumNameSort>{escape(album)}</albumNameSort>
  <albumYear>2016</albumYear>
  <crowdSpeed>1</crowdSpeed>
  <arrangementProperties {' '.join(f'{k}="{v}"' for k, v in props.items())} />
  <lastConversionDateTime>{now}</lastConversionDateTime>
'''


def _props(path, represent, bonus, **extra):
    d = {'represent': represent, 'bonusArr': bonus, 'standardTuning': 1, 'nonStandardChords': 0, 'barreChords': 0,
             'powerChords': 0, 'dropDPower': 0, 'openChords': 0, 'fingerPicking': 0, 'pickDirection': 0, 'doubleStops': 0,
             'palmMutes': 0, 'harmonics': 0, 'pinchHarmonics': 0, 'hopo': 0, 'tremolo': 0, 'slides': 0, 'unpitchedSlides': 0, 'bends': 0,
             'tapping': 0, 'vibrato': 0, 'fretHandMutes': 0, 'slapPop': 0, 'twoFingerPicking': 0, 'fifthsAndOctaves': 0,
             'syncopation': 0, 'bassPick': 0, 'sustain': 0, 'pathLead': int(path == 'lead'), 'pathRhythm': int(path == 'rhythm'),
             'pathBass': int(path == 'bass'), 'routeMask': {'lead': 1, 'rhythm': 2, 'bass': 4}[path]}
    d.update(extra)
    return d


# --------------------------------------------------------------------------- instrument arrangements

VIBRATO = 80                                               # the usual vibrato value of official arrangements
BEND_AT = 1 / 3                                            # a bend reaches its step this share into the sustain


SUSTAIN_QUARTERS = 1                                       # a quarter note or longer is always sustained


def _keeps_sustain(seconds, quarters, min_sustain):
    """True when a note or chord shows its length: a quarter or more in the score (whatever the tempo and the taps
    make of it in seconds), or a shorter one that lasts `min_sustain` seconds in a slow song."""
    return quarters >= SUSTAIN_QUARTERS - 1e-6 or seconds >= min_sustain


def _single_note_attrs(n, ts_, te_, path, quarters):
    """The attributes of one single note from `ts_` to `te_` (`quarters`: its length in the score; sustain, vibrato,
    pick direction, chord hammer-on)."""
    d = te_ - ts_
    min_sustain = 0.6 if path == 'bass' else 0.45
    tremolo = getattr(n, 'tremolo', False)
    bend = getattr(n, 'bend', 0)
    sus = d * 0.92 if _keeps_sustain(d, quarters, min_sustain) or n.vibrato or tremolo or bend else 0.0
    if getattr(n, 'harmonic', False) and n.fret == 7:     # DLC Builder's SeventhFretHarmonicWithSustain
        sus = 0.0
    if getattr(n, 'mute', False):                         # a dead note: a click, nothing rings
        sus = 0.0
    attrs = {"time": _f(ts_), "fret": n.fret, "leftHand": n.finger, "string": n.string, "sustain": _f(sus)}
    if n.vibrato:
        attrs['vibrato'] = VIBRATO
    if bend:                                              # the bend's peak (in half steps) a third into the note
        attrs.update(bend=bend, bendValues=[(_f(ts_ + sus * BEND_AT), f'{bend:.3f}')])
    attrs.update(_hand_flags(n))
    if n.pick_up:
        attrs['pickDirection'] = 1
    if 0 <= n.hopo_from != n.fret:                  # from a chord's fret (rhythm_full's sus resolution)
        attrs.update({'hammerOn' if n.fret > n.hopo_from else 'pullOff': 1, 'hopo': 1})
    return attrs


TECHNIQUE_ATTRS = (('palmMute', 'palm_mute'), ('harmonic', 'harmonic'), ('tremolo', 'tremolo'), ('slap', 'slap'),
                   ('pluck', 'pop'), ('mute', 'mute'))     # (XML attribute, Note flag); pluck is Rocksmith's pop,
                                                           # mute the fret-hand mute (a dead note)


def _hand_flags(n):
    """{XML attribute: 1} of the palm mute / harmonic / tremolo / slap / pop / fret-hand mute flags a note sets (none
    when all are off)."""
    return {k: 1 for k, a in TECHNIQUE_ATTRS if getattr(n, a, False)}


def _link_legato(attrs, prev_note, n, anchor_pts):
    """Make `attrs` a hammer-on / pull-off from `prev_note`; the last anchor point then spans both frets when they fit."""
    attrs.update({'hammerOn' if n.fret > prev_note.fret else 'pullOff': 1, 'hopo': 1})
    if prev_note.fret > 0 and n.fret > 0 and abs(prev_note.fret - n.fret) <= 3:     # fits the 4-fret window
        t0 = anchor_pts[-1][0]
        anchor_pts[-1] = (t0, min(prev_note.fret, n.fret), max(prev_note.fret, n.fret))


FALL_OFF_FRETS = 5                                         # the unpitched slide of a fall-off goes this many frets down
FALL_OFF_MIN_FRET = 3                                      # a note below this fret stays plain (nothing to slide down)
FALL_OFF_MIN_SLIDE = 0.12                                  # seconds: a shorter slide part is not worth a note


def _split_fall_off(attrs, te_, beat):
    """[held, slide] attributes of a `fall_off` note whose plain attributes are `attrs` (ends at `te_`; `beat`: a pulse in
    seconds), or [attrs] when it stays whole (fret below 3, no sustain, or too short to split). The held part keeps
    the note's vibrato and links (linkNext, sustain ending exactly at the slide part, IncorrectLinkNext) into the
    slide part: the same string and fret, the last quarter of the note (at most one pulse), `slideUnpitchTo` fret - 5
    (at least 1) and a sustain; no vibrato, no linkNext (UnpitchedSlideWithLinkNext)."""
    ts_ = float(attrs['time'])
    slide_len = min((te_ - ts_) / 4, beat)
    if attrs['fret'] < FALL_OFF_MIN_FRET or slide_len < FALL_OFF_MIN_SLIDE or float(attrs['sustain']) <= slide_len:
        return [attrs]
    split = te_ - slide_len
    held = {**attrs, 'linkNext': 1, 'sustain': _f(split - ts_)}
    slide = {**attrs, 'time': _f(split), 'sustain': _f(slide_len * 0.92), 'slideUnpitchTo': max(1, attrs['fret'] - FALL_OFF_FRETS)}
    for k in ('vibrato', 'pickDirection', 'hammerOn', 'pullOff', 'hopo'):
        slide.pop(k, None)
    return [held, slide]


def _link_slide(notes, attrs, prev_note, n, phrase_times):
    """Turn the last of `notes` into a slide (slideTo + linkNext, sustain up to `attrs`) into note `n` after `prev_note`
    unless one is an open string, a phrase starts during the sustain or it already ends in an unpitched slide."""
    if (prev_note.fret > 0 and n.fret > 0
            and not _phrase_inside(notes[-1][1]['time'], attrs['time'], phrase_times)
            and 'slideUnpitchTo' not in notes[-1][1]):
        src = notes[-1][1]
        src.update(slideTo=n.fret, linkNext=1, sustain=_f(float(attrs['time']) - float(src['time'])))


def _note_parts(attrs, ts_, te_, beat, fall_off, phrase_times):
    """[(time, attributes)] of one note: two for a `fall_off` note that splits (and no phrase starts inside), else one."""
    parts = _split_fall_off(attrs, te_, beat) if fall_off else [attrs]
    if len(parts) == 2 and _phrase_inside(parts[0]['time'], parts[1]['time'], phrase_times):
        parts = [attrs]
    return [(ts_, parts[0])] + [(float(q['time']), q) for q in parts[1:]]


def _note_events(part, tl, plan, path, phrase_times=frozenset()):
    """([(time, note attributes)], [(time, lowest fret, highest fret)] anchor points) of the single notes of `part`.
    A `legato` note gets hammerOn / pullOff + hopo only when the note before it on the timeline is its score
    predecessor (same segment, no gap) on the same string at another fret (DLC Builder's HopoIntoSameNote); the
    anchor point of that predecessor then spans both frets (when they fit one position), so the hand takes a position
    that holds the pair. A `slide` note under the same condition turns its predecessor into slideTo + linkNext with a
    sustain that ends exactly at it (IncorrectLinkNext), unless one of the two is an open string (no finger to slide;
    DLC Builder's FingerChangeDuringSlide) or a phrase starts during the sustain or at the note (`_phrase_inside`,
    `phrase_times`: the phrase iteration times as written). A `vibrato` note always gets a sustain
    (TechniqueNoteWithoutSustain). A note with `hopo_from` (a chord's fret on its string) is a hammer-on / pull-off
    from that chord. A `fall_off` note fretted at 3 or higher becomes two notes (`_split_fall_off`: the held part and
    the unpitched slide down), unless a slide into the next note needs the note whole or a phrase starts during the held
    part or at the slide part (`_phrase_inside`)."""
    notes, anchor_pts, prev = [], [], None
    beat = float(np.median(np.diff(plan.times))) if len(plan.times) > 2 else 0.75
    for si, n, ps, pe in seg_events(part.notes or [], plan, lambda n: n.start, lambda n: n.end):
        ts_, te_ = tl.t(ps), tl.t(pe)
        attrs = _single_note_attrs(n, ts_, te_, path, pe - ps)
        if n.legato and _hopo_from(prev, si, n):
            _link_legato(attrs, prev[1], n, anchor_pts)
        if n.slide and _hopo_from(prev, si, n):
            _link_slide(notes, attrs, prev[1], n, phrase_times)
        notes.extend(_note_parts(attrs, ts_, te_, beat, n.fall_off, phrase_times))
        anchor_pts.append((ts_, n.fret, n.fret))
        prev = (si, n)
    return notes, anchor_pts


def _slide_targets(notes):
    """{time as written: (from fret, to fret)} of the notes a slide links into (notes: sorted [(time, attributes)])."""
    return {b['time']: (a['fret'], a['slideTo']) for (_, a), (_, b) in zip(notes, notes[1:]) if 'slideTo' in a}


def _phrase_inside(t0, t1, phrase_times):
    """True when a phrase iteration starts after the linked note at `t0` and no later than the note it links into at
    `t1` (times as written), i.e. during the linked note's sustain: DLC Builder's PhraseChangeOnLinkNextNote."""
    a, b = float(t0), float(t1)
    return any(a < float(p) <= b for p in phrase_times)


def _hopo_from(prev, si, n):
    """True when `prev` (segment index, note), the note before `n` on the timeline, is its score predecessor in the
    same segment, directly before it, on the same string at another fret."""
    return (prev is not None and prev[0] == si and prev[1].end == n.start and prev[1].string == n.string
            and prev[1].fret != n.fret)


def _anchor_at(anchors, t):
    """The fret of the anchor active at time t (the first one before any)."""
    return next((f for at, f in reversed(anchors) if at <= t + 1e-6), anchors[0][1])


SIMANDL_BELOW = 7                                          # bass positions below this fret: Simandl fingering (analysis 5.2)
SIMANDL = (1, 2, 4, 4)                                     # finger per fret above the anchor; the 4th fret is a stretch of
                                                           # the little finger (the anchor window is 4 frets wide)


def _finger(fret, anchor, bass, short_scale=False):
    """The left-hand finger of a fretted note in the position starting at `anchor`: one finger per fret, on the bass
    in the low positions (wide fret spacing) Simandl's 1-2-4 (the ring finger helps the little one). On a short-scale
    bass (`short_scale`) the frets are close enough everywhere: one finger per fret."""
    offset = min(3, max(0, fret - anchor))
    return SIMANDL[offset] if bass and not short_scale and anchor < SIMANDL_BELOW else offset + 1


def _hand_techniques(notes, anchors, bass=False, short_scale=False, capo=0):
    """Every part: the finger of every fretted single note from the active anchor (`_finger`: finger 1 at the anchor
    fret; open strings, also those at the `capo`, none; a note that already has a finger, from a chord template or a
    grace note, keeps it), and a fretted pull-off loses its flags where an anchor starts (PositionShiftIntoPullOff:
    the hand cannot move into a pull-off)."""
    starts = {_f(t) for t, _ in anchors}
    for t, a in notes:
        if a['fret'] > max(0, capo):
            if a['leftHand'] == -1:
                a['leftHand'] = _finger(a['fret'], _anchor_at(anchors, t), bass, short_scale)
            if a.get('pullOff') and a['time'] in starts:
                a.update(pullOff=0, hopo=0)


def _render_notes(notes):
    """[(time, note xml)]; a bent note (`bendValues` [(time, step)] in its attributes) gets its bendValues element."""
    out = []
    for t, a in notes:
        bends = a.get('bendValues')
        if not bends:
            out.append((t, '        <note ' + _note_attrs(**a) + ' />\n'))
            continue
        values = ''.join(f'            <bendValue time="{bt}" step="{st}" />\n' for bt, st in bends)
        out.append((t, f'        <note {_note_attrs(**a)}>\n          <bendValues count="{len(bends)}">\n{values}'
                       '          </bendValues>\n        </note>\n'))
    return out


def _strum_xml(part, st, t0, t1, sustained):
    """The chord xml of one strum `st` of `part` from `t0` to `t1` seconds (`sustained`: it shows its length)."""
    tpl = part.templates[st.chord]
    sus = (t1 - t0) * 0.92 if sustained else 0.0
    acc = int(st.accent)
    pm = int(getattr(st, 'palm_mute', False))
    harm = {'harmonic': 1} if getattr(st, 'harmonic', False) else {}
    fhm = int(getattr(st, 'mute', False))             # a scratch: every chord note muted, nothing rings or slides
    off = None if fhm else getattr(st, 'slide_to', None)
    mute = {'mute': 1} if fhm else {}
    body = ''.join('          <chordNote ' + _note_attrs(**{'time': _f(t0), 'accent': acc, 'fret': fr, 'string': s,
                                                            'sustain': _f(0.0 if (harm and fr == 7) or fhm else sus),
                                                            'palmMute': pm, **harm, **mute,
                                                            **_chord_slide(fr, off, part.capo, t1 - t0)})
                   + ' />\n' for s, fr in enumerate(tpl.frets) if fr >= 0)
    return (f'        <chord time="{_f(t0)}" linkNext="0" accent="{acc}" chordId="{st.chord}" '
            f'fretHandMute="{fhm}" highDensity="0" ignore="0" palmMute="{pm}" hopo="0" '
            f'strum="{"up" if st.up else "down"}">\n'
            f'{body}        </chord>\n')


def _chord_events(part, tl, plan, path):
    """[(time, chord xml)] of the strummed chords of `part`."""
    chords_xml = []
    held = getattr(part, 'sustain', False)              # a held shape (rhythm_voices) keeps its length, as a note does
    min_sustain = 0.6 if path == 'bass' else 0.45
    for si, st, ps, pe in seg_events(part.strums, plan, lambda s: s.start, lambda s: s.end):
        t0, t1 = tl.t(ps), tl.t(pe)
        sustained = (path == 'bass' or held) and _keeps_sustain(t1 - t0, pe - ps, min_sustain)
        chords_xml.append((t0, _strum_xml(part, st, t0, t1, sustained)))
    return chords_xml


CHORD_SLIDE_SUSTAIN = 0.92                                 # a sliding chord note's sustain: this share of the strum


def _chord_slide(fret, offset, capo, length):
    """{slideTo, sustain} of one chord note of a strum that slides by `offset` frets ({} when it does not slide: no
    offset, an open string, or a target not above the capo or beyond fret 24); `length`: the strum in seconds."""
    floor = max(0, capo)
    if not offset or fret <= floor or not floor < fret + offset <= 24:
        return {}
    return {'slideTo': fret + offset, 'sustain': _f(max(length * CHORD_SLIDE_SUSTAIN, 0.005))}


def chord_slides(chords_xml):
    """True when a chord of `chords_xml` ([(time, chord xml)]) has a sliding chord note."""
    return any(re.search(r'slideTo="\d', x) for _, x in chords_xml)


def _hand_shape_spans(part, tl, plan, chords_xml, notes_xml):
    """[[start, end, chord id]] of the hand shapes of the regions of `part`."""
    shapes_raw = []
    for reg in plan.segments:
        for (a, b, cid) in part.regions:
            if not (reg.a <= a < reg.b):
                continue
            s_t = tl.t(reg.pos + float(a - reg.a))
            e_t = tl.t(reg.pos + float(min(b, reg.b) - reg.a))
            strikes = [t for t, _ in chords_xml + notes_xml if s_t - 1e-6 <= t < e_t - 1e-6]   # an arpeggio's notes too
            if not strikes:
                continue
            e_t = max(e_t - 0.02, strikes[-1] + 0.1)
            shapes_raw.append([s_t, e_t, cid])
    return shapes_raw


def _shape_anchor_points(part, shapes_raw):
    """[(start, lowest fret, highest fret)] of the hand shapes that have fretted strings."""
    pts = []
    for s_t, _, cid in shapes_raw:
        fr = [f for f in part.templates[cid].frets if f > 0]
        if fr:
            pts.append((s_t, min(fr), max(fr)))
    return pts


def _instrument_props(part, path, represent, bonus, hopo=False, slides=False, vibrato=False, unpitched=False):
    """The arrangementProperties of one instrument arrangement (`hopo`, `slides`, `vibrato`, `unpitched`: a note has a
    hammer-on / pull-off, a slide, vibrato, a fall-off's unpitched slide; pickDirection: a note is picked upwards;
    palmMutes / harmonics / tremolo / slapPop: `technique_flags`)."""
    bass = path == 'bass'
    held = getattr(part, 'sustain', False)
    extra = {k: 1 for k, on in (('hopo', hopo), ('slides', slides), ('vibrato', vibrato),
                                       ('unpitchedSlides', unpitched)) if on}
    extra.update(technique_flags(part))
    return _props(path, represent, bonus, **extra,
                  barreChords=int(any(t.barre for t in part.templates)),
                  openChords=int(any(0 in t.frets for t in part.templates)),
                  fingerPicking=int(bass or part.name in ('rhythm_finger', 'rhythm_arp', 'rhythm_arp_expr', 'rhythm_travis',
                                                         'rhythm_roll', 'rhythm_bossa', 'rhythm_bossa_expr')), sustain=int(bass or held),
                  powerChords=int(part.name in ('rhythm_power', 'rhythm_chug')),
                  standardTuning=int(not any(part.tuning)), dropDPower=int(bass and part.tuning[0] == -2),
                  doubleStops=int((bass or held) and bool(part.strums)),
                  fifthsAndOctaves=int(bass and bool(part.strums)),
                  pickDirection=int(any(getattr(n, 'pick_up', False) for n in part.notes or [])))


def technique_flags(part):
    """{arrangement property: 1} of the palm mute (a note or a strum), harmonic, tremolo, slap / pop, fret-hand mute
    (a dead note or a scratch strum) and bend techniques `part` uses (DLC Builder writes these properties as 0 / 1 flags)."""
    notes = part.notes or []
    on = {'palmMutes': any(getattr(x, 'palm_mute', False) for x in [*notes, *(part.strums or [])]),
          'harmonics': any(getattr(x, 'harmonic', False) for x in [*notes, *(part.strums or [])]),
          'tremolo': any(getattr(n, 'tremolo', False) for n in notes),
          'slapPop': any(getattr(n, 'slap', False) or getattr(n, 'pop', False) for n in notes),
          'fretHandMutes': any(getattr(x, 'mute', False) for x in [*notes, *(part.strums or [])]),
          'bends': any(getattr(n, 'bend', 0) for n in notes)}
    return {k: 1 for k, v in on.items() if v}


def _chord_templates_xml(templates):
    """The chordTemplate lines of `templates`; an arpeggio shape's display name ends in '-arp' (Rocksmith's marker)."""
    out = ''
    for t in templates:
        fing = ' '.join(f'finger{i}="{f}"' for i, f in enumerate(t.fingers))
        frs = ' '.join(f'fret{i}="{f}"' for i, f in enumerate(t.frets))
        nm = escape(t.name)
        disp = nm + '-arp' if t.arp else nm
        out += f'    <chordTemplate chordName="{nm}" displayName="{disp}" {fing} {frs} />\n'
    return out


def instrument_xml(part, tl, song, number, title, arr_name, path, represent=1, bonus=0, book=BOOK, sections=None):
    """XML text of one lead / rhythm / bass arrangement. Single notes and strummed chords. `book`: (artist, album),
    the songbook's names (jwpub_align.book_names). `sections`: the song's section list (sjjrs.sections.song_sections)
    to split the verses into verse / chorus / bridge / ... sections; None (the existing variants) keeps one section
    per plan segment."""
    plan = tl.plan
    names, pits, secs = _structure(tl, song, sections)
    ebeats = tl.ebeats()
    notes_xml, note_anchor_pts = _note_events(part, tl, plan, path,     # attributes; rendered once anchors exist
                                              {_f(t) for t, _ in pits})
    chords_xml, shapes_raw = [], []
    if part.strums or part.regions:
        chords_xml = _chord_events(part, tl, plan, path)
        shapes_raw = _hand_shape_spans(part, tl, plan, chords_xml, notes_xml)
    notes_xml.sort(key=lambda x: x[0])
    chords_xml.sort(key=lambda x: x[0])
    shapes_raw.sort(key=lambda x: x[0])
    for i in range(len(shapes_raw) - 1):
        # widened shapes may not overlap (DLC Builder's AnchorInsideHandShape)
        shapes_raw[i][1] = min(shapes_raw[i][1], shapes_raw[i + 1][0])
    shapes_xml = [(s_t, f'      <handShape chordId="{cid}" endTime="{_f(e_t)}" startTime="{_f(s_t)}" />\n')
                 for s_t, e_t, cid in shapes_raw]
    shape_spans = [(s_t, e_t) for s_t, e_t, _ in shapes_raw]
    shape_anchor_pts = _shape_anchor_points(part, shapes_raw)
    # a note inside an active hand shape (rhythm_finger's arpeggio) doesn't get its own anchor: the shape's
    # already covers the hand position for its whole span, and an anchor strictly inside one fails DLC Builder's check
    note_anchor_pts = [p for p in note_anchor_pts if not any(s <= p[0] < e for s, e in shape_spans)]
    anchor_pts = sorted(note_anchor_pts + shape_anchor_pts)
    anchors = _anchors(anchor_pts, _slide_targets(notes_xml))
    first = tl.t(tl.bars[0]['pos'])
    anchors.insert(0, (first, anchors[0][1] if anchors else 1))
    _hand_techniques(notes_xml, anchors, path == 'bass', getattr(song, 'bass_short_scale', False), part.capo)
    techniques = {k: any(a.get(k) for _, a in notes_xml) for k in ('hopo', 'vibrato')}
    techniques['slides'] = any(a.get('slideTo', -1) >= 0 for _, a in notes_xml) or chord_slides(chords_xml)
    techniques['unpitched'] = any(a.get('slideUnpitchTo', -1) >= 0 for _, a in notes_xml)
    notes_xml = _render_notes(notes_xml)
    # the first phrase (the count-in) must be empty, so a pickup before the first bar line starts the next phrase
    events = [x[0] for x in notes_xml + chords_xml]
    if events and len(pits) > 2 and pits[1][0] > min(events) + 1e-6:
        pits = [pits[0], (min(events), pits[1][1])] + pits[2:]
    anc_xml = ''.join(f'        <anchor time="{_f(t)}" fret="{f}" width="4.000" />\n' for t, f in anchors)
    props = _instrument_props(part, path, represent, bonus, techniques['hopo'], techniques['slides'],
                              techniques['vibrato'], techniques['unpitched'])
    avg = 60.0 / float(np.median(np.diff(tl.plan.times))) if len(tl.plan.times) > 2 else 80.0
    title_rs = rs_title(number, title)
    out = _head(arr_name, title_rs, title_rs, book, tl, part.capo, props, avg, part.tuning)
    out += f'  <phrases count="{len(names)}">\n'
    out += ''.join(f'    <phrase disparity="0" ignore="0" maxDifficulty="0" name="{n}" solo="0" />\n' for n in names)
    out += '  </phrases>\n'
    out += f'  <phraseIterations count="{len(pits)}">\n'
    out += ''.join(f'    <phraseIteration time="{_f(t)}" phraseId="{pid}" variation="" />\n' for t, pid in pits)
    out += '  </phraseIterations>\n  <newLinkedDiffs count="0" />\n  <linkedDiffs count="0" />\n  <phraseProperties count="0" />\n'
    out += f'  <chordTemplates count="{len(part.templates)}">\n'
    out += _chord_templates_xml(part.templates)
    out += '  </chordTemplates>\n  <fretHandMuteTemplates count="0" />\n'
    out += f'  <ebeats count="{len(ebeats)}">\n'
    out += ''.join(f'    <ebeat time="{_f(t)}" measure="{m}" />\n' for t, m in ebeats)
    out += '  </ebeats>\n'
    out += f'  <sections count="{len(secs)}">\n'
    out += ''.join(f'    <section name="{n}" number="{k}" startTime="{_f(t)}" />\n' for n, k, t in secs)
    out += '  </sections>\n  <events count="0" />\n'
    out += ('  <transcriptionTrack difficulty="-1">\n    <notes count="0" />\n    <chords count="0" />\n'
            '    <anchors count="0" />\n    <handShapes count="0" />\n  </transcriptionTrack>\n')
    out += '  <levels count="1">\n    <level difficulty="0">\n'
    out += f'      <notes count="{len(notes_xml)}">\n{"".join(x for _, x in notes_xml)}      </notes>\n'
    out += f'      <chords count="{len(chords_xml)}">\n{"".join(x for _, x in chords_xml)}      </chords>\n'
    out += f'      <anchors count="{len(anchors)}">\n{anc_xml}      </anchors>\n'
    out += f'      <handShapes count="{len(shapes_xml)}">\n{"".join(x for _, x in shapes_xml)}      </handShapes>\n'
    out += '    </level>\n  </levels>\n</song>\n'
    return out


# --------------------------------------------------------------------------- vocals

# An empty lyric line: a plain space, then the line end. DLC Builder accepts only the characters of the game's lyric font
# (VocalsChecker.LyricsCharset of Rocksmith2014.NET), which has no no-break space, so the plain space is kept explicitly.
EMPTY_LINE = ' +'


def vocals_xml(items, tl):
    """items: [(position start, position end, lyric)] on the performance timeline. A syllable with spaces
    (a word that has no note of its own, like the elided 's' in 's ne-') is split over its note."""
    rows = []
    for ps, pe, text in items:
        t0, t1 = tl.t(ps), tl.t(pe)
        words = [EMPTY_LINE] if text == EMPTY_LINE else text.split()
        if not words:
            continue
        if len(words) == 1:
            rows.append((t0, max(0.05, t1 - t0), words[0]))
            continue
        d = max(t1 - t0, 0.2)
        small = min(0.12 * (len(words) - 1), 0.4 * d)              # the leading short words take a little time
        step = small / (len(words) - 1)
        for k, w in enumerate(words[:-1]):
            rows.append((t0 + k * step, max(0.05, step * 0.9), w))
        rows.append((t0 + small, max(0.05, d - small), words[-1]))
    rows.sort(key=lambda r: r[0])
    out = f'<?xml version="1.0" encoding="utf-8"?>\n<vocals count="{len(rows)}">\n'
    out += ''.join(f'  <vocal time="{_f(t)}" note="254" length="{_f(d)}" lyric="{escape(w, {chr(34): "&quot;"})}" />\n'
                   for t, d, w in rows)
    out += '</vocals>\n'
    return out, len(rows)
