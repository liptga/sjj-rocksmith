"""The lyric lines of a song from the songbook's EPUB on jw.org.

The EPUB sjj_<lang>.epub (one download per language, data/epub/sjj_<lang>.epub) holds one OEBPS/<docid>.xhtml per song
with one <p data-pid="N"> per printed line, unencrypted, with the same paragraph ids the media API's markers use.
`parse_xhtml` turns a member into {pid: text}; `fetch_all` downloads the EPUB once and writes one JSON file per song
and language next to the recordings: data/mp3/sjjm_<lang>_NNN_text.json (gitignored like everything under data/mp3/
that is not listed as an exception: the text is copyrighted).

A song without a member in the EPUB (the Hungarian one lacks songs 159-164) falls back to the song's public web page
(https://www.jw.org/finder?wtlocale=<lang>&docid=<docid>, `parse_page`, one request per song with a pause); plan decision 8.

A song listed in the config `text.page_songs` ({"H": [35]}) is read from its web page even though the EPUB has it: the
EPUB breaks two printed lines of Hungarian song 35 (verse 2, "Isten") differently from the page and the score; the entry
is to be removed when the EPUB is corrected (docs/technicalDecisions.md, section 12).

Cache file: {"lang": "H", "song": 24, "docid": 1102016824, "fetched": "<ISO date>", "source": "<EPUB URL>",
"paragraphs": {"<pid>": "<text>", ...}}.
"""
import html as _html
import json
import re
import time
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from sjjrs import jwpub_align

FINDER = 'https://www.jw.org/finder?wtlocale={lang}&docid={docid}'
TITLE_PID = 2                    # the song title: the jwpub had no paragraph for it, so it is dropped
CACHE_DIR = 'mp3'                # next to the recordings (sjj_config.json recordings.dir)
CACHE_PATTERN = 'sjjm_{lang}_{n:03d}_text.json'
EPUB_DIR = 'epub'
EPUB_PATTERN = 'sjj_{lang}.epub'
OPF = 'OEBPS/content.opf'
TIMEOUT_S = 120
PAGE_TIMEOUT_S = 60
RETRIES = 2                      # page requests, after the first attempt; the pause grows 2 s, 4 s

_P = re.compile(r'<p\b([^>]*)>(.*?)</p\s*>', re.S | re.I)
_PID = re.compile(r'\bdata-pid\s*=\s*["\']?(\d+)', re.I)
_BODY_DOCID = re.compile(r'<body\b[^>]*\bclass\s*=\s*["\'][^"\']*\bdocId-(\d+)', re.I)
_DOCID = re.compile(r'\bdata-docid\s*=\s*["\']?(\d+)', re.I)
_TAG = re.compile(r'<[^>]*>')


class WebTextError(RuntimeError):
    pass


def epub_url(api_data, lang):
    """The EPUB URL of the media API answer (pub=sjj&fileformat=EPUB); WebTextError when it is not there."""
    try:
        return api_data['files'][lang]['EPUB'][0]['file']['url']
    except (KeyError, IndexError, TypeError):
        raise WebTextError(f'no EPUB url for language {lang} in the media API answer (pub=sjj, fileformat=EPUB)') from None


def epub_path(data, lang):
    return Path(data) / EPUB_DIR / EPUB_PATTERN.format(lang=lang)


def valid_epub(path):
    """True when `path` opens as a zip and has OEBPS/content.opf."""
    try:
        with zipfile.ZipFile(path) as z:
            return OPF in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def download_epub(url, dest, force=False):
    """Download the EPUB to `dest` (atomic .part + replace) unless a valid one is there; `force` always downloads.
    A download that is not a valid EPUB raises WebTextError and leaves no file behind."""
    dest = Path(dest)
    if not force and valid_epub(dest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + '.part')
    req = urllib.request.Request(url, headers=jwpub_align.UA)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            tmp.write_bytes(r.read())
        if not valid_epub(tmp):
            raise WebTextError(f'the download is not a valid EPUB ({url})')
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def _paragraphs(html):
    """{pid: text} of the <p data-pid> paragraphs in print order (title pid dropped, empty ones dropped)."""
    out = {}
    for m in _P.finditer(html):
        pm = _PID.search(m.group(1))
        if not pm or int(pm.group(1)) == TITLE_PID:
            continue
        text = ' '.join(_html.unescape(_TAG.sub('', m.group(2))).split())
        if text:
            out[int(pm.group(1))] = text
    return out


def parse_xhtml(xhtml, docid):
    """{pid: text} in print order; raises WebTextError when the body class is not docId-<docid> or no paragraph
    text is left. Never returns partial text."""
    if isinstance(xhtml, bytes):
        xhtml = xhtml.decode('utf-8', 'replace')
    ids = set(_BODY_DOCID.findall(xhtml))
    if ids != {str(docid)}:
        raise WebTextError(f'the document is {sorted(ids) or "?"}, not {docid} (no docId-{docid} body class)')
    out = _paragraphs(xhtml)
    if not out:
        raise WebTextError(f'no paragraph text left in document {docid}')
    return out


def page_url(lang, docid):
    return FINDER.format(lang=lang, docid=docid)


def parse_page(html, docid, lang='?', n='?', url=None):
    """{pid: text} of a song's web page; raises WebTextError (naming song, language and URL) on a page that is not
    the asked document or has no paragraph. Never returns partial text."""
    where = f'song {n}, language {lang}, {url or page_url(lang, docid)}'
    if not _PID.search(html):
        raise WebTextError(f'no data-pid in the page ({where})')
    ids = set(_DOCID.findall(html))
    if ids != {str(docid)}:
        raise WebTextError(f'the page is document {sorted(ids) or "?"}, not {docid} ({where})')
    out = _paragraphs(html)
    if not out:
        raise WebTextError(f'no paragraph text left in the page ({where})')
    return out


def cache_path(data, lang, n):
    return Path(data) / CACHE_DIR / CACHE_PATTERN.format(lang=lang, n=n)


def load(data, lang, n):
    """{pid: text} of the cache file; {} when it is missing, corrupt or incomplete. Never raises."""
    try:
        d = json.loads(cache_path(data, lang, n).read_text(encoding='utf-8'))
        paras = d['paragraphs']
        out = {int(k): v for k, v in paras.items()}
        if not out or not all(isinstance(v, str) and v for v in out.values()):
            return {}
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def cached_source(data, lang, n):
    """The "source" of the cache file ('' when missing or unreadable)."""
    try:
        return str(json.loads(cache_path(data, lang, n).read_text(encoding='utf-8')).get('source', ''))
    except (OSError, ValueError, AttributeError):
        return ''


def _write(data, lang, n, docid, source, paras):
    p = cache_path(data, lang, n)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {'lang': lang, 'song': n, 'docid': docid, 'fetched': date.today().isoformat(), 'source': source,
           'paragraphs': {str(k): v for k, v in paras.items()}}
    tmp = p.with_name(p.name + '.part')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def _song_from_epub(z, docid):
    """Paragraphs of the song's member; None when the EPUB has no such member (not an error, see plan decision 8)."""
    try:
        raw = z.read(f'OEBPS/{docid}.xhtml')
    except KeyError:
        return None
    return parse_xhtml(raw, docid)


def _get_page(lang, docid, retries=None):
    """(final URL, html) of the song's page with at most `retries` (default RETRIES) retries, growing pause."""
    retries = RETRIES if retries is None else retries
    req = urllib.request.Request(page_url(lang, docid), headers=jwpub_align.UA)
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=PAGE_TIMEOUT_S) as r:
                body = r.read().decode('utf-8', 'replace')
                return (r.geturl() if hasattr(r, 'geturl') else req.full_url), body
        except OSError:
            if attempt == retries:
                raise
            time.sleep(2 * (attempt + 1))


def _fetch_page(lang, n, docid, retries=None):
    url, body = _get_page(lang, docid, retries)
    return url, parse_page(body, docid, lang, n, url)


def fetch_song(lang, n, docid):
    """{pid: text} of one song from its web page (one request)."""
    return _fetch_page(lang, n, docid)[1]


def _needs_text(data, lang, n, page_songs):
    """True when song `n` has no valid cache file, or is a page song whose cache still comes from the EPUB."""
    return not load(data, lang, n) or (n in page_songs and cached_source(data, lang, n).lower().endswith('.epub'))


def _song_source(z, url, n, docid, lang, page_songs, from_page, t):
    """(source, paragraphs) of song `n`: from the EPUB `z`, else from its page (politely, plan decision 8; `n` is then
    appended to `from_page`)."""
    paras = None if n in page_songs else _song_from_epub(z, docid)
    if paras is not None:
        return url, paras
    if from_page:
        time.sleep(t.get('pause_s', 1.0))
    from_page.append(n)
    return _fetch_page(lang, n, docid, t.get('retries'))


def fetch_all(cfg, data, lang, songs, force=False, log=print):
    """Write the cache files of `songs`: from the language's EPUB, and for a song without a member in it from the
    song's web page (cfg['text']['pause_s'] between page requests, ['retries'] repeats). A song with a valid cache
    file is skipped unless `force`. A failed song does not stop the others; all failures are raised together as
    one WebTextError."""
    t = cfg['text']
    page_songs = set((t.get('page_songs') or {}).get(lang, ()))     # read from the page although the EPUB has them
    todo = [n for n in sorted(songs) if force or _needs_text(data, lang, n, page_songs)]
    if not todo:
        return
    url = epub_url(jwpub_align.fetch_media_json(t['epub_api'], lang), lang)
    media = jwpub_align.fetch_media_json(cfg['recordings']['api'], lang)
    docids = {n: f.get('docid') for n, f, _m in jwpub_align.media_files(media, lang)}
    path = download_epub(url, epub_path(data, lang), force=force)
    failed, from_page, n_epub = [], [], 0
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise WebTextError(f'cannot open {path}: {e}') from None
    with z:
        for n in todo:
            docid = docids.get(n)
            if not docid:
                failed.append(f'song {n}: no docid in the media list')
                continue
            try:
                source, paras = _song_source(z, url, n, docid, lang, page_songs, from_page, t)
                n_epub += n not in from_page
                _write(data, lang, n, docid, source, paras)
                log(f'{n:3d} text ok ({len(paras)} lines)' + (' from the web page' if n in from_page else ''))
            except Exception as e:                  # keep going, report at the end
                failed.append(f'song {n}: {e}')
                log(f'{n:3d} text FAILED: {e}')
    log(f'text of language {lang}: {n_epub} song(s) from the EPUB, {len(from_page)} from web pages'
        + (f' ({", ".join(map(str, from_page))})' if from_page else ''))
    if failed:
        raise WebTextError(f'{len(failed)} song(s) failed for language {lang}:\n  ' + '\n  '.join(failed))
