"""Extraction from the real songbook PDFs (copyrighted; cached in the gitignored testData/, never the real
data/): skipped when they are not there.

A feature-rich selection of songs is extracted once per edition into a temporary folder: repeats and voltas
(20, 137, 141), every time signature, key signatures from 5 flats to 4 sharps, a hidden half rest (24), the
two-voice solver (11, 24, 102, 147). The results are checked against musical invariants, against the other
edition (both contain the same music) and against the earlier, reviewed output in testData/V<version>/musicxml_*
when present (left there by a previous run of this file or of test_integration_score.py/test_integration_svg.py).
"""
import json
import sjjpdf.text
import runpy
import sys
from pathlib import Path

import pymupdf
import pytest

import compare_editions as CE
import find_suspects as FS
import sjj_extract as X
import validate as V
from conftest import DATA, real_data
from sjjrs import config

PDF_H, PDF_E = DATA / 'sjjls_H.pdf', DATA / 'sjjls_E.pdf'
GEN = config.gen_dir({'data_dir': str(DATA)})
SONGS_H = [1, 4, 11, 20, 22, 24, 27, 59, 96, 102, 107, 127, 135, 137, 141, 147]
SONGS_E = [1, 11, 22, 96, 137]

pytestmark = [pytest.mark.real_data, pytest.mark.slow]


def run_extract(monkeypatch, pdf, out, songs):
    monkeypatch.setattr(sys, 'argv', ['sjj_extract.py', str(pdf), '-o', str(out), '--songs', *map(str, songs)])
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    X.main()
    return json.loads((out / 'report.json').read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def mp(tmp_path_factory):
    from _pytest.monkeypatch import MonkeyPatch
    m = MonkeyPatch()
    yield m
    m.undo()


@pytest.fixture(scope='module')
def out_h(tmp_path_factory, mp):
    if not PDF_H.exists():
        pytest.skip(f'{PDF_H} is not there')
    out = tmp_path_factory.mktemp('xml_h')
    run_extract(mp, PDF_H, out, SONGS_H)
    return out


@pytest.fixture(scope='module')
def out_e(tmp_path_factory, mp):
    if not PDF_E.exists():
        pytest.skip(f'{PDF_E} is not there')
    out = tmp_path_factory.mktemp('xml_e')
    run_extract(mp, PDF_E, out, SONGS_E)
    return out


def load_report(d):
    return {r['number']: r for r in json.loads((d / 'report.json').read_text(encoding='utf-8'))}


def test_hungarian_edition_is_extracted_without_doubtful_measures(out_h):
    rep = load_report(out_h)
    assert sorted(rep) == sorted(SONGS_H)
    for n, r in rep.items():
        assert r['doubtful_measures'] == [], n
        assert r['log'] == [], (n, r['log'])
        assert (out_h / r['file']).exists()
    assert rep[1]['title']
    assert rep[1]['title'] != rep[4]['title']
    assert rep[1]['time'] == '4/4'
    assert rep[20]['has_repeat']
    assert rep[137]['has_repeat']
    assert rep[141]['has_repeat']
    assert not rep[1]['has_repeat']
    assert {rep[n]['time'] for n in rep} >= {'4/4', '3/4', '6/8', '12/8', '9/8', '6/4', '2/2'}
    assert rep[135]['key'] == 4
    assert rep[96]['key'] == -5


def test_the_solver_labels_cover_the_two_voice_cases(out_h):
    rep = load_report(out_h)
    assert 'BA' in rep[11]['solver']
    assert 'BA' in rep[24]['solver']


def test_matches_the_reviewed_output_note_by_note(out_h):
    old = GEN / 'musicxml_H'
    if not (old / 'report.json').exists():
        pytest.skip(f'{old} is not there')
    old_rep = load_report(old)
    for n, r in load_report(out_h).items():
        o = old_rep[n]
        assert (r['measures'], r['time'], r['key'], r['lyric_lines']) == (o['measures'], o['time'], o['key'], o['lyric_lines'])
        assert CE.compare_song(old / o['file'], out_h / r['file']) == [], n


def test_english_edition_agrees_with_the_hungarian_one(out_h, out_e):
    rep_h, rep_e = load_report(out_h), load_report(out_e)
    common = sorted(set(rep_h) & set(rep_e))
    assert common == [1, 11, 22, 96, 137]
    for n in common:
        assert CE.compare_song(out_e / rep_e[n]['file'], out_h / rep_h[n]['file']) == [], n
        assert rep_e[n]['doubtful_measures'] == []
    assert rep_e[1]['title']
    assert rep_e[1]['title'] != rep_h[1]['title']


def test_chord_names_follow_the_edition(out_h, out_e):
    from music21 import converter, harmony
    def chords(d, rep, n):
        sc = converter.parse(str(d / rep[n]['file']))
        return [(c.root().name, c.bass().name, c.chordKindStr) for c in sc.recurse().getElementsByClass(harmony.ChordSymbol)]
    rep_h, rep_e = load_report(out_h), load_report(out_e)
    for n in (1, 22, 96):
        assert chords(out_h, rep_h, n) == chords(out_e, rep_e, n)


def test_measures_are_full_bars(out_h, monkeypatch):
    rep = load_report(out_h)
    pdf = pymupdf.open(PDF_H)
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', X.has_german_note_names(pdf))
    cache = {}
    for n in (1, 20, 59, 137):
        r = rep[n]
        res = V.check_file(out_h / r['file'], [p - 1 for p in r['pages']], pdf, cache)
        assert res['barring_issues'] == [], (n, res['barring_issues'])
        a, t = res['chord_bass_agree']
        assert t > 0
        assert a / t > 0.8
        assert res['chords'][0] == res['chords'][1]               # every chord symbol of the PDF is in the file
        assert res['lyrics'][0] >= 0.9 * res['lyrics'][1] > 0       # an elided word ("s ne") shares a note: a few fewer


def test_validate_main_writes_validation_json(out_h, tmp_path, monkeypatch, capsys):
    import shutil
    d = tmp_path / 'xml'
    shutil.copytree(out_h, d)
    rep = json.loads((d / 'report.json').read_text(encoding='utf-8'))
    rep.append({'number': 999, 'title': 'broken', 'error': 'no music found'})
    (d / 'report.json').write_text(json.dumps(rep, ensure_ascii=False), encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['validate.py', str(PDF_H), str(d)])
    V.main()
    out = capsys.readouterr().out
    assert out.count('chord-bass') == len(SONGS_H)
    val = json.loads((d / 'validation.json').read_text(encoding='utf-8'))
    assert len(val) == len(SONGS_H)
    assert all('barring_issues' in v for v in val)


def test_find_suspects_lists_only_real_oddities(out_h, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', str(out_h), '-o', str(tmp_path / 's.json')])
    FS.main()
    text = capsys.readouterr().out
    assert 'suspicious chord/bass pairs' in text
    data = json.loads((tmp_path / 's.json').read_text(encoding='utf-8'))
    for items in data.values():
        for it in items:
            assert {'measure', 'chord', 'bass', 'chord_tones'} <= set(it)
    sus = FS.suspects(next(out_h.glob('096_*.musicxml')))       # the book's chord symbol printed without its slash
    assert isinstance(sus, list)


def test_compare_editions_main(out_h, out_e, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['compare_editions.py', str(out_e), str(out_h), '-o', str(tmp_path / 'd.json')])
    CE.main()
    text = capsys.readouterr().out
    assert '0 of 5 songs differ' in text
    assert json.loads((tmp_path / 'd.json').read_text(encoding='utf-8')) == {}


def test_review_crops(out_h, tmp_path, monkeypatch, capsys):
    import review_crops as RC
    img = tmp_path / 'crops.png'
    monkeypatch.setattr(sys, 'argv', ['review_crops.py', str(PDF_H), str(out_h), str(img), '1:1,2', '20:3'])
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    RC.main()
    out = capsys.readouterr().out
    assert '== 1:m1' in out
    assert '== 20:m3' in out
    assert 'RH chord @0' in out
    assert 'LH v1:' in out
    from PIL import Image
    assert Image.open(img).width > 100


def test_review_crops_dump_shows_rests_and_chords(out_h):
    import review_crops as RC
    text = RC.dump(next(out_h.glob('001_*.musicxml')), 1)
    assert 'RH v1' in text
    assert 'LH v1' in text
    assert '@' in text


# ------------------------------------------------------------------------------------------- the pipeline on the extracted songs

def test_extracted_repeat_songs_unfold_in_the_rocksmith_model(out_h):
    from sjjrs.score import SongScore
    rep = load_report(out_h)
    s = SongScore(next(out_h.glob('020_*.musicxml')), rep[20])
    assert s.has_repeat
    assert max(m.pass_no for m in s.measures) >= 2
    assert s.length > 0
    assert s.chords
    assert s.rh_events
    assert s.lh_events
    plain = SongScore(next(out_h.glob('001_*.musicxml')), rep[1])
    assert not plain.has_repeat
    assert plain.n_verses == rep[1]['lyric_lines']


def test_bass_and_rhythm_parts_of_real_songs_are_playable(out_h):
    from sjjrs import arrange as AR
    from sjjrs.score import SongScore
    rep = load_report(out_h)
    for n in (1, 11, 96, 135):
        s = SongScore(next(out_h.glob(f'{n:03d}_*.musicxml')), rep[n])
        bass = AR.build_bass(s)
        assert bass.notes
        assert bass.info['highest_fret'] <= 17
        rhythm = AR.build_rhythm(s, False)
        assert rhythm.strums
        assert all(t.name for t in rhythm.templates)
        simple = AR.build_rhythm(s, True)
        assert simple.strums
        vocals = AR.vocals_for_verse(s, 1)
        assert vocals
        assert vocals[-1][2].endswith('+')
