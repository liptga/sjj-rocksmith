"""The performance plan from hand-tapped note onsets.

`plan_from_taps` turns the repaired taps (sjjrs.taps.load_taps: one time per distinct note onset, in singing
order) into a `Plan`: one verse segment per sung verse (a song with repeat signs is one segment over the
unfolded score), a muted intro before the first verse when the recording starts with music, and a beat grid
that passes exactly through every tapped note. Between two verses the last chord is held and the grid runs
linearly to the first note of the next verse.

Score positions are the virtual quarters of the paragraph notes (tools/jwpub_paragraph_notes.py); performance
positions are those plus the position of the segment.
"""
from fractions import Fraction as Fr

import numpy as np

from .plan import Plan, Segment, grid_positions
from .score import bar_length

MIN_SPQ, MAX_SPQ = 0.15, 3.0         # plausible seconds per quarter of a line (400 - 20 bpm)
MAX_HOLD_Q = 4.0                     # the last note of a verse is held at most this long at the local tempo
LONG_GAP_BARS = 3                    # a gap longer than this many bars (beyond the held note) is reported
MIN_INTRO_BARS = 0.75                # the lead-in must be at least this many bars long to get an intro segment


def line_tempo(knots):
    """Seconds per quarter of one line from its (q, t) knots, or None when it cannot be told."""
    if len(knots) < 2 or knots[-1][0] <= knots[0][0]:
        return None
    spq = (knots[-1][1] - knots[0][1]) / (knots[-1][0] - knots[0][0])
    return spq if MIN_SPQ <= spq <= MAX_SPQ else None


def collect_knots(song, pn, taps):
    """[(group, [line, ...])]: per group (verse; a single group for a song with repeat signs) the lines in
    singing order, each as {'knots': [(q, t)], 'q_end': end of its last note, 'spq': tempo or None}."""
    groups, order, cursor = {}, [], 0
    for ln in pn['lines']:
        onsets = ln.get('onsets')
        if not onsets:
            continue
        times = taps[cursor:cursor + len(onsets)]
        cursor += len(onsets)
        g = 1 if song.has_repeat else ln['verse']
        if g not in groups:
            groups[g] = []
            order.append(g)
        knots = [(float(o['q']), float(t)) for o, t in zip(onsets, times)]
        groups[g].append({'knots': knots, 'q_end': float(ln['q1']), 'spq': line_tempo(knots)})
    if cursor != len(taps):
        raise ValueError(f'{len(taps)} taps for {cursor} onsets of the paragraph notes')
    return [(g, groups[g]) for g in order]


def intro_segment(song, t_verse0, spq, audio_start):
    """A muted Segment for the music before the first verse: the end of the score, starting on a bar line,
    as long as the lead-in allows; None when the lead-in is shorter than about a bar."""
    best = None
    L = song.length
    for vm in song.measures:
        q_len = float(L - vm.start)
        if q_len < MIN_INTRO_BARS * float(bar_length(vm.ts)):
            continue
        if t_verse0 - q_len * spq < audio_start - 0.5 * spq:
            continue
        if best is None or q_len > best[0]:
            best = (q_len, vm.start)
    if best is None:
        return None
    return Segment('intro', Fr(best[1]), Fr(L), muted=True)


def _knot_times(knots, spq_first, spq_last):
    """Function pos -> time through the sorted knots, extrapolating with the given tempi."""
    kp = np.array([k[0] for k in knots])
    kt = np.array([k[1] for k in knots])

    def f(p):
        p = np.asarray(p, dtype=float)
        t = np.interp(p, kp, kt)
        t = np.where(p < kp[0], kt[0] - (kp[0] - p) * spq_first, t)
        return np.where(p > kp[-1], kt[-1] + (p - kp[-1]) * spq_last, t)
    return f


def _verse_gap(knots, seg, lines, next_lines, next_seg, spq_med):
    """The gap between a verse and the next one: (seconds, score positions). May append the end of the
    held last note of the verse to `knots`."""
    q_l, t_l = lines[-1]['knots'][-1]
    t_next = next_lines[0]['knots'][0][1]
    p_next = next_seg.pos + next_lines[0]['knots'][0][0]
    hold_q = min(MAX_HOLD_Q, max(0.0, lines[-1]['q_end'] - q_l))
    t_end = t_l + hold_q * (lines[-1]['spq'] or spq_med)
    if hold_q > 0 and t_end < t_next - 0.05 and seg.pos + q_l + hold_q < p_next - 1e-6:
        knots.append((seg.pos + q_l + hold_q, t_end))
    else:
        hold_q, t_end = 0.0, t_l
    return t_next - t_end, p_next - (seg.pos + q_l + hold_q)


def _check_increasing(knots):
    """Raise ValueError when the sorted knots are not strictly increasing in both position and time."""
    for a, b in zip(knots, knots[1:]):
        if b[0] <= a[0] + 1e-9 or b[1] <= a[1]:
            raise ValueError(f'tapped times do not increase with the score position near position {b[0]:.2f} '
                             f'({a[1]:.3f} s -> {b[1]:.3f} s); check the tap file')


def _segments(song, groups, t_verse0, spq_first, audio_start):
    """The segments of the performance (optional intro, one verse segment per group) with their `pos` set."""
    segs = []
    intro = intro_segment(song, t_verse0, spq_first, audio_start)
    if intro is not None:
        segs.append(intro)
    segs += [Segment('verse', Fr(0), song.length, g) for g, _ in groups]
    p = 0.0
    for s in segs:
        s.pos = p
        p += s.length
    return segs


def plan_from_taps(song, pn, taps, duration, audio_start=0.0, fixes=()):
    """Plan of the whole performance. `pn`: paragraph notes whose lines carry 'onsets' (taps.load_taps);
    `taps`: one time per onset; `duration`: length of the recording (s); `audio_start`: time (s) of the first
    audible sound; `fixes`: the tap repairs, for the report."""
    groups = collect_knots(song, pn, taps)
    if not groups:
        raise ValueError('no tapped note onsets: nothing to build the plan from')
    spqs = [ln['spq'] for _, lines in groups for ln in lines if ln['spq']]
    spq_med = float(np.median(spqs)) if spqs else 0.5
    log = []
    first_line, last_line = groups[0][1][0], groups[-1][1][-1]
    spq_first = first_line['spq'] or spq_med
    spq_last = last_line['spq'] or spq_med
    q_first, t_first = first_line['knots'][0]
    t_verse0 = t_first - q_first * spq_first

    segs = _segments(song, groups, t_verse0, spq_first, audio_start)

    knots, gaps, verse_spans = [], [], []
    verse_segs = [s for s in segs if s.kind == 'verse']
    bar = float(bar_length(song.measures[0].ts))
    for si, ((g, lines), seg) in enumerate(zip(groups, verse_segs)):
        for ln in lines:
            knots += [(seg.pos + q, t) for q, t in ln['knots']]
        verse_spans.append((round(lines[0]['knots'][0][1], 2), round(lines[-1]['knots'][-1][1], 2)))
        if si + 1 < len(groups):
            gap_s = _verse_gap(knots, seg, lines, groups[si + 1][1], verse_segs[si + 1], spq_med)
            gaps.append(round(gap_s[0], 2))
            if gap_s[0] > (gap_s[1] + LONG_GAP_BARS * bar) * spq_med:
                log.append(f'gap of {gap_s[0]:.1f} s after verse {g}: an instrumental interlude?')
    knots.sort()
    _check_increasing(knots)
    f = _knot_times(knots, spq_first, spq_last)
    exact = {round(k[0], 6): k[1] for k in knots}
    pos = np.array(sorted({float(x) for x in grid_positions(segs)} | set(exact)))
    times = f(pos)
    for i, pp in enumerate(pos):                         # the knots themselves are exact
        times[i] = exact.get(float(pp), times[i])
    bpm = [60.0 / s for s in spqs]
    kinds = [x['kind'] for x in fixes]
    report = {
        'source': 'taps', 'n_verses': len(groups), 'n_taps': len(taps),
        'tap_fixes': {k: kinds.count(k) for k in ('corrected', 'removed', 'ritardando?', 'kept', 'skipped')},
        'bpm_median': round(60.0 / spq_med, 1),
        'bpm_p10_p90': ((round(float(np.percentile(bpm, 10)), 1), round(float(np.percentile(bpm, 90)), 1))
                        if bpm else (0.0, 0.0)),
        'gaps': gaps, 'verse_spans': verse_spans, 'audio_start': round(audio_start, 2),
        'segments': [(s.kind, float(s.a), float(s.b), s.verse, round(float(s.pos), 3)) for s in segs],
        'log': log,
    }
    return Plan(segs, pos, times, duration, report)
