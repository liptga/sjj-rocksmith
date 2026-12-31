"""Check the lead sheets (songs 152-164) read from the jwpub SVGs against the PDFs jw.org publishes of the same songs.

The MusicXML of the lead sheets comes from the jwpub SVGs (`tools/leadsheet.py`); nothing else holds these songs, so a
misread bracket or chord row went unnoticed until it was heard in the game (song 153: the volta brackets were not read, the
unfolded song sang "tu-dom. dom."). The PDFs are an independent print of the same
music: another producer, another layout, a text layer. This tool compares what both say:

  voltas   the volta brackets in print order, with their numbers where the PDF's font gives readable digits
  words    every lyric word of the MusicXML (syllables joined) must be printed in the PDF

The chord symbols are not compared: the three PDF producers encode sharps, flats and some letters each in their own way
(the editions H, E and X of the jwpub are compared with each other instead, `leadsheet.reconcile_chords`).

    python tools/leadsheet_pdf_check.py                    # download the missing PDFs, check H, E and X
    python tools/leadsheet_pdf_check.py --lang H --songs 153

The PDFs are found through the media API by the docids of `DOCIDS` (the same in every language) and kept in
`data/leadsheet_pdf/` (gitignored, copyrighted: personal use only, never distributed).
"""
import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sjjrs import config  # noqa: E402

API = 'https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&langwritten={lang}&docid={docid}'
UA = {'User-Agent': 'Mozilla/5.0 (personal use; sjj-rocksmith)'}
# songbook number -> docid of the Original Songs PDF (same in H, E and X)
DOCIDS = {152: 1014236, 153: 1014269, 154: 1014320, 155: 1014339, 156: 1014354, 157: 1014367, 158: 1014381,
          159: 502900110, 160: 1014398, 161: 502900121, 162: 502900134, 163: 502900142, 164: 502900153}
VOLTA_DY = 16.0            # the bottom of a volta number lies at most this far below its bracket line (pt)
VOLTA_DX = 5.0             # ... and its left edge at most this far right of the line's left end
FOOTER = 40.0              # the copyright line and the page number lie this close to the bottom of the page
JOIN_ROWS = 6              # a word broken at the end of a system goes on in one of the next rows (other verses between)
ROW_DY = 1.0               # spans whose baselines differ less than this are one text row
ODD_LETTERS = (0x180, 0x250)   # misencoded letters of some PDFs' text layer (section 4 of the doc): match any letter
WILD = 'őű'                # letters of the MusicXML that the PDFs' text layer may print as any other letter


def pdf_path(data, number, lang):
    return Path(data) / 'leadsheet_pdf' / f'{number}_{lang}.pdf'


def download(data, numbers, langs, pause=1.0):
    """Downloads the PDFs that are not there yet; returns the list of the files written."""
    out = []
    for n in numbers:
        for lang in langs:
            f = pdf_path(data, n, lang)
            if f.exists():
                continue
            req = urllib.request.Request(API.format(lang=lang, docid=DOCIDS[n]), headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                files = json.load(r).get('files', {}).get(lang, {}).get('PDF', [])
            if not files:
                print(f'{n} {lang}: the media API lists no PDF')
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(files[0]['file']['url'], headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                f.write_bytes(r.read())
            out.append(f)
            time.sleep(pause)
    return out


def letters(word):
    return ''.join(c for c in unicodedata.normalize('NFC', word).lower() if c.isalpha())


def _hlines(page):
    """[(x0, x1, y, stroke width)] of the horizontal lines of a PDF page, and [(x, y0, y1)] of its vertical ones."""
    h, v = [], []
    for d in page.get_drawings():
        for it in d['items']:
            if it[0] != 'l':
                continue
            a, b = it[1], it[2]
            if abs(a.y - b.y) < 0.1 and abs(a.x - b.x) > 15:
                h.append((min(a.x, b.x), max(a.x, b.x), a.y, d.get('width') or 0.0))
            elif abs(a.x - b.x) < 0.1:
                v.append((a.x, min(a.y, b.y), max(a.y, b.y)))
    return h, v


def _page_voltas(h, v, spans):
    """The volta numbers of one page: its thick horizontal lines with a hook down at the left end, top to bottom."""
    staff = min((w for *_, w in h if w), default=0.0)
    voltas = []
    for x0, x1, y, w in sorted(h, key=lambda t: (t[2], t[0])):
        if w <= staff + 0.1 or not any(abs(vx - x0) < 1.0 and abs(vy0 - y) < 1.0 and vy1 - vy0 > 4 for vx, vy0, vy1 in v):
            continue
        under = sorted((s for s in spans if x0 - 1 <= s['bbox'][0] <= x0 + VOLTA_DX and 0 < s['bbox'][3] - y < VOLTA_DY),
                       key=lambda s: s['bbox'][0])
        text = ''.join(c['c'] for s in under for c in s['chars'])
        nums = re.findall(r'\d+', text)
        voltas.append([int(n) for n in nums] if nums else None)
    return voltas


def _page_lines(spans):
    """The text lines of one page: spans on one baseline, left to right, reduced to their letters (empty ones dropped)."""
    rows = []
    for sp in sorted(spans, key=lambda t: t['origin'][1]):
        if rows and abs(rows[-1][0] - sp['origin'][1]) < ROW_DY:
            rows[-1][1].append(sp)
        else:
            rows.append((sp['origin'][1], [sp]))
    texts = (letters(''.join(c['c'] for sp in sorted(row, key=lambda t: t['bbox'][0]) for c in sp['chars'])) for _, row in rows)
    return [t for t in texts if t]


def pdf_facts(path):
    """{'voltas': [numbers or None], 'lines': [lyric/text line]} of a lead-sheet PDF, pages in order.

    A volta bracket is a horizontal line drawn thicker than the staff lines with a hook going down from its left end; its
    number is the text under that end, None where the producer's font has no readable digits (song 162: two glyph codes).
    The text lines are every non-music text of the page (title, chords and lyrics alike), the syllables run together."""
    import pymupdf
    voltas, lines = [], []
    with pymupdf.open(path) as doc:
        for page in doc:
            h, v = _hlines(page)
            spans = [s for b in page.get_text('rawdict')['blocks'] for ln in b.get('lines', []) for s in ln['spans']
                     if 'opus' not in s['font'].lower() and s['bbox'][3] < page.rect.height - FOOTER]
            voltas.extend(_page_voltas(h, v, spans))
            lines.extend(_page_lines(spans))
    return {'voltas': voltas, 'lines': lines}


def xml_facts(path):
    """{'voltas': [numbers], 'words': [word]} of a lead-sheet MusicXML (tools/leadsheet.py), the words in singing order."""
    root = ET.parse(path).getroot()
    voltas = [[int(v) for v in re.findall(r'\d+', e.get('number', ''))] for e in root.iter('ending') if e.get('type') == 'start']
    words, cur = [], {}
    for note in root.iter('note'):
        for ly in note.findall('lyric'):
            v, syl, text = ly.get('number'), ly.findtext('syllabic', 'single'), ly.findtext('text', '')
            cur[v] = (cur.get(v, '') if syl in ('middle', 'end') else '') + text
            if syl in ('single', 'end'):
                w = letters(cur.pop(v))
                if w and w not in words:
                    words.append(w)
    return {'voltas': voltas, 'words': words}


def found(word, line):
    """True if `word` stands in the PDF text `line`. A misencoded PDF letter (ODD_LETTERS) matches any letter, and so does
    any PDF letter in the place of a long ő or ű: the Hungarian PDFs' text layer garbles these two (song 162: 'ssrégi')."""
    n = len(word)
    return any(all(a == b or a in WILD or ODD_LETTERS[0] <= ord(b) < ODD_LETTERS[1] for a, b in zip(word, line[i:i + n]))
               for i in range(len(line) - n + 1))


def compare(pdf, xml):
    """Messages about the differences of the PDF's and the MusicXML's facts (empty: they agree).

    voltas: the same number of brackets, and the same numbers where the PDF's are readable. words: every lyric word of the
    MusicXML must stand in a text row of the PDF or across the end of one row and the start of one of the next JOIN_ROWS
    (a word broken at the end of a system, the other verses' rows between); a word that does not is a misread or a misplaced syllable."""
    out = []
    pv, xv = pdf['voltas'], xml['voltas']
    if len(pv) != len(xv) or any(p is not None and p != x for p, x in zip(pv, xv)):
        out.append(f'voltas: PDF {pv}, MusicXML {xv}')
    ln = pdf['lines']
    pairs = ln + [a + b for i, a in enumerate(ln) for b in ln[i + 1:i + 1 + JOIN_ROWS]]
    missing = [w for w in xml['words'] if not any(found(w, ln) for ln in pairs)]
    if missing:
        out.append(f'words not in the PDF: {missing}')
    return out


def check(data, gen, langs, numbers):
    """{(number, lang): [messages]} of the songs whose PDF and MusicXML both exist."""
    out = {}
    for lang in langs:
        folder = Path(gen) / f'musicxml_lead_{lang}'
        for n in numbers:
            pdf = pdf_path(data, n, lang)
            xml = next(folder.glob(f'{n:03d}_*.musicxml'), None)
            if pdf.exists() and xml is not None:
                out[(n, lang)] = compare(pdf_facts(pdf), xml_facts(xml))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--lang', nargs='+', default=['H', 'E', 'X'])
    ap.add_argument('--songs', nargs='+', type=int, default=list(config.LEAD_SHEETS))
    ap.add_argument('--no-download', action='store_true', help='check only the PDFs already in data/leadsheet_pdf')
    ap.add_argument('--gen', default=None, help='folder holding musicxml_lead_<lang>/ (default: data/V<version>)')
    ap.add_argument('--config', default=None)
    a = ap.parse_args(argv)
    cfg = config.load(a.config)
    data, gen = config.data_dir(cfg), Path(a.gen) if a.gen else config.gen_dir(cfg)
    if not a.no_download:
        for f in download(data, a.songs, a.lang):
            print('downloaded', f)
    result = check(data, gen, a.lang, a.songs)
    for (n, lang), msgs in sorted(result.items()):
        print(f"{n} {lang}: {'ok' if not msgs else ''}")
        for m in msgs:
            print('    ' + m)
    return 0 if all(not msgs for msgs in result.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
