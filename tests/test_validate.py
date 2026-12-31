"""Fast synthetic tests of tools/validate.py (check_file with a hand-built MusicXML, main with fakes)."""
import json
import sjjpdf.text
import sys
from fractions import Fraction as Fr
from pathlib import Path
from types import SimpleNamespace

from music21 import harmony, meter, note, stream

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import validate as V  # noqa: E402


def test_F_limits_denominator():
    assert V.frac(0.333333333) == Fr(1, 3)
    assert V.frac(Fr(7, 96)) == Fr(7, 96)
    assert V.frac(Fr(1, 97)) == Fr(1, 96)
    assert V.frac(3) == Fr(3)
    assert isinstance(V.frac(1.5), Fr)


def _measure(num, pitch, ql, ts=None, chords=(), lyric=None):
    m = stream.Measure(number=num)
    if ts:
        m.append(meter.TimeSignature(ts))
    for off, fig in chords:
        m.insert(off, harmony.ChordSymbol(fig))
    for k, q in enumerate([ql] if ql <= 4 else [4, ql - 4]):     # a 5-beat note is not exportable
        n = note.Rest(quarterLength=q) if pitch is None else note.Note(pitch, quarterLength=q)
        if lyric and k == 0:
            n.addLyric(lyric)
        m.append(n)
    return m


def _voices(m, a, b):
    """Two voices in one measure; a / b are lists of (pitch or None, quarterLength)."""
    for spec in (a, b):
        v = stream.Voice()
        for p, q in spec:
            v.append(note.Rest(quarterLength=q) if p is None else note.Note(p, quarterLength=q))
        m.insert(0, v)
    return m


def _build(tmp_path):
    rh, lh = stream.Part(), stream.Part()
    # lengths: 1 (pickup) 3(short, right after it) 3(short) 5(long) 2 2 (pair) 3(short) 4(full) 3(short) 2 2 (pair at the end)
    lens = [1, 3, 3, 5, 2, 2, 3, 4, 3, 2, 2]
    chords = {2: [(0, 'C')], 3: [(0, 'G')], 4: [(1, 'G')], 5: [(0, harmony.NoChord())],
              7: [(0, 'F')], 8: [(0, 'C')]}
    lyrics = {2: 'la', 3: 'a b', 4: 'x'}
    for num, ql in enumerate(lens, 1):
        m = stream.Measure(number=num)
        if num == 1:
            m.append(meter.TimeSignature('4/4'))          # only the right hand carries it
        for k, q in enumerate([ql] if ql <= 4 else [4, ql - 4]):     # a 5-beat note is not exportable
            n = note.Note('C5', quarterLength=q)
            if k == 0 and num in lyrics:
                n.addLyric(lyrics[num])
            m.append(n)
        for off, fig in chords.get(num, ()):
            m.insert(off, harmony.ChordSymbol(fig) if isinstance(fig, str) else fig)
        rh.append(m)
        if num == 4:       # E2 sounds under a G3 that starts one beat later
            lm = _voices(stream.Measure(number=4), [('E2', 4), ('E2', 1)], [(None, 1), ('G3', 1), (None, 3)])
        elif num == 7:     # rest: the chord F finds no bass note (the previous note ended exactly there)
            lm = _measure(num, None, ql)
        elif num == 11:    # staves differ at the end
            lm = _measure(num, 'C3', 1)
        else:
            lm = _measure(num, 'C3', ql)
        lh.append(lm)
    sc = stream.Score()
    sc.insert(0, rh)
    sc.insert(0, lh)
    fn = tmp_path / 'song.musicxml'
    sc.write('musicxml', fp=str(fn), makeNotation=False)
    return fn


class _W:
    def __init__(self, y, text=''):
        self.y, self.text = y, text


class _Page:
    made = []

    def __init__(self, page, num):
        _Page.made.append((page, num))
        self.chords = [_W(5), _W(8), _W(10), _W(15), _W(205), _W(60)]     # y 10 is not above the staff top
        self.lyrics = [_W(50, 'la'), _W(50, '-'), _W(50, '–'), _W(50, ','), _W(50, 'b1'),
                       _W(40, 'no'), _W(80, 'no'), _W(90, 'no'), _W(150, 'out')]


def _fake_x(monkeypatch):
    _Page.made = []
    monkeypatch.setattr(V.X, 'Page', _Page)
    st0, st1 = SimpleNamespace(top=10, bottom=40), SimpleNamespace(top=80, bottom=100)
    sysm = SimpleNamespace(y0=0, y1=100, st=(st0, st1))
    monkeypatch.setattr(V.X, 'find_systems', lambda P, k: [sysm] if isinstance(P, _Page) and k == 0 else [])
    monkeypatch.setattr(V.X, 'in_sys', lambda s, y: s.y0 <= y <= s.y1)


def test_check_file(tmp_path, monkeypatch):
    fn = _build(tmp_path)
    _fake_x(monkeypatch)
    cache = {}
    doc = ['p0', 'p1', 'p2']
    res = V.check_file(fn, [1, 2], doc, cache)
    assert res['file'] == 'song.musicxml'
    assert res['barring_issues'] == [
        'm11: staves differ 2 vs 1',
        'm2: short 3 < 4',
        'm3: short 3 < 4',
        'm4: too long 5 > 4',
        'm7: short 3 < 4',
        'm9: short 3 < 4',
    ]
    assert res['chord_bass_agree'] == (3, 4)
    assert res['chord_bass_mismatch'] == [(4.0, 'G')]
    assert res['chords'][0] == 6
    assert res['lyrics'][0] == 3
    assert res['lyric_tokens'] == 4
    assert res['chords'][1] == 2 * 2
    assert res['lyrics'][1] == 2 * 2
    assert _Page.made == [('p1', 2), ('p2', 3)]
    assert sorted(cache) == [1, 2]
    first = cache[1]
    V.check_file(fn, [1], doc, cache)
    assert cache[1] is first
    assert sorted(cache) == [1, 2]


def test_chord_bass_mismatch_list_is_capped(tmp_path, monkeypatch):
    _fake_x(monkeypatch)
    rh, lh = stream.Part(), stream.Part()
    for num in range(1, 5):
        r = stream.Measure(number=num)
        if num == 1:
            r.append(meter.TimeSignature('4/4'))
        r.append(note.Note('C5', quarterLength=4))
        for beat in range(4):
            r.insert(beat, harmony.ChordSymbol('G'))
        rh.append(r)
        lh.append(_measure(num, 'C3', 4))
    sc = stream.Score()
    sc.insert(0, rh)
    sc.insert(0, lh)
    fn = tmp_path / 'many.musicxml'
    sc.write('musicxml', fp=str(fn), makeNotation=False)
    res = V.check_file(fn, [], [], {})
    assert res['barring_issues'] == []
    assert res['chord_bass_agree'] == (0, 16)
    assert len(res['chord_bass_mismatch']) == 12
    assert res['chord_bass_mismatch'][:5] == [(0.0, 'G'), (1.0, 'G'), (2.0, 'G'), (3.0, 'G'), (4.0, 'G')]


def test_last_short_bar_and_slash_chord(tmp_path, monkeypatch):
    _fake_x(monkeypatch)
    rh, lh = stream.Part(), stream.Part()
    for num, ql in [(1, 4), (2, 4), (3, 2)]:
        r = stream.Measure(number=num)
        if num == 1:
            r.append(meter.TimeSignature('4/4'))
        r.append(note.Note('C5', quarterLength=ql))
        if num == 1:
            r.insert(0, harmony.ChordSymbol('C/E'))      # bass E, root C
        rh.append(r)
        lh.append(_measure(num, 'E2' if num == 1 else 'C3', ql))
    sc = stream.Score()
    sc.insert(0, rh)
    sc.insert(0, lh)
    fn = tmp_path / 'last.musicxml'
    sc.write('musicxml', fp=str(fn), makeNotation=False)
    res = V.check_file(fn, [], [], {})
    assert res['barring_issues'] == []           # the short last bar is tolerated
    assert res['chord_bass_agree'] == (1, 1)     # the slash bass, not the root, is compared


def _fake_result(a, t, issues=()):
    return {'chord_bass_agree': (a, t), 'barring_issues': list(issues), 'chords': (3, 4), 'lyrics': (5, 6)}


def _run_main(monkeypatch, tmp_path, report, results, capsys):
    (tmp_path / 'report.json').write_text(json.dumps(report), encoding='utf-8')
    opened = []
    monkeypatch.setattr(V, 'pymupdf', SimpleNamespace(open=lambda p: opened.append(p) or 'DOC'))
    monkeypatch.setattr(V.X, 'has_german_note_names', lambda doc: doc == 'DOC')
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    calls = []

    def fake_check(fn, pages, doc, cache):
        calls.append((fn, pages, doc))
        cache['seen'] = True
        return dict(results[fn.name])
    monkeypatch.setattr(V, 'check_file', fake_check)
    monkeypatch.setattr(sys, 'argv', ['validate.py', 'book.pdf', str(tmp_path)])
    V.main()
    return opened, calls, capsys.readouterr().out


def test_main(monkeypatch, tmp_path, capsys):
    report = [
        {'number': 12, 'file': 'b.xml', 'pages': [3, 4], 'doubtful_measures': 2},
        {'number': 3, 'file': 'a.xml', 'pages': [1], 'doubtful_measures': 0},
        {'number': 7, 'pages': [9], 'doubtful_measures': 1},          # no file: skipped
        {'number': 20, 'file': 'c.xml', 'pages': [5], 'doubtful_measures': 0},
        {'number': 21, 'file': 'd.xml', 'pages': [6], 'doubtful_measures': 0},
        {'number': 22, 'file': 'e.xml', 'pages': [7], 'doubtful_measures': 0},
    ]
    results = {
        'a.xml': _fake_result(9, 10),                  # 0.9 -> ok
        'b.xml': _fake_result(4, 5, ['x']),            # barring issue -> flagged
        'c.xml': _fake_result(0, 0),                   # nothing to compare -> ok
        'd.xml': _fake_result(4, 5),                   # exactly 0.8 -> flagged
        'e.xml': _fake_result(41, 50),                 # 0.82 -> ok
    }
    (tmp_path / 'report.json').write_text(json.dumps(report), encoding='utf-8')
    seen = []
    orig_r, orig_w = Path.read_text, Path.write_text
    monkeypatch.setattr(Path, 'read_text', lambda self, *a, **k: seen.append(('r', self.name, a, k)) or orig_r(self, *a, **k))
    monkeypatch.setattr(Path, 'write_text', lambda self, *a, **k: seen.append(('w', self.name, a[1:], k)) or orig_w(self, *a, **k))
    opened, calls, out = _run_main(monkeypatch, tmp_path, report, results, capsys)
    german = sjjpdf.text.GERMAN_NOTE_NAMES
    monkeypatch.undo()
    assert ('r', 'report.json', (), {'encoding': 'utf-8'}) in seen
    assert ('w', 'validation.json', (), {'encoding': 'utf-8'}) in seen
    assert opened == ['book.pdf']
    assert german is True
    assert [(c[0].name, c[1], c[2]) for c in calls] == [
        ('a.xml', [0], 'DOC'), ('b.xml', [2, 3], 'DOC'), ('c.xml', [4], 'DOC'),
        ('d.xml', [5], 'DOC'), ('e.xml', [6], 'DOC')]
    assert calls[0][0].parent == tmp_path
    lines = out.splitlines()
    assert lines == [
        '  3 bars:0 chord-bass 9/10 harm 3/4 lyr 5/6 doubt 0',
        ' 12 bars:1 chord-bass 4/5 harm 3/4 lyr 5/6 doubt 2  <--',
        ' 20 bars:0 chord-bass 0/0 harm 3/4 lyr 5/6 doubt 0',
        ' 21 bars:0 chord-bass 4/5 harm 3/4 lyr 5/6 doubt 0  <--',
        ' 22 bars:0 chord-bass 41/50 harm 3/4 lyr 5/6 doubt 0',
    ]
    saved = json.loads((tmp_path / 'validation.json').read_text(encoding='utf-8'))
    assert [r['number'] for r in saved] == [3, 12, 20, 21, 22]
    assert [r['doubtful'] for r in saved] == [0, 2, 0, 0, 0]
    assert (tmp_path / 'validation.json').read_text(encoding='utf-8').startswith('[\n {\n  "chord_bass_agree"')
