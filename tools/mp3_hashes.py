"""SHA-256 files of the recordings (data/mp3/sjjm_<lang>_<NNN>.mp3.sha256, committed to git, the mp3s are not): a changed
recording means that the tap files made on it may no longer fit.

    python tools/mp3_hashes.py                 # write the missing hash files, report changed recordings
    python tools/mp3_hashes.py --check         # only report (exit code 1 if a recording changed), writes nothing
    python tools/mp3_hashes.py 136 1-20        # selected songs
    python tools/mp3_hashes.py --update 136    # accept a changed recording: rewrite its hash file (after re-checking the taps)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sjj_rs  # noqa: E402  (parse_songs)
from sjjrs import config, mp3hash, taps  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', help='song numbers / ranges, default: every mp3 of the folder')
    ap.add_argument('--data', default='data')
    ap.add_argument('--lang', default=config.load()['recordings']['language'])
    ap.add_argument('--check', action='store_true', help='only report, write nothing')
    ap.add_argument('--update', action='store_true', help='rewrite the hash file of a changed recording')
    a = ap.parse_args(argv)
    folder = Path(a.data) / 'mp3'
    if a.songs:
        files = [taps.recording_path(folder, a.lang, n) for n in sjj_rs.parse_songs(a.songs)]
    else:
        files = sorted(folder.glob(f'sjjm_{a.lang}_*.mp3'))
    changed = 0
    for f in files:
        state = mp3hash.check(f)
        if state == mp3hash.NO_MP3:
            print(f'{f.name}: no recording')
        elif state == mp3hash.CHANGED:
            if a.update:
                mp3hash.write_hash(f)
                print(f'{f.name}: hash updated')
            else:
                changed += 1
                print(f'WARNING {mp3hash.warning(f)}')
        elif state == mp3hash.NO_HASH and not a.check:
            mp3hash.write_hash(f)
            print(f'{f.name}: hash written')
    print(f'{len(files)} recordings, changed: {changed}')
    return 1 if changed else 0


if __name__ == '__main__':
    sys.exit(main())
