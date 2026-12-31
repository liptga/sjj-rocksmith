"""tools/hymn_voices_eval.py on a synthetic plain-data song (the real run needs the 151 four-part MusicXML files)."""
import pickle
from collections import Counter
from fractions import Fraction as Fr

import hymn_voices_eval as HV
from sjjrs import chords as CH
from sjjrs.score import VMeasure

C, G = CH.make_spec(0, 0, ''), CH.make_spec(7, 7, '')


def _n(*notes):
    return [(Fr(s), Fr(e), m) for s, e, m in notes]


def _song(n=1):
    """Two 4/4 bars, chords C | G. At 0: E C E C (root and third doubled, no fifth); at 2 the alto crosses below the
    tenor; at 3 the alto moves where no other voice or chord does; at 4: D G B G."""
    ms = [VMeasure(i, i, Fr(4 * i), Fr(4), (4, 4), 0, i == 0, 0) for i in range(2)]
    return {'n': n, 'measures': ms, 'length': Fr(8), 'chords': [(Fr(0), Fr(4), C), (Fr(4), Fr(8), G)],
            'melody': _n((0, 2, 76), (2, 4, 77), (4, 8, 74)),
            'alto': _n((0, 2, 72), (2, 3, 62), (3, 4, 65), (4, 8, 67)),
            'tenor': _n((0, 4, 64), (4, 8, 59)),
            'bass': _n((0, 2, 48), (2, 4, 52), (4, 8, 43))}


def test_extract_adds_the_printed_inner_voices(song):
    d = HV.extract(song)
    assert d['n'] == song.number
    assert d['melody']
    assert d['bass']
    assert d['alto']
    assert d['tenor']
    assert all(len(x) == 3 for x in d['alto'] + d['tenor'])


def test_onset_counts_on_and_off_the_melody():
    c = HV.onset_counts(_song())
    assert c['alto', 'down', 'melody'] == c['alto', 'down', 'bass'] == c['alto', 'down', 'chord'] == 2
    assert c['alto', 'beat', 'all'] == 2
    assert c['alto', 'beat', 'melody'] == c['alto', 'beat', 'bass'] == 1
    assert c['alto', 'beat', 'none'] == 1
    assert c['alto', 'beat', 'chord'] == 0       # the move at 3
    assert c['tenor', 'down', 'all'] == 2
    assert c['tenor', 'beat', 'all'] == 0
    t = HV.onset_tables(c)
    assert t['alto']['beat'] == {'melody': 0.5, 'bass': 0.5, 'chord': 0.0, 'none': 0.5, 'n': 2}
    assert t['alto']['any']['n'] == 4
    assert t['alto']['any']['none'] == 0.25
    assert t['tenor']['off']['n'] == 0
    assert t['tenor']['off']['none'] == 0.0


def test_role_and_step_tables():
    roles = HV.role_counts(_song())
    assert roles == Counter({('alto', 'down', 'bass'): 2, ('alto', 'beat', 'passing'): 2,
                             ('tenor', 'down', 'third'): 2})
    rt = HV.role_tables(roles)
    assert rt['alto']['beat']['passing'] == 1.0
    assert rt['tenor']['off']['bass'] == 0.0
    steps = HV.step_counts(_song())
    assert steps == Counter({('alto', 'sixth'): 1, ('alto', 'third'): 1, ('alto', 'step'): 1, ('tenor', 'third'): 1})
    assert HV.step_tables(steps)['alto']['third'] == round(1 / 3, 3)


def test_spacing_crossings_and_ranges():
    c, pitches = HV.spacing_counts(_song())
    assert c['points'] == 4                                          # the onsets 0, 2, 3, 4
    assert c[('soprano', 'alto'), '3-4'] == 1
    assert c[('soprano', 'alto'), '>12'] == 1
    assert c[('alto', 'tenor'), 'crossed'] == 1
    assert c[('alto', 'tenor'), '0-2'] == 1
    assert c[('tenor', 'bass'), '8-12'] == 2
    assert c[('tenor', 'bass'), '>12'] == 2
    assert c['crossing', 'alto below tenor'] == 1
    assert c['crossing', 'tenor below bass'] == 0
    bins, cross, ranges = HV.spacing_tables(c, pitches)
    assert bins['alto-tenor']['crossed'] == 0.25
    assert cross['alto below tenor'] == 0.25
    assert ranges['alto'] == (62, 62, 72, 72)
    assert ranges['tenor'] == (59, 59, 64, 64)
    assert HV.spacing_tables(Counter(), {'alto': [], 'tenor': []})[2]['alto'] == (None, None, None, None)
    d = {**_song(), 'bass': _n((0, 1, 48))}                          # the bass silent from 1: points 0 only
    assert HV.spacing_counts(d)[0]['points'] == 1


def test_doubling_counts_a_doubled_root_and_a_missing_fifth():
    c = HV.doubling_counts(_song())
    assert c['chords'] == 2
    assert c['root', 2] == 2
    assert c['third', 2] == 1
    assert c['third', 1] == 1
    assert c['fifth', 0] == 1
    assert c['fifth', 1] == 1
    assert c['nonchord', 0] == 2
    assert not any(k[0] == 'seventh' for k in c if isinstance(k, tuple))  # neither chord has a seventh
    t = HV.doubling_tables(c)
    assert t['root'][2] == 1.0
    assert t['fifth'][0] == 0.5
    assert t['seventh']['n'] == 0
    d = {**_song(), 'alto': _n((0, 4, 74), (4, 8, 67))}                # D over C: a voice on no chord tone
    assert HV.doubling_counts(d)['nonchord', 1] == 1


def test_rule_counts_recall_precision_and_lone_moves():
    d = _song()
    c = HV.rule_counts(d, d['bass'])
    # rule onsets 0, 2, 4 (melody / bass / chord); printed 0, 2, 3, 4; the alto moves alone at 2 and 3
    assert c == Counter({('down', 'hit'): 2, ('beat', 'hit'): 1, ('beat', 'miss'): 1, ('beat', 'alone'): 2})
    extra = HV.rule_counts({**d, 'melody': d['melody'] + _n((7.5, 8, 72))}, d['bass'])   # an off-beat no voice has
    assert extra['off', 'extra'] == 1
    assert extra['off', 'hit'] == 0
    t = HV.rule_tables(c + extra)
    assert t['beat'] == {'recall': 0.5, 'precision': 1.0, 'alone': 1.0, 'n': 4}
    assert t['off'] == {'recall': 0.0, 'precision': 0.0, 'alone': 0.0, 'n': 0}
    assert t['any']['recall'] == 0.75
    assert t['any']['precision'] == round(6 / 7, 3)
    assert t['any']['n'] == 8
    assert HV.rule_counts({**d, 'alto': _n((0.25, 1, 72))}, d['bass'])['other', 'miss'] == 1


def test_rule_report_with_both_basses():
    out = HV.rule_report([_song()])
    assert 'ONSET RULE' in out
    assert 'hymn bass' in out
    assert 'printed bass' in out


def test_report_sums_the_songs():
    out = HV.report([_song(1), _song(2)])
    assert out.startswith('2 songs, 8 alto and 4 tenor onsets')
    for key in ('ONSETS', 'ROLE_P', 'STEP_P', 'SPACING (8 points)', 'CROSSINGS', 'RANGES', 'DOUBLING (4 chord'):
        assert key in out, key


def test_load_songs_reuses_its_cache(monkeypatch, tmp_path):
    cache = tmp_path / 'c.pkl'
    monkeypatch.setattr(HV, 'locate_song', lambda data, lang, n: (data, lang, n))
    monkeypatch.setattr(HV, 'SongScore', lambda *a: a)
    monkeypatch.setattr(HV, 'extract', lambda a: {'n': a[2], 'lang': a[1]})
    folder = tmp_path / 'musicxml_H'
    assert HV.load_songs([1, 2], folder, cache) == [{'n': 1, 'lang': 'H'}, {'n': 2, 'lang': 'H'}]
    cache.write_bytes(pickle.dumps([{'n': 1, 'lang': 'cached'}, {'n': 2, 'lang': 'cached'}]))
    assert HV.load_songs([1, 2], folder, cache)[0]['lang'] == 'cached'
    assert HV.load_songs([3], folder, cache) == [{'n': 3, 'lang': 'H'}]
    assert HV.load_songs([4], folder)[0]['n'] == 4


def test_main_prints_the_tables(monkeypatch, capsys, tmp_path):
    seen = []
    monkeypatch.setattr(HV, 'load_songs', lambda songs, folder, cache: seen.append(folder) or [_song(n) for n in songs])
    HV.main(['1-2', '--tables', '--folder', str(tmp_path)])
    assert 'ROLE_P' in capsys.readouterr().out
    assert seen[-1] == tmp_path
    HV.main(['1', '--rule', '--folder', str(tmp_path)])
    out = capsys.readouterr().out
    assert 'ONSET RULE' in out
    assert 'ROLE_P' not in out
    HV.main(['3'])
    assert '1 songs (add --tables' in capsys.readouterr().out
    assert seen[-1].name == 'musicxml_H'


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


def test_compare_an_exact_hit_an_octave_off_a_miss_and_a_parallel_fifth():
    d = _song()
    gen = {'alto': _n((0, 4, 72), (4, 8, 67)), 'tenor': _n((0, 4, 52), (4, 8, 60))}
    bass = _n((0, 4, 45), (4, 8, 53))                          # tenor-bass 52-45 -> 60-53: a parallel fifth
    c = HV.compare(gen, d, bass)
    # alto: printed 72 / 62 / 65 / 67 at 0 / 2 / 3 / 4: exact hits at 0 and 4, misses at 2 and 3
    assert (c['alto', 'exact'], c['alto', 'pc'], c['alto', 'near']) == (2, 2, 2)
    # tenor: printed 64 at 0 (52: the pitch class an octave off), 59 at 4 (60: within two semitones only)
    assert (c['tenor', 'exact'], c['tenor', 'pc'], c['tenor', 'near']) == (0, 1, 1)
    assert (c['alto', 'printed'], c['alto', 'line'], c['alto', 'shared']) == (4, 2, 2)
    assert (c['tenor', 'printed'], c['tenor', 'line'], c['tenor', 'shared']) == (2, 2, 2)
    assert c['parallels'] == 1
    assert c['crossings'] == 0
    assert c['onsets'] == 4
    assert c['printed_parallels'] == 0
    assert c['printed_onsets'] == 6
    out = HV.summary(c)
    assert 'exact 33.3' in out
    assert 'pc 50.0' in out
    assert 'crossings 0' in out
    assert 'par/100 25.00' in out
    assert HV.compare({'alto': [], 'tenor': []}, d, bass)['alto', 'pc'] == 0


def test_motion_counts_crossings_and_doubled_lines():
    up = {'soprano': _n((0, 1, 72), (1, 2, 74)), 'alto': _n((0, 1, 67), (1, 2, 69)),
          'tenor': _n((0, 1, 60), (1, 2, 62)), 'bass': _n((0, 1, 60), (1, 2, 62))}
    # soprano-tenor and soprano-bass in octaves, alto-tenor and alto-bass in fifths, soprano-alto in fourths (fine);
    # tenor = bass in unison is one doubled line, not counted
    assert HV.motion_counts(up) == (0, 4)
    crossed = {**up, 'alto': _n((0, 2, 58))}                    # the alto below the tenor at both onsets
    assert HV.motion_counts(crossed)[0] == 2
    assert HV.motion_counts({**up, 'bass': []}) == (0, 2)


def test_role_distance_and_objective():
    printed = Counter({('alto', 'down', 'third'): 2, ('tenor', 'down', 'root'): 2})
    assert HV.role_distance(printed, printed) == 0
    assert HV.role_distance(printed, Counter({('alto', 'down', 'fifth'): 1, ('tenor', 'down', 'root'): 1})) == 0.5
    c = Counter({('alto', 'printed'): 2, ('tenor', 'printed'): 2, ('alto', 'pc'): 2, ('tenor', 'exact'): 1,
                 ('tenor', 'pc'): 1})
    assert HV.objective(c, printed, printed) == 0.75 + 0.25
    assert 'role dist a  0.0 t  0.0' in HV.summary(c, printed, printed)


def _three():
    second = {**_song(2), 'alto': _n((0, 4, 67), (4, 8, 62)), 'tenor': _n((0, 4, 60), (4, 8, 55))}
    third = {**_song(3), 'tenor': _n((0, 2, 55), (2, 4, 57), (4, 8, 59))}
    return [_song(1), second, third]


def test_leave_one_out_tables_of_three_songs():
    data = _three()
    loo = HV.loo_tables(data)
    for i in range(3):
        rest = [d for j, d in enumerate(data) if j != i]
        roles = sum((HV.role_counts(d) for d in rest), Counter())
        steps = sum((HV.step_counts(d) for d in rest), Counter())
        assert loo[i] == HV.voice_tables(roles, steps)
    assert all(set(tb) == {'alto', 'tenor'} for pair in loo for tb in pair)
    assert loo[0] != loo[1] != loo[2]


def test_score_rows_with_both_basses_and_the_grid(monkeypatch):
    monkeypatch.setattr(HV, 'ProcessPoolExecutor', _Pool)
    monkeypatch.setattr(HV, 'GRID', {'interval': (0.5, 1.0), 'range': (0.5,), 'parallel': (4.0,), 'passing': (2.0,)})
    data = _three()
    out = HV.score_report(data, 2, grid=True)
    assert all('hymn' in d for d in data)
    for row in ('close_voicing  hymn', 'close_voicing  printed', 'untuned costs  hymn', 'tuned costs    printed',
                'grid (loo)', 'grid optimum'):
        assert row in out, row
    loo = HV.loo_tables(data)
    rows = HV._run(data, loo, [(None, 'printed'), (HV.HVO.Costs(), 'hymn')], 2)
    assert [r[0]['alto', 'printed'] for r in rows[0]] == [4, 2, 4]
    assert rows[0] == HV._score_job((data, loo, None, 'printed'))
    (c, _), best = HV.tune(data, loo, 1)
    assert c['alto', 'printed'] == 10
    assert best.interval in (0.5, 1.0)


def test_main_scores(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(HV, 'load_songs', lambda songs, folder, cache: [_song(n) for n in songs])
    monkeypatch.setattr(HV, 'ProcessPoolExecutor', _Pool)
    monkeypatch.setattr(HV, 'GRID', {'interval': (1.0,), 'range': (0.5,), 'parallel': (4.0,), 'passing': (2.0,)})
    HV.main(['1-2', '--score', '--jobs', '1', '--folder', str(tmp_path)])
    out = capsys.readouterr().out
    assert 'INNER VOICES (2 songs' in out
    assert 'grid' not in out
    HV.main(['1', '--tune', '--jobs', '1', '--folder', str(tmp_path)])
    assert 'grid optimum' in capsys.readouterr().out
