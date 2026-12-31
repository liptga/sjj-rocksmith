"""Reading of JW Library's own publication file (.jwpub), the unencrypted parts only, and of the jw.org media
API's per-recording markers.

What is used:
  1. A .jwpub file is a zip of a zip: the outer zip holds manifest.json + an inner zip called "contents",
     which holds a SQLite database plus the sheet-music SVGs and cover art. From the database only the
     unencrypted tables are read here: the Publication row (book name, `book_names`) and the Document titles.
     The printed text of the lines comes from the songbook's web pages (sjjrs/webtext.py), not from here.
  2. The jw.org media API (the same GETPUBMEDIALINKS endpoint tools/download_mp3.py already uses) returns,
     per recording, a list of {startTime, duration, mepsParagraphId} markers - one per SUNG printed line
     (a "(Refrén)" label or the closing Bible-reference line has no marker, confirmed on song 136). The
     mepsParagraphId is the data-pid of the line's paragraph on the song's page: this is how JW Library
     itself knows which line is active during playback.
  3. The paragraph text is matched to the score words by sjjrs.textmatch (see tools/jwpub_paragraph_notes.py).

The marker times are only used to identify paragraphs and for rough checks: they precede the sung onset by
200-700 ms and drift per line (docs/technicalDecisions.md, section 6.2); the note times come from hand taps.
"""
import io
import json
import os
import re
import sqlite3
import urllib.request
import zipfile
from pathlib import Path


UA = {'User-Agent': 'Mozilla/5.0 (personal use; sjj-rocksmith)'}


def tsec(s):
    h, m, x = s.split(':')
    return int(h) * 3600 + int(m) * 60 + float(x)


def valid_jwpub(path):
    """True when `path` is a zip that has the inner 'contents' member (what extract_db reads)."""
    try:
        with zipfile.ZipFile(path) as z:
            return 'contents' in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def download_jwpub(url, dest, force=False):
    """Downloads the .jwpub file unless a valid one is already there (or `force`); the answer is streamed to a
    .part file and validated before it replaces `dest`, so a good old file survives a failed download (same
    personal-use-only, gitignored data/ policy as the PDFs and mp3s)."""
    dest = Path(dest)
    if not force and dest.exists() and valid_jwpub(dest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    tmp = dest.with_suffix('.part')
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        if not valid_jwpub(tmp):
            raise IOError('the answer is not a jwpub file')
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)
    return dest


def extract_db(jwpub_path, db_cache=None):
    """Extracts sjj_*.db from the (doubly-zipped) .jwpub file to `db_cache` (default: next to it), unless it is
    already there and at least as new as the jwpub, and returns its path. A missing jwpub with an existing
    database returns the database."""
    jwpub_path = Path(jwpub_path)
    db_cache = Path(db_cache) if db_cache else jwpub_path.with_suffix('.db')
    if not db_cache.exists() or (jwpub_path.exists() and db_cache.stat().st_mtime < jwpub_path.stat().st_mtime):
        with zipfile.ZipFile(jwpub_path) as outer:
            inner_bytes = outer.read('contents')
        with zipfile.ZipFile(io.BytesIO(inner_bytes)) as inner:
            db_name = next(n for n in inner.namelist() if n.endswith('.db'))
            db_bytes = inner.read(db_name)
        tmp = db_cache.with_suffix(f'.{os.getpid()}.part')
        tmp.write_bytes(db_bytes)
        tmp.replace(db_cache)                  # atomic: safe if several worker processes race here
    return db_cache


BOOK_FALLBACK = ('Songbook', 'Songbook')
QUOTES = str.maketrans('', '', '"“”„‘’')


def book_names(jwpub_path):
    """(short title, full title) of the songbook from the jwpub's own (unencrypted) Publication row - the Rocksmith
    artist and album name -, so no text of the publication is written into the program itself. The typographic
    quotes of the English title are dropped; BOOK_FALLBACK when the jwpub is missing or unreadable."""
    try:
        con = sqlite3.connect(str(extract_db(jwpub_path)))
        con.text_factory = lambda b: b.decode('utf-8', 'replace')
        short, title = con.execute('select ShortTitle, Title from Publication limit 1').fetchone()
        con.close()
    except (OSError, sqlite3.Error, zipfile.BadZipFile, KeyError, StopIteration, TypeError):
        return BOOK_FALLBACK
    return tuple(' '.join((s or '').translate(QUOTES).split()) or f for s, f in zip((short, title), BOOK_FALLBACK))


def load_manifest_markers(manifest_path):
    """{song number: [(mepsParagraphId, start_s, duration_s), ...]} read from a local data/mp3/manifest.json
    (tools/download_mp3.py), which caches mepsParagraphId alongside startTime/duration precisely so this
    does not need a live fetch_all_markers() call. Returns {} if the file does not exist yet, or if it was
    written by an older download_mp3.py that did not yet cache mepsParagraphId (2-element marker tuples) -
    the caller falls back to fetch_all_markers() in either case."""
    p = Path(manifest_path)
    if not p.exists():
        return {}
    manifest = json.loads(p.read_text(encoding='utf-8'))
    out = {}
    for n, entry in manifest.items():
        ms = entry.get('markers') or []
        if ms and len(ms[0]) < 3:
            return {}                          # pre-mepsParagraphId manifest: nothing usable here
        out[int(n)] = [(pid, tsec(start), tsec(dur)) for start, dur, pid in ms if pid is not None]
    return out


def fetch_media_json(api_url, lang):
    """The parsed GETPUBMEDIALINKS answer of the language (the whole catalogue, one request)."""
    req = urllib.request.Request(api_url.format(lang=lang), headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def media_files(data, lang):
    """(song number, file dict, raw marker list) of every recording of the answer whose URL is sjjm_<lang>_NNN.mp3."""
    pat = re.compile(r'sjjm_%s_(\d{3})\.mp3$' % lang)
    for f in data['files'][lang]['MP3']:
        m = pat.search(f['file']['url'])
        if m:
            yield int(m.group(1)), f, (f.get('markers') or {}).get('markers') or []


def _markers(raw):
    """[(mepsParagraphId, start_s, duration_s)] of the raw markers; those without an id are dropped (the rule of
    load_manifest_markers)."""
    return [(mm['mepsParagraphId'], tsec(mm['startTime']), tsec(mm['duration']))
            for mm in raw if mm.get('mepsParagraphId') is not None]


def fetch_all_markers(api_url, lang):
    """{song number: [(mepsParagraphId, start_s, duration_s), ...]} for every song, in one request - the
    same GETPUBMEDIALINKS endpoint and URL pattern tools/download_mp3.py uses. Fetch once per batch run,
    not once per song (the API returns the whole catalogue regardless of which song is asked for), and
    prefer load_manifest_markers() over this where a current manifest.json is available."""
    return {n: _markers(raw) for n, _f, raw in media_files(fetch_media_json(api_url, lang), lang)}


def fetch_media_info(api_url, lang):
    """{song number: (duration_s, [(mepsParagraphId, start_s, duration_s), ...])} of the language's recordings, in one request;
    the API reports the duration of the recording next to the markers (some songs have recordings without markers)."""
    return {n: (float(f.get('duration') or 0), _markers(raw))
            for n, f, raw in media_files(fetch_media_json(api_url, lang), lang)}


def fetch_api_markers(api_url, lang, n):
    """[(mepsParagraphId, start_s, duration_s)] of a single song `n`; convenience wrapper around
    fetch_all_markers for ad-hoc / single-song use (a batch run should call fetch_all_markers once instead)."""
    return fetch_all_markers(api_url, lang).get(n, [])


def download_jwpub_for(jw, lang, data, force=False):
    """Path of the language's .jwpub file under data/, downloaded first if needed (`jw` = config 'jwpub')."""
    url = jw[lang]['url']
    dest = Path(data) / jw['dir'] / jw['file_pattern'].format(lang=lang)
    return download_jwpub(url, dest, force)
