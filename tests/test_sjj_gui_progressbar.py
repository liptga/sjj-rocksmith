"""The ProgressBar widget (a real Tk canvas: runs under Xvfb, never on the Windows desktop)."""
import tkinter as tk

import pytest

from sjjgui import progressbar as pb


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    r.geometry('600x60')
    yield r
    r.destroy()


def texts(bar):
    return [bar.itemcget(i, 'text') for i in bar.find_all() if bar.type(i) == 'text']


def test_the_bar_shows_text_percent_and_time(root):
    now = [1000.0]
    bar = pb.ProgressBar(root, clock_fn=lambda: now[0])
    bar.pack(fill='x')
    root.update()
    assert texts(bar)[0] == '0 %'
    bar.start()
    now[0] += 60
    bar.show(0.25, 'Step 1/2: Recordings - recording 3 (3/12)')
    root.update()
    assert '25 %   1:00 elapsed   about 3 min left' in texts(bar)
    assert 'Step 1/2: Recordings - recording 3 (3/12)' in texts(bar)
    rects = [bar.coords(i) for i in bar.find_all() if bar.type(i) == 'rectangle']
    assert rects[0][2] == pytest.approx(bar.winfo_width() * 0.25)


def test_finish_stops_the_clock_and_none_keeps_the_fraction(root):
    now = [0.0]
    bar = pb.ProgressBar(root, clock_fn=lambda: now[0])
    bar.pack(fill='x')
    bar.start()
    bar.show(1.0, 'Done')
    now[0] += 125
    bar.finish()
    now[0] += 500
    bar.show(None, 'Stopped')
    root.update()
    assert bar.fraction == 1.0
    assert '100 %   2:05 elapsed' in texts(bar)
    assert 'Stopped' in texts(bar)
    bar.tick()                                                       # no running job: nothing is scheduled again


def test_a_new_job_starts_again_from_zero(root):
    bar = pb.ProgressBar(root, clock_fn=lambda: 5.0)
    bar.show(0.7, 'x')
    bar.start()
    assert bar.fraction == 0.0 and bar.text == 'Starting...'
