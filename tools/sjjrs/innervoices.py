"""The voices of a four-part score as separate note lines (alto, tenor and bass), for the rhythm arrangements that play
the harmony the book writes.

The songs 1-151 print four voices on two staves: soprano and alto on the right hand, tenor and bass on the left. The
extractor does not keep the voices apart reliably (`Ev.voice` is numbered per measure by music21, and two voices with
the same rhythm are one `Ev` with several pitches), so the voices are read off the sounding pitches instead:

- The time points are every start and end of an `Ev` of either staff. At each of them the sounding pitches of a staff
  (its `Ev`s with `start <= t < end`) sorted high to low give its two voices: right hand = soprano, alto; left hand =
  tenor, bass.
- A staff with one distinct sounding pitch has its two voices in unison (alto = soprano, tenor = bass).
- A divided chord (three or more distinct pitches on a staff): the alto is the second highest pitch of the right hand,
  the tenor the highest and the bass the lowest of the left hand.
- A voice gets a new note at `t` when its pitch changes there or an `Ev` holding its pitch starts at `t` (a repeated
  note is played again; a voice held through another voice's onsets is not). A note ends where the next note of its
  voice starts or where its staff falls silent (a rest of the whole staff).

`voice_lines(song)` returns `{'alto': [...], 'tenor': [...], 'bass': [...]}`, each a list of `(start, end, midi)`
notes in time order without overlaps, or `None` for a lead sheet (no inner voices; the voice arrangements play
the ones `arrange.hymn_voice_lines` generates from its melody and chord symbols there, `hymnvoices`). It only reads a `score.SongScore`
(`is_lead_sheet`, `rh_events`, `lh_events`) and imports no other module of the package; `arrange` imports this one.

The shapes of two or three voices are fingered at their sounding pitch on a standard-tuned guitar without capo:
`shape_candidates` lists every playable assignment of the pitches to strings (low to high, frets within SPAN),
`finger_shapes` picks one per event with the least hand movement (Viterbi over the positions), and `shape_fingers`
gives the fingers and barre flag of a shape.
"""
from itertools import combinations


def _staff_pitch(sounding, t, pick):
    """(midi, restart) of one voice at `t`: `pick` chooses the pitch from the distinct sounding pitches sorted high to
    low; `restart` is true when an event holding that pitch starts at `t`."""
    pitches = sorted({p for e in sounding for p in e.pitches}, reverse=True)
    midi = pick(pitches)
    return midi, any(e.start == t and midi in e.pitches for e in sounding)


def _second(pitches):
    return pitches[1] if len(pitches) > 1 else pitches[0]


def _highest(pitches):
    return pitches[0]


def _lowest(pitches):
    return pitches[-1]


def _line(events, times, pick):
    """The notes of one voice of a staff over the time points `times` (sorted)."""
    notes = []
    cur = None                                   # [start, midi] of the open note
    for t in times:
        sounding = [e for e in events if e.start <= t < e.end]
        if not sounding:
            if cur is not None:
                notes.append((cur[0], t, cur[1]))
                cur = None
            continue
        midi, restart = _staff_pitch(sounding, t, pick)
        if cur is not None and (midi != cur[1] or restart):
            notes.append((cur[0], t, cur[1]))
            cur = None
        if cur is None:
            cur = [t, midi]
    return notes                                 # the last time point ends every event, so no note is left open


def voice_lines(song):
    """{'alto', 'tenor', 'bass'} -> [(start, end, midi)] of a four-part song, None for a lead sheet (see the module
    docstring for the rules)."""
    if song.is_lead_sheet:
        return None
    rh, lh = list(song.rh_events), list(song.lh_events)
    times = sorted({t for e in rh + lh for t in (e.start, e.end)})
    return {'alto': _line(rh, times, _second),
            'tenor': _line(lh, times, _highest),
            'bass': _line(lh, times, _lowest)}


# --- fingering the voice shapes on the guitar -------------------------------------------------------------------------

GUITAR_TUNING = (40, 45, 50, 55, 59, 64)          # standard tuning, low E first (MIDI); the shapes are played without capo
SPAN = 4                                           # frets one hand position covers (one finger per fret): the fretted
                                                   # notes of a shape lie within SPAN consecutive frets
HIGH_POSITION_COST = 0.1                           # per fret of the position, against one per fret of hand movement


def shape_candidates(pitches, max_fret=12, tuning=GUITAR_TUNING):
    """Every frets tuple (per string, low E first, -1 = not played) that plays the distinct `pitches` at their sounding
    pitch: a lower pitch on a lower string, each on its own string (strings between may stay unplayed), frets
    0..max_fret, the fretted notes within SPAN frets. A unison (one distinct pitch) is a one-string shape."""
    ps = sorted(set(pitches))
    out = []
    if not ps:
        return out
    for strings in combinations(range(len(tuning)), len(ps)):
        frets = [p - tuning[s] for p, s in zip(ps, strings)]
        if not all(0 <= f <= max_fret for f in frets):
            continue
        fretted = [f for f in frets if f > 0]
        if fretted and max(fretted) - min(fretted) >= SPAN:
            continue
        shape = [-1] * len(tuning)
        for s, f in zip(strings, frets):
            shape[s] = f
        out.append(tuple(shape))
    return out


def _position(frets):
    """The lowest fretted fret of a shape, None for an all-open one."""
    fretted = [f for f in frets if f > 0]
    return min(fretted) if fretted else None


def _step(own, static, key, cost, possum):
    """(new position, value) of moving from the previous state `key` (None before the first event) to a shape whose
    position is `own`; the value is (cost, sum of positions, key)."""
    ppos = None if key is None else key[1]
    pos = ppos if own is None else own
    move = 0 if ppos is None or own is None else abs(own - ppos)
    return pos, (cost + move + static, possum + (own or 0), key)


def _next_states(candidates, states):
    """The Viterbi states after one event: {(shape, position): (cost, sum of positions, previous state key)} for the
    `candidates` shapes, from the previous `states` (None before the first event)."""
    nxt = {}
    prevs = [(None, (0.0, 0))] if states is None else list(states.items())
    for c in candidates:
        own = _position(c)
        static = HIGH_POSITION_COST * (own or 0)
        for key, (cost, possum, *_) in prevs:
            pos, val = _step(own, static, key, cost, possum)
            skey = (c, pos)
            if skey not in nxt or val[:2] < nxt[skey][:2]:
                nxt[skey] = val
    return nxt


def finger_shapes(events, max_fret=12):
    """One frets tuple per pitch tuple of `events` (None for one with no candidate), chosen by a Viterbi search that
    minimises the hand movement (the change of the position, the lowest fretted fret, as in `score2bass.assign_frets`;
    an all-open shape keeps the previous position) plus HIGH_POSITION_COST per fret of the position. Ties go to the
    lower position. An event with no candidate is skipped: the search goes on from the shape before it."""
    return finger_layers([shape_candidates(p, max_fret) for p in events])


def finger_layers(layers):
    """finger_shapes' search over given candidate lists: one frets tuple per layer of shape candidates (None for an
    empty layer), the least hand movement plus HIGH_POSITION_COST per fret of the position."""
    live = [i for i, layer in enumerate(layers) if layer]
    # a state is (shape, position the hand is in after it); its value (cost, sum of positions, back pointer) - the sum
    # of positions breaks ties towards the lower position
    states = None
    history = []
    for i in live:
        states = _next_states(layers[i], states)
        history.append(states)
    out = [None] * len(layers)
    if history:
        _backtrack(out, live, history)
    return out


def _backtrack(out, live, history):
    """Fills `out[i]` for the `live` event indexes with the shapes of the best path through `history`."""
    key = min(history[-1], key=lambda k: (history[-1][k][:2], k[1] or 0, k[0]))
    for i, layer in zip(reversed(live), reversed(history)):
        out[i] = key[0]
        key = layer[key][2]


def shape_fingers(frets):
    """(fingers, barre) of a shape: one finger per fret from the lowest fretted fret (index finger = 1). The index
    finger barres the strings at the lowest fret only when there are two or more and they are adjacent (every string
    between them is fretted at that fret: no barre across an open or unplayed string, which DLC Builder rejects as
    BarreOverOpenStrings); otherwise every fretted note takes its own finger, never below the one of a lower fret or an
    earlier string at the same fret (the rules of `arrange.triad_fingers`, kept here so arrange may import it)."""
    fretted = sorted((f, i) for i, f in enumerate(frets) if f > 0)
    out = [-1] * len(frets)
    if not fretted:
        return tuple(out), False
    lo = fretted[0][0]
    low = [i for f, i in fretted if f == lo]
    barre = len(low) >= 2 and all(frets[i] == lo for i in range(min(low), max(low) + 1))
    want = []
    last = 0
    for f, i in fretted:
        last = 1 if barre and f == lo else max(f - lo + 1, last + 1)
        want.append(last)
    for k in range(len(want) - 1, -1, -1):        # more fingers wanted than four: squeeze down, keeping them distinct
        if k == len(want) - 1:
            cap = 4
        elif barre and want[k] == want[k + 1]:
            cap = want[k + 1]
        else:
            cap = want[k + 1] - 1
        want[k] = max(1, min(want[k], cap))
    for (f, i), w in zip(fretted, want):
        out[i] = w
    return tuple(out), barre
