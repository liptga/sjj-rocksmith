"""The `bass_stem` variant's line: the rhythm of the recording's bass (its Demucs stem, tools/bass_stem.py) per bar,
on the pitches of a score-based bass line, snapped to the chord tones.

Two steps, both pure (no file access):

* `virtual_grid` turns the stem's points (one per beat and half beat of the tapped grid, in recording time) into one
  value per beat / half beat of the score's single pass: a verse is played several times in the recording, so every
  virtual point collects the points of all its unmuted segments; the onset strength is their median (one verse played
  differently does not decide the rhythm), the pitch class the most common voiced one (octave errors of the low pitch
  tracking do not matter for a pitch class).
* `line` sets the rhythm: per bar the beats and half beats on which the stem plays (onset strength at least
  BEAT_PLAYED / HALF_PLAYED), plus every chord change; a bar in which the stem plays nothing keeps the source line's own
  onsets (`_bar_onsets` takes these fallback onsets from its caller: arrange.arp_stem_events passes the plain
  arpeggio's). The pitches come from the source line (the hymn bass on a lead sheet and on a four-part song whose printed bass folds too often below the low E, else the printed bass):
  an onset that is also one of the source keeps its pitch; a new onset inside a held source note takes the stem's pitch
  class when that is a chord tone (or a semitone from one, snapped to it), else the source pitch snapped to the nearest
  chord tone, in the octave nearest the source note. The source's rests stay rests.
"""
import statistics
from collections import Counter

BEAT_PLAYED = 0.3        # median relative onset strength from which the stem plays on a beat ...
HALF_PLAYED = 0.5        # ... and on a half beat: a ringing separated bass gives weaker but frequent half-beat bumps
SNAP_REACH = 1           # semitones: a stem pitch class this close to a chord tone is taken as that chord tone


def _beat_index(beat_pos):
    """{rounded performance position: index} of the beat grid (Timeline.beat_positions)."""
    return {round(p, 6): k for k, p in enumerate(beat_pos)}


def virtual_grid(beats, segments, beat_pos, points):
    """{virtual time: {'onset', 'pc', 'half'}} of every beat (and the half beat after it) of `beats` [(virtual beat time,
    pulse length)] that an unmuted segment plays and the stem has a point for. `segments` are the plan's (a, b, pos,
    muted), `beat_pos` the performance position of every beat of the grid the stem `points` were analysed on
    (bass_stem.song_beats: dicts with beat, half, onset, midi)."""
    by_key = {(p['beat'], p['half']): p for p in points}
    index = _beat_index(beat_pos)
    found = {}
    for q, pl in beats:
        for seg in segments:
            if seg.muted or not seg.a <= q < seg.b:
                continue
            k = index.get(round(seg.pos + float(q - seg.a), 6))
            for half, vq in ((0, q), (1, q + pl / 2)):
                p = by_key.get((k, half))
                if p is not None:
                    found.setdefault(vq, (half, []))[1].append(p)
    return {vq: _aggregate(half, ps) for vq, (half, ps) in found.items()}


def _aggregate(half, ps):
    pcs = Counter(round(p['midi']) % 12 for p in ps if p.get('midi') is not None)
    pc = max(pcs, key=lambda c: (pcs[c], -c)) if pcs else None
    return {'onset': statistics.median(p['onset'] for p in ps), 'pc': pc, 'half': half}


def played(value):
    return value['onset'] >= (HALF_PLAYED if value['half'] else BEAT_PLAYED)


def snap(pc, tones, reach=0):
    """The chord tone (pitch class) nearest `pc` within `reach` semitones (ties: the lower one), else None."""
    dist = {t: min((pc - t) % 12, (t - pc) % 12) for t in tones}
    best = min(sorted(tones), key=lambda t: dist[t], default=None)
    return best if best is not None and dist[best] <= reach else None


def near(pc, ref):
    """The pitch of pitch class `pc` nearest to the midi pitch `ref` (a tritone goes down)."""
    return ref + (pc - ref + 6) % 12 - 6


def _at(items, t):
    """The item (start, end, ...) sounding at `t`, else None."""
    return next((it for it in items if it[0] <= t < it[1]), None)


def _span_end(source, note):
    """The end of the run of source notes without a rest that `note` belongs to."""
    end = note[1]
    for s, e, _ in source:
        if s == end:
            end = e
    return end


def _bar_onsets(bar, grid, fallback, chords):
    """(sorted onsets of the bar (start, end), stem used): the played stem points, else the caller's `fallback`
    onsets (times) that lie in the bar; plus the chord changes (`chords` [(start, end, ...)])."""
    a, b = bar
    stem = {q for q, v in grid.items() if a <= q < b and played(v)}
    own = stem or {s for s in fallback if a <= s < b}
    return sorted(own | {s for s, _, _ in chords if a <= s < b}), bool(stem)


def _pitch(t, note, grid, chord, info):
    """The pitch of an onset at `t` inside the source note `note` (start, end, midi), see the module docstring."""
    if t == note[0] or chord is None:
        return note[2]
    tones = chord[2].tones
    pc = grid.get(t, {}).get('pc')
    choice = snap(pc, tones, SNAP_REACH) if pc is not None else None
    if choice is not None:
        info['stem_pitches'] += 1
    else:
        choice = snap(note[2] % 12, tones, 6)
    return near(choice, note[2])


def line(source, chords, grid, bars):
    """([(start, end, midi)], info) of the stem-rhythm bass: `source` [(start, end, midi)] is the score-based line
    (sounding, playable pitches), `chords` [(start, end, Spec)], `grid` from virtual_grid, `bars` [(start, end)]."""
    info = {'stem_bars': 0, 'fallback_bars': 0, 'stem_pitches': 0}
    onsets = []
    own = [s for s, _, _ in source]
    for bar in bars:
        got, stem = _bar_onsets(bar, grid, own, chords)
        onsets += got
        info['stem_bars' if stem else 'fallback_bars'] += 1
    onsets = sorted(set(onsets))
    out = []
    for i, t in enumerate(onsets):
        note = _at(source, t)
        if note is None:
            continue                                   # a rest of the source stays a rest
        end = _span_end(source, note)
        if i + 1 < len(onsets):
            end = min(end, onsets[i + 1])
        out.append((t, end, _pitch(t, note, grid, _at(chords, t), info)))
    return out, info
