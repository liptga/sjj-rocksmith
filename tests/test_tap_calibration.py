"""tools/tap_calibration.py: the calibration material, the output guard, the calibration window's flow and result
screen and the list of stored calibrations, with a hidden Tk root and a fake audio stream."""
from types import SimpleNamespace

import numpy as np
import pytest

tk = pytest.importorskip('tkinter')
pytest.importorskip('sounddevice')

import tap_calibration as TC  # noqa: E402
import tap_marker as TM  # noqa: E402
from sjjrs import calibration, outputdev  # noqa: E402
from sjjrs.tapedit import Taps  # noqa: E402

SR = 8000
REF = [0.2 * i for i in range(1, 10)]          # 9 onsets in a 2 s piece


class FakeStream:
    def __init__(self, **kw):
        self.kw, self.active, self.time, self.latency, self.closed = kw, False, 0.0, 0.01, False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        self.closed = True


class FakeSettings(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value):
        self[key] = value


class SyncThread:
    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


@pytest.fixture
def root(monkeypatch):
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip('no display for Tk')
    r.withdraw()
    monkeypatch.setattr(TM.sd, 'OutputStream', FakeStream)
    yield r
    r.destroy()


@pytest.fixture
def ans(monkeypatch):
    """Scripted answers of ask_buttons; `ans.asked` collects (title, message, labels)."""
    queue = []
    queue_asked = []

    def ask(parent, title, message, labels):
        queue_asked.append((title, message, labels))
        return queue.pop(0)
    monkeypatch.setattr(TM, 'ask_buttons', ask)
    ns = SimpleNamespace(queue=queue, asked=queue_asked)
    return ns


def piece(stem, beat):
    return SimpleNamespace(n=0, stem=stem, title=stem.title(), tap=f'Tap the {stem}', beat=beat, ref=list(REF),
                           audio=np.zeros(2 * SR, dtype=np.float32), sr=SR,
                           rgb=np.zeros((10, 128, 3), dtype=np.uint8), hop_s=0.01, offset_s=0.064, markers=[],
                           marker_lang='', texts={}, path=None, taps=Taps(duration=2.0))


def pieces():
    return [piece('click', 100.0), piece('largo', 0.0), piece('minuet', None)]


@pytest.fixture
def cal(root, tmp_path):
    """make(key_fn=None) -> an open CalibrationWindow over the hidden root; `make.closed` collects on_close calls."""
    made = []

    def make(key_fn=None, ps=None):
        w = TC.CalibrationWindow(root, FakeSettings(), ps or pieces(), 'MME: Speakers', make.store, make.closed.append,
                                 key_fn=key_fn)
        made.append(w)
        return w
    make.closed = []
    make.store = tmp_path / 'tap_calibration.json'
    yield make
    for w in made:
        if not w.closed:
            w.close(False)


def end(w, at_end=True):
    w.player.stream.active, w.player.reached_end = False, at_end
    w.tick()


def tap_at(w, t):
    w.player.tap_s = lambda d=0.0, c=0.0: t
    w.tap()


def run_piece(w, offset_ms, count=None):
    """Taps `count` reference onsets `offset_ms` late from the very start of the piece and lets it end."""
    w.toggle_play()
    for r in w.loaded.ref[:count]:
        tap_at(w, r + offset_ms / 1000)
    end(w)


def labels(w):
    return [lb['text'] for lb in w.lyric_labels]


# --- material and helpers ---------------------------------------------------------------------------------------

def test_the_committed_material_loads_once():
    ps = TC.load_material()
    assert [p.stem for p in ps] == ['cal_01_morse', 'cal_02_elise', 'cal_03_ode', 'cal_04_minuet']
    doc = __import__('json').loads((TC.CAL_DIR / 'calibration.json').read_text(encoding='utf-8'))
    for p, d in zip(ps, doc['pieces']):
        assert len(p.ref) == d['n_ref']
        assert p.beat == d['beat']['score']
        assert p.tap == d['tap']
        assert p.audio.dtype == np.float32
        assert p.audio.ndim == 1
        assert len(p.rgb)
        assert p.taps.duration == pytest.approx(len(p.audio) / p.sr)
    assert TC.load_material() is ps


def test_machine_name_and_formatting():
    assert TC.machine_name().strip()
    assert TC.fmt_offset(None) == '-'
    assert TC.fmt_offset(47.25) == '+47.2 ms'
    assert TC.fmt_offset(-3) == '-3.0 ms'
    assert len(TC.now()) == 19


def test_run_in_thread_returns_the_result_or_the_error(root, monkeypatch):
    monkeypatch.setattr(TC.threading, 'Thread', SyncThread)
    got = []
    TC.run_in_thread(root, lambda: 5, lambda r, e: got.append((r, e)))

    def broken():
        raise OSError('gone')
    TC.run_in_thread(root, broken, lambda r, e: got.append((r, str(e))))
    root.update()
    assert got == [(5, None), (None, 'gone')]


# --- the guard --------------------------------------------------------------------------------------------------

def test_the_guard_checks_the_output_against_the_store(tmp_path):
    store = tmp_path / 'tap_calibration.json'
    key = ['MME: Speakers']
    guard = TC.OutputGuard(store, FakeSettings(), key_fn=lambda: key[0])
    assert not guard.check()
    assert guard.key == 'MME: Speakers'
    assert guard.entry is None
    outputdev.put(store, 'MME: Speakers', {'offset_ms': 40.0})
    assert guard.check()
    assert guard.entry == {'offset_ms': 40.0}
    key[0] = 'MME: Headset'
    assert not guard.check()
    assert guard.key == 'MME: Headset'


def test_the_guard_opens_the_calibration_and_reports_its_end(root, tmp_path, monkeypatch):
    monkeypatch.setattr(TC.threading, 'Thread', SyncThread)
    monkeypatch.setattr(TC, 'load_material', lambda folder: pieces())
    store = tmp_path / 'tap_calibration.json'
    guard = TC.OutputGuard(store, FakeSettings(), key_fn=lambda: 'MME: Speakers')
    done = []
    guard.calibrate(root, lambda saved, win: done.append((saved, win)))
    assert guard.loading
    assert guard.busy()
    guard.calibrate(root)                                               # a second one is not started
    root.update()
    win = guard.window
    assert isinstance(win, TC.CalibrationWindow)
    assert win.output_key == 'MME: Speakers'
    assert not guard.loading
    win.back()
    assert done == [(False, win)]
    assert guard.window is None
    assert not guard.busy()
    guard.calibrate(root, lambda saved, win: done.append((saved, win)))
    root.update()
    win = guard.window
    outputdev.put(store, 'MME: Speakers', {'offset_ms': 40.0})
    win.close(True)                                                     # as Save does
    assert done[-1] == (True, win)
    assert guard.entry == {'offset_ms': 40.0}
    guard.calibrate(root)                                               # without on_done
    root.update()
    guard.window.close(False)
    assert guard.window is None


def test_the_guard_reports_a_material_that_cannot_be_loaded(root, tmp_path, monkeypatch, ans):
    monkeypatch.setattr(TC.threading, 'Thread', SyncThread)
    guard = TC.OutputGuard(tmp_path / 's.json', FakeSettings(), key_fn=lambda: 'k', folder=tmp_path / 'none')
    done = []
    ans.queue.append('OK')
    guard.calibrate(root, lambda saved, err: done.append((saved, type(err))))
    root.update()
    assert done == [(False, FileNotFoundError)]
    assert 'cannot be loaded' in ans.asked[0][1]
    assert guard.window is None
    assert not guard.loading
    ans.queue.append('OK')
    guard.calibrate(root)                                               # without on_done
    root.update()
    assert len(ans.asked) == 2


# --- the calibration flow ---------------------------------------------------------------------------------------

def test_the_window_starts_on_the_first_piece_and_taps_count_at_once(cal):
    w = cal()
    assert w.title() == 'Tap calibration - MME: Speakers'
    assert w.loaded.stem == 'click'
    assert w.index == 0
    assert not w.player.click_on
    assert w.player.speed == 1.0
    assert w.seek.instate(['disabled'])
    w.draw()
    assert labels(w) == ['Piece 1 of 3   (beat tightness 100)', 'Click',
                         'Tap the click - Space or a mouse button, from the start to the end.']
    assert w.play_btn['text'] == '▶ Tap'
    assert [b['text'] for b in w.piece_btns] == ['[1]', '2', '3']
    w.draw()                                                            # unchanged texts are not set again
    w.toggle_play()
    assert w.playing()
    assert w.play_btn['text'] == 'Stop'
    tap_at(w, 0.5)                                                      # no listening run: this tap counts
    assert w.taps.times == [0.5]


def test_space_starts_a_stopped_piece_and_taps_a_running_one(cal):
    w = cal()
    assert w.on_space(SimpleNamespace(time=0)) == 'break'
    assert w.playing()
    assert w.taps.times == []
    w.player.tap_s = lambda d=0.0, c=0.0: 0.4
    assert w.on_space(SimpleNamespace(time=0)) == 'break'
    assert w.taps.times == [0.4]


def test_stop_again_and_an_early_stream_end_restart_the_run(cal):
    w = cal()
    w.toggle_play()
    tap_at(w, 0.25)
    assert w.taps.times == [0.25]
    w.toggle_play()                                                     # Stop: the run starts over
    assert not w.playing()
    assert w.taps.times == []
    w.toggle_play()
    tap_at(w, 0.25)
    w.again()
    assert w.playing()
    assert w.taps.times == []
    assert w.pos == 0.0
    tap_at(w, 0.25)
    end(w, at_end=False)                                                # the stream died before the end
    assert w.taps.times == []
    assert w.loaded.stem == 'click'
    assert not w.results


def test_every_piece_can_be_started_over_in_any_order(cal):
    w = cal()
    run_piece(w, 40)
    assert w.index == 1
    assert set(w.results) == {'click'}                 # the next piece without a result is up
    assert [b['text'] for b in w.piece_btns] == ['1 ✓', '[2]', '3']
    w.select(0)                                                         # the first one again
    w.draw()
    assert w.index == 0
    assert not w.playing()
    assert w.taps.times == []
    assert 'done' in labels(w)[0]
    assert [b['text'] for b in w.piece_btns] == ['[1] ✓', '2', '3']
    old = w.results['click']['median_ms']
    run_piece(w, 70)                                                    # replaces its result
    assert w.results['click']['median_ms'] != old
    assert w.index == 1
    w.toggle_play()
    tap_at(w, 0.3)
    w.select(2)                                                         # a running run is dropped
    assert not w.playing()
    assert w.index == 2
    assert w.taps.times == []
    assert w.loaded.stem == 'minuet'
    run_piece(w, 40)                                                    # after the last one: the first without result
    assert w.index == 1
    assert set(w.results) == {'click', 'minuet'}


def test_moving_by_hand_is_off(cal):
    w = cal()
    w.on_press(SimpleNamespace(time=0, x=100))
    w.on_drag(SimpleNamespace(x=0))
    w.on_wheel(SimpleNamespace(delta=-120))
    w.on_seek_press(None)
    w.on_seek_release(None)
    assert w.pos == 0.0
    assert not w.playing()


def test_a_good_calibration_is_saved_for_the_output(cal):
    w = cal()
    run_piece(w, 50)
    assert w.loaded.stem == 'largo'
    assert labels(w)[0] == 'Piece 2 of 3   (beat tightness 0)'
    run_piece(w, 50)
    assert labels(w)[0] == 'Piece 3 of 3'                               # no beat score
    run_piece(w, 50)
    r = w.result
    assert r['ok']
    assert r['offset_ms'] == pytest.approx(50)
    assert r['n_matched'] == 27
    assert r['fit'] is None
    assert w.result_frame.winfo_exists()
    assert not w.canvas.winfo_manager()
    assert w.offset_label['text'] == 'Your tap delay: +50 ms'
    assert w.status_label['text'].startswith('The calibration')
    assert w.table.item('click')['values'][3] == '9 / 9'
    assert w.table.item('largo')['values'][8] == 'yes'
    assert not w.repeat_btn.winfo_manager()
    assert not w.save_btn.instate(['disabled'])
    w.save()
    entry = outputdev.get(cal.store, 'MME: Speakers')
    assert entry['offset_ms'] == pytest.approx(50)
    assert entry['device'] == TC.machine_name()
    assert set(entry['pieces']) == {'click', 'largo', 'minuet'}
    assert entry['app_version']
    assert cal.closed == [True]
    assert w.closed


def test_failing_pieces_are_taken_up_again(cal):
    w = cal()
    run_piece(w, 30)
    run_piece(w, 30, count=4)                                           # 4 of 9 notes: coverage too low
    run_piece(w, 30)
    r = w.result
    assert not r['ok']
    assert r['failing'] == ['largo']
    assert w.save_btn.instate(['disabled'])
    assert w.repeat_btn['text'] == 'Repeat failing pieces'
    assert 'Largo' in w.status_label['text']
    assert w.table.item('largo')['values'][8] == 'NO'
    w.save()                                                            # not good: nothing is stored
    assert outputdev.get(cal.store, 'MME: Speakers') is None
    assert not w.closed
    w.repeat()
    assert w.result_frame is None
    assert w.canvas.winfo_manager()
    assert w.loaded.stem == 'largo'
    assert w.index == 1
    assert set(w.results) == {'click', 'minuet'}                        # only the failing piece is taken up again
    assert labels(w)[0] == 'Piece 2 of 3   (beat tightness 0)'
    run_piece(w, 30)
    assert w.result['ok']
    assert w.result['offset_ms'] == pytest.approx(30)


def test_back_to_the_pieces_keeps_every_result(cal):
    w = cal()
    for count in (9, 4, 9):
        run_piece(w, 30, count=count)
    assert w.result_frame is not None
    w.to_pieces()
    assert w.result_frame is None
    assert w.canvas.winfo_manager()
    assert w.index == 0
    assert w.result is None
    assert set(w.results) == {'click', 'largo', 'minuet'}
    run_piece(w, 30)                                                    # every piece has a result again
    assert w.result_frame is not None
    assert w.result is not None


def test_a_beat_dependent_delay_shows_the_fit(cal):
    w = cal()
    run_piece(w, 20)
    run_piece(w, 80)
    run_piece(w, 50)
    fit = w.result['fit']
    assert fit['b'] == pytest.approx(-0.6)
    assert fit['a'] == pytest.approx(80)
    texts = [c['text'] for c in w.result_frame.winfo_children() if isinstance(c, tk.Label)]
    assert 'The delay depends on the beat tightness: +80 ms -60 ms per 100 points.' in texts


def test_nothing_usable_and_a_too_uncertain_result(cal, monkeypatch):
    w = cal()
    for _ in range(3):
        run_piece(w, 0, count=0)
    assert w.result['offset_ms'] is None
    assert w.offset_label['text'] == 'no usable piece'
    assert w.table.item('click')['values'][5] == '-'
    assert w.table.item('click')['values'][6] == '-'
    monkeypatch.setattr(calibration, 'MAX_SE_MS', -1.0)
    w = cal()
    for _ in range(3):
        run_piece(w, 10)
    assert not w.result['ok']
    assert not w.result['failing']
    assert w.repeat_btn['text'] == 'Repeat all pieces'
    assert 'standard error is above' in w.status_label['text']
    w.repeat()
    assert w.index == 0
    assert not w.results                               # all of them again


def test_a_changed_output_starts_the_calibration_again(cal, ans):
    key = ['MME: Speakers']
    w = cal(key_fn=lambda: key[0])
    run_piece(w, 40)
    assert w.results
    key[0] = 'MME: Headset'
    ans.queue.append('OK')
    w.toggle_play()
    assert not w.playing()
    assert 'MME: Headset' in ans.asked[0][1]
    assert w.output_key == 'MME: Headset'
    assert w.title() == 'Tap calibration - MME: Headset'
    assert not w.results
    assert w.loaded.stem == 'click'
    assert w.index == 0
    w.toggle_play()
    assert w.playing()


def test_cancel_asks_once_something_was_tapped(cal, ans):
    w = cal()
    assert w.back()
    assert cal.closed == [False]
    assert not ans.asked
    w = cal()
    run_piece(w, 40)
    w.toggle_play()
    tap_at(w, 0.3)
    ans.queue.append('Go on')
    assert not w.back()
    assert not w.closed
    assert w.taps.times == []
    assert not w.playing()
    assert ans.asked[0][2] == ('Cancel calibration', 'Go on')
    ans.queue.append('Go on')
    assert not w.back()                                                 # stopped already
    ans.queue.append('Cancel calibration')
    assert w.back()
    assert cal.closed == [False, False]


def test_the_spectrogram_tiles_follow_the_recording_the_position_and_the_size(cal, monkeypatch):
    # the tap window of the songs uses the same drawing: any position (a seek) and a changed size must work, and
    # another recording (the next calibration piece) must not keep the tiles of the previous one
    monkeypatch.setattr(TM, 'TILE_PX', 64)
    monkeypatch.setattr(TM, 'PRELOAD_S', 10.0)
    w = cal()
    w.pos = 0.1
    w.draw_spectrogram(600, 100)                                        # 100 px per second, a 2 s piece = 200 px
    assert w.tiles_of is w.pieces[0]
    assert {0, 1, 2, 3} <= set(w.tiles)   # the whole piece is prepared
    first = {k: t[0] for k, t in w.tiles.items() if t[0] is not None}
    w.pos = 1.9                                                         # a seek to the end
    w.draw_spectrogram(600, 100)
    assert all(w.tiles[k][0] is first[k] for k in first)                # nothing was made twice
    w.select(1)
    w.draw_spectrogram(600, 100)
    assert w.tiles_of is w.pieces[1]
    assert all(w.tiles[k][0] is not first[k] for k in first)            # the tiles of the new piece
    before = {k: t[0] for k, t in w.tiles.items() if t[0] is not None}
    w.draw_spectrogram(500, 100)                                        # the window was resized
    assert all(w.tiles[k][0] is not before[k] for k in before if k in w.tiles and w.tiles[k][0] is not None)


def test_closing_over_a_tap_window_gives_it_its_grab_back(root, tmp_path, cal):
    loaded = SimpleNamespace(n=7, lang='H', audio=np.zeros(SR, dtype=np.float32), sr=SR,
                             rgb=np.zeros((10, 128, 3), dtype=np.uint8), hop_s=0.01, offset_s=0.064, markers=[],
                             marker_lang='H', texts={}, path=tmp_path / 'm.txt', taps=Taps((), 1.0))
    tw = TM.TapWindow(root, FakeSettings(), loaded, 'T', 0.0, False, lambda saved: None)
    w = TC.CalibrationWindow(tw, FakeSettings(), pieces(), 'k', cal.store, lambda saved: None)
    w.close(False)
    assert tw.winfo_exists()
    assert not tw.closed
    closed = []
    w = TC.CalibrationWindow(tw, FakeSettings(), pieces(), 'k', cal.store, closed.append)
    w.toggle_play()
    w.hint('x')
    tw.close(False)                                                     # the tap window is gone first
    assert closed == [False]
    assert w.closed
    assert w.player.stream is None
    w.close(False)                                                      # already closed: nothing
    assert closed == [False]


# --- the list of stored calibrations ----------------------------------------------------------------------------

def test_the_dialog_lists_the_calibrations_and_starts_one(root, tmp_path):
    store = tmp_path / 'tap_calibration.json'
    outputdev.put(store, 'MME: Speakers', {'offset_ms': 47.3, 'se_ms': 2.1, 'date': '2026-11-08T12:00:00'})
    outputdev.put(store, 'MME: Headset', {'offset_ms': None})
    started = []
    d = TC.CalibrationsDialog(root, store, 'MME: Speakers', lambda: started.append(True))
    rows = [d.table.item(i) for i in d.table.get_children()]
    assert [r['values'] for r in rows] == [['MME: Headset', '-', '-', ''],
                                           ['MME: Speakers', '+47.3 ms', '2.1 ms', '2026-11-08T12:00:00']]
    assert rows[1]['tags'] == ['current']
    assert rows[0]['tags'] == ''
    d.calibrate_btn.invoke()
    assert started == [True]
    assert not d.winfo_exists()
