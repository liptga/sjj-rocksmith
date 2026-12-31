"""Evaluate and tune the bass_hymn algorithm (sjjrs/hymnbass.py) on the 151 four-part songs.

Each song is given only its melody (the top voice of the right hand) and its chord symbols; the bass line the
algorithm writes from them is compared with the printed bass voice (the lowest voice of the left hand):

- onsets: recall (printed onsets the line also has) and precision (line onsets the printed bass also has);
- pitch class at every printed onset (the line's note sounding there), and at the onsets both have;
- the role distribution (hymnbass.role) per metric position against the printed one (analysis 9.1).

The role and interval tables of hymnbass are measured on the printed basses; with --tune the cost weights are chosen
on a grid. Both are leave-one-out: every song is scored with the tables and the weights the other songs give, so the
numbers say how the algorithm would do on a song it has not seen (the lead sheets). --tables prints the tables of
all songs in the form of hymnbass.ROLE_P / STEP_P.

    python tools/bass_hymn_eval.py                # compare old rule, untuned and tuned (leave-one-out) costs
    python tools/bass_hymn_eval.py --tune         # also search the cost grid (several minutes)
    python tools/bass_hymn_eval.py 1-20 --per-song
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
import score2bass as S2B  # noqa: E402
from sjjrs import arrange as AR  # noqa: E402
from sjjrs import config  # noqa: E402
from sjjrs import hymnbass as HB  # noqa: E402
from sjjrs.score import SongScore, locate_song  # noqa: E402

UNTUNED = HB.Costs(interval=1.0, parallel=2.0, doubled_third=1.0, contrary=0.5, passing=4.0)   # the first guess
GRID = {'interval': (1.0, 1.5, 2.0), 'parallel': (2.0, 4.0, 8.0), 'doubled_third': (0.0, 0.5, 1.0),
        'contrary': (1.2, 2.0, 3.0), 'passing': (1.0, 2.0, 4.0)}               # around the optimum found by coarser grids


def extract(song):
    """The inputs and the printed bass of one four-part song, as plain data."""
    lh = [(ev.start, ev.end, p) for ev in song.lh_events for p in ev.pitches]
    return {'n': song.number, 'melody': [tuple(m) for m in AR.melody_events(song)],
            'chords': [(s, e, sp) for s, e, sp, _ in AR.chord_timeline(song, False)],
            'measures': list(song.measures), 'length': song.length,
            'bass': [tuple(b) for b in S2B.bass_voice(lh)]}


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


def printed_counts(d):
    """(Counter of (position, role) inside chord regions, Counter of interval classes) of a song's printed bass."""
    roles, steps = Counter(), Counter()
    for i, (t, _, p) in enumerate(d['bass']):
        ch = HB._chord_at(d['chords'], t)
        if ch is not None and t != ch[0]:
            roles[HB.position(d['measures'], t) or 'off', HB.role(p % 12, ch[2])] += 1
        if i:
            steps[HB.step_class(p - d['bass'][i - 1][2])] += 1
    return roles, steps


def tables(counts):
    """(role_p, step_p) of summed printed_counts."""
    roles, steps = counts
    role_p = {}
    for pos in HB.POSITIONS:
        n = sum(roles[pos, r] for r in HB.ROLES) or 1
        role_p[pos] = {r: round(roles[pos, r] / n, 3) for r in HB.ROLES}
    n = sum(steps.values()) or 1
    return role_p, {k: round(steps[k] / n, 3) for k in HB.STEPS}


def old_line(d):
    """The old lead-sheet bass (arrange.chord_bass_notes, its lowest note): the chord's bass note per chord and bar."""
    out = []
    for s, e, sp in d['chords']:
        cuts = [s] + [vm.start for vm in d['measures'] if s < vm.start < e] + [e]
        out += [(a, b, HB.LOW + (sp.bass - HB.LOW) % 12) for a, b in zip(cuts, cuts[1:])]
    return out


def compare(line, d):
    """Counter: printed / line / shared onsets, pitch-class hits at every printed onset and at the shared ones."""
    printed = {t: p for t, _, p in d['bass']}
    mine = {s: p for s, _, p in line}
    c = Counter(printed=len(printed), line=len(mine), shared=len(printed.keys() & mine.keys()))
    for t, p in printed.items():
        hit = next((q for s, e, q in line if s <= t < e), None)
        c['pc'] += hit is not None and hit % 12 == p % 12
        c['pc_shared'] += t in mine and mine[t] % 12 == p % 12
    return c


def line_roles(line, d):
    """Counter of (position, role) of a line inside chord regions (the same split as printed_counts)."""
    return printed_counts({**d, 'bass': line})[0]


def summary(c, printed=None, mine=None):
    """One line of percentages of a summed compare() Counter (and the role distance when the role Counters are given)."""
    pct = lambda a, b: 100 * a / max(b, 1)
    roles = '' if printed is None else f'  role distance {100 * role_distance(printed, mine):4.1f} %'
    return (f"onset recall {pct(c['shared'], c['printed']):5.1f} %  precision {pct(c['shared'], c['line']):5.1f} %  "
            f"pitch class {pct(c['pc'], c['printed']):5.1f} % (at shared onsets {pct(c['pc_shared'], c['shared']):5.1f} %)"
            + roles)


def _loo_tables(data, total):
    """Per song the tables of the other songs."""
    out = []
    for d in data:
        roles, steps = printed_counts(d)
        out.append(tables((total[0] - roles, total[1] - steps)))
    return out


def _total(data):
    roles, steps = Counter(), Counter()
    for d in data:
        r, s = printed_counts(d)
        roles += r
        steps += s
    return roles, steps


def score_songs(data, loo, costs):
    """[compare()] per song with its leave-one-out tables and the given costs."""
    return [compare(HB.line(d['melody'], d['chords'], d['measures'], d['length'], costs, *tb), d)
            for d, tb in zip(data, loo)]


def role_distance(printed, mine):
    """Distance of two (position, role) Counters: per position half the L1 distance of the role shares, weighted by
    the printed count of the position (0 = the same distribution, 1 = disjoint)."""
    n = sum(printed.values()) or 1
    out = 0.0
    for pos in HB.POSITIONS:
        a = sum(printed[pos, r] for r in HB.ROLES)
        b = sum(mine[pos, r] for r in HB.ROLES)
        if a and b:
            out += a / n * sum(abs(printed[pos, r] / a - mine[pos, r] / b) for r in HB.ROLES) / 2
        else:
            out += a / n
    return out


def objective(c, printed, mine):
    """What the tuning maximises: the pitch-class share at the printed onsets minus the role distance. Pitch classes
    alone are maximised by repeating the chord's bass note (the most frequent role everywhere), the very one-note line
    bass_hymn is meant to replace; the role term keeps the line moving the way the printed basses do."""
    return c['pc'] / max(c['printed'], 1) - role_distance(printed, mine)


def _score_job(args):
    """Per song (compare() Counter, the line's roles) for one cost setting."""
    data, loo, costs = args
    out = []
    for d, tb in zip(data, loo):
        ln = HB.line(d['melody'], d['chords'], d['measures'], d['length'], costs, *tb)
        out.append((compare(ln, d), line_roles(ln, d)))
    return out


def _sum(rows, skip=None):
    c, r = Counter(), Counter()
    for i, (a, b) in enumerate(rows):
        if i != skip:
            c += a
            r += b
    return c, r


def tune(data, loo, jobs):
    """(leave-one-out (Counter, line roles), the grid optimum on all songs): every song is scored with the costs
    whose objective is best on the other songs."""
    grid = [HB.Costs(**dict(zip(GRID, v))) for v in itertools.product(*GRID.values())]
    with ProcessPoolExecutor(jobs) as ex:
        rows = list(ex.map(_score_job, [(data, loo, c) for c in grid]))
    printed = [printed_counts(d)[0] for d in data]
    all_printed = sum(printed, Counter())
    totals = [_sum(r) for r in rows]
    best = max(range(len(grid)), key=lambda g: objective(totals[g][0], all_printed, totals[g][1]))
    out_c, out_r = Counter(), Counter()
    for i in range(len(data)):
        k = max(range(len(grid)), key=lambda g, i=i: objective(totals[g][0] - rows[g][i][0], all_printed - printed[i],
                                                                totals[g][1] - rows[g][i][1]))
        out_c += rows[k][i][0]
        out_r += rows[k][i][1]
    return (out_c, out_r), grid[best]


def role_table(data, loo):
    """Text table of the role shares per position: printed bass against the line."""
    printed, mine = Counter(), Counter()
    for d, tb in zip(data, loo):
        printed += printed_counts(d)[0]
        mine += line_roles(HB.line(d['melody'], d['chords'], d['measures'], d['length'], None, *tb), d)
    rows = []
    for pos in HB.POSITIONS:
        for name, c in (('printed', printed), ('bass_hymn', mine)):
            n = sum(c[pos, r] for r in HB.ROLES) or 1
            rows.append(f'{pos:5} {name:9} ' + '  '.join(f'{r} {100 * c[pos, r] / n:4.1f}' for r in HB.ROLES))
    return '\n'.join(rows)


def parse_songs(spec):
    out = []
    for part in spec.split(','):
        a, _, b = part.partition('-')
        out += range(int(a), int(b or a) + 1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('songs', nargs='?', default='1-151', help='four-part songs, e.g. 1-151 or 3,17-20')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--config', help='settings file (default sjj_config.json)')
    ap.add_argument('--cache', help='pickle of the extracted songs (reused when it holds the same songs)')
    ap.add_argument('--tables', action='store_true', help='print ROLE_P / STEP_P measured on all the songs')
    ap.add_argument('--tune', action='store_true', help='search the cost grid (leave-one-out)')
    ap.add_argument('--per-song', action='store_true', help='one line per song (tuned costs)')
    ap.add_argument('--jobs', type=int, default=config.default_jobs())
    a = ap.parse_args(argv)
    folder = config.gen_dir(config.load(a.config)) / f'musicxml_{a.lang}'
    data = load_songs(parse_songs(a.songs), folder, a.cache)
    total = _total(data)
    if a.tables:
        role_p, step_p = tables(total)
        print(f'ROLE_P = {role_p}\nSTEP_P = {step_p}')
    loo = _loo_tables(data, total)
    printed = total[0]
    print(f"{len(data)} songs, {sum(len(d['bass']) for d in data)} printed bass onsets")
    c, r = _sum([(compare(ln, d), line_roles(ln, d)) for d in data for ln in [old_line(d)]])
    print('old chord bass    ', summary(c, printed, r))
    for name, costs in (('untuned costs     ', UNTUNED), ('tuned costs       ', HB.Costs())):
        c, r = _sum(_score_job((data, loo, costs)))
        print(name, summary(c, printed, r))
    if a.tune:
        (c, r), best = tune(data, loo, a.jobs)
        print('grid leave-one-out', summary(c, printed, r))
        print('grid optimum      ', asdict(best))
    if a.per_song:
        for d, c in zip(data, score_songs(data, loo, HB.Costs())):
            print(f"{d['n']:3}  {summary(c)}")
    print(role_table(data, loo))


if __name__ == '__main__':
    main()
