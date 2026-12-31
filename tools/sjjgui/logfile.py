"""The log file of a session of the window: everything the console shows, with the time of every line, in
data/logs/sjj_<date>_<time>.log, so that somebody who has a problem can send it. The file is made with the first line; the
newest KEEP files stay. The user's home folder is written as ~ (its name is often the user's own name). A log that
cannot be written (full disk, read-only folder) is given up silently: it must never stop the program."""
import platform
import re
import sys
import time
from pathlib import Path

from sjjrs import config

KEEP = 20


def hide_home(text, home=None):
    """`text` with the user's home folder replaced by ~, in either slash style and any letter case."""
    home = str(home or Path.home()).rstrip('\\/')
    if not home:
        return text
    pattern = r'[\\/]+'.join(re.escape(part) for part in re.split(r'[\\/]+', home))
    return re.sub(pattern + r'(?![^\\/\s"\'<>|:;,)\]])', '~', text, flags=re.IGNORECASE)


class LogFile:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.path = None               # set when the file exists
        self.file = None
        self.broken = False

    def _open(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(self.folder.glob('sjj_*.log'))[:-(KEEP - 1)]:
            try:
                old.unlink()
            except OSError:            # still open in another window or an editor
                pass
        path = self.folder / time.strftime('sjj_%Y%m%d_%H%M%S.log')
        self.file = path.open('a', encoding='utf-8', errors='replace')
        self.path = path
        self.file.write(f'sjj-rocksmith {config.version()}, Python {platform.python_version()}, '
                        f'{platform.platform()}, started {time.strftime("%Y-%m-%d %H:%M:%S")}\n')

    def write(self, text):
        """Adds the text, every line with the time; flushed at once, so a crash loses nothing."""
        if self.broken:
            return
        try:
            if self.file is None:
                self._open()
            now = time.strftime('%H:%M:%S')
            for line in hide_home(text).strip('\n').split('\n'):
                self.file.write(f'{now} {line}'.rstrip() + '\n')
            self.file.flush()
        except OSError as e:
            self.broken = True
            print(f'the log file cannot be written: {e}', file=sys.stderr)

    def close(self):
        if self.file is not None:
            try:
                self.file.close()
            except OSError:
                pass
            self.file, self.broken = None, True
