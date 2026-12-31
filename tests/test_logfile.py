"""sjjgui/logfile.py: the log file of a window session (no window needed)."""
import re

import pytest

from sjjgui import logfile
from sjjgui.logfile import LogFile, hide_home


@pytest.mark.parametrize('text,expected', [
    (r'in C:\Users\Jane Doe\code\x', r'in ~\code\x'),
    ('in c:/users/jane doe/code', 'in ~/code'),
    (r"'C:\\Users\\Jane Doe\\x'", r"'~\\x'"),                         # a path inside a repr
    (r'C:\Users\Jane Doe', '~'),
    (r'C:\Users\Jane Doerr\x', r'C:\Users\Jane Doerr\x'),             # somebody else
    ('nothing here', 'nothing here')])
def test_the_home_folder_is_hidden(text, expected):
    assert hide_home(text, r'C:\Users\Jane Doe') == expected


def test_no_file_before_the_first_line_then_header_and_timed_lines(tmp_path):
    log = LogFile(tmp_path / 'logs')
    assert log.path is None
    assert not (tmp_path / 'logs').exists()
    log.write('\n=== Pipeline\n')
    log.write('two\nlines')
    lines = log.path.read_text(encoding='utf-8').splitlines()         # readable while the program still runs
    assert lines[0].startswith(f'sjj-rocksmith {logfile.config.version()}, Python ')
    assert [re.sub(r'^\d\d:\d\d:\d\d ', '', ln) for ln in lines[1:]] == ['=== Pipeline', 'two', 'lines']
    assert all(re.match(r'\d\d:\d\d:\d\d ', ln) for ln in lines[1:])
    assert re.fullmatch(r'sjj_\d{8}_\d{6}\.log', log.path.name)
    log.close()
    log.write('late')                                                 # after the end: ignored
    log.close()
    assert 'late' not in log.path.read_text(encoding='utf-8')


def test_only_the_newest_logs_stay_and_other_files_are_left_alone(tmp_path):
    for i in range(25):
        (tmp_path / f'sjj_20200101_{i:06d}.log').write_text('x', encoding='utf-8')
    (tmp_path / 'notes.log').write_text('x', encoding='utf-8')
    log = LogFile(tmp_path)
    log.write('new')
    log.close()
    names = sorted(p.name for p in tmp_path.glob('sjj_*.log'))
    assert len(names) == logfile.KEEP
    assert names[-1] == log.path.name
    assert names[0] == 'sjj_20200101_000006.log'
    assert (tmp_path / 'notes.log').exists()


def test_an_old_log_that_cannot_be_deleted_is_kept(tmp_path, monkeypatch):
    for i in range(20):
        (tmp_path / f'sjj_20200101_{i:06d}.log').write_text('x', encoding='utf-8')

    def locked(self):
        raise PermissionError('open elsewhere')
    monkeypatch.setattr(logfile.Path, 'unlink', locked)
    log = LogFile(tmp_path)
    log.write('new')
    log.close()
    assert 'new' in log.path.read_text(encoding='utf-8')


def test_a_log_that_cannot_be_written_never_stops_the_program(tmp_path, capsys):
    blocked = tmp_path / 'file'
    blocked.write_text('x', encoding='utf-8')
    log = LogFile(blocked)                                            # a file where the folder should be
    log.write('a')
    log.write('b')
    assert log.path is None
    assert capsys.readouterr().err.count('cannot be written') == 1


def test_a_failing_close_is_ignored(tmp_path):
    class Broken:
        def close(self):
            raise OSError('disk full')
    log = LogFile(tmp_path)
    log.file = Broken()
    log.close()
    assert log.file is None
