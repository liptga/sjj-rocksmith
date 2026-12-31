"""Mutation step 23: totals, percentiles, doubling tables, report layout, generate, motion and compare counts of
tools/hymn_voices_eval.py."""
from collections import Counter
from fractions import Fraction as Fr

import hymn_voices_eval as HV
from sjjrs import chords as CH
from sjjrs.score import VMeasure

C = CH.make_spec(0, 0, '')


def _n(*notes):
    return [(Fr(s), Fr(e), m) for s, e, m in notes]


def _song():
    """Two 4/4 bars, chords C | C; every voice one long note per bar."""
    ms = [VMeasure(i, i, Fr(4 * i), Fr(4), (4, 4), 0, i == 0, 0) for i in range(2)]
    return {'n': 1, 'measures': ms, 'length': Fr(8), 'chords': [(Fr(0), Fr(4), C), (Fr(4), Fr(8), C)],
            'melody': _n((0, 4, 76), (4, 8, 74)), 'alto': _n((0, 4, 72), (4, 8, 67)),
            'tenor': _n((0, 4, 64), (4, 8, 59)), 'bass': _n((0, 4, 48), (4, 8, 43))}


def test_totals_sums_every_song():
    d = _song()
    t = HV.totals([d, d])
    assert t['onsets'] == HV.onset_counts(d) + HV.onset_counts(d)
    assert t['roles'] == HV.role_counts(d) + HV.role_counts(d)
    assert t['steps'] == HV.step_counts(d) + HV.step_counts(d)
    assert t['steps']['alto', HV.HB.step_class(-5)] == 2
    assert t['pitches'] == {'alto': [72, 67, 72, 67], 'tenor': [64, 59, 64, 59]}


def test_percentile_and_ranges():
    assert HV._percentile([1, 2, 3], 1.0) == 3                    # the index is capped at the last element
    assert HV._percentile([], 0.5) is None
    ps = list(range(100))
    *_, ranges = HV.spacing_tables(Counter({'points': 1}), {'alto': ps})
    assert ranges == {'alto': (0, 5, 95, 99)}


def test_doubling_tables_exact():
    dbl = Counter({('root', 1): 1, ('root', 3): 3, ('root', 4): 7, ('third', 2): 2,
                   ('nonchord', 0): 3, ('nonchord', 1): 1, ('nonchord', 4): 2, 'chords': 4})
    out = HV.doubling_tables(dbl)
    assert out['root'] == {0: 0.0, 1: 0.25, 2: 0.0, 3: 0.75, 'n': 4}
    assert out['third'] == {0: 0.0, 1: 0.0, 2: 1.0, 3: 0.0, 'n': 2}
    assert out['fifth'] == {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0, 'n': 0}
    assert out['nonchord'] == {0: 0.75, 1: 0.25, 2: 0.0, 3: 0.0, 4: 0.5}
    assert set(out) == {'root', 'third', 'fifth', 'seventh', 'nonchord'}


def test_report_layout():
    d = _song()
    out = HV.report([d])
    lines = out.split('\n')
    assert 'XX' not in out
    assert lines[0] == '1 songs, 2 alto and 2 tenor onsets'
    assert lines[1] == 'ONSETS (share of the onsets at a position on a melody / bass onset / chord change / none)'
    row = HV.onset_tables(HV.totals([d])['onsets'])['alto']['down']
    assert lines[2].startswith('  alto  down  n=')
    assert lines[2].endswith('  '.join(f'{k} {row[k]:.3f}' for k in HV.ONSET_KINDS))
    assert lines[2].count('XX') == 0
    assert lines[-1].startswith('DOUBLING (')


def test_with_hymn_bass_keeps_an_existing_line(monkeypatch):
    monkeypatch.setattr(HV.HB, 'line', lambda *a: ('line',) + a[2:])
    have, lack = {**_song(), 'hymn': 'mine'}, _song()
    out = HV.with_hymn_bass([have, lack])
    assert out == [have, lack]
    assert have['hymn'] == 'mine'
    assert lack['hymn'] == ('line', lack['measures'], lack['length'])


def test_generate_dispatch(monkeypatch):
    calls = []
    monkeypatch.setattr(HV.HVO, 'close_voicing', lambda *a: calls.append(('close',) + a) or 'closed')
    monkeypatch.setattr(HV.HVO, 'lines', lambda *a: calls.append(('lines',) + a) or 'lined')
    d = _song()
    args = (d['melody'], d['chords'], d['measures'], d['length'], 'BASS')
    assert HV.generate(d, 'BASS', None, ('RP', 'SP')) == 'closed'
    assert HV.generate(d, 'BASS', 'COSTS', ('RP', 'SP')) == 'lined'
    assert calls == [('close',) + args, ('lines',) + args + ('COSTS', 'RP', 'SP')]


def _four(s, a, t, b):
    """Voices of two quarter-note points from the (first, second) pitches of each voice."""
    return {name: _n((0, 1, x[0]), (1, 2, x[1])) for name, x in
            (('soprano', s), ('alto', a), ('tenor', t), ('bass', b))}


def test_motion_counts_octaves_from_a_unison():
    voices = _four((60, 72), (60, 48), (55, 55), (40, 40))
    # soprano and alto start in unison and move in parallel octaves apart: counted; the tenor above the bass is
    # not crossed, the alto below the tenor at the second point is a crossing
    assert HV.motion_counts(voices) == (1, 1)


def test_compare_counts():
    d = {**_song(), 'melody': _n((0, 1, 60), (1, 2, 72)),
         'alto': _n((0, 1, 60), (1, 2, 48), (2, 3, 60), (3, 4, 60)),
         'tenor': _n((0, 1, 55), (1, 2, 55)), 'bass': _n((0, 1, 40), (1, 2, 40))}
    gen = {'alto': _n((0, 1, 60), (1, 2, 48), (2, 3, 63), (3, 4, 72)), 'tenor': _n((0, 1, 55), (1, 2, 50))}
    c = HV.compare(gen, d, d['bass'])
    assert (c['alto', 'printed'], c['alto', 'line'], c['alto', 'shared']) == (4, 4, 4)
    assert (c['tenor', 'printed'], c['tenor', 'line'], c['tenor', 'shared']) == (2, 2, 2)
    assert (c['alto', 'exact'], c['alto', 'pc'], c['alto', 'near']) == (2, 3, 2)
    assert (c['tenor', 'exact'], c['tenor', 'pc'], c['tenor', 'near']) == (1, 1, 1)
    assert (c['crossings'], c['parallels'], c['printed_parallels']) == (1, 1, 1)
    assert (c['onsets'], c['printed_onsets']) == (6, 6)


def test_compare_near_boundary():
    d = {**_song(), 'alto': _n((0, 1, 60), (1, 2, 60), (2, 3, 60)), 'tenor': []}
    gen = {'alto': _n((0, 1, 62), (1, 2, 63), (2, 3, 58)), 'tenor': []}
    c = HV.compare(gen, d, d['bass'])
    assert c['alto', 'near'] == 2                                   # 2 semitones is near, 3 is not
    assert c['alto', 'exact'] == 0


def test_pct_and_by_voice():
    assert HV._pct(Counter({('alto', 'k'): 1, ('alto', 'n'): 1}), 'k', 'n') == 100
    assert HV._pct(Counter(), 'k', 'n') == 0
    roles = Counter({('alto', 'down', 'root'): 2, ('tenor', 'up', 'third'): 3})
    assert HV._by_voice(roles, 'alto') == Counter({('down', 'root'): 2})
