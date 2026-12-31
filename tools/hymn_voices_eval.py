"""Measure the printed inner voices (alto, tenor) of the 151 four-part songs and score the generated ones against them.

The numbers the generated inner voices of the lead sheets are to follow, and how well they do. Each song is
read as plain data: `bass_hymn_eval.extract` (melody = soprano, chords, measures, printed bass) plus the printed alto
and tenor of `innervoices.voice_lines`. `--tables` prints, over the songs given:

- onsets: the share of alto / tenor onsets on a melody onset, on a printed bass onset, on a chord change, on none of
  them (the first three overlap), per metric position (hymnbass.position; 'other' = off the grid or in a pickup bar);
- roles: p(role | metric position) per voice (hymnbass.role against the chord sounding there, chord starts included),
  in the form of hymnbass.ROLE_P;
- motion: p(interval class | voice) (hymnbass.step_class), in the form of hymnbass.STEP_P;
- spacing: at every onset of any of the four voices where all four sound, the soprano-alto, alto-tenor and tenor-bass
  intervals in bins (a negative interval is a crossing), the crossings, and the ranges of alto and tenor;
- doubling: at every chord start where all four sound, how many of the four voices hold each chord member (root,
  third, fifth, seventh; only chords that have the member), and the voices on no chord tone.

`--rule` prints the onset recall / precision of `hymnvoices.onsets` against the printed alto + tenor onsets (their
union), per metric position, once with the hymn bass of `hymnbass.line` (what a lead sheet has) and once with the
printed bass, and the share of the printed onsets where only one inner voice strikes (an upper bound: the homophonic
rule cannot give those).

`--score` (step 4) gives every song only its melody, its chords and a bass line and scores the alto and tenor
`hymnvoices` writes from them against the printed ones: at every printed onset of a voice the generated note sounding
there (exact pitch, pitch class, within two semitones), onset recall / precision, crossings of neighbouring voices
(must be 0), parallel fifths / octaves per 100 inner-voice onsets of the generated setting against the printed one
(`motion_counts`), and the role distance per voice (`bass_hymn_eval.role_distance`). Each row is scored twice: with the
hymn bass (`hymnbass.line` on the same data, what a lead sheet has) and with the printed bass (to tell the errors of
the inner voices from those the hymn bass brings in). Rows: the baseline `close_voicing`, the untuned weights
(`UNTUNED`, the step-3 defaults) and `hymnvoices.Costs()`, both with leave-one-out role and interval tables (every
song scored with the tables of the others; STAY_P stays the all-song table). `--tune` adds the grid search of `GRID`
with leave-one-out weights (every song scored with the weights best on the other songs, `tune`); the objective is
the pitch-class share plus the exact-pitch share minus the mean role distance of the two voices (`objective`).

    python tools/hymn_voices_eval.py --tables              # songs 1-151
    python tools/hymn_voices_eval.py --rule --folder data/V1.1.0/musicxml_H
    python tools/hymn_voices_eval.py --tune --jobs 12 --cache data/hymn_voices.pkl   # about 40 min
    python tools/hymn_voices_eval.py 1-20 --tables --cache data/hymn_voices.pkl
"""
import argparse
import itertools
import pickle
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bass_hymn_eval as BHE  # noqa: E402
from sjjrs import config  # noqa: E402
from sjjrs import hymnbass as HB  # noqa: E402
from sjjrs import hymnvoices as HVO  # noqa: E402
from sjjrs import innervoices as IV  # noqa: E402
from sjjrs.score import SongScore, locate_song  # noqa: E402

INNER = ('alto', 'tenor')
ONSET_KINDS = ('melody', 'bass', 'chord', 'none')
ONSET_POSITIONS = HB.POSITIONS + ('other',)
PAIRS = (('soprano', 'alto'), ('alto', 'tenor'), ('tenor', 'bass'))
BINS = ('crossed', '0-2', '3-4', '5-7', '8-12', '>12')
CROSSINGS = ('alto below tenor', 'tenor below bass', 'alto above soprano')
MEMBERS = ('root', 'third', 'fifth', 'seventh')
MEMBER_OF = {0: 'root', 3: 'third', 4: 'third', 6: 'fifth', 7: 'fifth', 8: 'fifth', 10: 'seventh', 11: 'seventh'}


def extract(song):
    """bass_hymn_eval.extract of a four-part song plus its printed alto and tenor."""
    lines = IV.voice_lines(song)
    return {**BHE.extract(song), 'alto': list(lines['alto']), 'tenor': list(lines['tenor'])}


def load_songs(songs, folder, cache=None):
    """[extract(song)] of the four-part songs; `cache` (a pickle path) is reused when it holds the same songs."""
    if cache and Path(cache).exists():
        data = pickle.loads(Path(cache).read_bytes())
        if [d['n'] for d in data] == list(songs):
            return data
    data = [extract(SongScore(*locate_song(folder.parent, folder.name.rsplit('_', 1)[1], n))) for n in songs]
    if cache:
        Path(cache).write_bytes(pickle.dumps(data))
    return data


def _voices(d):
    """{voice: [(start, end, midi)]} of the four voices, soprano = the melody."""
    return {'soprano': d['melody'], 'alto': d['alto'], 'tenor': d['tenor'], 'bass': d['bass']}


def onset_counts(d):
    """Counter of (voice, position, kind) of the inner-voice onsets, and of (voice, position, 'all')."""
    mel = {s for s, _, _ in d['melody']}
    bass = {s for s, _, _ in d['bass']}
    chord = {s for s, _, _ in d['chords']}
    c = Counter()
    for v in INNER:
        for t, _, _ in d[v]:
            pos = HB.position(d['measures'], t) or 'other'
            hits = [k for k, ts in (('melody', mel), ('bass', bass), ('chord', chord)) if t in ts]
            for k in hits or ['none']:
                c[v, pos, k] += 1
            c[v, pos, 'all'] += 1
    return c


def role_counts(d):
    """Counter of (voice, position, role) of the inner-voice onsets inside a chord region."""
    c = Counter()
    for v in INNER:
        for t, _, p in d[v]:
            ch = HB._chord_at(d['chords'], t)
            if ch is not None and t < ch[1]:
                c[v, HB.position(d['measures'], t) or 'off', HB.role(p % 12, ch[2])] += 1
    return c


def step_counts(d):
    """Counter of (voice, interval class) of consecutive inner-voice notes."""
    c = Counter()
    for v in INNER:
        for a, b in zip(d[v], d[v][1:]):
            c[v, HB.step_class(b[2] - a[2])] += 1
    return c


def _bin(iv):
    if iv < 0:
        return 'crossed'
    for limit, name in ((2, '0-2'), (4, '3-4'), (7, '5-7'), (12, '8-12')):
        if iv <= limit:
            return name
    return '>12'


def spacing_counts(d):
    """(Counter of (pair, bin) and ('crossing', name) and ('points',), {voice: [midi]} of alto and tenor)."""
    vs = _voices(d)
    c = Counter()
    times = sorted({s for notes in vs.values() for s, _, _ in notes})
    for t in times:
        p = {v: HB._sounding(notes, t) for v, notes in vs.items()}
        if None in p.values():
            continue
        c['points'] += 1
        for hi, lo in PAIRS:
            c[(hi, lo), _bin(p[hi] - p[lo])] += 1
        c['crossing', 'alto below tenor'] += p['alto'] < p['tenor']
        c['crossing', 'tenor below bass'] += p['tenor'] < p['bass']
        c['crossing', 'alto above soprano'] += p['alto'] > p['soprano']
    return c, {v: [m for _, _, m in d[v]] for v in INNER}


def doubling_counts(d):
    """Counter of (member, number of voices holding it) at the chord starts where all four voices sound (only members
    the chord has), ('nonchord', n) of the voices on no chord tone, and ('chords',)."""
    vs = _voices(d)
    c = Counter()
    for s, _, sp in d['chords']:
        p = [HB._sounding(notes, s) for notes in vs.values()]
        if None in p:
            continue
        c['chords'] += 1
        have = {MEMBER_OF.get((pc - sp.root) % 12) for pc in sp.tones} - {None}
        held = Counter(MEMBER_OF.get((m - sp.root) % 12) if m % 12 in sp.tones else None for m in p)
        for mem in MEMBERS:
            if mem in have:
                c[mem, min(held[mem], 3)] += 1
        c['nonchord', held[None]] += 1
    return c


def rule_counts(d, bass):
    """Counter of (position, 'hit' / 'miss' / 'extra') of the onsets of hymnvoices.onsets (with the bass line `bass`)
    against the printed inner-voice onsets (the union of alto and tenor), and (position, 'alone') of the printed onsets
    where only one of the two inner voices strikes."""
    rule = set(HVO.onsets(d['melody'], d['chords'], d['measures'], bass))
    alto, tenor = ({s for s, _, _ in d[v]} for v in INNER)
    c = Counter()
    for t in sorted(alto | tenor | rule):
        pos = HB.position(d['measures'], t) or 'other'
        printed = t in alto or t in tenor
        if not printed:
            kind = 'extra'
        elif t in rule:
            kind = 'hit'
        else:
            kind = 'miss'
        c[pos, kind] += 1
        c[pos, 'alone'] += (t in alto) != (t in tenor)
    return c


def rule_tables(counts):
    """{position: {'recall', 'precision', 'alone' (share of the printed onsets), 'n' (printed onsets)}}, 'any' = all."""
    out = {}
    for pos in ONSET_POSITIONS + ('any',):
        ps = ONSET_POSITIONS if pos == 'any' else (pos,)
        hit, miss, extra, alone = (sum(counts[p, k] for p in ps) for k in ('hit', 'miss', 'extra', 'alone'))
        out[pos] = {'recall': _share(hit, hit + miss), 'precision': _share(hit, hit + extra),
                    'alone': _share(alone, hit + miss), 'n': hit + miss}
    return out


def rule_report(data):
    """The text of --rule: the onset rule against the printed inner voices, with the hymn bass and the printed bass."""
    lines = ['ONSET RULE (recall / precision against the printed alto + tenor onsets; alone = a voice moving alone)']
    for name, bass in (('hymn bass', lambda d: HB.line(d['melody'], d['chords'], d['measures'], d['length'])),
                       ('printed bass', lambda d: d['bass'])):
        c = sum((rule_counts(d, bass(d)) for d in data), Counter())
        for pos, row in rule_tables(c).items():
            lines.append(f"  {name:12} {pos:5} n={row['n']:6}  recall {row['recall']:.3f}  "
                         f"precision {row['precision']:.3f}  alone {row['alone']:.3f}")
    return '\n'.join(lines)


def totals(data):
    """Summed counts of every table: {'onsets', 'roles', 'steps', 'spacing', 'doubling'} Counters, 'pitches' lists."""
    out = {k: Counter() for k in ('onsets', 'roles', 'steps', 'spacing', 'doubling')}
    out['pitches'] = {v: [] for v in INNER}
    for d in data:
        out['onsets'] += onset_counts(d)
        out['roles'] += role_counts(d)
        out['steps'] += step_counts(d)
        sp, pitches = spacing_counts(d)
        out['spacing'] += sp
        out['doubling'] += doubling_counts(d)
        for v in INNER:
            out['pitches'][v] += pitches[v]
    return out


def _share(a, b):
    return round(a / b, 3) if b else 0.0


def role_tables(roles):
    """{voice: {position: {role: share}}} in the form of hymnbass.ROLE_P."""
    out = {}
    for v in INNER:
        out[v] = {}
        for pos in HB.POSITIONS:
            n = sum(roles[v, pos, r] for r in HB.ROLES)
            out[v][pos] = {r: _share(roles[v, pos, r], n) for r in HB.ROLES}
    return out


def step_tables(steps):
    """{voice: {interval class: share}} in the form of hymnbass.STEP_P."""
    out = {}
    for v in INNER:
        n = sum(steps[v, k] for k in HB.STEPS)
        out[v] = {k: _share(steps[v, k], n) for k in HB.STEPS}
    return out


def onset_tables(onsets):
    """{voice: {position: {kind: share of the onsets at that position}, 'n': count}}, position 'any' = all."""
    out = {}
    for v in INNER:
        out[v] = {}
        for pos in ONSET_POSITIONS + ('any',):
            ps = ONSET_POSITIONS if pos == 'any' else (pos,)
            n = sum(onsets[v, p, 'all'] for p in ps)
            out[v][pos] = {k: _share(sum(onsets[v, p, k] for p in ps), n) for k in ONSET_KINDS}
            out[v][pos]['n'] = n
    return out


def _percentile(xs, q):
    xs = sorted(xs)
    return xs[min(int(q * len(xs)), len(xs) - 1)] if xs else None


def spacing_tables(spacing, pitches):
    """({pair: {bin: share}}, {crossing: share}, {voice: (min, 5 %, 95 %, max)}) over the sampled points."""
    n = spacing['points']
    bins = {f'{hi}-{lo}': {b: _share(spacing[(hi, lo), b], n) for b in BINS} for hi, lo in PAIRS}
    cross = {k: _share(spacing['crossing', k], n) for k in CROSSINGS}
    ranges = {v: (min(ps, default=None), _percentile(ps, 0.05), _percentile(ps, 0.95), max(ps, default=None))
              for v, ps in pitches.items()}
    return bins, cross, ranges


def doubling_tables(doubling):
    """{member: {voices holding it (0-3, 3 = three or more): share of the chords that have the member}},
    nonchord: {voices on no chord tone: share of the chords}."""
    out = {}
    for mem in MEMBERS:
        n = sum(doubling[mem, k] for k in range(4))
        out[mem] = {k: _share(doubling[mem, k], n) for k in range(4)}
        out[mem]['n'] = n
    out['nonchord'] = {k: _share(doubling['nonchord', k], doubling['chords']) for k in range(5)}
    return out


def report(data):
    """The text of --tables."""
    t = totals(data)
    lines = [f"{len(data)} songs, {sum(len(d['alto']) for d in data)} alto and "
             f"{sum(len(d['tenor']) for d in data)} tenor onsets"]
    lines.append('ONSETS (share of the onsets at a position on a melody / bass onset / chord change / none)')
    for v, rows in onset_tables(t['onsets']).items():
        for pos, row in rows.items():
            lines.append(f'  {v:5} {pos:5} n={row["n"]:6}  ' + '  '.join(f'{k} {row[k]:.3f}' for k in ONSET_KINDS))
    lines.append(f"ROLE_P = {role_tables(t['roles'])}")
    lines.append(f"STEP_P = {step_tables(t['steps'])}")
    bins, cross, ranges = spacing_tables(t['spacing'], t['pitches'])
    lines.append(f"SPACING ({t['spacing']['points']} points) = {bins}")
    lines.append(f'CROSSINGS = {cross}')
    lines.append(f'RANGES (min, 5 %, 95 %, max MIDI) = {ranges}')
    lines.append(f"DOUBLING ({t['doubling']['chords']} chord starts) = {doubling_tables(t['doubling'])}")
    return '\n'.join(lines)


# ---- scoring the generated inner voices (step 4) ----

VOICE_ORDER = ('soprano', 'alto', 'tenor', 'bass')
BASSES = ('hymn', 'printed')
# the defaults of hymnvoices.Costs before the tuning (step 3): the 'untuned costs' row
UNTUNED = HVO.Costs(interval=1.0, range=0.5, missing_third=1.8, doubled_third=1.7, doubled_seventh=2.2, parallel=4.0,
                    passing=2.0, leap=3.0)
GRID = {'interval': (2.0, 3.0, 4.0), 'range': (1.0, 2.0), 'parallel': (2.0, 4.0),
        'passing': (0.5, 1.0)}           # around the optimum of a first grid (0.5-2 / 0.25-1 / 1-4 / 1-4)


def with_hymn_bass(data):
    """Add 'hymn' (hymnbass.line of the song's melody and chords, what a lead sheet has; = arrange.hymn_bass) to every
    song that lacks it; returns data."""
    for d in data:
        if 'hymn' not in d:
            d['hymn'] = HB.line(d['melody'], d['chords'], d['measures'], d['length'])
    return data


def voice_tables(roles, steps):
    """(role_p, step_p) in the form hymnvoices.lines takes them ({'alto': table, 'tenor': table}) from summed
    role_counts / step_counts."""
    return role_tables(roles), step_tables(steps)


def _counts(d):
    return role_counts(d), step_counts(d)


def loo_tables(data):
    """Per song the (role_p, step_p) of the other songs (leave-one-out)."""
    counts = [_counts(d) for d in data]
    roles = sum((r for r, _ in counts), Counter())
    steps = sum((s for _, s in counts), Counter())
    return [voice_tables(roles - r, steps - s) for r, s in counts]


def generate(d, bass, costs, tables):
    """The generated {'alto', 'tenor'} of a song on the bass line `bass`: close_voicing when costs is None, else
    hymnvoices.lines with the costs and the (role_p, step_p) tables."""
    args = (d['melody'], d['chords'], d['measures'], d['length'], bass)
    return HVO.close_voicing(*args) if costs is None else HVO.lines(*args, costs, *tables)


def motion_counts(voices):
    """(crossings, parallels) of a four-voice setting {voice: [(start, end, midi)]}: the onsets of any voice where two
    sounding neighbours are crossed (alto above the soprano, tenor above the alto, bass above the tenor), and the
    parallel fifths / octaves between any two voices from one such onset to the next (hymnvoices._parallel; a pair in
    unison at both is one doubled line, as the printed tenor on a one-pitch left hand, and is not counted)."""
    times = sorted({s for notes in voices.values() for s, _, _ in notes})
    points = [[HB._sounding(voices[v], t) for v in VOICE_ORDER] for t in times]
    cross = sum(any(None not in (p[i], p[i + 1]) and p[i] < p[i + 1] for i in range(3)) for p in points)
    par = 0
    for a, b in zip(points, points[1:]):
        for i in range(4):
            for j in range(i + 1, 4):
                if not (a[i] == a[j] and b[i] == b[j]) and HVO._parallel(a[i], b[i], a[j], b[j]):
                    par += 1
    return cross, par


def compare(gen, d, bass):
    """Counter of the generated inner voices `gen` against the printed ones: per voice v (v, 'printed' / 'line' /
    'shared') onsets and, at every printed onset, (v, 'exact' / 'pc' / 'near') when the generated note sounding there
    has the same pitch / pitch class / is within two semitones; 'crossings', 'parallels' and 'onsets' (inner-voice
    notes) of the generated setting (with the bass line `bass`) and 'printed_parallels' / 'printed_onsets' of the
    printed one."""
    c = Counter()
    for v in INNER:
        ps, ms = {s for s, _, _ in d[v]}, {s for s, _, _ in gen[v]}
        c[v, 'printed'] += len(ps)
        c[v, 'line'] += len(ms)
        c[v, 'shared'] += len(ps & ms)
        for t, _, p in d[v]:
            q = HB._sounding(gen[v], t)
            if q is not None:
                c[v, 'exact'] += q == p
                c[v, 'pc'] += q % 12 == p % 12
                c[v, 'near'] += abs(q - p) <= 2
    c['crossings'], c['parallels'] = motion_counts({'soprano': d['melody'], **gen, 'bass': bass})
    c['onsets'] = sum(len(gen[v]) for v in INNER)
    c['printed_parallels'] = motion_counts(_voices(d))[1]
    c['printed_onsets'] = sum(len(d[v]) for v in INNER)
    return c


def _pct(c, key, n):
    return 100 * sum(c[v, key] for v in INNER) / max(sum(c[v, n] for v in INNER), 1)


def _by_voice(roles, v):
    """The (position, role) Counter of one voice of a role_counts Counter."""
    return Counter({(pos, r): n for (w, pos, r), n in roles.items() if w == v})


def role_distance(printed, mine):
    """The mean over alto and tenor of bass_hymn_eval.role_distance of the (voice, position, role) Counters."""
    return sum(BHE.role_distance(_by_voice(printed, v), _by_voice(mine, v)) for v in INNER) / len(INNER)


def objective(c, printed, mine):
    """What the tuning maximises: the pitch-class share plus the exact-pitch share at the printed onsets (both voices
    pooled) minus the role distance. Pitch classes alone do not see the octave (a tenor an octave off is a hit); the
    role term keeps the voices on the printed mix of chord members and passing tones."""
    return (_pct(c, 'pc', 'printed') + _pct(c, 'exact', 'printed')) / 100 - role_distance(printed, mine)


def summary(c, printed=None, mine=None):
    """One line of a summed compare() Counter (and the role distance when the role Counters are given)."""
    per100 = lambda a, b: 100 * c[a] / max(c[b], 1)
    roles = '' if printed is None else '  role dist ' + ' '.join(
        f'{v[0]} {100 * BHE.role_distance(_by_voice(printed, v), _by_voice(mine, v)):4.1f}' for v in INNER)
    return (f"exact {_pct(c, 'exact', 'printed'):4.1f}  pc {_pct(c, 'pc', 'printed'):4.1f}  "
            f"+-2 {_pct(c, 'near', 'printed'):4.1f}  recall {_pct(c, 'shared', 'printed'):4.1f}  "
            f"precision {_pct(c, 'shared', 'line'):4.1f}  crossings {c['crossings']}  "
            f"par/100 {per100('parallels', 'onsets'):4.2f} (printed {per100('printed_parallels', 'printed_onsets'):4.2f})"
            + roles)


def _score_job(args):
    """Per song (compare() Counter, role_counts of the generated voices) for one setting: (songs, their tables, costs
    or None for close_voicing, 'hymn' or 'printed' bass)."""
    data, loo, costs, bass = args
    out = []
    for d, tb in zip(data, loo):
        b = d['hymn'] if bass == 'hymn' else d['bass']
        gen = generate(d, b, costs, tb)
        out.append((compare(gen, d, b), role_counts({**d, **gen})))
    return out


def _run(data, loo, settings, jobs):
    """[per-song _score_job rows] of every (costs, bass) setting, the songs split into `jobs` chunks."""
    n = max(1, min(jobs, len(data)))
    chunks = [(data[i::n], loo[i::n]) for i in range(n)]
    tasks = [(dc, lc, costs, bass) for costs, bass in settings for dc, lc in chunks]
    with ProcessPoolExecutor(jobs) as ex:
        res = list(ex.map(_score_job, tasks))
    out = []
    for k in range(len(settings)):
        rows = [None] * len(data)
        for i in range(n):
            rows[i::n] = res[k * n + i]
        out.append(rows)
    return out


def tune(data, loo, jobs):
    """(leave-one-out (Counter, generated roles) with the hymn bass, the grid optimum on all songs): every song is
    scored with the costs whose objective is best on the other songs (bass_hymn_eval.tune)."""
    grid = [HVO.Costs(**dict(zip(GRID, v))) for v in itertools.product(*GRID.values())]
    rows = _run(data, loo, [(c, 'hymn') for c in grid], jobs)
    printed = [role_counts(d) for d in data]
    all_printed = sum(printed, Counter())
    totals_ = [BHE._sum(r) for r in rows]
    best = max(range(len(grid)), key=lambda g: objective(totals_[g][0], all_printed, totals_[g][1]))
    out_c, out_r = Counter(), Counter()
    for i in range(len(data)):
        k = max(range(len(grid)), key=lambda g, i=i: objective(totals_[g][0] - rows[g][i][0], all_printed - printed[i],
                                                                totals_[g][1] - rows[g][i][1]))
        out_c += rows[k][i][0]
        out_r += rows[k][i][1]
    return (out_c, out_r), grid[best]


def score_report(data, jobs, grid=False):
    """The text of --score: close_voicing, untuned and tuned (hymnvoices.Costs()) costs with leave-one-out tables,
    with the hymn bass and with the printed bass; with `grid` also the --tune grid (leave-one-out weights)."""
    with_hymn_bass(data)
    loo = loo_tables(data)
    printed = sum((role_counts(d) for d in data), Counter())
    names = (('close_voicing', None), ('untuned costs', UNTUNED), ('tuned costs', HVO.Costs()))
    settings = [(costs, bass) for _, costs in names for bass in BASSES]
    rows = _run(data, loo, settings, jobs)
    lines = [f"INNER VOICES ({len(data)} songs, {sum(len(d['alto']) + len(d['tenor']) for d in data)} printed "
             'inner-voice onsets; leave-one-out tables)']
    for k, (costs, bass) in enumerate(settings):
        name = next(n for n, c in names if c is costs)
        c, r = BHE._sum(rows[k])
        lines.append(f'  {name:14} {bass:7} bass  {summary(c, printed, r)}')
    if grid:
        (c, r), best = tune(data, loo, jobs)
        lines.append(f"  {'grid (loo)':14} {'hymn':7} bass  {summary(c, printed, r)}")
        lines.append(f'  grid optimum {asdict(best)}')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('songs', nargs='?', default='1-151', help='four-part songs, e.g. 1-151 or 3,17-20')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--config', help='settings file (default sjj_config.json)')
    ap.add_argument('--folder', help='MusicXML folder (default: musicxml_<lang> of the current version)')
    ap.add_argument('--cache', help='pickle of the extracted songs (reused when it holds the same songs)')
    ap.add_argument('--tables', action='store_true', help='print the tables of the printed inner voices')
    ap.add_argument('--rule', action='store_true', help='print the recall / precision of the onset rule')
    ap.add_argument('--score', action='store_true', help='score the generated inner voices (leave-one-out)')
    ap.add_argument('--tune', action='store_true', help='with --score: also search the cost grid (long)')
    ap.add_argument('--jobs', type=int, default=config.default_jobs())
    a = ap.parse_args(argv)
    folder = Path(a.folder) if a.folder else config.gen_dir(config.load(a.config)) / f'musicxml_{a.lang}'
    data = load_songs(BHE.parse_songs(a.songs), folder, a.cache)
    out = [report(data)] if a.tables else []
    out += [rule_report(data)] if a.rule else []
    out += [score_report(data, a.jobs, a.tune)] if a.score or a.tune else []
    print('\n'.join(out) or f"{len(data)} songs (add --tables, --rule or --score)")


if __name__ == '__main__':
    main()
