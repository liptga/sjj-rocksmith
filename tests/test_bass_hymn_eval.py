"""tools/bass_hymn_eval.py on synthetic songs (the real run needs the 151 four-part MusicXML files)."""
import pickle
from types import SimpleNamespace
from collections import Counter
from fractions import Fraction as Fr

import pytest

import bass_hymn_eval as HE
from sjjrs import chords as CH
from sjjrs import hymnbass as HB
from sjjrs.score import VMeasure

C, G = CH.make_spec(0, 0, ''), CH.make_spec(7, 7, '')


def _song(n=1):
    """A two-bar song: printed bass C E | G G, chords C | G."""
    ms = [VMeasure(i, i, Fr(4 * i), Fr(4), (4, 4), 0, i == 0, 0) for i in range(2)]
    melody = [(Fr(t), Fr(t + 1), 72 - t) for t in range(8)]
    return {'n': n, 'melody': melody, 'chords': [(Fr(0), Fr(4), C), (Fr(4), Fr(8), G)], 'measures': ms,
            'length': Fr(8), 'bass': [(Fr(0), Fr(2), 48), (Fr(2), Fr(4), 52), (Fr(4), Fr(6), 43), (Fr(6), Fr(8), 43)]}


class _Pool:
    """A ProcessPoolExecutor stand-in that runs in the test process."""
    def __init__(self, jobs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def map(self, f, items):
        return [f(x) for x in items]


def test_extract_reads_melody_chords_and_printed_bass(song):
    d = HE.extract(song)
    assert d['n'] == song.number
    assert d['measures'] == list(song.measures)
    assert d['length'] == song.length
    assert d['melody']
    assert d['chords']
    assert d['bass']
    assert all(len(b) == 3 for b in d['bass'])


def test_printed_counts_and_tables():
    roles, steps = HE.printed_counts(_song())
    assert roles == Counter({('beat', 'third'): 1, ('beat', 'bass'): 1})   # the chord starts are left out
    assert steps == Counter({'third': 1, 'sixth': 1, 'repeat': 1})       # C-E, E-G (down 9), G-G
    role_p, step_p = HE.tables((roles, steps))
    assert role_p['beat']['third'] == 0.5
    assert role_p['off']['bass'] == 0
    assert step_p['third'] == round(1 / 3, 3)
    assert HE.tables((Counter(), Counter()))[1]['step'] == 0


def test_old_line_and_compare():
    d = _song()
    old = HE.old_line(d)
    assert [(s, p % 12) for s, _, p in old] == [(0, 0), (4, 7)]
    c = HE.compare(old, d)
    assert c == Counter(printed=4, line=2, shared=2, pc=3, pc_shared=2)
    assert HE.compare([], d)['pc'] == 0
    assert 'recall  50.0 %' in HE.summary(c)
    assert 'pitch class  75.0 %' in HE.summary(c)
    assert 'role distance' in HE.summary(c, Counter({('beat', 'bass'): 1}), Counter({('beat', 'bass'): 1}))


def test_role_distance_and_objective():
    a = Counter({('beat', 'bass'): 3, ('beat', 'third'): 1})
    assert HE.role_distance(a, a) == 0
    assert HE.role_distance(a, Counter({('beat', 'fifth'): 2})) == 1
    assert HE.role_distance(a, Counter()) == 1                               # nothing on a printed position
    assert HE.role_distance(Counter(), a) == 0
    assert HE.objective(Counter(pc=3, printed=4), a, a) == 0.75


def test_scores_with_leave_one_out_tables():
    data = [_song(1), _song(2)]
    total = HE._total(data)
    loo = HE._loo_tables(data, total)
    assert loo[0] == HE.tables(HE.printed_counts(data[1]))
    rows = HE.score_songs(data, loo, HB.Costs())
    assert [r['printed'] for r in rows] == [4, 4]
    c, r = HE._sum(HE._score_job((data, loo, HB.Costs())), skip=1)
    assert c['printed'] == 4
    assert sum(r.values()) > 0
    assert 'printed' in HE.role_table(data, loo)


def test_tune_picks_per_song_the_costs_best_on_the_others(monkeypatch):
    monkeypatch.setattr(HE, 'ProcessPoolExecutor', _Pool)
    monkeypatch.setattr(HE, 'GRID', {'interval': (0.5, 1.0), 'parallel': (1.0,), 'doubled_third': (0.0,),
                                     'contrary': (0.0,), 'passing': (2.0,)})
    data = [_song(1), _song(2), _song(3)]
    loo = HE._loo_tables(data, HE._total(data))
    (c, r), best = HE.tune(data, loo, 1)
    assert c['printed'] == 12
    assert best.interval in (0.5, 1.0)


def test_parse_songs():
    assert HE.parse_songs('3,17-19') == [3, 17, 18, 19]


def test_load_songs_reuses_its_cache(monkeypatch, tmp_path):
    cache = tmp_path / 'c.pkl'
    monkeypatch.setattr(HE, 'locate_song', lambda data, lang, n: (data, lang, n))
    monkeypatch.setattr(HE, 'SongScore', lambda *a: a)
    monkeypatch.setattr(HE, 'extract', lambda a: {'n': a[2], 'lang': a[1], 'data': a[0]})
    folder = tmp_path / 'a_b_H'                                                # the language is the last '_' part
    built = [{'n': 1, 'lang': 'H', 'data': tmp_path}, {'n': 2, 'lang': 'H', 'data': tmp_path}]
    assert HE.load_songs([1, 2], folder, cache) == built
    assert pickle.loads(cache.read_bytes()) == built
    cache.write_bytes(pickle.dumps([{'n': 1, 'lang': 'cached'}, {'n': 2, 'lang': 'cached'}]))
    assert HE.load_songs([1, 2], folder, cache)[0]['lang'] == 'cached'
    assert HE.load_songs([3], folder, cache) == [{'n': 3, 'lang': 'H', 'data': tmp_path}]       # other songs: rebuilt
    assert HE.load_songs([4], folder)[0]['n'] == 4


@pytest.mark.parametrize('flags', [[], ['--tables', '--tune', '--per-song']])
def test_main_prints_the_comparison(monkeypatch, capsys, flags):
    monkeypatch.setattr(HE, 'load_songs', lambda songs, folder, cache: [_song(n) for n in songs])
    monkeypatch.setattr(HE, 'ProcessPoolExecutor', _Pool)
    monkeypatch.setattr(HE, 'GRID', {'interval': (1.0,), 'parallel': (1.0,), 'doubled_third': (0.0,),
                                     'contrary': (0.0,), 'passing': (2.0,)})
    HE.main(['1-2', *flags])
    out = capsys.readouterr().out
    assert '2 songs, 8 printed bass onsets' in out
    assert 'old chord bass' in out
    assert 'tuned costs' in out
    assert ('ROLE_P' in out) == bool(flags)
    assert ('grid optimum' in out) == bool(flags)


def _repeat_song(n=2):
    """Like _song, but the printed bass repeats C four times in the first bar."""
    return {**_song(n), 'bass': [(Fr(t), Fr(t + 1), 48) for t in range(4)]}


def test_extract_keeps_the_full_chord_spec(monkeypatch):
    ev = SimpleNamespace(start=Fr(0), end=Fr(1), pitches=[48])
    ch = SimpleNamespace(start=Fr(0), root=0, bass=0, suffix='7', name='C7')
    song = SimpleNamespace(number=5, lh_events=[ev], chords=[ch], length=Fr(4), measures=[])
    monkeypatch.setattr(HE.AR, 'melody_events', lambda s: [(Fr(0), Fr(1), 72)])
    d = HE.extract(song)
    assert d['chords'] == [(Fr(0), Fr(4), CH.make_spec(0, 0, '7'))]          # not reduced to a triad
    assert d['melody'] == [(Fr(0), Fr(1), 72)]


def test_printed_counts_add_up_and_off_grid_is_off():
    roles, steps = HE.printed_counts(_repeat_song())
    assert roles == Counter({('beat', 'bass'): 3})
    assert steps == Counter({'repeat': 3})
    d = {**_song(), 'bass': [(Fr(0), Fr(1, 3), 48), (Fr(1, 3), Fr(1), 48)]}
    assert HE.printed_counts(d)[0] == Counter({('off', 'bass'): 1})


def test_tables_round_to_three_decimals():
    role_p, _ = HE.tables((Counter({('beat', 'bass'): 1, ('beat', 'third'): 1, ('beat', 'fifth'): 1}), Counter()))
    assert role_p['beat']['bass'] == 0.333


def test_line_roles_counts_the_given_line_not_the_printed_bass():
    d = _song()
    line = [(Fr(0), Fr(1), 48), (Fr(1), Fr(2), 52)]
    assert HE.line_roles(line, d) == Counter({('beat', 'third'): 1})


def test_summary_exact_text():
    c = Counter(printed=8, line=5, shared=4, pc=6, pc_shared=2)
    base = 'onset recall  50.0 %  precision  80.0 %  pitch class  75.0 % (at shared onsets  50.0 %)'
    assert HE.summary(c) == base
    one = Counter(printed=1, line=1, shared=1, pc=1, pc_shared=1)
    assert HE.summary(one).startswith('onset recall 100.0 %  precision 100.0 %  pitch class 100.0 % (at shared onsets 100.0 %)')
    got = HE.summary(c, Counter({('beat', 'bass'): 1}), Counter({('beat', 'fifth'): 1}))
    assert got == base + '  role distance 100.0 %'


def test_loo_tables_subtract_the_own_song_from_the_total():
    data = [_song(1), _repeat_song(2)]
    loo = HE._loo_tables(data, HE._total(data))
    assert loo[0] == HE.tables(HE.printed_counts(data[1]))
    assert loo[1] == HE.tables(HE.printed_counts(data[0]))


def test_score_songs_and_score_job_pass_costs_and_tables_to_the_line(monkeypatch):
    calls = []
    monkeypatch.setattr(HE.HB, 'line', lambda *a: calls.append(a) or [])
    data = [_song(1)]
    costs = HB.Costs(interval=9.0)
    tb = ({'x': 1}, {'y': 2})
    HE.score_songs(data, [tb], costs)
    HE._score_job((data, [tb], costs))
    assert len(calls) == 2
    for a in calls:
        assert a[4] is costs
        assert a[5:] == tb


def test_role_distance_sums_over_positions_and_objective_subtracts():
    printed = Counter({('down', 'bass'): 1, ('beat', 'bass'): 1})
    mine = Counter({('down', 'fifth'): 1, ('beat', 'fifth'): 1})
    assert HE.role_distance(printed, mine) == 1
    a = Counter({('beat', 'bass'): 3, ('beat', 'third'): 1})
    assert HE.objective(Counter(pc=1, printed=1), a, Counter({('beat', 'fifth'): 2})) == 0


def test_sum_skips_only_the_given_row_and_adds_the_rest():
    rows = [(Counter(a=1), Counter(x=10)), (Counter(a=2), Counter(x=20)), (Counter(a=4), Counter(x=40))]
    assert HE._sum(rows) == (Counter(a=7), Counter(x=70))
    assert HE._sum(rows, skip=1) == (Counter(a=5), Counter(x=50))


def test_tune_uses_the_jobs_and_the_exact_objective_arguments(monkeypatch):
    # table[g][i] = (compare counter, line roles) of song i with grid cost g; the objective is made transparent
    table = [[(5, 2), (3, 3), (6, 6)], [(1, 0), (1, 9), (0, 0)], [(3, 5), (7, 3), (8, 6)], [(1, 0), (8, 4), (4, 2)]]
    jobs = []

    class Pool(_Pool):
        def __init__(self, n):
            jobs.append(n)

    def job(args):
        g = [1.0, 2.0, 3.0, 4.0].index(args[2].interval)
        return [(Counter(v=v), Counter(m=m)) for v, m in table[g]]

    monkeypatch.setattr(HE, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(HE, '_score_job', job)
    monkeypatch.setattr(HE, 'objective', lambda c, printed, mine: -abs(c['v'] + 2 * mine['m'] - sum(printed.values())))
    monkeypatch.setattr(HE, 'GRID', {'interval': (1.0, 2.0, 3.0, 4.0), 'parallel': (1.0,), 'doubled_third': (0.0,),
                                     'contrary': (0.0,), 'passing': (2.0,)})
    data = [_song(1), _repeat_song(2), _song(3)]       # printed role counts 2, 3, 2 (step counts 3, 3, 3)
    (c, r), best = HE.tune(data, [None] * 3, 7)
    assert jobs == [7]
    assert best.interval == 2.0
    assert c['v'] == 6
    assert r['m'] == 11


def test_role_table_adds_up_all_songs(monkeypatch):
    lines = iter([[(Fr(0), Fr(1), 48), (Fr(1), Fr(2), 52)], [(Fr(0), Fr(1), 48), (Fr(1), Fr(2), 48)]])
    monkeypatch.setattr(HE.HB, 'line', lambda *a: next(lines))
    out = HE.role_table([_song(1), _repeat_song(2)], [({}, {})] * 2)
    beat = [r.split() for r in out.split('\n') if r.startswith('beat')]
    assert beat[0][2:4] + beat[0][6:8] == ['bass', '80.0', 'third', '20.0']     # 4 bass + 1 third printed
    assert beat[1][2:4] + beat[1][6:8] == ['bass', '50.0', 'third', '50.0']     # one of each in the two lines


def test_role_table_exact_text_and_line_arguments(monkeypatch):
    calls = []
    line = [(Fr(0), Fr(1), 48), (Fr(1), Fr(2), 52)]

    def fake(*a):
        calls.append(a)
        return line

    monkeypatch.setattr(HE.HB, 'line', fake)
    tb = ({'x': 1}, {'y': 2})
    out = HE.role_table([_song(1), _song(2)], [tb, tb])
    assert len(calls) == 2
    assert all(a[4] is None and a[5:] == tb for a in calls)
    zeros = '  '.join(f'{r} {0:4.1f}' for r in HB.ROLES)

    def row(pos, name, **share):
        return f'{pos:5} {name:9} ' + '  '.join(f'{r} {share.get(r, 0):4.1f}' for r in HB.ROLES)

    assert out == '\n'.join([row('down', 'printed'), row('down', 'bass_hymn'),
                             row('beat', 'printed', bass=50, third=50), row('beat', 'bass_hymn', third=100),
                             row('off', 'printed'), row('off', 'bass_hymn')])
    assert zeros in out


def _run_main(monkeypatch, argv):
    """main() with the song loading, the config and the process pool replaced; returns what they were called with."""
    calls = {}

    class Pool(_Pool):
        def __init__(self, jobs):
            calls['jobs'] = jobs

    def load(songs, folder, cache):
        calls['load'] = (songs, folder, cache)
        return [_song(n) for n in songs]

    monkeypatch.setattr(HE.config, 'load', lambda path: calls.setdefault('cfg', []).append(path) or 'CFG')
    monkeypatch.setattr(HE.config, 'gen_dir', lambda cfg: calls.setdefault('gen', []).append(cfg) or HE.Path('gen'))
    monkeypatch.setattr(HE.config, 'default_jobs', lambda: 7)
    monkeypatch.setattr(HE, 'load_songs', load)
    monkeypatch.setattr(HE, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(HE, 'GRID', {'interval': (1.0,), 'parallel': (1.0,), 'doubled_third': (0.0,),
                                     'contrary': (0.0,), 'passing': (2.0,)})
    HE.main(argv)
    return calls


def test_main_arguments_and_defaults(monkeypatch, capsys):
    calls = _run_main(monkeypatch, [])
    assert calls['cfg'] == [None]
    assert calls['gen'] == ['CFG']
    assert calls['load'] == (list(range(1, 152)), HE.Path('gen') / 'musicxml_H', None)
    capsys.readouterr()
    calls = _run_main(monkeypatch, ['3,5-6', '--lang', 'E', '--config', 'c.json', '--cache', 'p.pkl', '--tune',
                                    '--jobs', '3'])
    assert calls['cfg'] == ['c.json']
    assert calls['load'] == ([3, 5, 6], HE.Path('gen') / 'musicxml_E', 'p.pkl')
    assert calls['jobs'] == 3                      # an int, from the option
    capsys.readouterr()
    assert _run_main(monkeypatch, ['1', '--tune'])['jobs'] == 7        # the default comes from config.default_jobs()


def test_main_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        HE.main(['-h'])
    out = capsys.readouterr().out
    lines = [ln.strip() for ln in out.split('\n')]
    assert HE.__doc__.split('\n')[0] in lines                  # the description is a line of its own
    for text in ('four-part songs, e.g. 1-151 or 3,17-20', 'settings file (default sjj_config.json)',
                 'pickle of the extracted songs (reused when it holds the same songs)',
                 'print ROLE_P / STEP_P measured on all the songs', 'search the cost grid (leave-one-out)',
                 'one line per song (tuned costs)'):
        assert any(ln == text or ln.endswith('  ' + text) for ln in lines), text      # exact, not just contained
    assert '--lang LANG' in out
    assert '--jobs JOBS' in out


def test_main_exact_output(monkeypatch, capsys):
    _run_main(monkeypatch, ['1-2', '--tune', '--per-song'])
    out = capsys.readouterr().out.split('\n')
    data = [_song(1), _song(2)]
    total = HE._total(data)
    loo = HE._loo_tables(data, total)
    printed = total[0]
    c, r = HE._sum([(HE.compare(ln, d), HE.line_roles(ln, d)) for d in data for ln in [HE.old_line(d)]])
    want = ['2 songs, 8 printed bass onsets', 'old chord bass     ' + HE.summary(c, printed, r)]
    for name, costs in (('untuned costs     ', HE.UNTUNED), ('tuned costs       ', HB.Costs())):
        c, r = HE._sum(HE._score_job((data, loo, costs)))
        want.append(name + ' ' + HE.summary(c, printed, r))
    (c, r), best = HE.tune(data, loo, 1)
    want += ['grid leave-one-out ' + HE.summary(c, printed, r), 'grid optimum       ' + str(HE.asdict(best))]
    for d, cc in zip(data, HE.score_songs(data, loo, HB.Costs())):
        want.append(f"{d['n']:3}  {HE.summary(cc)}")
    want += HE.role_table(data, loo).split('\n') + ['']
    assert out == want
