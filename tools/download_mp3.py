"""Download the song recordings (sjjm_H_###.mp3) listed by the jw.org media API for personal use.

The recordings differ in length between languages (the taps belong to the Hungarian ones), so the default is Hungarian. The file URLs contain a
per-file id, so they are read from the API, not guessed. A manifest.json with title, URL, checksum and
the line start times ("markers": [startTime, duration, mepsParagraphId]) of every song is written next to
the files - mepsParagraphId is cached too so tools/sjjrs/jwpub_align.py can match a marker to its jwpub
paragraph without a second, separate fetch of the same API (see jwpub_align.load_manifest_markers).

    python tools/download_mp3.py                      # songs 1-164 into data/mp3
    python tools/download_mp3.py 136 1-20 -o data/mp3  # selected songs
    python tools/download_mp3.py --list               # only print the list, download nothing
The files are copyrighted: they stay in the (gitignored) data/ folder and must not be distributed.
"""
import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sjjrs import config, jwpub_align, mp3hash, progress, songsel  # noqa: E402

API = ('https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=sjjm&fileformat=MP3'
       '&alllangs=0&langwritten={lang}&txtCMSLang={lang}')
UA = {'User-Agent': 'Mozilla/5.0 (personal use; sjj-rocksmith)'}


def parse_songs(args, maxn):
    if not args:
        return set(range(1, maxn + 1))
    return set(songsel.parse(args))


def fetch_index(lang, api=API):
    data = jwpub_align.fetch_media_json(api, lang)
    return {n: {'title': f['title'], 'url': f['file']['url'], 'size': f['filesize'],
                'md5': f['file'].get('checksum'),
                'markers': [(x['startTime'], x['duration'], x.get('mepsParagraphId')) for x in raw]}
            for n, f, raw in jwpub_align.media_files(data, lang)}


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _is_complete(dst, s):
    """True when the file is already there with the expected size and checksum."""
    return dst.exists() and dst.stat().st_size == s['size'] and (not s['md5'] or md5(dst) == s['md5'])


def _download(n, s, dst):
    """Downloads one recording to `dst` (via a .part file), verifies it and records its hash."""
    req = urllib.request.Request(s['url'], headers=UA)
    tmp = dst.with_suffix('.part')
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)
    if tmp.stat().st_size != s['size'] or (s['md5'] and md5(tmp) != s['md5']):
        raise IOError(f'size/checksum mismatch ({tmp.stat().st_size} of {s["size"]} bytes)')
    tmp.replace(dst)
    if (warn := mp3hash.warning(dst)):
        print(f'{n:3d} WARNING {warn}', file=sys.stderr)
    elif not mp3hash.read_hash(dst):
        mp3hash.write_hash(dst)
    print(f'{n:3d} downloaded {s["size"] / 1e6:.1f} MB  {s["title"]}', flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', help='song numbers or ranges (default: 1-164)')
    cfg = config.load()
    rec = cfg['recordings']
    ap.add_argument('-o', '--out', default=str(config.data_dir(cfg) / rec['dir']))
    ap.add_argument('--lang', default=rec['language'], help='language code of the recordings (all are identical)')
    ap.add_argument('--max-song', type=int, default=max(config.LEAD_SHEETS), help='highest song number of the default selection')
    ap.add_argument('--list', action='store_true', help='print the list only')
    a = ap.parse_args()
    try:
        parse_songs(a.songs, a.max_song)
    except ValueError as e:
        ap.error(str(e))

    try:
        index = fetch_index(a.lang, rec['api'])
    except Exception as e:
        sys.exit(f'cannot read the recordings list ({e}).\nUpdate "recordings.api" in {config.path().name} '
                 f'(see the page {rec["source_page"]}) and run again.')
    want = sorted(parse_songs(a.songs, a.max_song) & set(index))
    missing = sorted(parse_songs(a.songs, a.max_song) - set(index))
    if missing:
        print('not in the media list:', missing, file=sys.stderr)
    out = Path(a.out)
    if a.list:
        for n in want:
            print(f'{n:3d} {index[n]["size"] / 1e6:6.1f} MB  {index[n]["title"]}  {index[n]["url"]}')
        return
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    for i, n in enumerate(want):
        progress.report(i / len(want), f'recording {n} ({i + 1}/{len(want)})')
        s = index[n]
        dst = out / rec['file_pattern'].format(lang=a.lang, n=n)
        if _is_complete(dst, s):
            print(f'{n:3d} ok (already there)')
            continue
        try:
            _download(n, s, dst)
        except Exception as e:                      # keep going, report at the end
            failed.append(n)
            print(f'{n:3d} FAILED: {e}  (url: {s["url"]})', file=sys.stderr)
        time.sleep(0.3)
    manifest = {n: index[n] for n in sorted(index)}
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'done: {len(want) - len(failed)} of {len(want)} songs, failed: {failed or "none"}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
