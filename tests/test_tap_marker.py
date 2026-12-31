"""tools/tap_marker.py: TapPlayer and the helpers with a fake audio stream, the song loading, the start dialog and
the tap window with a hidden Tk root (dialogs monkeypatched)."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

tk = pytest.importorskip('tkinter')
pytest.importorskip('sounddevice')

import tap_marker as TM  # noqa: E402
from conftest import write_wav  # noqa: E402
from sjjrs.tapedit import Taps  # noqa: E402
from sjjrs.taps import parse_marks  # noqa: E402


class FakeStream:
    def __init__(self, **kw):
        self.kw, self.active, self.time, self.latency, self.closed = kw, False, 0.0, 0.01, False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        self.closed = True


def dac(t):
    return SimpleNamespace(outputBufferDacTime=t)


@pytest.fixture
def fake_sd(monkeypatch):
    monkeypatch.setattr(TM.sd, 'OutputStream', FakeStream)


def run_block(player, frames=256, dac_time=1.0):
    out = np.zeros((frames, 1), dtype=np.float32)
    player.stream.kw['callback'](out, frames, dac(dac_time), None)
    return out[:, 0]


# --- helpers ----------------------------------------------------------------------------------------------------

def test_fmt_ms():
    assert TM.fmt_ms(0) == '00:00.000'
    assert TM.fmt_ms(75.5) == '01:15.500'
    assert TM.fmt_ms(59.9996) == '01:00.000'


def test_tap_line_is_the_tap_file_format():
    assert TM.tap_line(0, 75.5) == '  1  01:15.500  (75.500 s)'


def test_click_wave_matches_the_android_click():
    w = TM.click_wave(44100)
    assert len(w) == TM.CLICK_LEN
    assert w.dtype == np.float32
    assert w[0] == 0
    i = 10
    assert w[i] == pytest.approx(16000 / 32768 * np.sin(2 * np.pi * 1800 * i / 44100) * np.exp(-i / 180), rel=1e-5)
    assert abs(w).max() < 0.5
    assert abs(w[-50:]).max() < 0.01


def test_event_delay_s():
    assert TM.event_delay_s(1000, tick=lambda: 1040) == pytest.approx(0.040)
    assert TM.event_delay_s(1000, tick=lambda: 1000) == 0.0
    assert TM.event_delay_s(1000, tick=lambda: 1000 + TM.MAX_EVENT_DELAY_MS) == pytest.approx(0.25)
    assert TM.event_delay_s(1000, tick=lambda: 1001 + TM.MAX_EVENT_DELAY_MS) == 0.0    # too long: not trusted
    assert TM.event_delay_s(1000, tick=lambda: 990) == 0.0                              # event "in the future"
    assert TM.event_delay_s(0xFFFFFFF0, tick=lambda: 0x10) == pytest.approx(0.032)      # GetTickCount wrapped
    assert TM.event_delay_s(-16, tick=lambda: 16) == pytest.approx(0.032)               # a signed tick count


def test_event_delay_s_uses_the_tick_count_only_on_windows(monkeypatch):
    monkeypatch.setattr(TM.sys, 'platform', 'linux')
    assert TM.event_delay_s(5) == 0.0
    monkeypatch.setattr(TM.sys, 'platform', 'win32')
    monkeypatch.setattr(TM, '_tick_count', lambda: 105)
    assert TM.event_delay_s(5) == pytest.approx(0.1)


@pytest.mark.skipif(sys.platform != 'win32', reason='GetTickCount is Windows only')
def test_tick_count_is_the_windows_millisecond_clock():
    assert isinstance(TM._tick_count(), int)


# --- TapPlayer --------------------------------------------------------------------------------------------------

def ramp_player(n=4000, sr=8000):
    return TM.TapPlayer(np.arange(n, dtype=np.float32) / n, sr)


def test_playback_at_speed_one_and_a_half(fake_sd):
    p = ramp_player()
    p.play(0.1)                                                     # sample 800
    assert p.active()
    assert p.stream.kw['blocksize'] == TM.BLOCKSIZE
    assert p.stream.kw['latency'] == 'low'
    out = run_block(p)
    assert out[0] == pytest.approx(800 / 4000)
    assert out[255] == pytest.approx(1055 / 4000)
    assert p.history[-1] == (1.0, 800.0, 1.0, 256)
    p.speed = 0.5
    assert p.speed == 0.5
    out = run_block(p)
    assert out[0] == pytest.approx(1056 / 4000)
    assert out[1] == pytest.approx(1056.5 / 4000)
    assert p._pos == pytest.approx(1056 + 128)


def test_play_clamps_a_negative_start_and_restarts_a_running_stream(fake_sd):
    p = ramp_player()
    p.play(-1.0)
    first = p.stream
    p.play(0.0)
    assert first.closed
    assert p.stream is not first
    assert p._pos == 0.0


def test_end_of_the_song_stops_the_callback(fake_sd):
    p = ramp_player()
    p.play(3900 / 8000)
    out = np.zeros((256, 1), dtype=np.float32)
    callback = p.stream.kw['callback']
    time_info = dac(1.0)
    with pytest.raises(TM.sd.CallbackStop):
        callback(out, 256, time_info, None)
    assert p.reached_end
    assert p._pos == 3999
    assert out[98, 0] > 0.99
    assert (out[99:, 0] == 0).all()           # silence after the last sample pair


def test_the_click_lands_on_the_tap_sample(fake_sd):
    p = TM.TapPlayer(np.zeros(8000, dtype=np.float32), 8000)
    p.click_on = True
    p.set_clicks([0.05, 0.01])                                      # unsorted: samples 80 and 400
    p.play(0.0)
    out = run_block(p)
    wave = p._click
    assert (out[:80] == 0).all()
    assert out[81] == pytest.approx(wave[1])
    assert out[255] == pytest.approx(wave[175])
    out = run_block(p)                                              # samples 256..511: the click goes on until
    assert out[0] == pytest.approx(wave[176])                       # the next tap (400 = offset 144) restarts it
    assert out[143] == pytest.approx(wave[319])
    assert out[145] == pytest.approx(wave[1])


def test_the_click_follows_the_speed_and_ends(fake_sd):
    p = TM.TapPlayer(np.zeros(8000, dtype=np.float32), 8000)
    p.click_on = True
    p.set_clicks([0.02])                                            # sample 160
    p.speed = 0.5
    p.play(0.0)
    run_block(p)                                                    # 0..128: before the tap
    assert p._click_at == -1
    out = run_block(p)                                              # 128..256: the tap is at output frame 64
    assert out[63] == 0
    assert out[65] == pytest.approx(p._click[1])
    for _ in range(5):
        run_block(p)
    assert p._click_at == -1                                        # 1100 samples later the click is over
    out = run_block(p)
    assert (out == 0).all()


def test_no_click_when_switched_off_or_without_taps(fake_sd):
    p = TM.TapPlayer(np.zeros(8000, dtype=np.float32), 8000)
    p.set_clicks([0.01])
    p.play(0.0)
    assert (run_block(p) == 0).all()
    p.click_on = True
    p.set_clicks([])
    assert (run_block(p) == 0).all()


def test_a_long_click_at_the_block_end_keeps_sounding(fake_sd):
    p = TM.TapPlayer(np.zeros(8000, dtype=np.float32), 8000)
    p.click_on = True
    p.set_clicks([0.0])
    p.play(0.0)
    run_block(p, frames=2000)                                       # the whole click inside one block
    assert p._click_at == -1


def test_heard_s_with_and_without_dac_times(fake_sd):
    p = ramp_player()
    assert p.heard_s() == 0.0
    assert p.duration() == 0.5                 # no stream yet
    p.play(0.0)
    run_block(p, dac_time=1.0)
    p.stream.time = 1.01
    assert p.heard_s() == pytest.approx(80 / 8000)
    assert p.heard_s(event_delay_s=0.005) == pytest.approx(40 / 8000)
    p.history.clear()
    p.history.append((0.0, 0.0, 1.0, 256))                         # no DAC time: the stream latency is subtracted
    assert p.heard_s() == pytest.approx((256 - 0.01 * 8000) / 8000)
    p.stream = SimpleNamespace(active=True, latency=0.0)            # no .time: the reached position
    assert p.heard_s() == pytest.approx(256 / 8000)


def test_a_tap_subtracts_the_calibration_and_extrapolates(fake_sd):
    p = ramp_player()
    p.play(0.0)
    run_block(p, dac_time=1.0)
    p.stream.time = 1.02
    assert p.heard_s(calib_s=0.01) == pytest.approx(80 / 8000)
    assert p.tap_s(0.005, 0.005) == pytest.approx(80 / 8000)
    p.stream.time = 1.03                                            # past the block (256 samples = 32 ms)
    assert p.heard_s(calib_s=-0.01) == pytest.approx(256 / 8000)    # the shown position stays in the block
    assert p.tap_s(calib_s=-0.01) == pytest.approx(320 / 8000)      # a tap continues at the block's speed


def test_stop_keeps_the_heard_position(fake_sd):
    p = ramp_player()
    p.play(0.0)
    run_block(p, dac_time=1.0)
    p.stream.time = 1.02
    stream = p.stream
    assert p.stop() == pytest.approx(160 / 8000)
    assert stream.closed
    assert p.stream is None
    assert not p.active()
    assert p.heard_s() == pytest.approx(160 / 8000)
    assert p.stop() == pytest.approx(160 / 8000)


# --- loading a song and the start dialog ------------------------------------------------------------------------

SR = 8000


class FakeSettings(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value):
        self[key] = value


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip('no display for Tk')
    r.withdraw()
    yield r
    r.destroy()


def song_cfg(tmp_path):
    return {'data_dir': str(tmp_path),
            'recordings': {'dir': 'mp3', 'language': 'H', 'file_pattern': 'sjjm_{lang}_{n:03d}.wav'}}


def test_load_song_reads_everything_the_window_needs(tmp_path, monkeypatch):
    (tmp_path / 'mp3').mkdir()
    stereo = np.stack([np.sin(np.arange(SR) / 5), np.zeros(SR)], axis=1) * 0.5
    write_wav(tmp_path / 'mp3' / 'sjjm_H_007.wav', stereo, sr=SR)
    (tmp_path / 'mp3' / 'sjjm_H_007_marks.txt').write_text('  1  00:00.500  (0.500 s)\n', encoding='utf-8')
    calls = []

    def song_markers(cfg, data, lang, n):
        calls.append((data, lang, n))
        return [(1, 0.0, 1.0)], 'E'
    monkeypatch.setattr(TM.lyrics, 'song_markers', song_markers)
    monkeypatch.setattr(TM.lyrics, 'song_texts', lambda data, lang, n: {1: 'line'})
    ld = TM.load_song(song_cfg(tmp_path), 'E', 7)
    assert ld.n == 7
    assert ld.lang == 'E'
    assert ld.sr == SR
    assert ld.audio.dtype == np.float32
    assert len(ld.audio) == SR
    assert ld.audio[5] == pytest.approx(np.sin(1) * 0.25, abs=1e-4)                # mono: the mean of the channels
    assert ld.rgb.shape[1:] == (128, 3)
    assert ld.hop_s == pytest.approx(0.01)
    assert ld.markers == [(1, 0.0, 1.0)]
    assert ld.marker_lang == 'E'
    assert ld.texts == {1: 'line'}
    assert calls == [(tmp_path, 'E', 7)]
    assert ld.path == tmp_path / 'mp3' / 'sjjm_H_007_marks.txt'
    assert ld.taps.times == [0.5]
    assert ld.taps.duration == 1.0
    assert not ld.taps.dirty


def test_load_song_without_the_recording(tmp_path):
    cfg = song_cfg(tmp_path)
    with pytest.raises(FileNotFoundError, match='sjjm_H_003.wav is missing'):
        TM.load_song(cfg, 'H', 3)


def test_the_button_dialog_returns_the_pressed_label(root):
    dlg = TM.ButtonDialog(root, 'T', 'message', ('A', 'B'))
    assert list(dlg.buttons) == ['A', 'B']
    assert dlg.choice is None
    dlg.buttons['B'].invoke()
    assert dlg.choice == 'B'
    assert not dlg.winfo_exists()


def test_ask_buttons_waits_for_the_dialog(root):
    def press(label):
        dlg = next(c for c in root.winfo_children() if isinstance(c, TM.ButtonDialog))
        if label:
            dlg.buttons[label].invoke()
        else:
            dlg.destroy()                                               # closed by the window manager / Escape
    root.after(50, lambda: press('Yes'))
    assert TM.ask_buttons(root, 'T', 'Sure?', ('Yes', 'No')) == 'Yes'
    root.after(50, lambda: press(None))
    assert TM.ask_buttons(root, 'T', 'Sure?', ('Yes', 'No')) is None


class Answers(list):
    """Scripted answers of ask_buttons; `asked` collects (message, labels)."""


@pytest.fixture
def ans(monkeypatch):
    queue = Answers()
    queue.asked = []

    def ask(parent, title, message, labels):
        queue.asked.append((message, labels))
        return queue.pop(0)
    monkeypatch.setattr(TM, 'ask_buttons', ask)
    return queue


def test_choose_start_without_taps_opens_at_the_start(ans):
    assert TM.choose_start(None, 5, Taps()) == ('open', 0.0, False)
    assert not ans.asked


def test_choose_start_with_taps_offers_continue_and_edit(ans):
    t = Taps([10.0, 61.5], 100.0)
    ans.append('Continue')
    assert TM.choose_start(None, 5, t) == ('open', 59.5, False)
    assert ans.asked == [('Song 5: 2 taps\nLast tap: 01:01.500', ('Continue', 'Edit', 'Start over', 'Cancel'))]
    ans.append('Edit')
    assert TM.choose_start(None, 5, t) == ('open', 0.0, False)
    ans.append('Cancel')
    assert TM.choose_start(None, 5, t) is None
    ans.append(None)                                                    # the dialog was closed
    assert TM.choose_start(None, 5, t) is None


def test_choose_start_over_asks_for_a_confirmation(ans):
    t = Taps([10.0, 95.0], 100.0)
    ans.extend(['Start over', 'Delete'])
    assert TM.choose_start(None, 5, t) == ('open', 0.0, True)
    assert ans.asked[1] == ('All 2 taps will be deleted (the file changes only when you press Save). Are you sure?',
                            ('Delete', 'Cancel'))
    ans.extend(['Start over', 'Cancel'])
    assert TM.choose_start(None, 5, t) is None


# --- the tap window ---------------------------------------------------------------------------------------------

def make_loaded(tmp_path, times=(), markers=(), texts=None, seconds=10.0):
    return SimpleNamespace(n=7, lang='H', audio=np.zeros(int(SR * seconds), dtype=np.float32), sr=SR,
                           rgb=np.zeros((10, 128, 3), dtype=np.uint8), hop_s=0.01, offset_s=0.064,
                           markers=list(markers), marker_lang='H', texts=texts or {},
                           path=tmp_path / 'sjjm_H_007_marks.txt', taps=Taps(times, seconds))


@pytest.fixture
def window(root, tmp_path, fake_sd):
    """make(times=..., pos=..., clear=..., markers=..., texts=..., seconds=...) -> an open TapWindow (its canvas is
    1x1 under the hidden root, so no spectrogram is drawn); `make.closed` collects the on_close calls,
    `make.settings` the remembered geometry."""
    made = []

    def make(times=(), pos=0.0, clear=False, **kw):
        w = TM.TapWindow(root, make.settings, make_loaded(tmp_path, times, **kw), 'Title', pos, clear,
                         make.closed.append)
        made.append(w)
        return w
    make.closed = []
    make.settings = FakeSettings()
    yield make
    for w in made:
        w.close(False)


def heard(w, t):
    w.player.heard_s = lambda delay=0.0, calib=0.0, extrapolate=False: t - delay - calib


class FakeGuard:
    def __init__(self, ok, entry=None):
        self.ok, self.key, self.calibrated, self.entry = ok, 'MME: Headset', [], entry

    def check(self):
        return self.ok

    def calibrate(self, parent):
        self.calibrated.append(parent)


def test_play_needs_a_calibrated_output(window, ans):
    w = window()
    w.guard = FakeGuard(False)
    ans.append('Cancel')
    w.start_play()
    assert not w.playing()
    assert 'MME: Headset' in ans.asked[0][0]
    assert ans.asked[0][1] == ('Calibrate', 'Cancel')
    assert w.guard.calibrated == []
    ans.append('Calibrate')
    w.toggle_play()
    assert not w.playing()
    assert w.guard.calibrated == [w]
    w.guard.ok = True
    w.start_play()
    assert w.playing()
    assert len(ans.asked) == 2


S22_LIKE = {'offset_ms': -57.0, 'fit': {'a': -27.0, 'b': -0.5},
            'pieces': {'a': {'valid': True, 'beat': 0.0, 'median_ms': -27.0},
                       'b': {'valid': True, 'beat': 100.0, 'median_ms': -77.0}}}


def test_taps_are_corrected_with_the_calibration_of_the_output(window):
    w = window()
    w.score = 40.0
    w.guard = FakeGuard(True, S22_LIKE)
    w.start_play()
    assert w.calib_s == pytest.approx(-0.047)               # the line at the song's score: -27 - 0.5 * 40 ms
    assert w.title() == 'Tap song 7: Title  (taps corrected by +47 ms, MME: Headset)'
    heard(w, 1.5)
    w.tap()
    assert w.taps.times == [pytest.approx(1.547)]           # the user taps early: the tap moves later
    w.stop_play()
    w.score = None                                          # no score: the single offset of the output
    w.start_play()
    assert w.calib_s == pytest.approx(-0.057)


def test_load_song_takes_the_score_of_the_table(tmp_path, monkeypatch):
    (tmp_path / 'mp3').mkdir()
    write_wav(tmp_path / 'mp3' / 'sjjm_H_007.wav', np.zeros((SR, 1)), sr=SR)
    monkeypatch.setattr(TM.lyrics, 'song_markers', lambda cfg, data, lang, n: ([], 'H'))
    monkeypatch.setattr(TM.lyrics, 'song_texts', lambda data, lang, n: {})
    monkeypatch.setattr(TM.beat_tightness, 'load_song_scores', lambda: {7: 33.3})
    assert TM.load_song(song_cfg(tmp_path), 'H', 7).score == 33.3
    monkeypatch.setattr(TM.beat_tightness, 'load_song_scores', lambda: {})
    assert TM.load_song(song_cfg(tmp_path), 'H', 7).score is None


def test_the_window_opens_at_the_position(window):
    w = window(times=[1.0, 2.0], pos=3.0)
    assert w.title() == 'Tap song 7: Title'
    assert w.pos == 3.0
    assert not w.playing()
    assert w.play_btn['text'] == 'Play'
    assert w.player.click_on
    assert list(w.player._clicks) == [SR * 1.0, SR * 2.0]
    assert not w.taps.dirty
    assert w.scope_btn['text'] == 'Scope: this'
    assert w.click_btn['text'] == 'Click: on'
    assert window(pos=99.0).pos == 10.0                                 # clamped to the song
    w = window(times=[1.0], clear=True)
    assert w.taps.times == []
    assert w.taps.dirty


def test_space_is_bound_on_every_widget(window):
    w = window()
    assert w.bind('<space>')
    assert w.play_btn.bind('<space>')
    assert w.speed_scale.bind('<space>')
    assert w.seek.bind('<space>')
    assert w.canvas.bind('<space>')
    assert w.protocol('WM_DELETE_WINDOW')
    assert w.bind('<Escape>')


def test_taps_while_playing_by_space_and_mouse(window, monkeypatch):
    w = window(times=[5.0])
    w.toggle_play()
    assert w.playing()
    assert w.play_btn['text'] == 'Stop'
    heard(w, 1.5)
    monkeypatch.setattr(TM, 'event_delay_s', lambda ev_time: ev_time / 1000)
    assert w.on_space(SimpleNamespace(time=0)) == 'break'
    assert w.taps.times == [1.5, 5.0]
    assert w.taps.dirty
    assert list(w.player._clicks) == [SR * 1.5, SR * 5.0]
    assert w.on_press(SimpleNamespace(time=100, x=3)) == 'break'        # 100 ms in the event queue
    assert w.taps.times == [1.4, 1.5, 5.0]
    w.on_space(SimpleNamespace(time=10))                                # 1.49: a double tap, ignored
    assert w.taps.times == [1.4, 1.5, 5.0]
    w.toggle_play()
    assert not w.playing()
    assert w.play_btn['text'] == 'Play'


def test_space_while_stopped_does_not_tap(window):
    w = window()
    assert w.on_space(SimpleNamespace(time=0)) == 'break'
    assert w.taps.times == []


def test_dragging_and_the_wheel_move_while_stopped(window, monkeypatch):
    w = window(pos=5.0)
    monkeypatch.setattr(w.canvas, 'winfo_width', lambda: 600)           # 100 px per second
    w.on_drag(SimpleNamespace(x=0))                                     # no press yet: nothing
    assert w.pos == 5.0
    w.on_press(SimpleNamespace(time=0, x=300))
    assert w.drag_x == 300
    assert w.taps.times == []
    w.on_drag(SimpleNamespace(x=200))
    assert w.pos == pytest.approx(6.0)
    w.on_drag(SimpleNamespace(x=2000))
    assert w.pos == 0.0                                                 # clamped at the start
    w.on_drag(SimpleNamespace(x=-5000))
    assert w.pos == 10.0                                                # and at the end
    w.on_wheel(SimpleNamespace(delta=120))
    assert w.pos == pytest.approx(9.75)
    w.on_wheel(SimpleNamespace(delta=-120))
    assert w.pos == pytest.approx(10.0)
    w.start_play()                                                      # near the end: plays from the start
    assert w.pos == 0.0
    assert w.playing()
    w.on_wheel(SimpleNamespace(delta=120))
    w.on_drag(SimpleNamespace(x=0))
    assert w.pos == 0.0


def test_the_frame_tick_follows_the_player_and_its_end(window):
    w = window(pos=2.0)
    w.tick()                                                            # stopped: the position stays
    assert w.pos == 2.0
    assert w.tick_job
    w.start_play()
    w.start_play()                                                      # already playing: nothing
    heard(w, 2.5)
    w.tick()
    assert w.pos == 2.5
    assert w.seek.get() == pytest.approx(2.5)
    w.player.stream.active = False                                      # stopped by itself before the end
    w.tick()
    assert not w.playing()
    assert w.pos == 2.5
    assert w.play_btn['text'] == 'Play'
    w.start_play()
    w.player.stream.active, w.player.reached_end = False, True          # the end of the song
    w.tick()
    assert not w.playing()
    assert w.pos == 0.0


def test_the_drawing_of_taps_and_the_info_text(window):
    w = window(times=[1.0, 1.2, 2.0, 30.0], pos=1.05, seconds=40.0)
    w.draw()
    info = [w.canvas.itemcget(i, 'text') for i in w.info_items]
    assert info == ['4 taps  00:01.050  ▶ #1', '  2  00:01.200  (1.200 s)', '  3  00:02.000  (2.000 s)',
                    '  4  00:30.000  (30.000 s)']
    shown = [i for i in w.tap_items if w.canvas.itemcget(i, 'state') == 'normal']
    assert len(shown) == 3                                              # 30 s is outside the view
    assert w.canvas.itemcget(shown[0], 'fill') == TM.SEL_COLOUR
    assert w.canvas.itemcget(shown[1], 'fill') == TM.TAP_COLOUR
    w.pos = 25.0
    w.draw()
    assert [w.canvas.itemcget(i, 'state') for i in w.tap_items] == ['normal', 'hidden', 'hidden']
    assert w.canvas.itemcget(w.info_items[0], 'text') == '4 taps  00:25.000'
    w.start_play()
    heard(w, 30.0)
    w.pos = 30.0
    w.draw()                                                            # no selected tap while playing
    assert w.canvas.itemcget(w.tap_items[0], 'fill') == TM.TAP_COLOUR


def test_the_lyric_lines_follow_the_position(window):
    markers = [(1, 1.0, 2.0), (2, 3.0, 2.0), (3, 5.0, 2.0)]
    w = window(markers=markers, texts={1: 'one', 3: 'three'})

    def texts():
        return [lb['text'] for lb in w.lyric_labels]
    w.draw()
    assert texts() == ['', '', 'one']                                   # before the first line
    w.pos = 3.5
    w.draw()
    assert texts() == ['one', '', 'three']                              # pid 2 has no text
    w.lyric_labels[0].configure(text='x')
    w.draw()
    assert texts()[0] == 'x'                                            # same line: the labels are not touched
    w.pos = 9.0
    w.draw()
    assert texts() == ['', 'three', '']
    w = window(texts={1: 'one'})
    w.draw()
    assert texts() == ['', TM.NO_SYNC, '']
    w = window(markers=markers)
    w.draw()
    assert texts() == ['', TM.NO_TEXT, '']


def test_click_toggle_and_speed(window):
    w = window()
    w.toggle_click()
    assert not w.player.click_on
    assert w.click_btn['text'] == 'Click: off'
    w.toggle_click()
    assert w.player.click_on
    assert w.click_btn['text'] == 'Click: on'
    w.on_speed('0.55')
    assert w.player.speed == 0.55
    assert float(w.speed_scale.get()) == TM.SPEED_MAX


def test_continue_plays_from_before_the_last_tap(window):
    w = window(times=[1.0, 6.0])
    w.continue_()
    assert w.playing()
    assert w.pos == 4.0
    w.pos = 1.0
    w.continue_()                                                       # while playing: nothing
    assert w.pos == 1.0


def test_start_over_asks_when_there_are_taps(window, ans):
    w = window(times=[1.0, 6.0], pos=5.0)
    ans.append('Cancel')
    w.start_over()
    assert w.taps.times == [1.0, 6.0]
    assert not w.playing()
    assert ans.asked == [('All 2 taps will be deleted. Are you sure?', ('Delete', 'Cancel'))]
    ans.append('Delete')
    w.start_over()
    assert w.taps.times == []
    assert w.taps.dirty
    assert w.playing()
    assert w.pos == 0.0
    w.start_over()                                                      # no taps: no question
    assert len(ans.asked) == 2
    assert w.playing()


def test_jump_scope_shift_and_hints(window):
    w = window(times=[1.0, 2.0, 3.0], pos=0.0)
    w.jump(1)
    assert w.pos == 1.0
    w.jump(1)
    w.jump(-1)
    assert w.pos == 1.0
    w.shift(50)
    assert w.taps.times == [1.05, 2.0, 3.0]
    assert w.pos == 1.05
    assert list(w.player._clicks)[0] == SR * 1.05
    w.cycle_scope()
    assert w.scope_btn['text'] == 'Scope: this+next'
    w.shift(-10)
    assert w.taps.times == pytest.approx([1.04, 1.99, 2.99])
    assert w.pos == pytest.approx(1.04)
    w.cycle_scope()
    w.cycle_scope()
    assert w.scope_btn['text'] == 'Scope: this'
    w.pos = 9.0
    w.shift(10)
    assert w.hint_label['text'].startswith('Drag the view')
    assert w.hint_job
    w.clear_hint()
    assert w.hint_label['text'] == ''
    assert w.hint_job is None
    w.start_play()
    w.shift(10)
    assert w.hint_label['text'] == TM.EDIT_HINT
    w.hint('again')                                                     # a new hint replaces the running one
    assert w.hint_label['text'] == 'again'
    w.pos = 0.0
    w.jump(1)                                                           # while playing: nothing
    assert w.pos == 0.0


def test_delete_through_the_scopes(window, ans):
    w = window(times=[1.0, 2.0, 3.0, 4.0], pos=2.0)
    w.delete()                                                          # 'this': no question
    assert w.taps.times == [1.0, 3.0, 4.0]
    assert w.pos == 2.0
    assert not ans.asked
    w.pos = 9.0
    w.delete()
    assert w.hint_label['text'].startswith('Drag the view')
    w.cycle_scope()
    w.pos = 3.0
    ans.append('Cancel')
    w.delete()
    assert w.taps.times == [1.0, 3.0, 4.0]
    assert ans.asked[-1][0] == '2 taps will be deleted. Are you sure?'
    ans.append('Delete')
    w.delete()
    assert w.taps.times == [1.0]
    assert w.pos == 1.0
    assert list(w.player._clicks) == [SR * 1.0]
    w.cycle_scope()
    ans.append('Delete')
    w.delete()
    assert w.taps.times == []
    assert w.pos == 0.0
    w.delete()                                                          # nothing left: no question
    assert len(ans.asked) == 3
    w.start_play()
    w.delete()
    assert w.hint_label['text'] == TM.EDIT_HINT


def test_the_seek_bar_stops_and_restarts_playback(window):
    w = window(pos=1.0)
    w.on_seek('5.0')                                                    # set by the frame tick, not by the user
    assert w.pos == 1.0
    w.start_play()
    w.on_seek_press(None)
    assert w.seeking
    assert not w.playing()
    w.on_seek('4.0')
    assert w.pos == 4.0
    w.seek.set(6.0)
    w.on_seek_release(None)
    assert not w.seeking
    assert w.pos == 6.0
    assert w.playing()
    w.stop_play()
    w.on_seek_press(None)
    w.on_seek_release(None)
    assert not w.playing()


def test_save_writes_the_tap_file_and_closes(window, tmp_path):
    w = window(times=[1.0])
    w.start_play()
    heard(w, 2.0)
    w.tap()
    w.save()
    assert parse_marks(tmp_path / 'sjjm_H_007_marks.txt') == [1.0, 2.0]
    assert window.closed == [True]
    assert not w.winfo_exists()
    assert 'state_tap' in window.settings
    w.close(True)                                                       # already closed: nothing
    assert window.closed == [True]


def test_save_without_taps_deletes_the_tap_file(window, tmp_path):
    (tmp_path / 'sjjm_H_007_marks.txt').write_text('  1  00:01.000  (1.000 s)\n', encoding='utf-8')
    window(times=[1.0], clear=True).save()
    assert not (tmp_path / 'sjjm_H_007_marks.txt').exists()
    assert window.closed == [True]


def test_back_closes_without_saving(window, ans, tmp_path):
    w = window(times=[1.0])
    assert w.back()
    assert window.closed == [False]
    assert not ans.asked
    w = window(times=[1.0], clear=True)
    w.start_play()
    ans.append('Cancel')
    assert not w.back()
    assert w.winfo_exists()
    assert not w.playing()
    assert ans.asked == [('Discard the changes of song 7?', ('Discard', 'Cancel'))]
    ans.append('Discard')
    assert w.back()
    assert window.closed == [False, False]
    assert not (tmp_path / 'sjjm_H_007_marks.txt').exists()


def test_trace_report_tells_timer_jitter_from_position_jumps():
    steady = [(i * 0.033, i * 0.033, 3.0, 1.0) for i in range(40)]
    out = TM.trace_report(steady)
    assert '40 frames' in out
    assert 'median  33.0' in out
    assert 'backwards steps: 0, frozen: 0' in out
    # a frame that comes late (timer) and a position that stands still then catches up (audio clock)
    rows = list(steady)
    rows[20] = (rows[20][0], rows[19][1], 30.0, 1.0)
    out = TM.trace_report(rows)
    assert 'frozen: 1' in out
    assert 'max  30.0' in out
    assert TM.trace_report(steady[:2]).startswith('trace: fewer')


def test_smooth_pos_follows_the_wall_clock_and_snaps_on_jumps():
    assert TM.smooth_pos(None, 1.0, 5.0, 1.0) == 5.0                          # first frame: the audio position
    # a stalled audio clock (measured does not move) does not freeze the picture: it carries on at speed 1
    shown = (5.0, 1.0)
    nxt = TM.smooth_pos(shown, 1.016, 5.0, 1.0)
    assert 5.014 < nxt < 5.016
    # the speed scales the carry-on
    assert TM.smooth_pos((5.0, 1.0), 1.1, 5.05, 0.5, gain=0.0) == pytest.approx(5.05)
    # a jump beyond the snap distance (seek, stall): the audio position at once
    assert TM.smooth_pos((5.0, 1.0), 1.016, 9.0, 1.0) == 9.0
    # pulled gently towards the audio position when the two disagree a little
    assert TM.smooth_pos((5.0, 1.0), 1.0, 5.1, 1.0, gain=0.1) == pytest.approx(5.01)


def test_timer_resolution_is_balanced_and_never_raises(monkeypatch):
    calls = []
    fake = SimpleNamespace(winmm=SimpleNamespace(timeBeginPeriod=lambda ms: calls.append(('begin', ms)),
                                                 timeEndPeriod=lambda ms: calls.append(('end', ms))))
    monkeypatch.setattr(TM.sys, 'platform', 'win32')
    monkeypatch.setattr(TM.ctypes, 'windll', fake, raising=False)
    TM.timer_resolution(True)
    TM.timer_resolution(False)
    assert calls == [('begin', 1), ('end', 1)]
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(), raising=False)    # no winmm: ignored
    TM.timer_resolution(True)


def test_trace_report_lists_late_frames_with_what_changed_around_them():
    rows = [(i * 0.0167, i * 0.0167, 1.0, 1.0, i // 50, 0) for i in range(120)]
    rows[60:] = [(r[0] + 0.05, *r[1:]) for r in rows[60:]]              # frame 60 comes 50 ms late; tile 1 -> 1 at 50
    rows[59] = (*rows[59][:4], 1, 0)
    out = TM.trace_report(rows)
    assert 'late frames:' in out
    assert 'over 50 ms: 1' in out
    assert 'at ' in out
    assert 'tile' in out or 'nothing changed' in out
    assert 'late frames' not in TM.trace_report([(i * 0.0167, i * 0.0167, 1.0, 1.0, 0, 0) for i in range(30)])


def _trace_rows():
    ts = [0.5, 0.53, 0.556, 0.616, 0.667, 0.693, 0.723, 0.753, 0.783, 0.803]
    tile = [0, 0, 1, 1, 1, 1, 2, 2, 2, 2]
    line = [0, 0, 0, 0, 1, 1, 1, 1, 1, 1]
    pos = [0.0, 0.03, 0.05, 0.1, 0.16, 0.19, 0.19, 0.24, 0.23, 0.3]
    return [(t, pos[i], 1.0 + i, 1.0 + 0.5 * (i % 2), tile[i], line[i]) for i, t in enumerate(ts)]


def test_trace_report_exact_text():
    out = TM.trace_report(_trace_rows(), [(0.6, 1, 4.0)])
    assert out == '\n'.join([
        'trace: 10 frames over 0.3 s',
        '  frame interval ms   median  30.0  p95  56.4  max  60.0  (over 25 ms: 8, over 50 ms: 2)',
        '  draw ms             median   5.5  p95   9.5  max  10.0',
        '  position step error median  15.0  p95  40.0  max  40.0 ms  (backwards steps: 1, frozen: 1)',
        '  late frames:',
        '    at   0.03 s   30.0 ms  tile+lyric',
        '    at   0.06 s   26.0 ms  tile',
        '    at   0.12 s   60.0 ms  tile',
        '    at   0.17 s   51.0 ms  lyric',
        '    at   0.19 s   26.0 ms  lyric',
        '    at   0.22 s   30.0 ms  tile',
        '    at   0.25 s   30.0 ms  tile',
        '    at   0.28 s   30.0 ms  nothing changed',
        '  garbage collector pauses over 3 ms:',
        '    at   0.10 s  generation 1    4.0 ms'])


def test_trace_report_thresholds_are_strict_and_three_frames_suffice():
    for x, over25, over50 in ((0.025, 0, 0), (0.026, 1, 0), (0.05, 1, 0), (0.051, 1, 1)):
        out = TM.trace_report([(0.0, 0.0, 1.0, 1.0), (x, x, 1.0, 1.0), (x + 0.001, x + 0.001, 1.0, 1.0)])
        assert out.startswith('trace: 3 frames over ')
        assert f'(over 25 ms: {over25}, over 50 ms: {over50})' in out


def test_trace_report_percentiles_duration_and_exact_25ms_frame():
    # distinct intervals (10, 20, 40, 80 ms) and position steps (1, 4, 15, 80 ms against speed 0): the interpolated
    # 50th / 95th percentiles differ from the 51st / 96th
    rows = [(0, 0, 1, 0), (0.01, 0.001, 1, 0), (0.03, 0.006, 1, 0), (0.07, 0.026, 1, 0), (0.15, 0.126, 1, 0)]
    out = TM.trace_report(rows).splitlines()
    assert 'median  30.0  p95  74.0  max  80.0' in out[1]
    assert 'median  12.5  p95  88.0  max 100.0' in out[3]
    # the duration is last minus first timestamp, not the second one
    assert TM.trace_report([(0, 0, 1, 1), (0.5, 0.5, 1, 1), (1.0, 1.0, 1, 1)]).startswith('trace: 3 frames over 1.0 s')
    # a frame interval of exactly 25 ms is not late
    out = TM.trace_report([(0, 0, 1, 1, 0, 0), (0.025, 0.025, 1, 1, 1, 1), (0.026, 0.026, 1, 1, 1, 1)])
    assert 'late frames' not in out


def test_trace_report_lists_garbage_collector_pauses():
    rows = [(i * 0.0167, i * 0.0167, 1.0, 1.0) for i in range(30)]
    out = TM.trace_report(rows, [(0.2, 2, 88.0)])
    assert 'garbage collector pauses' in out
    assert 'generation 2' in out
    assert ' 88.0 ms' in out
    assert 'garbage' not in TM.trace_report(rows)


def test_vsync_wait_uses_dwmflush_and_falls_back_quietly(monkeypatch):
    monkeypatch.setattr(TM.sys, 'platform', 'win32')
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(dwmapi=SimpleNamespace(DwmFlush=lambda: 0)), raising=False)
    assert TM.vsync_wait() is True
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(dwmapi=SimpleNamespace(DwmFlush=lambda: 1)), raising=False)
    assert TM.vsync_wait() is False                           # the composition is off or failed
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(), raising=False)
    assert TM.vsync_wait() is False
    monkeypatch.setattr(TM.sys, 'platform', 'linux')
    assert TM.vsync_wait() is False


def test_raise_priority_sets_high_and_restores_the_previous_class(monkeypatch):
    calls = []
    kernel = SimpleNamespace(GetCurrentProcess=lambda: 'me', GetPriorityClass=lambda p: 0x20,
                             SetPriorityClass=lambda p, c: calls.append(c) or 1)
    monkeypatch.setattr(TM.sys, 'platform', 'win32')
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(kernel32=kernel), raising=False)
    before = TM.raise_priority()
    assert before == 0x20
    assert calls == [TM.HIGH_PRIORITY_CLASS]
    assert TM.raise_priority(before) == 0x20
    assert calls[-1] == 0x20          # set back to what it was
    kernel.SetPriorityClass = lambda p, c: 0                                 # refused: nothing to restore later
    assert TM.raise_priority() is None
    monkeypatch.setattr(TM.ctypes, 'windll', SimpleNamespace(), raising=False)
    assert TM.raise_priority() is None
    monkeypatch.setattr(TM.sys, 'platform', 'linux')
    assert TM.raise_priority() is None


# --- mutation step 170 ------------------------------------------------------------------------------------------

def noisy_player(n=64, sr=8000, seed=3):
    return TM.TapPlayer(np.random.default_rng(seed).uniform(-0.5, 0.5, n).astype(np.float32), sr)


def raw_block(p, frames):
    out = np.zeros((frames, 1), dtype=np.float32)
    try:
        p._callback(out, frames, dac(1.0), None)
    except TM.sd.CallbackStop:
        pass
    return out[:, 0]


def test_callback_interpolation_is_clamped_at_both_ends_of_the_recording():
    p = noisy_player()
    d = p.data
    p._pos = 0.0                                                    # the very first sample is not shifted
    assert raw_block(p, 3).tolist() == pytest.approx(d[:3].tolist())
    p._pos = -3.0                                                   # before the start: the first pair, extrapolated
    assert raw_block(p, 1)[0] == pytest.approx(float(np.clip(d[0] * 4 - d[1] * 3, -1, 1)))
    p = noisy_player()
    p.speed = 0.5
    p._pos = 60.5                                                   # idx 60.5, 61, 61.5, 62, 62.5: the last pair
    out = raw_block(p, 5)
    assert out[3] == pytest.approx(d[62])
    assert out[4] == pytest.approx(d[62] * 0.5 + d[63] * 0.5)
    assert out[2] == pytest.approx(d[61] * 0.5 + d[62] * 0.5)
    p = noisy_player()
    p._pos = 62.5
    p.speed = 0.5
    out = raw_block(p, 2)                                           # idx 62.5 and 63 (silent: the last sample)
    assert out[0] == pytest.approx(d[62] * 0.5 + d[63] * 0.5)
    assert out[1] == 0


def test_callback_clips_the_output_to_plus_minus_one():
    for value, expected in ((3.0, 1.0), (-3.0, -1.0)):
        p = TM.TapPlayer(np.full(64, value, dtype=np.float32), 8000)
        assert raw_block(p, 4).tolist() == [expected] * 4


def test_callback_stops_exactly_when_the_end_is_reached():
    p = noisy_player()                                              # n = 64: the end is position 63
    p._pos = 59.0
    raw_block(p, 4)                                                 # new position 63.0 == n - 1 -> stop
    assert p.reached_end
    assert p._pos == 63.0
    p = noisy_player()
    p._pos = 58.5
    raw_block(p, 4)                                                 # new position 62.5 < n - 1 -> goes on
    assert not p.reached_end
    assert p._pos == 62.5


def click_player():
    p = TM.TapPlayer(np.zeros(100000, dtype=np.float32), 8000)
    p.click_on = True
    return p


def test_mix_click_a_tap_at_the_block_end_belongs_to_the_next_block():
    p = click_player()
    p.set_clicks([256 / 8000])
    out = np.zeros(256)
    p._mix_click(out, 0.0, 1.0, 256)
    assert p._click_at == -1
    assert (out == 0).all()
    p._mix_click(out, 256.0, 1.0, 256)
    assert p._click_at == 256
    assert out[1] == pytest.approx(p._click[1])
    assert out[0] == pytest.approx(p._click[0])


def test_mix_click_continues_a_click_from_its_first_sample():
    p = click_player()
    wave = p._click
    p._click_at = 0                                                 # a click that has just started
    out = np.ones(16)
    p._mix_click(out, 0.0, 1.0, 16)
    assert out.tolist() == pytest.approx(1 + wave[:16])
    assert p._click_at == 16
    p._click_at = len(wave) - 16                                    # ends exactly at the block end
    p._mix_click(np.ones(16), 0.0, 1.0, 16)
    assert p._click_at == -1
    p._click_at = len(wave) - 17                                    # one sample left after the block
    p._mix_click(np.ones(16), 0.0, 1.0, 16)
    assert p._click_at == len(wave) - 1


def test_mix_click_a_new_tap_at_the_block_start_replaces_the_sounding_click():
    p = click_player()
    wave = p._click
    p.set_clicks([0.0])
    p._click_at = 10
    out = np.ones(32)
    p._mix_click(out, 0.0, 1.0, 32)
    assert out.tolist() == pytest.approx(1 + wave[:32])
    assert p._click_at == 32
    p.set_clicks([8 / 8000])                                        # tap at output frame 8: the old click runs to 8
    p._click_at = 10
    out = np.ones(32)
    p._mix_click(out, 0.0, 1.0, 32)
    assert out[:8].tolist() == pytest.approx(1 + wave[10:18])
    assert out[8:].tolist() == pytest.approx(1 + wave[:24])
    assert p._click_at == 24


def test_mix_click_state_after_a_tap_inside_the_block():
    p = click_player()
    n = len(p._click)
    p.set_clicks([100 / 8000])
    p._mix_click(np.zeros(256), 0.0, 1.0, 256)                      # frames - trig = 156 < len(wave)
    assert p._click_at == 156
    assert n > 156 + 100
    p = click_player()
    p.set_clicks([10 / 8000])
    p._mix_click(np.zeros(n + 10), 0.0, 1.0, n + 10)                # the click fits exactly: it is over
    assert p._click_at == -1
    p = click_player()
    p.set_clicks([10 / 8000])
    p._mix_click(np.zeros(n + 9), 0.0, 1.0, n + 9)                  # one sample is left
    assert p._click_at == n - 1


def test_load_song_passes_its_arguments_on(tmp_path, monkeypatch):
    (tmp_path / 'mp3').mkdir()
    write_wav(tmp_path / 'mp3' / 'sjjm_H_007.wav', np.sin(np.arange(SR) / 5) * 0.5, sr=SR)
    cfg, seen, reads = song_cfg(tmp_path), {}, []
    real_read = TM.sf.read

    def read(*a, **kw):
        reads.append(kw)
        return real_read(*a, **kw)

    def markers(c, data, lang, n):
        seen['markers'] = (c, data, lang, n)
        return [], 'E'

    def texts(data, lang, n):
        seen['texts'] = (data, lang, n)
        return {}
    monkeypatch.setattr(TM.sf, 'read', read)
    monkeypatch.setattr(TM.lyrics, 'song_markers', markers)
    monkeypatch.setattr(TM.lyrics, 'song_texts', texts)
    ld = TM.load_song(cfg, 'E', 7)
    assert seen['markers'] == (cfg, tmp_path, 'E', 7)
    assert seen['texts'] == (tmp_path, 'E', 7)
    assert reads[0]['dtype'] == 'float32'
    assert reads[0]['always_2d'] is True
    assert ld.offset_s == TM.spectro.spectrogram(ld.audio, SR)[2]
    assert ld.offset_s is not None


def test_dialogs_get_their_parent_and_titles(monkeypatch):
    calls = []

    def ask(parent, title, message, labels):
        calls.append((parent, title, message, labels))
        return ['Start over', 'Delete'][len(calls) - 1]
    monkeypatch.setattr(TM, 'ask_buttons', ask)
    t = Taps([10.0, 20.0, 61.5], 100.0)
    assert TM.choose_start('P', 5, t) == ('open', 0.0, True)
    assert calls[0][:3] == ('P', 'Song 5', 'Song 5: 3 taps\nLast tap: 01:01.500')
    assert calls[1][:2] == ('P', 'Song 5: start over')
    assert calls[1][2].startswith('All 3 taps')
