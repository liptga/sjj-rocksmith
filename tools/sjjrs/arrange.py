"""The four instrument parts and the vocals, as events on the song's virtual timeline.

lead           the top voice of the right hand (the melody), single notes
lead_harmony   the melody with the diatonic third below it as a double stop on the next lower string, the sixth below
               (one string skipped) where the third does not fit, short notes single (build_lead_harmony)
lead_ska       lead_harmony with horn-section staccato: notes and double stops shorter than two pulses (not a line's last,
               not under a fermata) cut short, the long ones held (build_lead_ska, staccato_flags)
lead_chord_melody  the melody on top of two or three tones of the printed chord on every note that starts a beat or a
               chord, on the next lower strings; off-beat notes single (build_lead_chord_melody)
lead_descant   a generated descant above the melody (hymnvoices.descant), single notes (build_lead_descant)
lead_tremolo   the lead's notes, the ones of two pulses or more (or with a fermata) tremolo picked (build_lead_tremolo)
lead_fills     the lead's notes with a pentatonic lick (varied rhythm figures) where a line ends on a long note, leading into the next
               line (call and response; build_lead_fills); where few lines qualify, shorter licks after held notes
               inside the lines and on the last note too (_more_fills)
rhythm      the chord symbols as printed (slash chords, sevenths, sus, add9 ...), strummed on every beat
rhythm_simple  plain major / minor triads, short changes merged, with the capo that makes them easiest
rhythm_voices  the alto and tenor voices of a four-part score as written (innervoices), two-note shapes held
rhythm_voices_simple  the same voices one shape per beat (and per chord change), held; passing notes left out
rhythm_voices_bass  alto, tenor and the bass voice as written, the bass on the low strings (up an octave or left out
                    where the three notes do not fit one hand)
rhythm_chug    rock rhythm: rhythm_power's power chords in palm-muted eighths, the first strum of every chord and of
               every bar open and accented (build_rhythm_chug)
rhythm_walk_comp  jazz comping: the walking bass line on the low strings on beats 1 and 3, short triad stabs on G-B-E
                  within reach of the bass note's fret on the other beats (build_rhythm_walk_comp)
rhythm_ska     the ska skank: short, choked upstroke triads on G-B-E off the beat (the "and" of every beat) at a fast
               recording tempo, on the backbeat at a slow one (build_rhythm_ska, ska_mode)
rhythm_funk    the funk chicken scratch: short accented stabs of the printed chord on the top strings on a few syncopated
               sixteenths, fret-hand-muted scratches on most of the others, down and up strokes alternating; eighths
               where the recording is too fast (build_rhythm_funk, FUNK_PATTERNS)
rhythm_travis  Travis picking of the fingerstyle shapes: the thumb alternating bass string and alternate bass on the
               beats, the two top strings on the "and"s, a pinch on beat 1 (build_rhythm_travis)
rhythm_carter  Carter style: the boom-chick with a scale run on the low strings into the next chord's bass note on about
               one chord change in three and on every change into a section (build_rhythm_carter)
rhythm_arp_expr  rhythm_arp with fingerstyle ornaments on one string each (hammer-on from a scale tone, pull-off, slide
               into the bass note, vibrato at a section end, a closing open string as its 12th-fret harmonic), at
               most one per bar (build_rhythm_arp_expr)
rhythm_roll    banjo rolls over the fingerstyle shapes: the forward roll T i m in eighths (4/4 grouped 3-3-2), the
               backward roll m i T in the last bar of a chord of two bars or more (build_rhythm_roll)
rhythm_bossa   bossa nova comping on rhythm_full's shapes: the thumb on 1 and 3, short treble chords on the two-bar
               syncopation (1, 2&, 4 | 1&, 3), the jazz waltz in 3/4 (build_rhythm_bossa)
rhythm_bossa_expr  rhythm_bossa with, now and then, the next chord's treble a fret above (or below) in the last beat
               before a chord change, sliding into the next chord, and rare colour tones (6, 9, maj7 / m7) that
               never clash with the melody (build_rhythm_bossa_expr, bossa_colour_pick)
rhythm_harmonics  natural harmonics of the chord tones: 2-3 at one fret on neighbouring strings struck together and held,
               else a single one (build_rhythm_harmonics)
bass          the lowest voice of the left hand, an octave lower (the logic of score2bass.py)
bass_eighths / bass_octaves  the chord roots in steady eighths / root and octave alternating (eighth_line)
bass_octaves_expr  bass_octaves with ghost octaves, approach notes, line-end fills where the melody rests, a slide
               into the one now and then and a falling-off last note (build_bass_octaves_expr)
bass_slap     bass_octaves played slap (the root, thumb) and pop (the octave, finger) in the thumb-and-pop position
bass_slap_expr  the funk slap bass: a sixteenth groove of slapped roots, dead notes and popped octaves (SLAP_GROOVE),
               line-end fills, approach notes, a third hammer-on now and then, slides, a falling-off last note
               (build_bass_slap_expr)
bass_bossa    the bossa nova bass from the chord roots: R . . 5 5 . . R in eighths per 4/4 bar (bossa_line)
bass_bossa_expr  bass_bossa with a chromatic approach note into a new bass note at the bar line, now and then a slide
bass_melody_octaves  the melody in octave double stops in the thumb-and-pop shape (melody_octave_events); its _expr
               adds a shape slide per line at most, hammer-ons in melismas, the octave answering a held line end
bass_melody_slap  the melody slapped with the thumb, a long or stressed note split into the slap and its popped octave
               (slap_split); its _expr adds hammer-ons on slurred pairs, a dead-note line pick-up, a slide into a
               section's first note, a fall-off on its last, and funk in the gaps and long notes (chk-pops, ghost
               pick-ups, popped rest answers; a limit per bar, tempo-aware)
vocals        the lyrics, syllable by syllable

Techniques are flags on Note / Strum that rsxml writes: legato, slide, vibrato, fall-off, pick direction, and palm mute,
natural harmonic (`natural_harmonic`: `midi` is the sounding pitch, `fret` the fret touched; on a Strum every chord note
is one), tremolo, slap and pop. The melodic expressive parts (lead_expr, bass_high_expr, bass_melody_expr,
bass_arp_high_expr and the guitar copy lead_low_expr) turn a few long notes into pitch-identical natural harmonics
(harmonic_flags: at most one per printed line, HARMONIC_MAX_PER_SONG per part).
"""
import bisect
import itertools
import re
import sys
from dataclasses import dataclass, field, replace
from fractions import Fraction as Fr
from pathlib import Path

import numpy as np

# score2bass: bass voice, range, fret search
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import score2bass as S2B                                   # noqa: E402

from . import chords as CH                                 # noqa: E402
from . import hymnbass as HB                               # noqa: E402
from . import hymnvoices as HV                             # noqa: E402
from . import innervoices as IV                            # noqa: E402
from . import packages as PK                               # noqa: E402
from . import sections as SEC                              # noqa: E402
from . import stembass as SB                               # noqa: E402
from . import variants as VR                               # noqa: E402
from .score import SongScore, bar_length, pulse_length     # noqa: E402

GUITAR_HIGH_TO_LOW = [64, 59, 55, 50, 45, 40]              # for S2B.assign_frets (string 1 = high E)
BASS_HIGH_TO_LOW = S2B.STD_TUNING                          # G2 D2 A1 E1


@dataclass
class Note:
    start: Fr
    end: Fr
    midi: int                                              # sounding pitch
    string: int                                            # Rocksmith numbering, 0 = lowest string
    fret: int                                              # absolute fret (0 = open string)
    finger: int = -1                                       # fretting finger (leftHand), -1 = none given
    legato: bool = False                                   # reached from the previous note by a hammer-on / pull-off
    slide: bool = False                                    # reached from the previous note by a pitched slide
    vibrato: bool = False                                  # played with vibrato
    fall_off: bool = False                                 # ends with an unpitched slide down the neck (rsxml splits it)
    hopo_from: int = -1                                    # hammered on / pulled off from this fret of the chord before
                                                           # it on the string (rhythm_full's sus resolution), -1 = none
    pick_up: bool = False                                  # picked upwards (pickDirection="1"; the experiment of step 23)
    palm_mute: bool = False                                # palm-muted (palmMute="1")
    harmonic: bool = False                                 # a natural harmonic: `fret` is the fret touched, `midi` the
                                                           # sounding pitch (natural_harmonic)
    tremolo: bool = False                                  # tremolo picked (needs a sustain)
    slap: bool = False                                     # slapped with the thumb (bass; slap="1")
    pop: bool = False                                      # popped with a finger (bass; pluck="1")
    mute: bool = False                                     # a dead note: the string damped by the fretting hand, a
                                                           # pitchless click (mute="1", no sustain; may be slapped / popped)
    bend: int = 0                                          # bent up by this many half steps (1 or 2; `midi` is the
                                                           # fretted pitch, rsxml writes bend + one bendValue)


# the sounding pitch above the open string of a natural harmonic touched at a fret (the 3.2 fret one is not used)
HARMONIC_INTERVAL = {12: 12, 7: 19, 19: 19, 5: 24, 24: 24, 4: 28, 9: 28, 16: 28}
HARMONIC_FRETS = (12, 7, 5, 4, 9)                          # the frets a builder may use for a natural harmonic


def natural_harmonic(open_midi, fret):
    """The sounding midi pitch of the natural harmonic touched at `fret` of a string whose open pitch is `open_midi`
    (12: the octave, 7 and 19: octave + fifth, 5 and 24: two octaves, 4, 9 and 16: two octaves + major third)."""
    return open_midi + HARMONIC_INTERVAL[fret]


@dataclass
class Strum:
    start: Fr
    end: Fr
    chord: int                                             # index into Part.templates
    region: int                                            # hand shape (chord region) this strum belongs to
    accent: bool = False                                   # accented (beat 1 of a strum pattern)
    up: bool = False                                       # an up strum (written as strum="up"; the game ignores it)
    palm_mute: bool = False                                # palm-muted (palmMute="1" on the chord and its chord notes)
    harmonic: bool = False                                 # every chord note a natural harmonic at its template fret
                                                           # (harmonic="1" on the chord notes; rhythm_harmonics)
    slide_to: int | None = None                            # a chord slide: the fret offset (e.g. -1 / +1) the whole
                                                           # shape slides by during the strum, into the next strum
                                                           # (slideTo on the fretted chord notes; rsxml._chord_events)
    mute: bool = False                                     # a scratch (chicken scratch): the whole shape damped by the
                                                           # fretting hand (fretHandMute="1" on the chord, mute="1" and
                                                           # no sustain on every chord note)


@dataclass
class Template:
    name: str
    frets: tuple                                           # per string, -1 = not played (absolute, 0 = open)
    fingers: tuple
    barre: bool = False
    arp: bool = False                                      # an arpeggio shape: the display name gets '-arp'


@dataclass
class Part:
    name: str                                              # lead | rhythm | rhythm_simple | bass
    strings: int
    capo: int = 0
    notes: list = field(default_factory=list)
    strums: list = field(default_factory=list)
    templates: list = field(default_factory=list)
    regions: list = field(default_factory=list)            # [(start, end, chord index)] hand shapes
    info: dict = field(default_factory=dict)
    tuning: list = field(default_factory=lambda: [0] * 6)   # string offsets in semitones, 0 = lowest string
    open: list = field(default_factory=list)               # open-string pitches (bass), 0 = lowest string
    sustain: bool = False                                  # rsxml writes the chords with their length (held shapes)


# --------------------------------------------------------------------------- lead

def melody_events(song):
    """Top voice of the right hand: a new note wherever the highest sounding note starts."""
    notes = [(ev.start, ev.end, p) for ev in song.rh_events for p in ev.pitches]
    notes.sort()
    onsets = sorted({s for s, _, _ in notes})
    out = []
    for t in onsets:
        sounding = [n for n in notes if n[0] <= t < n[1]]
        hi = max(sounding, key=lambda n: (n[2], n[0]))
        if hi[0] == t:
            out.append([t, hi[1], hi[2]])
    for i in range(len(out) - 1):
        out[i][1] = min(out[i][1], out[i + 1][0])
    return out


def _lead_events(song, max_fret):
    """(melody events with the pitches folded into the guitar's range, number of folded notes)."""
    ev = melody_events(song)
    low, high = 40, 64 + max_fret
    folded = 0
    for e in ev:
        p = e[2]
        if not low <= p <= high:
            folded += 1
            while p < low:
                p += 12
            while p > high:
                p -= 12
        e[2] = p
    return ev, folded


def _lead_info(part, folded):
    return {'notes': len(part.notes), 'range': (min((n.midi for n in part.notes), default=0),
                                                max((n.midi for n in part.notes), default=0)),
            'folded': folded, 'highest_fret': max((n.fret for n in part.notes), default=0)}


def build_lead(song, max_fret=22):
    ev, folded = _lead_events(song, max_fret)
    frets = S2B.assign_frets([e[2] for e in ev], GUITAR_HIGH_TO_LOW, max_fret)
    part = Part('lead', 6)
    for (s, e, m), (st, fr) in zip(ev, frets):
        part.notes.append(Note(s, e, m, 6 - st, fr))
    part.info = _lead_info(part, folded)
    return part


def build_lead_melody_chords(song, max_fret=22):
    """The lead melody (same octave and folding as build_lead) with the fifth or octave the right hand starts under it
    (a lead sheet: the chord root, once per chord) as a double stop on the guitar's own tuning; the melody stays on
    top, the lowest pitch is dropped first when no shape fits, a group left with one pitch is a single note."""
    low, high = 40, 64 + max_fret
    stops = _melody_stops(song, True)
    folded = _fold_stops(stops, 0, -1, low, high)
    singles = S2B.assign_frets([st[2][-1] for st in stops], GUITAR_HIGH_TO_LOW, max_fret)
    part = Part('lead_melody_chords', 6)
    index = {}
    n_chords = 0
    for (s, e, ps), (st, fr) in zip(stops, singles):
        shape = _stop_shape(ps, GUITAR_HIGH_TO_LOW, max_fret, True)
        if shape is None:
            part.notes.append(Note(s, e, ps[-1], 6 - st, fr))
            continue
        _add_chord(part, index, s, e, shape, 6)
        n_chords += 1
    part.info = {**_lead_info(part, folded), 'chords': n_chords}
    frets_used = [f for t in part.templates for f in t.frets]
    part.info['highest_fret'] = max([part.info['highest_fret'], *frets_used])
    return part


# The harmony notes of lead_harmony, tried in this order: (scale steps below the melody, strings below the melody's
# string, info key): the third on the next lower string, else the country sixth with one string skipped.
HARMONY_INTERVALS = ((2, 1, 'thirds'), (5, 2, 'sixths'))


def diatonic_below(scale, p, steps):
    """The scale tone `steps` scale steps below the pitch `p` (a third: 2, a sixth: 5), or None when `p` itself is not
    in the scale (a chromatic melody note gets no harmony)."""
    if p % 12 not in scale:
        return None
    q = p
    for _ in range(steps):
        q -= 1
        while q % 12 not in scale:
            q -= 1
    return q


def harmony_shape(p, q, gap, tuning, max_fret, prefer=None):
    """The double stop of the melody `p` over the harmony note `q` exactly `gap` strings below p's string (1: on
    neighbouring strings, 2: one string skipped and silent), fretted within CHORD_MAX_SPAN (double_stop_shape on every
    such string pair). -> ((q's string, fret), (p's string, fret)), string 1 = the highest; the pair with the melody on
    the string `prefer` (the lead's own fingering) first, else the cheapest; None when no pair fits."""
    best = None
    for s in range(1, len(tuning) - gap + 1):
        shape = double_stop_shape([q, p], [tuning[s - 1], tuning[s - 1 + gap]], max_fret)
        if shape is None:
            continue
        (_, fq), (_, fp) = shape
        cand = ((s + gap, fq), (s, fp))
        key = (s != prefer, _shape_cost(cand))
        if best is None or key < best[0]:
            best = (key, cand)
    return best and best[1]


def _harmony_choice(song, s, e, p, st, max_fret):
    """(shape, kind) of the event [s, e] of pitch p fingered on string index st: the first HARMONY_INTERVALS entry that
    fits, or (None, 'single') for a short event or when none fits."""
    if e - s < pulse_length(song.measure_at(s).ts) / 2:
        return None, 'single'
    scale = _key_scale(song, s)
    for steps, gap, name in HARMONY_INTERVALS:
        q = diatonic_below(scale, p, steps)
        shape = None if q is None else harmony_shape(p, q, gap, GUITAR_HIGH_TO_LOW, max_fret, st)
        if shape is not None:
            return shape, name
    return None, 'single'


def build_lead_harmony(song, max_fret=22):
    """lead_harmony: the melody of build_lead (same octave, folding and single-note fingering) with the diatonic third
    below it (the key's scale tone two steps down) as a double stop on the next lower string; where that pair does not
    fit within CHORD_MAX_SPAN, the sixth below (five scale steps down) on the string after next, the string between
    them silent (country thirds and sixths); where neither fits, a note shorter than half a pulse or a melody note
    outside the key's scale: the melody note alone. The melody stays the top note of every event. Double stops are
    chord shapes with hand-shape regions as in build_lead_melody_chords (_add_chord)."""
    ev, folded = _lead_events(song, max_fret)
    singles = S2B.assign_frets([e[2] for e in ev], GUITAR_HIGH_TO_LOW, max_fret)
    part = Part('lead_harmony', 6)
    index = {}
    counts = {'thirds': 0, 'sixths': 0, 'single': 0}
    for (s, e, p), (st, fr) in zip(ev, singles):
        shape, kind = _harmony_choice(song, s, e, p, st, max_fret)
        counts[kind] += 1
        if shape is None:
            part.notes.append(Note(s, e, p, 6 - st, fr))
        else:
            _add_chord(part, index, s, e, shape, 6)
    part.info = {**_lead_info(part, folded), 'chords': counts['thirds'] + counts['sixths'], **counts}
    frets_used = [f for t in part.templates for f in t.frets]
    part.info['highest_fret'] = max([part.info['highest_fret'], *frets_used])
    return part


# lead_ska: horn-section staccato on lead_harmony's notes and double stops
STACCATO_KEEP_PULSES = 2           # an event of this many pulses or more keeps its length (a held horn note)
STACCATO_SHARE = Fr(1, 2)          # a shortened event keeps this share of its length ...
STACCATO_MAX = Fr(1, 2)            # ... at most an eighth (quarter lengths) ...
STACCATO_MAX_SECONDS = 0.4         # ... and at most this long in the recording (when its tempo is known): under rsxml's
                                   # 0.45 s, so a staccato note is written without a sustain tail


def staccato_length(song, s, e):
    """The length of the event [s, e] cut to staccato: STACCATO_SHARE of it, at most STACCATO_MAX and (with the
    recording's tempo, song.beat_seconds per pulse of the first time signature) at most STACCATO_MAX_SECONDS."""
    length = min((e - s) * STACCATO_SHARE, STACCATO_MAX)
    bs = getattr(song, 'beat_seconds', None)
    if bs:
        quarter = bs / float(pulse_length(song.first_ts))
        length = min(length, Fr(STACCATO_MAX_SECONDS / quarter).limit_denominator(96))
    return length


def staccato_flags(song, ev):
    """One flag per event [(start, end, ...)] in time order: True = played staccato. Kept at full length: a fermata, the
    last event of a printed line (and of the song), an event of STACCATO_KEEP_PULSES pulses or more."""
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    starts = [x[0] for x in ev]
    line_ends = {max((i for i, s in enumerate(starts) if a <= s < b), default=-1)
                 for a, b in getattr(song, 'lines', None) or ()}
    line_ends.add(len(ev) - 1)
    return [not (i in line_ends or s in fermatas or e - s >= STACCATO_KEEP_PULSES * pulse_length(song.measure_at(s).ts))
            for i, (s, e, *_r) in enumerate(ev)]


def build_lead_ska(song, max_fret=22):
    """lead_ska: build_lead_harmony's part (the same notes, thirds and sixths, fingering) as a ska horn section plays
    it: every note and double stop that staccato_flags marks is cut to staccato_length (its hand-shape region with it),
    the long ones keep their length. The double stops are written with their sustain (Part.sustain), so a held one
    shows its tail and a staccato one none. info: lead_harmony's plus 'staccato' (the shortened events)."""
    part = build_lead_harmony(song, max_fret)
    part.name = 'lead_ska'
    part.sustain = True
    events = sorted([(n.start, n.end, 'n', i) for i, n in enumerate(part.notes)]
                    + [(st.start, st.end, 's', i) for i, st in enumerate(part.strums)])
    flags = staccato_flags(song, events)
    for (s, e, kind, i), flag in zip(events, flags):
        if not flag:
            continue
        end = s + staccato_length(song, s, e)
        if kind == 'n':
            part.notes[i].end = end
        else:
            st = part.strums[i]
            st.end = end
            r0, _r1, cid = part.regions[st.region]
            part.regions[st.region] = (r0, end, cid)
    part.info['staccato'] = sum(flags)
    return part


# lead_chord_melody: the number of chord tones under a melody note, tried in this order (the shapes of one entry compete
# in the hand-movement search); (1,) is the dyad fallback, then the melody note alone
CHORD_MELODY_UNDER = ((3, 2), (1,))
CHORD_MELODY_OCTAVE_FRET = 12                              # more than half the melody above this fret of the high e:
                                                           # the melody is played an octave lower


def chord_melody_shapes(p, tones, k, max_fret, tuning=IV.GUITAR_TUNING):
    """The frets tuples (low E first, -1 = not played) of the melody pitch `p` with `k` tones of the chord (pitch
    classes `tones`, each once, distinct pitch classes) below it on the next lower strings: the shape's strings are
    consecutive and the melody is on its highest one (innervoices.shape_candidates, SPAN frets)."""
    pool = [q for q in range(max(tuning[0], p - 24), p) if q % 12 in tones]
    out = []
    for under in itertools.combinations(pool, k):
        if len({q % 12 for q in under}) < k:
            continue
        for frets in IV.shape_candidates((*under, p), max_fret, tuning):
            played = [i for i, f in enumerate(frets) if f >= 0]
            if played[-1] - played[0] == k and tuning[played[-1]] + frets[played[-1]] == p:
                out.append(frets)
    return out


def _fold_events(ev, shift, low, high):
    """Shifts the pitch of every melody event `ev` (in place) by `shift` and folds it into low..high; returns how many
    had to be folded."""
    folded = 0
    for e in ev:
        p = e[2] + shift
        if not low <= p <= high:
            folded += 1
            p = _fold(p, low, high)
        e[2] = p
    return folded


def _chord_melody_layer(p, region, on_start, max_fret):
    """(candidate frets tuples, kind) of one melody note `p` of build_lead_chord_melody: the shapes with the most chord
    tones under it when it starts a beat or a chord region, else the note alone (kind 0)."""
    if region is not None and on_start:
        for ks in CHORD_MELODY_UNDER:
            layer = [c for k in ks for c in chord_melody_shapes(p, region[2].tones, k, max_fret)]
            if layer:
                return layer, ks[0]
    return IV.shape_candidates((p,), max_fret), 0


def _chord_melody_layers(ev, timeline, starts, max_fret):
    """(layers, kinds, names) of build_lead_chord_melody: per melody event its candidate shapes, their kind and the
    name of the chord region it lies in ('' outside one)."""
    layers, kinds, names = [], [], []
    for s, _e, p in ev:
        region = next((r for r in timeline if r[0] <= s < r[1]), None)
        layer, kind = _chord_melody_layer(p, region, s in starts, max_fret)
        layers.append(layer)
        kinds.append(kind)
        names.append(region[3] if region is not None else '')
    return layers, kinds, names


def _chord_melody_part(ev, shapes, kinds, names):
    """(the Part, counts of chords / dyads / single notes) of build_lead_chord_melody from the chosen `shapes`."""
    part = Part('lead_chord_melody', 6)
    index = {}
    counts = {'chords': 0, 'dyads': 0, 'single': 0}
    for (s, e, p), frets, kind, name in zip(ev, shapes, kinds, names):
        if kind == 0:
            counts['single'] += 1
            string = next(i for i, f in enumerate(frets) if f >= 0)
            part.notes.append(Note(s, e, p, string, frets[string]))
            continue
        counts['chords' if kind > 1 else 'dyads'] += 1
        key = (name, frets)
        if key not in index:
            index[key] = len(part.templates)
            fingers, barre = IV.shape_fingers(frets)
            part.templates.append(Template(name, frets, fingers, barre))
        part.regions.append((s, e, index[key]))
        part.strums.append(Strum(s, e, index[key], len(part.regions) - 1))
    return part, counts


def build_lead_chord_melody(song, max_fret=15):
    """lead_chord_melody: the melody at the lead octave (an octave lower when more than half of it would lie above
    CHORD_MELODY_OCTAVE_FRET on the high e string), folded into the guitar; under every melody note that starts a beat or
    a chord region three, else two tones of the printed chord on the next lower strings (chord_melody_shapes; a melody
    note outside the chord gets them all the same, a colour), else one (a dyad), else the note alone; a note off the beat
    and every note outside a chord region stay single. The fingering of the whole line (shapes and single notes) is
    innervoices' least-hand-movement search (finger_layers). Shapes are chords (template named after the chord, fingers of
    innervoices.shape_fingers, one hand-shape region and one strum each)."""
    ev = melody_events(song)
    high_e = IV.GUITAR_TUNING[-1] + CHORD_MELODY_OCTAVE_FRET
    shift = -12 if 2 * sum(1 for e in ev if e[2] > high_e) > len(ev) else 0
    low, high = IV.GUITAR_TUNING[0], IV.GUITAR_TUNING[-1] + max_fret
    folded = _fold_events(ev, shift, low, high)
    timeline = chord_timeline(song, False) if getattr(song, 'chords', None) else []
    starts = set(beat_times(song)) | {s for s, _, _, _ in timeline}
    layers, kinds, names = _chord_melody_layers(ev, timeline, starts, max_fret)
    shapes = IV.finger_layers(layers)
    part, counts = _chord_melody_part(ev, shapes, kinds, names)
    part.info = {**_lead_info(part, folded), **counts, 'octave_shift': shift}
    part.info['highest_fret'] = max([part.info['highest_fret'], *(f for t in part.templates for f in t.frets)])
    return part


def descant_line(song):
    """(the descant of hymnvoices.descant over the melody, fallback): [(start, end, midi)] above melody_events against
    the printed chords (chord_timeline, not simplified); a song without chord symbols takes its key's tonic triad for
    the whole song (fallback True), so that the part always exists."""
    melody = [tuple(m) for m in melody_events(song)]
    timeline = chord_timeline(song, False) if getattr(song, 'chords', None) else []
    chords = [(s, e, sp) for s, e, sp, _ in timeline]
    fallback = not chords
    if fallback and melody:
        tonic = (getattr(song.measure_at(melody[0][0]), 'key', None) or 0) * 7 % 12
        chords = [(melody[0][0], song.length, CH.make_spec(tonic, tonic, ''))]
    return HV.descant(melody, chords, song.measures, song.length), fallback


def build_lead_descant(song, max_fret=22):
    """lead_descant: the descant above the melody (descant_line: chord tones on the chord starts and strong beats, at
    most one note per beat, mostly held, contrary or oblique motion, a third to a tenth above the melody) as single
    notes, folded into the guitar and fretted like build_lead (S2B.assign_frets). Generated on every song, four-part
    ones too: info['generated'] = True; info['fallback'] when the song has no chord symbols."""
    line, fallback = descant_line(song)
    low, high = GUITAR_HIGH_TO_LOW[-1], GUITAR_HIGH_TO_LOW[0] + max_fret
    folded = sum(1 for _, _, p in line if not low <= p <= high)
    ev = [(s, e, _fold(p, low, high)) for s, e, p in line]
    frets = S2B.assign_frets([p for _, _, p in ev], GUITAR_HIGH_TO_LOW, max_fret) if ev else []
    part = Part('lead_descant', 6)
    for (s, e, m), (st, fr) in zip(ev, frets):
        part.notes.append(Note(s, e, m, 6 - st, fr))
    part.info = {**_lead_info(part, folded), 'generated': True, 'fallback': fallback}
    return part


TREMOLO_MIN_PULSES = 2                                     # lead_tremolo: a note this many pulses long is tremolo picked
TREMOLO_MIN_PULSES_COMPOUND = 1                            # ... in a compound meter (6/8: a dotted quarter, the pulse)


def tremolo_min_length(ts):
    """The shortest note of lead_tremolo that is tremolo picked in the meter `ts`: two pulses (two quarters), in a
    compound meter one pulse (a dotted quarter: two of them fill a whole 6/8 bar, which the hymns' long notes never do)."""
    pulse = pulse_length(ts)
    return (TREMOLO_MIN_PULSES if pulse == 1 else TREMOLO_MIN_PULSES_COMPOUND) * pulse


def tremolo_flags(song, ev):
    """One flag per melody event (lead_tremolo): it lasts at least tremolo_min_length of its bar's meter or it carries a
    fermata. The slurred notes of a melisma stay plain (short notes: a tremolo of two or three strikes would only blur
    the run)."""
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    return [s in fermatas or e - s >= tremolo_min_length(song.measure_at(s).ts) for s, e, _m in ev]


def build_lead_tremolo(song, max_fret=22):
    """lead_tremolo: build_lead's notes (same octave, folding and fingering), the long ones (tremolo_flags) tremolo
    picked, mandolin style; the rest plain. info adds 'tremolo' (the number of tremolo notes)."""
    part = build_lead(song, max_fret)
    part.name = 'lead_tremolo'
    flags = tremolo_flags(song, [(n.start, n.end, n.midi) for n in part.notes])
    for n, flag in zip(part.notes, flags):
        n.tremolo = flag
    part.info['tremolo'] = sum(flags)
    return part


FILL_MIN_PULSES = 2                  # lead_fills: a line's last note must last this many pulses to take a fill
FILL_EIGHTH = Fr(1, 2)               # the lick's notes are eighths (quarter units)
FILL_NOTES = (3, 6)                  # the fewest and most notes of a lick
FILL_RANGE = 7                       # every lick note within a fifth of the held note
FILL_POSITION = 3                    # ... and within this many frets of the held note's fret
FILL_LINE_GAP = 2                    # at most one fill per this many lines (a section change always gets one)
PENTATONIC_DEGREES = (0, 1, 2, 4, 5)  # the major pentatonic: MAJOR_SCALE without its 4th and 7th degrees


def _pentatonic(song, t):
    """The pitch classes of the major pentatonic of the key signature at `t`."""
    tonic = (getattr(song.measure_at(t), 'key', None) or 0) * 7 % 12
    return {(tonic + MAJOR_SCALE[d]) % 12 for d in PENTATONIC_DEGREES}


def _neighbours(pitches, p):
    """The pitches of the ascending list `pitches` next to `p` (the nearest one below and above, `p` itself left out)."""
    k = bisect.bisect_left(pitches, p)
    below = pitches[k - 1] if k > 0 else None
    above = next((q for q in pitches[k:] if q != p), None)
    return [q for q in (below, above) if q is not None]


def lick_paths(pitches, starts, ends, n, repeat=None):
    """Every lick of `n` notes over the ascending pitch list `pitches` (the pentatonic notes in reach) that starts on a
    pitch of `starts` and ends on one of `ends`, moving one or two scale steps a note (no repeated note), cheapest first:
    a skip costs 1, a change of direction 1, ending on `repeat` (the next line's own first note, struck again) 0.5.
    -> [(cost, [pitches])]."""
    index = {p: i for i, p in enumerate(pitches)}
    goals = {index[p] for p in ends if p in index}
    out = []
    for a in starts:
        if a not in index:
            continue
        for moves in itertools.product((-2, -1, 1, 2), repeat=n - 1):
            idx = [index[a]]
            for m in moves:
                idx.append(idx[-1] + m)
            if idx[-1] not in goals or not all(0 <= i < len(pitches) for i in idx):
                continue
            cost = (sum(abs(m) == 2 for m in moves) + sum(x * y < 0 for x, y in zip(moves, moves[1:]))
                    + 0.5 * (pitches[idx[-1]] == repeat))
            out.append((cost, [pitches[i] for i in idx]))
    out.sort(key=lambda c: c[0])
    return out


def lick_frets(pitches, held, max_fret, tuning=GUITAR_HIGH_TO_LOW):
    """The (string, fret) of every lick note (string 1 = the highest), each within FILL_POSITION frets of the held
    note's (string, fret) `held` (an open string only when the position reaches fret 0), the fewest string changes and
    fret moves from the held note on; None when a note has no such place."""
    lo, hi = held[1] - FILL_POSITION, min(max_fret, held[1] + FILL_POSITION)
    options = [[(s, p - o) for s, o in enumerate(tuning, start=1) if lo <= p - o <= hi and p - o >= 0] for p in pitches]
    if not all(options):
        return None

    def cost(path):
        steps = list(zip([held, *path], path))
        return sum(abs(a[0] - b[0]) + 0.1 * abs(a[1] - b[1]) for a, b in steps)
    return list(min(itertools.product(*options), key=cost))


def _fill_candidates(song, notes):
    """[(index of the held note, line index, section change)] of the notes that end a printed line or come last before
    a section change (`sections.score_sections`), last note of the score left out (no next line to lead into)."""
    starts = [n.start for n in notes]
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    before_section = {bisect.bisect_left(starts, q) - 1 for q, _name in sections[1:]}
    line_ends = {max((i for i, s in enumerate(starts) if a <= s < b), default=-1) for a, b in song.lines}
    return [(i, _line_index(song, starts[i]), i in before_section)
            for i in sorted((line_ends | before_section) - {-1}) if i + 1 < len(notes)]


def _fill(song, held, nxt, max_fret, timeline, unit=FILL_EIGHTH, fewest=FILL_NOTES[0], min_held=FILL_MIN_PULSES):
    """The lick of the held note `held` before the next line's first note `nxt` (both Notes), or None: [(start, midi,
    string, fret)] of notes `unit` long (eighths) ending where `nxt` starts, after at least one pulse of the held note,
    which must last `min_held` pulses; `fewest` to FILL_NOTES[1] notes (see build_lead_fills); the notes on a beat
    are tones of the sounding chord (lick_harmony_ok) where any lick of any length allows it, else the
    cheapest lick that fits (the place stays a fill place)."""
    pulse = pulse_length(song.measure_at(held.start).ts)
    room = nxt.start - held.start - pulse
    n_max = min(FILL_NOTES[1], int(room / unit))
    if held.end - held.start < min_held * pulse or n_max < fewest:
        return None
    scale = _pentatonic(song, held.start)
    h, t = held.midi, nxt.midi
    pitches = [p for p in range(h - FILL_RANGE, h + FILL_RANGE + 1) if p % 12 in scale]
    starts = _neighbours(pitches, h)
    for harmonic in (True, False):
        for n in range(n_max, fewest - 1, -1):
            t0 = nxt.start - n * unit
            chord = next((sp for a, b, sp, _ in timeline if a <= nxt.start - unit < b), None)
            ends = [q for q in _neighbours(pitches, t) if abs(q - t) <= 2 and (chord is None or q % 12 in chord.tones)]
            ends.append(t)                                   # lick_paths drops an end that is not in the scale
            times = [t0 + k * unit for k in range(n)]
            chords = [next((sp for a, b, sp, _ in timeline if a <= q < b), None) for q in times]
            strong = [_on_beat(song, q) for q in times]
            found = _fitting_lick(lick_paths(pitches, starts, ends, n, repeat=t), harmonic, chords, strong, t, held, max_fret)
            if found is not None:
                lick, frets = found
                return [(t0 + k * unit, p, 6 - st, fr) for k, (p, (st, fr)) in enumerate(zip(lick, frets))]
    return None


def _fitting_lick(paths, harmonic, chords, strong, t, held, max_fret):
    """(lick, frets) of the first of `paths` ([(cost, lick)]) that is playable from the Note `held` (lick_frets) and,
    when `harmonic`, passes lick_harmony_ok against `chords` / `strong` target note `t`), else None."""
    for _cost, lick in paths:
        if harmonic and not lick_harmony_ok(lick, chords, strong, t):
            continue
        frets = lick_frets(lick, (6 - held.string, held.fret), max_fret)
        if frets is not None:
            return lick, frets
    return None


FILL_SHORT_NOTES = 2                 # the widened rule (_more_fills): a lick of two notes is enough
FILL_SIXTEENTH = Fr(1, 4)            # ... and its notes may be sixteenths where two eighths do not fit (slow tempo)


FILL_WIDE_SHARE = 4                  # the widened rule fills up to one printed line in this many (listening, 2026-12-19)
FILL_WEIGHT_TURN = 1.0               # place weights (in spread units): a verse end (before a section change, the turnaround)
FILL_WEIGHT_MIDDLE = 0.75            # ... the end of a section's first half
FILL_WEIGHT_LINE = 0.5               # ... an ordinary printed line end (a phrase end inside a line: 0)
FILL_COMFORT = 0.25                  # ... plus up to this much each for a long held note and for free time (a whole note)


def _fill_unit(song):
    """The spread unit of build_lead_fills' place choice (quarters): the mean printed line, a 4/4 bar without lines."""
    lines = getattr(song, 'lines', None) or ()
    return Fr(lines[-1][1] - lines[0][0], len(lines)) if lines else Fr(4)


def _fill_weights(song, notes, cands):
    """{index of the held note: musical weight} of the fill places (see _place_score): FILL_WEIGHT_TURN for the last
    note before a section change and the song's last note (the turnaround into the next verse), FILL_WEIGHT_MIDDLE for
    the line end nearest the middle of its section (the score's sections, the whole song without any), FILL_WEIGHT_LINE
    for the other line ends of `cands` (_fill_candidates); the notes not listed weigh 0."""
    if not notes:
        return {}
    ends = {i for i, _line, section in cands if not section}
    weights = dict.fromkeys(ends, FILL_WEIGHT_LINE)
    weights.update(dict.fromkeys((i for i, _line, section in cands if section), FILL_WEIGHT_TURN))
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    bounds = [0, *sorted(q for q, _name in sections if q > 0), notes[-1].end]
    for a, b in zip(bounds, bounds[1:]):
        inside = [i for i in ends if a < notes[i + 1].start < b]
        if inside:
            weights[min(inside, key=lambda i, a=a, b=b: (abs(notes[i + 1].start - Fr(a + b, 2)), i))] = FILL_WEIGHT_MIDDLE
    weights[len(notes) - 1] = FILL_WEIGHT_TURN
    return weights


def _place_score(held, nxt, weight, chosen, unit):
    """The score of the fill place from the held Note `held` into `nxt`: its spread (the distance of `nxt`'s start from
    the song start and from the nearest fill already chosen, landing times `chosen`, in `unit`s: the main term), plus
    its musical `weight` (_fill_weights) and its comfort (FILL_COMFORT for each: the held note's length and the time to
    `nxt`, each up to a whole note)."""
    spread = min(abs(nxt.start - c) for c in (0, *chosen)) / unit
    comfort = FILL_COMFORT * (min(held.end - held.start, 4) + min(nxt.start - held.start, 4)) / 4
    return float(spread) + weight + float(comfort)


def _best_place(notes, places, chosen, unit, find):
    """The greedy step of build_lead_fills' place choice: of `places` [(index of the held note, the Note it leads
    into, weight)] the one with the highest _place_score (ties: the earlier) whose lick `find(i, nxt)` gives (not None).
    -> (i, nxt, lick) or None."""
    ranked = sorted(places, key=lambda p: (-_place_score(notes[p[0]], p[1], p[2], chosen, unit), p[1].start))
    for i, nxt, _weight in ranked:
        lick = find(i, nxt)
        if lick is not None:
            return i, nxt, lick
    return None


def _wide_candidates(song, notes, line_ends):
    """[(index of the held note, the Note it leads into)] of the widened rule: the printed line ends (`line_ends`,
    indexes), then the notes inside a line, the longest time to the next note first (a phrase end inside a printed
    line), then the song's last note, leading back into itself (the turnaround into the next verse, or the ending).
    _more_fills chooses among them by _place_score, not by this order."""
    inner = sorted((i for i in range(len(notes) - 1) if i not in line_ends),
                   key=lambda i: (-(notes[i + 1].start - notes[i].start), i))
    out = [(i, notes[i + 1]) for i in sorted(line_ends)] + [(i, notes[i + 1]) for i in inner]
    if notes:
        last = notes[-1]
        out.append((len(notes) - 1, Note(last.end, last.end, last.midi, last.string, last.fret)))
    return out


def _wide_fill(song, held, nxt, max_fret, timeline):
    """The lick of the widened rule: two to six eighths after one pulse of a held note at least a pulse long, or,
    where two eighths do not fit and the tempo allows sixteenths (sixteenths_fit), two to four sixteenths. -> (lick,
    unit) or None."""
    lick = _fill(song, held, nxt, max_fret, timeline, FILL_EIGHTH, FILL_SHORT_NOTES, 1)
    if lick is not None:
        return lick, FILL_EIGHTH
    pulse = pulse_length(song.measure_at(held.start).ts)
    if nxt.start - held.start - pulse >= 2 * FILL_EIGHTH or not sixteenths_fit(song, held.start + pulse):
        return None
    lick = _fill(song, held, nxt, max_fret, timeline, FILL_SIXTEENTH, FILL_SHORT_NOTES, 1)
    return None if lick is None else (lick, FILL_SIXTEENTH)


def _strict_fills(song, notes, cands, max_fret, timeline):
    """The strict rule of build_lead_fills: {index of the held note: (lick, line, FILL_EIGHTH)}. A _fill before every
    section change of `cands` (_fill_candidates) where it fits, then at the line ends, one in FILL_LINE_GAP lines (no
    fill on a line next to one with a fill), the best place first (_best_place: spread over the song, then musical
    weight and comfort), until no line end is left."""
    licks = {}
    for i, line, section in cands:
        lick = _fill(song, notes[i], notes[i + 1], max_fret, timeline) if section else None
        if lick is not None:
            licks[i] = (lick, line, FILL_EIGHTH)
    weights, unit = _fill_weights(song, notes, cands), _fill_unit(song)
    chosen = [notes[i + 1].start for i in licks]
    lines = {i: line for i, line, _section in cands}
    found = {}

    def find(i, nxt):
        if i not in found:
            found[i] = _fill(song, notes[i], nxt, max_fret, timeline)
        return found[i]
    while True:
        free = [(i, notes[i + 1], weights[i]) for i, line, section in cands if not section and i not in found
                and not any(abs(line - other) < FILL_LINE_GAP for _lick, other, _unit in licks.values())]
        best = _best_place(notes, free, chosen, unit, find)
        if best is None:
            return licks
        i, nxt, lick = best
        licks[i] = (lick, lines[i], FILL_EIGHTH)
        chosen.append(nxt.start)


def _more_fills(song, notes, cands, licks, max_fret, timeline):
    """The widened rule of build_lead_fills (decisions of 2026-12-19: every song gets fills, one per FILL_WIDE_SHARE
    lines): while the song has fewer than max(1, lines // FILL_WIDE_SHARE) fills, add the lick of the best
    _wide_candidates place (_best_place: spread from the fills already there, the strict ones included, then musical
    weight and comfort), one per line at most (FILL_LINE_GAP relaxed to 1), the licks of the strict rule kept."""
    target = max(1, len(getattr(song, 'lines', ())) // FILL_WIDE_SHARE)
    weights = _fill_weights(song, notes, cands)
    unit = _fill_unit(song)
    places = [(i, nxt, weights.get(i, 0)) for i, nxt in _wide_candidates(song, notes, {c[0] for c in cands})]
    lines = {i: _line_index(song, notes[i].start) for i, _nxt, _w in places}
    chosen = [lick[-1][0] + u for lick, _line, u in licks.values()]               # the landing times of the fills
    found = {}

    def find(i, nxt):
        if i not in found:
            found[i] = _wide_fill(song, notes[i], nxt, max_fret, timeline)
        return found[i]
    while len(licks) < target:
        used = {line for _lick, line, _unit in licks.values()}
        best = _best_place(notes, [p for p in places if p[0] not in licks and lines[p[0]] not in used], chosen, unit,
                           find)
        if best is None:
            break
        i, nxt, (lick, lick_unit) = best
        licks[i] = (lick, lines[i], lick_unit)
        chosen.append(nxt.start)


@dataclass(frozen=True)
class FillFigure:
    """A rhythm figure of a lead_fills lick: `name`, the lengths of its notes `durs` (quarters) and the `rest` between
    the cut held note and the lick (the answer comes in after the singer breathes)."""
    name: str
    durs: tuple
    rest: Fr = Fr(0)

    @property
    def length(self):
        return self.rest + sum(self.durs)


_E, _S, _D, _T = Fr(1, 2), Fr(1, 4), Fr(3, 4), Fr(1, 3)
FILL_FIGURES_SIMPLE = (
    *(FillFigure('even', (_E,) * k) for k in range(2, 7)),
    *(FillFigure('rest', (_E,) * k, _E) for k in range(2, 6)),          # starts after an eighth rest
    FillFigure('dotted', (_D, _S, _E)), FillFigure('dotted', (_D, _S, _D, _S)), FillFigure('dotted', (_D, _S, _D, _S, _E)),
    FillFigure('sixteenths', (_S, _S, _E)), FillFigure('sixteenths', (_E, _S, _S, _E)),
    FillFigure('sixteenths', (_E, _E, _S, _S, _E)),
    FillFigure('anticipation', (Fr(1), _E)), FillFigure('anticipation', (_E, _E, Fr(1), _E)),
    FillFigure('triplet', (_T,) * 3), FillFigure('triplet', (_T,) * 6), FillFigure('triplet', (2 * _T,) * 3),
)
FILL_FIGURES_COMPOUND = (                   # 6/8, 9/8, 12/8: the meter's own groups of three eighths
    FillFigure('even', (_E,) * 3), FillFigure('even', (_E,) * 6),
    FillFigure('rest', (_E,) * 2, _E), FillFigure('rest', (_E,) * 5, _E),
    FillFigure('lilt', (Fr(1), _E)), FillFigure('lilt', (Fr(1), _E, Fr(1), _E)),
    FillFigure('sixteenths', (_E, _S, _S, _E)), FillFigure('sixteenths', (_E, _S, _S, _E, Fr(1), _E)),
)
FILL_TRIPLET_SIXTEENTH = 0.15        # seconds: triplets in a simple meter only when a sixteenth lasts this long (slow)
FILL_SHORT_PULSES = Fr(3, 2)         # a line end inside a section gets a lick of at most this many pulses
FILL_CONTOUR_COST = 2                # lick_paths cost of a lick not moving against the sung line's end (no answer)
FILL_EVEN_COST = 1                   # ... of plain even eighths (the old rhythm: the other figures first)
FILL_REPEAT_COST = 10                # ... of the previous fill's rhythm and contour again
FILL_RHYTHM_REPEAT_COST = 1          # ... of the previous fill's rhythm alone
FILL_USED_COST = 1                   # ... per earlier fill of the song with a figure of the same name (variety)
FILL_FALLBACK_COST = 3               # ... of the place's own even lick (_fill / _wide_fill) when a figure fits


def _fill_figures(song, t):
    """The FillFigures of a lick at `t`: the compound or the simple meter's set; the sixteenth figures only where
    sixteenths_fit, the triplets only at a slow tempo (FILL_TRIPLET_SIXTEENTH, no tempo = slow)."""
    ts = song.measure_at(t).ts
    compound = pulse_length(ts) != 1
    sixteenths = sixteenths_fit(song, t)
    sec = sixteenth_seconds(song, t)
    slow = sec is None or sec >= FILL_TRIPLET_SIXTEENTH - 1e-9
    return [f for f in (FILL_FIGURES_COMPOUND if compound else FILL_FIGURES_SIMPLE)
            if (sixteenths or f.name != 'sixteenths') and (slow or f.name != 'triplet')]


def answer_direction(notes, i):
    """The direction of the answer to the sung line ending on notes[i]: +1 (rise) after a line that fell into it, -1
    after one that rose, 0 when no earlier note has another pitch."""
    h = notes[i].midi
    prev = next((notes[j].midi for j in range(i - 1, -1, -1) if notes[j].midi != h), h)
    return (prev > h) - (prev < h)


def lick_contour(h, lick):
    """The direction of the lick `lick` (pitches) played after the held pitch `h`: +1 when most of its moves (from `h`
    on) rise, -1 when most fall, 0 on a balance."""
    moves = sum((b > a) - (b < a) for a, b in zip([h, *lick], lick))
    return (moves > 0) - (moves < 0)


def fill_mode(song, notes, timeline):
    """(tonic pitch class, minor) of lead_fills' harmony view: the key signature's major tonic, or its relative minor
    when the song ends in it (the last chord on that root, minor or with a Picardy third: the H book's minor songs
    27, 122, 142, 143, 148, 149 all end on a major chord; without chord symbols the last melody note on it)."""
    t = notes[0].start if notes else 0
    major = (getattr(song.measure_at(t), 'key', None) or 0) * 7 % 12
    rel = (major + 9) % 12
    if timeline:
        last = timeline[-1][2]
        minor = last.root == rel
    else:
        minor = bool(notes) and notes[-1].midi % 12 == rel
    return (rel if minor else major), minor


def fill_timeline(song, notes, timeline):
    """The chord timeline of lead_fills: the printed chords (`timeline`), or without chord symbols the tonic triad of
    the song's mode (fill_mode) over the whole song, as descant_line does."""
    if timeline or not notes:
        return timeline
    tonic, minor = fill_mode(song, notes, timeline)
    return [(0, max(song.length, notes[-1].end), CH.make_spec(tonic, tonic, 'm' if minor else ''), '')]


def _on_beat(song, t):
    """True when `t` lies on a pulse beat of its measure (metric_position; a measure without a position: the pulse
    grid from 0)."""
    m = song.measure_at(t)
    if hasattr(m, 'start'):
        return metric_position(song, t)[1] == 0
    return t % pulse_length(m.ts) == 0


def _dominant(chord, tonic):
    """True when `chord` (a Spec) is the dominant of `tonic` (its root a fifth above, the leading tone in it)."""
    return chord is not None and chord.root == (tonic + 7) % 12 and (tonic + 11) % 12 in chord.tones


def lick_harmony_ok(lick, chords, strong, target, tonic=None, scale=()):
    """True when the lick `lick` (pitches) fits the harmony: every note on a beat (`strong`) is a tone of its chord
    (`chords`: the Spec sounding at each note, None = no wish), and a note outside the pentatonic `scale` is only the
    leading tone of `tonic` over its dominant chord (_dominant), off the beat and moving a semitone up into the tonic
    (the next lick note or the `target` pitch): a passing note."""
    for k, p in enumerate(lick):
        chord = chords[k]
        if p % 12 not in scale and scale:
            after = lick[k + 1] if k + 1 < len(lick) else target
            if tonic is None or strong[k] or not _dominant(chord, tonic) or after != p + 1:
                return False
        elif strong[k] and chord is not None and p % 12 not in chord.tones:
            return False
    return True


def _lick_pitches(song, held, chords, tonic):
    """(the pitches a lick may use: the pentatonic notes within FILL_RANGE of the held note, plus the leading tone of
    `tonic` where a dominant chord sounds under a lick note (_dominant), the pentatonic itself)."""
    scale = _pentatonic(song, held.start)
    h = held.midi
    pcs = set(scale)
    if tonic is not None and any(_dominant(c, tonic) for c in chords):
        pcs.add((tonic + 11) % 12)
    return [p for p in range(h - FILL_RANGE, h + FILL_RANGE + 1) if p % 12 in pcs], scale


def _figure_lick(song, held, nxt, figure, direction, max_fret, timeline, tonic=None):
    """The lick of FillFigure `figure` from the held Note `held` into `nxt`: (cost, [(start, end, midi, string,
    fret)]) or None. As _fill (the key's pentatonic, a scale step from the held note, ending on `nxt`'s pitch or a
    chord tone a step from it, FILL_POSITION frets), but in the figure's rhythm, ending where `nxt` starts; an
    anticipation ends on `nxt`'s own pitch (struck early, never tied into the line). The answer: a lick whose
    lick_contour is not `direction` (answer_direction; 0: no wish) costs FILL_CONTOUR_COST more, so it follows the
    sung line, or only wavers, where its target asks for it. Harmony (lick_harmony_ok): the notes on a beat are tones
    of the sounding chord, and with a `tonic` (fill_mode) the leading tone may pass into it over its dominant chord
    (also as the last note into a line starting on the tonic; FILL_LEADING_TONE_BONUS cheaper)."""
    n = len(figure.durs)
    starts_t = [nxt.start - sum(figure.durs[k:]) for k in range(n)]
    chords = [next((sp for a, b, sp, _ in timeline if a <= s < b), None) for s in starts_t]
    strong = [_on_beat(song, s) for s in starts_t]
    pitches, scale = _lick_pitches(song, held, chords, tonic)
    h, t = held.midi, nxt.midi
    chord = chords[-1]
    if figure.name == 'anticipation':
        ends = [t]
    else:
        ends = [q for q in _neighbours(pitches, t) if abs(q - t) <= 2 and q % 12 in scale
                and (chord is None or q % 12 in chord.tones)]
        ends.append(t)
        if tonic is not None and t % 12 == tonic and t - 1 in pitches:
            ends.append(t - 1)                                 # the leading tone resolving into the line's tonic
    paths = [(cost + FILL_CONTOUR_COST * (direction != 0 and lick_contour(h, lick) != direction)
              - FILL_LEADING_TONE_BONUS * any(p % 12 not in scale for p in lick), lick)
             for cost, lick in lick_paths(pitches, [p for p in _neighbours(pitches, h) if p % 12 in scale], ends, n,
                                          repeat=t)
             if lick_harmony_ok(lick, chords, strong, t, tonic, scale)]
    paths.sort(key=lambda c: c[0])
    for cost, lick in paths:
        frets = lick_frets(lick, (6 - held.string, held.fret), max_fret)
        if frets is not None:
            return cost, [(s, s + d, p, 6 - st, fr)
                          for s, d, p, (st, fr) in zip(starts_t, figure.durs, lick, frets)]
    return None


FILL_LEADING_TONE_BONUS = 1          # lick_paths cost bonus of a lick passing through the leading tone
FILL_ECHO_NOTES = (4, 3, 2)          # the motif echo repeats the last this many sung notes of the line (longest first)
FILL_ECHO_SHARE = 3                  # ... and is preferred at about one fill in this many
FILL_ECHO_PREFER = 4                 # cost bonus of an echo where one is due (_shape_fills)
FILL_ECHO_SPARE = 2                  # cost malus of an echo where none is due
FILL_ECHO_SNAP_COST = 0.5            # per semitone an echo note was moved to reach the pentatonic
FILL_ECHO_SHIFT_COST = 0.25          # per scale step the whole echo lies away from the sung notes (a sequence)


def echo_motifs(song, notes, i):
    """[(pitches, durs)] of the motifs lead_fills may echo after the held note notes[i]: its last FILL_ECHO_NOTES sung
    notes of the same printed line (the held note included, at least one pitch change), with their rhythm (the time
    from each note to the next; the held note's own length, at most the longest of those)."""
    line = _line_index(song, notes[i].start)
    out = []
    for k in FILL_ECHO_NOTES:
        js = list(range(i - k + 1, i + 1))
        if js[0] < 0 or any(_line_index(song, notes[j].start) != line for j in js):
            continue
        ps = [notes[j].midi for j in js]
        if len(set(ps)) < 2:
            continue
        durs = [notes[j + 1].start - notes[j].start for j in js[:-1]]
        durs.append(min(notes[i].end - notes[i].start, max(durs)))
        out.append((ps, tuple(durs)))
    return out


def _sign(a, b):
    """1 when b is above a, -1 when below, 0 when equal."""
    return (b > a) - (b < a)


def _echo_shifted(ps, d, pitches, ends, shape, harmony):
    """The motif pitches `ps` shifted by `d` semitones, each to the nearest of `pitches`, or None when that is empty,
    does not end on one of `ends`, changes the contour `shape` or fails lick_harmony_ok(lick, *harmony)."""
    if not pitches:
        return None
    lick = [min(pitches, key=lambda q, p=p: (abs(q - p - d), q)) for p in ps]
    if lick[-1] not in ends or [_sign(a, b) for a, b in zip(lick, lick[1:])] != shape:
        return None
    return lick if lick_harmony_ok(lick, *harmony) else None


def _echo_lick(song, held, nxt, motif, max_fret, timeline):
    """The echo of `motif` (pitches, durs) from `held` into `nxt`: (cost, FillFigure('echo'), [(start, end, midi,
    string, fret)]) or None. The motif's rhythm ends where `nxt` starts, after one pulse of the held note; its
    pitches are moved by a common shift (0 = the sung notes themselves, else a sequence a step or more higher or lower)
    and each to the nearest pentatonic note within FILL_RANGE of the held note, keeping the motif's contour (every
    rise, fall and repeat); the last note obeys the target rule, the notes on a beat are chord tones (lick_harmony_ok).
    The cheapest shift (FILL_ECHO_SNAP_COST per moved semitone, FILL_ECHO_SHIFT_COST per semitone of shift / 2) wins."""
    ps, durs = motif
    pulse = pulse_length(song.measure_at(held.start).ts)
    if sum(durs) > nxt.start - held.start - pulse:
        return None
    if min(durs) < (FILL_SIXTEENTH if sixteenths_fit(song, held.start + pulse) else FILL_EIGHTH):
        return None
    starts_t = [nxt.start - sum(durs[k:]) for k in range(len(durs))]
    chords = [next((sp for a, b, sp, _ in timeline if a <= s < b), None) for s in starts_t]
    strong = [_on_beat(song, s) for s in starts_t]
    scale = _pentatonic(song, held.start)
    h, t = held.midi, nxt.midi
    pitches = [p for p in range(h - FILL_RANGE, h + FILL_RANGE + 1) if p % 12 in scale]
    ends = {t} | {q for q in _neighbours(pitches, t) if abs(q - t) <= 2 and (chords[-1] is None or
                                                                          q % 12 in chords[-1].tones)}
    shape = [_sign(a, b) for a, b in zip(ps, ps[1:])]
    best = None
    for d in range(-2 * FILL_RANGE, 2 * FILL_RANGE + 1):
        lick = _echo_shifted(ps, d, pitches, ends, shape, (chords, strong, t))
        if lick is None:
            continue
        cost = FILL_ECHO_SNAP_COST * sum(abs(q - p - d) for p, q in zip(ps, lick)) + FILL_ECHO_SHIFT_COST * abs(d) / 2
        if best is not None and cost >= best[0]:
            continue
        frets = lick_frets(lick, (6 - held.string, held.fret), max_fret)
        if frets is not None:
            best = (cost, [(s, s + du, p, 6 - st, fr) for s, du, p, (st, fr) in zip(starts_t, durs, lick, frets)])
    return None if best is None else (best[0], FillFigure('echo', durs), best[1])


def _echo_options(song, notes, i, nxt, max_fret, timeline):
    """[(cost, FillFigure('echo'), notes)] of the motif echoes (echo_motifs, _echo_lick) that fit after notes[i]."""
    out = []
    for motif in echo_motifs(song, notes, i):
        found = _echo_lick(song, notes[i], nxt, motif, max_fret, timeline)
        if found is not None:
            out.append(found)
    return out


def _fill_target(notes, i):
    """The Note the fill after notes[i] leads into: the next note, or for the song's last note itself again (the
    turnaround, _wide_candidates)."""
    if i + 1 < len(notes):
        return notes[i + 1]
    last = notes[-1]
    return Note(last.end, last.end, last.midi, last.string, last.fret)


def _shape_options(song, held, nxt, long, direction, max_fret, timeline, tonic=None):
    """[(cost, FillFigure, notes)] of the figures that fit after one pulse of `held` before `nxt`: for a `long` place
    (a section change, the turnaround) only the longest ones (within an eighth of the longest that fits), else the
    short ones (FILL_SHORT_PULSES pulses at most); `tonic` as _figure_lick."""
    pulse = pulse_length(song.measure_at(held.start).ts)
    room = nxt.start - held.start - pulse
    figs = [f for f in _fill_figures(song, held.start + pulse) if f.length <= room]
    if long and figs:
        top = max(f.length for f in figs)
        figs = [f for f in figs if f.length >= top - _E]
    elif not long:
        figs = [f for f in figs if f.length <= FILL_SHORT_PULSES * pulse]
    out = []
    for f in figs:
        found = _figure_lick(song, held, nxt, f, direction, max_fret, timeline, tonic)
        if found is not None:
            out.append((found[0], f, found[1]))
    return out


def _shape_fills(song, notes, cands, licks, max_fret, timeline, tonic=None, names=None):
    """The rhythm and contour of every fill, in time order: {index of the
    held note: (rest, [(start, end, midi, string, fret)])}. Each place of `licks` (the places _strict_fills and
    _more_fills chose; their even lick is the fallback) takes its cheapest _shape_options figure: the lick's own
    cost (contour as an answer included) plus FILL_EVEN_COST for even eighths, FILL_REPEAT_COST for the previous fill's rhythm and contour again,
    FILL_RHYTHM_REPEAT_COST for its rhythm alone and FILL_USED_COST per earlier fill of the song with a figure of the
    same name (FillFigure.name: the families rotate). The motif echoes (_echo_options, step 7f) compete with the
    figures: FILL_ECHO_PREFER cheaper while fewer than one fill in FILL_ECHO_SHARE so far was an echo, else
    FILL_ECHO_SPARE dearer. `tonic` (fill_mode) lets a lick pass through the leading tone over the dominant; `names`, a
    dict, gets each fill's figure name."""
    weights = _fill_weights(song, notes, cands)
    out, prev, used = {}, None, {}
    for i in sorted(licks):
        lick, _line, unit = licks[i]
        held, nxt = notes[i], _fill_target(notes, i)
        direction = answer_direction(notes, i)
        own = [(s, s + unit, p, st, fr) for s, p, st, fr in lick]
        options = [(FILL_FALLBACK_COST, FillFigure('even', (unit,) * len(lick)), own)]
        options += _shape_options(song, held, nxt, weights.get(i, 0) >= FILL_WEIGHT_TURN, direction, max_fret, timeline,
                                  tonic)
        echo_due = used.get('echo', 0) * FILL_ECHO_SHARE <= len(out)
        options += [(c + (-FILL_ECHO_PREFER if echo_due else FILL_ECHO_SPARE), f, ns)
                    for c, f, ns in _echo_options(song, notes, i, nxt, max_fret, timeline)]

        def total(option, prev=prev, held=held):
            cost, fig, ns = option
            shape = ((fig.durs, fig.rest), lick_contour(held.midi, [x[2] for x in ns]))
            return (cost + FILL_EVEN_COST * (fig.name == 'even') + FILL_REPEAT_COST * (shape == prev)
                    + FILL_USED_COST * used.get(fig.name, 0) * (fig.name != 'echo')
                    + FILL_RHYTHM_REPEAT_COST * (prev is not None and shape[0] == prev[0]))
        best = min(options, key=total)          # stable: the earlier option on a tie
        _cost, fig, ns = best
        prev = ((fig.durs, fig.rest), lick_contour(held.midi, [x[2] for x in ns]))
        used[fig.name] = used.get(fig.name, 0) + 1
        out[i] = (fig.rest, ns)
        if names is not None:
            names[i] = fig.name
    return out


# step 7g: the guitar idioms of a fill (_fill_idioms); one of the main ones per fill at most, chosen by score
FILL_IDIOM_BASE = {'blue': 1.0, 'bend': 0.9, 'slide': 0.8, 'double': 0.7, 'none': 0.6}
FILL_IDIOM_USED = 1.0                # score malus per earlier fill of the song with the same idiom (or none): they rotate
FILL_BLUE_GRACE = Fr(1, 4)           # the blue note's minor third: a sixteenth grace, never sustained
FILL_BLUE_TONIC_BONUS = 0.25         # ... preferred over the tonic chord (the classic turn)
FILL_BEND_MIN = Fr(1, 2)             # a bent note lasts at least an eighth
FILL_BEND_MIN_FRET = (3, 3, 3, 2, 2, 2)   # the lowest fret a bend starts on, per string (0 = low E): not fret 1-2 low
FILL_WHOLE_BEND_STRING = 3           # whole-tone bends only from the G string up
FILL_SLIDE_MAX = 5                   # a slide moves 1-5 frets
FILL_SLIDE_INTO_BONUS = 0.25         # the slide into the lick's first note is preferred
FILL_VIBRATO_MIN = Fr(1)             # a lick's last note held this long (quarters) gets vibrato
FILL_OPEN_PULL_MAX_FRET = 4          # a pull-off to an open string from a fret up to this one (the low position)


def _blue_note(song, lick, major, minor, timeline, slid):
    """(score bonus, notes) of the blue note in `lick` (Notes), or None: in a major key the lick note on the key's
    major third (fretted, at least two sixteenths, sixteenths_fit) starts as the minor third, a FILL_BLUE_GRACE grace a
    fret lower on its string, hammered (or slid, `slid`, from fret 2 up) into the third; over the tonic chord first."""
    if minor:
        return None
    third, best = (major + 4) % 12, None
    for k, n in enumerate(lick):
        if (n.midi % 12 != third or n.fret < 1 or n.end - n.start < 2 * FILL_BLUE_GRACE
                or not sixteenths_fit(song, n.start)):
            continue
        chord = next((sp for a, b, sp, _ in timeline if a <= n.start < b), None)
        bonus = FILL_BLUE_TONIC_BONUS if chord is not None and chord.root == major else 0
        if best is None or bonus > best[0]:
            best = (bonus, k)
    if best is None:
        return None
    bonus, k = best
    n = lick[k]
    slide = slid and n.fret >= 2
    prev = lick[k - 1] if k else None
    g = n.start + FILL_BLUE_GRACE
    grace = Note(n.start, g, n.midi - 1, n.string, n.fret - 1, legato=prev is not None and not prev.bend
                 and S2B.is_hopo_pair((6 - prev.string, prev.fret), (6 - n.string, n.fret - 1)))
    main = replace(n, start=g, legato=not slide, slide=slide)
    return bonus, [*lick[:k], grace, main, *lick[k + 1:]]


def _bend_of(n, major, minor):
    """The half steps the lick note `n` can be bent up by (0: none): the key's major third from its second (a whole
    tone, from the G string up) or, in a major key, from its minor third (a half tone, from the D string up), the sixth
    from the fifth (a whole tone); the note at least FILL_BEND_MIN long and the bend not below FILL_BEND_MIN_FRET."""
    if n.end - n.start < FILL_BEND_MIN or n.fret < 1:
        return 0
    degree = (n.midi - major) % 12
    options = []
    if degree in (4, 9) and n.string >= FILL_WHOLE_BEND_STRING:
        options.append(2)
    if degree == 4 and not minor and n.string >= 2:
        options.append(1)
    return next((b for b in options if n.fret - b >= FILL_BEND_MIN_FRET[n.string]), 0)


def _bend(lick, major, minor):
    """(score bonus, notes) with the longest bendable lick note (_bend_of) fretted lower and bent up to its pitch, or
    None. The bent note is picked, the note after it too (no hammer-on / pull-off from a bend)."""
    best = None
    for k, n in enumerate(lick):
        b = _bend_of(n, major, minor)
        if b and (best is None or n.end - n.start > best[0]):
            best = (n.end - n.start, k, b)
    if best is None:
        return None
    length, k, b = best
    n = lick[k]
    out = list(lick)
    out[k] = replace(n, midi=n.midi - b, fret=n.fret - b, bend=b, legato=False, slide=False)
    if k + 1 < len(out):
        out[k + 1] = replace(out[k + 1], legato=False)
    return float(min(length, 1)) / 4, out


def _stop_of(song, n, max_fret, name=None):
    """(shape, interval name) of the double stop on the lick note `n`: the key's third below it on the next lower
    string, else the sixth with a string skipped (HARMONY_INTERVALS, harmony_shape: playable shapes only), the note
    kept on its own string and fret; `name` asks for that interval only. None when none fits."""
    scale = _key_scale(song, n.start)
    for steps, gap, kind in HARMONY_INTERVALS:
        q = diatonic_below(scale, n.midi, steps)
        if q is None or (name is not None and kind != name):
            continue
        shape = harmony_shape(n.midi, q, gap, GUITAR_HIGH_TO_LOW, max_fret, 6 - n.string)
        if shape is not None and shape[1] == (6 - n.string, n.fret):
            return shape, kind
    return None


def _double_stops(song, lick, max_fret):
    """(score bonus, notes, stops [(start, end, shape)]) with the lick's last note a double stop (_stop_of: the pedal
    steel thirds or sixths), and the note before it too in the same interval when the lick keeps a single note (a
    short figure in parallel thirds / sixths); None when the last note has none."""
    last = _stop_of(song, lick[-1], max_fret)
    if last is None:
        return None
    shape, kind = last
    stops = [(lick[-1].start, lick[-1].end, shape)]
    keep = lick[:-1]
    if len(keep) >= 2 and not keep[-1].bend:
        before = _stop_of(song, keep[-1], max_fret, kind)
        if before is not None:
            stops.insert(0, (keep[-1].start, keep[-1].end, before[0]))
            keep = keep[:-1]
    return 0, keep, stops


def _slide(held, rest, lick):
    """(score bonus, notes) with one slide: from the held note into the lick's first note (no rest between, one
    string, both fretted, 1-FILL_SLIDE_MAX frets apart; FILL_SLIDE_INTO_BONUS) or between two lick notes of one string
    (the widest such pair), or None."""
    cands = []
    first = lick[0]
    if (rest == 0 and held.end == first.start and held.string == first.string and held.fret >= 1 and first.fret >= 1
            and 1 <= abs(held.fret - first.fret) <= FILL_SLIDE_MAX):
        cands.append((FILL_SLIDE_INTO_BONUS, 0))
    for k in range(1, len(lick)):
        a, b = lick[k - 1], lick[k]
        if (a.string == b.string and a.fret >= 1 and b.fret >= 1 and 1 <= abs(a.fret - b.fret) <= FILL_SLIDE_MAX
                and not a.bend and not b.bend and a.end == b.start):
            cands.append((abs(a.fret - b.fret) / 20, k))
    if not cands:
        return None
    bonus, k = max(cands, key=lambda c: (c[0], -c[1]))
    out = list(lick)
    out[k] = replace(out[k], slide=True, legato=False)
    return bonus, out


def _open_pull_off(lick):
    """`lick` with one pull-off to an open string where the position allows it: a fretted note (fret 1 to
    FILL_OPEN_PULL_MAX_FRET) followed by the open pitch of its own string is pulled off to that open string (the note
    after it then hammered on from the open string where it can be); -> (notes, True) or (lick, False)."""
    for k in range(1, len(lick)):
        a, b = lick[k - 1], lick[k]
        open_pitch = GUITAR_HIGH_TO_LOW[5 - a.string]
        if (1 <= a.fret <= FILL_OPEN_PULL_MAX_FRET and not a.bend and not b.bend and not b.slide
                and b.midi == open_pitch and (b.string, b.fret) != (a.string, 0) and a.end == b.start):
            out = list(lick)
            out[k] = replace(b, string=a.string, fret=0, legato=True)
            if k + 1 < len(out) and not out[k + 1].slide and not out[k + 1].bend:
                c = out[k + 1]
                out[k + 1] = replace(c, legato=S2B.is_hopo_pair((6 - a.string, 0), (6 - c.string, c.fret)))
            return out, True
    return lick, False


def _fill_idioms(song, held, rest, lick, key, max_fret, timeline, used, counts):
    """The guitar idioms of one fill: -> (notes, stops [(start, end,
    shape)]). `lick`: its Notes (legato set), `held` the cut line-end Note before it, `rest` the rest between them,
    `key` = (the key signature's major tonic, minor: fill_mode). At most one main idiom, the best scored of
    FILL_IDIOM_BASE (plus its own bonus) minus FILL_IDIOM_USED per earlier fill of the song with it (`used`, a dict;
    'none' rotates too): a blue note (_blue_note), double stops (_double_stops), a bend (_bend) or a slide (_slide).
    Then a pull-off to an open string where the position allows it (_open_pull_off) and vibrato on a held last note
    (FILL_VIBRATO_MIN). `counts` (a dict) gets 'blue_notes', 'double_stops', 'bends', 'slides', 'open_pull_offs',
    'vibrato'."""
    major, minor = key
    found = {'none': (0, lick, [])}
    blue = _blue_note(song, lick, major, minor, timeline, used.get('blue', 0) % 2 == 1)
    stops = _double_stops(song, lick, max_fret)
    bend = _bend(lick, major, minor)
    slide = _slide(held, rest, lick)
    for name, got in (('blue', blue), ('bend', bend), ('slide', slide)):
        if got is not None:
            found[name] = (got[0], got[1], [])
    if stops is not None:
        found['double'] = stops
    best = max(found, key=lambda k: (FILL_IDIOM_BASE[k] + found[k][0] - FILL_IDIOM_USED * used.get(k, 0),
                                     -list(FILL_IDIOM_BASE).index(k)))
    used[best] = used.get(best, 0) + 1
    _bonus, notes, chords = found[best]
    key_name = {'blue': 'blue_notes', 'double': 'double_stops', 'bend': 'bends', 'slide': 'slides'}.get(best)
    if key_name:
        counts[key_name] = counts.get(key_name, 0) + (len(chords) if best == 'double' else 1)
    notes, pulled = _open_pull_off(notes)
    counts['open_pull_offs'] = counts.get('open_pull_offs', 0) + pulled
    if not chords and notes and not notes[-1].bend and notes[-1].end - notes[-1].start >= FILL_VIBRATO_MIN:
        notes[-1] = replace(notes[-1], vibrato=True)
        counts['vibrato'] = counts.get('vibrato', 0) + 1
    return notes, chords


FILL_IDIOM_INFO = ('blue_notes', 'double_stops', 'bends', 'slides', 'open_pull_offs', 'vibrato')


def build_lead_fills(song, max_fret=22):
    """lead_fills (call and response): build_lead's melody; where a printed line ends on a note of at least
    FILL_MIN_PULSES pulses (the last note of a line or the last one before a section change) and the next line starts
    late enough, a lick of three to six eighths fills the time up to the next line's first note: the key's major
    pentatonic, starting a scale step from the held note, ending on the next line's first note or on a tone of the
    sounding chord a step from it, moving by one or two scale steps, within a fifth of the held note and FILL_POSITION
    frets of its fret. The lick ends where the next line starts; the held note keeps at least one pulse and is cut where
    the lick begins (the lick lies at the end of the time, leading into the next line). Density: a fill before every
    section change where it fits, the other line ends one in FILL_LINE_GAP lines (no fill on a line next to one with a
    fill), chosen greedily by _best_place (spread over the song first, then musical weight and comfort), not in time
    order. Where that gives fewer than one fill per FILL_WIDE_SHARE printed lines (most hymns: the printed line breaks
    inside the sung phrase), the widened rule `_more_fills` adds shorter licks (two eighths, or sixteenths at a slow
    tempo) after a note of at least a pulse, chosen the same way: at a line end, at a phrase end inside a line, or on
    the song's last note (the turnaround). Then `_shape_fills` gives every fill, in time order, its rhythm figure
    (FillFigure: even eighths, after a rest, dotted, a sixteenth pair, an anticipation, triplets at a slow tempo; the
    groups of three in a compound meter), the longest that fits at a section change and the turnaround, a short one at
    the other places, its contour answering the sung line (answer_direction), and never the previous fill's rhythm and
    contour again where another figure fits; about one fill in FILL_ECHO_SHARE echoes the line's last sung notes
    (_echo_options: their rhythm and contour on the pentatonic, or as a sequence). Harmony (step 7f): the lick notes
    on a beat are tones of the sounding chord (fill_timeline: without chord symbols the tonic triad of fill_mode, which
    reads a song ending on the relative minor as minor), and over the dominant the leading tone may pass into the
    tonic, the only note outside the pentatonic. Lick notes one to four frets apart on one string are hammer-ons / pull-offs (`legato`); rsxml drops a
    pull-off where the hand moves into it (PositionShiftIntoPullOff, as for every part). Guitar idioms (step 7g,
    _fill_idioms): most fills get one, in turn by score: a blue note, a bend (Note.bend), a slide, or thirds / sixths
    as double stops (chord shapes with hand-shape regions, as lead_harmony); a pull-off to an open string where the
    position allows it, vibrato on a held last note. info adds 'fills', 'fill_notes', 'fill_echoes' and the idiom
    counts 'fill_<FILL_IDIOM_INFO>'."""
    part = build_lead(song, max_fret)
    part.name = 'lead_fills'
    notes = part.notes
    timeline = chord_timeline(song, False) if getattr(song, 'chords', None) else []
    tonic, minor = fill_mode(song, notes, timeline)
    timeline = fill_timeline(song, notes, timeline)
    cands = _fill_candidates(song, notes)
    licks = _strict_fills(song, notes, cands, max_fret, timeline)
    _more_fills(song, notes, cands, licks, max_fret, timeline)
    names = {}
    shaped = _shape_fills(song, notes, cands, licks, max_fret, timeline, tonic, names)
    key = ((tonic + 3) % 12 if minor else tonic, minor)
    out, used, counts, index = [], {}, {}, {}
    for i, n in enumerate(notes):
        out.append(n)
        if i not in shaped:
            continue
        rest, lick = shaped[i]
        n.end = min(n.end, lick[0][0] - rest)
        lick_notes = []
        for k, (start, end, p, string, fret) in enumerate(lick):   # the first lick note picked, the others legato
            legato = k > 0 and S2B.is_hopo_pair((6 - lick[k - 1][3], lick[k - 1][4]), (6 - string, fret))
            lick_notes.append(Note(start, end, p, string, fret, legato=legato))
        lick_notes, stops = _fill_idioms(song, n, rest, lick_notes, key, max_fret, timeline, used, counts)
        out.extend(lick_notes)
        for s, e, shape in stops:
            _add_chord(part, index, s, e, shape, 6)
    part.notes = out
    folded = part.info['folded']
    part.info = {**_lead_info(part, folded), 'fills': len(shaped),
                 'fill_notes': sum(len(v[1]) for v in shaped.values()),
                 'fill_echoes': sum(name == 'echo' for name in names.values()),
                 **{f'fill_{k}': counts.get(k, 0) for k in FILL_IDIOM_INFO}}
    part.info['highest_fret'] = max([part.info['highest_fret'], *(f for t in part.templates for f in t.frets)])
    return part


def legato_onsets(song):
    """The onsets of the melody notes reached legato: a slur leads into the note or it is a melisma (analysis 4.1, the
    user's decision of 2026-11-26: the union of the two; inner-voice and left-hand slurs are not used)."""
    return {ev.start for ev, _sung in song._melody_onsets() if ev.slur or ev.melisma}


def legato_flags(song, ev):
    """One flag per melody event: it is slurred from the event directly before it (no rest between)."""
    onsets = legato_onsets(song)
    return [i > 0 and e[0] in onsets and ev[i - 1][1] == e[0] for i, e in enumerate(ev)]


def vibrato_flags(song, ev):
    """One flag per melody event (analysis 4.3): a fermata, the last note of a printed line lasting at least two
    beats, or any note of at least half a bar."""
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    starts = [e[0] for e in ev]
    line_ends = {max((s for s in starts if a <= s < b), default=None) for a, b in song.lines}
    out = []
    for s, e, _m in ev:
        ts = song.measure_at(s).ts
        out.append(s in fermatas or e - s >= bar_length(ts) / 2 or (s in line_ends and e - s >= 2 * pulse_length(ts)))
    return out


FALL_OFF_MIN_PULSES = 2              # a note must last this many pulses (or carry a fermata) to fall off


def section_last(sections, starts):
    """The indices of the last event before every section change (`sections`: [(virtual position, name)], the first
    one's start is no change) and of the last event of all, for the sorted event starts `starts`."""
    last = {len(starts) - 1} if starts else set()
    for q, _name in sections[1:]:
        k = bisect.bisect_left(starts, q) - 1
        if k >= 0:
            last.add(k)
    return last


def fall_off_flags(song, ev, sections=None):
    """One flag per event of a part (analysis 4.5): the last event before every section change (`sections`, by default
    `sections.score_sections(song)`, the printed section words only: [(virtual position, name)]; the jump back of a
    repeat is a change too) and the last event of the score, when it lasts at least two pulses or has a fermata. A song
    without sections (or a stand-in without section data) only gets the last note."""
    if sections is None:
        sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    last = section_last(sections, [e[0] for e in ev])
    out = []
    for i, (s, e, _m) in enumerate(ev):
        pulse = pulse_length(song.measure_at(s).ts)
        out.append(i in last and (s in fermatas or e - s >= FALL_OFF_MIN_PULSES * pulse))
    return out


SLIDE_LEAP = (3, 7)                  # a slide leap: a minor third to a fifth up (analysis 4.5)
SLIDE_APPROACH = (1, 2)              # a gospel approach: one or two semitones up into a long note
SLIDE_KIND_SCORE = {'leap': 3.0, 'approach': 1.5}   # the leap is the more singer-like gesture, the approach the rarer one
SLIDE_DOWNBEAT = 2.0                 # the target starts on the measure's first beat: the note that matters
SLIDE_LONG_TARGET = 1.5              # the target lasts at least two pulses: time to hear the glide land
SLIDE_HIGHEST = 1.5                  # the target is the highest note of its printed line: the upward reach pays off
SLIDE_STABLE = 1.0                   # the target is degree 1, 3 or 5 of the key (a stable, resolved sound)
SLIDE_SHORT_SOURCE = 0.5             # the source lasts at most one pulse: a short pick-up into the target
SLIDE_SHORT_TARGET = -1.5            # the target is shorter than a pulse: a glide into a blip sounds like a mistake
SLIDE_MIN_SCORE = 6.0                # below this a candidate is dropped; tuned on the H book to ~1 line in 3 (391 / 1167)
SLIDE_APPROACH_SOURCE = 0.5          # an approach starts from a note of at most this many pulses
SLIDE_APPROACH_TARGET = 2            # ... and goes into one of at least this many pulses
STABLE_DEGREES = (0, 4, 7)           # semitones above the tonic of a major key


def slide_candidates(song, ev, legato=None):
    """The slide candidates of the melody events `ev`: (index, kind) of every pair (previous, this) without a rest
    between, inside one printed line (`song.lines`), the event not reached by a hammer-on / pull-off (`legato`, by
    default `legato_flags`): an ascending 'leap' of 3-7 semitones, or an 'approach' of 1-2 semitones from a short note
    into a long one. Descending steps and repeated notes are never candidates."""
    legato = legato_flags(song, ev) if legato is None else legato
    out = []
    for i in range(1, len(ev)):
        (s0, e0, m0), (s1, e1, m1) = ev[i - 1], ev[i]
        if legato[i] or e0 != s1 or _line_index(song, s0) != _line_index(song, s1):
            continue
        pulse = pulse_length(song.measure_at(s1).ts)
        step = m1 - m0
        if SLIDE_LEAP[0] <= step <= SLIDE_LEAP[1]:
            out.append((i, 'leap'))
        elif (SLIDE_APPROACH[0] <= step <= SLIDE_APPROACH[1] and e0 - s0 <= SLIDE_APPROACH_SOURCE * pulse
              and e1 - s1 >= SLIDE_APPROACH_TARGET * pulse):
            out.append((i, 'approach'))
    return out


def _line_index(song, q):
    return next((k for k, (a, b) in enumerate(getattr(song, 'lines', ())) if a <= q < b), -1)


def melody_slide_score(song, ev, i, kind):
    """The score of the slide candidate (i, kind) of the melody (constants SLIDE_*): the more it sounds like a singer's
    glide into an important note, the higher."""
    (s0, e0, _m0), (s1, e1, m1) = ev[i - 1], ev[i]
    meas = song.measure_at(s1)
    pulse = pulse_length(meas.ts)
    score = SLIDE_KIND_SCORE[kind]
    beat, off = metric_position(song, s1)
    if off == 0 and beat == meas.start:
        score += SLIDE_DOWNBEAT
    if e1 - s1 >= 2 * pulse:
        score += SLIDE_LONG_TARGET
    elif e1 - s1 < pulse:
        score += SLIDE_SHORT_TARGET
    line = _line_index(song, s1)
    if m1 >= max(e[2] for e in ev if _line_index(song, e[0]) == line):
        score += SLIDE_HIGHEST
    sharps = getattr(meas, 'key', None)
    if sharps is not None and (m1 - sharps * 7) % 12 in STABLE_DEGREES:
        score += SLIDE_STABLE
    if e0 - s0 <= pulse:
        score += SLIDE_SHORT_SOURCE
    return score


def slide_flags(song, ev, score=melody_slide_score, min_score=SLIDE_MIN_SCORE, candidates=slide_candidates):
    """One flag per melody event: True when the pair (previous event, this event) is the best slide place of its
    printed line (analysis 4.5): the highest-scoring candidate with at least `min_score`, ties to the earlier one, at
    most one per line. `score(song, ev, i, kind)` and `candidates(song, ev)` can be replaced (the bass line reuses
    the machinery with its own scoring)."""
    best = {}
    for i, kind in candidates(song, ev):
        value = score(song, ev, i, kind)
        line = _line_index(song, ev[i][0])
        if value >= min_score and (line not in best or value > best[line][0]):
            best[line] = (value, i)
    chosen = {i for _v, i in best.values()}
    return [i in chosen for i in range(len(ev))]


# --- the bass line's legato and slide places (analysis 4.1, 4.5; the pure functions, `build_bass` does not call them yet)

def bass_legato_flags(song, ev):
    """One flag per event of the bass voice (`ev` = [(start, end, pitch)] as `score2bass.bass_voice` gives them, the
    pitch may be shifted): a left-hand slur (`Ev.slur_lh`) leads into the note and the event before it ends where this
    one starts. The note is the lowest left-hand note starting at that onset, so a slur of the tenor (a higher note
    starting there) does not count. A lead sheet has no left hand, so no flags."""
    lowest = {}
    for e in song.lh_events:
        for p in e.pitches:
            key = e.start
            if key not in lowest or p < lowest[key][0]:
                lowest[key] = (p, e)
    return [i > 0 and ev[i - 1][1] == s and s in lowest and lowest[s][1].slur_lh for i, (s, _e, _m) in enumerate(ev)]


BASS_SLIDE_FOURTH_FIFTH = (5, 7)     # a slide up a fourth or a fifth into the new root (V -> I, IV -> I)
BASS_SLIDE_KIND_SCORE = {'root': 4.0, 'leap': 3.0, 'approach': 2.0}
BASS_SLIDE_LONG_TARGET = 1.5         # the target lasts at least two pulses
BASS_SLIDE_SHORT_SOURCE = 0.5        # the source lasts at most one pulse
BASS_SLIDE_MIN_SCORE = 4.5           # tuned on the H book to ~1 line in 3 (354 / 1167): a plain root slide is not enough


def _on_downbeat(song, s):
    beat, off = metric_position(song, s)
    return off == 0 and beat == getattr(song.measure_at(s), 'start', beat)


def _root_pcs(song):
    """[(start, end, pitch class of the chord's bass note)] from the chord timeline, [] without chord symbols."""
    if not getattr(song, 'chords', None):
        return []
    return [(s, e, sp.bass % 12) for s, e, sp, _name in chord_timeline(song, False)]


def bass_slide_candidates(song, ev, legato=None):
    """The slide candidates (index, kind) of the bass-voice events `ev`, every one into a note on the measure's first
    beat, from the directly preceding event in the same printed line, not a slurred step (`legato`, default
    `bass_legato_flags`): 'root' an ascending fourth or fifth into the chord root (without chord symbols every
    downbeat note counts as the root), 'leap' an ascending 3-7 semitones into a note of at least two pulses, 'approach'
    1-2 semitones up from a note of at most one pulse into a downbeat root. Descents and repeated notes are never
    candidates."""
    legato = bass_legato_flags(song, ev) if legato is None else legato
    roots = _root_pcs(song)
    out = []
    for i in range(1, len(ev)):
        (s0, e0, m0), (s1, e1, m1) = ev[i - 1], ev[i]
        if legato[i] or e0 != s1 or _line_index(song, s0) != _line_index(song, s1) or not _on_downbeat(song, s1):
            continue
        pulse = pulse_length(song.measure_at(s1).ts)
        step = m1 - m0
        is_root = not roots or any(a <= s1 < b and pc == m1 % 12 for a, b, pc in roots)
        if BASS_SLIDE_FOURTH_FIFTH[0] <= step <= BASS_SLIDE_FOURTH_FIFTH[1] and is_root:
            out.append((i, 'root'))
        elif SLIDE_LEAP[0] <= step <= SLIDE_LEAP[1] and e1 - s1 >= 2 * pulse:
            out.append((i, 'leap'))
        elif SLIDE_APPROACH[0] <= step <= SLIDE_APPROACH[1] and e0 - s0 <= pulse and is_root:
            out.append((i, 'approach'))
    return out


def bass_slide_score(song, ev, i, kind):
    """The score of the bass slide candidate (i, kind): the kind, a long target and a short source add to it."""
    (s0, e0, _m0), (s1, e1, _m1) = ev[i - 1], ev[i]
    pulse = pulse_length(song.measure_at(s1).ts)
    return (BASS_SLIDE_KIND_SCORE[kind] + (BASS_SLIDE_LONG_TARGET if e1 - s1 >= 2 * pulse else 0)
            + (BASS_SLIDE_SHORT_SOURCE if e0 - s0 <= pulse else 0))


def bass_slide_flags(song, ev, min_score=BASS_SLIDE_MIN_SCORE):
    """One flag per bass-voice event: the best slide place of each printed line (`slide_flags` with the bass scoring)."""
    return slide_flags(song, ev, bass_slide_score, min_score, bass_slide_candidates)


# --- the wider places of bass_expr: measured on the H book, the strict
# flags above left `bass_expr` equal to `bass` in 66 of 151 songs: 60 of them have no left-hand slur, the fret search
# keeps only 24 of the ~480 strict slide places (a fourth up is the next string at the same fret) and the fall-off
# needs a section end of two pulses on fret 3 or higher. The wider places are chosen on the frets the strict flags give
# (`_bass_frets`), so every one is realised on the bass; the bass line keeps its pitches and rhythm.
BASS_WIDE_SLIDE_UP = (1, 7)          # a wide slide place: 1-7 semitones up into a note on the measure's first beat ...
BASS_WIDE_SLIDE_SCORE = {'root': 3.0, 'third': 2.0, 'step': 1.5}   # ... a fourth / fifth, a third, a step (or a sixth)
BASS_WIDE_LEGATO_STEP = (1, 2)       # a hammer-on / pull-off without a slur: a step inside one beat, legato in time
BASS_WIDE_OFF_DOWNBEAT = -2.0       # a wide place on another pulse beat: only where the line has no downbeat place
BASS_LINE_END_PULSES = 2             # a held line end (or a fermata) falls off when its line has no other ornament


def _wide_slide_kind(step):
    if BASS_SLIDE_FOURTH_FIFTH[0] <= step <= BASS_SLIDE_FOURTH_FIFTH[1]:
        return 'root'
    if 3 <= step <= 4:
        return 'third'
    return 'step'


def _wide_slide_value(song, ev, legato, i, line):
    """The score of the wide slide place (i) of printed line `line` (see bass_wide_slides), None when it is no place."""
    (s0, e0, m0), (s1, e1, m1) = ev[i - 1], ev[i]
    step = m1 - m0
    if (legato[i] or e0 != s1 or _line_index(song, s0) != line or metric_position(song, s1)[1] != 0
            or not BASS_WIDE_SLIDE_UP[0] <= step <= BASS_WIDE_SLIDE_UP[1]):
        return None
    pulse = pulse_length(song.measure_at(s1).ts)
    return (BASS_WIDE_SLIDE_SCORE[_wide_slide_kind(step)] + (BASS_SLIDE_LONG_TARGET if e1 - s1 >= 2 * pulse else 0)
            + (BASS_SLIDE_SHORT_SOURCE if e0 - s0 <= pulse else 0)
            + (0 if _on_downbeat(song, s1) else BASS_WIDE_OFF_DOWNBEAT))


def bass_wide_slides(song, ev, frets, legato, strict):
    """The slide flags of bass_expr: per printed line the strict place (`strict`, bass_slide_flags) where the fret
    search `frets` keeps it on one string 1-7 frets up (S2B.is_slide_target_pair), else the best wide place there: a
    note on a pulse beat (metric_position) reached legato in time from the previous note of the line, 1-7 semitones up
    (BASS_WIDE_SLIDE_UP), not slurred (`legato`), scored by BASS_WIDE_SLIDE_SCORE plus bass_slide_score's long target
    and short source, BASS_WIDE_OFF_DOWNBEAT off the measure's first beat, ties to the earlier one. At most one per
    line."""
    out = [False] * len(ev)
    best = {}
    for i in range(1, len(ev)):
        if not S2B.is_slide_target_pair(frets[i - 1], frets[i]):
            continue
        line = _line_index(song, ev[i][0])
        if strict[i]:
            best[line] = (float('inf'), i)
            continue
        value = _wide_slide_value(song, ev, legato, i, line)
        if value is None:
            continue
        if line not in best or value > best[line][0]:
            best[line] = (value, i)
    for _v, i in best.values():
        out[i] = True
    return out


def bass_wide_legato(song, ev, frets, legato, slides):
    """The legato flags of bass_expr: the left hand's slurs (`legato`) plus, in a printed line without a slur or a
    slide, its first pair of two notes inside one beat (metric_position), legato in time, a step apart
    (BASS_WIDE_LEGATO_STEP) and a hammer-on / pull-off pair on the frets `frets` (S2B.is_hopo_pair)."""
    out = list(legato)
    busy = {_line_index(song, ev[i][0]) for i in range(len(ev)) if legato[i] or slides[i]}
    for i in range(1, len(ev)):
        (s0, e0, m0), (s1, _e1, m1) = ev[i - 1], ev[i]
        line = _line_index(song, s1)
        if (line in busy or e0 != s1 or _line_index(song, s0) != line
                or not BASS_WIDE_LEGATO_STEP[0] <= abs(m1 - m0) <= BASS_WIDE_LEGATO_STEP[1]
                or metric_position(song, s0)[0] != metric_position(song, s1)[0]
                or not S2B.is_hopo_pair(frets[i - 1], frets[i])):
            continue
        out[i] = True
        busy.add(line)
    return out


def bass_line_end_falls(song, ev, frets, falls, legato, slides):
    """The fall-off flags of bass_expr: fall_off_flags' (`falls`) plus the last note of every printed line whose line
    has no other ornament (`legato`, `slides`, `falls`), when it lasts BASS_LINE_END_PULSES pulses or has a fermata and
    lies on fret S2B.FALL_OFF_MIN_FRET or higher on `frets`."""
    out = list(falls)
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    busy = {_line_index(song, ev[i][0]) for i in range(len(ev)) if legato[i] or slides[i] or falls[i]}
    last = {}
    for i, (s, _e, _m) in enumerate(ev):
        last[_line_index(song, s)] = i
    for line, i in last.items():
        s, e, _m = ev[i]
        pulse = pulse_length(song.measure_at(s).ts)
        if (line >= 0 and line not in busy and frets[i][1] >= S2B.FALL_OFF_MIN_FRET
                and (s in fermatas or e - s >= BASS_LINE_END_PULSES * pulse)):
            out[i] = True
    return out


def bass_expr_flags(song, ev, max_fret=17):
    """(legato, slides, fall_offs) of an expressive bass line `ev` [(start, end, midi)] (bass_expr, bass_high_expr and
    their guitar copies by _copy_flags): the strict flags (bass_legato_flags, bass_slide_flags, fall_off_flags), then on
    the frets they give on the bass the wider places: bass_wide_slides, bass_wide_legato, bass_line_end_falls."""
    legato, strict, falls = bass_legato_flags(song, ev), bass_slide_flags(song, ev), fall_off_flags(song, ev)
    tuning = bass_open(False)
    frets = _bass_frets(song, [e[2] for e in ev], tuning, max_fret, legato=legato, slides=strict, fall_offs=falls)
    slides = bass_wide_slides(song, ev, frets, legato, strict)
    legato = bass_wide_legato(song, ev, frets, legato, slides)
    return legato, slides, bass_line_end_falls(song, ev, frets, falls, legato, slides)


PICK_GRIDS = (1, 2, 3, 4, 6, 8, 12, 16)                # subdivisions of a beat the pick pendulum is counted on


def metric_position(song, s):
    """(beat start, offset in the beat) of virtual position `s` on the pulse of its measure (score.pulse_length); a
    short first measure (a pickup) is counted from the end of the bar, so its notes keep their beat positions."""
    m = song.measure_at(s)
    pulse = pulse_length(m.ts)
    pos = s - m.start + (bar_length(m.ts) - m.length if m.vidx == 0 and m.length < bar_length(m.ts) else 0)
    beat = pos // pulse * pulse
    return s - (pos - beat), (pos - beat) / pulse


def pick_up_flags(song, ev):
    """One flag per melody event: picked upwards by the pendulum rule (analysis 6): the hand moves down on every beat
    and on every even step of the finest subdivision the notes of that beat use, up on the odd steps, so a rest only
    skips strokes and the next note restarts by its metric position (eighths D U, an eighth and two sixteenths
    D D U, a triplet D U D)."""
    pos = [metric_position(song, e[0]) for e in ev]
    grid = {}
    for beat, off in pos:
        n = next((g for g in PICK_GRIDS if (off * g).denominator == 1), PICK_GRIDS[-1])
        grid[beat] = max(grid.get(beat, 1), n)
    return [int(off * grid[beat]) % 2 == 1 for beat, off in pos]


def _is_slide(slurred, flagged, a, b):
    """A slurred pair 3-7 frets up on one string, or a flagged slide pair (`slide_flags`) 1-7 frets up, is a slide."""
    return bool(slurred and S2B.is_slide_pair(a, b)) or bool(flagged and S2B.is_slide_target_pair(a, b))


def _techniques(i, frets, flags, sflags, falls, target_slides=False):
    """{legato, slide, fall_off} of event i of an expressive part from its flags and the fret search's result `frets`
    [(string from high, fret)]: a slide by _is_slide (`target_slides`: only a flagged slide pair 1-7 frets up, as chosen
    by a builder that picks its slides itself), a legato where the flag is set, there is no slide and the pair is a
    hammer-on / pull-off (S2B.is_hopo_pair), a fall-off where flagged on a fret of at least S2B.FALL_OFF_MIN_FRET. The
    one place the flags-to-notes step decides the techniques: build_lead_expr, build_bass_expr, build_melody_expr,
    build_walk_expr and on_guitar use it (via _realise or directly)."""
    if target_slides:
        slide = sflags[i] and S2B.is_slide_target_pair(frets[i - 1], frets[i])
    else:
        slide = _is_slide(flags[i], sflags[i], frets[i - 1], frets[i])
    legato = flags[i] and not slide and S2B.is_hopo_pair(frets[i - 1], frets[i])
    return {'legato': legato, 'slide': slide, 'fall_off': falls[i] and frets[i][1] >= S2B.FALL_OFF_MIN_FRET}


def _realise(ev, frets, strings, flags, sflags, falls, vibrato=None, picks=None, target_slides=False):
    """[Note] of the events `ev` [(start, end, midi)] fretted as `frets` [(string, fret)] of the fret search (the
    string counted from the highest one) on a part of `strings` strings (Rocksmith numbering: `strings` - string, 6 - st
    on the guitar, 4 - st on the bass), with the techniques of _techniques and the vibrato / pick-up flags copied
    (None: none). The harmonic flag of the harmonic ornaments is added here."""
    notes = []
    for i, ((s, e, m), (st, fr)) in enumerate(zip(ev, frets)):
        notes.append(Note(s, e, m, strings - st, fr, vibrato=vibrato[i] if vibrato else False,
                          pick_up=picks[i] if picks else False,
                          **_techniques(i, frets, flags, sflags, falls, target_slides)))
    return notes


def _technique_info(notes, flags, vibrato=None):
    """The `info` counts of an expressive part: slurred (the legato flags set), legato, slides, vibrato (when the part
    has vibrato flags) and fall_offs."""
    info = {'slurred': sum(flags), 'legato': sum(n.legato for n in notes), 'slides': sum(n.slide for n in notes)}
    if vibrato is not None:
        info['vibrato'] = sum(vibrato)
    info['fall_offs'] = sum(n.fall_off for n in notes)
    return info


# --- harmonic ornaments of the melodic expressive parts
HARMONIC_ORNAMENT_FRETS = (12, 5, 4, 9)   # pitch-identical natural harmonics; never 7 (rsxml writes it without sustain)
# tuned on the H book (Log of step 3): the plan's 3 frets and 2 pulses left lead_expr 115 places (median 0 per song),
# bass_melody_expr and bass_arp_high_expr none; 5 frets (a hand shift of one position) and 1 pulse give every part
# enough, the per-line and per-song limits keep them rare
HARMONIC_REACH = 5                   # the harmonic's fret lies within this many frets of the fret the note is played on
HARMONIC_MIN_PULSES = 1              # a candidate lasts at least this many pulses
HARMONIC_MAX_PER_SONG = 5            # at most this many per part: the best-scoring ones (the song's last note first)
HARMONIC_SONG_END = 100.0            # the song's last note: always chosen when it is a candidate
HARMONIC_LINE_END = 2.0              # the last note of its printed line
HARMONIC_SECTION_END = 2.0           # the last note before a section change
HARMONIC_FERMATA = 2.0               # a fermata on the melody at the note's start
HARMONIC_LONG = 1.0                  # per pulse beyond HARMONIC_MIN_PULSES (at most HARMONIC_LONG_MAX)
HARMONIC_LONG_MAX = 2.0
HARMONIC_MIN_SCORE = 0.0             # below this a candidate is dropped (0: every candidate may be its line's best)
_TECHNIQUE_FIELDS = ('legato', 'slide', 'fall_off', 'pick_up', 'palm_mute', 'harmonic', 'tremolo', 'slap', 'pop')


def harmonic_place(note, opens, max_fret, reach=HARMONIC_REACH):
    """(string, fret) of a natural harmonic that sounds exactly `note.midi` (natural_harmonic), touched at a fret of
    HARMONIC_ORNAMENT_FRETS (at most `max_fret`) within `reach` frets of `note.fret`, on a string of `opens` (open
    pitches, Rocksmith numbering: 0 = the lowest string); the nearest fret wins, then the note's own string, then the
    order of HARMONIC_ORNAMENT_FRETS. None when there is none."""
    best = None
    for s, o in enumerate(opens):
        for k, hf in enumerate(HARMONIC_ORNAMENT_FRETS):
            if hf <= max_fret and natural_harmonic(o, hf) == note.midi and abs(hf - note.fret) <= reach:
                key = (abs(hf - note.fret), s != note.string, k)
                if best is None or key < best[0]:
                    best = (key, (s, hf))
    return best and best[1]


def harmonic_score(song, notes, i, line_ends, section_ends, fermatas):
    """The score of harmonic candidate i (constants HARMONIC_*): the song's last note, a line's last note, the last
    note before a section change, a fermata and a long note add to it."""
    n = notes[i]
    pulse = pulse_length(song.measure_at(n.start).ts)
    score = HARMONIC_SONG_END if i == len(notes) - 1 else 0.0
    score += HARMONIC_LINE_END if i in line_ends else 0.0
    score += HARMONIC_SECTION_END if i in section_ends else 0.0
    score += HARMONIC_FERMATA if n.start in fermatas else 0.0
    return score + min(HARMONIC_LONG_MAX, HARMONIC_LONG * float((n.end - n.start) / pulse - HARMONIC_MIN_PULSES))


def _harmonic_candidate(song, notes, i):
    """Whether note i can become a harmonic: it lasts HARMONIC_MIN_PULSES pulses, carries no technique and the next note
    is not reached legato or by a slide from it."""
    n = notes[i]
    pulse = pulse_length(song.measure_at(n.start).ts)
    nxt = notes[i + 1] if i + 1 < len(notes) else None
    if n.end - n.start < HARMONIC_MIN_PULSES * pulse or any(getattr(n, f) for f in _TECHNIQUE_FIELDS):
        return False
    return nxt is None or not (nxt.legato or nxt.slide)


def harmonic_flags(song, notes, opens, max_fret, reach=HARMONIC_REACH, min_score=HARMONIC_MIN_SCORE,
                   max_per_song=HARMONIC_MAX_PER_SONG):
    """One entry per note of an expressive part (the notes as the fret search and the technique flags made them):
    (string, fret) of the natural harmonic it becomes, else None. A candidate lasts at least HARMONIC_MIN_PULSES pulses,
    carries no technique (legato / slide target, fall-off, pick-up, ...), the next note is not reached legato or by a
    slide from it, and it has a pitch-identical harmonic within reach (harmonic_place). Of each printed line
    (`_line_index`) the best-scoring candidate (harmonic_score) of at least `min_score` is chosen, ties to the earlier;
    of those the `max_per_song` best (ties to the earlier) are kept.
    Vibrato does not exclude a note: the harmonic replaces it (vibrato_flags marks nearly every long note)."""
    fermatas = {e.start for e, _sung in song._melody_onsets() if e.fermata}
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    starts = [n.start for n in notes]
    section_ends = {bisect.bisect_left(starts, q) - 1 for q, _name in sections[1:]}
    lines = [_line_index(song, s) for s in starts]
    line_ends = {i for i in range(len(notes)) if i == len(notes) - 1 or lines[i + 1] != lines[i]}
    best = {}
    for i, n in enumerate(notes):
        if not _harmonic_candidate(song, notes, i):
            continue
        place = harmonic_place(n, opens, max_fret, reach)
        if place is None:
            continue
        value = harmonic_score(song, notes, i, line_ends, section_ends, fermatas)
        if value >= min_score and (lines[i] not in best or value > best[lines[i]][0]):
            best[lines[i]] = (value, i, place)
    kept = sorted(best.values(), key=lambda b: (-b[0], b[1]))[:max_per_song]
    chosen = {i: place for _v, i, place in kept}
    return [chosen.get(i) for i in range(len(notes))]


def _with_harmonics(notes, harmonics):
    """`notes` with every note `harmonics` (harmonic_flags) names turned into a natural harmonic: its string and fret
    those of the harmonic, `midi` and the timing unchanged, without vibrato."""
    return [replace(n, string=h[0], fret=h[1], harmonic=True, vibrato=False) if h else n
            for n, h in zip(notes, harmonics)]


def _harmonic_ornaments(song, notes, opens, max_fret):
    """(notes with the harmonic ornaments of harmonic_flags, their number)."""
    harm = harmonic_flags(song, notes, opens, max_fret)
    return _with_harmonics(notes, harm), sum(h is not None for h in harm)


def build_lead_expr(song, max_fret=22):
    """The lead with legato techniques (analysis 4.1-4.3, 5.2): the fret search rewards keeping a slurred or melisma
    pair on one string; a pair that ends up there 3-7 frets up is a `slide`, and so is a pair `slide_flags` picked (at most one per printed
    line, 1-7 frets up; the fret search rewards keeping it on one string), one 1-4 frets apart otherwise `legato`
    (rsxml writes slideTo + linkNext, or hammerOn / pullOff / hopo, under DLC Builder's rules); fermatas and long
    phrase-end notes get vibrato, the last note before a section change and of the score a fall-off
    (`fall_off_flags`, `Note.fall_off`: rsxml splits it into the held note and an unpitched slide down), and every fretted note gets its finger from the hand position (one finger per
    fret); a few long notes without a technique become natural harmonics (harmonic_flags, info `harmonics`; the
    harmonic replaces the vibrato). Only on the song sjj_rs marks with `song.pick_direction` (config rocksmith.pick_direction_song, an
    experiment to look at in the game) are the pick directions written, by the pendulum rule (pick_up_flags)."""
    ev, folded = _lead_events(song, max_fret)
    flags = legato_flags(song, ev)
    sflags = slide_flags(song, ev)
    vibrato = vibrato_flags(song, ev)
    falls = fall_off_flags(song, ev)
    picks = pick_up_flags(song, ev) if getattr(song, 'pick_direction', False) else [False] * len(ev)
    frets = S2B.assign_frets([e[2] for e in ev], GUITAR_HIGH_TO_LOW, max_fret, legato=flags, slides=sflags, fall_offs=falls)
    part = Part('lead_expr', 6)
    notes = _realise(ev, frets, 6, flags, sflags, falls, vibrato=vibrato, picks=picks)
    part.notes, harmonics = _harmonic_ornaments(song, notes, GUITAR_HIGH_TO_LOW[::-1], max_fret)
    part.info = {**_lead_info(part, folded), **_technique_info(part.notes, flags, [n.vibrato for n in part.notes]),
                 'harmonics': harmonics}
    if getattr(song, 'pick_direction', False):
        part.info['pick_up'] = sum(picks)
    return part


# --------------------------------------------------------------------------- bass

BASS_DROPD = [*S2B.STD_TUNING[:-1], S2B.DROPD_TUNING[-1]]   # G2 D2 A1 D1 (the low string tuned down a whole tone)
DROPD_MIN_GAIN = 2                                         # drop D is offered when it saves at least this many folded notes
CHORD_INTERVALS = (7, 12, 19, 24)                          # fifths and octaves above the lowest note
CHORD_MAX_NOTES = 3
CHORD_MAX_SPAN = 3                                         # fretted notes of a double stop within this many frets

# key -> (octave shift, drop D, double stops, melody), derived from the variant registry (sjjrs.variants, where each
# variant's parameters are explained); the keys are also the arrangement file names NNN_<key>.xml.
BASS_VARIANTS = {k: v.bass for k, v in VR.of('bass').items()}

# The game has three slots per instrument, so the variants are spread over colour packages (sjjrs.packages): every
# package is a complete song (its own album cover colour, its own DLC key) whose main and bonus arrangement of each
# instrument are the first two variants of its list the song has (packages.resolve).
SLOTS = ('main', 'bonus')
LOW_MAX_FOLD = 0.3
SLOT_FLAGS = {'main': (1, 0), 'alternative': (0, 0), 'bonus': (0, 1)}   # (represent, bonusArr) in the arrangement XML


def bass_open(drop_d=False):
    """Open-string pitches of the bass, string 1 = highest (the order of S2B.assign_frets)."""
    return BASS_DROPD if drop_d else S2B.STD_TUNING


def _bass_frets(song, pitches, tuning, max_fret, **flags):
    """S2B.assign_frets for a bass part: the hand span of the user's bass (song.bass_short_scale: 4 frets everywhere,
    else a long scale with 3 frets below fret S2B.LONG_SCALE_NARROW_BELOW)."""
    narrow = 0 if getattr(song, 'bass_short_scale', False) else S2B.LONG_SCALE_NARROW_BELOW
    return S2B.assign_frets(pitches, tuning, max_fret, narrow_below=narrow, **flags)


def _fold(p, low, high):
    while p < low:
        p += 12
    while p > high:
        p -= 12
    return p


LEAD_BASS_LOW = {-12: 40}                 # lowest written pitch of the chord bass of a lead sheet per octave shift (default 33)
LEAD_BASS_LOW_DEFAULT = 33                # shift 0: written A1-G#2, so that nothing has to be folded on 17 frets (-12: E2-D#3 -> E1-D#2)


def chord_bass_notes(song, shift=-12):
    """[(start, end, midi)] of the pseudo left hand of a lead sheet: per chord and bar the bass note of the chord (the root, the
    bass of a slash chord), with the fifth (when it is a chord tone) and the octave above it as extra notes that start together
    with it. The pitch lies in the octave that, after `shift`, fits the low E string (LEAD_BASS_LOW)."""
    low = LEAD_BASS_LOW.get(shift, LEAD_BASS_LOW_DEFAULT)
    out = []
    for s, e, sp, _ in chord_timeline(song, False):
        base = low + (sp.bass - low) % 12
        up = [base + 12] + ([base + 7] if (sp.bass + 7) % 12 in sp.tones else [])
        cuts = [s] + [vm.start for vm in song.measures if s < vm.start < e] + [e]       # a new pluck in every bar
        for a, b in zip(cuts, cuts[1:]):
            out += [(a, b, p) for p in (base, *up)]
    return out


def bass_notes(song, shift=-12):
    """[(start, end, midi)] of the left hand; a lead sheet has none, its chords make a pseudo one (chord_bass_notes)."""
    if song.is_lead_sheet:
        return chord_bass_notes(song, shift)
    return [(ev.start, ev.end, p) for ev in song.lh_events for p in ev.pitches]


def folded_count(song, shift, drop_d, max_fret=17):
    """How many notes of the lowest voice fall outside the instrument after the shift."""
    tuning = bass_open(drop_d)
    low, high = tuning[-1], tuning[0] + max_fret
    return sum(1 for e in S2B.bass_voice(bass_notes(song, shift)) if not low <= e[2] + shift <= high)


def wants_drop_d(song, max_fret=17):
    """Drop D is worth a separate arrangement where it saves notes that would otherwise be moved up an octave."""
    return folded_count(song, -12, False, max_fret) - folded_count(song, -12, True, max_fret) >= DROPD_MIN_GAIN


def _shape_cost(chosen):
    """Cost of a ((string, fret), ...) double-stop shape, None when its fretted notes span too many frets."""
    fr = [f for _, f in chosen if f > 0]
    if fr and max(fr) - min(fr) > CHORD_MAX_SPAN:
        return None
    strings = [s for s, _ in chosen]
    return sum(0.15 * f + (1.5 if f > 7 else 0) for _, f in chosen) + 0.5 * (max(strings) - min(strings))


def double_stop_shape(pitches, tuning, max_fret):
    """Cheapest way to play `pitches` (ascending) together: one note per string, the higher pitch on the higher
    string, the fretted notes within CHORD_MAX_SPAN frets. -> ((string, fret), ...) in the order of `pitches`
    (string 1 = highest), or None."""
    cands = [[(s, p - o) for s, o in enumerate(tuning, start=1) if 0 <= p - o <= max_fret] for p in pitches]
    best, best_cost = None, None

    def walk(i, chosen):
        nonlocal best, best_cost
        if i == len(cands):
            cost = _shape_cost(chosen)
            if cost is not None and (best_cost is None or cost < best_cost):
                best, best_cost = tuple(chosen), cost
            return
        for s, f in cands[i]:
            if not chosen or s < chosen[-1][0]:           # strictly higher string for the higher pitch
                walk(i + 1, chosen + [(s, f)])

    walk(0, [])
    return best


def _bass_stops(song, shift=-12):
    """[start, end, [pitches]] where the lowest voice starts: the lowest note and the fifths / octaves above it
    that start together with it."""
    notes = bass_notes(song, shift)
    out = []
    for e in S2B.bass_voice(notes):
        up = sorted({p for s, _, p in notes if s == e[0] and p - e[2] in CHORD_INTERVALS})
        out.append([e[0], e[1], [e[2], *up]])
    return out


def _melody_stops(song, chords):
    """[start, end, [pitches]] of the melody (top voice of the right hand), ascending, the melody last; with
    `chords` the fifths and octaves below it that the right hand starts together with it come first. A lead sheet has no
    lower voices: there the chord symbol above the note gives them (_lead_sheet_under)."""
    starts = {}
    for ev in song.rh_events:
        starts.setdefault(ev.start, set()).update(ev.pitches)
    timeline = chord_timeline(song, False) if chords and song.is_lead_sheet else []
    out, used = [], set()
    for t, e, p in melody_events(song):
        if timeline:
            k = next((k for k, (s, e_, _, _) in enumerate(timeline) if s <= t < e_), None)
            under = [] if k is None or k in used else _lead_sheet_under(p, timeline[k][2])
            if under:
                used.add(k)                                # one double stop per chord: its first note that has one
        else:
            under = sorted(q for q in starts.get(t, ()) if chords and p - q in CHORD_INTERVALS)
        out.append([t, e, [*under, p]])
    return out


def _lead_sheet_under(p, spec):
    """[pitch] to play below the melody note `p` of a lead sheet under the chord `spec`: the chord's root, when it lies a
    fifth or an octave below the melody (the melody on the chord's fifth or on its root). A third or a note outside the
    chord stays alone. _melody_stops takes only the first such note of each chord: every note that has one would make
    30-50 % of the notes double stops, the first per chord 20-38 % (songs 152-164), near the top of the 2-29 % that the
    right hand of the four-part pages gives."""
    if spec is None:
        return []
    return [q for q in (p - 12, p - 7) if q % 12 == spec.root % 12]


def melody_shift(stops, low, high):
    """The lowest octave shift in which the most groups fit the instrument."""
    def out(s):
        return sum(1 for st in stops if st[2][0] + s < low or st[2][-1] + s > high)
    return min(range(0, -61, -12), key=lambda s: (out(s), s))


def _fold_stops(stops, shift, ref, low, high):
    """Shift every group by `shift` and fold it into the instrument (the whole group moves, so its intervals stay);
    the stops are changed in place. -> how many groups had to be folded."""
    folded = 0
    for st in stops:
        base = st[2][ref]
        top = base + shift
        if not low <= top <= high:
            folded += 1
            top = _fold(top, low, high)
        st[2] = [p - base + top for p in st[2] if low <= p - base + top <= high]
    return folded


def _stop_shape(ps, tuning, max_fret, melody):
    """The double-stop shape of one group, dropping pitches (the lowest for the melody variants, else the highest)
    until one fits; None when no two pitches do (the group then plays only the note that is always played)."""
    while len(ps) >= 2:
        shape = double_stop_shape(ps, tuning, max_fret)
        if shape is not None:
            return shape
        ps = ps[1:] if melody else ps[:-1]
    return None


def _add_chord(part, index, s, e, shape, strings=4):
    """Add the double stop `shape` over [s, e] to the part, sharing templates through `index` (`strings` = the
    instrument's string count: string 1 = the highest, template index 0 = the lowest)."""
    frets = [-1] * 6
    for st_, fr in shape:
        frets[strings - st_] = fr
    key = tuple(frets)
    if key not in index:
        index[key] = len(part.templates)
        part.templates.append(Template('', key, (-1,) * 6))
    cid = index[key]
    part.regions.append((s, e, cid))
    part.strums.append(Strum(s, e, cid, len(part.regions) - 1))


def build_bass(song, max_fret=17, variant='bass'):
    """One bass arrangement (see BASS_VARIANTS): the lowest voice of the left hand (or the melody) moved by an octave
    shift, notes that still fall outside the instrument folded by octaves; 'chords' variants also play the fifths and
    octaves together where the hand has them."""
    special = {'bass_walk': build_walk, 'bass_boomchick': build_bass_boomchick, 'bass_arp': build_bass_arp,
               'bass_eighths': build_bass_eighths, 'bass_octaves': build_bass_octaves,
               'bass_octaves_expr': build_bass_octaves_expr,
               'bass_slap': build_bass_slap, 'bass_slap_expr': build_bass_slap_expr, 'bass_bossa': build_bass_bossa, 'bass_bossa_expr': build_bass_bossa_expr,
               'bass_arp_high': build_bass_arp_high, 'bass_melody_expr': build_melody_expr, 'bass_hymn': build_hymn,
               'bass_melody_octaves': build_bass_melody_octaves,
               'bass_melody_octaves_expr': build_bass_melody_octaves_expr,
               'bass_melody_slap': build_bass_melody_slap, 'bass_melody_slap_expr': build_bass_melody_slap_expr,
               'bass_stem': build_stem, 'bass_arp_expr': build_bass_arp_expr,
               'bass_arp_high_expr': lambda s, mf: build_bass_arp_expr(s, mf, high=True),
               'bass_walk_expr': build_walk_expr}.get(variant)
    if special:
        return special(song, max_fret)
    if variant in BASS_EXPR_SOURCE:
        return build_bass_expr(song, max_fret, variant)
    shift, drop_d, chords, melody = BASS_VARIANTS[variant]
    tuning = bass_open(drop_d)
    low, high = tuning[-1], tuning[0] + max_fret
    if melody:
        stops = _melody_stops(song, chords)
        if shift is None:
            shift = melody_shift(stops, low, high)
    elif chords:
        stops = _bass_stops(song, shift)
    else:
        stops = [[e[0], e[1], [e[2]]] for e in S2B.bass_voice(bass_notes(song, shift))]
    ref = -1 if melody else 0                              # the note that is always played: the melody / the lowest note
    folded = _fold_stops(stops, shift, ref, low, high)
    singles = _bass_frets(song, [st[2][ref] for st in stops], tuning, max_fret)
    part = Part(variant, 4)
    part.tuning = [-2 if drop_d else 0, 0, 0, 0, 0, 0]
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]      # Rocksmith numbering, 0 = lowest string
    index = {}
    n_chords = 0
    for (s, e, ps), pos in zip(stops, singles):
        shape = _stop_shape(ps, tuning, max_fret, melody)
        if shape is None:
            part.notes.append(Note(s, e, ps[ref], 4 - pos[0], pos[1]))
            continue
        _add_chord(part, index, s, e, shape)
        n_chords += 1
    frets_used = [n.fret for n in part.notes] + [f for t in part.templates for f in t.frets]
    part.info = {'notes': len(part.notes), 'chords': n_chords, 'octave_shift': shift, 'folded': folded,
                 'events': len(stops), 'drop_d': drop_d, 'highest_fret': max(frets_used, default=0)}
    return part


BASS_EXPR_SOURCE = {'bass_expr': 'bass', 'bass_high_expr': 'bass_high'}     # expressive bass line -> its plain source
HARMONIC_BASS_EXPR = ('bass_high_expr',)      # the expressive bass lines with harmonic ornaments (bass_expr: few places)


def build_bass_expr(song, max_fret=17, variant='bass_expr'):
    """`bass_expr` / `bass_high_expr`: the same pitches and rhythm as the source (`bass` / `bass_high`: the lowest
    left-hand voice, shifted and folded the same way), the frets searched with the legato flags of the bass voice
    (`bass_legato_flags`: hammer-on / pull-off on the left hand's slurs), the slide flags (`bass_slide_flags`: a slide
    up into a chord root, at most one per printed line) and the fall-off flags (`fall_off_flags`: the last note before
    a section change and of the score); the notes carry the techniques as in build_melody_expr (rsxml's fingers,
    short-scale fingering on a short-scale bass). No vibrato. `bass_high_expr` (HARMONIC_BASS_EXPR) also gets the harmonic
    ornaments of harmonic_flags (at most one per printed line, info `harmonics`). `info` is the source's plus slurred,
    legato, slides, fall_offs."""
    shift = BASS_VARIANTS[variant][0]
    tuning = bass_open(False)
    low, high = tuning[-1], tuning[0] + max_fret
    stops = [[e[0], e[1], [e[2]]] for e in S2B.bass_voice(bass_notes(song, shift))]
    folded = _fold_stops(stops, shift, 0, low, high)
    ev = [(s, e, ps[0]) for s, e, ps in stops]
    flags, sflags, falls = bass_expr_flags(song, ev, max_fret)
    frets = _bass_frets(song, [e[2] for e in ev], tuning, max_fret, legato=flags, slides=sflags, fall_offs=falls)
    part = Part(variant, 4)
    part.tuning = [0] * 6
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    part.notes = _realise(ev, frets, 4, flags, sflags, falls)
    if variant in HARMONIC_BASS_EXPR:
        part.notes, harmonics = _harmonic_ornaments(song, part.notes, part.open, max_fret)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': shift, 'folded': folded, 'events': len(ev),
                 'drop_d': False, 'highest_fret': max((n.fret for n in part.notes), default=0),
                 **_technique_info(part.notes, flags)}
    if variant in HARMONIC_BASS_EXPR:
        part.info['harmonics'] = harmonics
    return part


GUITAR_FRET_CAP = 4                  # a guitar copy stays on frets 0-4 unless a note or double stop needs more
GUITAR_HARMONIC_MAX_FRET = 12        # a source harmonic stays one on the guitar at a fret up to this (harmonic_place)


def _guitar_events(part):
    """[(start, end, [sounding pitches on the guitar, ascending], Note or None for a double stop)] of a bass part. The
    pitches are those the bass part's frets sound."""
    out = [(n.start, n.end, [n.midi + 12 if n.harmonic else part.open[n.string] + n.fret + 12], n)
           for n in part.notes]
    for st in part.strums:
        frets = part.templates[st.chord].frets
        out.append((st.start, st.end, sorted(o + f + 12 for o, f in zip(part.open, frets) if f >= 0), None))
    return sorted(out, key=lambda ev: ev[0])


def _playable(pitches, tuning, max_fret):
    if len(pitches) > 1:
        return double_stop_shape(pitches, tuning, max_fret) is not None
    return any(0 <= pitches[0] - o <= max_fret for o in tuning)


def _guitar_cap(events, tuning):
    """The lowest fret limit from GUITAR_FRET_CAP up on which every note and double stop of `events` can be played."""
    cap = GUITAR_FRET_CAP
    for _s, _e, ps, _n in events:
        while not _playable(ps, tuning, cap):
            cap += 1
    return cap


def _carried_flags(part):
    """Whether the techniques of `part` are read off its notes for the guitar copy (_copy_flags): a source the score's
    flag helpers cannot recompute (bass_walk_expr: its fills and approach slides are chosen by build_walk_expr) whose
    notes carry a technique."""
    known = part.name == 'bass_melody_expr' or part.name in BASS_EXPR_SOURCE
    return not known and any(n.legato or n.slide or n.fall_off for n in part.notes)


def _copy_flags(song, part):
    """(legato, slides, fall_offs) flags for the fret search of an expressive source part, else three None. The known
    sources (bass_melody_expr, BASS_EXPR_SOURCE) get them recomputed from the score; a part whose notes carry techniques
    (_carried_flags) gets the ones its notes realise, one per event of _guitar_events (a double stop: none), so the
    guitar's fret search keeps the same pairs on one string; a plain part gets none."""
    if _carried_flags(part):
        notes = [n for _s, _e, _ps, n in _guitar_events(part)]
        return ([bool(n and n.legato) for n in notes], [bool(n and n.slide) for n in notes],
                [bool(n and n.fall_off) for n in notes])
    if part.name != 'bass_melody_expr' and part.name not in BASS_EXPR_SOURCE:
        return None, None, None
    ev = [(n.start, n.end, n.midi) for n in part.notes]
    if part.name == 'bass_melody_expr':
        return legato_flags(song, ev), slide_flags(song, ev), fall_off_flags(song, ev)
    return bass_expr_flags(song, ev)


def on_guitar(song, part, key):
    """A bass part of `song` as a guitar part: the same rhythm, every pitch an octave higher (the bass is tuned an
    octave below the guitar's four lowest strings), fretted anew on all six strings of the guitar (the tuning offsets of
    the low strings kept, so drop D stays drop D) within the lowest fret limit the part allows (GUITAR_FRET_CAP,
    _guitar_cap). An expressive source gets its legato / slide / fall-off places from the same flags as on the bass
    (_copy_flags; bass_walk_expr: the techniques its notes carry, a slide only where the source slides), realised where
    the new fretting allows them; a harmonic of the source stays one where a pitch-identical harmonic lies within
    HARMONIC_REACH of the new fret (harmonic_place, at most GUITAR_HARMONIC_MAX_FRET), else it is a plain note (info
    `harmonics`, `harmonics_plain` when the source counts harmonics); vibrato is kept and `info` gets
    `source` = the bass part's name. The bass part is not changed."""
    tuning = list(part.tuning[:4]) + [0, 0]
    opened = [o + t for o, t in zip(CH.OPEN, tuning)]
    high_to_low = opened[::-1]
    events = _guitar_events(part)
    cap = _guitar_cap(events, high_to_low)
    top = part.name in BASS_VARIANTS and BASS_VARIANTS[part.name][3]     # the note always played: the melody / the lowest
    flags, sflags, falls = _copy_flags(song, part)
    carried = _carried_flags(part)
    frets = S2B.assign_frets([ps[-1 if top else 0] for _s, _e, ps, _n in events], high_to_low, cap,
                             legato=flags, slides=sflags, fall_offs=falls)
    out = replace(part, name=key, strings=6, tuning=tuning, open=opened, notes=[], strums=[], templates=[], regions=[],
                  info={**part.info, 'source': part.name})
    index = {}
    plain = 0
    for i, ((s, e, ps, note), (st, fr)) in enumerate(zip(events, frets)):
        if note is None:
            _add_chord(out, index, s, e, double_stop_shape(ps, high_to_low, cap), 6)
            continue
        # carried: as the source decided, a hammer-on / pull-off never turns into a slide
        tech = (_techniques(i, frets, flags, sflags, falls, target_slides=carried) if flags
                else {'legato': False, 'slide': False, 'fall_off': False})
        copy = replace(note, midi=ps[0], string=6 - st, fret=fr, harmonic=False, **tech)
        harm = harmonic_place(copy, opened, GUITAR_HARMONIC_MAX_FRET) if note.harmonic else None
        out.notes.append(replace(copy, string=harm[0], fret=harm[1], harmonic=True) if harm else copy)
        plain += bool(note.harmonic and not harm)
    used = [n.fret for n in out.notes] + [f for t in out.templates for f in t.frets]
    out.info['highest_fret'] = max(used, default=0)
    if 'harmonics' in part.info:
        out.info.update(harmonics=sum(n.harmonic for n in out.notes), harmonics_plain=plain)
    if flags:
        counts = _technique_info(out.notes, flags)
        out.info.update(legato=counts['legato'], slides=counts['slides'], fall_offs=counts['fall_offs'])
    return out


def build_melody_expr(song, max_fret=17):
    """bass_melody with the legato techniques of build_lead_expr (analysis 8 item 5): the melody as low as it fits,
    the fret search rewarding a slurred or melisma pair kept on one string, hammer-on / pull-off and slides on those
    pairs, vibrato on fermatas and long phrase-end notes, fall-offs at section ends (`fall_off_flags`), the harmonic
    ornaments of harmonic_flags (info `harmonics`); rsxml fingers every fretted note from the hand position
    (Simandl 1-2-4 in the low positions, one finger per fret higher up: rsxml.SIMANDL_BELOW)."""
    tuning = bass_open(False)
    low, high = tuning[-1], tuning[0] + max_fret
    stops = _melody_stops(song, False)
    shift = melody_shift(stops, low, high)
    folded = _fold_stops(stops, shift, -1, low, high)
    ev = [(s, e, ps[-1]) for s, e, ps in stops]
    flags = legato_flags(song, ev)
    sflags = slide_flags(song, ev)
    vibrato = vibrato_flags(song, ev)
    falls = fall_off_flags(song, ev)
    frets = _bass_frets(song, [e[2] for e in ev], tuning, max_fret, legato=flags, slides=sflags, fall_offs=falls)
    part = Part('bass_melody_expr', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    notes = _realise(ev, frets, 4, flags, sflags, falls, vibrato=vibrato)
    part.notes, harmonics = _harmonic_ornaments(song, notes, part.open, max_fret)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': shift, 'folded': folded, 'events': len(ev),
                 'drop_d': False, 'highest_fret': max((n.fret for n in part.notes), default=0),
                 **_technique_info(part.notes, flags, [n.vibrato for n in part.notes]), 'harmonics': harmonics}
    return part


WALK_LOW = 28                                             # the walking line lives between E1 and D#2 (the low E string, 12 frets)


def _walk_pitch(pc, low=WALK_LOW):
    return low + (pc - low) % 12


def _walk_other(sp, root):
    """The second note of the walking line of a chord: the chord root for a slash chord, else the fifth."""
    if sp.bass != sp.root:
        other = root + (sp.root - sp.bass) % 12
    else:
        fifth = next((k for k in (7, 6, 8) if (sp.root + k) % 12 in sp.tones), 7)
        other = root + fifth
    return other - 12 if other > root + 7 and other - 12 >= WALK_LOW else other       # never below the low E string


def _walk_region(times, e, root, other, nxt):
    """([pitches], [(start, end)], approach count) of the beats `times` of one chord region ending at `e`."""
    pitches = [root if j % 2 == 0 else other for j in range(len(times))]
    approach = len(times) > 1 and nxt is not None          # the last beat (never the first) leads to the next root
    if approach:
        pitches[-1] = nxt - 1 if nxt > root else nxt + 1
    spans = list(zip(times, list(times[1:]) + [e]))
    return pitches, spans, int(approach)


def walk_regions(song):
    """[(start, end, [pitches], [(start, end)], approach)] per chord region of the walking line (build_walk's choice of
    pitches; `approach` is True when the region's last beat is the approach note to a different next bass note)."""
    tl = chord_timeline(song, False)
    beats = beat_times(song) if tl else []
    out = []
    for i, (s, e, sp, _) in enumerate(tl):
        pl = pulse_length(song.measure_at(s).ts)
        times = [s] + [b for b in beats if s + pl / 2 < b < e - pl / 4]
        root = _walk_pitch(sp.bass)
        other = _walk_other(sp, root)
        nxt = _walk_pitch(tl[i + 1][2].bass) if i + 1 < len(tl) and tl[i + 1][2].bass != sp.bass else None
        ps, sps, ap = _walk_region(times, e, root, other, nxt)
        out.append((s, e, ps, sps, bool(ap)))
    return out


def build_walk(song, max_fret=17):
    """A bass line made from the chord symbols, one note per beat: the root (the bass of a slash chord) on the first beat
    of a chord, then the fifth (the chord root for a slash chord) and the root alternately, and on the last beat before a
    different bass note the approach note, a half step below the next root when that lies higher, else above."""
    tuning = bass_open(False)
    pitches, spans = [], []
    approaches = 0
    for _s, _e, ps, sps, ap in walk_regions(song):
        pitches += ps
        spans += sps
        approaches += ap
    frets = _bass_frets(song, pitches, tuning, max_fret)
    part = Part('bass_walk', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e), p, (st, fr) in zip(spans, pitches, frets):
        part.notes.append(Note(s, e, p, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'approach_notes': approaches, 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)       # the notes of a key signature: its major scale (a minor song uses the same)
WALK_FILL_MAX_STEP = 3                     # the fill's X lies at most this many semitones from the approach note
WALK_FILL_LONG_BARS = 4                    # the last bar of a chord that lasted this many bars gets a triplet
WALK_FILL_GAP = 1                          # at least this many plain bars between two ornament bars (tuned, see the Log)


def _key_scale(song, t):
    """The pitch classes of the key signature at `t` (the measure's `key`, sharps > 0, flats < 0; none: C)."""
    tonic = (getattr(song.measure_at(t), 'key', None) or 0) * 7 % 12
    return {(tonic + d) % 12 for d in MAJOR_SCALE}


def _scale_step(scale, frm, side, limit):
    """The nearest scale note 1..`limit` semitones from `frm` in the direction `side` (+1 / -1), or None."""
    return next((frm + d * side for d in range(1, limit + 1) if (frm + d * side) % 12 in scale), None)


def _walk_fill(scale, prev, t, triplet):
    """The notes of the fill that replaces the approach note `t` after the note `prev`: [X, T], or [Y, X, T] for a
    `triplet` (a scale run towards T; a pair when Y would pass `prev`), or None. X is the scale note next to T on the
    side of `prev`, at most WALK_FILL_MAX_STEP semitones away and strictly between `prev` and T."""
    if abs(prev - t) <= 1:
        return None
    side = 1 if prev > t else -1
    x = _scale_step(scale, t, side, WALK_FILL_MAX_STEP)
    if x is None or (x - prev) * side >= 0:
        return None
    fill = [x]
    y = _scale_step(scale, x, side, 2) if triplet else None
    if y is not None and (y - prev) * side <= 0:
        fill = [y, x]
    return [m + 12 if m < WALK_LOW else m for m in fill] + [t]    # a fill note below the low E moves up an octave


def _bar_index(song, t):
    return next((i for i, m in enumerate(song.measures) if m.start <= t < m.end), len(song.measures) - 1)


def _walk_fill_candidates(song, regions, base):
    """{base index of an approach beat: (bar index, fill notes, triplet wanted)} of the approach beats that can take a
    fill: a simple meter (2, 3 or 4 pulses), the beat a whole pulse long, and a fill (_walk_fill) found."""
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    starts = [ev[0] for ev in base]
    section_ends = {bisect.bisect_left(starts, q) - 1 for q, _name in sections[1:]}
    out = {}
    k = 0
    for s, e, ps, sps, approach in regions:
        k += len(ps)
        a, b = sps[-1]
        meas = song.measure_at(a)
        pl = pulse_length(meas.ts)
        full = Fr(meas.ts[0] * 4, meas.ts[1])
        if not approach or pl != 1 or full not in (2, 3, 4) or b - a != pl:
            continue
        triplet = k - 1 in section_ends or e - s >= WALK_FILL_LONG_BARS * full
        fill = _walk_fill(_key_scale(song, a), ps[-2], ps[-1], triplet)
        if fill:
            out[k - 1] = (_bar_index(song, a), fill, triplet)
    return out


def _choose_walk_fills(cands):
    """{base index: fill} chosen from the candidates of _walk_fill_candidates: the triplet runs first, then the pairs,
    never two ornament bars closer than WALK_FILL_GAP plain bars."""
    chosen, bars = {}, set()
    for want_triplet in (True, False):
        for k in sorted(cands):
            bar, fill, triplet = cands[k]
            if k in chosen or (want_triplet and not (triplet and len(fill) == 3)):
                continue
            if not any(abs(bar - o) <= WALK_FILL_GAP for o in bars):
                chosen[k] = fill
                bars.add(bar)
    return chosen


def walk_fill_events(song):
    """[(start, end, pitch, kind)] of the walking line of build_walk with fills on its approach beats (kind 'beat': the
    note as build_walk has it, 'pair': an eighth of an eighth pair [X, T], 'triplet': a third of a triplet run [Y, X, T]).
    A triplet goes where a section ends (the places of fall_off_flags) and into the last bar of a chord that lasted
    WALK_FILL_LONG_BARS bars or more, a pair onto every other approach beat that can take one; never two ornament bars
    closer than WALK_FILL_GAP plain bars (the triplets are placed first). Compound meters keep build_walk's line."""
    regions = walk_regions(song)
    base = [(a, b, p) for _s, _e, ps, sps, _ap in regions for (a, b), p in zip(sps, ps)]
    cands = _walk_fill_candidates(song, regions, base)
    chosen = _choose_walk_fills(cands)
    out = []
    for k, (a, b, p) in enumerate(base):
        fill = chosen.get(k)
        if fill is None:
            out.append((a, b, p, 'beat'))
            continue
        step = (b - a) / len(fill)
        kind = 'triplet' if len(fill) == 3 else 'pair'
        out += [(a + j * step, a + (j + 1) * step, m, kind) for j, m in enumerate(fill)]
    return out


# --- the expressive walking bass (bass_walk_expr): the fills slurred, an approach slide now and then, the end falls off
WALK_SLIDE_MIN_GAP = 4               # bars between two approach slides (the plan: at most one per four bars)


def _walk_approach_ends(regions):
    """The end times of the regions whose last beat is an approach note (the event ending there is that note)."""
    return {e for _s, e, _ps, _sps, approach in regions if approach}


def walk_legato_flags(ev):
    """One flag per event of walk_fill_events: the second note of an eighth pair and the second and third of a triplet
    run are slurred from the note before them (the hammer-on / pull-off places)."""
    return [i > 0 and k != 'beat' and ev[i - 1][3] == k and ev[i - 1][1] == s for i, (s, _e, _m, k) in enumerate(ev)]


def walk_slide_candidates(song, ev, approach_ends):
    """The approach-slide candidates (index, 'approach') of walk_fill_events `ev`: the note after an approach note (one
    ending at `approach_ends`) lying one semitone above it (an ascending half step into the next root), the approach
    note at most one pulse long, the target on the bar's first beat, no gap between the two."""
    out = []
    for i in range(1, len(ev)):
        (s0, e0, m0, _k0), (s1, _e1, m1, _k1) = ev[i - 1], ev[i]
        if (e0 in approach_ends and e0 == s1 and m1 - m0 == 1 and e0 - s0 <= pulse_length(song.measure_at(s1).ts)
                and _on_downbeat(song, s1)):
            out.append((i, 'approach'))
    return out


def _walk_slide_pick(song, ev, cands, gap=WALK_SLIDE_MIN_GAP):
    """The chosen approach slides {index}: best bass_slide_score first (ties to the earlier one), at least `gap` bars
    between two (WALK_SLIDE_MIN_GAP; bass_bossa_expr passes BOSSA_SLIDE_MIN_GAP)."""
    plain = [(s, e, m) for s, e, m, _k in ev]
    ranked = sorted(cands, key=lambda c: (-bass_slide_score(song, plain, *c), c[0]))
    chosen, bars = set(), []
    for i, _kind in ranked:
        bar = _bar_index(song, ev[i][0])
        if all(abs(bar - b) >= gap for b in bars):
            chosen.add(i)
            bars.append(bar)
    return chosen


def build_walk_expr(song, max_fret=17):
    """bass_walk_expr: the walking line with its fills (walk_fill_events) and the techniques of a walking bass player:
    a hammer-on / pull-off on the second note of an eighth pair and the second and third of a triplet run where the
    fret search keeps them on one string 1-4 frets apart (walk_legato_flags, rewarded by the search); an approach slide
    from an approach note into the root a half step above it on the next downbeat (walk_slide_candidates, scored by
    bass_slide_score's 'approach', at most one per WALK_SLIDE_MIN_GAP bars, kept where the pair lies on one string one
    fret apart: the candidates are first fretted all flagged to see which can be played, the chosen ones fretted again);
    the fall-off of fall_off_flags on the last note before a section change and of the song. No vibrato, no ghost
    notes; fingered from the hand position (rsxml). `info`: build_walk's keys plus pairs, triplets (fills),
    slurred, legato, slides, fall_offs."""
    regions = walk_regions(song)
    ev = walk_fill_events(song)
    plain = [(s, e, m) for s, e, m, _k in ev]
    pitches = [m for _s, _e, m in plain]
    tuning = bass_open(False)
    flags = walk_legato_flags(ev)
    falls = fall_off_flags(song, plain)
    cands = [c for c in walk_slide_candidates(song, ev, _walk_approach_ends(regions)) if not falls[c[0] - 1]]
    targets = {i for i, _k in cands}
    tried = [i in targets for i in range(len(ev))]
    trial = _bass_frets(song, pitches, tuning, max_fret, legato=flags, slides=tried)
    playable = [c for c in cands if S2B.is_slide_target_pair(trial[c[0] - 1], trial[c[0]])]
    chosen = _walk_slide_pick(song, ev, playable)
    sflags = [i in chosen for i in range(len(ev))]
    frets = _bass_frets(song, pitches, tuning, max_fret, legato=flags, slides=sflags, fall_offs=falls)
    part = Part('bass_walk_expr', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    part.notes = _realise(plain, frets, 4, flags, sflags, falls, target_slides=True)
    kinds = [k for *_x, k in ev]
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'approach_notes': sum(ap for *_x, ap in regions),
                 'highest_fret': max((n.fret for n in part.notes), default=0),
                 'pairs': kinds.count('pair') // 2, 'triplets': kinds.count('triplet') // 3,
                 **_technique_info(part.notes, flags)}
    return part


def _bar_beats(ts):
    """The number of counted beats of a bar: the numerator, a third of it in a compound meter (6/8: 2, 9/8: 3)."""
    return ts[0] // 3 if pulse_length(ts) == Fr(3, 2) else ts[0]


def _bar_offset(song, t):
    """(offset of `t` in its bar, full bar length, counted beats of the bar); a pickup bar is counted from its end."""
    vm = song.measure_at(t)
    full = Fr(vm.ts[0] * 4, vm.ts[1])
    pickup = vm.vidx == 0 and vm.length < full and len(song.measures) > 1
    return (full - (vm.end - t) if pickup else t - vm.start), full, _bar_beats(vm.ts)


def _twobeat_fifth(sp, root):
    """The second note of the two-beat bass: the walking line's other note (_walk_other), below the root when that stays
    on the instrument (>= the low E), else above it."""
    up = (_walk_other(sp, root) - root) % 12
    return root + up - 12 if root + up - 12 >= WALK_LOW else root + up


def _twobeat_strokes(song, s, e, beats):
    """[(time, True for the root / False for the fifth)] of the chord region [s, e): the root on its first beat, then the
    stroke beats of the bar - beat 1 (the root) and, with an even number of counted beats, the middle beat (the fifth);
    with three beats only beat 1, the root and the fifth alternating bar by bar."""
    pl = pulse_length(song.measure_at(s).ts)
    out = [(s, True)]
    bar = 0
    for b in beats:
        if not s + pl / 2 < b < e - pl / 4:
            continue
        off, full, n = _bar_offset(song, b)
        if off == 0:
            bar += 1
            out.append((b, n != 3 or bar % 2 == 0))
        elif n % 2 == 0 and off == full / 2:
            out.append((b, False))
    return out


def build_bass_boomchick(song, max_fret=17):
    """The two-beat bass (the bass half of rhythm_boomchick), made from the chord symbols: the bass note of the chord
    (the bass of a slash chord, in the walking register E1..D#2) on beat 1 and the fifth (the chord root for a slash
    chord) on the middle beat of a bar with an even number of counted beats (4/4: beat 3; 2/2, 2/4, 6/8: beat 2); in
    3/4, 3/2 and 9/8 only beat 1, the root and the fifth alternating bar by bar; other meters: the root on beat 1. Every
    chord region starts with the root (also in mid-bar). The fifth lies below the root while that stays >= the low E,
    else above it. Each note lasts one pulse (never past the next stroke or the region's end): the next beat is silent."""
    tuning = bass_open(False)
    tl = chord_timeline(song, False)
    beats = beat_times(song) if tl else []
    pitches, spans = [], []
    below = 0
    for s, e, sp, _ in tl:
        root = _walk_pitch(sp.bass)
        fifth = _twobeat_fifth(sp, root)
        strokes = _twobeat_strokes(song, s, e, beats)
        for k, (t, is_root) in enumerate(strokes):
            end = min(t + pulse_length(song.measure_at(t).ts), e, strokes[k + 1][0] if k + 1 < len(strokes) else e)
            pitches.append(root if is_root else fifth)
            spans.append((t, end))
            below += not is_root and fifth < root
    frets = _bass_frets(song, pitches, tuning, max_fret)
    part = Part('bass_boomchick', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e), p, (st, fr) in zip(spans, pitches, frets):
        part.notes.append(Note(s, e, p, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'fifths_below': below, 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


def _eighth_region(song, grid, bar_starts, s, e, root, octaves):
    """[(start, end, pitch)] of the eighth notes of the chord region [s, e) with the bass note `root` (see eighth_line)."""
    pl = pulse_length(song.measure_at(s).ts)
    step = pl / (3 if pl != 1 else 2)                  # finger_grid's spacing
    times = [s] + [t for t in grid if s + step / 2 < t < e - step / 4]
    out = []
    k = 0
    for j, t in enumerate(times):
        k = 0 if j == 0 or t in bar_starts else k + 1
        pitch = root + 12 if octaves and k % 2 else root
        out.append((t, times[j + 1] if j + 1 < len(times) else e, pitch))
    return out


def eighth_line(song, octaves=False):
    """([(start, end, sounding midi)], regions) of the eighth-note bass of bass_eighths / bass_octaves: per chord region of
    chord_timeline(song, False) one note on every point of finger_grid (half a pulse in a simple meter, every eighth of
    a compound one) inside the region, plus one at the region's start (a region shorter than an eighth gets just that);
    each note lasts until the next one, cut at the region's end. The pitch is the root (the bass of a slash chord) in
    the walking register (_walk_pitch: E1..D#2); with `octaves` the root and its octave alternate (R 8 R 8 ...),
    restarting with R at the region's start and at every bar line."""
    tl = chord_timeline(song, False)
    grid = [t for t, *_ in finger_grid(song)] if tl else []
    bar_starts = {vm.start for vm in song.measures}
    line = []
    for s, e, sp, _ in tl:
        line += _eighth_region(song, grid, bar_starts, s, e, _walk_pitch(sp.bass), octaves)
    return line, len(tl)


def _eighths_part(song, key, octaves, max_fret):
    tuning = bass_open(False)
    line, regions = eighth_line(song, octaves)
    pitches = [m for _, _, m in line]
    pairs = [i > 0 and abs(p - pitches[i - 1]) == 12 for i, p in enumerate(pitches)] if octaves else None
    frets = _bass_frets(song, pitches, tuning, max_fret, octaves=pairs)
    part = Part(key, 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e, p), (st, fr) in zip(line, frets):
        part.notes.append(Note(s, e, p, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'regions': regions, 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


def build_bass_eighths(song, max_fret=17):
    """The rock bass basis, made from the chord symbols: the root (the bass of a slash chord, in the walking register
    E1..D#2) in steady eighth notes (eighth_line), so the line sits on the E and A strings."""
    return _eighths_part(song, 'bass_eighths', False, max_fret)


def build_bass_octaves(song, max_fret=17):
    """The octave bass (disco / pop): bass_eighths' grid and root, the root and its octave alternating (R 8 R 8 ...,
    restarting with R at every chord region and bar line; eighth_line). The fret search fingers an octave pair root on
    the E / A string, the octave two strings higher two frets up. info: as bass_eighths plus `octaves`."""
    part = _eighths_part(song, 'bass_octaves', True, max_fret)
    part.info['octaves'] = sum(1 for a, b in zip(part.notes, part.notes[1:]) if b.midi == a.midi + 12)
    return part


SLAP_MAX_ROOT_FRET = 7                    # bass_slap: a root above this fret of the A string moves an octave down
SLAP_MAX_FRET = 12                        # bass_slap: the highest fret of the thumb-and-pop position


def slap_position(root, open_strings=None):
    """((root string, root fret), (octave string, octave fret)) of bass_slap's thumb-and-pop shape for a root pitch, the
    root octave-shifted as needed, or None. Strings are Rocksmith's (0 = low E). The root lies on the E string below
    the A string's pitch, else on the A string; a root above SLAP_MAX_ROOT_FRET there moves an octave down when the
    lower root stays on the low E. The octave is two strings higher and two frets up (on D / G); nothing above
    SLAP_MAX_FRET."""
    low = open_strings or [28, 33, 38, 43]
    if root < low[0]:
        return None
    if root - low[1] > SLAP_MAX_ROOT_FRET:
        if root - 12 < low[0]:
            return None
        root -= 12
    s = 0 if root < low[1] else 1
    fret = root - low[s]
    if fret + 2 > SLAP_MAX_FRET or fret < 0:
        return None
    return root, ((s, fret), (s + 2, fret + 2))


def build_bass_slap(song, max_fret=17):
    """The octave bass played slap and pop: bass_octaves' notes (eighth_line's R 8 R 8 grid, kept also in 4/4: no
    sixteenths), the root slapped with the thumb (Note.slap) on the E / A string, the octave popped with a finger
    (Note.pop) two strings higher and two frets up on D / G (slap_position), at most fret 12. A root that cannot be
    played that way (above fret 7 on the A string with no lower octave on the bass) keeps bass_octaves' fingering and
    no flag, together with its octaves (info['plain'] counts those notes). info: as bass_octaves plus `slaps`, `pops`
    and `plain`."""
    part = _eighths_part(song, 'bass_slap', True, max_fret)
    root = None                                            # the written root of the current pair (eighth_line's pitch)
    plain = octaves = 0
    for n in part.notes:
        is_octave = root is not None and n.midi == root + 12
        if not is_octave:
            root = n.midi
        octaves += is_octave
        pos = slap_position(root, part.open)
        if pos is None:
            plain += 1
            continue
        low_root, ((rs, rf), (os_, of)) = pos
        if is_octave:
            n.midi, n.string, n.fret, n.pop = low_root + 12, os_, of, True
        else:
            n.midi, n.string, n.fret, n.slap = low_root, rs, rf, True
    part.info['octaves'] = octaves
    part.info.update(slaps=sum(n.slap for n in part.notes), pops=sum(n.pop for n in part.notes), plain=plain,
                     highest_fret=max((n.fret for n in part.notes), default=0))
    return part


# --- the melody in octaves
MELODY_OCTAVE_LOW = 28                    # the melody notes slap_position places unmoved: E1 (open E) ...
MELODY_OCTAVE_HIGH = 40                   # ... to E2 (A string, fret 7 = SLAP_MAX_ROOT_FRET)


@dataclass
class OctaveEvent:
    """One melody note of the octave melody: `kind` 'stop' (the double stop of the note and its upper octave in
    slap_position's shape), 'single' (a slurred short note of a melisma: the low note of the shape alone) or 'plain'
    (a note slap_position cannot place: a single note where the bass fret search puts it). `pos` = ((string, fret)
    of the low note, (string, fret) of the octave), Rocksmith strings; for 'plain' ((string, fret), None)."""
    start: Fr
    end: Fr
    midi: int                                              # the low (melody) pitch played
    melody: int                                            # the melody pitch after shift and fold (for the flags)
    kind: str
    pos: tuple


def melody_octave_events(song, max_fret=17):
    """The common base of the melody octave variants: (events [OctaveEvent], octave shift, folded count). The melody of
    bass_melody (_melody_stops) moved by the octave shift that puts the most notes between MELODY_OCTAVE_LOW and
    MELODY_OCTAVE_HIGH (the higher one on a tie), notes outside the instrument folded (_fold_stops), each placed in slap_position's
    shape (the low note on the E / A string, the octave two strings higher and two frets up, at most fret 12; a note
    above the A string's 7th fret an octave down). The notes of a slurred group (`legato_flags`: a slur or a melisma,
    no rest between) shorter than a pulse stay single."""
    tuning = bass_open(False)
    low, high = tuning[-1], tuning[0] + max_fret
    stops = _melody_stops(song, False)
    # a tie goes to the higher shift: a note above E2 still fits the shape an octave down, one below E1 must be folded
    shift = max(range(0, -61, -12), key=lambda s: (-sum(not MELODY_OCTAVE_LOW <= st[2][-1] + s <= MELODY_OCTAVE_HIGH
                                                        for st in stops), s))
    folded = _fold_stops(stops, shift, -1, low, high)
    ev = [(s, e, ps[-1]) for s, e, ps in stops]
    slurred = legato_flags(song, ev)
    frets = _bass_frets(song, [p for _s, _e, p in ev], tuning, max_fret)
    opens = [tuning[3], tuning[2], tuning[1], tuning[0]]
    out = []
    for i, ((s, e, p), (st, fr)) in enumerate(zip(ev, frets)):
        placed = slap_position(p, opens)
        if placed is None:
            out.append(OctaveEvent(s, e, p, p, 'plain', ((4 - st, fr), None)))
            continue
        root, pos = placed
        in_slur = slurred[i] or (i + 1 < len(ev) and slurred[i + 1])
        short = e - s < pulse_length(song.measure_at(s).ts)
        out.append(OctaveEvent(s, e, root, p, 'single' if in_slur and short else 'stop', pos))
    return out, shift, folded


def _octave_shape(pos):
    """slap_position's ((string, fret), (string, fret)) as a double_stop_shape for _add_chord (string 1 = highest)."""
    return tuple((4 - s, f) for s, f in pos)


def _octave_part(key, events, shift, folded):
    """The Part of the melody octave events: a double stop per 'stop', a note per 'single' / 'plain'."""
    part = Part(key, 4)
    part.open = list(bass_open(False))[::-1]
    index = {}
    for x in events:
        if x.kind == 'stop':
            _add_chord(part, index, x.start, x.end, _octave_shape(x.pos))
        else:
            part.notes.append(Note(x.start, x.end, x.midi, *x.pos[0]))
    frets_used = [n.fret for n in part.notes] + [f for t in part.templates for f in t.frets]
    part.info = {'notes': len(part.notes), 'chords': len(part.strums), 'octave_shift': shift, 'folded': folded,
                 'events': len(events), 'drop_d': False, 'highest_fret': max(frets_used, default=0),
                 'singles': sum(x.kind == 'single' for x in events), 'plain': sum(x.kind == 'plain' for x in events)}
    return part


def build_bass_melody_octaves(song, max_fret=17):
    """bass_melody_octaves: every melody note a double stop with its upper octave, struck together in the note's own
    rhythm (melody_octave_events: slap_position's shape on the E / A and D / G strings, within fret 12); the slurred
    short notes of a melisma stay single, a note the shape cannot place a plain single note. info: build_bass's keys
    (chords = the double stops) plus `singles` and `plain`."""
    events, shift, folded = melody_octave_events(song, max_fret)
    return _octave_part('bass_melody_octaves', events, shift, folded)


def _octave_slide_ok(events, i):
    """Whether the double stop before event i can slide as a whole into event i: both double stops, no rest between,
    the low notes on one string, the source fretted (no open string) and the target higher up."""
    a, b = events[i - 1], events[i]
    return (a.kind == b.kind == 'stop' and a.end == b.start and a.pos[0][0] == b.pos[0][0]
            and a.pos[0][1] >= 1 and b.pos[0][1] > a.pos[0][1])


def octave_answer_time(song, x):
    """The offbeat on which the upper octave answers a held line-end note `x` (an OctaveEvent): the second eighth of
    the beat after the note's own beat (metric_position), when an eighth of the note is still left after it, else
    None."""
    beat, _off = metric_position(song, x.start)
    t = beat + pulse_length(song.measure_at(x.start).ts) + Fr(1, 2)
    return t if t + Fr(1, 2) <= x.end else None


def _octave_answers(song, events):
    """{event index: answer time} of the held line ends: the last event of every printed line, a double stop of at least
    two pulses with an octave_answer_time."""
    out = {}
    for a, b in getattr(song, 'lines', ()):
        k = max((i for i, x in enumerate(events) if a <= x.start < b), default=None)
        if k is None or events[k].kind != 'stop':
            continue
        x = events[k]
        t = octave_answer_time(song, x) if x.end - x.start >= 2 * pulse_length(song.measure_at(x.start).ts) else None
        if t is not None:
            out[k] = t
    return out


def build_bass_melody_octaves_expr(song, max_fret=17):
    """bass_melody_octaves with sparing ornaments: a slide of the whole octave shape into the next double stop
    (Strum.slide_to; the melody's slide places, slide_flags: at most one per printed line, only where _octave_slide_ok),
    hammer-on / pull-off between the single notes of a melisma (legato_flags, a pair on one string 1-4 frets apart:
    S2B.is_hopo_pair), and on a held last note of a printed line (_octave_answers) the low note alone, the upper octave
    answering as a single pluck on a later offbeat (octave_answer_time). No runs, no fills. info: bass_melody_octaves'
    keys plus `slides`, `legato` and `answers`."""
    events, shift, folded = melody_octave_events(song, max_fret)
    answers = _octave_answers(song, events)
    ev = [(x.start, x.end, x.melody) for x in events]
    slurred = legato_flags(song, ev)

    def candidates(song_, ev_):
        return [(i, kind) for i, kind in slide_candidates(song_, ev_, slurred)
                if i not in answers and _octave_slide_ok(events, i)]
    slides = slide_flags(song, ev, candidates=candidates)
    part = Part('bass_melody_octaves_expr', 4)
    part.open = list(bass_open(False))[::-1]
    index = {}
    for i, x in enumerate(events):
        if x.kind == 'stop' and i not in answers:
            _add_chord(part, index, x.start, x.end, _octave_shape(x.pos))
            if i + 1 < len(events) and slides[i + 1]:
                part.strums[-1].slide_to = events[i + 1].pos[0][1] - x.pos[0][1]
            continue
        (st, fr) = x.pos[0]
        prev = events[i - 1] if i else None
        legato = bool(x.kind == 'single' and prev and prev.kind == 'single' and slurred[i]
                      and S2B.is_hopo_pair((4 - prev.pos[0][0], prev.pos[0][1]), (4 - st, fr)))
        part.notes.append(Note(x.start, x.end, x.midi, st, fr, legato=legato))
        if i in answers:
            (ost, ofr) = x.pos[1]
            part.notes.append(Note(answers[i], x.end, x.midi + 12, ost, ofr))
    frets_used = [n.fret for n in part.notes] + [f for t in part.templates for f in t.frets]
    part.info = {'notes': len(part.notes), 'chords': len(part.strums), 'octave_shift': shift, 'folded': folded,
                 'events': len(events), 'drop_d': False, 'highest_fret': max(frets_used, default=0),
                 'singles': sum(x.kind == 'single' for x in events), 'plain': sum(x.kind == 'plain' for x in events),
                 'slides': sum(st.slide_to is not None for st in part.strums),
                 'legato': sum(n.legato for n in part.notes), 'answers': len(answers)}
    return part


# --- the slapped melody
SLAP_GRACE = Fr(1, 4)                     # bass_melody_slap_expr: the slide-in grace at a section start, in pulses


def slap_split(song, x):
    """The time the popped octave of a slapped melody note `x` (an OctaveEvent) starts, or None when the note stays
    whole: a note of two pulses or more pops on its last pulse, one of at least a pulse that starts a bar on its
    second half pulse ("its last part"); every other note, and a 'plain' one, stays whole."""
    if x.kind == 'plain':
        return None
    meas = song.measure_at(x.start)
    pulse = pulse_length(meas.ts)
    length = x.end - x.start
    if length >= 2 * pulse:
        return x.end - pulse
    if length >= pulse and x.start == meas.start:
        return x.end - pulse / 2
    return None


def _slap_melody_notes(x, split, slap=True, **flags):
    """[Note] of one slapped melody event: the thumbed low note (a 'plain' event unflagged where the fret search put
    it), and from `split` on the popped upper octave."""
    (st, fr), up = x.pos
    plain = x.kind == 'plain'
    low = Note(x.start, x.end if split is None else split, x.midi, st, fr, slap=slap and not plain, **flags)
    if split is None:
        return [low]
    return [low, Note(split, x.end, x.midi + 12, up[0], up[1], pop=True)]


def _slap_melody_info(part, events, shift, folded, splits):
    notes = part.notes
    return {'notes': len(notes), 'chords': 0, 'octave_shift': shift, 'folded': folded, 'events': len(events),
            'drop_d': False, 'highest_fret': max((n.fret for n in notes), default=0),
            'slaps': sum(n.slap for n in notes), 'pops': sum(n.pop for n in notes),
            'plain': sum(x.kind == 'plain' for x in events), 'splits': splits}


def build_bass_melody_slap(song, max_fret=17):
    """bass_melody_slap: the thumb slaps the melody (Note.slap) in slap_position's shape (melody_octave_events: the
    low note on the E / A string within fret 12, the octave two strings higher and two frets up); only a stressed or
    long note (slap_split: two pulses or more, or a pulse or more on a bar's first beat) is split into the slapped
    melody note and the popped upper octave (Note.pop) in its last part, its total length unchanged. Every other note
    stays whole, a note the shape cannot place a plain single note. info: build_bass's keys plus `slaps`, `pops`,
    `plain` and `splits`."""
    events, shift, folded = melody_octave_events(song, max_fret)
    part = Part('bass_melody_slap', 4)
    part.open = list(bass_open(False))[::-1]
    splits = 0
    for x in events:
        split = slap_split(song, x)
        splits += split is not None
        part.notes += _slap_melody_notes(x, split)
    part.info = _slap_melody_info(part, events, shift, folded, splits)
    return part


def _slap_section_starts(song, events):
    """The indices of the events that start a section (sections.score_sections; the first event always)."""
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    starts = [x.start for x in events]
    out = {0} if events else set()
    for q, _name in sections:
        k = bisect.bisect_left(starts, q)
        if k < len(events):
            out.add(k)
    return out


def _slap_pickups(song, events):
    """{event index: dead-note time} of the line pick-ups: the first event of every printed line after the first one
    with a melody rest of at least half a pulse before it gets one thumbed dead note half a pulse before it."""
    out = {}
    for a, b in getattr(song, 'lines', ()):
        k = next((i for i, x in enumerate(events) if a <= x.start < b), None)
        if not k or events[k].kind == 'plain':
            continue
        t = events[k].start - pulse_length(song.measure_at(events[k].start).ts) / 2
        if events[k - 1].end <= t:
            out[k] = t
    return out


def _slap_fall(x, falls_off):
    """(event, fall-off) of a section's last note: a fall-off needs fret S2B.FALL_OFF_MIN_FRET or higher, so a low A
    string note moves to the E string (still under the thumb); a low E string note stays without one."""
    (st, fr), up = x.pos
    if not falls_off or x.kind == 'plain':
        return x, False
    if fr < S2B.FALL_OFF_MIN_FRET and st == 1:
        st, fr = 0, fr + 5
    return replace(x, pos=((st, fr), up)), fr >= S2B.FALL_OFF_MIN_FRET


# bass_melody_slap_expr's funk: percussive figures in the gaps and long notes
MELODY_FUNK_PER_BAR = 2            # at most this many funk figures (chk-pop, ghost pick-up, rest answer) start in a bar


def melody_funk_unit(song, t):
    """The grid of the funk figures at `t`: a sixteenth where it is playable (sixteenths_fit), else an eighth where that
    is (at least FUNK_MIN_SIXTEENTH s), else None (the figure is left out)."""
    if sixteenths_fit(song, t):
        return Fr(1, 4)
    return Fr(1, 2) if 2 * sixteenth_seconds(song, t) >= FUNK_MIN_SIXTEENTH - 1e-9 else None


def _melody_chk_pop(song, x, split):
    """The "chk-pop" of a split melody event `x` (an OctaveEvent): instead of the popped octave held from `split` to
    the end, a thumbed dead note on the split and a short popped octave one unit (melody_funk_unit) later, so the pop
    lands syncopated (a sixteenth after the beat; an eighth, the offbeat, at a fast tempo). None without room for both
    (the note's popped part shorter than two units)."""
    u = melody_funk_unit(song, split)
    if u is None or x.end - split < 2 * u:
        return None
    (st, fr), (ost, ofr) = x.pos
    return [Note(split, split + u, x.midi, st, fr, slap=True, mute=True),
            Note(split + u, split + 2 * u, x.midi + 12, ost, ofr, pop=True)]


def _melody_ghost_pickup(song, x, free):
    """A thumbed dead note one unit before a stressed melody event `x` (on its pulse beat), on x's string and fret, when
    nothing sounds from `free` until then; else None."""
    u = melody_funk_unit(song, x.start)
    if u is None or x.kind == 'plain' or metric_position(song, x.start)[1] != 0 or x.start - u < free:
        return None
    return Note(x.start - u, x.start, x.midi, *x.pos[0], slap=True, mute=True)


def _melody_rest_answer(song, prev, end):
    """A short popped octave of the melody event `prev` one unit after it ends, in the melody rest up to `end`, when it
    fits there; else None."""
    u = melody_funk_unit(song, prev.end)
    if u is None or prev.kind == 'plain' or prev.end + 2 * u > end:
        return None
    ost, ofr = prev.pos[1]
    return Note(prev.end + u, prev.end + 2 * u, prev.midi + 12, ost, ofr, pop=True)


class _FunkBudget:
    """MELODY_FUNK_PER_BAR figures per bar (the bar a figure's first note starts in), granted in time order."""

    def __init__(self, song):
        self.song, self.used, self.figures = song, {}, {'chk_pops': 0, 'ghosts': 0, 'answers': 0}

    def take(self, kind, t):
        bar = self.song.measure_at(t).start
        if self.used.get(bar, 0) >= MELODY_FUNK_PER_BAR:
            return False
        self.used[bar] = self.used.get(bar, 0) + 1
        self.figures[kind] += 1
        return True


def _melody_gap_notes(song, events, i, x, pickups, free, prev_fall, budget):
    """The notes before event i of build_bass_melody_slap_expr: the popped answer in the rest, the ghost pick-up and the
    line pick-up (each in the order played, the budgeted ones only when the bar still has room)."""
    out = []
    rest_end = pickups.get(i, x.start)
    ghost = _melody_ghost_pickup(song, x, free) if i and i not in pickups else None
    if ghost is not None:
        rest_end = ghost.start
    answer = None if prev_fall else _melody_rest_answer(song, events[i - 1], rest_end)
    if answer is not None and budget.take('answers', answer.start):
        out.append(answer)
    if ghost is not None and budget.take('ghosts', ghost.start):
        out.append(ghost)
    if i in pickups:
        out.append(Note(pickups[i], x.start, x.midi, *x.pos[0], slap=True, mute=True))
    return out


def _melody_slap_legato(slurred, prev_split, x, prev):
    """True when event x (after `prev`) is the second note of a hammer-on / pull-off pair of the slap-expr bass."""
    if not (slurred and not prev_split and x.kind != 'plain' and prev.kind != 'plain'):
        return False
    return bool(S2B.is_hopo_pair((4 - prev.pos[0][0], prev.pos[0][1]), (4 - x.pos[0][0], x.pos[0][1])))


def _melody_slap_figure(song, x, split, fall, legato, in_section, budget):
    """The notes of event x of build_bass_melody_slap_expr: the section-start grace slide (when it applies), the
    melody note (split in two at `split`) and the budgeted chk-pop in place of its second part."""
    (st, fr) = x.pos[0]
    pulse = pulse_length(song.measure_at(x.start).ts)
    step = 2 if fr >= 3 else 1
    grace = x.start + SLAP_GRACE * pulse
    lead = []
    if (in_section and not legato and x.kind != 'plain' and fr - step >= 1 and x.end - x.start >= pulse
            and (split is None or grace < split)):
        lead.append(Note(x.start, grace, x.midi - step, st, fr - step, slap=True))
        x = replace(x, start=grace)
        notes = _slap_melody_notes(x, split, slap=False, slide=True, fall_off=fall)
    else:
        notes = _slap_melody_notes(x, split, slap=not legato, legato=legato, fall_off=fall)
    chk = _melody_chk_pop(song, x, split) if split is not None else None
    if chk is not None and budget.take('chk_pops', split):
        notes[1:] = chk
    return lead + notes


def build_bass_melody_slap_expr(song, max_fret=17):
    """bass_melody_slap with ornaments and funk in its gaps and long notes (no sixteenth groove under the song: that is
    bass_slap_expr; the melody's notes and onsets are kept):
    - funk figures, at most MELODY_FUNK_PER_BAR per bar (_FunkBudget, time order), on a sixteenth grid or an eighth one
      at a fast tempo (melody_funk_unit; left out where even an eighth is too fast): the "chk-pop" on a split long note
      (_melody_chk_pop), a thumbed ghost pick-up into a stressed note where the melody leaves room
      (_melody_ghost_pickup), a short popped answer in a melody rest (_melody_rest_answer, not after a fall-off);
    - hammer-on / pull-off on a slurred pair (legato_flags) on one string 1-4 frets apart (S2B.is_hopo_pair), the second
      note not slapped, the first one not split (nothing sounds between the two);
    - a line pick-up (_slap_pickups): where the melody rests at least half a pulse before a printed line, one thumbed
      dead note half a pulse before its first note;
    - the slide into a section's first note (_slap_section_starts): a slapped grace two semitones below (one below
      the 2nd fret; none on a lower fret) on its string for the first SLAP_GRACE pulse of the note, sliding into it
      (Note.slide, not slapped), when the note lasts at least a pulse; the onset stays the melody's;
    - the fall-off on a section's last note (fall_off_flags; _slap_fall): that note stays whole, slapped and falling off.
    info: bass_melody_slap's keys plus `hammer_ons`, `dead_notes`, `slides`, `fall_offs`, `chk_pops`, `ghosts` and
    `answers`."""
    events, shift, folded = melody_octave_events(song, max_fret)
    ev = [(x.start, x.end, x.melody) for x in events]
    slurred = legato_flags(song, ev)
    falls = fall_off_flags(song, ev)
    pickups = _slap_pickups(song, events)
    sections = _slap_section_starts(song, events)
    part = Part('bass_melody_slap_expr', 4)
    part.open = list(bass_open(False))[::-1]
    budget = _FunkBudget(song)
    splits, prev_split, free, prev_fall = 0, True, None, True
    for i, x in enumerate(events):
        x, fall = _slap_fall(x, falls[i])
        split = None if fall else slap_split(song, x)
        part.notes += _melody_gap_notes(song, events, i, x, pickups, free, prev_fall, budget)
        legato = _melody_slap_legato(slurred[i], prev_split, x, events[i - 1] if i else None)
        notes = _melody_slap_figure(song, x, split, fall, legato, i in sections, budget)
        part.notes += notes
        free, prev_fall = notes[-1].end, fall
        splits += split is not None
        prev_split = split is not None
    part.info = {**_slap_melody_info(part, events, shift, folded, splits),
                 'hammer_ons': sum(n.legato for n in part.notes), 'dead_notes': sum(n.mute for n in part.notes),
                 'slides': sum(n.slide for n in part.notes), 'fall_offs': sum(n.fall_off for n in part.notes),
                 **budget.figures}
    return part


def bossa_figure(ts):
    """[(offset in the bar, True for the root / False for the fifth)] of the bossa nova bass figure of a bar of meter
    `ts`. 4/4 and 2/2 (the half note as the beat): dotted quarter + eighth twice, R . . 5 5 . . R in eighths (R on 1,
    the fifth on the 'and' of 2 and again on 3, R on the 'and' of 4, leading into the next bar); 3/4: R on 1 (a dotted
    quarter), the fifth on the 'and' of 2; compound meters (6/8, 9/8, 12/8): R and the fifth alternating on the pulses;
    other meters: R on 1."""
    full = Fr(ts[0] * 4, ts[1])
    if tuple(ts) in ((4, 4), (2, 2)):
        h = full / 2
        return [(Fr(0), True), (h * 3 / 4, False), (h, False), (h * 7 / 4, True)]
    if tuple(ts) == (3, 4):
        return [(Fr(0), True), (Fr(3, 2), False)]
    pl = pulse_length(ts)
    if pl == Fr(3, 2):
        return [(k * pl, k % 2 == 0) for k in range(int(full / pl))]
    return [(Fr(0), True)]


def bossa_line(song):
    """([(start, end, sounding midi, the region's root midi)], figures, restarts) of bass_bossa: per chord region of
    chord_timeline(song, False) and per bar inside it the bar's bossa_figure, laid out from the region's start (a
    chord change inside the bar restarts the figure there, R first) or from the bar line, cut where the region or the
    bar ends; each note lasts until the next one. The root is the bass of the chord in the walking register
    (_walk_pitch: E1..D#2), the fifth _twobeat_fifth's (below the root while that stays >= the low E). `figures`
    counts the laid-out figures, `restarts` those that started inside a bar (a mid-bar chord change)."""
    bar_starts = sorted(vm.start for vm in song.measures)
    line, figures, restarts = [], 0, 0
    for s, e, sp, _ in chord_timeline(song, False):
        root = _walk_pitch(sp.bass)
        fifth = _twobeat_fifth(sp, root)
        starts = [s] + [b for b in bar_starts if s < b < e]
        for k, t in enumerate(starts):
            u = starts[k + 1] if k + 1 < len(starts) else e
            figures += 1
            restarts += t not in bar_starts
            line.extend(_bossa_notes(song, t, u, root, fifth))
    return line, figures, restarts


def _bossa_notes(song, t, u, root, fifth):
    """The bossa notes (start, end, sounding midi, root) of the figure laid out from `t`, cut at `u`."""
    hits = [(t + off, is_root) for off, is_root in bossa_figure(song.measure_at(t).ts) if t + off < u]
    ends = [h[0] for h in hits[1:]] + [u]
    return [(a, end, root if is_root else fifth, root) for (a, is_root), end in zip(hits, ends)]


def build_bass_bossa(song, max_fret=17):
    """The bossa nova bass, made from the chord symbols (bossa_line): per 4/4 bar R . . 5 5 . . R in eighths (root as
    a dotted quarter, the fifth as an eighth and again as a dotted quarter, the root on the last eighth leading into
    the next bar; both fifths struck, not tied), 2/2 the same with the half note as the beat, 3/4 R + fifth, compound
    meters R and fifth on the pulses, other meters R per bar; a chord change inside the bar restarts the figure (R
    first). info: the usual keys plus `figures`, `restarts` (figures started by a mid-bar change) and `fifths_below`."""
    tuning = bass_open(False)
    line, figures, restarts = bossa_line(song)
    frets = _bass_frets(song, [m for _s, _e, m, _r in line], tuning, max_fret)
    part = Part('bass_bossa', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e, m, _r), (st, fr) in zip(line, frets):
        part.notes.append(Note(s, e, m, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'figures': figures, 'restarts': restarts,
                 'fifths_below': sum(1 for _s, _e, m, root in line if m < root),
                 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


BOSSA_SLIDE_MIN_GAP = WALK_SLIDE_MIN_GAP     # bars between two approach slides of bass_bossa_expr (tuned, see the Log)


def bossa_approaches(song, line):
    """{index of a bossa_line note: approach pitch}: where a bar line starts a new chord region whose bass note differs
    from the region before, the figure's last note before it (4/4, 2/2: the root on the last eighth; 3/4: the fifth on
    the 'and' of 2; compound meters: the last pulse's note) becomes the chromatic approach note, a half step below the
    next root when that lies higher, else a half step above (_walk_region's rule, in the walking register). A figure's
    first note is never replaced (a bar of one note, a figure cut short by the change)."""
    tl = chord_timeline(song, False)
    bar_starts = {vm.start for vm in song.measures}
    firsts = bar_starts | {s for s, _e, _sp, _ in tl}
    starts = [ev[0] for ev in line]
    out = {}
    for i in range(1, len(tl)):
        s, sp, prev = tl[i][0], tl[i][2], tl[i - 1][2]
        j = bisect.bisect_left(starts, s) - 1
        if s not in bar_starts or sp.bass == prev.bass or j < 0 or line[j][1] != s or line[j][0] in firsts:
            continue
        out[j] = chromatic_approach(line[j][3], _walk_pitch(sp.bass))
    return out


def chromatic_approach(cur, nxt):
    """The chromatic approach note from the root `cur` into the next root `nxt` (both in the walking register): a half
    step below `nxt` when it lies higher, else a half step above (bass_bossa_expr, bass_octaves_expr, bass_slap_expr)."""
    return nxt - 1 if nxt > cur else nxt + 1


def build_bass_bossa_expr(song, max_fret=17):
    """bass_bossa_expr: bass_bossa's line (bossa_line) with the chromatic approach notes of bossa_approaches. Now and
    then an ascending approach slides into the new root (one fret on one string): the candidates are fretted all
    flagged to see which pairs the search keeps on one string, then picked by _walk_slide_pick (bass_slide_score's
    'approach', at least BOSSA_SLIDE_MIN_GAP bars apart) and fretted again. Nothing else: no vibrato, no fall-off, no
    fills. `info`: bass_bossa's keys plus `approaches` and `slides`."""
    tuning = bass_open(False)
    line, figures, restarts = bossa_line(song)
    approach = bossa_approaches(song, line)
    plain = [(s, e, approach.get(k, m)) for k, (s, e, m, _r) in enumerate(line)]
    pitches = [m for _s, _e, m in plain]
    cands = [(j + 1, 'approach') for j in sorted(approach) if j + 1 < len(plain) and pitches[j + 1] - pitches[j] == 1]
    none = [False] * len(plain)
    targets = {i for i, _k in cands}
    trial = _bass_frets(song, pitches, tuning, max_fret, slides=[i in targets for i in range(len(plain))])
    playable = [c for c in cands if S2B.is_slide_target_pair(trial[c[0] - 1], trial[c[0]])]
    chosen = _walk_slide_pick(song, [(s, e, m, 'beat') for s, e, m in plain], playable, BOSSA_SLIDE_MIN_GAP)
    sflags = [i in chosen for i in range(len(plain))]
    frets = _bass_frets(song, pitches, tuning, max_fret, slides=sflags)
    part = Part('bass_bossa_expr', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    part.notes = _realise(plain, frets, 4, none, sflags, none, target_slides=True)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'figures': figures, 'restarts': restarts,
                 'fifths_below': sum(1 for k, (_s, _e, m, root) in enumerate(line) if m < root and k not in approach),
                 'highest_fret': max((n.fret for n in part.notes), default=0),
                 'approaches': len(approach), 'slides': sum(n.slide for n in part.notes)}
    return part


# --- the funk bass ornaments. The rule shared by
# bass_octaves_expr and bass_slap_expr: fill where the melody rests (the last pulse of a printed line's last bar when
# the melody holds or breathes there, and chord changes); while the melody moves the groove stays plain.
FUNK_MIN_SIXTEENTH = 0.12            # seconds: a sixteenth at least this long is playable (ghost octaves, sixteenth fills)
FUNK_HOLD_PULSES = 2                 # a melody note this long (or a rest) lets a line-end fill in
OCT_GHOST_BAR_EVERY = 2              # bass_octaves_expr: ghost octaves in every second bar, in its second half (tuned)
OCT_APPROACH_CHANGE_GAP = 2          # at most one approach in this many chord changes ...
OCT_APPROACH_BAR_GAP = 2             # ... and never in consecutive bars (bars between two approach notes)


def sixteenth_seconds(song, t):
    """The length of a sixteenth at `t` in seconds from song.beat_seconds (per pulse), None without a tempo."""
    bs = getattr(song, 'beat_seconds', None)
    return bs / float(pulse_length(song.measure_at(t).ts)) / 4 if bs else None


def sixteenths_fit(song, t):
    """True when a sixteenth at `t` lasts at least FUNK_MIN_SIXTEENTH s; without a tempo (tests, no taps: a slow song)
    True."""
    sec = sixteenth_seconds(song, t)
    return sec is None or sec >= FUNK_MIN_SIXTEENTH - 1e-9


def funk_melody(song):
    """melody_events of the song, [] for a stand-in without a right hand."""
    return melody_events(song) if getattr(song, 'rh_events', None) else []


def melody_rests(song, mel, a, b):
    """True when the melody `mel` (funk_melody) does not move in [a, b): no note starts inside (a, b) and the note
    sounding at `a`, if any, lasts at least FUNK_HOLD_PULSES pulses (a held note or a rest)."""
    pl = pulse_length(song.measure_at(a).ts)
    for s, e, _m in mel:
        if a < s < b or (s <= a < e and e - s < FUNK_HOLD_PULSES * pl):
            return False
    return True


def melody_clash(mel, t, pitch):
    """True when a melody note sounding at `t` lies a half step (in pitch class) from `pitch`."""
    return any((pitch - m) % 12 in (1, 11) for s, e, m in mel if s <= t < e)


def line_end_windows(song):
    """[(a, b)]: the last pulse of the bar in which each printed line (song.lines) ends (3/4, 4/4: the last beat;
    compound meters: the last dotted quarter), once per bar; the place of a line-end fill."""
    out = []
    for _a, end in getattr(song, 'lines', ()):
        m = next((m for m in song.measures if m.start < end <= m.end), None)
        if m is None:
            continue
        pl = pulse_length(m.ts)
        if m.end - pl >= m.start and (m.end - pl, m.end) not in out:
            out.append((m.end - pl, m.end))
    return out


def _passing_tone(prev, nxt_tone, root, scale, sp, mel, t):
    """The scale passing tone (a step or two below `prev`, not a chord tone, a step above `nxt_tone`; the minor
    seventh may pass over a third) that does not clash with the melody at `t`, or None."""
    return next((p for p in (prev - 1, prev - 2) if p % 12 in scale and p % 12 not in sp.tones
                 and (1 <= p - nxt_tone <= 2 or (p - root) % 12 == 10 and p - nxt_tone <= 3)
                 and not melody_clash(mel, t, p)), None)


def funk_fill(song, sp, root, nxt, a, b, mel, sixteenths):
    """(notes [(start, end, midi)], passing tones) of the octave fill over [a, b) into the next root `nxt`, or None: the
    octave of `root`, then the chord's tones (sp.tones: a seventh only when printed) descending, the last slot the
    chromatic approach note (chromatic_approach). In sixteenths when `sixteenths`, else in eighths. Every slot on a beat
    or an eighth holds a chord tone; a weak sixteenth before another chord-tone slot may hold a scale passing tone
    (the key signature's scale, not a chord tone, a step below the note before and a step above the chord tone after
    it; the minor seventh may pass over a third to the fifth) unless it lies a half step from a melody note sounding
    then. None when the chord tones above the approach note do not fill the slots."""
    step = Fr(1, 4) if sixteenths else Fr(1, 2)
    n = int((b - a) / step)
    if n < 2 or a + n * step != b:
        return None
    appr = chromatic_approach(root, nxt)
    tones = [m for m in range(root + 11, appr, -1) if m % 12 in sp.tones]
    scale = _key_scale(song, a)
    seq, ti, passing = [root + 12], 0, 0
    for k in range(1, n - 1):
        t = a + k * step
        nxt_tone = tones[ti] if ti < len(tones) else None
        if sixteenths and k % 2 and k + 1 < n - 1 and nxt_tone is not None:
            p = _passing_tone(seq[-1], nxt_tone, root, scale, sp, mel, t)
            if p is not None:
                seq.append(p)
                passing += 1
                continue
        if nxt_tone is None:
            return None
        seq.append(nxt_tone)
        ti += 1
    seq.append(appr)
    return [(a + k * step, a + (k + 1) * step, m) for k, m in enumerate(seq)], passing


def _region_finder(tl):
    starts = [r[0] for r in tl]
    return lambda t: tl[bisect.bisect_right(starts, t) - 1]


def _octave_fills(song, ev, tl, mel):
    """{index of the event the fill starts at: (fill notes, passing tones)} of bass_octaves_expr's line-end fills:
    the last pulse of each line's last bar (line_end_windows) inside one chord region, the melody resting there
    (melody_rests), eighth_line's notes filling it and a root starting at its end."""
    region = _region_finder(tl)
    starts = [x[0] for x in ev]
    out = {}
    for a, b in line_end_windows(song):
        i, j = bisect.bisect_left(starts, a), bisect.bisect_left(starts, b)
        if j >= len(ev) or starts[i] != a or starts[j] != b or ev[j - 1][1] != b:
            continue
        _s, e, sp, _name = region(a)
        if e < b or not melody_rests(song, mel, a, b):
            continue
        fill = funk_fill(song, sp, _walk_pitch(sp.bass), ev[j][2], a, b, mel, sixteenths_fit(song, a))
        if fill is None and sixteenths_fit(song, a):
            fill = funk_fill(song, sp, _walk_pitch(sp.bass), ev[j][2], a, b, mel, False)
        if fill is not None:
            out[i] = (j, fill)
    return out


def _octave_approaches(song, ev, tl, busy, fill_targets):
    """{event index: approach pitch} of bass_octaves_expr: the last eighth before a chord change to a new root (not
    the region's first note, not inside a fill), at most one in OCT_APPROACH_CHANGE_GAP changes and never in two
    consecutive bars (a fill's approach counts as one)."""
    starts = [x[0] for x in ev]
    out, last_k, last_bar = {}, -99, -99
    k = 0
    for r in range(1, len(tl)):
        s, sp, prev = tl[r][0], tl[r][2], tl[r - 1]
        if _walk_pitch(sp.bass) == _walk_pitch(prev[2].bass):
            continue
        k += 1
        j = bisect.bisect_left(starts, s) - 1
        if j < 0 or ev[j][1] != s or ev[j][0] <= prev[0] or j + 1 >= len(ev) or ev[j + 1][0] != s:
            continue
        bar = _bar_index(song, ev[j][0])
        if s in fill_targets:
            last_k, last_bar = k, bar
        elif j not in busy and k - last_k >= OCT_APPROACH_CHANGE_GAP and bar - last_bar >= OCT_APPROACH_BAR_GAP:
            out[j] = chromatic_approach(_walk_pitch(prev[2].bass), ev[j + 1][2])
            last_k, last_bar = k, bar
    return out


def _octave_ghosts(song, ev, busy):
    """The event indices of bass_octaves_expr whose octave eighth becomes the disco double octave (an octave
    sixteenth + a dead one): an octave of eighth_line (a whole eighth, untouched by another ornament) in the second half
    of every OCT_GHOST_BAR_EVERY-th bar (the second, fourth, ...), where a sixteenth is playable (sixteenths_fit)."""
    out = []
    for i in range(1, len(ev)):
        s, e, _m, kind = ev[i]
        if kind != 'octave' or i in busy or e - s != Fr(1, 2) or not sixteenths_fit(song, s):
            continue
        off, full, _n = _bar_offset(song, s)
        if _bar_index(song, s) % OCT_GHOST_BAR_EVERY == OCT_GHOST_BAR_EVERY - 1 and off >= full / 2:
            out.append(i)
    return out


def _slide_targets(song, ev, busy):
    """The candidate event indices of the slide into the one: the first note of a printed line or a section, on a
    bar line, a root at least two semitones above the low E, after a plain note of at least an eighth that ends there;
    [(index, section number)]."""
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    sec_starts = [q for q, _name in sections]
    bars = {vm.start for vm in song.measures}
    starts = [x[0] for x in ev]
    places = sorted({b for a, _b in getattr(song, 'lines', ())[1:] for b in [min((t for t in bars if t >= a),
                                                                               default=None)] if b is not None}
                    | {t for t in sec_starts if t in bars})
    out = []
    for t in places:
        i = bisect.bisect_left(starts, t)
        if (0 < i < len(ev) and starts[i] == t and ev[i][3] == 'root' and ev[i][2] - 2 >= WALK_LOW
                and ev[i - 1][3] in ('root', 'octave') and ev[i - 1][1] == t and ev[i - 1][1] - ev[i - 1][0] >= Fr(1, 2)
                and i - 1 not in busy and i not in busy):
            out.append((i, bisect.bisect_right(sec_starts, t)))
    return out


def build_bass_octaves_expr(song, max_fret=17):
    """bass_octaves_expr: the disco octave bass with fills:
    eighth_line(song, octaves=True)'s notes, bass_octaves' fingering (the octave shape rewarded), plus, in this order:
    - the song's last note: the root from the last bar line (or the last chord change after it) held to the end,
      falling off (fret search's fall_offs);
    - line-end fills where the melody rests (_octave_fills, funk_fill): the last pulse of a line's last bar becomes a
      descending run from the octave through the chord tones to the chromatic approach into the next root, in
      sixteenths when sixteenths_fit, else in eighths; at most one per line;
    - approach notes at chord changes (_octave_approaches): the last eighth before a new root becomes the chromatic
      approach, at most one in two changes, never in consecutive bars;
    - the slide into the one (_slide_targets): at most once per section the first root of a line or section is reached
      from a grace sixteenth two frets below (the note before shortened), sliding up into it;
    - ghost octaves (_octave_ghosts): an octave eighth split into an octave sixteenth and a dead one (Note.mute).
    `info`: bass_octaves' keys plus ghosts, approaches, fills, passing (passing tones of the fills), slides,
    fall_offs."""
    tuning = bass_open(False)
    base, regions = eighth_line(song, octaves=True)
    tl = chord_timeline(song, False)
    ev, root = [], None
    for s, e, m in base:                                   # [start, end, midi, kind]
        is_octave = root is not None and m == root + 12
        root = root if is_octave else m
        ev.append([s, e, m, 'octave' if is_octave else 'root'])
    counts = dict.fromkeys(('ghosts', 'approaches', 'fills', 'passing', 'slides'), 0)
    if ev:
        ev = _octave_expr_events(song, ev, tl, tuning, max_fret, counts)
    pitches = [x[2] for x in ev]
    plain = [(s, e, m) for s, e, m, _k in ev]
    sflags = [k == 'slide' for *_x, k in ev]
    falls = [k == 'fall' for *_x, k in ev]
    pairs = [i > 0 and abs(p - pitches[i - 1]) == 12 for i, p in enumerate(pitches)]
    frets = _bass_frets(song, pitches, tuning, max_fret, octaves=pairs, slides=sflags, fall_offs=falls)
    part = Part('bass_octaves_expr', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    none = [False] * len(ev)
    part.notes = _realise(plain, frets, 4, none, sflags, falls, target_slides=True)
    for n, (*_x, k) in zip(part.notes, ev):
        n.mute = k == 'ghost'
    if falls and falls[-1]:
        _fall_position(part.notes[-1], part.open, max_fret)
    counts['slides'] = sum(n.slide for n in part.notes)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'regions': regions, 'highest_fret': max((n.fret for n in part.notes), default=0),
                 'octaves': sum(1 for a, b in zip(part.notes, part.notes[1:]) if b.midi == a.midi + 12),
                 **counts, 'fall_offs': sum(n.fall_off for n in part.notes)}
    return part


def _octave_expr_merge(ev, fills, covered, approaches, ghosts, counts):
    """bass_octaves_expr's events with the fills, approaches and ghost octaves put in (counts updated)."""
    out = []
    for i, x in enumerate(ev):
        s, e, m, _kind = x
        if i in fills:
            notes, passing = fills[i][1]
            out += [[a, b, p, 'fill'] for a, b, p in notes]
            counts['fills'] += 1
            counts['passing'] += passing
        elif i in covered:
            continue                                       # replaced by a fill
        elif i in approaches:
            out.append([s, e, approaches[i], 'approach'])
        elif i in ghosts:
            out += [[s, s + Fr(1, 4), m, 'octave'], [s + Fr(1, 4), e, m, 'ghost']]
        else:
            out.append(list(x))
    return out


def _octave_expr_events(song, ev, tl, tuning, max_fret, counts):
    """bass_octaves_expr's event list: the base events `ev` with the last note, fills, approaches, ghosts and
    slides (counts updated)."""
    last = song.measures[-1].start
    t0 = max(last if last < ev[-1][1] else ev[-1][0], tl[-1][0])
    end = ev[-1][1]
    ev = [[x[0], min(x[1], t0), x[2], x[3]] for x in ev if x[0] < t0]
    last_root = _walk_pitch(tl[-1][2].bass)
    ev.append([t0, end, last_root + 12 if last_root < WALK_LOW + S2B.FALL_OFF_MIN_FRET else last_root, 'fall'])
    mel = funk_melody(song)
    fills = _octave_fills(song, ev[:-1], tl, mel)
    covered = {k for i, (j, _f) in fills.items() for k in range(i, j)}
    approaches = _octave_approaches(song, ev[:-1], tl, covered, {ev[j][0] for j, _f in fills.values()})
    busy = covered | set(approaches)
    slides = {}
    for i, sec in _slide_targets(song, ev, busy):
        if sec not in slides:
            slides[sec] = ev[i][0]
            busy |= {i - 1, i}
    ghosts = set(_octave_ghosts(song, ev[:-1], busy))
    out = _octave_expr_merge(ev, fills, covered, approaches, ghosts, counts)
    counts['approaches'] = len(approaches)
    counts['ghosts'] = len(ghosts)
    return _with_slide_graces(song, out, tuning, max_fret, set(slides.values()))


def _fall_position(note, opens, max_fret):
    """Moves the falling-off last note (a single held note, nothing after it) to the lowest fret of at least
    S2B.FALL_OFF_MIN_FRET that plays its pitch (a fall-off needs a fretted note), and sets its fall-off."""
    places = [(note.midi - o, k) for k, o in enumerate(opens) if S2B.FALL_OFF_MIN_FRET <= note.midi - o <= max_fret]
    if places:
        note.fret, note.string = min(places)
    note.fall_off = note.fret >= S2B.FALL_OFF_MIN_FRET


def _with_slide_graces(song, ev, tuning, max_fret, chosen_starts):
    """`ev` with the slide into the one at the chosen targets (start times of _slide_targets' picks): the note
    before the target shortened by a sixteenth, a grace sixteenth two semitones below the target there, the target
    marked 'slide'; kept only where the fret search puts the pair on one string two frets apart."""
    targets = {i for i, x in enumerate(ev) if x[0] in chosen_starts and x[3] == 'root'}
    if not targets:
        return ev
    out = []
    for i, x in enumerate(ev):
        if i + 1 in targets:
            s, e, m, k = x
            out += [[s, e - Fr(1, 4), m, k], [e - Fr(1, 4), e, ev[i + 1][2] - 2, 'grace']]
        elif i in targets:
            out.append([x[0], x[1], x[2], 'slide'])
        else:
            out.append(list(x))
    pitches = [x[2] for x in out]
    pairs = [i > 0 and abs(p - pitches[i - 1]) == 12 for i, p in enumerate(pitches)]
    frets = _bass_frets(song, pitches, tuning, max_fret, octaves=pairs, slides=[x[3] == 'slide' for x in out])
    final = []
    for i, x in enumerate(out):
        if x[3] == 'slide' and not (S2B.is_slide_target_pair(frets[i - 1], frets[i]) and frets[i][1] - frets[i - 1][1] == 2):
            final[-2][1] = final[-1][1]                    # unplayable: drop the grace, restore the note before
            final.pop()
            final.append([x[0], x[1], x[2], 'root'])
        else:
            final.append(x)
    return final


# --- bass_slap_expr (step 10c): the funk slap groove. A pattern is a bar of cells, one per beat (a quarter in a simple
# meter, cycled for other bar lengths; a dotted quarter in a compound one), one symbol per sixteenth: T the slapped
# root, A the slapped root of the next beat struck a sixteenth early (an anticipation, tied over), x a slapped dead note
# on the root's fret, P the popped octave, - the note before goes on, . silence. At most three notes in a cell.
SLAP_GROOVE = {
    'plain': {'simple': {4: ('T--x', '.xP.', 'T.x.', 'P.x.'), 3: ('T--x', '.xP.', 'T.P.'), 2: ('T--x', '.xP.')},
              'compound': ('T--x.P', 'x.T.P.')},
    'busy': {'simple': {4: ('T--x', 'P.xA', '-xP.', 'T.Px'), 3: ('T--x', 'P.xA', '-xPx'), 2: ('T--x', 'P.xP')},
             'compound': ('T--xP.', 'x.P..A')},
    # too fast for sixteenths: bass_slap's eighths (R 8 R 8), the root of every second beat a dead note
    'eighths': {'simple': {4: ('T-P-', 'x-P-', 'T-P-', 'x-P-'), 3: ('T-P-', 'x-P-', 'T-P-'), 2: ('T-P-', 'x-P-')},
                'compound': ('T-P-T-', 'P-x-P-')},
}
SLAP_FILLS = ('hammer', 'pops', 'run')        # the line-end fill figures, rotated
SLAP_THIRD_EVERY = 3                          # the minor-to-major third hammer-on at every third eligible line end (tuned)


def slap_bar_kinds(song):
    """The groove pattern of each measure (song.measures order): 'plain' in the first half of a section (the bars of
    one entry of sections.score_sections; none: the whole song is one), 'busy' in its second half and throughout a
    chorus, 'eighths' wherever a sixteenth is too short to play (sixteenths_fit)."""
    return [kind if sixteenths_fit(song, vm.start) else 'eighths' for kind, vm in zip(section_halves(song), song.measures)]


def section_halves(song):
    """'plain' or 'busy' per measure (song.measures order): 'plain' in the first half of a section (the bars of one
    entry of sections.score_sections; none: the whole song is one), 'busy' in its second half and throughout a chorus
    (slap_bar_kinds, rhythm_funk)."""
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    qs = [q for q, _n in sections]
    groups = {}
    for i, vm in enumerate(song.measures):
        groups.setdefault(bisect.bisect_right(qs, vm.start) - 1, []).append(i)
    out = [None] * len(song.measures)
    for g, bars in groups.items():
        chorus = g >= 0 and sections[g][1] == 'chorus'
        for k, i in enumerate(bars):
            out[i] = 'busy' if chorus or k >= (len(bars) + 1) // 2 else 'plain'
    return out


def _slap_cell(song, t):
    """(cell size in sixteenths, cell index in the bar, position in the cell, compound) of the sixteenth at `t`."""
    vm = song.measure_at(t)
    off = _bar_offset(song, t)[0]
    compound = pulse_length(vm.ts) == Fr(3, 2)
    size = 6 if compound else 4
    slot = int(off * 4)
    return size, slot // size, slot % size, compound


def slap_symbol(song, kind, t):
    """The pattern symbol of SLAP_GROOVE[kind] on the sixteenth at `t` (counted in its bar, a pickup from its end)."""
    _size, cell, pos, compound = _slap_cell(song, t)
    table = SLAP_GROOVE[kind]
    if compound:
        cells = table['compound']
    else:
        full = Fr(song.measure_at(t).ts[0] * 4, song.measure_at(t).ts[1])
        cells = table['simple'].get(int(full) if full.denominator == 1 else 0, table['simple'][4])
    return cells[cell % len(cells)][pos]


def _slap_place(p, near):
    """(string, fret) of a thumb note of pitch `p` on the E or A string within SLAP_MAX_FRET, nearest the fret `near`."""
    places = [(abs(p - o - near), s, p - o) for s, o in enumerate((28, 33)) if 0 <= p - o <= SLAP_MAX_FRET]
    _d, s, f = min(places)
    return s, f


def _sounds_against(mel, a, b, pitch):
    """True when a melody note sounding in [a, b) lies a half step (in pitch class) from `pitch`."""
    return any((pitch - m) % 12 in (1, 11) for s, e, m in mel if s < b and e > a)


def _slap_note(t, pitch, place, role, **flags):
    return [Note(t, t, pitch, place[0], place[1], **flags), role]


def _region_sixteenths(song, s, e):
    """The sixteenth times of the chord region [s, e) that lie inside a bar."""
    times = []
    for vm in song.measures:
        if vm.end <= s or vm.start >= e:
            continue
        times += [vm.start + Fr(j, 4) for j in range(int(vm.length * 4)) if s <= vm.start + Fr(j, 4) < e]
    return times


def _slap_symbol_notes(sym, t, k, e, positions, region_at, tl):
    """{time: [Note, role]} that the groove symbol `sym` at time t of chord region k (ending at e) strikes."""
    low, (rp, op) = positions[k]
    if sym == 'T':
        return {t: _slap_note(t, low, rp, 'root', slap=True)}
    if sym == 'tied':
        return {t: _slap_note(t, low, rp, 'tied', slap=True)}
    if sym == 'x':
        return {t: _slap_note(t, low, rp, 'dead', slap=True, mute=True)}
    if sym == 'P':
        return {t: _slap_note(t, low + 12, op, 'octave', pop=True)}
    if sym != 'A':
        return {}
    return _slap_anticipation(t, k, e, positions, region_at, tl)


def _slap_anticipation(t, k, e, positions, region_at, tl):
    """The anticipation of the next beat's root at t (and the held root of this region on that beat)."""
    low, (rp, _op) = positions[k]
    tgt = t + Fr(1, 4)
    nk = region_at(tgt)[2] if tgt < tl[-1][1] else k
    nlow, (nrp, _nop) = positions[nk]
    out = {t: _slap_note(t, nlow, nrp, 'anticipation', slap=True)}
    if nk == k and tgt < e:                   # the next beat in this region: its root is tied over
        out[tgt] = _slap_note(tgt, low, rp, 'tied', slap=True)
    return out


def _groove_symbol(song, kinds, bar_of, ev, t, s, new_root):
    """The groove symbol at time t of the region starting at s: a new root is struck at the region start ('tied' when
    an anticipation reaches it), else the bar's pattern symbol."""
    if t == s and new_root:
        return 'tied' if ev.get(t - Fr(1, 4), [None, None])[1] == 'anticipation' else 'T'
    kind = kinds[bar_of[song.measure_at(t).start]]
    return slap_symbol(song, kind, t)        # off the sixteenth grid only a region start, which is struck above


def _slap_groove(song, tl, kinds):
    """{time: [Note (end unset), role]} and the silence times of the groove: every sixteenth of every chord region
    holds its bar's pattern symbol; a new root (a region whose bass differs from the one before) is struck at its start
    unless an anticipation reaches it; the region's position is slap_position's."""
    ev, stops = {}, set()
    prev_bass = None
    bar_of = {vm.start: i for i, vm in enumerate(song.measures)}
    positions = [slap_position(_walk_pitch(sp.bass)) for _s, _e, sp, _n in tl]   # never None for the walking register
    region_at = _region_finder([(s, e, k, n) for k, (s, e, _sp, n) in enumerate(tl)])
    for k, (s, e, sp, _name) in enumerate(tl):
        new_root = sp.bass != prev_bass
        prev_bass = sp.bass
        times = ([s] if new_root else []) + _region_sixteenths(song, s, e)
        for t in sorted(set(times)):
            sym = _groove_symbol(song, kinds, bar_of, ev, t, s, new_root)
            if sym == '.':
                stops.add(t)
            else:
                ev.update(_slap_symbol_notes(sym, t, k, e, positions, region_at, tl))
    return ev, stops


def _clear(ev, stops, a, b):
    for t in [t for t in ev if a <= t < b]:
        del ev[t]
    stops -= {t for t in stops if a <= t < b}


def _slap_seventh_fits(root, scale, mel, a, b7):
    """Whether the minor seventh, not a chord tone, may be popped at a + 1 sixteenth: a scale tone no melody note rubs against."""
    q = Fr(1, 4)
    return (root + 10) % 12 in scale and not _sounds_against(mel, a + q, a + 2 * q, b7)


def _slap_fill(figure, sp, pos, nxt_low, a, mel, scale):
    """([(time, pitch, (string, fret), role, flags)], passing tones, rest times) of a line-end fill figure over the
    sixteenths [a, a + 1), or None: 'hammer' a rest, then the popped minor seventh on the weak sixteenth (a chord tone,
    or a scale tone that rubs against no melody note) hammered on to the octave on the same string; 'pops' the octave
    popped twice; 'run' a thumb run root - fifth (a chord tone) - popped octave. The last sixteenth of 'hammer' and
    'pops' is the chromatic approach into the next root (a dead note when the root stays)."""
    low, ((rs, rf), (os_, of)) = pos
    q = Fr(1, 4)
    root = low % 12
    appr = None if nxt_low is None or nxt_low == low else chromatic_approach(low, nxt_low)
    last = ((a + 3 * q, appr, _slap_place(appr, rf), 'approach', {'slap': True}) if appr is not None else
            (a + 3 * q, low, (rs, rf), 'dead', {'slap': True, 'mute': True}))
    if figure == 'hammer':
        b7 = low + 10
        chord_tone = (root + 10) % 12 in sp.tones
        if not (chord_tone or _slap_seventh_fits(root, scale, mel, a, b7)):
            return None
        return [(a + q, b7, (os_, of - 2), 'fill', {'pop': True}),
                (a + 2 * q, low + 12, (os_, of), 'octave', {'legato': True}), last], int(not chord_tone), [a]
    if figure == 'pops':
        return [(a, low + 12, (os_, of), 'octave', {'pop': True}),
                (a + q, low + 12, (os_, of), 'octave', {'pop': True}), last], 0, []
    if (root + 7) % 12 not in sp.tones:
        return None
    return [(a, low, (rs, rf), 'fill', {'slap': True}), (a + q, low + 7, (rs + 1, rf + 2), 'fill', {'slap': True}),
            (a + 2 * q, low + 12, (os_, of), 'octave', {'pop': True})], 0, []


def _thin_cells(song, ev, keep):
    """Drops groove notes where chord changes inside a cell (each strikes its new root) gave it more than three notes:
    the dead notes first, then the popped octaves, the latest first; ornament times (`keep`) stay."""
    cells = {}
    for t in sorted(ev):
        _size, cell, _pos, _c = _slap_cell(song, t)
        cells.setdefault((_bar_index(song, t), cell), []).append(t)
    for times in cells.values():
        for role in ('dead', 'octave'):
            _thin_role(ev, times, keep, role)


def _thin_role(ev, times, keep, role):
    """Drops the notes of one role of a cell, the latest first, until at most three notes of the cell remain."""
    for t in reversed(times):
        if len([x for x in times if x in ev]) <= 3:
            break
        if t in ev and t not in keep and ev[t][1] == role:
            del ev[t]


def _put(ev, items):
    for t, pitch, place, role, flags in items:
        ev[t] = _slap_note(t, pitch, place, role, **flags)


class _SlapCtx:
    """The state build_bass_slap_expr's steps share: the events `ev` ({time: [Note, role]}), the silence times `stops`,
    the sixteenths `busy` with an ornament, the `fill_targets`, the counters and the fill rotation."""

    def __init__(self, song, tl):
        self.song, self.tl = song, tl
        self.kinds = slap_bar_kinds(song)
        self.ev, self.stops = _slap_groove(song, tl, self.kinds)
        self.end = tl[-1][1]
        self.region = _region_finder(tl)
        self.counts = dict.fromkeys(('approaches', 'fills', 'passing', 'thirds', 'slides'), 0)
        self.busy, self.fill_targets = set(), set()
        self.eligible = self.rot = 0
        self.mel = None
        self.t0 = None

    def bar_kind(self, t):
        return self.kinds[_bar_index(self.song, t)]

    def low_at(self, t):
        return slap_position(_walk_pitch(self.region(t)[2].bass))


def _slap_patterns(song, ev, kinds):
    """{bar kind: number of bars that hold a groove note}."""
    patterns = {}
    for i, vm in enumerate(song.measures):
        if any(vm.start <= t < vm.end for t in ev):
            patterns[kinds[i]] = patterns.get(kinds[i], 0) + 1
    return patterns


def _slap_last_note(x):
    """The song's last note: the slapped root from the last bar line held to the end, falling off. Sets x.t0."""
    tl = x.tl
    last = x.song.measures[-1].start
    x.t0 = t0 = max(last if last < x.end else tl[-1][0], tl[-1][0])
    _clear(x.ev, x.stops, t0, x.end)
    last_root = x.low_at(t0)[0]
    fall = last_root + 12 if last_root < WALK_LOW + S2B.FALL_OFF_MIN_FRET else last_root
    x.ev[t0] = _slap_note(t0, fall, _slap_place(fall, 0), 'fall', slap=True)


def _slap_third(x, a, pl, s, sp, pos):
    """The minor-to-major third hammer-on in the pulse [a - pl, a) before a line-end window (every SLAP_THIRD_EVERY-th
    plain major chord, unless a melody note sounding with the minor third lies a half step from it)."""
    q = Fr(1, 4)
    if not (x.bar_kind(a) != 'eighths' and a - pl >= max(s, x.song.measure_at(a).start) and not sp.minor
            and sp.bass == sp.root and (sp.root + 4) % 12 in sp.tones):
        return
    x.eligible += 1
    low, ((rs, rf), _op) = pos
    m3 = low + 3
    c = a - pl
    if x.eligible % SLAP_THIRD_EVERY != 0 or _sounds_against(x.mel, c, c + q, m3):
        return
    places = ((rs + 1, rf - 2), (rs + 1, rf - 1)) if rf >= 2 else ((rs, rf + 3), (rs, rf + 4))
    _clear(x.ev, x.stops, c, a)
    _put(x.ev, [(c, m3, places[0], 'third', {'slap': True}),
                (c + q, m3 + 1, places[1], 'third', {'legato': True}),
                (c + 3 * q, low, (rs, rf), 'dead', {'slap': True, 'mute': True})])
    x.busy |= {c + k * q for k in range(int(pl * 4))}
    x.counts['thirds'] += 1


def _slap_fill_figure(x, a, b, sp, pos, nxt_low):
    """(items, passing tones, rest times) of the fill that ends at the window end b: in an eighths bar the octave
    popped and the approach as two eighths, else the next of SLAP_FILLS that fits (rotating)."""
    if x.bar_kind(a) == 'eighths':
        low, (_rp, op) = pos
        appr = None if nxt_low == low else chromatic_approach(low, nxt_low)
        items = [(b - 1, low + 12, op, 'octave', {'pop': True})]
        items.append((b - Fr(1, 2), appr, _slap_place(appr, op[1] - 2), 'approach', {'slap': True})
                     if appr is not None else (b - Fr(1, 2), low, pos[1][0], 'dead', {'slap': True, 'mute': True}))
        return items, 0, []
    fill = None
    for k in range(len(SLAP_FILLS)):
        fill = _slap_fill(SLAP_FILLS[(x.rot + k) % len(SLAP_FILLS)], sp, pos, nxt_low, b - 1, x.mel,
                          _key_scale(x.song, a))
        if fill is not None:
            x.rot = (x.rot + k + 1) % len(SLAP_FILLS)
            break
    return fill


def _slap_put_fill(x, b, fill):
    """Lays the fill over the last sixteenths before b."""
    q = Fr(1, 4)
    _clear(x.ev, x.stops, b - 1, b)
    _put(x.ev, fill[0])
    x.stops.update(fill[2])
    if b in x.ev and x.ev[b][1] == 'tied':
        x.ev[b][1] = 'root'
    x.busy |= {b - 1 + k * q for k in range(4)}
    x.fill_targets.add(b)
    x.counts['fills'] += 1
    x.counts['passing'] += fill[1]


def _slap_line_ends(x):
    """The line-end fills where the melody rests and the third hammer-on before the line-end windows."""
    for a, b in line_end_windows(x.song):
        if b > x.t0 or b >= x.end or a < x.tl[0][0]:
            continue
        s, e, sp, _n = x.region(a)
        if e < b:
            continue
        pos = x.low_at(a)
        nxt_low = x.low_at(b)[0]
        _slap_third(x, a, b - a, s, sp, pos)
        if melody_rests(x.song, x.mel, a, b):
            _slap_put_fill(x, b, _slap_fill_figure(x, a, b, sp, pos, nxt_low))


def _slap_approach_fits(x, p, c, k, last_k, bar, last_bar):
    """Whether the approach note at p before the new root at c may be placed (gaps kept, no fourth note in its cell)."""
    if (p in x.busy or k - last_k < OCT_APPROACH_CHANGE_GAP or bar - last_bar < OCT_APPROACH_BAR_GAP
            or x.ev.get(p, [None, None])[1] == 'anticipation' or c not in x.ev):
        return False
    size, _cell, pos_in, _cmp = _slap_cell(x.song, p)
    cs = p - Fr(pos_in, 4)
    return sum(1 for t in x.ev if cs <= t < cs + Fr(size, 4) and t != p and x.ev[t][1] != 'dead') < 3


def _slap_put_approach(x, p, c, prev0):
    """The chromatic approach at p into the root at c; True when it is a half step below the root on its string."""
    nlow = x.low_at(c)[0]
    appr = chromatic_approach(x.low_at(prev0)[0], nlow)
    _clear(x.ev, x.stops, p, c)
    tgt = x.ev[c][0]
    place = ((tgt.string, tgt.fret - 1) if appr == nlow - 1 and tgt.fret >= 2 and x.ev[c][1] == 'root'
             else _slap_place(appr, tgt.fret))
    _put(x.ev, [(p, appr, place, 'approach', {'slap': True})])
    x.busy.add(p)
    x.counts['approaches'] += 1
    return place[0] == tgt.string and place[1] == tgt.fret - 1


def _line_start_bars(song):
    """The bar starts at or after each printed line's start (None where no bar follows)."""
    bar_starts = sorted(vm.start for vm in song.measures)
    return {min((t for t in bar_starts if t >= la), default=None) for la, _lb in getattr(song, 'lines', ())}


def _approach_step(x, c):
    """The distance of an approach note before the chord change c: an eighth in an eighths bar, else a sixteenth."""
    return Fr(1, 2) if x.bar_kind(c - Fr(1, 4)) == 'eighths' else Fr(1, 4)


def _slap_approaches(x):
    """The approach notes at chord changes; returns the roots a slide may reach (an approach a half step below on the
    root's string, not at a printed line start)."""
    song, tl = x.song, x.tl
    last_k, last_bar, k = -99, -99, 0
    line_starts = _line_start_bars(song)
    slide_cands = []
    for r in range(1, len(tl)):
        c, sp, prev = tl[r][0], tl[r][2], tl[r - 1]
        if c >= x.t0 or _walk_pitch(sp.bass) == _walk_pitch(prev[2].bass):
            continue
        k += 1
        step = _approach_step(x, c)
        p = c - step
        bar = _bar_index(song, p)
        if c not in x.fill_targets:
            placed = p >= prev[0] + step and _slap_approach_fits(x, p, c, k, last_k, bar, last_bar)
            if not placed:
                continue
            if _slap_put_approach(x, p, c, prev[0]) and c not in line_starts:
                slide_cands.append(c)
        last_k, last_bar = k, bar
    return slide_cands


def _slap_slides(x, slide_cands):
    """The slide: at most one per section, an ascending approach on the target's string sliding into the new root
    (not at a line start: a phrase starts there, where DLC Builder refuses a linked note)."""
    song = x.song
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    sec_starts = [t for t, _n in sections]
    done = set()
    for c in slide_cands:
        sec = bisect.bisect_right(sec_starts, c)
        if sec in done:
            continue
        x.ev[c][0].slide, x.ev[c][0].slap = True, False
        x.ev[c][1] = 'slide'
        done.add(sec)
        x.counts['slides'] += 1


def _slap_untie(ev):
    """Ties: a root reached by its anticipation is not struck again."""
    times = sorted(ev)
    for i, t in enumerate(times):
        if ev[t][1] == 'tied' and i and ev[times[i - 1]][1] == 'anticipation' and times[i - 1] == t - Fr(1, 4):
            del ev[t]


def _slap_notes(x, part, max_fret):
    """Ends every note at the next one or the next silence, appends them to part; returns the number of popped octaves."""
    octaves = 0
    times = sorted(x.ev)
    stop_list = sorted(x.stops)
    for i, t in enumerate(times):
        n = x.ev[t][0]
        nxt = times[i + 1] if i + 1 < len(times) else x.end
        j = bisect.bisect_right(stop_list, t)
        n.end = min(nxt, stop_list[j] if j < len(stop_list) else x.end)
        part.notes.append(n)
        octaves += x.ev[t][1] == 'octave'
    _fall_position(part.notes[-1], part.open, max_fret)
    return octaves


def _slap_expr_events(song, tl, part, max_fret):
    """Builds the notes of bass_slap_expr into part; returns (patterns, popped octaves, counters)."""
    x = _SlapCtx(song, tl)
    patterns = _slap_patterns(song, x.ev, x.kinds)
    _slap_last_note(x)
    x.mel = funk_melody(song)
    _slap_line_ends(x)
    _slap_slides(x, _slap_approaches(x))
    _slap_untie(x.ev)
    _thin_cells(song, x.ev, x.busy | {x.t0})
    return patterns, _slap_notes(x, part, max_fret), x.counts


def build_bass_slap_expr(song, max_fret=17):
    """bass_slap_expr: the funk slap bass on bass_slap's positions
    (slap_position: the thumb on the E / A string, the pop two strings higher two frets up, within fret 12):
    - the groove (_slap_groove): per bar a one-bar sixteenth pattern of SLAP_GROOVE (the one slapped and held, thumb
      dead notes, the popped octave, anticipations of the next beat's root, rests), 'plain' in the first half of a
      section, 'busy' in its second half and in a chorus (slap_bar_kinds); where a sixteenth is too short
      (sixteenths_fit) bass_slap's eighths with a dead note on every second beat;
    - the song's last note: the slapped root from the last bar line held to the end, falling off (_fall_position);
    - line-end fills where the melody rests (line_end_windows, melody_rests): the last four sixteenths of the line's
      last pulse become one of SLAP_FILLS, rotated (_slap_fill; in an eighths bar the octave popped and the approach
      as two eighths);
    - the minor-to-major third hammer-on: on a plain major chord in the pulse before a line-end window, at every
      SLAP_THIRD_EVERY-th such place, unless a melody note sounding with the minor third lies a half step from it;
    - approach notes at chord changes (as bass_octaves_expr: the last sixteenth / eighth before a new root becomes
      its chromatic approach, at most one in OCT_APPROACH_CHANGE_GAP changes, never in consecutive bars, never where
      a cell would get a fourth note);
    - the slide: at most once per section an approach a half step below the new root, on its string, slides into it
      (not where a printed line starts: a phrase starts there and DLC Builder refuses a note linked across it).
    `info`: bass_slap's keys plus patterns ({kind: bars}), dead_notes, approaches, fills, passing, hammer_ons, thirds,
    slides, fall_offs."""
    opens = [28, 33, 38, 43]
    tl = chord_timeline(song, False)
    part = Part('bass_slap_expr', 4)
    part.open = list(opens)
    counts = dict.fromkeys(('approaches', 'fills', 'passing', 'thirds', 'slides'), 0)
    patterns, octaves = {}, 0
    if tl:
        patterns, octaves, counts = _slap_expr_events(song, tl, part, max_fret)
    notes = part.notes
    part.info = {'notes': len(notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(notes),
                 'drop_d': False, 'regions': len(tl), 'highest_fret': max((n.fret for n in notes), default=0),
                 'octaves': octaves, 'slaps': sum(n.slap for n in notes),
                 'pops': sum(n.pop for n in notes), 'plain': sum(1 for n in notes if not (n.slap or n.pop)),
                 'patterns': patterns, 'dead_notes': sum(n.mute for n in notes), **counts,
                 'hammer_ons': sum(n.legato for n in notes), 'fall_offs': sum(n.fall_off for n in notes)}
    return part

# the arpeggio bass's pattern of a bar by its pulse count (other counts: the 4-pulse one repeated); compound meters
# (one note per eighth) alternate the two halves pulse by pulse
ARP_PATTERNS = {2: ('R', '5'), 3: ('R', '5', '8'), 4: ('R', '5', '8', '5')}
ARP_COMPOUND = ('R', '5', '8', '10', '8', '5')


def _arp_tenth(sp, root, five):
    """The '10' of the arpeggio bass: the chord's third (else its 2nd / 4th, else the fifth) an octave above R's octave."""
    k = next((k for k in ((3, 4) if sp.minor else (4, 3)) + (2, 5) if (sp.root + k) % 12 in sp.tones), None)
    return five + 12 if k is None else root + 12 + (sp.root + k - sp.bass) % 12


def _arp_table(nb, subs):
    """(pattern, its info key, its text) of a bar of nb pulses with subs grid points per pulse."""
    if subs == 3:
        return ARP_COMPOUND, f'{nb}x3', 'R 5 8 | 10 8 5'
    table = ARP_PATTERNS.get(nb, ARP_PATTERNS[4])
    return table, str(nb), ' '.join(table)


def _arp_steps(song, grid, s, e):
    """[(time, role)] of the chord region [s, e): one note per pulse (per eighth in a compound meter), the bar's pattern
    restarted at the region's start and at every bar line within it."""
    vm = song.measure_at(s)
    pl = pulse_length(vm.ts)
    subs = 3 if pl != 1 else 2
    step = pl / 3 if subs == 3 else pl
    table = _arp_table(int(round(Fr(vm.ts[0] * 4, vm.ts[1]) / pl)), subs)
    out, i = [(s, 'R', table)], 0
    for t, nb, k, sb in grid:
        if not s + step / 2 < t < e - step / 4 or sb == 2 and k % 2:
            continue
        i = 0 if k == 0 else i + 1                    # the bar's first pluck restarts the pattern (an odd k of sb 2 is skipped)
        table = _arp_table(nb, sb)
        out.append((t, table[0][i % len(table[0])], table))
    return out


def arp_line(song):
    """([(start, end, sounding midi, role)], {pattern info key: pattern text}) of the arpeggio bass (build_bass_arp
    describes the notes, roles R 5 8 10 and rhythm); the source line of every arpeggio variant."""
    tl = chord_timeline(song, False)
    grid = finger_grid(song) if tl else []
    line, patterns = [], {}
    for s, e, sp, _ in tl:
        notes = _arp_pitches(sp)
        steps = _arp_steps(song, grid, s, e)
        for k, (t, role, (_, key, text)) in enumerate(steps):
            line.append((t, steps[k + 1][0] if k + 1 < len(steps) else e, notes[role], role))
            patterns[key] = text
    return line, dict(sorted(patterns.items()))


def _arp_pitches(sp):
    """{role: sounding midi} of the arpeggio roles R 5 8 10 of the chord `sp` (build_bass_arp describes them)."""
    root = _walk_pitch(sp.bass)
    five = root + (_walk_other(sp, root) - root) % 12
    return {'R': root, '5': five, '8': root + 12, '10': _arp_tenth(sp, root, five)}


def _bar_of(song, t):
    """The index in song.measures of the bar that contains the virtual time `t`."""
    return next(i for i, vm in enumerate(song.measures) if vm.start <= t < vm.end)


def _bar_table(vm):
    """_arp_table of the bar `vm`: its pulse count and grid points per pulse as finger_grid counts them."""
    pl = pulse_length(vm.ts)
    return _arp_table(int(round(Fr(vm.ts[0] * 4, vm.ts[1]) / pl)), 3 if pl != 1 else 2)


def arp_stem_events(song, grid=None):
    """([(start, end, sounding midi, role, bar index)], info) of the arpeggio on the rhythm of the recording's bass
    (the line of bass_arp_expr / bass_arp_high_expr). `grid` is the stem's virtual grid (default song.stem_grid,
    stembass.virtual_grid). Per bar the onsets are the played stem points (stembass.played), a bar without any uses
    the plain arpeggio's onsets (arp_line, _arp_steps), plus every chord region's start (stembass._bar_onsets). The
    roles go by the note's index k in its chord region of chord_timeline(song, False), restarting at every region: the
    bar's pattern (_arp_table: R 5 | R 5 8 | R 5 8 5, compound meters R 5 8 10 8 5) at k % its length, so the first
    note of a region is always R and a sparse stem still reaches 5 and 8. The pitches are bass_arp's (_arp_pitches),
    every note rings until the next onset, cut at the region's end. Without a stem grid (None or empty) the plain
    arpeggio's events. info: stem_bars, fallback_bars, notes, pattern ({info key: text} of the patterns used)."""
    grid = getattr(song, 'stem_grid', None) if grid is None else grid
    plain, patterns = arp_line(song)
    tl = chord_timeline(song, False)
    if not grid:
        events = [(s, e, m, r, _bar_of(song, s)) for s, e, m, r in plain]
        return events, {'stem_bars': 0, 'fallback_bars': len(song.measures) if tl else 0, 'notes': len(events),
                        'pattern': patterns}
    regions = [(s, e, sp) for s, e, sp, _ in tl]
    fallback = [s for s, _, _, _ in plain]
    info = {'stem_bars': 0, 'fallback_bars': 0, 'notes': 0, 'pattern': {}}
    onsets = set()
    for vm in song.measures:
        got, stem = SB._bar_onsets((vm.start, vm.end), grid, fallback, regions)
        onsets.update(got)
        info['stem_bars' if stem else 'fallback_bars'] += 1
    onsets = sorted(onsets)
    events = []
    for s, e, sp in regions:
        notes = _arp_pitches(sp)
        times = [t for t in onsets if s <= t < e]
        for k, t in enumerate(times):
            bar = _bar_of(song, t)
            table, key, text = _bar_table(song.measures[bar])
            role = table[k % len(table)]
            info['pattern'][key] = text
            events.append((t, times[k + 1] if k + 1 < len(times) else e, notes[role], role, bar))
    info['notes'] = len(events)
    info['pattern'] = dict(sorted(info['pattern'].items()))
    return events, info


def _arp_part(song, key, line, max_fret):
    """The fretted Part `key` (standard tuning) of [(start, end, midi, role)]."""
    tuning = bass_open(False)
    frets = _bass_frets(song, [m for _, _, m, _ in line], tuning, max_fret)
    part = Part(key, 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e, p, _), (st, fr) in zip(line, frets):
        part.notes.append(Note(s, e, p, 4 - st, fr))
    return part


def build_bass_arp(song, max_fret=17):
    """The arpeggio bass (the bass counterpart of rhythm_arp / rhythm_finger), made from the chord symbols: the chord
    broken into one note per pulse (per eighth in 6/8, 9/8, 12/8) - R = the bass note of the symbol in the walking
    register E1..D#2, 5 = the fifth of the chord root above R (a slash chord: the chord root above R), 8 = R + 12,
    10 = the chord's third an octave above R's octave (a chord without a third: its 2nd / 4th, else 5 + 12). Pattern of
    a bar (ARP_PATTERNS): 2 pulses R 5, 3 pulses R 5 8, 4 pulses R 5 8 5, other counts R 5 8 5 repeated, compound meters
    R 5 8 | 10 8 5 alternating pulse by pulse; restarted at every chord change (the first note of a region is R) and
    cut at the region's end. Every note rings until the next one; fingered from the hand position like
    bass_melody_expr."""
    line, patterns = arp_line(song)
    part = _arp_part(song, 'bass_arp', line, max_fret)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'pattern': patterns,
                 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


# the fret limit of the high arpeggio variants by song.bass_short_scale (the user's decision of 2026-12-12)
ARP_HIGH_MAX_FRET = {False: 21, True: 19}


def arp_high_max_fret(song):
    """The highest fret of the high arpeggio variants: 19 on a short-scale bass (song.bass_short_scale), else 21."""
    return ARP_HIGH_MAX_FRET[bool(getattr(song, 'bass_short_scale', False))]


def build_bass_arp_high(song, max_fret=17):
    """bass_arp one octave higher (R in E2..D#3): the same notes, roles and rhythm, every pitch + 12. The fret limit is
    not the `max_fret` argument (kept for the build_bass dispatch) but arp_high_max_fret(song): 21 frets, 19 on a
    short-scale bass. A pitch above the highest note of that limit moves down by octaves (info['folded'] counts them;
    info['octave_shift'] = 12 makes _keep_bass drop a part that folds more than LOW_MAX_FOLD of its notes)."""
    limit = arp_high_max_fret(song)
    tuning = bass_open(False)
    low, high = tuning[-1], tuning[0] + limit
    line, patterns = arp_line(song)
    folded = sum(1 for _, _, m, _ in line if m + 12 > high)
    line = [(s, e, _fold(m + 12, low, high), r) for s, e, m, r in line]
    part = _arp_part(song, 'bass_arp_high', line, limit)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 12, 'folded': folded,
                 'events': len(part.notes), 'drop_d': False, 'pattern': patterns, 'max_fret': limit,
                 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


# --- the expressive stem arpeggio (bass_arp_expr / bass_arp_high_expr): few, musical techniques on a clean line
ARP_HOPO = (1, 4)                    # a hammer-on / pull-off step between two chord notes (8 <-> 10), in semitones
ARP_EXPR_KIND_SCORE = {'hopo': 3.0, 'slide': 2.5}    # the rare 8 <-> 10 legato first, a slide between chord notes next
ARP_EXPR_DOWNBEAT = 1.0              # the target starts on the bar's first beat
ARP_EXPR_LONG_TARGET = 1.0           # the target lasts at least two pulses: time to hear the glide / the hammer land
ARP_EXPR_SHORT_SOURCE = 0.5          # the source lasts at most one pulse
ARP_EXPR_MIN_GAP = 3                 # bars between two chosen slides / hopos (tuned on H 1-151: a technique in 16 % of the
                                     # bars of the high arpeggio, 9 % of the low one, whose R and 5 seldom share a string)


def arp_expr_candidates(song, ev):
    """The technique candidates (index, kind) of the arpeggio events `ev` ([(start, end, midi, role, bar)], the pair is
    (previous event, this event), both in one chord region and without a gap): 'slide' an ascending step of
    SLIDE_LEAP (3-7 semitones: R -> 5, 5 -> 8, 8 -> 10) into a note on a beat that lasts at least one pulse; 'hopo' a step
    of ARP_HOPO (1-4 semitones) up or down (8 -> 10 hammer-on, 10 -> 8 pull-off). A step of 3-4 semitones up can be
    both (the hopo listed first). Repeated notes are never candidates."""
    regions = [(s, e) for s, e, _sp, _ in chord_timeline(song, False)]
    region = lambda t: next((k for k, (a, b) in enumerate(regions) if a <= t < b), -1)   # noqa: E731
    out = []
    for i in range(1, len(ev)):
        (s0, e0, m0, _r0, _b0), (s1, e1, m1, _r1, _b1) = ev[i - 1], ev[i]
        if e0 != s1 or region(s0) != region(s1):
            continue
        step = m1 - m0
        pulse = pulse_length(song.measure_at(s1).ts)
        if ARP_HOPO[0] <= abs(step) <= ARP_HOPO[1]:
            out.append((i, 'hopo'))
        if SLIDE_LEAP[0] <= step <= SLIDE_LEAP[1] and metric_position(song, s1)[1] == 0 and e1 - s1 >= pulse:
            out.append((i, 'slide'))
    return out


def arp_expr_score(song, ev, i, kind):
    """The score of the arpeggio technique candidate (i, kind) (constants ARP_EXPR_*)."""
    (s0, e0, *_), (s1, e1, *_) = ev[i - 1], ev[i]
    pulse = pulse_length(song.measure_at(s1).ts)
    return (ARP_EXPR_KIND_SCORE[kind] + (ARP_EXPR_DOWNBEAT if _on_downbeat(song, s1) else 0)
            + (ARP_EXPR_LONG_TARGET if e1 - s1 >= 2 * pulse else 0) + (ARP_EXPR_SHORT_SOURCE if e0 - s0 <= pulse else 0))


def _arp_pick(song, ev, cands, blocked):
    """The chosen candidates {index: kind}: best score first (ties to the earlier one), none in a `blocked` bar and
    at least ARP_EXPR_MIN_GAP bars between two chosen ones (so never two in one bar, nor two kinds on one note)."""
    ranked = sorted(cands, key=lambda c: (-arp_expr_score(song, ev, *c), c[0]))
    chosen, bars = {}, []
    for i, kind in ranked:
        bar = ev[i][4]
        if bar not in blocked and all(abs(bar - b) >= ARP_EXPR_MIN_GAP for b in bars):
            chosen[i] = kind
            bars.append(bar)
    return chosen


def _arp_flags(n, cands):
    """(legato, slides) flags of n events for the fret search from the candidates [(index, kind)]."""
    hopo = {i for i, k in cands if k == 'hopo'}
    slide = {i for i, k in cands if k == 'slide'}
    return [i in hopo for i in range(n)], [i in slide for i in range(n)]


def _arp_realized(frets, cands):
    """The candidates [(index, kind)] the fretting `frets` can play: a slide 3-7 frets up on one string, a
    hammer-on / pull-off 1-4 frets apart on one string."""
    ok = {'slide': S2B.is_slide_pair, 'hopo': S2B.is_hopo_pair}
    return [(i, k) for i, k in cands if ok[k](frets[i - 1], frets[i])]


def build_bass_arp_expr(song, max_fret=17, high=False):
    """bass_arp_expr / bass_arp_high_expr: the arpeggio on the rhythm of the recording's bass (arp_stem_events), the
    pitches of bass_arp (`high`: one octave higher with build_bass_arp_high's limit arp_high_max_fret and fold), with
    few, musical techniques (an arpeggio is a clean line): a slide up between two chord notes of a region into a beat
    note of at least one pulse, a hammer-on / pull-off between neighbouring chord notes 1-4 semitones apart
    (arp_expr_candidates, scored by arp_expr_score), at most one per ARP_EXPR_MIN_GAP bars and only where the fret
    search keeps the pair on one string (a slide 3-7 frets up, a hopo 1-4 frets apart: the candidates are first fretted
    all flagged to see which can be played, the chosen ones fretted again and kept where they still can be); the
    fall-off of fall_off_flags on the last note before a section change and of the song (its bar gets no other
    technique). No vibrato; fingered from the hand position (rsxml). `high` also gets the harmonic ornaments of
    harmonic_flags. `info`: bass_arp's keys, the arp_stem_events info, slurred, legato, slides, fall_offs and for
    `high` max_fret and harmonics."""
    key = 'bass_arp_high_expr' if high else 'bass_arp_expr'
    limit = arp_high_max_fret(song) if high else max_fret
    tuning = bass_open(False)
    low, top = tuning[-1], tuning[0] + limit
    events, stem_info = arp_stem_events(song)
    folded = sum(1 for _, _, m, _, _ in events if m + 12 > top) if high else 0
    ev = [(s, e, _fold(m + 12, low, top) if high else m, r, b) for s, e, m, r, b in events]
    falls = fall_off_flags(song, [(s, e, m) for s, e, m, _, _ in ev])
    cands = arp_expr_candidates(song, ev)
    pitches = [m for _, _, m, _, _ in ev]
    legato, slides = _arp_flags(len(ev), cands)
    playable = _arp_realized(_bass_frets(song, pitches, tuning, limit, legato=legato, slides=slides), cands)
    chosen = _arp_pick(song, ev, playable, {ev[i][4] for i, f in enumerate(falls) if f})
    legato, slides = _arp_flags(len(ev), chosen.items())
    frets = _bass_frets(song, pitches, tuning, limit, legato=legato, slides=slides, fall_offs=falls)
    done = dict(_arp_realized(frets, chosen.items()))
    part = Part(key, 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for i, ((s, e, m, _r, _b), (st, fr)) in enumerate(zip(ev, frets)):
        part.notes.append(Note(s, e, m, 4 - st, fr, legato=done.get(i) == 'hopo', slide=done.get(i) == 'slide',
                               fall_off=falls[i] and fr >= S2B.FALL_OFF_MIN_FRET))
    if high:
        part.notes, harmonics = _harmonic_ornaments(song, part.notes, part.open, limit)
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': 12 if high else 0, 'folded': folded,
                 'events': len(part.notes), 'drop_d': False,
                 'highest_fret': max((n.fret for n in part.notes), default=0), **stem_info,
                 'slurred': sum(legato), 'legato': sum(n.legato for n in part.notes),
                 'slides': sum(n.slide for n in part.notes), 'fall_offs': sum(n.fall_off for n in part.notes)}
    if high:
        part.info['max_fret'] = limit
        part.info['harmonics'] = harmonics
    return part


def hymn_bass(song, costs=None):
    """[(start, end, written midi)] of the hymn-style bass of a song made from its melody and chord symbols only
    (hymnbass.line, analysis 9; written E2-F#3, an octave above the bass's sounding range)."""
    chords = [(s, e, sp) for s, e, sp, _ in chord_timeline(song, False)]
    melody = [tuple(m) for m in melody_events(song)]
    return HB.line(melody, chords, song.measures, song.length, costs)


def build_hymn(song, max_fret=17):
    """The hymn-style bass of a lead sheet (hymn_bass: a line from the melody and the chord symbols, analysis 9) an octave
    down like the chord bass (written E2-F#3 sounds E1-F#2, all on the instrument), fretted by S2B.assign_frets."""
    tuning = bass_open(False)
    line = [(s, e, m - 12) for s, e, m in hymn_bass(song)]
    frets = _bass_frets(song, [m for _, _, m in line], tuning, max_fret)
    part = Part('bass_hymn', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e, m), (st, fr) in zip(line, frets):
        part.notes.append(Note(s, e, m, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': -12, 'folded': 0, 'events': len(part.notes),
                 'drop_d': False, 'highest_fret': max((n.fret for n in part.notes), default=0)}
    return part


def stem_beats(song):
    """[(virtual beat time, pulse length)] of one pass: the grid stembass.virtual_grid reads the bass stem on."""
    return [(q, pulse_length(song.measure_at(q).ts)) for q in beat_times(song)]


def stem_source(song, low, high):
    """([(start, end, sounding midi)], folded count, source) of the score-based line bass_stem takes its pitches from.
    source is 'hymn' (hymn_bass an octave down as in build_hymn, within the instrument) on a lead sheet and on a
    four-part song whose printed bass would fold more than LOW_MAX_FOLD of its notes (the measure _keep_bass uses for
    the plain 'bass'); otherwise 'printed': the printed lowest voice an octave down (a note below the instrument
    folded up)."""
    hymn = [(s, e, m - 12) for s, e, m in hymn_bass(song)]
    if song.is_lead_sheet:
        notes, source = hymn, 'hymn'
    else:
        notes = [(s, e, p - 12) for s, e, p in S2B.bass_voice(bass_notes(song))]
        source = 'printed'
        if sum(1 for *_, m in notes if not low <= m <= high) > LOW_MAX_FOLD * max(1, len(notes)):
            notes, source = hymn, 'hymn'
    folded = sum(1 for *_, m in notes if not low <= m <= high)
    return [(s, e, _fold(m, low, high)) for s, e, m in notes], folded, source


def build_stem(song, max_fret=17):
    """The bass with the rhythm of the recording's bass stem (stembass.line on song.stem_grid, the stem's values per
    virtual beat and half beat set by sjj_rs) and the pitches of stem_source (info['source']: 'printed' or 'hymn') snapped to the chord tones, fretted by
    S2B.assign_frets."""
    tuning = bass_open(False)
    low, high = tuning[-1], tuning[0] + max_fret
    source, folded, origin = stem_source(song, low, high)
    chords = [(s, e, sp) for s, e, sp, _ in chord_timeline(song, False)]
    bars = [(vm.start, vm.end) for vm in song.measures]
    notes, info = SB.line(source, chords, song.stem_grid, bars)
    notes = [(s, e, _fold(m, low, high)) for s, e, m in notes]
    frets = _bass_frets(song, [m for _, _, m in notes], tuning, max_fret)
    part = Part('bass_stem', 4)
    part.open = [tuning[3], tuning[2], tuning[1], tuning[0]]
    for (s, e, m), (st, fr) in zip(notes, frets):
        part.notes.append(Note(s, e, m, 4 - st, fr))
    part.info = {'notes': len(part.notes), 'chords': 0, 'octave_shift': -12, 'folded': folded, 'events': len(source),
                 'drop_d': False, 'highest_fret': max((n.fret for n in part.notes), default=0), 'source': origin, **info}
    return part


# the bass variants made from the chord symbols / the stem: dropped when the song gives them no notes
NOTES_REQUIRED = ('bass_walk', 'bass_walk_expr', 'bass_boomchick', 'bass_arp', 'bass_arp_high', 'bass_arp_expr', 'bass_arp_high_expr',
                  'bass_hymn', 'bass_stem', 'bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap',
                  'bass_slap_expr', 'bass_bossa', 'bass_bossa_expr')


def _keep_bass(song, max_fret, key, part):
    """Whether the built bass variant `key` is worth keeping (see bass_parts for the rules)."""
    if BASS_VARIANTS[key][2] and not part.strums or key in NOTES_REQUIRED and not part.notes:
        return False
    if key == 'bass_dropd' and not wants_drop_d(song, max_fret):
        return False
    low_accompaniment = part.info['octave_shift'] and not BASS_VARIANTS[key][3]
    return not low_accompaniment or part.info['folded'] <= LOW_MAX_FOLD * max(1, part.info['events'])


def build_bassline(song, source, key, max_fret=17):
    """The guitar copy `key` of the bass variant `source` (on_guitar), or None where the source would not be kept
    (_keep_bass: drop D saving too few notes, no double stops, too many folded notes, no notes). The source is built
    for the copy even when no package lists the bass variant itself."""
    part = build_bass(song, max_fret, source)
    return on_guitar(song, part, key) if _keep_bass(song, max_fret, source, part) else None


def bass_parts(song, max_fret=17, cfg=None, everything=False):
    """{key: Part} of the bass arrangements worth making for this song, ordered by the packages of the configuration
    `cfg` (default: the built-in one) that list them, then the listed variants no package gets as main or bonus (a
    reserve beyond the two slots; registry order). Only the variants some package lists are built.
    info['colour'] (the id of the first package that lists the variant among its two slots) and info['slot'] (main,
    bonus) say where each goes; a reserve has neither. Left out: drop D where it saves fewer than DROPD_MIN_GAIN
    notes, the double-stop ones where the hand has no fifths or octaves to play together, and a -12 accompaniment
    variant in which more than LOW_MAX_FOLD of the notes still have to be moved up an octave (it would be the high one
    with a broken contour) or a high arpeggio (bass_arp_high) of which more than LOW_MAX_FOLD would lie above its fret
    limit, and a NOTES_REQUIRED variant without notes. A lead sheet (one staff) has no lowest voice: its accompaniment basses are made from the chord
    symbols (chord_bass_notes); drop D is not offered there (nothing falls below the low E), and the melody-with-chords
    variant takes the root of the chord symbol below the melody (_lead_sheet_under). A variant the song cannot have
    (the registry's `available`, e.g. bass_hymn only on a lead sheet) is not built. With `everything` every registry
    bass variant is built (sjj_rs.py --all-variants), the ones no package lists as slot-less reserves."""
    cfg = PK.default() if cfg is None else cfg
    listed = set(VR.of('bass')) if everything else PK.used(cfg)
    built = {k: build_bass(song, max_fret, k) for k, v in VR.of('bass').items() if k in listed and v.available(song)}
    built = {k: p for k, p in built.items() if _keep_bass(song, max_fret, k, p)}
    out = {}
    for package in cfg['packages']:
        own = [e['variant'] for e in package['bass'] if e['variant'] in built][:PK.SLOTS]
        for slot, k in zip(SLOTS, own):
            if k not in out:
                built[k].info.update(slot=slot, colour=package['id'])
                out[k] = built[k]
    out.update(built)                       # the reserves no package has a slot for: built and written, slot-less
    return out


# --------------------------------------------------------------------------- rhythm

def beat_times(song):
    """Virtual offsets of all beats (pulses) of one pass; a pickup measure is counted from its end."""
    out = []
    for vm in song.measures:
        pl = pulse_length(vm.ts)
        full = Fr(vm.ts[0] * 4, vm.ts[1])
        if vm.vidx == 0 and vm.length < full and len(song.measures) > 1:
            t = vm.end - pl
            while t >= vm.start:
                out.append(t)
                t -= pl
        else:
            t = vm.start
            while t < vm.end:
                out.append(t)
                t += pl
    return sorted(set(out))


def _merge_short(specs, beat):
    """Merge a chord change that is shorter than a beat, or that repeats the triad, into the previous region."""
    merged = []
    for s in specs:
        if merged and (merged[-1][2].root == s[2].root and merged[-1][2].minor == s[2].minor
                       or s[1] - s[0] < beat):
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    return merged


def chord_timeline(song, simple):
    """[(start, end, Spec, name)] chord regions of one pass."""
    ch = song.chords
    specs = []
    for i, c in enumerate(ch):
        end = ch[i + 1].start if i + 1 < len(ch) else song.length
        sp = CH.make_spec(c.root, c.bass, c.suffix)
        name = c.name
        if simple:
            sp = CH.triad(sp)
            name = CH.spec_name(sp)
        specs.append([c.start, end, sp, name])
    if simple:                                               # a change shorter than a beat is not played
        specs = _merge_short(specs, pulse_length(song.first_ts))
    return [tuple(s) for s in specs]


def strum_times(song, s, e, beats):
    """Strums of the chord region [s, e): at its start and on every beat; where the lead sheet prints rhythm slashes, on the
    slashes instead of the beats that lie inside them."""
    pl = pulse_length(song.measure_at(s).ts)
    slashes = getattr(song, 'slashes', ())
    times = {s} | {b for b in beats if s + pl / 2 < b < e - pl / 4 and not any(a < b < z for a, z in slashes)}
    times |= {a for a, _ in slashes if s < a < e}
    return sorted(times)


def _add_strums(part, song, s, e, cid, beats):
    """The strums of the region [s, e) just appended to part.regions."""
    times = strum_times(song, s, e, beats)
    for k, t in enumerate(times):
        part.strums.append(Strum(t, times[k + 1] if k + 1 < len(times) else e, cid, len(part.regions) - 1))


def _rhythm_capo(song, weights, max_capo):
    """(capo, costs, printed capo or None): a lead sheet prints the capo of its shapes and that one is played (a song that
    changes the capo: the printed one that suits its chords best)."""
    capo, costs = CH.best_capo(list(weights.items()), max_capo)
    printed = min((c for c in getattr(song, 'printed_capos', ()) if c < len(costs)), key=lambda c: (costs[c], c), default=None)
    return (capo if printed is None else printed), costs, printed


def build_rhythm(song, simple, max_capo=5):
    name = 'rhythm_simple' if simple else 'rhythm'
    tl = chord_timeline(song, simple)
    part = Part(name, 6)
    if not tl:
        return part
    weights = {}
    for s, e, sp, _ in tl:
        weights[sp] = weights.get(sp, 0.0) + float(e - s)
    capo, costs, printed = _rhythm_capo(song, weights, max_capo)
    part.capo = capo
    part.info = {'capo': capo, 'cost_by_capo': [round(c, 2) for c in costs], 'chords': len(tl),
                 'distinct_chords': len(weights)}
    if printed is not None:
        part.info['printed_capo'] = printed
    beats = beat_times(song)
    index = {}
    simplified = 0
    for ri, (s, e, sp, nm) in enumerate(tl):
        v = CH.find_voicing(sp, capo)
        if v is None:
            continue
        if v.level:
            simplified += 1
        absf = CH.absolute_frets(v.frets, capo)
        key = (nm, absf, v.fingers)
        if key not in index:
            index[key] = len(part.templates)
            shape = sp.shifted(capo)
            part.templates.append(Template(CH.spec_name(shape) if capo else nm, absf, v.fingers, v.barre))
        cid = index[key]
        part.regions.append((s, e, cid))
        _add_strums(part, song, s, e, cid, beats)
    part.info['voicings_simplified'] = simplified
    part.info['barre_templates'] = sum(1 for t in part.templates if t.barre)
    return part


def kept_fingers(prev, frets):
    """How many fretted notes (string, fret) of the shape `prev` stay where they are in `frets` (0 without prev)."""
    return sum(1 for a, b in zip(prev or (), frets) if a > 0 and a == b)


PAIR_SLACK = 1.5          # resolution pairs: each shape may cost this much more than its cheapest strummed shape


def is_resolution(a, b):
    """True when chord Spec `b` resolves the suspension of `a` (analysis 4.4): `a` is a sus4 / sus2 / add9 (add2)
    chord and `b` the plain major or minor triad of the same root over the same bass."""
    return (bool(re.search(r'sus|add[29]', a.quality)) and b.quality in ('', 'm')
            and (a.root, a.bass) == (b.root, b.bass))


def one_string_step(a, b):
    """The string on which the shapes `a` and `b` (frets per string) differ, when that is the only one, both play it
    and the frets are 1 or 2 apart (one finger hammers on or pulls off); else None."""
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if len(diff) != 1 or min(a[diff[0]], b[diff[0]]) < 0 or abs(a[diff[0]] - b[diff[0]]) > 2:
        return None
    return diff[0]


def resolution_pair(sus, res, capo):
    """(sus voicing, resolved voicing, string) of the cheapest pair of strummed shapes of the chords `sus` -> `res`
    that differ in one string by 1-2 frets (Asus4 x02230 -> A x02220), or None."""
    pairs = [(a, b, st) for a in CH.strummed_voicings(sus, capo, slack=PAIR_SLACK)
             for b in CH.strummed_voicings(res, capo, slack=PAIR_SLACK)
             if (st := one_string_step(a.frets, b.frets)) is not None]
    return min(pairs, key=lambda p: p[0].cost + p[1].cost) if pairs else None     # first among equal costs


def _resolutions(tl, capo):
    """{index of a sus region: (sus voicing, resolved voicing, string)} for every sus / add9 chord directly followed by
    its resolution that has a one-string pair of shapes."""
    out = {}
    for i in range(len(tl) - 1):
        if is_resolution(tl[i][2], tl[i + 1][2]):
            pair = resolution_pair(tl[i][2], tl[i + 1][2], capo)
            if pair:
                out[i] = pair
    return out


def _append_strums(part, times, end, cid):
    """Strums at `times` (the last one lasting to `end`) in the region just appended to part.regions."""
    for k, t in enumerate(times):
        part.strums.append(Strum(t, times[k + 1] if k + 1 < len(times) else end, cid, len(part.regions) - 1))


def _resolve(part, song, beats, region, res, string, capo):
    """Write the sus region (s, e, cid) and its resolution (the next region, `res`: (s, e, cid)) as one sus hand shape
    whose resolving string is hammered on / pulled off to the resolved fret on the resolution's first strum, then the
    resolved chord strummed from its second strum on. -> the number of hammer-ons / pull-offs written (1)."""
    (s, e, cid), (rs, re_, rcid) = region, res
    rtimes = strum_times(song, rs, re_, beats)
    stimes = strum_times(song, s, e, beats)
    shape_end = rtimes[1] if len(rtimes) > 1 else re_
    part.regions.append((s, shape_end, cid))
    _append_strums(part, stimes, e, cid)
    to_fret, from_fret = part.templates[rcid].frets[string], part.templates[cid].frets[string]
    midi = CH.OPEN[string] + (to_fret if to_fret > 0 else capo)
    part.notes.append(Note(rs, shape_end, midi, string, to_fret, hopo_from=from_fret))
    if len(rtimes) > 1:
        part.regions.append((rtimes[1], re_, rcid))
        _append_strums(part, rtimes[1:], re_, rcid)
    return 1


def _full_voicing(pairs, i, sp, capo, prev):
    """The shape of chord i of build_rhythm_full: the one of its sus/resolution pair, else the strummed shape keeping the
    most fingers of `prev` (first, i.e. cheapest, among the ties); None when the chord has no strummed shape."""
    if i in pairs:
        return pairs[i][0]
    if i - 1 in pairs:
        return pairs[i - 1][1]
    vs = CH.strummed_voicings(sp, capo)
    if not vs:
        return None
    return max(vs, key=lambda c: kept_fingers(prev, c.frets))


def build_rhythm_full(song, max_capo=5):
    """Rhythm guitar strummed once on every beat (as rhythm) with the chords as printed in textbook strummed shapes
    (chords.strummed_voicings: contiguous strings, the root or printed bass lowest, the full triad) and the capo of the
    full rhythm part; among equally good shapes the one keeping the most fingers of the previous chord in place. A sus4
    / sus2 / add9 chord followed by its triad (analysis 4.4) gets a pair of shapes differing in one string, and the
    resolution is played as a pull-off / hammer-on on that string inside the sus chord's hand shape."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_full', 6, capo=capo)
    beats = beat_times(song)
    pairs = _resolutions(tl, capo)
    index, prev, kept, resolved = {}, None, 0, 0
    pending = None                                              # the sus region waiting for its resolution
    for i, (s, e, sp, nm) in enumerate(tl):
        v = _full_voicing(pairs, i, sp, capo, prev)
        if v is None:
            continue
        kept += kept_fingers(prev, v.frets)
        prev = v.frets
        name = CH.spec_name(sp.shifted(capo)) if capo else nm
        cid = _pattern_template(part, index, name, CH.absolute_frets(v.frets, capo), v.fingers, v.barre)
        if i in pairs:
            pending = (s, e, cid)
        elif i - 1 in pairs:
            resolved += _resolve(part, song, beats, pending, (s, e, cid), pairs[i - 1][2], capo)
        else:
            part.regions.append((s, e, cid))
            _add_strums(part, song, s, e, cid, beats)
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'kept_fingers': kept,
                 'barre_templates': sum(1 for t in part.templates if t.barre), 'resolutions': resolved}
    return part


def power_shape(root):
    """Power chord (root, fifth, octave) with the root on the low E or the A string, whichever is lower on the neck.
    -> (absolute frets per string, fingers)."""
    on_e, on_a = (root - CH.OPEN[0]) % 12, (root - CH.OPEN[1]) % 12
    s, r = (0, on_e) if on_e <= on_a + 1 else (1, on_a)
    frets = [-1] * 6
    frets[s], frets[s + 1], frets[s + 2] = r, r + 2, r + 2
    fingers = [-1] * 6
    fingers[s:s + 3] = (1, 3, 4) if r else (-1, 1, 2)
    return tuple(frets), tuple(fingers)


def build_rhythm_power(song):
    """Rhythm guitar with power chords (root, fifth, octave) on the roots of the printed chords, one strum per beat."""
    tl = chord_timeline(song, False)
    part = Part('rhythm_power', 6)
    beats = beat_times(song)
    index = {}
    for s, e, sp, _ in tl:
        frets, fingers = power_shape(sp.root)
        if frets not in index:
            index[frets] = len(part.templates)
            part.templates.append(Template(CH.NAMES[sp.root] + '5', frets, fingers))
        cid = index[frets]
        part.regions.append((s, e, cid))
        _add_strums(part, song, s, e, cid, beats)
    part.info = {'capo': 0, 'chords': len(tl), 'distinct_chords': len(index)}
    return part


def build_rhythm_chug(song):
    """Rock rhythm: rhythm_power's shapes and regions (power_shape on the root of each printed chord, no capo) strummed
    on every point of finger_grid (eighths; every eighth of a compound meter) inside the region plus the region's start,
    as eighth_line lays out the bass eighths. Every strum is palm-muted except the first of a chord region and the first
    of a bar, which ring open and accented. info adds `strums`, `accents`, `palm_muted`."""
    power = build_rhythm_power(song)
    part = Part('rhythm_chug', 6, templates=power.templates, regions=power.regions)
    grid = [t for t, *_ in finger_grid(song)] if power.regions else []
    bar_starts = {vm.start for vm in song.measures}
    for ri, (s, e, cid) in enumerate(power.regions):
        pl = pulse_length(song.measure_at(s).ts)
        step = pl / (3 if pl != 1 else 2)                  # finger_grid's spacing
        times = [s] + [t for t in grid if s + step / 2 < t < e - step / 4]
        for j, t in enumerate(times):
            open_ = j == 0 or t in bar_starts
            part.strums.append(Strum(t, times[j + 1] if j + 1 < len(times) else e, cid, ri,
                                     accent=open_, palm_mute=not open_))
    accents = sum(1 for st in part.strums if st.accent)
    part.info = {**power.info, 'strums': len(part.strums), 'accents': accents,
                 'palm_muted': len(part.strums) - accents}
    return part


# bass (B), alternate bass (A), highest (h), middle (m), second middle (m2) string of a hand shape in a bar of N pulses,
# two plucks per pulse (three in a compound meter)
FINGER_PATTERNS = {2: ['B', 'h', 'm', 'h'], 3: ['B', 'h', 'm', 'h', 'm2', 'h'], 4: ['B', 'h', 'm', 'h', 'A', 'h', 'm', 'h']}
FINGER_COMPOUND = ['B', 'm', 'h', 'A', 'm', 'h']


def finger_grid(song):
    """[(offset, bar pulses, index of the pluck in the bar, plucks per pulse)] of one pass: the plucks of an arpeggio."""
    out = []
    for vm in song.measures:
        pl = pulse_length(vm.ts)
        subs = 3 if pl != 1 else 2
        full = Fr(vm.ts[0] * 4, vm.ts[1])
        nb = int(round(full / pl))
        if vm.vidx == 0 and vm.length < full and len(song.measures) > 1:      # a pickup counts from its end
            pulses = []
            t, j = vm.end - pl, nb - 1
            while t >= vm.start:
                pulses.append((t, j))
                t, j = t - pl, j - 1
        else:
            pulses = [(vm.start + j * pl, j) for j in range(int(round(vm.length / pl)))]
        for t, j in pulses:
            for k in range(subs):
                out.append((t + k * pl / subs, nb, j * subs + k, subs))
    return sorted(out)


def _finger_roles(frets):
    """The string of every pluck role (B, A, h, m, m2) of a hand shape with these relative frets."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    return {'B': played[0], 'A': played[1] if len(played) >= 4 else played[0], 'h': played[-1],
            'm': played[-2], 'm2': played[-3] if len(played) >= 4 else played[-2]}


def _finger_table(nb, subs):
    """The pluck pattern of a bar of nb pulses with subs plucks per pulse."""
    if subs == 3:
        return FINGER_COMPOUND
    if nb in FINGER_PATTERNS:
        key = nb
    elif nb % 3 == 0:
        key = 3
    elif nb % 4 == 0:
        key = 4
    else:
        key = 2
    return FINGER_PATTERNS[key]


def _finger_picks(song, grid, s, e, role):
    """[(time, string)] of the plucks of the chord region s..e."""
    pl = pulse_length(song.measure_at(s).ts)
    steps = [g for g in grid if s + pl / (2 * g[3]) < g[0] < e]
    picks = [(s, role['B'])]
    for t, nb, k, subs in steps:
        table = _finger_table(nb, subs)
        picks.append((t, role[table[k % len(table)]]))
    return picks


def build_rhythm_finger(song, max_capo=5):
    """Rhythm guitar played fingerstyle: the chord as printed (the capo of the full rhythm part), picked as an arpeggio -
    the bass string first, then alternately the upper strings, with the alternate bass in the middle of a 4/4 bar."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_finger', 6, capo=capo)
    grid = finger_grid(song)
    index = {}
    for s, e, sp, nm in tl:
        v = CH.find_voicing(sp, capo)
        if v is None:
            continue
        absf = CH.absolute_frets(v.frets, capo)
        key = (nm, absf, v.fingers)
        if key not in index:
            index[key] = len(part.templates)
            part.templates.append(Template(CH.spec_name(sp.shifted(capo)) if capo else nm, absf, v.fingers, v.barre))
        part.regions.append((s, e, index[key]))
        picks = _finger_picks(song, grid, s, e, _finger_roles(v.frets))
        for i, (t, st) in enumerate(picks):
            end = picks[i + 1][0] if i + 1 < len(picks) else e
            part.notes.append(Note(t, end, CH.OPEN[st] + capo + v.frets[st], st, absf[st]))
    part.info = {'capo': capo, 'chords': len(tl), 'distinct_chords': len(index), 'notes': len(part.notes)}
    return part


def build_rhythm_arp(song, max_capo=5):
    """rhythm_finger shown as a real arpeggio: the same notes, but every chord template is an arpeggio shape (its
    display name ends in '-arp', which Rocksmith reads as an arpeggio) and every plucked note carries the finger the
    template gives its string (the hand holds the shape, so the finger is the shape's)."""
    part = build_rhythm_finger(song, max_capo)
    part.name = 'rhythm_arp'
    part.templates = [replace(t, arp=True) for t in part.templates]
    for n in part.notes:
        cid = next(c for s, e, c in part.regions if s <= n.start < e)
        n.finger = part.templates[cid].fingers[n.string]
    return part


ARP_EXPR_GAP = 1                     # at least this many plain bars between two ornament bars (tuned, see the Log)
ARP_EXPR_KINDS = ('vibrato', 'slide', 'hammer', 'pull', 'harmonic')    # the order a bar's candidates are tried in
ARP_EXPR_HARMONIC_FRET = 12          # an open pluck's harmonic: the same chord tone an octave up (relative to the capo)
ARP_EXPR_HARMONIC_GAP = 8            # bars from one harmonic to the next at least (tuned, see the plan's Log)
ARP_EXPR_SLIDE_FROM = 2              # the slide into the bass note starts this many frets below it
ARP_EXPR_VIBRATO_PULSES = 2          # the chord under a section's last pluck must last this many pulses for a vibrato


def _arp_grace(n, scale, frets, capo, open_first):
    """The fret of the grace note one or two frets below the fretted note `n` on its string: a scale tone (`scale`) inside
    the hand shape's position (between the lowest and highest fretted fret of the template `frets`, or open = the capo
    fret); with `open_first` the open string wins over a nearer tone. None when there is none."""
    fretted = [f for f in frets if f > capo]
    lo, hi = min(fretted), max(fretted)
    ok = [n.fret - d for d in (1, 2) if (n.midi - d) % 12 in scale             # (lo > capo: nothing below the capo passes)
          and (n.fret - d == capo or lo <= n.fret - d <= hi)]
    if open_first and capo in ok:
        return capo
    return ok[0] if ok else None


def _arp_harmonic(n, s, e, meas, capo, ctx, i):
    """True when the open pluck n (region s..e) rings on as its octave harmonic: the last of a section, or of a region
    that lasts a whole bar."""
    if n.fret != capo:
        return False
    return bool(ctx['section_last'][i] or (ctx['last_in_region'][i] and e - s >= bar_length(meas.ts)))


def _arp_graces(n, nxt, span, frets, scale, ctx, i, capo):
    """[(kind, grace fret)] of the hammer-on and pull-off a treble pluck n can take; `span` is its region's (s, e, pulse)."""
    s, e, pulse = span
    out = []
    if ctx['in_region'][i] == 1 or ctx['in_bar'][i] <= 1:
        g = _arp_grace(n, scale, frets, capo, False)
        if g is not None:
            out.append(('hammer', g))
    if e - s >= 2 * pulse and ctx['last_treble'][i] and (nxt is None or nxt.string != n.string):
        g = _arp_grace(n, scale, frets, capo, True)
        if g is not None:
            out.append(('pull', g))
    return out


def _arp_candidates(song, part, i, ctx):
    """[(kind, grace fret)] of the ornaments the pluck part.notes[i] can take (ARP_EXPR_KINDS order)."""
    notes, capo = part.notes, part.capo
    n = notes[i]
    s, e, cid = ctx['region'][i]
    meas = song.measure_at(n.start)
    pulse = pulse_length(meas.ts)
    if _arp_harmonic(n, s, e, meas, capo, ctx, i):
        return [('harmonic', capo + ARP_EXPR_HARMONIC_FRET)]      # an open pluck rings on as its octave harmonic
    if e - s < pulse or n.fret <= capo:               # none in a region shorter than a beat, none on an open string
        return []
    frets = part.templates[cid].frets
    roles = _finger_roles(frets)
    treble = n.string in (roles['h'], roles['m']) and n.string != roles['B']
    prev = notes[i - 1] if i else None
    nxt = notes[i + 1] if i + 1 < len(notes) else None
    out = []
    if ctx['vibrato'][i] and e - s >= ARP_EXPR_VIBRATO_PULSES * pulse:
        out.append(('vibrato', None))
    if (n.start == s and prev is not None and prev.string != n.string
            and n.fret - ARP_EXPR_SLIDE_FROM > capo):
        out.append(('slide', n.fret - ARP_EXPR_SLIDE_FROM))
    if treble:
        out.extend(_arp_graces(n, nxt, (s, e, pulse), frets, _key_scale(song, n.start), ctx, i, capo))
    return out


def _arp_context(song, part):
    """Per pluck of an arpeggio part: its region, its index among the region's plucks and among the region's plucks
    of its bar, whether it is the region's last treble pluck, its bar index and the section-end vibrato flag."""
    notes = part.notes
    bar_starts = [vm.start for vm in song.measures]
    regions = [next(r for r in part.regions if r[0] <= n.start < r[1]) for n in notes]
    # a pluck never lasts two pulses (they come every half pulse): the section-end rule of fall_off_flags is asked
    # with the pluck's chord region as its length (every pluck of a region gets the region's span; the last one before
    # a section change is still the one flagged)
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    last = section_last(sections, [n.start for n in notes])
    ctx = {'region': [], 'in_region': [], 'in_bar': [], 'bar': [], 'last_treble': [False] * len(notes),
           'last_in_region': [i + 1 == len(notes) or regions[i + 1] != regions[i] for i in range(len(notes))],
           'section_last': [i in last for i in range(len(notes))],
           'vibrato': fall_off_flags(song, [(r[0], r[1], n.midi) for r, n in zip(regions, notes)], sections)}
    count, last_treble = {}, {}
    for i, n in enumerate(notes):
        r = regions[i]
        bar = bisect.bisect_right(bar_starts, n.start) - 1
        ctx['region'].append(r)
        ctx['bar'].append(bar)
        ctx['in_region'].append(count.get(r, 0))
        ctx['in_bar'].append(count.get((r, bar), 0))
        count[r] = count.get(r, 0) + 1
        count[(r, bar)] = count.get((r, bar), 0) + 1
        roles = _finger_roles(part.templates[r[2]].frets)
        if n.string in (roles['h'], roles['m']) and n.string != roles['B']:
            last_treble[r] = i
    for i in last_treble.values():
        ctx['last_treble'][i] = True
    return ctx


def _arp_ornament(n, kind, grace, capo):
    """The notes that replace the pluck `n` with the ornament `kind` (grace: the grace note's fret): two notes on its
    string, each half the pluck, for a hammer-on and a slide (the grace first) and a pull-off (the shape's note first);
    one for a vibrato. An open grace note (the capo fret) has no finger."""
    if kind == 'vibrato':
        return [replace(n, vibrato=True)]
    if kind == 'harmonic':
        return [replace(n, fret=grace, midi=n.midi + 12, harmonic=True)]
    mid = n.start + (n.end - n.start) / 2
    g = replace(n, fret=grace, midi=n.midi - (n.fret - grace), finger=n.finger if grace > capo else -1)
    if kind == 'pull':
        return [replace(n, end=mid), replace(g, start=mid, legato=True)]
    return [replace(g, end=mid), replace(n, start=mid, legato=kind == 'hammer', slide=kind == 'slide')]


def build_rhythm_arp_expr(song, max_capo=5):
    """rhythm_arp with the ornaments of a fingerstyle player, each on one string between a grace note and the shape's
    note (the template, capo, regions and every other pluck stay rhythm_arp's): a hammer-on from the key's scale tone one
    or two frets below into a fretted treble pluck (h / m) on the region's second or a bar's first two plucks (the sus
    resolution), a pull-off from the region's last treble pluck to the scale tone below (open preferred; the region
    lasts two beats or more, the next pluck is on another string), a slide from two frets below into the bass note at a
    chord change (the source fretted, the pluck before on another string), a vibrato on a section's last pluck (fretted)
    when its chord lasts two pulses or more (a pluck itself never does). The grace note lies in the shape's position (or open) and takes the shape's finger of its string;
    a hammer-on / pull-off grace is a scale tone. A harmonic: an open pluck that is a section's (or the song's) last,
    or the last of a chord lasting a bar or more, rings as the natural harmonic at capo + ARP_EXPR_HARMONIC_FRET (the
    same chord tone an octave up); it is the rarest kind (last in ARP_EXPR_KINDS, ARP_EXPR_HARMONIC_GAP bars from the
    previous harmonic at least). Density: at most one ornament per bar, at least ARP_EXPR_GAP plain bars between two,
    none in a region shorter than a beat, none but the harmonic on an open shape note; a bar prefers a kind other than
    the last ornament's (so the same kind never comes twice in a row when another is possible)."""
    part = build_rhythm_arp(song, max_capo)
    part.name = 'rhythm_arp_expr'
    ctx = _arp_context(song, part)
    by_bar = {}
    for i in range(len(part.notes)):
        for kind, g in _arp_candidates(song, part, i, ctx):
            by_bar.setdefault(ctx['bar'][i], []).append((ARP_EXPR_KINDS.index(kind), i, kind, g))
    chosen, last_bar, last_kind, last_harmonic = {}, None, None, None
    for bar in sorted(by_bar):
        if last_bar is not None and bar - last_bar <= ARP_EXPR_GAP:
            continue
        cands = [c for c in by_bar[bar] if c[2] != 'harmonic'
                 or last_harmonic is None or bar - last_harmonic >= ARP_EXPR_HARMONIC_GAP]
        if not cands:
            continue
        _k, i, kind, g = min(cands, key=lambda c, lk=last_kind: (c[2] == lk, c[0], c[1]))
        chosen[i] = (kind, g)
        last_bar, last_kind = bar, kind
        if kind == 'harmonic':
            last_harmonic = bar
    notes = []
    for i, n in enumerate(part.notes):
        notes.extend(_arp_ornament(n, *chosen[i], part.capo) if i in chosen else [n])
    part.notes = notes
    kinds = [k for k, _g in chosen.values()]
    part.info = {**part.info, 'notes': len(notes), 'hammer_ons': kinds.count('hammer'), 'pull_offs': kinds.count('pull'),
                 'slides': kinds.count('slide'), 'vibrato': kinds.count('vibrato'), 'harmonics': kinds.count('harmonic'),
                 'ornament_bars': len(chosen)}
    return part


# Strum patterns on the pendulum rule (the hand goes down on every beat and up on every off-beat; a pattern skips some
# of those strokes): D down, U up, - skipped, two strokes per quarter pulse of a bar of N pulses, three per dotted-quarter
# pulse of a compound meter. They are written without spaces ("D-DU-UDU"): in the lyrics of the intro a word ending in
# '-' would be joined to the next one.
STRUM_PATTERNS = {2: 'D-DU', 3: 'D-DUDU', 4: 'D-DU-UDU'}
STRUM_COMPOUND = 'D-U'


def _pulse_groups(nb):
    """A bar of nb quarter pulses as groups that have a pattern: 6 = 3 + 3, 8 = 4 + 4, 7 = 4 + 3, 5 = 3 + 2 (a bar of
    one pulse takes the start of the 2-pulse pattern)."""
    if nb in STRUM_PATTERNS:
        return [nb]
    for g in (3, 4):
        if nb % g == 0:
            return [g] * (nb // g)
    out = []
    while nb > 5:
        out.append(4)
        nb -= 4
    return out + ([3, 2] if nb == 5 else [max(nb, 2)])


def bar_strokes(nb, subs):
    """The strokes of a bar of nb pulses with subs strokes per pulse."""
    if subs == 3:
        return STRUM_COMPOUND * nb
    return ''.join(STRUM_PATTERNS[g] for g in _pulse_groups(nb))[:nb * subs]


def up_shape(frets, fingers):
    """(frets, fingers) of an up strum of a hand shape: only its upper three played strings (four when the shape plays
    five or six), the strings an upstroke reaches first."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    keep = set(played[-3:] if len(played) <= 4 else played[-4:])
    return (tuple(f if i in keep else -1 for i, f in enumerate(frets)),
            tuple(f if i in keep else -1 for i, f in enumerate(fingers)))


def _pattern_strokes(song, grid, s, e):
    """[(time, up, accent)] of the strums of the chord region [s, e): the region start and every stroke of the bar's
    pattern inside it; where a lead sheet prints rhythm slashes, one strum per slash instead (as strum_times).
    A strum the pattern skips (the region start, a slash) goes with the pendulum: down on the beat, up off it; the
    first stroke of a bar is accented."""
    slashes = getattr(song, 'slashes', ())
    stroke = {t: bar_strokes(nb, subs)[k] for t, nb, k, subs in grid}
    at = {t: (k % subs != 0, k == 0) for t, nb, k, subs in grid}
    times = {s} | {t for t in at if s < t < e and stroke[t] != '-' and not any(a < t < z for a, z in slashes)}
    times |= {a for a, _ in slashes if s < a < e}
    out = []
    for t in sorted(times):
        # every stroke of the patterns agrees with the pendulum (D on the pulse, U off it), and a skipped one goes
        # with it: down on the beat, up off it (a time off the grid is up)
        off, accent = at.get(t, (True, False))
        out.append((t, off, accent))
    return out


def song_strum_patterns(song):
    """The bar patterns of the song's meters, in the order they first appear."""
    out = []
    for t, nb, k, subs in finger_grid(song):
        p = bar_strokes(nb, subs)
        if p not in out:
            out.append(p)
    return out


def _pattern_template(part, index, name, frets, fingers, barre):
    key = (name, frets, fingers)
    if key not in index:
        index[key] = len(part.templates)
        part.templates.append(Template(name, frets, fingers, barre))
    return index[key]


def build_rhythm_pattern(song, max_capo=5):
    """Rhythm guitar strummed in a pattern per meter (STRUM_PATTERNS) with the chords as printed and the capo of the
    full rhythm part: the down strums play the whole shape, the up strums only its upper strings (up_shape), so the
    direction shows in the chord box; beat 1 is accented. The pattern goes into the intro text (info 'intro')."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_pattern', 6, capo=capo)
    grid = finger_grid(song)
    index = {}
    for s, e, sp, nm in tl:
        v = CH.find_voicing(sp, capo)
        if v is None:
            continue
        name = CH.spec_name(sp.shifted(capo)) if capo else nm
        absf = CH.absolute_frets(v.frets, capo)
        cid = _pattern_template(part, index, name, absf, v.fingers, v.barre)
        up = _pattern_template(part, index, name, *up_shape(absf, v.fingers), v.barre)
        part.regions.append((s, e, cid))
        strokes = _pattern_strokes(song, grid, s, e)
        for i, (t, is_up, accent) in enumerate(strokes):
            end = strokes[i + 1][0] if i + 1 < len(strokes) else e
            part.strums.append(Strum(t, end, up if is_up else cid, len(part.regions) - 1, accent, is_up))
    patterns = song_strum_patterns(song)
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'strums': len(part.strums),
                 'up_strums': sum(st.up for st in part.strums), 'accents': sum(st.accent for st in part.strums),
                 'patterns': patterns, 'intro': ' / '.join(patterns)}
    return part


# Boom-chick (alternating bass, analysis 7.3): B the bass note of the shape, F the fifth, c a strum of the upper strings.
ALT_BASS_REACH = 3        # the alternate bass below the shape: at most this many frets above the shape's lowest fret


def boomchick_roles(nb, subs):
    """The role of every pulse of a bar of nb pulses (subs = 3: of every stroke of a compound meter): a bass note on
    the first pulse of each group of _pulse_groups (and on pulse 3 of a group of 4), alternating root and fifth from
    the root on beat 1 (4/4: B c F c, 3/4: B c c, 6/8: B c c F c c), strums of the upper strings in between."""
    if subs == 3:
        roles = ['b', 'c', 'c'] * nb
    else:
        roles = [r for g in _pulse_groups(nb) for r in ('bcbc' if g == 4 else 'b' + 'c' * (g - 1))][:nb]
    out, bass = [], 0
    for r in roles:
        if r == 'b':
            r, bass = 'BF'[bass], 1 - bass
        out.append(r)
    return out


def fifth_of(spec):
    """The pitch class of the chord's fifth (perfect, else diminished, else augmented), or None."""
    return next(((spec.root + k) % 12 for k in (7, 6, 8) if (spec.root + k) % 12 in spec.tones), None)


def alternate_bass(frets, fifth):
    """(string, relative fret) of the fifth as the alternate bass of a shape whose lowest played string is its bass:
    on the string directly below the bass string when an open string or a fret within ALT_BASS_REACH of the shape
    gives it (C x32010: the low E's 3rd fret, D xx0232: the open A), else on the lowest string of the shape above the
    bass that holds it, among the next two (G 320003: the open D); None when there is no such fifth."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    if fifth is None or not played:
        return None
    b = played[0]
    if b > 0:
        f = (fifth - CH.OPEN[b - 1]) % 12
        lo = min((x for x in frets if x > 0), default=0)
        if f == 0 or lo <= f <= lo + ALT_BASS_REACH:
            return b - 1, f
    return next(((i, frets[i]) for i in played[1:3] if (CH.OPEN[i] + frets[i]) % 12 == fifth), None)


def chick_shape(frets, fingers, below):
    """(frets, fingers) of the treble strum: the played strings above `below` (the highest bass string), at least the
    top two played strings."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    keep = {i for i in played if i > below}
    if len(keep) < 2:
        keep = set(played[-2:])
    return (tuple(f if i in keep else -1 for i, f in enumerate(frets)),
            tuple(f if i in keep else -1 for i, f in enumerate(fingers)))


def _boomchick_strokes(song, grid, s, e):
    """[(time, role)] of the chord region [s, e): its start and every pulse (every stroke of a compound meter) inside it,
    each with its boomchick_roles role (a time off the pulses strums the upper strings); where a lead sheet prints
    rhythm slashes, one stroke per slash instead. The first bass stroke of a chord is its root, not the fifth."""
    slashes = getattr(song, 'slashes', ())
    at = {t: boomchick_roles(nb, subs)[k if subs == 3 else k // subs] for t, nb, k, subs in grid
          if subs == 3 or k % subs == 0}
    times = {s} | {t for t in at if s < t < e and not any(a < t < z for a, z in slashes)}
    times |= {a for a, _ in slashes if s < a < e}
    out, first = [], True
    for t in sorted(times):
        role = at.get(t, 'c')
        if role != 'c' and first:
            role, first = 'B', False
        out.append((t, role))
    return out


def _add_boomchick(part, strokes, e, chick, bass_note, alt, capo):
    """Append the strokes (time, role) of one chord ending at `e` to `part`: chick strums on the last region, the bass
    note (string, fret) for role 'B', the alternate bass `alt` for the others."""
    for i, (t, role) in enumerate(strokes):
        end = strokes[i + 1][0] if i + 1 < len(strokes) else e
        if role == 'c':
            part.strums.append(Strum(t, end, chick, len(part.regions) - 1))
            continue
        st, f = bass_note if role == 'B' else alt
        part.notes.append(Note(t, end, CH.OPEN[st] + capo + f, st, f + capo if f > 0 else 0))


def build_rhythm_boomchick(song, max_capo=5):
    """Rhythm guitar as a boom-chick (alternating bass) accompaniment (analysis 7.3): the chords as printed in textbook
    strummed shapes (bass note lowest, chords.find_voicing strummed) with the capo of the full rhythm part; the bass
    note of the shape is picked on beat 1, its fifth on beat 3 (alternate_bass; the bass note again where the shape has
    no reachable fifth, and the first bass stroke of a chord is always its bass note), and the other beats strum the
    strings above both (chick_shape)."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_boomchick', 6, capo=capo)
    grid = finger_grid(song)
    index = {}
    for s, e, sp, nm in tl:
        shape = _boomchick_shape(part, index, sp, nm, capo)
        if shape is None:
            continue
        v, cid, bass, alt, chick = shape
        part.regions.append((s, e, cid))
        _add_boomchick(part, _boomchick_strokes(song, grid, s, e), e, chick, (bass, v.frets[bass]), alt, capo)
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'bass_notes': len(part.notes),
                 'strums': len(part.strums)}
    return part


def _boomchick_shape(part, index, sp, nm, capo):
    """(voicing, template id, bass string, alternate bass, chick template id) of one chord of the boom-chick (its
    templates added to `part`), or None when the chord has no strummed voicing."""
    v = CH.find_voicing(sp, capo, strummed=True)
    if v is None:
        return None
    name = CH.spec_name(sp.shifted(capo)) if capo else nm
    absf = CH.absolute_frets(v.frets, capo)
    cid = _pattern_template(part, index, name, absf, v.fingers, v.barre)
    bass = next(i for i, f in enumerate(v.frets) if f >= 0)
    alt = alternate_bass(v.frets, fifth_of(sp.shifted(capo))) or (bass, v.frets[bass])
    chick = _pattern_template(part, index, name, *chick_shape(absf, v.fingers, max(bass, alt[0])), v.barre)
    return v, cid, bass, alt, chick


# Carter style: the boom-chick with bass runs (the "G run"): a scale run on the three low strings from the old chord's
# bass note into the new one's, in eighths ending on the downbeat of the change.
CARTER_RUN_REACH = 7         # the run's two bass notes lie at most a fifth apart (semitones)
CARTER_RUN_STRINGS = 3       # the run is played on the low E, A and D strings
CARTER_RUN_POSITION = 2      # a run note lies at most this many frets outside the old shape's fretted notes
CARTER_RUN_GAP = 3           # at least this many chord changes from one run to the next (tuned, see the plan's Log)


def carter_run_pitches(old, new, scale):
    """The pitches of the run from the old bass note `old` towards the new one `new` (the target itself excluded): the
    scale notes stepwise from `old` (a chord tone, the run's first note) up or down to the one next to `new`; 2 to 4
    notes, else None (the same note, more than CARTER_RUN_REACH apart, a single step, or `old` off the scale)."""
    d = new - old
    if d == 0 or abs(d) > CARTER_RUN_REACH:
        return None
    side = 1 if d > 0 else -1
    path, x = [], new
    while x != old:
        x = _scale_step(scale, x, -side, 2)
        if x is None or (x - old) * side < 0:       # stepped past the old bass note: it is not in the scale
            return None
        path.append(x)
    return path[::-1] if 2 <= len(path) <= 4 else None


def carter_run_frets(pitches, frets, capo):
    """[(string, relative fret)] of the run's pitches on the CARTER_RUN_STRINGS low strings, each on the string where
    its fret is lowest within CARTER_RUN_POSITION frets of the old shape's fretted notes (relative frets `frets`; an
    open string counts as fret 0), or None when a pitch has no such place."""
    fretted = [f for f in frets if f > 0] or [0]
    lo, hi = max(min(fretted) - CARTER_RUN_POSITION, 0), max(fretted) + CARTER_RUN_POSITION
    out = []
    for p in pitches:
        places = [(p - CH.OPEN[st] - capo, st) for st in range(CARTER_RUN_STRINGS)]
        places = [(r, st) for r, st in places if lo <= r <= hi]
        if not places:
            return None
        r, st = min(places)
        out.append((st, r))
    return out


def _carter_run(song, a, b, capo, pulses):
    """[(start, end, string, relative fret)] of the run at the change from chord `a` to chord `b` (each (start, end,
    voicing, bass string)), or None: the change on a pulse, the run's eighths (2 notes: one beat; 3: the first a
    quarter, 4: two beats) ending on it, inside the old chord (which may be just as long: the run then starts on its
    first beat with its root)."""
    s, e, v, bass = a
    if e != b[0] or e not in pulses:
        return None
    old, new = CH.OPEN[bass] + capo + v.frets[bass], CH.OPEN[b[3]] + capo + b[2].frets[b[3]]
    pitches = carter_run_pitches(old, new, _key_scale(song, s))
    if pitches is None:
        return None
    w = 2 if len(pitches) == 2 else 4                # eighths
    if e - s < Fr(w, 2):
        return None
    places = carter_run_frets(pitches, v.frets, capo)
    if places is None:
        return None
    starts = [e - Fr(w, 2)] + [e - Fr(len(pitches) - k, 2) for k in range(1, len(pitches))]
    return [(t, z, st, r) for t, z, (st, r) in zip(starts, starts[1:] + [e], places)]


def carter_runs(song, chords, capo, pulses):
    """({index of the old chord: run}, changes that could take a run, section runs) of the runs of a Carter part (`chords`: (start, end, voicing, bass string) in time
    order): a run on every change into a section's first chord that can take one, and on the other changes that can
    when at least CARTER_RUN_GAP changes lie after the previous run and the next change is not a section's run; never
    on two changes in a row."""
    sections = SEC.score_sections(song) if hasattr(song, 'section_words') else []
    starts = {q for q, _ in sections[1:]}
    cands = [(_carter_run(song, a, b, capo, pulses), b[0] in starts) for a, b in zip(chords, chords[1:])]
    out, last = {}, -CARTER_RUN_GAP
    for i, (run, forced) in enumerate(cands):
        if run is None or i - 1 in out:
            continue
        nxt = cands[i + 1] if i + 1 < len(cands) else (None, False)
        if forced or (i - last >= CARTER_RUN_GAP and not (nxt[0] and nxt[1])):
            out[i], last = run, i
    return out, sum(run is not None for run, _ in cands), sum(cands[i][1] for i in out)


def build_rhythm_carter(song, max_capo=5):
    """Rhythm guitar in Carter style: the boom-chick of build_rhythm_boomchick (same shapes, capo and strokes) with bass
    runs: at a chord change on a beat whose new bass note lies within a fifth of the old one, the strokes of the last
    beat or two (inside the old chord) are replaced by a scale run in eighths (carter_run_pitches: the
    key's scale stepwise from the old bass note) on the three low strings within the old shape's position
    (carter_run_frets) that lands on the new bass note on the downbeat. Runs go on every change into a section's first
    chord and on about one change in three otherwise, never on two changes in a row (carter_runs)."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_carter', 6, capo=capo)
    grid = finger_grid(song)
    pulses = {g[0] for g in grid if g[2] % g[3] == 0}
    index, chords = {}, []
    for s, e, sp, nm in tl:
        shape = _boomchick_shape(part, index, sp, nm, capo)
        if shape is not None:
            chords.append((s, e, sp, shape))
    runs, cands, forced = carter_runs(song, [(s, e, sh[0], sh[2]) for s, e, _, sh in chords], capo, pulses)
    for i, (s, e, sp, (v, cid, bass, alt, chick)) in enumerate(chords):
        part.regions.append((s, e, cid))
        run = runs.get(i, [])
        cut = run[0][0] if run else e
        strokes = [x for x in _boomchick_strokes(song, grid, s, e) if x[0] < cut]
        _add_boomchick(part, strokes, cut, chick, (bass, v.frets[bass]), alt, capo)
        part.notes += [Note(t, z, CH.OPEN[st] + capo + r, st, r + capo if r > 0 else 0) for t, z, st, r in run]
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'notes': len(part.notes),
                 'strums': len(part.strums), 'changes': max(len(chords) - 1, 0), 'run_candidates': cands,
                 'runs': len(runs), 'section_runs': forced, 'run_notes': sum(len(r) for r in runs.values())}
    return part


# Travis picking: T the thumb (the bass string B on beats 1 and 3, the alternate bass A on 2 and 4), m / h the two top
# strings of the shape picked on the "and"s, a pinch (thumb and top string together) on beat 1 of every bar.

def travis_alt(frets, spec):
    """(string, relative fret) of the thumb's alternate bass of a hand shape (relative frets, `spec` the chord as it is
    fingered): alternate_bass's fifth when the shape plays it there or it is an open string below the bass string,
    else the lower of the next two strings of the shape above the bass that holds the fifth or the root; None when
    there is none (the thumb repeats the root)."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    fifth = fifth_of(spec)
    alt = alternate_bass(frets, fifth)
    if alt is not None and (frets[alt[0]] == alt[1] or (alt[0] < played[0] and alt[1] == 0)):
        return alt
    pcs = {spec.root % 12, fifth}
    return next(((i, frets[i]) for i in played[1:3] if (CH.OPEN[i] + frets[i]) % 12 in pcs), None)


def travis_strings(frets, fingers, spec):
    """({role: string}, frets, fingers) of a hand shape (relative frets) in Travis picking: B the shape's bass string,
    A the alternate bass (travis_alt; an open string below the shape is added to the shape's frets and fingers), m / h
    the two top strings above both (one string plays both where only one is left). Where no string is left above the
    thumb's two, or travis_alt finds none, the thumb repeats the root (A = B)."""
    frets, fingers = list(frets), list(fingers)
    played = [i for i, f in enumerate(frets) if f >= 0]
    bass = played[0]
    alt = travis_alt(frets, spec)
    if alt is not None and not any(i > max(bass, alt[0]) for i in played):
        alt = None
    if alt is None:
        alt = (bass, frets[bass])
    elif frets[alt[0]] < 0:                        # an open string below the shape
        frets[alt[0]], fingers[alt[0]] = 0, -1
    treble = [i for i in played if i > max(bass, alt[0])][-2:] or played[-1:]
    return {'B': bass, 'A': alt[0], 'm': treble[0], 'h': treble[-1]}, tuple(frets), tuple(fingers)


def travis_role(nb, k, subs):
    """The role of the pluck k of a bar of nb pulses (finger_grid): 'B' / 'A' the thumb on a pulse (B on the even
    pulses of the bar, A on the odd ones), 'm' / 'h' a treble pluck between (alternating, m first; a compound meter
    picks m then h in each pulse)."""
    j, r = divmod(k, subs)
    if r == 0:
        return 'BA'[j % 2]
    if subs != 3:
        return 'mh'[j % 2]
    return 'm' if r == 1 else 'h'


def _travis_picks(song, grid, s, e):
    """[(time, role, pinch)] of the chord region [s, e): the region start (the thumb on the root) and every pluck of
    finger_grid inside it (_finger_picks' rule for a grid point just after an off-grid start); pinch on beat 1 of a bar."""
    at = {}
    for g in grid:                                 # a bar longer than its meter: the next bar's first pluck wins
        at.setdefault(g[0], g)
    pl = pulse_length(song.measure_at(s).ts)
    out = []
    for t in [s] + sorted({g[0] for g in grid if s + pl / (2 * g[3]) < g[0] < e}):
        g = at.get(t)
        role = travis_role(g[1], g[2], g[3]) if g else 'B'
        out.append((t, 'B' if t == s else role, bool(g) and g[2] == 0))
    return out


def build_rhythm_travis(song, max_capo=5):
    """Rhythm guitar in Travis picking: the chord shapes and capo of rhythm_finger; the thumb on every pulse alternates
    the shape's bass string (beats 1 and 3) and the alternate bass (travis_alt; beats 2 and 4; the root again where the
    shape has none), the fingers pick the two top strings above them on the "and"s (alternating), and beat 1 of every
    bar is a pinch of the thumb and the top string (a two-string chord). 3/4: thumb on 1, 2, 3; a compound meter: thumb
    on the pulses, the treble on the eighths between. Each note rings to the next note on its string (at most to the
    chord's end); every chord is one hand shape (an open alternate bass below the shape is added to it), every note
    carries the shape's finger."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_travis', 6, capo=capo)
    grid = finger_grid(song)
    index = {}
    shapes = repeats = 0
    for s, e, sp, nm in tl:
        v = CH.find_voicing(sp, capo)
        if v is None:
            continue
        strings, frets, fingers = travis_strings(v.frets, v.fingers, sp.shifted(capo))
        shapes += 1
        repeats += strings['A'] == strings['B']
        absf = CH.absolute_frets(frets, capo)
        name = CH.spec_name(sp.shifted(capo)) if capo else nm
        cid = _pattern_template(part, index, name, absf, fingers, v.barre)
        part.regions.append((s, e, cid))
        _add_travis(part, index, _travis_picks(song, grid, s, e), e, strings, (name, absf, fingers, v.barre), capo)
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'notes': len(part.notes),
                 'pinches': len(part.strums), 'shapes': shapes, 'root_repeats': repeats}
    return part


def _add_travis(part, index, picks, e, strings, shape, capo):
    """Append the plucks (time, role, pinch) of one chord ending at `e` to `part`: single notes, a pinch as a
    two-string chord (the thumb's string and the top string), each ringing to the next pluck on its string."""
    name, absf, fingers, barre = shape
    plucks = [(t, strings[r]) for t, r, _ in picks] + [(t, strings['h']) for t, r, p in picks if p and r in 'BA']

    def ring(t, st):
        return min([x for x, y in plucks if y == st and x > t] + [e])

    for t, role, pinch in picks:
        st = strings[role]
        if pinch and role in 'BA' and st != strings['h']:
            top = strings['h']
            frets = tuple(f if i in (st, top) else -1 for i, f in enumerate(absf))
            fing = tuple(f if i in (st, top) else -1 for i, f in enumerate(fingers))
            cid = _pattern_template(part, index, name, frets, fing, barre)
            part.strums.append(Strum(t, min(ring(t, st), ring(t, top)), cid, len(part.regions) - 1))
            continue
        fr = absf[st]
        part.notes.append(Note(t, ring(t, st), CH.OPEN[st] + capo + (fr - capo if fr > 0 else 0), st, fr, fingers[st]))


# Banjo rolls: the thumb (T) on the shape's bass string, the index (i) and middle finger (m) on its two top strings.
ROLL_FORWARD = 'Tim'
ROLL_BACKWARD = 'miT'


def roll_groups(n):
    """The eighths of a simple-meter bar of n eighths as roll groups: threes, the bar closed by a two (8 = 3 + 3 + 2,
    6 = 3 + 3, 4 = 2 + 2, 10 = 3 + 3 + 2 + 2)."""
    if n < 4:
        return [n]
    threes, r = divmod(n, 3)
    if r == 0:
        return [3] * threes
    if r == 2:
        return [3] * threes + [2]
    return [3] * (threes - 1) + [2, 2]


def roll_role(nb, k, subs, backward=False):
    """The finger (T, i, m) of pluck k of a bar of nb pulses with subs plucks per pulse: the forward roll T i m in the
    roll groups of the bar (4/4: T i m T i m T i), a compound meter T i m per pulse; the backward roll m i T."""
    if subs == 3:
        p = k % 3
    else:
        p = k % (nb * subs)
        for g in roll_groups(nb * subs):
            if p < g:
                break
            p -= g
    return (ROLL_BACKWARD if backward else ROLL_FORWARD)[p]


def _roll_back_start(song, s, e):
    """The start of the backward roll of the chord region [s, e): its last bar when it lasts two bars or more."""
    last = song.measure_at(e - Fr(1, 64))
    full = Fr(last.ts[0] * 4, last.ts[1])
    return last.start if e - s >= 2 * full and last.start > s else None


def _roll_picks(song, grid, s, e):
    """[(time, finger)] of the chord region [s, e): the thumb on its start, then roll_role on every pluck of
    finger_grid inside it (_finger_picks' rule for a grid point just after an off-grid start; a bar longer than its
    meter: the first of two points at the same time wins), the backward roll in the region's last bar (_roll_back_start)."""
    at = {}
    for g in grid:
        at.setdefault(g[0], g)
    pl = pulse_length(song.measure_at(s).ts)
    back = _roll_back_start(song, s, e)
    out = [(s, 'T')]
    for t in sorted({g[0] for g in grid if s + pl / (2 * g[3]) < g[0] < e}):
        g = at[t]
        out.append((t, roll_role(g[1], g[2], g[3], back is not None and t >= back)))
    return out


def build_rhythm_roll(song, max_capo=5):
    """Rhythm guitar in banjo rolls: the chord shapes and capo of rhythm_finger, two plucks per beat over three strings
    of the shape - the thumb on the bass string, index and middle finger on the two top strings. The forward roll
    (T i m) runs in the 3-3-2 grouping of a 4/4 bar (thumb on eighths 1, 4 and 7; roll_groups for the other simple
    meters, 3/4: T i m T i m), a compound meter rolls T i m on every pulse; the last bar of a chord that lasts two bars
    or more turns into the backward roll (m i T). A chord starting off the bar line starts with the thumb. Each note
    rings to the next note on its string (at most to the chord's end); every chord is one hand shape and every note
    carries the shape's finger."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_roll', 6, capo=capo)
    grid = finger_grid(song)
    index = {}
    backward = 0
    for s, e, sp, nm in tl:
        v = CH.find_voicing(sp, capo)
        if v is None:
            continue
        absf = CH.absolute_frets(v.frets, capo)
        name = CH.spec_name(sp.shifted(capo)) if capo else nm
        part.regions.append((s, e, _pattern_template(part, index, name, absf, v.fingers, v.barre)))
        role = _finger_roles(v.frets)
        strings = {'T': role['B'], 'i': role['m'], 'm': role['h']}
        picks = [(t, strings[f]) for t, f in _roll_picks(song, grid, s, e)]
        backward += _roll_back_start(song, s, e) is not None
        for t, st in picks:
            end = min([x for x, y in picks if y == st and x > t] + [e])
            part.notes.append(Note(t, end, CH.OPEN[st] + capo + v.frets[st], st, absf[st], v.fingers[st]))
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'notes': len(part.notes),
                 'backward_rolls': backward}
    return part


# Bossa nova comping: the thumb on the shape's bass string (B) and the alternate bass (A), the fingers strum the top
# strings of the shape (c, a short chord) on the syncopated eighths of a two-bar figure.
BOSSA_TREBLE = 4                 # the fingers' chord: at most this many top strings of the shape above the thumb's two
BOSSA_CHORD_LENGTH = Fr(1, 2)    # the fingers' chord is short: an eighth (half a beat)


def bossa_comp(ts, second=False):
    """([(offset, 'B' / 'A')] thumb, [offset] fingers' chords) of one bar of meter `ts` in rhythm_bossa's figure, in
    quarters from the bar start; `second` for bar B of the two-bar figure. 4/4 and 2/2 (the same quarters): the thumb
    on 1 (B) and 3 (A), the chord on 1, the 'and' of 2 and 4 in bar A and on the 'and' of 1 and on 3 in bar B; 3/4 (the
    jazz waltz): the thumb on 1 (B in bar A, A in bar B), the chord on 2 and the 'and' of 3; compound meters: the
    thumb on the pulses (B, A alternating), the chord on the second eighth of each pulse (6/8: the 2nd and 5th
    eighth); other meters: the thumb on 1 (and A on the middle beat of an even number of beats), the chord on the
    'and' of every beat."""
    full = Fr(ts[0] * 4, ts[1])
    if tuple(ts) in ((4, 4), (2, 2)):
        q = full / 4
        return [(Fr(0), 'B'), (2 * q, 'A')], ([q / 2, 2 * q] if second else [Fr(0), 3 * q / 2, 3 * q])
    if tuple(ts) == (3, 4):
        return [(Fr(0), 'A' if second else 'B')], [Fr(1), Fr(5, 2)]
    pl = pulse_length(ts)
    n = int(full / pl)
    if pl == Fr(3, 2):
        return [(k * pl, 'BA'[k % 2]) for k in range(n)], [k * pl + Fr(1, 2) for k in range(n)]
    thumb = [(Fr(0), 'B')] + ([(n // 2 * pl, 'A')] if n % 2 == 0 and n > 1 else [])
    return thumb, [k * pl + pl / 2 for k in range(n)]


def bossa_hits(song, s, e, bar_starts):
    """([(time, thumb role 'B' / 'A' or None, fingers' chord?)], figures, restarts) of the chord region [s, e): the
    bossa_comp figure laid out from the region's start (bar A: a chord change restarts the figure there, also inside a
    bar) and from every bar line inside it (bar B, A, B ... alternating), cut where the region or the bar ends. The
    region's first thumb stroke is its bass note B."""
    starts = [s] + [b for b in bar_starts if s < b < e]
    hits, restarts = {}, 0
    for k, t in enumerate(starts):
        u = starts[k + 1] if k + 1 < len(starts) else e
        restarts += t not in bar_starts
        thumb, chords = bossa_comp(song.measure_at(t).ts, k % 2 == 1)
        for off, role in thumb:
            if t + off < u:
                hits.setdefault(t + off, [None, False])[0] = role
        for off in chords:
            if t + off < u:
                hits.setdefault(t + off, [None, False])[1] = True
    hits[s][0] = 'B'
    return [(t, r, c) for t, (r, c) in sorted(hits.items())], len(starts), restarts


def bossa_treble(frets, below):
    """The strings of the fingers' chord of a hand shape: its played strings above `below` (the higher of the thumb's
    strings), the top BOSSA_TREBLE of them; at least the shape's top two played strings."""
    played = [i for i, f in enumerate(frets) if f >= 0]
    keep = [i for i in played if i > below]
    return (keep if len(keep) >= 2 else played[-2:])[-BOSSA_TREBLE:]


def build_rhythm_bossa(song, max_capo=5):
    """Rhythm guitar as bossa nova comping: rhythm_full's shapes (the textbook strummed shapes, keeping the most
    fingers of the previous chord; no sus resolutions) and capo; the thumb picks the shape's bass string on 1 and the
    alternate bass (alternate_bass, the bass note again where the shape has none) on 3, the fingers strum the top three
    or four strings above both (bossa_treble) as a short chord (an eighth) on the syncopation of a two-bar figure (bar
    A: 1, 2&, 4; bar B: 1&, 3; bossa_comp, which also gives the 3/4 jazz waltz and the compound meters); a chord change
    restarts the figure at its bar A (bossa_hits). A thumb note rings to the next thumb note; where thumb and fingers
    strike together they are one chord (the thumb's string and the treble strings), short like the fingers' chord.
    info adds `figures`, `restarts`, `root_repeats` (shapes without an alternate bass) and `thin_treble` (shapes with
    fewer than three treble strings)."""
    tl, capo, shapes = _bossa_shapes(song, max_capo)
    part = Part('rhythm_bossa', 6, capo=capo)
    index = {}
    for sh in shapes:
        _bossa_region(part, index, sh, sh['hits'], capo)
    part.info = _bossa_info(tl, capo, part, shapes)
    return part


def _bossa_shapes(song, max_capo):
    """(chord timeline, capo, [shape]) of rhythm_bossa: one dict per chord region with a playable shape - s, e, sp
    (the chord), name, frets (relative), absf, fingers, barre, thumb ({'B' / 'A': (string, relative fret)}), treble,
    hits / figures / restarts (bossa_hits), repeat (no alternate bass)."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    bar_starts = sorted(vm.start for vm in song.measures)
    shapes, prev = [], None
    for i, (s, e, sp, nm) in enumerate(tl):
        v = _full_voicing({}, i, sp, capo, prev)
        if v is None:
            continue
        prev = v.frets
        bass = next(j for j, f in enumerate(v.frets) if f >= 0)
        alt = alternate_bass(v.frets, fifth_of(sp.shifted(capo))) or (bass, v.frets[bass])
        hits, n_fig, n_re = bossa_hits(song, s, e, bar_starts)
        shapes.append({'s': s, 'e': e, 'sp': sp, 'name': CH.spec_name(sp.shifted(capo)) if capo else nm,
                       'frets': v.frets, 'absf': CH.absolute_frets(v.frets, capo), 'fingers': v.fingers,
                       'barre': v.barre, 'thumb': {'B': (bass, v.frets[bass]), 'A': alt},
                       'treble': bossa_treble(v.frets, max(bass, alt[0])), 'hits': hits, 'figures': n_fig,
                       'restarts': n_re, 'repeat': alt == (bass, v.frets[bass])})
    return tl, capo, shapes


def _bossa_region(part, index, sh, hits, capo):
    """Append one rhythm_bossa chord region (its hand shape and the `hits` of _add_bossa) to `part`."""
    cid = _pattern_template(part, index, sh['name'], sh['absf'], sh['fingers'], sh['barre'])
    part.regions.append((sh['s'], sh['e'], cid))
    _add_bossa(part, index, hits, sh['e'], sh['thumb'], sh['treble'],
               (sh['name'], sh['absf'], sh['fingers'], sh['barre']), capo)


def _bossa_info(tl, capo, part, shapes):
    return {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'notes': len(part.notes),
            'strums': len(part.strums), 'figures': sum(sh['figures'] for sh in shapes),
            'restarts': sum(sh['restarts'] for sh in shapes), 'root_repeats': sum(sh['repeat'] for sh in shapes),
            'thin_treble': sum(len(sh['treble']) < 3 for sh in shapes)}


BOSSA_APPROACH_GAP = 4           # bars from one approach chord of rhythm_bossa_expr to the next (tuned, see the Log)
BOSSA_APPROACH_MAX_FRET = 12     # the approach chord stays within the guitar parts' fret limit


def bossa_approach_shape(sh, capo):
    """(frets per string, offset) of the chromatic approach chord into the shape `sh`: its fingers' chord (the treble
    strings, at sh's frets) moved a fret up (offset -1: it slides down into the shape; preferred, the classic bossa
    move) or, where that leaves BOSSA_APPROACH_MAX_FRET, a fret down (offset +1); None when a treble string is open (an
    open string cannot move) or neither fits (above the capo, within IV.SPAN frets)."""
    if any(sh['frets'][x] <= 0 for x in sh['treble']):
        return None
    target = [sh['absf'][x] for x in sh['treble']]
    if max(target) - min(target) >= IV.SPAN:
        return None
    for d in (1, -1):
        if min(target) + d > capo and max(target) + d <= BOSSA_APPROACH_MAX_FRET:
            return tuple(sh['absf'][i] + d if i in sh['treble'] else -1 for i in range(6)), -d
    return None


def bossa_approach_candidates(song, shapes, capo):
    """{index k of a shape: (approach frets, offset)} where an approach chord can lead from shape k into shape k + 1:
    the next region starts where k ends and holds a different shape, k's last hit is a fingers' chord alone (no thumb
    stroke) inside its last beat (the pulse), and bossa_approach_shape finds a playable approach. Also returns the
    number of changes skipped only because the next treble has an open string."""
    out, open_skips = {}, 0
    for k in range(len(shapes) - 1):
        a, b = shapes[k], shapes[k + 1]
        t, role, chord = a['hits'][-1]
        if b['s'] != a['e'] or b['absf'] == a['absf'] or not chord or role \
                or t < a['e'] - pulse_length(song.measure_at(t).ts):
            continue
        shape = bossa_approach_shape(b, capo)
        if shape:
            out[k] = shape
        else:
            open_skips += any(b['frets'][x] <= 0 for x in b['treble'])
    return out, open_skips


def bossa_approach_pick(song, shapes, cands):
    """The chosen approach chords {k}: in time order, at least BOSSA_APPROACH_GAP bars after the last one and never at
    two chord changes in a row."""
    chosen, last = set(), None
    for k in sorted(cands):
        bar = _bar_index(song, shapes[k]['hits'][-1][0])
        if (last is None or bar - last >= BOSSA_APPROACH_GAP) and k - 1 not in chosen:
            chosen.add(k)
            last = bar
    return chosen


# Cautious colour tones of rhythm_bossa_expr: (kind, semitones above the root, chord-name suffix), in preference order.
BOSSA_COLOURS_MAJOR = (('6', 9, '6'), ('9', 2, 'add9'), ('maj7', 11, 'maj7'))
BOSSA_COLOURS_MINOR = (('9', 2, 'madd9'), ('m7', 10, 'm7'))
BOSSA_COLOUR_GAP = 4             # chord regions from one coloured region to the next: at most one in four (tuned)
BOSSA_COLOUR_BAR_GAP = 8         # and at least this many bars (tuned, see the Log)
BOSSA_COLOUR_CLASH = (1, 2, 10, 11)   # a melody note this many semitones (mod 12) from the colour tone forbids it
BOSSA_COLOUR_MAX_MOVE = 2        # the moved finger travels at most this many frets


def bossa_colour_kinds(song, sh):
    """The colour tones (kind, interval, suffix) the chord of shape `sh` may take: a plain major triad its 6th, 9th and,
    when its root is the key signature's I or IV, its major 7th; a plain minor triad its 9th and minor 7th; only tones
    of the key signature's scale (_key_scale). Slash chords and every other chord quality: none."""
    sp = sh['sp']
    if sp.bass != sp.root or sp.quality not in ('', 'm'):
        return ()
    scale = _key_scale(song, sh['s'])
    tonic = (getattr(song.measure_at(sh['s']), 'key', None) or 0) * 7 % 12
    kinds = BOSSA_COLOURS_MINOR if sp.minor else BOSSA_COLOURS_MAJOR
    return tuple(c for c in kinds if (sp.root + c[1]) % 12 in scale
                 and (c[0] != 'maj7' or (sp.root - tonic) % 12 in (0, 5)))


def _colour_hand_ok(frets, barre):
    """A shape (relative frets) one hand can fret: at most four fingers (a barre counts once) within IV.SPAN frets."""
    fretted = [f for f in frets if f > 0]
    if not fretted or max(fretted) - min(fretted) >= IV.SPAN:
        return False
    low = min(fretted)
    return (1 + sum(f > low for f in fretted) if barre else len(fretted)) <= 4


def bossa_colour_shape(sh, capo, interval):
    """(relative frets, fingers) of the shape `sh` with one treble string moved onto the colour tone `interval`
    semitones above the root, or None: the string replaces a chord tone doubled in the shape (never the third, never a
    thumb string), is fretted before and after (no open string moved), moves at most BOSSA_COLOUR_MAX_MOVE frets inside
    the shape's hand position (not below its lowest fret, the whole shape within IV.SPAN, four fingers). The inner
    treble strings are tried first (a colour tone inside the chord is the gentler one)."""
    sp, frets = sh['sp'], sh['frets']
    pcs = [(CH.OPEN[i] + capo + f) % 12 if f >= 0 else None for i, f in enumerate(frets)]
    third = (sp.root + (3 if sp.minor else 4)) % 12
    colour = (sp.root + interval) % 12
    thumbs = {st for st, _f in sh['thumb'].values()}
    low = min((f for f in frets if f > 0), default=0)
    for x in sh['treble']:
        if x in thumbs or frets[x] <= 0 or pcs[x] in (third, colour) or pcs.count(pcs[x]) < 2:
            continue
        new = _colour_move(frets, x, (capo, colour, low), sh['barre'])
        if new:
            return new, CH._fingers(new, sh['barre'])
    return None


def _colour_move(frets, x, ctx, barre):
    """The shape `frets` with string x moved (the smallest move first) onto the colour tone, or None; `ctx` is
    (capo, colour pitch class, lowest fretted fret)."""
    capo, colour, low = ctx
    for d in sorted(range(-BOSSA_COLOUR_MAX_MOVE, BOSSA_COLOUR_MAX_MOVE + 1), key=abs):
        f = frets[x] + d
        if d and f >= max(low, 1) and (CH.OPEN[x] + capo + f) % 12 == colour:
            new = tuple(f if i == x else g for i, g in enumerate(frets))
            if _colour_hand_ok(new, barre):
                return new
    return None


def bossa_colour_clashes(melody, strokes, root, colour, kind):
    """True when a melody note sounding during one of the `strokes` [(start, end)] lies a half or a whole step from the
    colour tone (BOSSA_COLOUR_CLASH), or, for a maj7, on the chord's root."""
    for s, e in strokes:
        for m_s, m_e, p in melody:
            if m_s < e and m_e > s:
                if (p - colour) % 12 in BOSSA_COLOUR_CLASH or kind == 'maj7' and (p - root) % 12 == 0:
                    return True
    return False


def bossa_colour_strokes(sh):
    """[(start, end)] of the fingers' chords of the shape `sh` (its hits with a chord, as _add_bossa strikes them)."""
    hits = sh['hits']
    out = []
    for j, (t, _role, chord) in enumerate(hits):
        if chord:
            nxt = hits[j + 1][0] if j + 1 < len(hits) else sh['e']
            out.append((t, min(t + BOSSA_CHORD_LENGTH, nxt, sh['e'])))
    return out


def bossa_colour_pick(song, shapes, capo, skip):
    """{k: (kind, suffix, frets, fingers)} of the coloured shapes, in time order: a shape not in `skip` (the approach
    chords and their landings), at least BOSSA_COLOUR_GAP shapes after the last coloured one, the first kind of
    bossa_colour_kinds that is not yet used in the same printed line, has a fingerable shape (bossa_colour_shape) and
    clashes with no melody note of its strokes (bossa_colour_clashes). A song without a melody gets none."""
    melody = melody_events(song)
    if not melody:
        return {}
    chosen, last, last_bar, used = {}, None, None, set()
    for k, sh in enumerate(shapes):
        bar = _bar_index(song, sh['s'])
        if k in skip or last is not None and (k - last < BOSSA_COLOUR_GAP or bar - last_bar < BOSSA_COLOUR_BAR_GAP):
            continue
        pick = _colour_choice(song, sh, capo, melody, used)
        if pick:
            chosen[k] = pick
            last, last_bar = k, bar
    return chosen


def _colour_choice(song, sh, capo, melody, used):
    """(kind, suffix, frets, fingers) of the first colour of shape `sh` that is not used yet in its printed line, is
    fingerable and clashes with no melody note, else None; the used (line, kind) set gets the chosen one."""
    line = _line_index(song, sh['s'])
    for kind, interval, suffix in bossa_colour_kinds(song, sh):
        if line >= 0 and (line, kind) in used:
            continue
        shape = bossa_colour_shape(sh, capo, interval)
        if shape is None or bossa_colour_clashes(melody, bossa_colour_strokes(sh), sh['sp'].root,
                                                 (sh['sp'].root + interval) % 12, kind):
            continue
        used.add((line, kind))
        return (kind, suffix) + shape
    return None


def _coloured(sh, colour, capo):
    """The shape `sh` with its colour tone (bossa_colour_pick's entry): frets, fingers and the chord name."""
    _kind, suffix, frets, fingers = colour
    root = (sh['sp'].root - capo) % 12
    return {**sh, 'frets': frets, 'absf': CH.absolute_frets(frets, capo), 'fingers': fingers,
            'name': CH.NAMES[root] + suffix}


def build_rhythm_bossa_expr(song, max_capo=5):
    """rhythm_bossa_expr: rhythm_bossa's part (the same shapes, capo and figure) with now and then a chromatic approach
    chord: before a chord change, the region's last fingers' chord (when it lies in its last beat) becomes the NEXT
    chord's treble a fret above (or below, bossa_approach_shape) and slides (Strum.slide_to) over the rest of the beat
    into the next chord, whose first stroke is then always the thumb and the treble together (the slide's target,
    struck again: rsxml writes a chord slide without a link). The approach chord is a hand shape of its own (its region
    splits the old one), and a fretted thumb note still ringing is cut where the hand leaves. At most one per
    BOSSA_APPROACH_GAP bars, never twice in a row (bossa_approach_pick).
    Cautious colour tones (bossa_colour_pick): now and then (at most one chord region in BOSSA_COLOUR_GAP) a plain
    major chord takes its 6th, 9th or (on the key's I or IV) major 7th, a plain minor chord its 9th or minor 7th, in
    place of a doubled chord tone of the fingers' chord - only where no melody note of its strokes lies a half or whole
    step from it (a maj7 not over the melody's root), the moved finger stays in the hand position, and the same colour
    is not used twice in a printed line; the whole region (hand shape and strokes) is coloured, never one holding or
    landing an approach chord. `info`: rhythm_bossa's keys plus `approach_chords`, `approach_open_skips` (changes
    skipped for an open treble string) and `colour_tones` ({kind: count})."""
    tl, capo, shapes = _bossa_shapes(song, max_capo)
    cands, open_skips = bossa_approach_candidates(song, shapes, capo)
    chosen = bossa_approach_pick(song, shapes, cands)
    colours = bossa_colour_pick(song, shapes, capo, chosen | {k + 1 for k in chosen})
    part = Part('rhythm_bossa_expr', 6, capo=capo)
    index = {}
    for k, sh in enumerate(shapes):
        hits = list(sh['hits'])
        if k - 1 in chosen:
            hits[0] = (hits[0][0], hits[0][1], True)
        _bossa_region(part, index, _coloured(sh, colours[k], capo) if k in colours else sh, hits, capo)
        if k in chosen:
            _approach_chord(part, index, shapes[k + 1], cands[k], capo)
    counts = {}
    for kind, *_rest in colours.values():
        counts[kind] = counts.get(kind, 0) + 1
    part.info = {**_bossa_info(tl, capo, part, shapes), 'approach_chords': len(chosen),
                 'approach_open_skips': open_skips, 'colour_tones': counts}
    return part


def _approach_chord(part, index, nxt, approach, capo):
    """Turn the last strum of the region of `sh` (just appended) into the approach chord `approach` (frets, offset)
    into `nxt`: its own hand shape from the strum to the region's end, sliding until the change."""
    frets, offset = approach
    st = part.strums[-1]
    name = CH.spec_name(nxt['sp'].shifted(capo + offset))
    fing = tuple(nxt['fingers'][i] if f >= 0 else -1 for i, f in enumerate(frets))
    cid = _pattern_template(part, index, name, frets, fing, nxt['barre'])
    s, e, old = part.regions[-1]
    part.regions[-1] = (s, st.start, old)
    part.regions.append((st.start, e, cid))
    part.strums[-1] = replace(st, end=e, chord=cid, region=len(part.regions) - 1, slide_to=offset)
    for j, n in enumerate(part.notes):
        if s <= n.start < st.start < n.end and n.fret > capo:
            part.notes[j] = replace(n, end=st.start)


def _add_bossa(part, index, hits, e, thumb, treble, shape, capo):
    """Append the hits (time, thumb role or None, chord?) of one chord ending at `e` to `part`: a thumb note (string,
    relative fret) ringing to the next thumb note, a short chord of the treble strings, both together as one chord."""
    name, absf, fingers, barre = shape
    thumb_times = [t for t, r, _ in hits if r]
    for t, role, chord in hits:
        nxt = min([x for x, *_ in hits if x > t] + [e])
        st, f, fr = _bossa_thumb(thumb, role, capo) if role else (None, None, None)
        if not chord:
            end = min([x for x in thumb_times if x > t] + [e])
            part.notes.append(Note(t, end, CH.OPEN[st] + capo + f, st, fr, fingers[st] if absf[st] == fr else -1))
            continue
        frets, fing = _bossa_chord_frets(shape, treble, (st, fr) if role else None)
        cid = _pattern_template(part, index, name, frets, fing, barre)
        part.strums.append(Strum(t, min(t + BOSSA_CHORD_LENGTH, nxt), cid, len(part.regions) - 1))


def _bossa_chord_frets(shape, treble, thumb_note):
    """(frets, fingers) per string of one chord stroke: the treble strings plus, when `thumb_note` (string, absolute
    fret) is given, the thumb's string at its fret."""
    _name, absf, fingers, _barre = shape
    strings = set(treble) | ({thumb_note[0]} if thumb_note else set())
    frets = tuple((thumb_note[1] if thumb_note and i == thumb_note[0] else absf[i]) if i in strings else -1
                  for i in range(6))
    fing = tuple((fingers[i] if absf[i] == frets[i] else -1) if i in strings else -1 for i in range(6))
    return frets, fing


def _bossa_thumb(thumb, role, capo):
    """(string, relative fret, absolute fret) of the thumb note of `role`."""
    st, f = thumb[role]
    return st, f, f + capo if f > 0 else f


# Triads on the top strings (analysis 7.4): the three triad tones on G-B-E, each chord in the inversion nearest to the
# previous one (voice leading: common tones held, the other voices moving by step).
TRIAD_STRINGS = (3, 4, 5)        # G, B, E
TRIAD_SPAN = 3                   # the fretted notes of a triad lie within this many frets (one finger per fret)


def triad_pitches(spec):
    """The three pitch classes of the triad of `spec` (root, third or suspended tone, fifth), else of its plain major
    or minor triad (a chord without three distinct triad tones)."""
    tones = CH.triad_tones(spec)
    return tones if len(tones) == 3 else CH.triad_tones(CH.triad(spec))


def triad_shapes(pcs, max_fret=12, strings=TRIAD_STRINGS):
    """Every playable triad of the pitch classes `pcs` on G-B-E: (frets per string, low E first; -1 on the three low
    strings), each string a different tone, the fretted notes within TRIAD_SPAN, open strings only in the open
    position (CH.OPEN_POSITION). Sorted from the lowest on the neck up. `strings` (the top strings, low to high) other
    than G-B-E: the same rule on those strings, e.g. the four tones of a seventh chord on D-G-B-E (rhythm_funk)."""
    per = [[f for f in range(max_fret + 1) if (CH.OPEN[s] + f) % 12 in pcs] for s in strings]
    out = []
    for frets in itertools.product(*per):
        if len({(CH.OPEN[s] + f) % 12 for s, f in zip(strings, frets)}) < len(strings):
            continue
        fretted = [f for f in frets if f > 0]
        if fretted and max(fretted) - min(fretted) > TRIAD_SPAN or 0 in frets and max(frets) > CH.OPEN_POSITION:
            continue
        out.append((-1,) * (6 - len(strings)) + tuple(frets))
    return sorted(out, key=lambda fr: (max(fr), sum(fr), fr))


def voice_motion(prev, frets):
    """The voice-leading distance between two triad shapes: the semitones every string's voice moves (0 for a held
    common tone)."""
    return sum(abs(a - b) for a, b in zip(prev, frets) if a >= 0)


def next_triad(prev, shapes):
    """The shape of `shapes` nearest to the previous triad `prev` (voice_motion; ties: the lower one on the neck), the
    lowest one on the neck for the first chord (prev None)."""
    if prev is None:
        return shapes[0]
    return min(shapes, key=lambda fr: (voice_motion(prev, fr), max(fr), sum(fr)))    # shapes: lowest first


def triad_fingers(frets):
    """(fingers, barre) of a triad shape: the index finger barres the strings at the lowest fret when there are two or
    more (G 433: 2-1-1, D 232: 1-2-1), every other note takes one finger per fret above it (C 553: 3-4-1). No barre
    across an open string (a barre would mute it; DLC Builder rejects it as BarreOverOpenStrings): those notes take
    one finger each (202: 1-x-2)."""
    fretted = sorted((f, i) for i, f in enumerate(frets) if f > 0)
    out = [-1] * 6
    if not fretted:
        return tuple(out), False
    lo = fretted[0][0]
    low = [i for f, i in fretted if f == lo]
    barre = len(low) >= 2 and 0 not in frets[min(low):max(low) + 1]
    last = 0
    for f, i in fretted:
        out[i] = 1 if barre and f == lo else min(max(f - lo + 1, last + 1), 4)
        last = out[i]
    return tuple(out), barre


def build_rhythm_triads(song, max_capo=5):
    """Rhythm guitar playing only the triad of every printed chord on the top three strings (G-B-E), strummed once on
    every beat (as rhythm), with the capo of the full rhythm part: the first chord in its lowest shape, every following
    one in the inversion nearest to the previous one (next_triad), so common tones stay and the other voices step -
    the voice leading of a four-part hymn on the guitar."""
    tl = chord_timeline(song, False)
    capo = build_rhythm(song, False, max_capo).capo
    part = Part('rhythm_triads', 6, capo=capo)
    beats = beat_times(song)
    index, prev, motion, held = {}, None, 0, 0
    for s, e, sp, nm in tl:
        shapes = triad_shapes(triad_pitches(sp.shifted(capo)))
        if not shapes:
            continue
        frets = next_triad(prev, shapes)
        if prev is not None:
            motion += voice_motion(prev, frets)
            held += sum(1 for a, b in zip(prev, frets) if a >= 0 and a == b)
        prev = frets
        fingers, barre = triad_fingers(frets)
        name = CH.spec_name(sp.shifted(capo)) if capo else nm
        cid = _pattern_template(part, index, name, CH.absolute_frets(frets, capo), fingers, barre)
        part.regions.append((s, e, cid))
        _add_strums(part, song, s, e, cid, beats)
    part.info = {'capo': capo, 'chords': len(tl), 'templates': len(part.templates), 'voice_motion': motion,
                 'held_tones': held}
    return part


# --------------------------------------------------------------------------- rhythm_harmonics

HARMONIC_SET_SIZES = (3, 2)      # a struck set of harmonics: this many neighbouring strings at one fret


def harmonic_pcs(fret, string):
    """The sounding pitch class of the natural harmonic at `fret` of `string` (0 = low E) in standard tuning."""
    return natural_harmonic(CH.OPEN[string], fret) % 12


def _harmonic_rank(fret, prev):
    """Sort key of a harmonic fret: the order of HARMONIC_FRETS, frets 4 and 9 (the same pitches) equal and the one
    nearer to the previous strike's fret `prev` first (4 when there is none)."""
    return (min(HARMONIC_FRETS.index(fret), HARMONIC_FRETS.index(4)), abs(fret - prev) if prev is not None else fret)


def harmonic_sets(tones, root, prev=None):
    """[(frets per string, low E first, -1 = not played; sounding pcs)] of every set of 2-3 natural harmonics at one fret
    of HARMONIC_FRETS on neighbouring strings whose sounding pitch classes are all in `tones`, best first: the root among
    them, more strings (so more distinct tones: neighbouring strings never sound the same one), then the fret
    (_harmonic_rank, `prev`: the previous strike's fret) and the higher strings."""
    out = []
    for f in HARMONIC_FRETS:
        for size in HARMONIC_SET_SIZES:
            for lo in range(6 - size + 1):
                pcs = [harmonic_pcs(f, s) for s in range(lo, lo + size)]
                if all(p in tones for p in pcs):
                    frets = tuple(f if lo <= s < lo + size else -1 for s in range(6))
                    out.append(((root not in pcs, -size, _harmonic_rank(f, prev), -lo), frets,
                                frozenset(pcs)))
    return [(frets, pcs) for _k, frets, pcs in sorted(out)]


def harmonic_singles(tones, root, prev=None):
    """[(fret, string)] of every single natural harmonic of HARMONIC_FRETS sounding a tone of `tones`, best first: the
    root, then the fret (_harmonic_rank) and the higher strings."""
    out = [((harmonic_pcs(f, s) != root, _harmonic_rank(f, prev), -s), f, s) for f in HARMONIC_FRETS for s in range(6)
           if harmonic_pcs(f, s) in tones]
    return [(f, s) for _k, f, s in sorted(out)]


def harmonic_strikes(song, s, e):
    """The strike times of the chord region [s, e): its start, and when it lasts longer than two bars, the downbeat of
    every second bar after the bar it starts in (not in the last half beat)."""
    vm = song.measure_at(s)
    full = Fr(vm.ts[0] * 4, vm.ts[1])
    times = [s]
    if e - s > 2 * full:
        starts = [m.start for m in song.measures]
        i0 = max(i for i, t in enumerate(starts) if t <= s)
        pl = pulse_length(vm.ts)
        times += [starts[i] for i in range(i0 + 2, len(starts), 2) if s < starts[i] < e - pl / 2]
    return times


def build_rhythm_harmonics(song):
    """Natural harmonics of the chords (standard tuning, no capo): per chord region of chord_timeline (plain triads) a
    set of two or three harmonics at one fret of HARMONIC_FRETS on neighbouring strings (one finger touches them: 12
    the octave of the open strings, 7 the fifth above it, 5 two octaves, 4 / 9 the major third above those) whose
    sounding pitch classes are all tones of the chord, the root among them where possible (harmonic_sets), struck as
    one chord (Strum.harmonic) and held (Part.sustain); when no such set exists, a single harmonic note of a chord tone
    (harmonic_singles; every major and minor triad has one among E A D G B F# C# G# D#). Fret 4 or 9 is chosen nearer
    to the previous strike. A region longer than two bars is struck again on every second bar's downbeat
    (harmonic_strikes). info: `regions`, `chords` (struck 2-3 harmonic sets), `singles` (single harmonic notes),
    `roots` (regions whose harmonics include the root), `restrikes`, `highest_fret`."""
    part = Part('rhythm_harmonics', 6, sustain=True)
    index, prev = {}, None
    tl = chord_timeline(song, True)
    chords = singles = roots = restrikes = 0
    for s, e, sp, nm in tl:
        tones, root = frozenset(sp.tones), sp.root % 12
        times = harmonic_strikes(song, s, e)
        restrikes += len(times) - 1
        ends = times[1:] + [e]
        sets = harmonic_sets(tones, root, prev)
        if sets:
            frets, pcs = sets[0]
            prev = max(frets)
            roots += root in pcs
            cid = _pattern_template(part, index, nm, frets, tuple(1 if f >= 0 else -1 for f in frets), False)
            part.regions.append((s, e, cid))
            for t, u in zip(times, ends):
                part.strums.append(Strum(t, u, cid, len(part.regions) - 1, harmonic=True))
            chords += len(times)
            continue
        prev, st = harmonic_singles(tones, root, prev)[0]
        roots += harmonic_pcs(prev, st) == root
        part.notes += [Note(t, u, natural_harmonic(CH.OPEN[st], prev), st, prev, 1, harmonic=True)
                       for t, u in zip(times, ends)]
        singles += len(times)
    part.info = {'capo': 0, 'regions': len(tl), 'chords': chords, 'singles': singles, 'roots': roots,
                 'restrikes': restrikes,
                 'highest_fret': max([n.fret for n in part.notes] + [max(t.frets) for t in part.templates], default=0)}
    return part


# --------------------------------------------------------------------------- rhythm_walk_comp (jazz comping)

COMP_REACH = 5                   # a stab's fretted notes lie within this many frets of the bass note's fret
COMP_BASS_STRINGS = (55, 50, 45, 40)   # the walking note is played on G, D, A, E (high to low, as S2B.assign_frets)


def comp_beats(song):
    """[(time, beat length, bass)] of one pass: every beat of every bar (a quarter, a half in x/2, the dotted quarter of
    a compound meter; a pickup counted from its end), `bass` True on the odd beats the walking note takes: beat 1, and
    beat 3 of a bar of four beats (4/4, 4/2); the others take a chord stab."""
    out = []
    for vm in song.measures:
        pl = pulse_length(vm.ts)
        bl = pl if pl != 1 else Fr(4, vm.ts[1])
        full = Fr(vm.ts[0] * 4, vm.ts[1])
        nb = int(round(full / bl))
        if vm.vidx == 0 and vm.length < full and len(song.measures) > 1:      # a pickup counts from its end
            beats, t, j = [], vm.end - bl, nb - 1
            while t >= vm.start:
                beats.append((t, j))
                t, j = t - bl, j - 1
        else:
            beats = [(vm.start + j * bl, j) for j in range(int(round(vm.length / bl)))]
        out += [(t, bl, j == 0 or j == 2 and nb == 4 and pl == 1) for t, j in beats]
    return sorted(out)


def comp_events(song):
    """[(start, end, kind, value, spec, name)] of the comping part: kind 'bass' with the walking note's pitch on the
    guitar (the bass line an octave up), kind 'stab' with None, per chord region of chord_timeline. The region's first
    event is a walking note, its root (the bass of a slash chord); the bass beats inside it alternate the fifth (the
    chord root of a slash chord) and the root, and the last bass beat before a different bass note is the approach note
    (build_walk's _walk_region on the bass beats only); the other beats are stabs, one pulse long at most."""
    tl = chord_timeline(song, False)
    beats = comp_beats(song)
    out = []
    for i, (s, e, sp, nm) in enumerate(tl):
        pl = pulse_length(song.measure_at(s).ts)
        inner = [(t, b) for t, _bl, b in beats if s + pl / 2 < t < e - pl / 4]
        bass_times = [s] + [t for t, b in inner if b]
        root = _walk_pitch(sp.bass)
        nxt = _walk_pitch(tl[i + 1][2].bass) if i + 1 < len(tl) and tl[i + 1][2].bass != sp.bass else None
        pitches, _spans, _ap = _walk_region(bass_times, e, root, _walk_other(sp, root), nxt)
        kinds = [(s, 'bass')] + [(t, 'bass' if b else 'stab') for t, b in inner]
        bass = iter(pitches)
        for k, (t, kind) in enumerate(kinds):
            end = kinds[k + 1][0] if k + 1 < len(kinds) else e
            if kind == 'stab':
                out.append((t, min(end, t + pl), kind, None, sp, nm))
            else:
                out.append((t, end, kind, next(bass) + 12, sp, nm))
    return out


def comp_dyads(pcs, max_fret=12):
    """The two-tone shapes of the pitch classes `pcs` on two of G-B-E (frets per string, low E first, -1 elsewhere):
    two different tones, the fretted ones within TRIAD_SPAN, open strings only in the open position."""
    out = []
    for pair in itertools.combinations(TRIAD_STRINGS, 2):
        per = [[f for f in range(max_fret + 1) if (CH.OPEN[s] + f) % 12 in pcs] for s in pair]
        for frets in itertools.product(*per):
            if len({(CH.OPEN[s] + f) % 12 for s, f in zip(pair, frets)}) < 2:
                continue
            fretted = [f for f in frets if f > 0]
            if fretted and max(fretted) - min(fretted) > TRIAD_SPAN or 0 in frets and max(frets) > CH.OPEN_POSITION:
                continue
            shape = [-1] * 6
            for s, f in zip(pair, frets):
                shape[s] = f
            out.append(tuple(shape))
    return sorted(out, key=lambda fr: (max(fr), sum(fr), fr))


def in_reach(frets, hand):
    """Whether every fretted note of the shape `frets` lies within COMP_REACH frets of the bass note's fret `hand`."""
    return all(abs(f - hand) <= COMP_REACH for f in frets if f > 0)


def comp_stab(pcs, hand, prev):
    """(shape, tones) of a chord stab of the pitch classes `pcs` while the bass note at fret `hand` sounds: the triad
    shapes (triad_shapes) within reach of the hand (in_reach), the one nearest to the previous stab `prev` (next_triad:
    voice leading); none within reach: the two-tone shapes (comp_dyads) the same way; (None, 0) when neither fits."""
    for shapes, tones in ((triad_shapes(pcs), 3), (comp_dyads(pcs), 2)):
        near = [fr for fr in shapes if in_reach(fr, hand)]
        if near:
            return next_triad(prev, near), tones
    return None, 0


def build_rhythm_walk_comp(song):
    """Rhythm guitar comping to the walking bass line (jazz comping), or None without chord symbols: the walking note
    (comp_events: build_walk's root, fifth and approach note, an octave up on the guitar's E, A, D and G strings, fretted
    by S2B.assign_frets from GUITAR_FRET_CAP up) on beat 1 and 3 of 4/4 (beat 1 of the other meters), a short stab of
    the printed chord on the other beats: its three triad tones on G-B-E in the inversion nearest to the previous stab
    among the shapes within COMP_REACH frets of the bass note just played (comp_stab), two tones where no triad lies
    within reach, triad_fingers for the fingers. No capo (the walking line's pitches are absolute)."""
    if not chord_timeline(song, False):
        return None
    ev = comp_events(song)
    pitches = [v for _s, _e, kind, v, _sp, _nm in ev if kind == 'bass']
    cap = GUITAR_FRET_CAP
    while not all(_playable([p], COMP_BASS_STRINGS, cap) for p in pitches):
        cap += 1
    frets = iter(S2B.assign_frets(pitches, list(COMP_BASS_STRINGS), cap))
    part = Part('rhythm_walk_comp', 6)
    index, prev, hand = {}, None, 0
    stabs, dyads, missing = 0, 0, 0
    for s, e, kind, value, sp, nm in ev:
        if kind == 'bass':
            st, hand = next(frets)
            part.notes.append(Note(s, e, value, 4 - st, hand))
            continue
        shape, tones = comp_stab(triad_pitches(sp), hand, prev)
        if shape is None:
            missing += 1
            continue
        stabs += 1
        dyads += tones == 2
        if tones == 3:
            prev = shape
        fingers, barre = triad_fingers(shape)
        cid = _pattern_template(part, index, nm, shape, fingers, barre)
        part.regions.append((s, e, cid))
        part.strums.append(Strum(s, e, cid, len(part.regions) - 1))
    used = [n.fret for n in part.notes] + [f for t in part.templates for f in t.frets]
    part.info = {'notes': len(part.notes), 'stabs': stabs, 'two_tone_stabs': dyads, 'missing_stabs': missing,
                 'templates': len(part.templates), 'highest_fret': max(used, default=0)}
    return part


# --------------------------------------------------------------------------- rhythm_ska (the skank)

SKA_OFFBEAT_QUARTER = 0.6        # seconds per quarter below which the skank takes every offbeat (100 bpm): tuned on
                                 # the 1.5.0 H recordings, 45 of 151 songs (2 of them compound), the rest backbeat
SKA_STROKE = Fr(1, 4)            # a stroke lasts this share of the beat: the choked skank


def ska_mode(song):
    """'offbeat' when the recording's quarter (song.beat_seconds per pulse_length of the first time signature, so a
    compound meter's dotted-quarter beat is compared per quarter too) is shorter than SKA_OFFBEAT_QUARTER seconds, else
    'backbeat' (also without a known tempo: slow hymns get the backbeat)."""
    bs = getattr(song, 'beat_seconds', None)
    if bs is None:
        return 'backbeat'
    return 'offbeat' if bs / float(pulse_length(song.first_ts)) < SKA_OFFBEAT_QUARTER else 'backbeat'


def _backbeat(j, n):
    """Whether beat `j` (0 = the downbeat) of a bar of `n` beats is a backbeat: the even beats of an even count (4/4:
    2 and 4, 2/2: 2, 6/8 and 12/8 by their pulses: the second / second and fourth), every beat but the first of an odd
    count (3/4: 2 and 3)."""
    return j % 2 == 1 if n % 2 == 0 else j > 0


def ska_strokes(song, mode):
    """[(time, length)] of the skank strokes of one pass, nothing on the beats. The beat is comp_beats' (a quarter, a
    half in x/2, the dotted-quarter pulse of a compound meter; a pickup counted from its end). 'offbeat': the "and" of
    every beat, in a compound meter the two eighths after every pulse (6/8: 2, 3, 5, 6); 'backbeat': the beats of
    _backbeat. A stroke lasts SKA_STROKE of the beat."""
    out = []
    for vm in song.measures:
        pl, bl = pulse_length(vm.ts), _ska_beat(vm.ts)
        nb = int(round(Fr(vm.ts[0] * 4, vm.ts[1]) / bl))
        length = bl * SKA_STROKE
        for t, j in _ska_bar_beats(vm, bl, nb, len(song.measures) > 1):
            if mode == 'backbeat':
                times = [t] if _backbeat(j, nb) else []
            elif pl != 1:
                times = [t + Fr(1, 2), t + 1]
            else:
                times = [t + bl / 2]
            out += [(u, length) for u in times if vm.start <= u < vm.end]
    return sorted(out)


def _ska_bar_beats(vm, bl, nb, several):
    """[(time, index in the bar)] of the beats (length `bl`, `nb` to a full bar) of the bar `vm` (comp_beats' rule: a
    pickup of a song of `several` bars counts from its end)."""
    if vm.vidx == 0 and vm.length < Fr(vm.ts[0] * 4, vm.ts[1]) and several:
        out, t, j = [], vm.end - bl, nb - 1
        while t >= vm.start:
            out.append((t, j))
            t, j = t - bl, j - 1
        return out[::-1]
    return [(vm.start + j * bl, j) for j in range(int(round(vm.length / bl)))]


def build_rhythm_ska(song):
    """The ska skank, or None without chord symbols: per chord region of chord_timeline (the printed chords) its triad
    on G-B-E (triad_shapes, the inversion nearest to the previous one: next_triad, as rhythm_triads and
    rhythm_walk_comp's stabs), struck upwards (Strum.up), short (SKA_STROKE of a beat, no sustain: the choked
    upstroke) and never on the beat: the offbeats at a fast recording tempo, the backbeat at a slow one (ska_mode,
    ska_strokes). The grid is the bar's (a chord change restarts nothing): a stroke plays the chord sounding at its
    time, cut at the chord's end; a region without a stroke of the grid (a quick change on a beat, mostly in the
    backbeat) is not struck - a stroke at its start would fall on the beat -
    unless that leaves the song without any stroke: then every region is struck once at its start (the part is never
    dropped on a song with chords). No capo (movable triads within fret 12). info: `mode`, `strokes`, `chords`
    (regions played), `skipped` (regions without a stroke)."""
    tl = chord_timeline(song, False)
    if not tl:
        return None
    mode = ska_mode(song)
    grid = ska_strokes(song, mode)
    regions = [(s, e, sp, nm, [(t, ln) for t, ln in grid if s <= t < e]) for s, e, sp, nm in tl]
    if not any(times for *_r, times in regions):
        regions = [(s, e, sp, nm, [(s, _ska_beat(song.measure_at(s).ts) * SKA_STROKE)]) for s, e, sp, nm, _t in regions]
    part = Part('rhythm_ska', 6)
    index, prev, skipped = {}, None, 0
    for s, e, sp, nm, times in regions:
        shapes = triad_shapes(triad_pitches(sp))
        if not shapes or not times:
            skipped += bool(shapes)
            continue
        frets = prev = next_triad(prev, shapes)
        fingers, barre = triad_fingers(frets)
        cid = _pattern_template(part, index, nm, frets, fingers, barre)
        part.regions.append((s, e, cid))
        part.strums += [Strum(t, min(t + ln, e), cid, len(part.regions) - 1, up=True) for t, ln in times]
    part.info = {'mode': mode, 'strokes': len(part.strums), 'chords': len(part.regions), 'skipped': skipped}
    return part


def _ska_beat(ts):
    """The beat of the time signature `ts` in quarters (comp_beats'): the pulse, a half in x/2."""
    pl = pulse_length(ts)
    return pl if pl != 1 else Fr(4, ts[1])


# --------------------------------------------------------------------------- rhythm_funk (chicken scratch)

# The one-bar patterns: one cell per beat (a quarter in a simple meter, cycled for other bar lengths as SLAP_GROOVE;
# the dotted quarter of a compound one), one symbol per stroke of the grid (a sixteenth, an eighth in the 'eighths'
# mode): S a short accented chord stab, x a scratch (fret-hand mute), . the hand moves without striking. Stabs on a few
# syncopated strokes, the one always (4/4 plain: 1, the "and" of 2, the "e" of 3); 'busy' (the second half of a section
# and a chorus, section_halves) adds stabs and fills the gaps.
FUNK_PATTERNS = {
    'sixteenths': {
        'plain': {'simple': {4: ('Sx.x', 'xxSx', 'xS.x', 'x.xx'), 3: ('Sx.x', 'xxSx', 'xS.x'), 2: ('Sx.x', 'xxSx')},
                  'compound': ('S.xx.x', 'xxS.xx')},
        'busy': {'simple': {4: ('Sxxx', 'xxSx', 'xSxS', 'xxSx'), 3: ('Sxxx', 'xxSx', 'xSxS'), 2: ('Sxxx', 'xSxS')},
                 'compound': ('SxxSxx', 'xxSx.S')},
    },
    'eighths': {
        'plain': {'simple': {4: ('Sx', 'xS', 'x.', 'xx'), 3: ('Sx', 'xS', 'x.'), 2: ('Sx', 'x.')},
                  'compound': ('Sxx', 'xS.')},
        'busy': {'simple': {4: ('Sx', 'xS', 'xS', 'xx'), 3: ('Sx', 'xS', 'xS'), 2: ('Sx', 'xS')},
                 'compound': ('Sxx', 'SxS')},
    },
}
FUNK_SEVENTH_STRINGS = (2, 3, 4, 5)      # D, G, B, E: the four tones of a printed seventh chord


def funk_step(mode):
    """The stroke grid of the mode in quarters: a sixteenth, or an eighth where sixteenths are too fast."""
    return Fr(1, 4) if mode == 'sixteenths' else Fr(1, 2)


def funk_symbol(song, mode, kind, t):
    """The FUNK_PATTERNS[mode][kind] symbol of the stroke at `t` (counted in its bar, a pickup from its end), and
    whether the stroke is an up stroke (the odd strokes of the grid: the hand moves down and up all the time)."""
    off, full, _nb = _bar_offset(song, t)
    step = funk_step(mode)
    slot = int(off / step)
    compound = pulse_length(song.measure_at(t).ts) == Fr(3, 2)
    size = int((Fr(3, 2) if compound else Fr(1)) / step)
    table = FUNK_PATTERNS[mode][kind]
    if compound:
        cells = table['compound']
    else:
        cells = table['simple'].get(int(full) if full.denominator == 1 else 0, table['simple'][4])
    return cells[(slot // size) % len(cells)][slot % size], slot % 2 == 1


def funk_grid(song):
    """[(time, mode, kind)] of every stroke of one pass: per measure the grid of its mode ('sixteenths' where
    sixteenths_fit, else 'eighths') from its start (a pickup from its end), the kind of section_halves."""
    out = []
    for vm, kind in zip(song.measures, section_halves(song)):
        mode = 'sixteenths' if sixteenths_fit(song, vm.start) else 'eighths'
        step = funk_step(mode)
        if vm.vidx == 0 and vm.length < Fr(vm.ts[0] * 4, vm.ts[1]) and len(song.measures) > 1:
            times, t = [], vm.end - step
            while t >= vm.start:
                times.append(t)
                t -= step
        else:
            times = [vm.start + k * step for k in range(int(vm.length / step))]
        out += [(t, mode, kind) for t in times]
    return sorted(out)


def funk_shape(sp, prev):
    """(frets, seventh) of the printed chord `sp` on the top strings, the shape nearest to the previous one `prev`
    (next_triad: voice leading): a printed seventh chord its four tones on D-G-B-E where they fit in one position,
    else (and every other chord) the triad on G-B-E (triad_pitches: no colour tones, the choir sings the printed
    harmony); None without a shape."""
    tones = triad_pitches(sp)
    _minor, ivs = CH.parse_suffix(sp.quality)
    sevenths = {(sp.root + i) % 12 for i, role in ivs.items() if role == 'seventh'} - set(tones)
    if len(sevenths) == 1:
        shapes = triad_shapes(tones | sevenths, strings=FUNK_SEVENTH_STRINGS)   # four notes: triad_fingers fits them
        if shapes:
            return next_triad(prev, shapes), True
    shapes = triad_shapes(tones)
    return (next_triad(prev, shapes), False) if shapes else (None, False)


def build_rhythm_funk(song):
    """The funk chicken scratch, or None without chord symbols: per chord region of chord_timeline the printed chord as
    a short shape on the top strings (funk_shape: the triad on G-B-E, a printed seventh's four tones on D-G-B-E, the
    inversion nearest to the previous one), played in a one-bar stroke pattern (FUNK_PATTERNS per meter: 'plain' in the
    first half of a section, 'busy' in its second half and in a chorus) on a sixteenth grid - an eighth grid where the
    recording's sixteenth is shorter than FUNK_MIN_SIXTEENTH (sixteenths_fit) - the down and up strokes alternating
    (Strum.up on the odd ones), short accented stabs on the pattern's S, scratches (Strum.mute: the fretting hand damps
    the shape) on its x, nothing on its '.'. A new chord is stabbed on its first stroke of the grid (also the hand
    shape's first chord: DLC Builder strips the notes of a muted chord that starts a hand shape); a region without a
    stroke of the grid is skipped. Every stroke lasts one stroke of the grid at most (no sustain). No capo (movable
    shapes within fret 12). info: `mode` ('sixteenths', 'eighths', 'mixed' when the meters differ), `patterns` (bars
    per kind), `stabs`, `scratches`, `chords` (regions played), `sevenths` (of them four-note sevenths), `skipped`."""
    tl = chord_timeline(song, False)
    if not tl:
        return None
    grid = funk_grid(song)
    part = Part('rhythm_funk', 6)
    index, prev, stabs, scratches, sevenths, skipped = {}, None, 0, 0, 0, 0
    for s, e, sp, nm in tl:
        strokes = [(t, mode, kind) for t, mode, kind in grid if s <= t < e]
        frets, seventh = funk_shape(sp, prev)
        if frets is None or not strokes:
            skipped += 1
            continue
        prev = frets
        sevenths += seventh
        fingers, barre = triad_fingers(frets)
        cid = _pattern_template(part, index, nm, frets, fingers, barre)
        part.regions.append((s, e, cid))
        for k, (t, mode, kind) in enumerate(strokes):
            sym, up = funk_symbol(song, mode, kind, t)
            if k == 0:
                sym = 'S'
            if sym == '.':
                continue
            end = min(t + funk_step(mode), e)
            part.strums.append(Strum(t, end, cid, len(part.regions) - 1, accent=sym == 'S', up=up, mute=sym == 'x'))
            stabs += sym == 'S'
            scratches += sym == 'x'
    modes = {'sixteenths' if sixteenths_fit(song, vm.start) else 'eighths' for vm in song.measures}
    kinds = section_halves(song)
    part.info = {'mode': modes.pop() if len(modes) == 1 else 'mixed',
                 'patterns': {k: kinds.count(k) for k in ('plain', 'busy')}, 'stabs': stabs, 'scratches': scratches,
                 'chords': len(part.regions), 'sevenths': sevenths, 'skipped': skipped}
    return part


# --------------------------------------------------------------------------- rhythm_voices (inner voices)

def _sounding(line, t):
    """The pitch of the voice `line` ([(start, end, midi)]) sounding at `t` and the end of that note, or None."""
    return next(((m, e) for s, e, m in line if s <= t < e), None)


def voice_events(lines, names=('alto', 'tenor')):
    """[(start, end, pitches)] of the voices `names` of `lines` (innervoices.voice_lines): an event at every onset of
    any of them, its pitches the distinct ones sounding there (high to low; a unison or a lone voice is one pitch); it
    lasts until the next event or until all the voices are silent."""
    voices = [lines[k] for k in names]
    times = sorted({s for line in voices for s, _e, _m in line})
    out = []
    for k, t in enumerate(times):
        sounding = [x for x in (_sounding(line, t) for line in voices) if x]
        end = max(e for _m, e in sounding)
        if k + 1 < len(times):
            end = min(end, times[k + 1])
        out.append((t, end, tuple(sorted({m for m, _e in sounding}, reverse=True))))
    return out


def _chord_at(tl, t):
    """The printed chord name sounding at `t` in the chord timeline `tl`, None where there is none."""
    return next((nm for s, e, _sp, nm in tl if s <= t < e), None)


def _voices_name(tl, t, pitches):
    """Template name of a voice shape: the printed chord sounding there, else its note names low to high."""
    return _chord_at(tl, t) or '-'.join(CH.NAMES[p % 12] for p in sorted(pitches))


def hymn_voice_lines(song):
    """{'alto', 'tenor', 'bass'} -> [(start, end, midi)] of a lead sheet: the inner voices of hymnvoices.lines between
    the melody and the hymn bass (hymn_bass), the bass that hymn bass at its written pitch (E2-F#3; bass_voice_events
    lifts a note below the guitar's low E itself). None for a four-part song (innervoices.voice_lines has its voices)."""
    if not song.is_lead_sheet:
        return None
    bass = hymn_bass(song)
    chords = [(s, e, sp) for s, e, sp, _ in chord_timeline(song, False)]
    melody = [tuple(m) for m in melody_events(song)]
    inner = HV.lines(melody, chords, song.measures, song.length, bass)
    return {'alto': inner['alto'], 'tenor': inner['tenor'], 'bass': bass}


def _voice_lines(song):
    """(lines, generated) of the voice arrangements: the printed voices of a four-part song (innervoices.voice_lines,
    generated False), the generated ones of a lead sheet (hymn_voice_lines, generated True)."""
    lines = IV.voice_lines(song)
    return (lines, False) if lines is not None else (hymn_voice_lines(song), True)


def _mark_generated(part, generated):
    """part.info['generated'] = True on a lead sheet; a four-part song's info stays without the key."""
    if generated:
        part.info['generated'] = True
    return part


def build_rhythm_voices(song, max_fret=12):
    """Rhythm guitar playing the alto and tenor voices of the score as written (innervoices.voice_lines): at every
    onset of either voice the sounding pitches of both (voice_events) are struck as a two-note shape held until the
    next onset, or as a single note where only one pitch sounds (a lone voice or a unison; Rocksmith has no one-note
    chord). The frets come from innervoices.finger_shapes (least hand movement, no capo); an event whose two notes have
    no shape keeps only its higher note (counted in info['dropped_notes'], as is a lone note that cannot be played).
    Each shape is a template named after the printed chord sounding there (the note names where there is none); a
    shape repeated without a gap stays one region (hand shape). A lead sheet (no printed inner voices) plays the alto
    and tenor generated from its melody and chord symbols (hymn_voice_lines; info['generated'] = True)."""
    lines, generated = _voice_lines(song)
    return _mark_generated(_voices_part('rhythm_voices', song, voice_events(lines), max_fret), generated)


def _silent_from(voices, t, end):
    """The first moment in [t, end) at which none of the `voices` sounds (`end` when they never all rest there)."""
    points = sorted({x for line in voices for s, e, _m in line for x in (s, e) if t < x < end})
    return next((x for x in points if not any(_sounding(line, x) for line in voices)), end)


def beat_voice_events(song, lines, names=('alto', 'tenor')):
    """[(start, end, pitches)] of the voices `names` sampled on every beat (beat_times) and at every chord change
    (chord_timeline): the pitches sounding at that moment (high to low, as voice_events), none where all the voices
    rest. An event lasts until the next sampling time or until all the voices fall silent; one whose pitches equal the
    previous event's (with no gap between them) is held, i.e. merged into it, except on the first beat of a bar, where
    the shape is struck again. The notes between the sampling times are left out."""
    voices = [lines[k] for k in names]
    bars = {vm.start for vm in song.measures}
    times = sorted(set(beat_times(song)) | {s for s, _e, _sp, _nm in chord_timeline(song, False)})
    times = [t for t in times if t < song.length]
    out = []
    for k, t in enumerate(times):
        sounding = [x for x in (_sounding(line, t) for line in voices) if x]
        if not sounding:
            continue
        end = _silent_from(voices, t, times[k + 1] if k + 1 < len(times) else song.length)
        pitches = tuple(sorted({m for m, _e in sounding}, reverse=True))
        if out and out[-1][1] == t and out[-1][2] == pitches and t not in bars:
            out[-1] = (out[-1][0], end, pitches)
        else:
            out.append((t, end, pitches))
    return out


def build_rhythm_voices_simple(song, max_fret=12):
    """Rhythm guitar playing the alto and tenor voices simplified (beat_voice_events): one shape per beat or chord
    change, held while it stays the same (struck again on the first beat of a bar); the passing notes between are left
    out. Frets, templates, notes and info as build_rhythm_voices; a lead sheet plays its generated voices
    (hymn_voice_lines, info['generated'] = True)."""
    lines, generated = _voice_lines(song)
    part = _voices_part('rhythm_voices_simple', song, beat_voice_events(song, lines), max_fret)
    return _mark_generated(part, generated)


LOW_E = IV.GUITAR_TUNING[0]                             # the lowest sounding pitch of the guitar (MIDI 40)


def bass_voice_events(lines, max_fret=12):
    """[(start, end, pitches)] of the alto, tenor and bass voices (voice_events), the bass at its sounding pitch (a
    note below the low E an octave higher), and the counts (moved, dropped): an event of three distinct pitches that no
    hand shape can hold (innervoices.shape_candidates) gets its bass an octave higher where it then stays below the
    other voices (moved), else loses the bass (dropped)."""
    bass = [(s, e, m + 12 * max(0, -(-(LOW_E - m) // 12))) for s, e, m in lines['bass']]   # up whole octaves to >= 40
    events = voice_events(dict(lines, bass=bass), names=('alto', 'tenor', 'bass'))
    out, moved, dropped = [], 0, 0
    for s, e, pitches in events:
        low = _sounding(bass, s)
        if len(pitches) == 3 and low and low[0] == pitches[-1] and not IV.shape_candidates(pitches, max_fret):
            upper = pitches[:-1]
            if low[0] + 12 < upper[-1] and IV.shape_candidates(upper + (low[0] + 12,), max_fret):
                pitches, moved = upper + (low[0] + 12,), moved + 1
            else:
                pitches, dropped = upper, dropped + 1
        out.append((s, e, pitches))
    return out, moved, dropped


def build_rhythm_voices_bass(song, max_fret=12):
    """Rhythm guitar playing the alto, tenor and bass voices of the score as written (bass_voice_events): the bass on
    the low strings, the two inner voices above it, an event at every onset of any of the three. Where the three notes
    cannot be held by one hand the bass moves up an octave (info['bass_moved']) or is left out (info['bass_dropped']).
    Frets, templates, notes and the other info as build_rhythm_voices. A lead sheet plays its generated alto and
    tenor over its hymn bass (hymn_voice_lines, info['generated'] = True)."""
    lines, generated = _voice_lines(song)
    events, moved, dropped = bass_voice_events(lines, max_fret)
    part = _voices_part('rhythm_voices_bass', song, events, max_fret)
    part.info.update(bass_moved=moved, bass_dropped=dropped)
    return _mark_generated(part, generated)


def _voices_part(key, song, events, max_fret):
    """The Part `key` of the voice events [(start, end, pitches)]: a two-note shape is a strum of a template (named by
    _voices_name, a shape repeated without a gap extends its region), one pitch a Note; the frets from
    innervoices.finger_shapes, an unplayable pair keeps its higher note (counted in info['dropped_notes'])."""
    part = Part(key, 6, sustain=True)
    shapes = IV.finger_shapes([p for _s, _e, p in events], max_fret)
    dropped = 0
    if any(f is None for f in shapes):                  # keep the higher note of an unplayable pair, search again
        dropped = sum(len(p) - 1 for f, (_s, _e, p) in zip(shapes, events) if f is None)
        events = [(s, e, p[:1]) if f is None else (s, e, p) for f, (s, e, p) in zip(shapes, events)]
        shapes = IV.finger_shapes([p for _s, _e, p in events], max_fret)
    tl = chord_timeline(song, False) if events else []
    index = {}
    for (s, e, pitches), frets in zip(events, shapes):
        if frets is None:
            dropped += len(pitches)
            continue
        fingers, barre = IV.shape_fingers(frets)
        if len(pitches) == 1:
            string = next(i for i, f in enumerate(frets) if f >= 0)
            part.notes.append(Note(s, e, pitches[0], string, frets[string], fingers[string]))
            continue
        cid = _pattern_template(part, index, _voices_name(tl, s, pitches), frets, fingers, barre)
        if part.regions and part.regions[-1][1] == s and part.regions[-1][2] == cid:
            part.regions[-1] = (part.regions[-1][0], e, cid)
        else:
            part.regions.append((s, e, cid))
        part.strums.append(Strum(s, e, cid, len(part.regions) - 1))
    played = [f for f in shapes if f is not None]
    part.info = {'capo': 0, 'events': len(events), 'templates': len(part.templates),
                 'highest_fret': max((max(f) for f in played), default=0), 'dropped_notes': dropped}
    return part


# --------------------------------------------------------------------------- intro text (shown as lyrics)

def package_file(n, stem, folder, ext):
    """Name of a per-package file of a song (vocals, cover): the package whose folder is '' (the song folder itself)
    has none, every other one its folder name as suffix, e.g. 007_vocals.xml, 007_vocals_green.xml."""
    return f'{n:03d}_{stem}{"_" + folder if folder else ""}.{ext}'


def vocals_file(n, folder):
    """Name of the vocals XML of the package with the folder `folder` (the intro text differs per package)."""
    return package_file(n, 'vocals', folder, 'xml')


# The instrument word of the intro lines per edition. The first arrangement of an instrument in a package has the plain
# word ("Basszus: ..."), the second one the word with its number ("Basszus2: ..."), whatever the registry's own line
# says (its "Bonus rhythm:" / "Bonus bass:" prefix is replaced): the number is shorter than "Bonus" and follows the
# slot the arrangement really has in the package.
INTRO_WORDS = {'lead': {'H': 'Lead', 'E': 'Lead', 'X': 'Lead'},
               'rhythm': {'H': 'Ritmus', 'E': 'Rhythm', 'X': 'Rhythmus'},
               'bass': {'H': 'Basszus', 'E': 'Bass', 'X': 'Bass'}}


def _intro_line(inst, index, lang, line):
    """The registry's intro line of a variant with the prefix of its place in the package: index 0 the instrument's
    word, a later one the word and its number, e.g. ('bass', 1, 'H', 'Bonus bass: írott oktáv') -> 'Basszus2: írott
    oktáv'. A line without a prefix stays as it is."""
    if ': ' not in line:
        return line
    word = INTRO_WORDS[inst][lang]
    return f'{word}{index + 1 if index else ""}: {line.split(": ", 1)[1]}'


def _variant_intro(inst, index, entry, lang, details, tones, seen):
    """One line of intro_lines for the slot entry `entry`; adds its variant to `seen`."""
    k, tone = entry['variant'], tones.get(entry['tone'], {})
    words = [_intro_line(inst, index, lang, VR.VARIANTS[k].intro[lang]), *([details[k]] if k in details else [])]
    if k in seen:
        label = tone.get('label', {}).get(lang)
        words += [f'({label})'] if label else []
    seen.add(k)
    return ' '.join([*words, *(['/', tone['style']] if tone.get('style') else [])])


def intro_lines(package, slots, lang='H', details=None, tones=None):
    """The lines of the intro text of a package: its heading, then what its arrangements are (the registry's line of
    every variant of `slots`, {instrument: [main, bonus]} slot entries as packages.resolve gives it), in the language
    of the edition (H, E, X). The prefix tells the instrument and the place: "Basszus:" for the main arrangement,
    "Basszus2:" for the second one (_intro_line). `details` {variant key: text} adds a song's own detail to a line
    (rhythm_pattern's strum pattern, its part's info['intro']). An entry whose variant already stands earlier in the
    package tells its tone apart with the tone's `label` of the edition in parentheses, e.g. "Lead2: dallam (12 húros)".
    Every line ends with the musical style of its tone (the tone's `style`, the same English genre name in every
    edition) after a slash, so the player knows how the arrangement sounds before it starts, e.g. "Basszus: dallam
    szólóban / 60s soul pop" (not a dash: a lyric word ending in '-' is joined to the next one); a tone without a style
    adds nothing. `tones` is the tone catalogue (default: the built-in one)."""
    details = details or {}
    tones = PK.default()['tones'] if tones is None else tones
    lines, seen = [package['heading'][lang]], set()
    for inst in VR.INSTRUMENTS:
        for index, e in enumerate(slots[inst]):
            lines.append(_variant_intro(inst, index, e, lang, details, tones, seen))
    return lines


# --------------------------------------------------------------------------- vocals

_TABLE = str.maketrans({'ő': 'ö', 'ű': 'ü', 'Ő': 'Ö', 'Ű': 'Ü', 'Í': 'I', '„': '"', '”': '"', '“': '"', '’': "'",
                        '‘': "'", '–': '-', '—': '-', '…': '...',
                        # the English songbook PDF's text layer uses standard typographic ligatures for these
                        # letter pairs (e.g. "re-ﬂect-ing"); none are in Latin-1, so without expanding them
                        # first every one would otherwise fall through to the generic '?' replacement below,
                        # corrupting the word (confirmed: song 29 "reflecting" -> "re?ecting" in the PDF's own
                        # raw text, U+FB02).
                        'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', 'ﬆ': 'st'})


def rs_text(t):
    """Text for the Rocksmith font: Latin-1 only (long o / u become short ones; capital Í is missing from
    the font too, unlike lowercase í, so it loses its accent)."""
    t = t.translate(_TABLE)
    return ''.join(c if ord(c) < 256 else '?' for c in t)


def paragraph_breaks(lines, verse, has_repeat):
    """(starts, blank_before) of the vocals of one verse segment from the paragraph-notes lines (see
    tools/jwpub_paragraph_notes.py): `starts` are the sorted score positions where a jwpub (meps) paragraph begins,
    so every paragraph becomes one Rocksmith lyric line; `blank_before` are those of them that get an empty line
    before them: a new verse (a song with repeat signs is one segment holding every verse) and a section after a
    label paragraph like '(REFRÉN)' - the label is not sung, so it has no line of its own and shows as a gap in
    the paragraph ids. Unmatched paragraphs (no q0) are left out: their syllables join the previous line."""
    own = [ln for ln in lines if ln.get('q0') is not None and (has_repeat or ln['verse'] == verse)]
    starts, blank = [], set()
    for prev, ln in zip([None, *own], own):
        starts.append(ln['q0'])
        if prev is not None and (ln['verse'] != prev['verse'] or ln['mepsParagraphId'] - prev['mepsParagraphId'] > 1):
            blank.add(ln['q0'])
    return sorted(starts), blank


def add_gap_lines(items, blank_at, empty, max_q=2.0):
    """Insert an empty lyric line (`empty`) before the first syllable at each position of `blank_at` (performance
    positions, quarters) that follows another syllable: Rocksmith shows the next line under the current one, so the
    empty line separates the blocks. It starts halfway between the previous syllable and the next one, at most
    `max_q` quarters before the next; the previous syllable is cut where it starts. items: sorted [(start, end, text)]."""
    out = list(items)
    for p in sorted(blank_at, reverse=True):
        k = next((i for i, it in enumerate(out) if it[0] >= p - 1e-6), None)
        if not k:
            continue
        s0, e0, t0 = out[k - 1]
        nxt = out[k][0]
        g = max((s0 + nxt) / 2, nxt - max_q)
        out[k - 1] = (s0, min(e0, g), t0)
        out.insert(k, (g, nxt, empty))
    return out


def vocals_for_verse(song, verse, starts=None):
    """[(start, end, lyric)] of one pass: Rocksmith syllable notation ('-' joins to the next syllable,
    '+' ends a text line). Times are on the virtual timeline. starts: the score positions where a text line
    begins (paragraph_breaks); without it a line is a printed line of the score."""
    lv = song.line_verses()
    line_of = song.line_of if starts is None else (lambda q: bisect.bisect_right(starts, float(q)))
    out = []
    for ev in sorted(song.rh_events, key=lambda e: e.start):
        syl = song.verse_text(ev, verse, lv)
        if not syl:
            continue
        text, kind = syl
        text = rs_text(text.strip())
        if not text:
            continue
        text = text.rstrip('-')
        if kind in ('begin', 'middle'):
            text += '-'
        out.append([ev.start, ev.end, text, line_of(ev.start)])
    # end of a printed line: the last syllable of every line gets '+'
    last = {}
    for i, o in enumerate(out):
        last[o[3]] = i
    for i in last.values():
        o = out[i]
        o[2] = o[2].rstrip('-') + '+'
    for i in range(len(out) - 1):                         # a syllable ends where the next one starts
        out[i][1] = min(out[i][1], out[i + 1][0])
    return [(s, e, t) for s, e, t, _ in out]
