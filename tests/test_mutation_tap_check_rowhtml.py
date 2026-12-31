"""Mutation step 38: exact output of tap_check._row_html."""
import tap_check as TC


def _row(**kw):
    row = {'mepsParagraphId': 7, 'score_text': 'la la', 'raw_marker_s': 61.5, 'computed_start_s': 62.25,
           'diff_start_s': 0.0125, 'next_marker_s': 65.0, 'computed_end_s': 66.5, 'diff_end_s': -0.034,
           'bpm': 96.04, 'fit_max_resid_s': 0.0123, 'segment_mp3': 'seg.mp3', 'viz_png': 'v.png',
           'gate2_error': True}
    row.update(kw)
    return row


def test_row_html_full():
    assert TC._row_html(_row()) == (
        '<tr><td>7</td><td>la la</td><td>01:01.500</td><td>01:02.250</td><td>+12 ms</td>'
        '<td class="err">01:05.000</td><td class="err">01:06.500</td>'
        '<td class="err">-34 ms</td><td>96.0</td><td>12 ms</td>'
        '<td><audio controls preload="none" src="seg.mp3"></audio></td>'
        '<td><img src="v.png" loading="lazy" onclick="showImg(this.src)"></td></tr>')


def test_row_html_empty_optionals():
    row = _row(gate2_error=False, segment_mp3='', viz_png=None, bpm=0, fit_max_resid_s=None, diff_end_s=None)
    assert TC._row_html(row) == (
        '<tr><td>7</td><td>la la</td><td>01:01.500</td><td>01:02.250</td><td>+12 ms</td>'
        '<td>01:05.000</td><td>01:06.500</td><td>-</td><td>-</td><td>-</td><td></td><td></td></tr>')
    # missing keys behave like falsy values; a zero residual is still shown
    row = _row(fit_max_resid_s=0.0, diff_end_s=0.0)
    del row['gate2_error'], row['segment_mp3'], row['viz_png'], row['bpm']
    out = TC._row_html(row)
    assert '<td>0 ms</td>' in out
    assert '<td>+0 ms</td>' in out
    assert '<td>-</td>' in out
    assert 'class=' not in out


def test_row_html_large_values_pin_factor_1000():
    # large enough that a factor of 1001 changes the rounded millisecond value
    out = TC._row_html(_row(fit_max_resid_s=0.9, diff_end_s=0.9))
    assert '<td>900 ms</td>' in out
    assert '<td class="err">+900 ms</td>' in out
