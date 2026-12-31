"""Mutation step 22: the edge cases of tools/hymn_voices_eval.py (counts, bins, crossings, doubling, report layout)."""
import pickle
from collections import Counter
from fractions import Fraction as Fr

import hymn_voices_eval as HV
from sjjrs import chords as CH
from sjjrs.score import VMeasure

C = CH.make_spec(0, 0, '')


def _n(*notes):
    return [(Fr(s), Fr(e), m) for s, e, m in notes]


def _quarters(*pitches):
    """Quarter notes at 0, 1, 2, ... of the given pitches."""
    return _n(*((i, i + 1, m) for i, m in enumerate(pitches)))


def _song():
    """Two 4/4 bars, chords C | C; every voice one long note per bar."""
    ms = [VMeasure(i, i, Fr(4 * i), Fr(4), (4, 4), 0, i == 0, 0) for i in range(2)]
    return {'n': 1, 'measures': ms, 'length': Fr(8), 'chords': [(Fr(0), Fr(4), C), (Fr(4), Fr(8), C)],
            'melody': _n((0, 4, 76), (4, 8, 74)), 'alto': _n((0, 4, 72), (4, 8, 67)),
            'tenor': _n((0, 4, 64), (4, 8, 59)), 'bass': _n((0, 4, 48), (4, 8, 43))}


def test_load_songs_passes_the_folder_parts_and_caches_the_data(monkeypatch, tmp_path):
    cache = tmp_path / 'c.pkl'
    monkeypatch.setattr(HV, 'locate_song', lambda data, lang, n: (data, lang, n))
    monkeypatch.setattr(HV, 'SongScore', lambda *a: a)
    monkeypatch.setattr(HV, 'extract', lambda a: {'n': a[2], 'lang': a[1], 'data': a[0]})
    folder = tmp_path / 'sub' / 'my_musicxml_H'
    out = HV.load_songs([5, 6], folder, cache)
    assert out == [{'n': 5, 'lang': 'H', 'data': folder.parent}, {'n': 6, 'lang': 'H', 'data': folder.parent}]
    assert pickle.loads(cache.read_bytes()) == out


def test_onset_counts_off_the_grid_is_other():
    d = {**_song(), 'alto': _n((0.25, 1, 72))}
    c = HV.onset_counts(d)
    assert c['alto', 'other', 'all'] == 1
    assert c['alto', 'other', 'none'] == 1


def test_role_counts_off_grid_chord_end_and_before_the_first_chord():
    d = {**_song(), 'tenor': [], 'chords': [(Fr(0), Fr(2), C)], 'alto': _n((0.25, 1, 74), (2, 3, 72), (3, 4, 72))}
    roles = HV.role_counts(d)
    assert roles == Counter({('alto', 'off', 'passing'): 1})    # off the grid -> 'off'; the notes at 2, 3 are past the end
    d = {**_song(), 'tenor': [], 'chords': [(Fr(1), Fr(4), C)], 'alto': _n((0, 1, 72), (1, 2, 72))}
    assert sum(HV.role_counts(d).values()) == 1                  # the note before the first chord is skipped


def test_step_counts_add_up():
    d = {**_song(), 'alto': _quarters(60, 62, 64), 'tenor': []}
    assert HV.step_counts(d) == Counter({('alto', 'step'): 2})


def test_bin_boundaries():
    got = {iv: HV._bin(iv) for iv in (-1, 0, 1, 2, 3, 4, 5, 7, 8, 12, 13)}
    assert got == {-1: 'crossed', 0: '0-2', 1: '0-2', 2: '0-2', 3: '3-4', 4: '3-4', 5: '5-7', 7: '5-7', 8: '8-12',
                   12: '8-12', 13: '>12'}


def test_spacing_skips_a_silent_voice_and_counts_crossings_exactly():
    d = {**_song(), 'alto': _n((0, 1, 72), (1, 4, 62), (4, 8, 67)), 'bass': _n((0, 1, 48), (2, 8, 43))}
    assert HV.spacing_counts(d)[0]['points'] == 3                # 0, 2, 4; at 1 the bass is silent
    d = {'melody': _quarters(72, 72, 72, 72, 72), 'alto': _quarters(72, 60, 67, 74, 74),
         'tenor': _quarters(60, 60, 48, 40, 40), 'bass': _quarters(48, 48, 48, 48, 48)}
    c, _ = HV.spacing_counts(d)
    # equal pitches are no crossing; the last two points cross tenor/bass and alto/soprano
    assert c['crossing', 'alto below tenor'] == 0
    assert c['crossing', 'tenor below bass'] == 2
    assert c['crossing', 'alto above soprano'] == 2


def test_doubling_counts_edge_cases():
    d = {**_song(), 'bass': _n((2, 8, 48))}                      # no bass under the first chord: skipped
    assert HV.doubling_counts(d)['chords'] == 1
    ab = CH.make_spec(8, 8, '')
    four = {**_song(), 'chords': [(Fr(0), Fr(4), ab)], 'melody': _n((0, 4, 80)), 'alto': _n((0, 4, 72)),
            'tenor': _n((0, 4, 68)), 'bass': _n((0, 4, 56))}
    c = HV.doubling_counts(four)
    assert c['third', 1] == 1                                    # C is the third of Ab (a negative interval)
    assert c['root', 3] == 1                                     # three voices on the root, capped at 3
    eb = {**four, 'chords': [(Fr(0), Fr(4), C)], 'melody': _n((0, 4, 72)), 'alto': _n((0, 4, 63)),
          'tenor': _n((0, 4, 60)), 'bass': _n((0, 4, 48))}       # Eb: a third's distance but not a chord tone
    c = HV.doubling_counts(eb)
    assert c['nonchord', 1] == 1
    assert c['third', 0] == 1
    allroot = {**eb, 'alto': _n((0, 4, 72)), 'tenor': _n((0, 4, 60))}
    assert HV.doubling_counts(allroot)['root', 3] == 1


def test_rule_report_layout():
    out = HV.rule_report([_song()])
    lines = out.split('\n')
    assert lines[0] == ('ONSET RULE (recall / precision against the printed alto + tenor onsets; '
                        'alone = a voice moving alone)')
    assert len(lines) == 1 + 2 * (len(HV.ONSET_POSITIONS) + 1)
    assert lines[1].startswith('  hymn bass    down  n=')
    assert lines[len(lines) // 2 + 1].startswith('  printed bass down  n=')
