"""Mutation-killing tests for tools/make_calibration.py (step 85): check_piece, beat_scores, check_beat."""
import json
from pathlib import Path

import numpy as np
import pytest

import make_calibration as MC


def _piece_with(monkeypatch, lag=0.0, errs=(0.0,), med=0.0):
    monkeypatch.setattr(MC, 'decode', lambda p: np.zeros(4, np.float32))
    monkeypatch.setattr(MC, 'lag_s', lambda a, b: lag)
    monkeypatch.setattr(MC, 'click_errors', lambda d, r: np.array(errs))
    monkeypatch.setattr(MC, 'onset_median_s', lambda d, r: med)
    return lambda kind='beeps', percussive=True: MC.check_piece(
        {'kind': kind, 'percussive': percussive}, np.zeros(4), Path('a.mp3'), [1.0])


def test_check_piece_lag_boundary_message_and_rounding(monkeypatch):
    assert _piece_with(monkeypatch, lag=MC.MAX_LAG_S)()['lag_ms'] == 1.0     # exactly the limit still passes
    assert _piece_with(monkeypatch, lag=0.0008449)()['lag_ms'] == 0.84
    check = _piece_with(monkeypatch, lag=0.001449)
    with pytest.raises(SystemExit) as exc:
        check()
    assert str(exc.value) == 'a.mp3: the decoded MP3 is +1.4 ms off the rendered audio'


def test_check_piece_click_boundary_message_and_rounding(monkeypatch):
    assert _piece_with(monkeypatch, errs=(-MC.MAX_CLICK_ERR_S, 0.0))()['click_err_ms'] == 1.0
    assert _piece_with(monkeypatch, errs=(0.0008449, -0.0001))()['click_err_ms'] == 0.84
    check = _piece_with(monkeypatch, errs=(0.001449,))
    with pytest.raises(SystemExit) as exc:
        check()
    assert str(exc.value) == 'a.mp3: a decoded click starts 1.4 ms off its reference'


def test_check_piece_onset_boundary_message_and_rounding(monkeypatch):
    assert _piece_with(monkeypatch, med=0.0008449)(kind='midi')['onset_median_ms'] == 0.84
    assert _piece_with(monkeypatch, med=0.5)(kind='midi', percussive=False)['onset_median_ms'] == 500.0
    at_limit = _piece_with(monkeypatch, med=MC.MAX_ONSET_MEDIAN_S)
    with pytest.raises(SystemExit, match='median onset distance 10.0 ms'):    # exactly the limit fails
        at_limit(kind='midi')
    over = _piece_with(monkeypatch, med=0.010449)
    with pytest.raises(SystemExit) as exc:
        over(kind='midi')
    assert str(exc.value) == 'a.mp3: median onset distance 10.4 ms (>= 10)'


def test_beat_scores_command_line_and_utf8_json(tmp_path):
    py = tmp_path / 'python.exe'
    py.write_text('')
    seen = {}

    def run(cmd, **kw):
        seen['cmd'], seen['kw'] = cmd, kw
        out = cmd[cmd.index('--json') + 1]
        assert out.endswith('beat.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump([{'file': 'x.mp3', 'hpss': {'score': 1.0}, 'score': 1.0}], f)
    got = MC.beat_scores([tmp_path / 'x.mp3'], python=py, run=run)
    assert got == {'x': {'hpss': 1.0, 'score': 1.0}}
    cmd = seen['cmd']
    assert cmd[cmd.index('--method') + 1] == 'both'
    assert cmd[-2] == '--json'
    assert seen['kw'] == {'check': True}


def test_check_beat_limits_are_inclusive():
    MC.check_beat([{'stem': 'a', 'beat': {'score': MC.SOFT_MAX}, 'beat_target': 'soft'},
                   {'stem': 'b', 'beat': {'score': MC.SNAPPY_MIN}, 'beat_target': 'snappy'}])
