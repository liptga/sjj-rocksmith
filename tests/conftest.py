"""Shared fixtures: a small synthetic song (MusicXML built with music21, matching audio made of sine tones)
and access to the gitignored testData/ folder for the tests that need the real songbook.

testData/ (not data/!) is the real_data/slow tests' own persistent scratch area: unlike data/, it is never
read or written by the actual pipeline (make_all.py and friends), so a test run can never collide with, or be
confused by, real pipeline output - and it is never tmp_path either, so the slow download/extract/learn steps
still only run once and are reused by later test runs. Delete it any time to force a clean re-run."""
import json
import os
import sys
from fractions import Fraction as Fr
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools' if (ROOT / 'tools').exists() else ROOT / 'src'      # mutation testing renames tools/ to src/
DATA = ROOT / 'testData'
sys.path.insert(0, str(TOOLS))

from music21 import bar, key, layout, meter, note, spanner, stream  # noqa: E402
from sjj_extract import make_chord_symbol  # noqa: E402

MELODY = [[72, 74, 76, 77], [79, 77, 76, 74], [72, 74, 76, 77], [79, 77, 76, 72]]
BASS = [(48, 43), (43, 38), (48, 41), (43, 48)]
CHORDS = ['C', 'G7', 'F/A', 'Cmaj7']      # as the extractor reads them from the PDF


def song_scope(fixture_name, config):
    """Fixtures that parse a MusicXML file are shared by the whole session - except under mutmut, which credits
    a function only to the tests that call it; a shared fixture would hide it from all but the first test."""
    return 'function' if os.environ.get('MUTANT_UNDER_TEST') else 'session'


def module_scope(fixture_name, config):
    """The same for fixtures that are shared by one test module and are built from those fixtures."""
    return 'function' if os.environ.get('MUTANT_UNDER_TEST') else 'module'


@pytest.fixture(autouse=True)
def builtin_packages(monkeypatch):
    """Every test sees the built-in package configuration, never the user's own data/packages.json (whose layout and
    tones may differ); a test of the user file removes the variable itself (monkeypatch.delenv)."""
    monkeypatch.setenv('SJJ_PACKAGES_DEFAULT', '1')


def real_data(*names):
    """skipif marker for tests that need files of the testData/ folder."""
    missing = [n for n in names if not (DATA / n).exists()]
    return pytest.mark.skipif(bool(missing), reason=f'testData/{missing[0] if missing else ""} is not there (gitignored)')


def build_score(path, repeat=False, pickup=False, verses=2, ts='4/4', sharps=0, volta=False):
    """Write a piano-style two-staff MusicXML file like the extractor does: chord symbols and lyrics on the
    right hand, the bass on the left hand. repeat: the whole tune is repeated (start/end repeat bars).
    volta: add 1st / 2nd endings to the last two measures."""
    sc = stream.Score()
    rh, lh = stream.PartStaff(id='RH'), stream.PartStaff(id='LH')
    num = int(ts.split('/')[0])
    n_meas = 4
    measures_rh, measures_lh = [], []
    start = 1
    if pickup:
        m = stream.Measure(number=1)
        m.insert(0, meter.TimeSignature(ts))
        m.insert(0, key.KeySignature(sharps))
        m.insert(0, layout.SystemLayout(isNew=True))
        n = note.Note(67, quarterLength=1)
        for v in range(verses):
            n.addLyric('Pi', lyricNumber=v + 1)
        m.insert(0, n)
        measures_rh.append(m)
        m2 = stream.Measure(number=1)
        m2.insert(0, note.Note(43, quarterLength=1))
        measures_lh.append(m2)
        start = 2
    for i in range(n_meas):
        mr = stream.Measure(number=start + i)
        ml = stream.Measure(number=start + i)
        if i == 0 and not pickup:
            for m in (mr, ml):
                m.insert(0, meter.TimeSignature(ts))
                m.insert(0, key.KeySignature(sharps))
            mr.insert(0, layout.SystemLayout(isNew=True))
        if i == 2:
            mr.insert(0, layout.SystemLayout(isNew=True))
        mr.insert(0, make_chord_symbol(CHORDS[i]))
        for k, p in enumerate(MELODY[i][:num]):
            n = note.Note(p, quarterLength=1)
            if not (volta and i == 3):
                for v in range(verses):
                    if i == 1:                            # a word in three syllables and a single one
                        kind = ('begin', 'middle', 'end', 'single')[k]
                        n.lyrics.append(note.Lyric(text=f'sz{k}', number=v + 1, syllabic=kind, applyRaw=True))
                    else:
                        n.addLyric(f'la{i}{k}', lyricNumber=v + 1)
            mr.insert(k, n)
        step = num / 2
        for k, p in enumerate(BASS[i]):
            ml.insert(k * step, note.Note(p, quarterLength=step))
        measures_rh.append(mr)
        measures_lh.append(ml)
    if repeat:
        for ms in (measures_rh, measures_lh):
            ms[0 if not pickup else 1].leftBarline = bar.Repeat(direction='start')
            ms[-1 if not volta else -1].rightBarline = bar.Repeat(direction='end', times=2)
    for m in measures_rh:
        rh.append(m)
    for m in measures_lh:
        lh.append(m)
    if volta:
        for part in (rh, lh):
            ms = list(part.getElementsByClass(stream.Measure))
            part.insert(0, spanner.RepeatBracket([ms[-1]], number='1'))
    sc.insert(0, rh)
    sc.insert(0, lh)
    sc.write('musicxml', fp=str(path), makeNotation=False)
    return Path(path)


def custom_score(path, rh, lh, ts='4/4', slurs=()):
    """rh / lh: lists of measures, each a list of (offset, element). slurs: [(staff, first, last element)]; with
    slurs the two staves are written as one piano part (a StaffGroup, as the extractor's m21out does), so music21
    reads them back as two PartStaffs sharing one spanner bundle."""
    sc = stream.Score()
    parts = []
    for ms in (rh, lh):
        p = stream.PartStaff()
        for i, items in enumerate(ms):
            m = stream.Measure(number=i + 1)
            if i == 0:
                m.insert(0, meter.TimeSignature(ts))
                m.insert(0, key.KeySignature(0))
                m.insert(0, layout.SystemLayout(isNew=True))
            for off, el in items:
                m.insert(off, el)
            p.append(m)
        parts.append(p)
        sc.insert(0, p)
    for staff, a, b in slurs:
        parts[staff].insert(0, spanner.Slur(a, b))
    if slurs:
        sc.insert(0, layout.StaffGroup(parts, symbol='brace'))
    sc.write('musicxml', fp=str(path), makeNotation=False)
    from sjjrs.score import SongScore
    return SongScore(path)


@pytest.fixture(scope='session')
def song_xml(tmp_path_factory):
    d = tmp_path_factory.mktemp('plain')
    return build_score(d / '001_Egyszeru_dal.musicxml')


@pytest.fixture(scope=song_scope)
def song(song_xml):
    from sjjrs.score import SongScore
    return SongScore(song_xml, {'title': 'Egyszerű dal', 'lyric_lines': 2})


@pytest.fixture(scope=song_scope)
def pickup_song(tmp_path_factory):
    from sjjrs.score import SongScore
    d = tmp_path_factory.mktemp('pickup')
    p = build_score(d / '002_Felutes.musicxml', pickup=True)
    return SongScore(p, {'title': 'Felütés', 'lyric_lines': 2})


@pytest.fixture(scope=song_scope)
def repeat_song(tmp_path_factory):
    from sjjrs.score import SongScore
    d = tmp_path_factory.mktemp('repeat')
    p = build_score(d / '003_Ismetles.musicxml', repeat=True, volta=True)
    return SongScore(p, {'title': 'Ismétlés', 'lyric_lines': 2})


def synth_pieces(song, pieces, spq=0.5, sr=22050, lead_silence=0.0, tail_silence=2.0):
    """Sine-tone rendition of stretches (a, b) of the song (quarters), played one after the other at `spq`
    seconds per quarter. Returns (audio, [start time of every piece])."""
    notes = [(float(ev.start), float(ev.end), p) for ev in song.rh_events + song.lh_events for p in ev.pitches]
    total = lead_silence + sum(b - a for a, b in pieces) * spq + tail_silence
    y = np.zeros(int(total * sr))
    t0, starts = lead_silence, []
    for a, b in pieces:
        starts.append(t0)
        for s, e, p in notes:
            if e <= a or s >= b:
                continue
            i0, i1 = int((t0 + (max(s, a) - a) * spq) * sr), int((t0 + (min(e, b) - a) * spq) * sr)
            k = np.arange(i1 - i0) / sr
            f = 440 * 2 ** ((p - 69) / 12)
            env = np.minimum(1, k / 0.01) * np.exp(-k * 1.5) * np.clip((len(k) / sr - k) / 0.03, 0, 1)
            y[i0:i1] += 0.2 * env * (np.sin(2 * np.pi * f * k) + 0.4 * np.sin(4 * np.pi * f * k))
        t0 += (b - a) * spq
    return y.astype(np.float32), starts


def synth_audio(song, spq=0.5, intro_s=0.0, verses=2, sr=22050):
    """The whole song `verses` times, optionally after `intro_s` seconds of silence."""
    y, starts = synth_pieces(song, [(0, float(song.length))] * verses, spq, sr, lead_silence=intro_s)
    return y, starts


def write_wav(path, y, sr=22050):
    import soundfile as sf
    sf.write(str(path), y, sr)
    return path


@pytest.fixture(scope=song_scope)
def wav_song(tmp_path_factory, song):
    y, starts = synth_audio(song)
    p = write_wav(tmp_path_factory.mktemp('audio') / 'song.wav', y)
    return p, y, starts


@pytest.fixture(scope=song_scope)
def short_pickup_song(tmp_path_factory):
    """Pickup of one beat, one full bar, a last bar of three beats: two verses fit together seamlessly."""
    d = tmp_path_factory.mktemp('short')
    rh = [[(0, note.Note(67, quarterLength=1))],
          [(0, note.Note(72, quarterLength=2)), (2, note.Note(71, quarterLength=2))],
          [(0, note.Note(72, quarterLength=3))]]
    lh = [[(0, note.Note(43, quarterLength=1))],
          [(0, note.Note(48, quarterLength=4))],
          [(0, note.Note(48, quarterLength=3))]]
    s = custom_score(d / '004_Rovid_zaro_utem.musicxml', rh, lh)
    return s


def package_basses(keys, cfg=None):
    """{package id: [bass variants]} a song with the bass variants `keys` (and every guitar variant) gets under the
    package configuration `cfg` (default: the built-in one), by packages.resolve."""
    from sjjrs import packages as PK
    from sjjrs import variants as VR
    cfg = PK.default() if cfg is None else cfg
    others = [k for k, v in VR.VARIANTS.items() if v.instrument != 'bass']
    return {pid: PK.keys(slots['bass']) for pid, slots in PK.resolve(cfg, [*keys, *others]).items()}


def default_slots(package, inst):
    """The variant keys of the first two `inst` entries (main, bonus) of the built-in package with the id `package`
    (a song that has every variant of `inst`)."""
    from sjjrs import packages as PK
    return tuple(PK.keys(next(p for p in PK.default()['packages'] if p['id'] == package)[inst][:PK.SLOTS]))


def default_rhythms(package):
    """The variant keys of the rhythm guitars (main, bonus) of the built-in package with the id `package`."""
    return default_slots(package, 'rhythm')


def make_plan(song, kinds=('verse', 'verse'), spq=0.5, t0=2.0, muted=()):
    """A Plan with an exact constant tempo (spq seconds per quarter): structure `kinds` of the whole song."""
    from sjjrs import plan as P
    segs, verse = [], 0
    for i, k in enumerate(kinds):
        if k == 'verse':
            verse += 1
            segs.append(P.Segment('verse', Fr(0), song.length, verse))
        else:
            segs.append(P.Segment(k, Fr(0), min(song.length, Fr(8)), 0))
        segs[-1].muted = i in muted
    p = 0.0
    for s in segs:
        s.pos = p
        p += s.length
    pos = P.grid_positions(segs)
    plan = P.Plan(segs, pos, t0 + pos * spq, t0 + p * spq + 2.0)
    return plan


def synthetic_taps(song, spq=0.5, t0=3.0, gap=3.0, verses=None, lines_per_verse=2):
    """(paragraph notes, taps) of a song sung at a constant tempo: every verse split into `lines_per_verse` jwpub
    paragraphs, the first note of the first verse at t0 seconds, `gap` seconds between the end of a verse and the
    start of the next one. The taps are exact (one per distinct onset)."""
    import jwpub_paragraph_notes as jpn
    from sjjrs.tap_fix import onset_notes
    lv = song.line_verses()
    lines, taps, pid = [], [], 0
    t_verse = t0
    for v in range(1, (verses or song.n_verses) + 1):
        notes = jpn._verse_notes(song, v, lv)
        per = -(-len(notes) // lines_per_verse)
        for k in range(lines_per_verse):
            chunk = notes[k * per:(k + 1) * per]
            if not chunk:
                continue
            pid += 1
            q0, q1 = chunk[0]['q'], chunk[-1]['end']
            lines.append({'mepsParagraphId': pid, 'verse': v, 'jwpub_text': ' '.join(n['text'] for n in chunk),
                          'score_text': ' '.join(n['text'] for n in chunk), 'q0': q0, 'q1': q1,
                          'marker_start_s': t_verse + q0 * spq - 0.3, 'marker_duration_s': (q1 - q0) * spq,
                          'notes': [{'q': n['q'], 'pitches': n['pitches'], 'text': n['text']} for n in chunk]})
            taps += [t_verse + n['q'] * spq for n in onset_notes(lines[-1]['notes'])]
        t_verse += float(song.length) * spq + gap
    return {'number': 1, 'title': song.title, 'lines': lines}, taps


@pytest.fixture(scope=song_scope)
def long_song(tmp_path_factory):
    """Twelve bars in twelve different keys: every stretch of the song sounds different, so the alignment can
    tell intro, interlude and outro apart."""
    d = tmp_path_factory.mktemp('long')
    scale = [0, 2, 4, 5, 7, 9, 11]
    rh, lh = [], []
    for i in range(12):
        base = 60 + [0, 5, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10][i]
        row = []
        for k in range(4):
            n = note.Note(base + scale[(k * 3 + i) % 7], quarterLength=1)
            n.addLyric(f'ta{i}{k}', lyricNumber=1)
            n.addLyric(f'te{i}{k}', lyricNumber=2)
            row.append((k, n))
        rh.append(row)
        lh.append([(0, note.Note(base - 24, quarterLength=2)), (2, note.Note(base - 21, quarterLength=2))])
    return custom_score(d / '005_Hosszu_dal.musicxml', rh, lh)


@pytest.fixture
def golden():
    """golden(name, text): compare text with tests/golden/<name>; a missing file (or UPDATE_GOLDEN=1) is written.
    Golden files pin the exact output of deterministic code on synthetic input (no copyrighted material)."""
    import os
    d = Path(__file__).parent / 'golden'
    d.mkdir(exist_ok=True)

    def check(name, text):
        p = d / name
        text = text.replace('\r\n', '\n')
        if os.environ.get('UPDATE_GOLDEN') or not p.exists():
            p.write_text(text, encoding='utf-8', newline='\n')
            return
        assert text == p.read_text(encoding='utf-8').replace('\r\n', '\n'), f'{name} differs (UPDATE_GOLDEN=1 rewrites it)'
    return check


@pytest.fixture(autouse=True)
def _fresh_voicing_caches():
    """The voicing search is memoised; every test starts from empty caches (order independence, and mutation
    testing must not see results computed by the unmutated code)."""
    from sjjrs import chords
    chords._search.cache_clear()
    chords._voicing.cache_clear()


@pytest.fixture(autouse=True)
def _restore_note_name_flag():
    """sjjpdf.text.GERMAN_NOTE_NAMES is module-wide; the main()/build() functions of the extractor and its report
    tools set it for the opened PDF. Restored after every test: once a test left it truthy, every later chord test
    read German names (Bbm7 for Bm7) - and only in the mutmut test order."""
    import sjjpdf.text
    old = sjjpdf.text.GERMAN_NOTE_NAMES
    yield
    sjjpdf.text.set_german_note_names(old)


def write_web_text(data, lang, n, paragraphs):
    """Writes the web-text cache file data/mp3/sjjm_<lang>_NNN_text.json (see sjjrs.webtext) with invented paragraphs."""
    p = Path(data) / 'mp3' / f'sjjm_{lang}_{n:03d}_text.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'lang': lang, 'song': n, 'docid': 1, 'fetched': '2026-01-01', 'source': 'test',
                             'paragraphs': {str(k): v for k, v in paragraphs.items()}}), encoding='utf-8')
