from types import SimpleNamespace

from sjjrs import song_fixes
from sjjrs.score import SongScore

TEXTS = {1: '1. a b', 2: 'c d', 3: '', 4: '2. e f', 5: 'g h', 6: '3. i j', 7: 'k l', 8: 'm'}
MARKERS = [(pid, float(pid), 1.0) for pid in TEXTS]


def song(number=10, n_verses=2):
    # song 156's measures: pass 1 (printed 0-19), pass 2 (printed 0-15, then the second ending 20), the bridge, verse 3 at 30
    order = [(i, 1) for i in range(20)] + [(i, 2) for i in range(16)] + [(i, 0) for i in range(20, 40)]
    measures = [SimpleNamespace(orig=o, pass_no=p, start=4 * k) for k, (o, p) in enumerate(order)]
    return SimpleNamespace(number=number, n_verses=n_verses, measures=measures)


def test_equal_chunks_cuts_at_the_numbered_verses():
    texts = {1: '1. a', 2: 'b', 3: 'c', 4: '2. d', 5: 'e'}
    markers = [(pid, 0.0, 1.0) for pid in texts]
    assert [[m[0] for m in c] for c in song_fixes.equal_chunks(markers, texts, 2)] == [[1, 2, 3], [4, 5]]


def test_equal_chunks_falls_back_to_an_equal_split_or_none():
    texts = {pid: 'x' for pid in range(1, 7)}
    markers = [(pid, 0.0, 1.0) for pid in texts]
    assert [len(c) for c in song_fixes.equal_chunks(markers, texts, 3)] == [2, 2, 2]
    assert song_fixes.equal_chunks(markers, texts, 4) is None


def test_default_verse_plan_gives_a_plan_per_verse_without_a_window():
    texts = {1: '1. a', 2: '2. b'}
    plans = song_fixes.verse_plan(song(), [(1, 0.0, 1.0), (2, 1.0, 1.0)], texts)
    assert [(p.verse, p.text_verse, p.q_lo, p.q_hi) for p in plans] == [(1, 1, 0.0, None), (2, 2, 0.0, None)]
    assert song_fixes.verse_plan(song(), [], texts) is None
    assert song_fixes.verse_plan(song(n_verses=0), [(1, 0.0, 1.0)], texts) is None
    assert song_fixes.verse_plan(song(), [(1, 0.0, 1.0)] * 3, {1: 'x'}) is None


def test_song_156_gets_three_verses_in_their_own_windows_and_drops_the_textless_markers():
    plans = song_fixes.verse_plan(song(156), MARKERS, TEXTS)
    assert [(p.verse, p.text_verse, p.q_lo, p.q_hi) for p in plans] == [(1, 1, 0.0, 80.0), (2, 2, 80.0, 184.0), (3, 2, 184.0, None)]
    assert [[m[0] for m in p.markers] for p in plans] == [[1, 2], [4, 5], [6, 7, 8]]


def test_song_156_without_three_numbered_verses_or_without_its_measures_gives_none():
    assert song_fixes.verse_plan(song(156), MARKERS[:3], TEXTS) is None
    short = song(156)
    short.measures = short.measures[:30]
    assert song_fixes.verse_plan(short, MARKERS, TEXTS) is None


def _score(tmp_path, number, lang='H', **kw):
    from conftest import build_score
    path = tmp_path / f'musicxml_{lang}' / f'{number:03d}_dal.musicxml'
    path.parent.mkdir(exist_ok=True)
    build_score(path, **kw)
    return SongScore(path)


def test_a_volta_bracket_that_the_musicxml_lacks_is_added_by_the_table(tmp_path, monkeypatch):
    plain = _score(tmp_path, 10, repeat=True)
    assert [v.orig for v in plain.measures] == [0, 1, 2, 3, 0, 1, 2, 3]
    monkeypatch.setitem(song_fixes.VOLTA_BRACKETS, 10, {4: {1}})            # the last measure is a first ending only
    fixed = _score(tmp_path, 10, repeat=True)
    assert [v.orig for v in fixed.measures] == [0, 1, 2, 3, 0, 1, 2]


def test_syllabic_fix_changes_the_mark_of_the_named_note(tmp_path, monkeypatch):
    base = _score(tmp_path, 10)
    ev = next(e for e in base.rh_events if e.lyrics)
    verse = min(ev.lyrics)
    monkeypatch.setitem(song_fixes.SYLLABIC_FIXES, 10, {'H': {(verse, float(ev.start)): 'single'}})
    fixed = _score(tmp_path, 10)
    assert fixed.lang == 'H'
    ev2 = next(e for e in fixed.rh_events if float(e.start) == float(ev.start))
    assert ev2.lyrics[verse][1] == 'single'
    assert ev2.lyrics[verse][0] == ev.lyrics[verse][0]
    german = _score(tmp_path, 10, lang='X')                                 # another edition's words on the same notes
    ev3 = next(e for e in german.rh_events if float(e.start) == float(ev.start))
    assert german.lang == 'X'
    assert ev3.lyrics[verse] == ev.lyrics[verse]
