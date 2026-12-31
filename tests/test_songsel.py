import sys

import pytest

import beat_tightness
import download_mp3
import make_all
import sjj_extract
import sjj_rs
from sjjrs import songsel


def test_parse_numbers_ranges_order_and_repeats():
    assert songsel.parse(['24']) == [24]
    assert songsel.parse(['136', '1-3']) == [136, 1, 2, 3]
    assert songsel.parse(['5-5']) == [5]
    assert songsel.parse(['3', '1-2', '3']) == [3, 1, 2, 3]
    assert songsel.parse([]) == []


@pytest.mark.parametrize('bad, text', [('12a', 'not a song number'), ('20-10', 'runs backwards'),
                                       ('0', 'start at 1'), ('-5', 'not a song number'),
                                       ('1-2-3', 'not a song number'), ('', 'not a song number')])
def test_parse_rejects(bad, text):
    with pytest.raises(ValueError, match=text):
        songsel.parse([bad])


def test_wrappers_keep_their_return_types():
    assert make_all.song_numbers(['3', '1-2', '3'], 9) == [1, 2, 3]
    assert make_all.song_numbers([], 3) == [1, 2, 3]
    assert download_mp3.parse_songs(['2', '1-2'], 3) == {1, 2}
    assert download_mp3.parse_songs([], 3) == {1, 2, 3}
    assert sjj_rs.parse_songs(['2', '1-2']) == [2, 1, 2]
    assert beat_tightness.parse_songs(['2', '1-2']) == [2, 1, 2]
    assert sjj_extract.parse_songs_arg(['2', '1-2'], 5) == [2, 1, 2]
    assert sjj_extract.parse_songs_arg(None, 3) == [1, 2, 3]


@pytest.mark.parametrize('module, argv', [
    (make_all, ['make_all.py', '20-10']),
    (download_mp3, ['download_mp3.py', '12a']),
    (sjj_rs, ['sjj_rs.py', '20-10']),
    (sjj_extract, ['sjj_extract.py', 'x.pdf', '--songs', '12a']),
])
def test_bad_argument_ends_with_exit_2(module, argv, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(SystemExit) as e:
        module.main()
    assert e.value.code == 2
    assert 'error' in capsys.readouterr().err


def test_beat_tightness_bad_argument_ends_with_exit_2(capsys):
    with pytest.raises(SystemExit) as e:
        beat_tightness.main(['--songs', '0'])
    assert e.value.code == 2
