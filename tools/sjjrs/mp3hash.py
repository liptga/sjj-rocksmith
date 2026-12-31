"""SHA-256 of the recordings, kept next to them in `data/mp3/sjjm_<lang>_<NNN>.mp3.sha256` (sha256sum format, committed to git
although the mp3s are not): the tap files are made against one exact recording, so a changed mp3 is a warning that the taps may
no longer fit (`check`, used by sjj_rs.py, tap_check.py and download_mp3.py; `tools/mp3_hashes.py` writes and checks the files)."""
from pathlib import Path

from .filehash import sha256  # noqa: F401  (re-exported: callers use mp3hash.sha256)

OK, CHANGED, NO_HASH, NO_MP3 = 'ok', 'changed', 'no-hash', 'no-mp3'


def hash_path(mp3):
    mp3 = Path(mp3)
    return mp3.with_name(mp3.name + '.sha256')


def read_hash(mp3):
    """The hash stored for the recording, or None."""
    p = hash_path(mp3)
    if not p.exists():
        return None
    parts = p.read_text(encoding='utf-8').split()
    return parts[0] if parts else None


def write_hash(mp3):
    """Writes the hash file of the recording (replacing an old one) and returns the hash."""
    mp3 = Path(mp3)
    digest = sha256(mp3)
    hash_path(mp3).write_text(f'{digest}  {mp3.name}\n', encoding='utf-8', newline='\n')
    return digest


def check(mp3):
    """OK, CHANGED (the file differs from its hash file), NO_HASH (nothing stored yet) or NO_MP3."""
    if not Path(mp3).exists():
        return NO_MP3
    stored = read_hash(mp3)
    if stored is None:
        return NO_HASH
    return OK if sha256(mp3) == stored else CHANGED


def warning(mp3):
    """The text of the warning when the recording changed since its hash file was written, else None."""
    if check(mp3) != CHANGED:
        return None
    return (f'the recording {Path(mp3).name} has changed since its hash file was written: the taps may no longer fit it '
            f'(listen again; then `python tools/mp3_hashes.py --update`)')
