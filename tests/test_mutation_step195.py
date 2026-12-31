"""Mutation step 195: plan.time_at / grid_positions, song_fixes.equal_chunks / plan_156, outputdev.full_name /
current_key, score2bass.assign_frets, tapedit.Taps.load."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import numpy as np
import pytest

import score2bass
from sjjrs import outputdev as O
from sjjrs import plan as P
from sjjrs import song_fixes
from sjjrs.tapedit import Taps


# ------------------------------------------------------------------------------------------------ plan

def test_time_at_inside_a_flat_tail_interval_is_interpolated_not_extrapolated():
    pl = P.Plan([], np.array([0.0, 1.0, 2.0]), np.array([0.0, 1.0, 1.0]), 2.0)     # flat last beat interval
    assert float(pl.time_at(1.5)) == 1.0                  # inside the grid: plain interpolation
    assert float(pl.time_at(3.0)) == pytest.approx(1.0 + 1e-3)    # beyond it: the clamped slope


def test_grid_positions_merge_only_points_closer_than_a_micro_quarter():
    segs = [P.Segment('verse', Fr(0), Fr(1), 1, pos=0.0), P.Segment('verse', Fr(0), Fr(1), 2, pos=1.0000001)]
    assert list(P.grid_positions(segs)) == [0.0, 1.0, 2.0]       # 1.0000001 rounds (6 digits) onto 1.0 and 2.0


# ------------------------------------------------------------------------------------------------ song_fixes

def test_equal_chunks_tolerates_a_marker_without_text():
    markers = [(1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0)]
    assert song_fixes.equal_chunks(markers, {1: '1. a'}, 2) == [markers[:2], markers[2:]]    # pids 2-4 have no text


def song_156(pass_2=True, verse_3=True):
    ms = [SimpleNamespace(pass_no=1, orig=0, start=Fr(0)),
          SimpleNamespace(pass_no=2 if pass_2 else 1, orig=1, start=Fr(8)),
          SimpleNamespace(pass_no=0, orig=song_fixes.PLAN_156_VERSE_3 if verse_3 else 99, start=Fr(20))]
    return SimpleNamespace(number=156, measures=ms)


def test_plan_156_reads_texts_by_the_paragraph_id_and_needs_both_windows():
    texts = {10: '1. a', 11: 'b', 12: '2. c', 13: '', 14: '3. d'}
    markers = [(10, 1.5, 2.5), (11, 2.5, 3.5), (12, 3.5, 4.5), (13, 4.5, 5.5), (14, 5.5, 6.5)]
    plans = song_fixes.plan_156(song_156(), markers, texts)
    assert [(p.verse, p.markers, p.text_verse, p.q_lo, p.q_hi) for p in plans] == [
        (1, markers[0:2], 1, 0.0, 8.0), (2, markers[2:3], 2, 8.0, 20.0), (3, markers[4:], 2, 20.0, None)]
    assert song_fixes.plan_156(song_156(pass_2=False), markers, texts) is None
    assert song_fixes.plan_156(song_156(verse_3=False), markers, texts) is None


# ------------------------------------------------------------------------------------------------ outputdev

CUT = 'DELL C5519Q (NVIDIA High Defini'
WHOLE = 'DELL C5519Q (NVIDIA High Definition Audio)'


def test_full_name_counts_only_devices_with_an_output_channel():
    assert len(CUT) == O.MME_NAME_LEN
    assert O.full_name(CUT, [{'name': WHOLE}]) == CUT                               # no channel entry: not an output
    assert O.full_name(CUT, [{'name': WHOLE, 'max_output_channels': 0}]) == CUT
    assert O.full_name(CUT, [{'name': WHOLE, 'max_output_channels': 1}]) == WHOLE   # a mono output counts


class StrictSd:
    def __init__(self, name):
        self.name = name

    def query_devices(self, kind=None):
        if kind is None:
            return [{'name': WHOLE, 'max_output_channels': 2}]
        assert kind == 'output'
        return {'name': self.name, 'hostapi': 0}

    def query_hostapis(self, index):
        return {'name': 'MME'}


def test_current_key_asks_for_the_output_kind_and_the_device_listing():
    assert O.current_key(refresh=False, sd=StrictSd(CUT)) == 'MME: ' + WHOLE      # listing used to undo the cut name
    assert O.current_key(refresh=False, sd=StrictSd('Speakers')) == 'MME: Speakers'


# ------------------------------------------------------------------------------------------------ score2bass

def test_assign_frets_bottleneck_uses_the_real_first_layer():
    # one move in the last layer must stay within the bottleneck plus the slack; found by search
    got = score2bass.assign_frets([40, 48, 25], score2bass.DROPD_TUNING, 21)
    assert got == [(2, 2), (1, 5), (4, 0)]


# ------------------------------------------------------------------------------------------------ tapedit

def test_load_leaves_the_list_not_dirty(tmp_path):
    t = Taps([1.0], 60.0)
    t.dirty = True
    t.load(tmp_path / 'missing.txt')
    assert t.dirty is False
    assert t.times == []
