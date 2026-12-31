"""The audible playback position (sjjrs/playpos.py)."""
import pytest

from sjjrs.playpos import heard_position

SR = 1000
HIST = [(1.0, 0, 1.0, 256), (1.256, 256, 1.0, 256), (1.512, 512, 0.5, 256)]


def test_an_inactive_stream_reports_the_reached_position():
    assert heard_position(777.0, 1.0, HIST, SR, 5.0, 0.1, False) == 777.0


def test_the_position_is_interpolated_inside_the_block_that_is_playing():
    assert heard_position(900.0, 1.0, HIST, SR, 1.1, 0.1, True) == pytest.approx(100)          # 0.1 s into block 1
    assert heard_position(900.0, 1.0, HIST, SR, 1.3, 0.1, True) == pytest.approx(256 + 44)      # block 2
    assert heard_position(900.0, 1.0, HIST, SR, 1.6, 0.1, True) == pytest.approx(512 + 88 * 0.5)  # slowed block


def test_the_position_does_not_run_past_the_end_of_its_block():
    assert heard_position(900.0, 1.0, HIST, SR, 9.0, 0.1, True) == pytest.approx(512 + 256 * 0.5)


def test_a_tap_extrapolates_past_the_latest_block():
    assert heard_position(900.0, 1.0, HIST, SR, 2.0, 0.1, True, extrapolate=True) == pytest.approx(512 + 488 * 0.5)
    assert heard_position(900.0, 1.0, HIST, SR, 1.3, 0.1, True, extrapolate=True) == pytest.approx(256 + 44)


def test_before_the_first_logged_block_the_first_start_is_returned():
    assert heard_position(900.0, 1.0, HIST, SR, 0.5, 0.1, True) == 0


def test_entries_without_a_dac_time_fall_back_to_the_output_latency():
    hist = [(0.0, 0, 1.0, 256)]
    assert heard_position(500.0, 1.0, hist, SR, 2.0, 0.1, True) == pytest.approx(400)
    assert heard_position(500.0, 0.5, [], SR, 2.0, 0.1, True) == pytest.approx(450)
    assert heard_position(10.0, 1.0, [], SR, 2.0, 0.1, True) == 0.0                              # never negative
