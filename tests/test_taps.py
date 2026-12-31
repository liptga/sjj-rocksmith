"""Reading of the tap files and their assignment to the notes of the score (sjjrs/taps.py)."""
import pytest

from sjjrs import taps as T


def line(qs, pid=1, verse=1, marker=10.0):
    return {'mepsParagraphId': pid, 'verse': verse, 'jwpub_text': f'text {pid}', 'marker_start_s': marker,
            'notes': [{'q': q, 'pitches': [60], 'text': f'n{i}'} for i, q in enumerate(qs)]}


QS = [0, 1, 2, 3, 4, 6, 7, 8]
TAPS = [10.0 + 0.5 * q for q in QS]


def write_marks(path, times):
    path.write_text(T.marks_text(times), encoding='utf-8')
    return path


def test_fmt_t_and_none():
    assert T.fmt_t(75.5) == '01:15.500'
    assert T.fmt_t(3.0) == '00:03.000'
    assert T.fmt_t(None) is None


def test_marks_text_round_trips_through_parse_marks(tmp_path):
    p = write_marks(tmp_path / 'm.txt', [0.5, 12.345, 61.0])
    assert T.parse_marks(p) == [0.5, 12.345, 61.0]
    assert T.marks_text([1.0]).startswith('  1  00:01.000  (1.000 s)')


def test_parse_marks_ignores_lines_without_seconds(tmp_path):
    p = tmp_path / 'm.txt'
    p.write_text('header\n  1  00:01.500  (1.500 s)\n\n', encoding='utf-8')
    assert T.parse_marks(p) == [1.5]


def test_parse_marks_missing_file_names_the_tool(tmp_path):
    with pytest.raises(FileNotFoundError, match='Tap File column'):
        T.parse_marks(tmp_path / 'nope.txt')


def test_marks_path_follows_the_file_naming():
    assert T.marks_path('data/mp3', 'H', 7).name == 'sjjm_H_007_marks.txt'


def test_build_lines_groups_by_verse_in_order():
    pn = {'lines': [line(QS, 1, 1), line(QS, 2, 1), line(QS, 3, 2)]}
    by = T.build_lines(pn)
    assert sorted(by) == [1, 2]
    assert [l['mepsParagraphId'] for l in by[1]] == [1, 2]


def test_load_taps_clean_file(tmp_path):
    pn = {'lines': [line(QS)]}
    got = T.load_taps(5, pn, write_marks(tmp_path / 'm.txt', TAPS))
    assert got.raw == TAPS
    assert got.taps == TAPS
    assert got.fixes == []
    assert len(pn['lines'][0]['onsets']) == len(QS)


def test_load_taps_collapses_syllables_on_one_position(tmp_path):
    ln = line(QS)
    ln['notes'].insert(1, {'q': 0, 'pitches': [60], 'text': 'extra'})      # an elided word on the same onset
    got = T.load_taps(5, {'lines': [ln]}, write_marks(tmp_path / 'm.txt', TAPS))
    assert got.taps == TAPS


def test_load_taps_repairs_a_stray_tap(tmp_path):
    taps = list(TAPS)
    taps[3] += 0.35
    got = T.load_taps(5, {'lines': [line(QS)]}, write_marks(tmp_path / 'm.txt', taps))
    assert got.raw == taps
    assert abs(got.taps[3] - TAPS[3]) < 0.01
    assert [f['kind'] for f in got.fixes] == ['corrected']


def test_load_taps_drops_one_extra_tap(tmp_path):
    taps = sorted(TAPS + [TAPS[3] + 0.04])
    got = T.load_taps(5, {'lines': [line(QS)]}, write_marks(tmp_path / 'm.txt', taps))
    assert len(got.raw) == len(QS)
    assert len(got.taps) == len(QS)
    assert any(f['kind'] == 'removed' for f in got.fixes)


def test_load_taps_missing_tap_names_the_paragraph(tmp_path):
    taps = TAPS[:3] + TAPS[4:]
    lines = {'lines': [line(QS, pid=42)]}
    marks = write_marks(tmp_path / 'm.txt', taps)
    with pytest.raises(ValueError) as e:
        T.load_taps(5, lines, marks)
    assert 'paragraph 42' in str(e.value)
    assert 'song 5' in str(e.value)


def test_load_taps_maps_another_editions_extra_note_through_the_reference_score(tmp_path):
    marks = write_marks(tmp_path / 'm.txt', TAPS)
    german = {'lines': [line(sorted(QS + [3.5]), pid=7)]}                 # a sixteenth the tapped score does not have
    with pytest.raises(ValueError):
        T.load_taps(5, german, marks)
    got = T.load_taps(5, german, marks, reference=lambda: {'lines': [line(QS)]})
    assert got.mapped
    assert len(got.taps) == len(QS) + 1
    assert got.taps[4] == pytest.approx((TAPS[3] + TAPS[4]) / 2)          # interpolated between its neighbours
    assert [got.taps[i] for i in (0, 1, 2, 3, 5, 6, 7, 8)] == pytest.approx(TAPS)
    assert len(german['lines'][0]['onsets']) == len(QS) + 1
    assert not T.load_taps(5, {'lines': [line(QS)]}, marks, reference=lambda: 1 / 0).mapped   # fits: never asked


def test_load_taps_keeps_the_own_error_when_the_reference_is_missing_or_does_not_fit_either(tmp_path):
    marks = write_marks(tmp_path / 'm.txt', TAPS)
    german = {'lines': [line(sorted(QS + [3.5]), pid=7)]}

    def missing():
        raise FileNotFoundError('no MusicXML')

    for reference in (missing, lambda: {'lines': [line(QS[:5], pid=3)]}):
        with pytest.raises(ValueError) as e:
            T.load_taps(5, german, marks, reference=reference)
        assert 'paragraph 7' in str(e.value)
