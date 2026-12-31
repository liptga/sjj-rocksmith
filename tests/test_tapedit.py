"""The tap-editing model of the tap window (sjjrs/tapedit.py)."""
import pytest

from sjjrs.tapedit import SCOPES, NoTap, Taps
from sjjrs.taps import parse_marks


def taps(*times, duration=60.0):
    return Taps(times, duration)


def test_a_new_list_is_sorted_and_not_dirty():
    t = taps(3.0, 1.0, 2.0)
    assert t.times == [1.0, 2.0, 3.0]
    assert not t.dirty
    assert t.duration == 60.0
    assert SCOPES == ('this', 'this+next', 'all')


def test_add_inserts_in_time_order_and_sets_dirty():
    t = taps(1.0, 3.0)
    assert t.add(2.0) == 1
    assert t.add(0.5) == 0
    assert t.add(4.0) == 4
    assert t.times == [0.5, 1.0, 2.0, 3.0, 4.0]
    assert t.dirty


def test_add_to_an_empty_list():
    t = taps()
    assert t.add(1.0) == 0
    assert t.times == [1.0]


def test_a_tap_within_20_ms_of_a_neighbour_is_a_double_tap():
    t = taps(1.0, 2.0)
    assert t.add(1.02) is None          # exactly 20 ms after the previous one
    assert t.add(1.98) is None          # exactly 20 ms before the next one
    assert t.add(1.0) is None
    assert not t.dirty
    assert t.times == [1.0, 2.0]
    assert t.add(1.021) == 1            # just over 20 ms
    assert t.add(1.978) == 2


def test_selected_is_the_nearest_tap_within_half_a_second():
    t = taps(1.0, 1.6)
    assert t.selected(1.2) == 0
    assert t.selected(1.4) == 1
    assert t.selected(1.5) == 1         # 0.1 s from 1.6, 0.5 s from 1.0
    assert t.selected(0.5) == -1        # exactly 0.5 s away: not selected
    assert t.selected(0.51) == 0
    assert taps().selected(1.0) == -1


def test_scope_range():
    t = taps(1.0, 2.0, 3.0)
    assert t.scope_range('this', 2.1) == (1, 1)
    assert t.scope_range('this+next', 2.1) == (1, 2)
    assert t.scope_range('all', 10.0) == (0, 2)
    with pytest.raises(NoTap, match='green line'):
        t.scope_range('this', 10.0)
    with pytest.raises(NoTap):
        t.scope_range('this+next', 10.0)
    assert taps().scope_range('this', 1.0) is None
    assert taps().scope_range('all', 1.0) is None


def test_count():
    t = taps(1.0, 2.0, 3.0)
    assert t.count('this', 1.0) == 1
    assert t.count('this+next', 2.0) == 2
    assert t.count('all', 99.0) == 3
    assert taps().count('all', 0.0) == 0


def test_shift_moves_the_scope_and_keeps_the_selected_tap_under_the_line():
    t = taps(1.0, 2.0, 3.0)
    assert t.shift('this', 2.1, 50) == pytest.approx(2.05)
    assert t.times == pytest.approx([1.0, 2.05, 3.0])
    assert t.dirty
    assert t.shift('this+next', 2.05, -10) == pytest.approx(2.04)
    assert t.times == pytest.approx([1.0, 2.04, 2.99])


def test_shift_stops_at_the_neighbouring_taps():
    t = taps(1.0, 1.02, 1.04)
    assert t.shift('this', 1.02, 50) == pytest.approx(1.039)
    assert t.times == pytest.approx([1.0, 1.039, 1.04])
    assert t.shift('this', 1.039, -50) == pytest.approx(1.001)
    assert t.times == pytest.approx([1.0, 1.001, 1.04])


def test_shift_stops_at_the_ends_of_the_song():
    t = taps(0.02, 59.97, duration=60.0)
    assert t.shift('this', 0.0, -50) == pytest.approx(0.0)
    assert t.times[0] == 0.0
    assert t.shift('this', 60.0, 50) == pytest.approx(60.0)
    assert t.times[-1] == pytest.approx(60.0)


def test_shift_all_without_a_selected_tap_keeps_the_position():
    t = taps(1.0, 2.0)
    assert t.shift('all', 10.0, 10) == 10.0
    assert t.times == pytest.approx([1.01, 2.01])
    assert t.shift('all', 1.0, -50) == pytest.approx(0.96)      # with a selected tap it follows it


def test_shift_of_an_empty_list_or_without_selection():
    t = taps()
    assert t.shift('this', 5.0, 10) == 5.0
    assert not t.dirty
    one = taps(1.0)
    with pytest.raises(NoTap):
        one.shift('this', 9.0, 10)


def test_delete_this_keeps_the_position():
    t = taps(1.0, 2.0, 3.0)
    assert t.delete('this', 2.1) == 2.1
    assert t.times == [1.0, 3.0]
    assert t.dirty


def test_delete_this_and_next_goes_to_the_last_remaining_tap():
    t = taps(1.0, 2.0, 3.0)
    assert t.delete('this+next', 2.0) == 1.0
    assert t.times == [1.0]


def test_delete_from_the_first_tap_goes_to_the_start():
    t = taps(1.0, 2.0, 3.0)
    assert t.delete('this+next', 1.1) == 0.0
    assert t.times == []
    t = taps(1.0, 2.0)
    assert t.delete('all', 7.0) == 0.0
    assert t.times == []


def test_delete_of_an_empty_list_or_without_selection():
    t = taps()
    assert t.delete('all', 3.0) == 3.0
    assert not t.dirty
    one = taps(1.0)
    with pytest.raises(NoTap):
        one.delete('this', 5.0)


def test_jump_to_the_previous_and_next_tap():
    t = taps(1.0, 2.0, 3.0)
    assert t.jump(2.0, 1) == 3.0
    assert t.jump(2.0, -1) == 1.0
    assert t.jump(2.0005, 1) == 3.0     # within 1 ms of a tap counts as on it
    assert t.jump(1.9995, -1) == 1.0
    assert t.jump(2.5, 1) == 3.0
    assert t.jump(2.5, -1) == 2.0
    assert t.jump(3.0, 1) == 3.0        # nothing that way: unchanged
    assert t.jump(1.0, -1) == 1.0
    assert taps().jump(4.0, 1) == 4.0
    assert taps().jump(4.0, -1) == 4.0


def test_resume_pos():
    assert taps(1.0, 10.0).resume_pos() == 8.0
    assert taps(1.5).resume_pos() == 0.0
    assert taps().resume_pos() == 0.0


def test_clear_makes_an_empty_dirty_list():
    t = taps(1.0, 2.0)
    t.clear()
    assert t.times == []
    assert t.dirty


def test_load_a_missing_file_is_an_empty_clean_list(tmp_path):
    t = taps(1.0)
    t.dirty = True
    t.load(tmp_path / 'none.txt')
    assert t.times == []
    assert not t.dirty


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / 'sjjm_H_001_marks.txt'
    t = taps(2.5, 1.25, 63.125)
    t.dirty = True
    t.save(path)
    assert not t.dirty
    assert path.read_text(encoding='utf-8').splitlines()[0] == '  1  00:01.250  (1.250 s)'
    assert parse_marks(path) == [1.25, 2.5, 63.125]
    u = taps()
    u.load(path)
    assert u.times == [1.25, 2.5, 63.125]
    assert not u.dirty


def test_load_sorts_an_unordered_file(tmp_path):
    path = tmp_path / 'm.txt'
    path.write_text('  1  00:02.000  (2.000 s)\n  2  00:01.000  (1.000 s)\n', encoding='utf-8')
    t = taps()
    t.load(path)
    assert t.times == [1.0, 2.0]


def test_saving_an_empty_list_removes_the_file(tmp_path):
    path = tmp_path / 'm.txt'
    path.write_text('  1  00:01.000  (1.000 s)\n', encoding='utf-8')
    t = taps()
    t.clear()
    t.save(path)
    assert not path.exists()
    assert not t.dirty
    t.save(path)                        # nothing to remove: no error
    assert not path.exists()
