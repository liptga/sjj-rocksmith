"""Generated inner voices (alto, tenor) for the lead sheets: the rhythm.

A lead sheet prints only the melody and the chord symbols; this module writes the alto and tenor a four-part hymn
setting would have, between the melody (soprano) and the hymn bass of `hymnbass.line`. The rules and numbers come from
the printed alto and tenor of the 151 four-part songs, measured by `tools/hymn_voices_eval.py`.
`arrange.hymn_voice_lines` puts `lines` and the hymn bass together into the voices the three `rhythm_voices*`
arrangements play on a lead sheet (a four-part song plays its printed voices, `innervoices.voice_lines`).

Rhythm (`onsets`): homophonic - both inner voices share one set of onsets. On the four-part songs the alto strikes on
a melody onset at 89 % of its onsets, the tenor on a printed bass onset at 88 %, and 95 % of the down-beat onsets are
chord changes, so an onset is: every melody onset and every bass onset on a beat or half beat (a third of a beat in
compound meters, `hymnbass.position`), plus every chord change; no onset (but a chord change) closer than a
subdivision to the previous one, none before the first chord. A pickup bar has onsets only where the melody strikes
there (the printed settings sound all four voices in the pickup; `hymnbass` leaves its bass out of it). An onset
where neither the melody nor the bass sounds is dropped: the inner voices fall silent where both rest (`spans` ends
a note there).

Pitch (`lines`): a Viterbi search over (alto, tenor) pairs at every onset, between the melody and the hymn bass:
chord tones (of the first chord in a pickup), and off the down beat and the chord starts the key's other scale tones
as passing tones; the printed ranges' min / max as hard limits (dropped, but not the order, when nothing fits), their
5 % / 95 % values as soft ones; soprano >= alto >= tenor >= bass, also against the lowest melody / highest bass note
over the note's span (a held voice must not cross an off-grid melody or bass note), soprano-alto and alto-tenor at
most an octave. Unary cost:
-log p(role | position, voice) (ALTO_ROLE_P, TENOR_ROLE_P) plus the doubling terms of `Costs` (missing third,
doubled third, doubled seventh). Transition cost per voice: -log p(keep the pitch | voice, who strikes) (STAY_P: the
alto follows the melody's rhythm, the tenor the bass's), else -log of the move share times the voice's interval share
(ALTO_STEP_P, TENOR_STEP_P without the repeats); plus parallel fifths / octaves between any two of the four voices, a
passing tone not approached and left by step, a leap larger than a sixth. A voice keeping its pitch is one held note,
except where the melody and the bass both strike: the printed inner voices strike again there at 90 %.
`close_voicing` is the baseline the eval compares with: the two chord tones nearest below the melody, no search.

Descant (`descant`, the `lead_descant` arrangement, every song): a third voice kind, above the melody, by the same
Viterbi (`_pair_viterbi` with its own transition) and a `Costs`-style weight set (`DescantCosts`, tables
`DESCANT_*`): at most one onset per beat (the chord changes and the beats, `descant_onsets`), chord tones on the chord
starts and strong beats, passing tones on weak beats only, a minor third to a major tenth above the melody, contrary
or oblique motion preferred, parallel fifths / octaves with the melody practically forbidden. There is no printed
descant to learn from: the tables are hand-set and checked on the 151 H songs (testData/V1.4.1): 1.46 notes per bar
(the melody 3.33), 99.7 % chord tones on the beat onsets, 25.8 % of the moves in similar motion, no parallel fifths /
octaves.

Leave-one-out score (`tools/hymn_voices_eval.py --score --tune`, songs 1-151 of data/V1.1.0/musicxml_H, 24,282
printed alto + tenor onsets; at the printed onsets the generated note sounding there; par/100 = parallel fifths /
octaves per 100 inner-voice onsets, the printed voices 6.32; role distance alto / tenor):

    row (bass)                exact   pc    +-2   recall  precision  crossings  par/100  role dist
    close_voicing (hymn)      29.0   35.5  38.4   81.5    80.6        90        9.40    20.7 / 17.5
    close_voicing (printed)   29.0   35.6  38.4   78.7    85.4       242       11.37    20.2 / 17.0
    untuned Costs (hymn)      34.7   39.9  42.8   81.5    80.1         0        0.42    22.3 / 21.4
    untuned Costs (printed)   36.4   40.9  44.8   78.2    94.3         0        1.57    21.6 / 20.0
    tuned Costs (hymn)        35.8   40.5  44.7   81.6    79.6         0        0.48    15.2 / 19.2
    tuned Costs (printed)     37.1   41.4  46.7   79.5    95.0         0        1.79    14.8 / 17.2
    grid, loo weights (hymn)  35.7   40.5  44.6   81.6    79.6         0        0.48    15.2 / 19.3
"""
import math
from dataclasses import dataclass

from .hymnbass import FLOOR, _chord_at, _grid, _is_pickup, _sounding, measure_at, position, role, scale, step_class
from .score import bar_length, pulse_length


def _grid_time(measures, t):
    """True when time t is on the onset grid: a beat or subdivision, or any time in a pickup bar."""
    return _is_pickup(measure_at(measures, t), measures) or position(measures, t) is not None


def onsets(melody, chords, measures, bass):
    """Sorted onset times of both inner voices. melody, bass: [(start, end, midi)], chords: [(start, end, Spec)],
    measures: the song's virtual measures (sorted by start)."""
    starts = {s for s, _, _ in chords}
    first = min(starts) if starts else None
    times = {s for s, _, _ in list(melody) + list(bass) if _grid_time(measures, s)}
    out = []
    for t in sorted(times | starts):
        vm = measure_at(measures, t)
        pickup = _is_pickup(vm, measures)
        if pickup and t not in {s for s, _, _ in melody}:
            continue
        if first is None or (t < first and not pickup):
            continue
        if _sounding(melody, t) is None and _sounding(bass, t) is None:
            continue
        if out and t not in starts and t - out[-1] < _grid(vm)[1]:
            continue
        out.append(t)
    return out


def _silence_after(melody, bass, t, length):
    """The first time after t where neither the melody nor the bass sounds (`length` when there is none)."""
    ends = sorted({e for _, e, _ in list(melody) + list(bass) if e > t})
    return next((e for e in ends if e < length and _sounding(melody, e) is None and _sounding(bass, e) is None),
                length)


def spans(times, melody, bass, length):
    """[(start, end)] of the onsets `times`: up to the next onset, cut where the melody and the bass both rest."""
    out = []
    for i, t in enumerate(times):
        nxt = times[i + 1] if i + 1 < len(times) else length
        out.append((t, min(nxt, _silence_after(melody, bass, t, length))))
    return out


# ---- pitches ----

# p(role | metric position) of the printed alto / tenor, chord starts included (hymn_voices_eval.py --tables, songs
# 1-151); the roles are hymnbass.ROLES.
ALTO_ROLE_P = {
    'down': {'bass': 0.188, 'root': 0.097, 'third': 0.284, 'fifth': 0.28, 'seventh': 0.071, 'other': 0.045,
             'passing': 0.036},
    'beat': {'bass': 0.163, 'root': 0.127, 'third': 0.271, 'fifth': 0.246, 'seventh': 0.08, 'other': 0.034,
             'passing': 0.079},
    'off': {'bass': 0.166, 'root': 0.116, 'third': 0.25, 'fifth': 0.235, 'seventh': 0.069, 'other': 0.022,
            'passing': 0.141},
}
TENOR_ROLE_P = {
    'down': {'bass': 0.488, 'root': 0.07, 'third': 0.15, 'fifth': 0.219, 'seventh': 0.046, 'other': 0.011,
             'passing': 0.017},
    'beat': {'bass': 0.318, 'root': 0.126, 'third': 0.196, 'fifth': 0.199, 'seventh': 0.084, 'other': 0.015,
             'passing': 0.063},
    'off': {'bass': 0.177, 'root': 0.132, 'third': 0.159, 'fifth': 0.367, 'seventh': 0.069, 'other': 0.013,
            'passing': 0.085},
}
# p(interval class) between consecutive printed notes of a voice (a 'repeat' is a re-struck pitch)
ALTO_STEP_P = {'repeat': 0.291, 'step': 0.38, 'third': 0.252, 'fifth': 0.049, 'sixth': 0.024, 'octave': 0.004}
TENOR_STEP_P = {'repeat': 0.228, 'step': 0.271, 'third': 0.211, 'fifth': 0.131, 'sixth': 0.097, 'octave': 0.063}
# p(the voice keeps its pitch | who strikes at the onset: the melody and the bass, only the melody, only the bass);
# printed voices against the printed bass, songs 1-151. Each inner voice follows its outer neighbour's rhythm: the
# alto keeps its pitch under a bass-only onset at 87 %, the tenor under a melody-only onset at 89 %.
STAY_P = {'alto': {'both': 0.346, 'melody': 0.539, 'bass': 0.869},
          'tenor': {'both': 0.291, 'melody': 0.889, 'bass': 0.204}}
# (min, 5 %, 95 %, max) MIDI of the printed voices: the outer pair are hard limits, the inner pair soft ones
ALTO_RANGE = (50, 56, 67, 75)
TENOR_RANGE = (30, 39, 60, 65)
OCTAVE = 12                               # the widest soprano-alto and alto-tenor spacing
SIXTH = 9                                 # a voice leap larger than this costs Costs.leap
VOICES = ('alto', 'tenor')


@dataclass(frozen=True)
class Costs:
    """Weights of the cost terms of the inner-voice search. The doubling weights are -log of the printed shares at
    the chord starts against the usual case (third missing .125 / doubled .137 against once .737; seventh doubled
    .083 against once .733); interval, range, parallel and passing are the grid optimum of
    `hymn_voices_eval.py --tune` (songs 1-151, the step-3 guesses were 1.0 / 0.5 / 4.0 / 2.0)."""
    interval: float = 4.0                 # times -log p(move | voice, who strikes)
    range: float = 2.0                    # per semitone outside the 5 % / 95 % range of the voice
    missing_third: float = 1.8
    doubled_third: float = 1.7
    doubled_seventh: float = 2.2
    parallel: float = 4.0                 # parallel fifths / octaves between any two of the four voices
    passing: float = 0.5                  # a passing tone not approached and left by step
    leap: float = 3.0                     # a voice leap larger than a sixth


def role_p_default():
    """The printed role tables as `lines` takes them: {'alto': ALTO_ROLE_P, 'tenor': TENOR_ROLE_P}."""
    return {'alto': ALTO_ROLE_P, 'tenor': TENOR_ROLE_P}


def step_p_default():
    """The printed interval tables as `lines` takes them: {'alto': ALTO_STEP_P, 'tenor': TENOR_STEP_P}."""
    return {'alto': ALTO_STEP_P, 'tenor': TENOR_STEP_P}


def _strike(melody, bass, t):
    """Who strikes at time t: 'melody', 'bass', or 'both' (also when neither does: a chord change only)."""
    m = any(s == t for s, _, _ in melody)
    b = any(s == t for s, _, _ in bass)
    if m and not b:
        return 'melody'
    if b and not m:
        return 'bass'
    return 'both'


def _doubling(pcs, sp, costs):
    """The doubling cost of the pitch classes `pcs` of the four voices (None = silent) on chord sp."""
    third = {pc for pc in sp.tones if (pc - sp.root) % 12 in (3, 4)}
    seventh = {pc for pc in sp.tones if (pc - sp.root) % 12 in (10, 11)}
    n3 = sum(pc in third for pc in pcs if pc is not None)
    n7 = sum(pc in seventh for pc in pcs if pc is not None)
    if third and n3 == 0:
        cost = costs.missing_third
    elif n3 >= 2:
        cost = costs.doubled_third
    else:
        cost = 0.0
    return cost + (costs.doubled_seventh if n7 >= 2 else 0.0)


def _voice_unary(p, sp, pos, passing, role_p, rng, costs):
    """Cost of pitch p in one inner voice: -log p(role | position) (the passing share split among the passing tones)
    plus the soft range term."""
    r = role(p % 12, sp)
    pr = role_p[pos][r] / max(len(passing), 1) if r == 'passing' else role_p[pos][r]
    return -math.log(max(pr, FLOOR)) + costs.range * max(rng[1] - p, p - rng[2], 0)


def _pc(p):
    return None if p is None else p % 12


def _layer(sp, keypcs, pos, sop, bas, role_p, costs, hard=True, bounds=None, start=False):
    """[((alto, tenor), unary cost, (alto passing, tenor passing))] of one onset; `hard` keeps the hard range limits.
    bounds = (the lowest melody pitch, the highest bass pitch) over the onset's span (default sop, bas): the alto stays
    at or below the one, the tenor at or above the other while the voices are held. No passing tones on the down
    beat or at a chord start (`start`): a voice held over a chord change must be a tone of the new chord."""
    top, floor = bounds or (sop, bas)
    passing = [] if pos == 'down' or start else sorted(pc for pc in keypcs if pc not in sp.tones)
    pcs = set(sp.tones) | set(passing)
    lo_a, hi_a = (ALTO_RANGE[0], ALTO_RANGE[3]) if hard else (0, 127)
    lo_t, hi_t = (TENOR_RANGE[0], TENOR_RANGE[3]) if hard else (0, 127)
    if top is not None:
        lo_a, hi_a = max(lo_a, top - OCTAVE), min(hi_a, top)
    if floor is not None:
        lo_t = max(lo_t, floor)
    out = []
    for a in range(lo_a, hi_a + 1):
        if a % 12 in pcs:
            out.extend(_tenors_under(a, (lo_t, hi_t), pcs, passing, (sp, sop, bas), pos, role_p, costs))
    return out


def _tenors_under(a, tenor_bounds, pcs, passing, onset, pos, role_p, costs):
    """The `_layer` candidates of one alto pitch `a`: every tenor pitch of the tenor's (low, high) limits below it."""
    sp, sop, bas = onset
    lo_t, hi_t = tenor_bounds
    ua = _voice_unary(a, sp, pos, passing, role_p['alto'], ALTO_RANGE, costs)
    out = []
    for t in range(max(lo_t, a - OCTAVE), min(hi_t, a) + 1):
        if t % 12 not in pcs:
            continue
        ut = _voice_unary(t, sp, pos, passing, role_p['tenor'], TENOR_RANGE, costs)
        pa, pt = a % 12 in passing, t % 12 in passing
        dbl = 0.0 if pa or pt else _doubling((_pc(sop), a % 12, t % 12, _pc(bas)), sp, costs)
        out.append(((a, t), ua + ut + dbl, (pa, pt)))
    return out


def _parallel(x1, x2, y1, y2):
    """True for parallel fifths / octaves (unisons) of two voices moving x1 -> x2 and y1 -> y2 (x above y)."""
    if None in (x1, x2, y1, y2) or x1 == x2 or y1 == y2:
        return False
    return (x1 - y1) % 12 == (x2 - y2) % 12 and (x2 - y2) % 12 in (0, 7)


def _voice_step(d, voice, strike, step_p, costs):
    """Cost of a move of d semitones: -log of the stay share, else of the move share times the voice's non-repeat
    interval shares."""
    stay = STAY_P[voice][strike]
    if d == 0:
        return -costs.interval * math.log(stay)
    table = step_p[voice]
    move = table[step_class(d)] / max(1 - table['repeat'], FLOOR)
    return -costs.interval * math.log(max((1 - stay) * move, FLOOR))


def _pair_transition(c1, c2, ctx, step_p, costs):
    """Cost of the inner voices moving c1 -> c2 (layer candidates); ctx = (soprano before, soprano, bass before,
    bass, who strikes at the second onset)."""
    (a1, t1), (a2, t2) = c1[0], c2[0]
    s1, s2, b1, b2, strike = ctx
    cost = 0.0
    for voice, x1, x2, p1, p2 in (('alto', a1, a2, c1[2][0], c2[2][0]), ('tenor', t1, t2, c1[2][1], c2[2][1])):
        d = x2 - x1
        cost += _voice_step(d, voice, strike, step_p, costs)
        if abs(d) > SIXTH:
            cost += costs.leap
        if not 1 <= abs(d) <= 2:                          # a passing tone held or left / approached by a leap
            cost += costs.passing * (p1 + p2)
    four = ((s1, s2), (a1, a2), (t1, t2), (b1, b2))
    for i in range(4):
        for j in range(i + 1, 4):
            if _parallel(*four[i], *four[j]):
                cost += costs.parallel
    return cost


def _unresolved(layers, costs):
    """Add Costs.passing to the passing tones of a layer with no neighbour on one side (the first or last onset, or
    next to a silent one): they cannot be approached or left by step."""
    for i, layer in enumerate(layers):
        edges = (i == 0 or layers[i - 1] == [None]) + (i == len(layers) - 1 or layers[i + 1] == [None])
        if edges and layer != [None]:
            layers[i] = [(c[0], c[1] + edges * costs.passing * sum(c[2]), c[2]) for c in layer]


def _pair_viterbi(layers, ctxs, step_p, costs, transition=None):
    """Cheapest path through the layers (a layer [None] is a silent onset): one candidate (or None) per layer.
    transition(c1, c2, ctx, step_p, costs) is the cost of a move (default `_pair_transition`; `descant` its own)."""
    if not layers:
        return []
    transition = transition or _pair_transition
    cost = [0.0 if c is None else c[1] for c in layers[0]]
    back = [[0] * len(cost)]
    for i in range(1, len(layers)):
        prev, nc, nb = layers[i - 1], [], []
        for c in layers[i]:
            opts = [(cost[k] + (0.0 if c is None or p is None else transition(p, c, ctxs[i], step_p, costs)),
                     k) for k, p in enumerate(prev)]
            x, k = min(opts, key=lambda o: o[0])
            nc.append(x + (0.0 if c is None else c[1]))
            nb.append(k)
        cost = nc
        back.append(nb)
    k = min(range(len(cost)), key=lambda j: cost[j])
    out = []
    for i in range(len(layers) - 1, -1, -1):
        out.append(layers[i][k])
        k = back[i][k]
    return out[::-1]


def _extreme(notes, s, e, pick):
    """pick (min / max) of the pitches of `notes` sounding at some time in [s, e), None when none does."""
    return pick((m for a, b, m in notes if a < e and b > s), default=None)


def _context(melody, chords, measures, bass, length):
    """Per onset: (span, chord Spec, position, scale, soprano, bass, (lowest melody, highest bass pitch over the
    span), a chord start?, who strikes). An onset before the first chord (a pickup) takes the first chord."""
    if not chords:
        return []
    times = onsets(melody, chords, measures, bass)
    out = []
    for t, span in zip(times, spans(times, melody, bass, length)):
        ch = _chord_at(chords, t) or chords[0]
        sp = ch[2]
        out.append((span, sp, position(measures, t) or 'off', scale(measure_at(measures, t).key),
                    _sounding(melody, t), _sounding(bass, t),
                    (_extreme(melody, *span, min), _extreme(bass, *span, max)), t == ch[0], _strike(melody, bass, t)))
    return out


def _merge(ctx, pitches):
    """{'alto': [...], 'tenor': [...]} of (start, end, midi) from one (alto, tenor) or None per onset. A voice keeping
    its pitch is held over the onset, except where the melody and the bass both strike: the printed inner voices
    strike again there at 90 % (alto 2,628 of 2,937, tenor 2,223 of 2,451 same-pitch onsets)."""
    out = {v: [] for v in VOICES}
    for ((s, e), *_, strike), pair in zip(ctx, pitches):
        if pair is None:
            continue
        for v, p in zip(VOICES, pair):
            notes = out[v]
            if notes and notes[-1][2] == p and notes[-1][1] == s and strike != 'both':
                notes[-1] = (notes[-1][0], e, p)
            else:
                notes.append((s, e, p))
    return out


def lines(melody, chords, measures, length, bass, costs=None, role_p=None, step_p=None):
    """{'alto': [(start, end, midi)], 'tenor': [...]}: the inner voices between the melody and the hymn bass `bass`
    ([(start, end, midi)] at its written pitch, as hymnbass.line gives it). melody: [(start, end, midi)], chords:
    [(start, end, chords.Spec)], measures: the song's virtual measures, length: the end of the song. role_p and
    step_p are {'alto': table, 'tenor': table} (default the module's tables), costs a Costs (default Costs())."""
    costs = costs or Costs()
    role_p, step_p = role_p or role_p_default(), step_p or step_p_default()
    ctx = _context(melody, chords, measures, bass, length)
    layers, ctxs, prev = [], [], (None, None)
    for _, sp, pos, keypcs, sop, bas, bounds, start, strike in ctx:
        layers.append(_layer(sp, keypcs, pos, sop, bas, role_p, costs, bounds=bounds, start=start)
                      or _layer(sp, keypcs, pos, sop, bas, role_p, costs, hard=False, bounds=bounds, start=start)
                      or [None])
        ctxs.append((prev[0], sop, prev[1], bas, strike))
        prev = (sop, bas)
    _unresolved(layers, costs)
    path = _pair_viterbi(layers, ctxs, step_p, costs)
    return _merge(ctx, [None if c is None else c[0] for c in path])


def _close_pair(sop, sp):
    """The two chord tones nearest below the melody pitch `sop` (see `close_voicing`), None when there are fewer."""
    got = []
    for p in range(sop - 1, sop - 2 * OCTAVE, -1):
        if p % 12 in sp.tones:                # a repeated pitch class only comes after every other tone was taken
            got.append(p)
            if len(got) == 2:
                break
    return tuple(got) if len(got) == 2 else None


def close_voicing(melody, chords, measures, length, bass):
    """The baseline for the eval: at every onset the two chord tones nearest below the melody (close position: other
    pitch classes than the melody's and each other's while the chord has them), no search; silent where the melody
    rests. The result has the form of `lines`."""
    ctx = _context(melody, chords, measures, bass, length)
    pitches = [None if sop is None else _close_pair(sop, sp) for _, sp, _, _, sop, _, _, _, _ in ctx]
    return _merge(ctx, pitches)


# ---- the descant (lead_descant) ----

DESCANT_MIN = 3                           # the descant lies at least a minor third above the melody ...
DESCANT_MAX = 16                          # ... and at most a major tenth above it
DESCANT_CENTRE = 4                        # its range: an octave around the melody's highest note + a major third
DESCANT_HALF_RANGE = 6                    # (soft, DescantCosts.range per semitone outside; hard an octave beyond)
# p(role | onset kind) of a descant note: chord tones on the chord starts and the strong beats, the third and the fifth
# a little more than the root (a descant above the tune likes the imperfect consonances); passing tones only on a weak
# beat. Hand-set (there is no printed descant to learn from), checked on the 151 H songs: the Log of the plan, step 14.
DESCANT_ROLE_P = {
    'strong': {'bass': 0.25, 'root': 0.25, 'third': 0.3, 'fifth': 0.3, 'seventh': 0.06, 'other': 0.06,
               'passing': 0.0},
    'weak': {'bass': 0.2, 'root': 0.2, 'third': 0.25, 'fifth': 0.25, 'seventh': 0.06, 'other': 0.06,
             'passing': 0.15},
}
# p(interval class | the descant moves): mostly steps and thirds
DESCANT_STEP_P = {'step': 0.5, 'third': 0.3, 'fifth': 0.12, 'sixth': 0.06, 'octave': 0.02}
# p(the descant keeps its pitch | onset kind): held over the weak beats, mostly moving at a chord change (longer notes
# than the melody's)
DESCANT_STAY_P = {'change': 0.3, 'strong': 0.45, 'weak': 0.7}


@dataclass(frozen=True)
class DescantCosts:
    """Weights of the descant search (the style of `Costs`)."""
    interval: float = 1.0                 # times -log p(move | onset kind)
    range: float = 1.0                    # per semitone outside the soft range (DESCANT_HALF_RANGE)
    unison: float = 1.5                   # the melody's pitch class (an octave or unison doubling)
    similar: float = 1.0                  # both voices moving the same way (contrary or oblique motion preferred)
    parallel: float = 50.0                # parallel fifths / octaves with the melody (practically forbidden)
    passing: float = 0.5                  # a passing tone not approached and left by step
    leap: float = 3.0                     # a leap larger than a sixth


def _beats(measures):
    """[(time, strong)] of every beat: the bar line and, in a bar of an even number of four or more beats, its middle
    beat are strong; a pickup bar's beats count back from its end, none of them strong."""
    out = []
    for vm in measures:
        pl = pulse_length(vm.ts)
        if _is_pickup(vm, measures):
            n = math.ceil(vm.length / pl)
            out.extend((vm.start + vm.length - k * pl, False) for k in range(n, 0, -1) if vm.length >= k * pl)
            continue
        n = bar_length(vm.ts) / pl
        k = 0
        while k * pl < vm.length:
            out.append((vm.start + k * pl, k == 0 or (n >= 4 and n % 2 == 0 and k == n / 2)))
            k += 1
    return out


def descant_onsets(chords, measures, length):
    """[(time, kind)] of the descant: at most one per beat, from the first chord on. The onset of a beat is its first
    chord start when the chord changes before the next beat ('change'), else the beat itself ('strong' / 'weak',
    `_beats`); a second chord start within the beat is left out (the note is held over it)."""
    if not chords:
        return []
    starts = sorted({s for s, _, _ in chords})
    beats = _beats(measures)
    out = []
    for i, (b, strong) in enumerate(beats):
        nb = beats[i + 1][0] if i + 1 < len(beats) else length
        change = next((s for s in starts if b <= s < nb), None)
        if change is not None:
            t, kind = change, 'change'
        else:
            t, kind = b, 'strong' if strong else 'weak'
        if starts[0] <= t < length:
            out.append((t, kind))
    return out


def _descant_layer(sp, keypcs, kind, mel, bounds, costs, strict=True):
    """[(pitch, unary cost, (passing,))] of one descant onset over the melody pitch `mel`; bounds = (the lowest, the
    highest melody pitch over the onset's span, the range centre). strict: at least DESCANT_MIN above the highest and
    at most DESCANT_MAX above the lowest one, within an octave beyond the soft range; else only DESCANT_MIN to
    DESCANT_MAX above the highest (the fallback where the melody moves more than that within the span)."""
    lo_m, hi_m, centre = bounds
    passing = sorted(pc for pc in keypcs if pc not in sp.tones) if kind == 'weak' else []
    pcs = set(sp.tones) | set(passing)
    pos = 'weak' if kind == 'weak' else 'strong'
    lo, hi = hi_m + DESCANT_MIN, hi_m + DESCANT_MAX
    if strict:
        hi = min(lo_m + DESCANT_MAX, centre + DESCANT_HALF_RANGE + OCTAVE)
        lo = max(lo, centre - DESCANT_HALF_RANGE - OCTAVE)
    out = []
    for d in range(lo, hi + 1):
        if d % 12 not in pcs:
            continue
        r = role(d % 12, sp)
        pr = DESCANT_ROLE_P[pos][r] / max(len(passing), 1) if r == 'passing' else DESCANT_ROLE_P[pos][r]
        cost = -math.log(max(pr, FLOOR)) + costs.range * max(centre - DESCANT_HALF_RANGE - d,
                                                             d - centre - DESCANT_HALF_RANGE, 0)
        if (d - mel) % 12 == 0:
            cost += costs.unison
        out.append((d, cost, (r == 'passing',)))
    return out


def _descant_transition(c1, c2, ctx, step_p, costs):
    """Cost of the descant moving c1 -> c2 (layer candidates); ctx = (melody before, melody, onset kind)."""
    x1, x2 = c1[0], c2[0]
    m1, m2, kind = ctx
    d = x2 - x1
    stay = DESCANT_STAY_P[kind]
    if d == 0:
        cost = -costs.interval * math.log(stay)
    else:
        cost = -costs.interval * math.log(max((1 - stay) * step_p[step_class(d)], FLOOR))
    if abs(d) > SIXTH:
        cost += costs.leap
    if not 1 <= abs(d) <= 2:
        cost += costs.passing * (c1[2][0] + c2[2][0])
    if d and m1 is not None and m2 is not None and m1 != m2 and (d > 0) == (m2 > m1):
        cost += costs.similar
        if _parallel(x1, x2, m1, m2):
            cost += costs.parallel
    return cost


def descant(melody, chords, measures, length, costs=None):
    """[(start, end, midi)]: a descant above the melody. melody: [(start, end, midi)], chords: [(start, end,
    chords.Spec)], measures: the song's virtual measures, length: the end of the song; [] without chords or melody.

    Onsets (`descant_onsets`): the chord changes and the beats, at most one per beat; silent where the melody rests
    (a note is cut there, `spans`). Pitch: a Viterbi over the candidates of every onset (`_pair_viterbi` with
    `_descant_transition`): chord tones, the key's other scale tones as passing tones on a weak beat only; at least a
    minor third and at most a major tenth above the melody over the note's span (the tenth against the span's highest
    note where nothing fits), the range an octave around the melody's highest note + a major third (soft). Unary cost
    -log DESCANT_ROLE_P plus the melody's pitch class (DescantCosts.unison); transition -log DESCANT_STAY_P /
    DESCANT_STEP_P, a leap beyond a sixth, an unresolved passing tone, similar motion with the melody, and parallel
    fifths / octaves with it (DescantCosts.parallel, practically forbidden). A held pitch is one note."""
    costs = costs or DescantCosts()
    if not chords or not melody:
        return []
    times = descant_onsets(chords, measures, length)
    sp_times = spans([t for t, _ in times], melody, [], length)
    centre = max(m for _, _, m in melody) + DESCANT_CENTRE
    layers, ctxs, prev = [], [], None
    for (t, kind), (s, e) in zip(times, sp_times):
        mel = _sounding(melody, t)
        ctxs.append((prev, mel, kind))
        prev = mel
        if mel is None:
            layers.append([None])
            continue
        sp = (_chord_at(chords, t) or chords[0])[2]
        keypcs = scale(measure_at(measures, t).key)
        bounds = (_extreme(melody, s, e, min), _extreme(melody, s, e, max), centre)
        layers.append(_descant_layer(sp, keypcs, kind, mel, bounds, costs)
                      or _descant_layer(sp, keypcs, kind, mel, bounds, costs, strict=False))
    _unresolved(layers, costs)
    path = _pair_viterbi(layers, ctxs, DESCANT_STEP_P, costs, transition=_descant_transition)
    out = []
    for (s, e), c in zip(sp_times, path):
        if c is None:
            continue
        if out and out[-1][2] == c[0] and out[-1][1] == s:
            out[-1] = (out[-1][0], e, c[0])
        else:
            out.append((s, e, c[0]))
    return out
