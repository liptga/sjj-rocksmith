"""Shared bass-guitar fretting algorithms, used by sjjrs.arrange to build the Rocksmith bass arrangements.

Originally a standalone tool that turned a piano/vocal score into a Guitar Pro 5 bass tab (see git history,
first commit); once the full Rocksmith pipeline existed, only the two functions below stayed in use - the
rest of the old score-to-GP5 pipeline (simplify, chord_events, fit_range, split_duration, make_bars,
write_gp5, write_preview_xml, the whole CLI) is gone.
"""
STD_TUNING = [43, 38, 33, 28]      # G2 D2 A1 E1 (string 1 = highest), MIDI numbers
DROPD_TUNING = [43, 38, 33, 26]    # G2 D2 A1 D1


def bass_voice(notes):
    """Lowest-voice line: a new event only where the lowest sounding note starts."""
    onsets = sorted({s for s, _, _ in notes})
    events = []
    for t in onsets:
        sounding = [n for n in notes if n[0] <= t < n[1]]
        low = min(sounding, key=lambda n: (n[2], -n[0]))
        if low[0] == t:
            events.append([t, low[1], low[2]])
    for i in range(len(events) - 1):                  # no overlaps
        events[i][1] = min(events[i][1], events[i + 1][0])
    return events


HAND_REACH = 3                 # the hand at position p (the index finger's fret) reaches frets p .. p + HAND_REACH
NARROW_REACH = 2               # ... and only p .. p + NARROW_REACH below `narrow_below` (a long-scale bass, 1-2-4)
LONG_SCALE_NARROW_BELOW = 7    # `narrow_below` of a long-scale bass (the fret rsxml's Simandl fingering ends at)
SHIFT_SLACK = 1                # a position shift may exceed the unavoidable one by this many frets
SHIFT_COST = 0.3               # a position shift costs this plus 0.5 per fret, half of it next to an open string
OPEN_POSITIONS = 12            # an open string leaves the hand anywhere up to this position


def _cands(p, tuning, max_fret):
    c = [(s, p - o) for s, o in enumerate(tuning, start=1) if 0 <= p - o <= max_fret]
    return c or [(len(tuning), max(0, p - tuning[-1]))]


def _static(f):
    if f == 0:
        return 0
    stretch = 1.5 if f > 7 else 0
    return 0.15 * f + stretch


def _positions(fret, max_fret, narrow_below):
    """The hand positions from which `fret` is played; an open string (0) keeps the hand wherever it is."""
    if fret == 0:
        return range(1, max(1, min(max_fret - HAND_REACH, OPEN_POSITIONS)) + 1)
    return [p for p in range(max(1, fret - HAND_REACH), fret + 1)
            if fret - p <= (NARROW_REACH if p < narrow_below else HAND_REACH)]


def _shift(a, b):
    return abs(a[2] - b[2])


def _move(a, b):
    """Cost of the step between two states (string, fret, position): nothing for the hand while the position holds."""
    shift = _shift(a, b)
    hand = SHIFT_COST + 0.5 * shift if shift else 0.0
    if a[1] == 0 or b[1] == 0:
        hand *= 0.5
    elif not shift:
        hand = 0.05 * abs(a[1] - b[1])
    return hand + 0.15 * abs(a[0] - b[0])


LEGATO_REWARD = 1.6           # cost taken off a slurred pair kept on one string (a playable hammer-on / pull-off):
                              # about a 3-fret hand move, so a 3-fret pull-off inside the position beats a string
                              # change (on the H book: 8 of the 82 slurred / melisma pairs, 0.6 gave 5 and moved no note;
                              # the others are repeated notes or leaps wider than 4 frets). A pair that is a hopo
                              # is also exempt from the bottleneck move limit in `_best_prev` (a B -> A step whose B on
                              # the open string is 0.45 away but 4 -> 2 on one string 1.0 away): the smaller change
                              # than a bigger reward, which would also pull wider pairs off the open string
LEGATO_MAX_FRETS = 4          # the widest hammer-on / pull-off: within one hand position


def is_hopo_pair(a, b):
    """True when (string, fret) b can be reached from a by a hammer-on or pull-off: same string, 1-4 frets apart."""
    return a[0] == b[0] and 1 <= abs(a[1] - b[1]) <= LEGATO_MAX_FRETS


SLIDE_FRETS = (3, 7)          # a slurred leap played as a slide: same string, this many frets up (analysis 4.2)


def is_slide_pair(a, b):
    """True when (string, fret) b can be reached from a by a slide: same string, 3-7 frets up. Only ascending: the
    descending slide of the analysis (a 1-2 semitone step whose pull-off needs a position shift) cannot occur, as a
    hammer-on / pull-off pair is kept inside one hand position. The fret search earns no reward for it: a slide is a
    hand move beyond the search's bottleneck limit, so the pair stays a slide only where the plain search keeps it on
    one string."""
    return a[0] == b[0] and SLIDE_FRETS[0] <= b[1] - a[1] <= SLIDE_FRETS[1]


SLIDE_REWARD = 1.0            # cost taken off a flagged slide pair kept on one string 1-7 frets up; smaller than
                              # LEGATO_REWARD and, unlike it, no exemption from the bottleneck limit in `_best_prev`:
                              # the reward only decides between paths the plain search already allows, so it never
                              # forces a worse fingering of the other notes
SLIDE_REWARD_FRETS = (1, 7)


def is_slide_target_pair(a, b):
    """True when (string, fret) b is 1-7 frets above a on the same string: a pair a flagged slide can keep."""
    return a[0] == b[0] and SLIDE_REWARD_FRETS[0] <= b[1] - a[1] <= SLIDE_REWARD_FRETS[1]


FALL_OFF_REWARD = 0.5         # cost taken off a flagged fall-off note on fret 3 or higher (an open string or a low fret
                              # cannot fall off); under one fret of hand movement, so it only breaks near ties
FALL_OFF_MIN_FRET = 3


OCTAVE_REWARD = 1.5           # cost taken off a flagged octave pair fingered as the octave shape (bass_octaves); like
                              # SLIDE_REWARD only a choice between paths the plain search allows


def is_octave_shape(a, b):
    """True when (string, fret) a and b are the bass octave shape: the upper note two strings higher and two frets up
    (string 1 = highest, so the upper note's string index is two less)."""
    lo, hi = (a, b) if a[0] > b[0] else (b, a)
    return lo[0] - hi[0] == 2 and hi[1] - lo[1] == 2


def _legato_bonus(a, b):
    return LEGATO_REWARD if is_hopo_pair(a, b) else 0.0


def _slide_bonus(a, b):
    return SLIDE_REWARD if is_slide_target_pair(a, b) else 0.0


def _best_prev(prev_cost, c, limit, slurred=False, slide=False, octave=False):
    def total(item):
        pc, value = item
        bonus = (_legato_bonus(pc, c) if slurred else 0.0) + (_slide_bonus(pc, c) if slide else 0.0)
        if octave and is_octave_shape(pc, c):
            bonus += OCTAVE_REWARD
        return value + _move(pc, c) - bonus
    # a hammer-on / pull-off pair of a slurred step is allowed even when it shifts the hand beyond the limit
    opts = [item for item in prev_cost.items()
            if _shift(item[0], c) <= limit or (slurred and _legato_bonus(item[0], c) > 0)]
    best = min(opts or prev_cost.items(), key=total)      # no way in within the limit: any predecessor
    return best[0], total(best)


def assign_frets(pitches, tuning, max_fret, legato=None, slides=None, fall_offs=None, narrow_below=0, octaves=None):
    """Viterbi search over (string, fret, hand position) -> [(string, fret)]; prefers low positions, few and small
    position shifts and near strings. The hand at a position reaches HAND_REACH frets above it without moving
    (NARROW_REACH below fret `narrow_below`: a long-scale bass; 0 = a guitar or a short-scale bass). `legato`
    (optional, one flag per pitch): pitch i is slurred from pitch i-1, so keeping the pair on one string within a hand
    position (`is_hopo_pair`) earns LEGATO_REWARD. `slides` (optional, same shape): pitch i is slid into from pitch
    i-1, so keeping the pair on one string 1-7 frets up earns SLIDE_REWARD. `fall_offs` (same shape): pitch i ends with
    a fall-off, so a fret of FALL_OFF_MIN_FRET or higher earns FALL_OFF_REWARD. `octaves` (same shape): pitches i-1 and i
    are an octave apart, so fingering them as the octave shape (`is_octave_shape`) earns OCTAVE_REWARD."""
    layers = [[(s, f, p) for s, f in _cands(m, tuning, max_fret) for p in _positions(f, max_fret, narrow_below)]
              for m in pitches]
    if not layers:
        return []
    # minimax first (Hori & Sagayama): the smallest achievable largest shift; the cost is then minimised among the paths
    # whose every shift stays within it (plus SHIFT_SLACK), so no avoidable big jump is paid for a lower total
    worst = dict.fromkeys(layers[0], 0)
    for layer in layers[1:]:
        worst = {c: min(max(w, _shift(pc, c)) for pc, w in worst.items()) for c in layer}
    limit = min(worst.values()) + SHIFT_SLACK

    def static(i, c):
        fall = FALL_OFF_REWARD if fall_offs and fall_offs[i] and c[1] >= FALL_OFF_MIN_FRET else 0.0
        return _static(c[1]) + 0.01 * c[2] - fall
    cost = {c: static(0, c) for c in layers[0]}
    back = [{}]
    for i in range(1, len(layers)):
        new, came = {}, {}
        for c in layers[i]:
            came[c], value = _best_prev(cost, c, limit, bool(legato and legato[i]), bool(slides and slides[i]),
                                        bool(octaves and octaves[i]))
            new[c] = value + static(i, c)
        cost = new
        back.append(came)
    c = min(cost, key=cost.get)
    path = [c]
    for i in range(len(layers) - 1, 0, -1):
        c = back[i][c]
        path.append(c)
    return [(s, f) for s, f, _p in path[::-1]]
