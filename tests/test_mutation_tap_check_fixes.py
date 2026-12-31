"""Mutation step 39: exact output of tap_check._fixes_html."""
import tap_check as TC

HEAD = ('<h2>Tap fixes</h2>'
        '<p>A robust line (Theil-Sen) is fitted per line (meps paragraph) against the score position of the notes; '
        'a tap more than 3.5 robust sigmas and more than 80 ms off the line gets the value of the line. A '
        'late last note of a line may be a real ritardando: that is only reported. The raw marks file is not changed, '
        'the corrected taps: <code>007_marks_fixed.txt</code>.</p>')


def _fix(kind, **kw):
    f = {'kind': kind, 'verse': 2, 'mepsParagraphId': 55, 'note_index': 3, 'text': 'la', 'raw_s': 61.5,
         'fixed_s': 62.25, 'diff_s': 0.75}
    f.update(kw)
    return f


def test_fixes_html_table():
    rep = {'number': 7, 'tap_fixes': [_fix('replaced'), _fix('removed', note_index=0, text='so'),
                                      _fix('skipped')]}
    assert TC._fixes_html(rep) == (
        HEAD + '<table border=1 cellpadding=4><tr><th>verse</th><th>meps</th><th>note #</th>'
        '<th>text</th><th>raw</th><th>corrected</th><th>change</th><th>kind</th></tr>'
        '<tr><td>2</td><td>55</td><td>4</td><td>la</td><td>01:01.500</td><td>01:02.250</td>'
        '<td>+750 ms</td><td>replaced</td></tr>'
        '<tr><td>2</td><td>55</td><td>tap 1</td><td>so</td><td>01:01.500</td><td>(removed)</td><td>-</td>'
        '<td>removed</td></tr>'
        '</table><p>Skipped (&lt;4 notes, too few for the fit): 1 lines.</p>')


def test_fixes_html_removed_first_then_normal_row_kept():
    # 'continue' must not end the loop: a row after a removed one is still shown
    rep = {'number': 7, 'tap_fixes': [_fix('removed'), _fix('replaced', text='x')]}
    assert '<td>x</td>' in TC._fixes_html(rep)


def test_fixes_html_none():
    assert TC._fixes_html({'number': 7}) == HEAD + '<p><b>No stray tap found.</b></p>'
    rep = {'number': 7, 'tap_fixes': [_fix('skipped'), _fix('skipped')]}
    assert TC._fixes_html(rep) == (HEAD + '<p><b>No stray tap found.</b></p>'
                                   '<p>Skipped (&lt;4 notes, too few for the fit): 2 lines.</p>')
