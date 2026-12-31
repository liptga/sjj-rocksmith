"""Exact-value tests that the mutation run showed missing in tapsync, taps, rsxml, config and chords."""
import os
from fractions import Fraction as Fr
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from conftest import build_score, synthetic_taps
from sjjrs import chords as CH
from sjjrs import config
from sjjrs import rsxml
from sjjrs import taps as T
from sjjrs import tapsync as TS
from sjjrs.score import SongScore
from test_tapsync import scale_lines, with_onsets


# ---------------------------------------------------------------------------------------------- tapsync

@pytest.fixture
def three_line_song(tmp_path):
    return SongScore(build_score(tmp_path / '001_x.musicxml'), {'title': 'D', 'lyric_lines': 2})


def three_lines(song, factors, **kw):
    pn, taps = synthetic_taps(song, spq=0.5, t0=3.0, gap=12.0, lines_per_verse=3)
    pn = with_onsets(pn)
    return pn, scale_lines(pn, taps, factors)


def test_plan_report_of_a_song_with_three_lines_per_verse_and_a_tempo_per_line(three_line_song):
    song = three_line_song
    pn, taps = three_lines(song, [0.9, 0.8, 0.7, 0.85, 0.75, 0.65])
    plan = TS.plan_from_taps(song, pn, taps, 60.0, 0.1)
    r = plan.report
    assert r['bpm_median'] == 154.8
    assert r['bpm_p10_p90'] == (137.3, 178.0)
    assert all(type(x) is float for x in r['bpm_p10_p90'])
    assert r['verse_spans'] == [(3.0, 10.05), (23.0, 29.98)]
    assert r['gaps'] == [12.95]
    assert r['segments'] == [('intro', 12.0, 16.0, 0, 0.0), ('verse', 0.0, 16.0, 1, 4.0), ('verse', 0.0, 16.0, 2, 20.0)]
    assert all(type(s[4]) is float for s in r['segments'])
    # before the first tap the tempo of the first line applies, after the last one that of the last line
    assert float(plan.time_at(-6.0)) == pytest.approx(-1.5)
    assert float(plan.time_at(0.0)) == pytest.approx(1.2)
    assert float(plan.time_at(40.0)) == pytest.approx(31.6)
    assert float(plan.time_at(31.0)) == pytest.approx(27.875)


def test_the_hold_of_the_last_note_comes_from_the_last_line_of_the_verse(three_line_song):
    song = three_line_song
    pn, taps = three_lines(song, [1.0] * 6)
    pn['lines'][2]['q1'] = 15.5
    plan = TS.plan_from_taps(song, pn, taps, 60.0)
    assert plan.report['gaps'] == [12.25]


def test_a_measure_after_the_end_is_skipped_not_the_end_of_the_search():
    song = SimpleNamespace(length=Fr(16), measures=[SimpleNamespace(start=Fr(s), ts=(4, 4)) for s in (16, 12)])
    assert TS.intro_segment(song, 50.0, 0.5, 0.0).a == 12


def test_knots_extrapolate_only_after_the_last_knot():
    f = TS._knot_times([(0, 0.0), (1, 1.0), (2, 3.0)], 0.25, 0.5)
    assert float(f(1.5)) == pytest.approx(2.0)
    assert float(f(3.0)) == pytest.approx(3.5)
    assert float(f(-1.0)) == pytest.approx(-0.25)


# ------------------------------------------------------------------------------------------------- taps

def test_fmt_t_minutes_are_whole_sixties():
    assert T.fmt_t(61.0) == '01:01.000'
    assert T.fmt_t(125.5) == '02:05.500'
    assert T.fmt_t(600.0) == '10:00.000'           # // 61 would give 9 whole minutes here, not 10


def test_marks_text_has_one_line_per_tap():
    assert T.marks_text([1.0, 62.5]) == '  1  00:01.000  (1.000 s)\n  2  01:02.500  (62.500 s)\n'


def test_load_taps_keeps_the_paragraph_lines_with_their_onsets(tmp_path):
    from test_taps import line, write_marks, QS, TAPS
    pn = {'lines': [line(QS)]}
    got = T.load_taps(5, pn, write_marks(tmp_path / 'm.txt', TAPS))
    assert got.ulines is not None
    assert len(got.ulines) == 1
    assert len(got.ulines[0]['notes']) == len(QS)


# ------------------------------------------------------------------------------------------------ rsxml

def test_compound_meter_beats_start_at_dotted_quarters(tmp_path):
    from conftest import make_plan
    s = SongScore(build_score(tmp_path / '001_Hat_nyolcad.musicxml', ts='6/8'))
    t = rsxml.Timeline(s, make_plan(s, kinds=('verse',)))
    pos = t.beat_positions()
    assert pos[:7] == [-3, -1.5, 0, 1.5, 3, 4, 5.5]


# ------------------------------------------------------------------------------------------------ config

def test_data_dir_keeps_an_absolute_path_and_roots_a_relative_one(tmp_path):
    assert config.data_dir({'data_dir': str(tmp_path)}) == tmp_path
    assert config.data_dir({'data_dir': 'x'}) == config.ROOT / 'x'
    assert config.data_dir({}) == config.ROOT / 'data'


@pytest.mark.parametrize('cpus,jobs', [(None, 2), (1, 2), (4, 6), (8, 12)])
def test_default_jobs_is_one_and_a_half_times_the_cores(monkeypatch, cpus, jobs):
    monkeypatch.setattr(os, 'cpu_count', lambda: cpus)
    monkeypatch.setattr(config, 'configured_jobs', lambda cfg=None: None)   # whatever the settings file says
    monkeypatch.setattr(config, 'free_commit_mb', lambda: None)
    assert config.default_jobs() == jobs


@pytest.mark.parametrize('free,jobs', [(0, 1), (2500, 2), (100000, 12)])
def test_default_jobs_is_capped_by_the_free_commit_memory(monkeypatch, free, jobs):
    monkeypatch.setattr(os, 'cpu_count', lambda: 8)
    monkeypatch.setattr(config, 'configured_jobs', lambda cfg=None: None)   # whatever the settings file says
    monkeypatch.setattr(config, 'free_commit_mb', lambda: free)
    assert config.default_jobs() == jobs


def test_free_commit_mb_is_a_number_or_none():
    free = config.free_commit_mb()
    assert free is None or free > 0


# ------------------------------------------------------------------------------------------------ chords

@pytest.mark.parametrize('suffix,minor,tones', [
    ('M7', False, {0: 'root', 7: 'fifth', 4: 'third', 11: 'seventh'}),
    ('maj9', False, {0: 'root', 7: 'fifth', 4: 'third', 11: 'seventh', 2: 'ext'}),
    ('aug', False, {0: 'root', 8: 'color', 4: 'third'}),
    ('+', False, {0: 'root', 8: 'color', 4: 'third'}),
    ('dim7', True, {0: 'root', 6: 'fifth', 3: 'third', 9: 'seventh'}),
    ('7sus4', False, {0: 'root', 7: 'fifth', 5: 'third', 10: 'seventh'}),
    ('sus2', False, {0: 'root', 7: 'fifth', 2: 'third'}),
    ('add4', False, {0: 'root', 7: 'fifth', 4: 'third', 5: 'ext'}),
    ('6/9', False, {0: 'root', 7: 'fifth', 4: 'third', 9: 'color', 2: 'ext'}),
    ('7b9', False, {0: 'root', 7: 'fifth', 4: 'third', 10: 'seventh', 1: 'ext'}),
    ('7#9', False, {0: 'root', 7: 'fifth', 4: 'third', 10: 'seventh', 3: 'ext'}),
    ('7#11', False, {0: 'root', 7: 'fifth', 4: 'third', 10: 'seventh', 6: 'ext'}),
    ('7b13', False, {0: 'root', 7: 'fifth', 4: 'third', 10: 'seventh', 8: 'ext'}),
    ('7+5', False, {0: 'root', 8: 'color', 4: 'third', 10: 'seventh'}),
    ('7b5', False, {0: 'root', 6: 'color', 4: 'third', 10: 'seventh'}),
])
def test_parse_suffix_table(suffix, minor, tones):
    assert CH.parse_suffix(suffix) == (minor, tones)
