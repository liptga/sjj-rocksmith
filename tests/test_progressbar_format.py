"""sjjgui/progressbar.py: the texts of the bar (no window is opened here; the widget has its own test)."""
import pytest

from sjjgui import progressbar as pb


@pytest.mark.parametrize('seconds,text', [(0, '0:00'), (59.9, '0:59'), (60, '1:00'), (754, '12:34'), (3600, '1:00:00'),
                                          (3725, '1:02:05'), (-5, '0:00')])
def test_clock(seconds, text):
    assert pb.clock(seconds) == text


def test_no_estimate_before_enough_is_done():
    assert pb.remaining(0.01, 100) is None
    assert pb.remaining(0.5, 2) is None
    assert pb.remaining(0.5, 100) == pytest.approx(100)
    assert pb.remaining(0.25, 60) == pytest.approx(180)
    assert pb.remaining(1.0, 0) == 0.0


@pytest.mark.parametrize('seconds,text', [(1, '5 s'), (44, '45 s'), (89, '90 s'), (90, '2 min'), (600, '10 min'),
                                          (3599, '60 min'), (3600, '1 h 00 min'), (5000, '1 h 25 min')])
def test_rough(seconds, text):
    assert pb.rough(seconds) == text


def test_times_text():
    assert pb.times_text(0.0, 3) == '0 %   0:03 elapsed'
    assert pb.times_text(0.5, 120) == '50 %   2:00 elapsed   about 2 min left'
    assert pb.times_text(1.0, 120) == '100 %   2:00 elapsed'


class Ruler:
    def measure(self, text):
        return len(text) * 10


def test_fit_cuts_with_an_ellipsis():
    assert pb.fit(Ruler(), 'short', 100) == 'short'
    assert pb.fit(Ruler(), 'a long text here', 100) == 'a long ...'
    assert pb.fit(Ruler(), 'abc', 10) == ''
