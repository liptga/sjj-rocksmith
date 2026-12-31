"""bass_hymn: a hymn-style bass line made from the melody, the chord symbols and the meter (analysis section 9).

A lead sheet has no bass staff; this module writes the bass a four-part hymn setting would have, using only what a
lead sheet prints. The rules and every number come from the 151 four-part songs of the book (analysis 9.1), measured
and tuned by `tools/bass_hymn_eval.py`, which runs this algorithm on them with the melody and the chord symbols only
and compares the result with the printed bass.

Rhythm (`onsets`): a bass onset at every melody onset on a beat or half beat (a third of a beat in compound meters),
a fill on the next beat where the melody holds two beats or longer, and every chord change; nothing in a pickup bar.
A note lasts until the next bass onset, but stops where the melody rests.

Pitch (`line`): a Viterbi search over the candidates of every onset, in the written range LOW..LOW+RANGE (E2-F#3; the
caller shifts it down an octave for the bass). A chord start is always the chord's bass note (root or slash bass).
Inside a chord region the candidates are the chord tones and the key's scale tones outside the chord (passing tones);
their unary cost is -log p(role | metric position) (ROLE_P), the transition cost -log p(interval class) (STEP_P) plus
the counterpoint terms of `Costs`: parallel fifths / octaves with the melody, a doubled melody third, a passing tone
not approached and left by step, a reward for contrary motion.

Evaluation on the 151 four-part songs (H edition, whole virtual timeline, 11,751 printed bass onsets; leave-one-out:
the tables and the cost weights of each song come from the other 150 songs). Pitch class = the line's note sounding at
each printed bass onset has its pitch class; role distance = per metric position half the L1 distance of the role
shares inside chord regions, line against printed (0 = the printed distribution):

    rule                                       onset recall  precision  pitch class  role distance
    old lead-sheet bass (chord_bass_notes)         60.8 %       90.8 %      77.8 %        96.8 %
    bass_hymn, untuned costs (1, 2, 1, 0.5, 4)     80.9 %       69.4 %      75.7 %        32.8 %
    bass_hymn, tuned costs (leave-one-out)         80.9 %       69.4 %      71.0 %         9.5 %

The four-part scores print a chord on almost every harmony, so holding the chord's bass note already gets most pitch
classes right; tuning on pitch classes alone drives every counterpoint weight to 0 and the line back to repeated bass
notes (99.8 % 'bass' on the beats, against 61 % printed). The tuning therefore maximises pitch class minus role
distance; its optimum (the defaults of `Costs`) gives the role shares of the printed bass (beats: 63 % bass, 12 %
third, 10 % fifth, 13 % passing; off-beats: 32 % bass, 39 % fifth, 16 % passing) for 5-7 points of pitch class.
Onset precision per rule: chord starts 91 %, melody onsets on a beat 53 %, on a half beat 36 %, fills 30 %; the
printed onsets the line misses are mostly half-beat moves where the melody does not move (1,494 of 2,248).
"""
import bisect
import math
from dataclasses import dataclass
from fractions import Fraction as Fr

from .score import bar_length, pulse_length

LOW = 40                                  # written E2: the octave of arrange.LEAD_BASS_LOW[-12]
RANGE = 14                                # candidates from LOW to LOW + RANGE (E2-F#3)
ROLES = ('bass', 'root', 'third', 'fifth', 'seventh', 'other', 'passing')
POSITIONS = ('down', 'beat', 'off')
STEPS = ('repeat', 'step', 'third', 'fifth', 'sixth', 'octave')
MAJOR = (0, 2, 4, 5, 7, 9, 11)

# p(role | metric position) of the printed bass inside a chord region (not at its start), and p(interval class) of the
# printed bass line: all 151 four-part songs, as printed by bass_hymn_eval.py --tables
ROLE_P = {
    'down': {'bass': 0.884, 'root': 0.006, 'third': 0.023, 'fifth': 0.035, 'seventh': 0.012, 'other': 0.0,
             'passing': 0.04},
    'beat': {'bass': 0.61, 'root': 0.029, 'third': 0.123, 'fifth': 0.104, 'seventh': 0.02, 'other': 0.009,
             'passing': 0.105},
    'off': {'bass': 0.377, 'root': 0.075, 'third': 0.086, 'fifth': 0.306, 'seventh': 0.034, 'other': 0.006,
            'passing': 0.116},
}
STEP_P = {'repeat': 0.205, 'step': 0.316, 'third': 0.198, 'fifth': 0.142, 'sixth': 0.077, 'octave': 0.061}
FLOOR = 1e-3                              # the smallest probability a table entry is given


@dataclass(frozen=True)
class Costs:
    """Weights of the cost terms of the pitch search (tuned by bass_hymn_eval.py)."""
    interval: float = 1.5                 # times -log STEP_P of the interval from the previous bass note
    parallel: float = 4.0                 # parallel fifths / octaves with the melody
    doubled_third: float = 0.5            # the bass doubles the melody's note where that is the chord's third
    contrary: float = 2.0                 # reward for moving against the melody
    passing: float = 2.0                  # a passing tone not approached and left by step


def role(pc, sp):
    """The role of pitch class `pc` in chord `sp` (chords.Spec): its bass note, the root of a slash chord, the third,
    fifth, seventh, another chord tone, or a non-chord (passing) tone."""
    if pc == sp.bass:
        return 'bass'
    if pc == sp.root:
        return 'root'
    if pc not in sp.tones:
        return 'passing'
    return {3: 'third', 4: 'third', 6: 'fifth', 7: 'fifth', 8: 'fifth', 10: 'seventh', 11: 'seventh'}.get(
        (pc - sp.root) % 12, 'other')


def step_class(d):
    """The interval class of a bass move of `d` semitones."""
    d = abs(d)
    if d >= 12:
        return 'octave'
    if d == 0:
        return 'repeat'
    if d <= 2:
        return 'step'
    if d <= 5:
        return 'third'
    return 'fifth' if d <= 7 else 'sixth'


def scale(key):
    """Pitch classes of the major scale of a key signature of `key` sharps (negative = flats)."""
    tonic = 7 * key % 12
    return frozenset((tonic + i) % 12 for i in MAJOR)


def _is_pickup(vm, measures):
    return vm.vidx == 0 and vm.length < bar_length(vm.ts) and len(measures) > 1


def measure_at(measures, t):
    """The measure holding time `t` (measures sorted by start)."""
    i = bisect.bisect_right([vm.start for vm in measures], t) - 1
    return measures[max(i, 0)]


def _grid(vm):
    """(beat, subdivision) of a measure: the half beat, a third of the dotted beat in compound meters."""
    pl = pulse_length(vm.ts)
    return pl, pl / 3 if pl == Fr(3, 2) else pl / 2


def position(measures, t):
    """'down', 'beat' or 'off' (a half beat) for a time on the bass grid, None elsewhere or in a pickup bar."""
    vm = measure_at(measures, t)
    if _is_pickup(vm, measures):
        return None
    off = t - vm.start
    pl, sub = _grid(vm)
    if off == 0:
        return 'down'
    if off % pl == 0:
        return 'beat'
    return 'off' if off % sub == 0 else None


def _fill(measures, s, e):
    """The fill onset of a melody note [s, e) held two beats or longer: the next beat after s, else None."""
    vm = measure_at(measures, s)
    pl, _ = _grid(vm)
    if e - s < 2 * pl or _is_pickup(vm, measures):
        return None
    return vm.start + (math.floor((s - vm.start) / pl) + 1) * pl


def onsets(melody, chords, measures):
    """Sorted bass onset times: melody onsets on the grid, the fills of long melody notes, the chord starts (melody:
    [(start, end, midi)], chords: [(start, end, Spec)]); none in a pickup bar or before the first chord, and no
    melodic onset closer than a subdivision to the previous one."""
    starts = {s for s, _, _ in chords}
    times = {s for s, _, _ in melody if position(measures, s)}
    times |= {f for s, e, _ in melody if (f := _fill(measures, s, e)) is not None}
    first = chords[0][0] if chords else None
    out = []
    for t in sorted(times | starts):
        vm = measure_at(measures, t)
        if first is None or t < first or _is_pickup(vm, measures):
            continue
        if out and t not in starts and t - out[-1] < _grid(vm)[1]:
            continue
        out.append(t)
    return out


def _sounding(melody, t):
    """The melody pitch sounding at time t, or None."""
    return next((m for s, e, m in melody if s <= t < e), None)


def _rest_after(melody, t):
    """Start of the first melody rest after time t (a time where no melody note sounds), or None."""
    end = None
    for s, e, _ in sorted(melody):
        if e <= t:
            continue
        if end is not None and s > end:
            return end
        end = e if end is None else max(end, e)
    return end


def _chord_at(chords, t):
    i = bisect.bisect_right([s for s, _, _ in chords], t) - 1
    return chords[i] if i >= 0 else None


def _unary(pitch, sp, pos, at_start, mel, costs, role_p):
    """Cost of `pitch` as the bass of chord `sp` at a metric position, None when it is no candidate."""
    r = role(pitch % 12, sp)
    if at_start:
        return 0.0 if r == 'bass' else None
    if r == 'passing':
        return None
    cost = -math.log(max(role_p[pos][r], FLOOR))
    if r == 'third' and mel is not None and mel % 12 == pitch % 12:
        cost += costs.doubled_third
    return cost


def _passing_unary(pos, role_p, n):
    return -math.log(max(role_p[pos]['passing'], FLOOR) / max(n, 1))


def _candidates(sp, keypcs, pos, at_start, mel, costs, role_p):
    """[(pitch, unary cost, is passing)] of one onset."""
    out = []
    passing = [pc for pc in keypcs if pc not in sp.tones]
    for p in range(LOW, LOW + RANGE + 1):
        u = _unary(p, sp, pos, at_start, mel, costs, role_p)
        if u is not None:
            out.append((p, u, False))
        elif not at_start and p % 12 in passing:
            out.append((p, _passing_unary(pos, role_p, len(passing)), True))
    return out


def _transition(a, b, ma, mb, costs, step_p):
    """Cost of the bass move a -> b (candidates (pitch, unary, passing)) under melody pitches ma -> mb."""
    d = b[0] - a[0]
    cost = -costs.interval * math.log(max(step_p[step_class(d)], FLOOR))
    if (a[2] or b[2]) and abs(d) > 2:
        cost += costs.passing
    if ma is not None and mb is not None:
        if d and ma != mb and (ma - a[0]) % 12 == (mb - b[0]) % 12 and (mb - b[0]) % 12 in (0, 7):
            cost += costs.parallel
        if d * (mb - ma) < 0:
            cost -= costs.contrary
    return cost


def _viterbi(layers, mels, costs, step_p):
    """Cheapest path through layers of candidates; returns one candidate per layer."""
    best = [(c[1], [c]) for c in layers[0]] if layers else []
    for i in range(1, len(layers)):
        nxt = []
        for c in layers[i]:
            cost, path = min(((pc + _transition(p[-1], c, mels[i - 1], mels[i], costs, step_p), p) for pc, p in best),
                             key=lambda x: x[0])
            nxt.append((cost + c[1], path + [c]))
        best = nxt
    return min(best, key=lambda x: x[0])[1] if best else []


def line(melody, chords, measures, length, costs=None, role_p=None, step_p=None):
    """[(start, end, written midi)] of the hymn bass. melody: [(start, end, midi)], chords: [(start, end, chords.Spec)],
    measures: the song's virtual measures (start, length, ts, key, vidx), length: the end of the song. `costs`,
    `role_p` and `step_p` default to the tuned ones (Costs(), ROLE_P, STEP_P)."""
    costs = costs or Costs()
    role_p, step_p = role_p or ROLE_P, step_p or STEP_P
    times = onsets(melody, chords, measures)
    layers, mels, spans = [], [], []
    for i, t in enumerate(times):
        s, _, sp = _chord_at(chords, t)
        mel = _sounding(melody, t)
        pos = position(measures, t) or 'off'
        keypcs = scale(measure_at(measures, t).key)
        layers.append(_candidates(sp, keypcs, pos, t == s, mel, costs, role_p))
        mels.append(mel)
        nxt = times[i + 1] if i + 1 < len(times) else length
        rest = _rest_after(melody, t) if mel is not None else None
        spans.append((t, min(nxt, rest) if rest is not None and rest > t else nxt))
    path = _viterbi(layers, mels, costs, step_p)
    return [(s, e, c[0]) for (s, e), c in zip(spans, path)]
