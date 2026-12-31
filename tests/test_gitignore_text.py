import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which('git') is None, reason='git is missing')
def test_cached_song_text_is_gitignored():
    # the page text is copyrighted: data/mp3/sjjm_<lang>_NNN_text.json must never be committed
    r = subprocess.run(['git', 'check-ignore', '-q', 'data/mp3/sjjm_H_024_text.json'], cwd=ROOT)
    assert r.returncode == 0
