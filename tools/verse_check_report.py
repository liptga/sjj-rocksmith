"""HTML report for the findings of check_verse_notes.py: every questioned syllable together with the whole
printed line it belongs to.

For each finding (grouped per measure) the report shows
  * a crop of the PDF: the whole printed system (chords, both staves, all lyric rows) with the measure
    in question shaded,
  * the lyrics of every verse of that system line as text, the questioned syllable in bold and the
    syllable(s) it was compared with underlined (the verse they belong to is named),
  * a one-line description (voice, position inside the measure, pitch).
Output: <out>/index.html and one PNG per finding group.

    python tools/verse_check_report.py data/sjjls_H.pdf data/musicxml_H data/verse_check
    python tools/verse_check_report.py data/sjjls_H.pdf data/musicxml_H data/verse_check -s 2 136
    python tools/verse_check_report.py ... --all-kinds       # also the findings with a hyphenated token
"""
import argparse
import html
import re
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import check_verse_notes as C
import sjj_extract as X

DPI = 150
NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def pitch_name(p):
    return f'{NOTE_NAMES[p % 12]}{p // 12 - 1}' if p is not None else '?'


def system_crop(doc, measures, mnum, out_png):
    """Render the whole system that holds measure `mnum` (1-based) and shade that measure."""
    m = measures[mnum - 1]
    same = [x for x in measures if x.page == m.page and abs(x.ybox[0] - m.ybox[0]) < 4]
    pg = doc[m.page - 1]
    x0 = max(0, min(x.x0 for x in same) - 30)
    x1 = min(pg.rect.width, max(x.x1 for x in same) + 20)
    y0 = m.ybox[0] - 22
    y1 = max(x.ybox[1] for x in same) - 8
    clip = pymupdf.Rect(x0, y0, x1, min(pg.rect.height, y1))
    pix = pg.get_pixmap(dpi=DPI, clip=clip)
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples).convert('RGBA')
    k = DPI / 72
    shade = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle([(m.x0 - x0) * k, 0, (m.x1 - x0) * k, im.height], fill=(255, 220, 0, 55),
                                    outline=(220, 140, 0, 255), width=2)
    Image.alpha_composite(im, shade).convert('RGB').save(out_png)
    return m.page


def lyric_line_html(words, flagged, compared):
    out = []
    for key, txt in words:
        t = html.escape(txt)
        if key in flagged:
            t = f'<b class="q">{t}</b>'
        elif key in compared:
            t = f'<u class="c">{t}</u>'
        out.append(t)
    return ' '.join(out)


def _note_html(x):
    near = ', '.join(f'<u class="c">{html.escape(t)}</u> (quarter {o:g}'
                     + ('' if vo == 1 else f', voice {vo}') + ')' for o, vo, t in x['near']) or '-'
    where = f'quarter {x["onset"]:g}, voice {x["voice"]}, {pitch_name(x["pitch"])}'
    return (f'<li>verse {x["verse"]} <b class="q">{html.escape(x["text"])}</b> '
            f'({where}) &harr; nearby in verse {x["ref_verse"]}: {near} '
            f'<span class="k">[{x["kind"]}]</span></li>')


def _group_html(doc, measures, out_dir, num, lines, system, measure, xs):
    verses = sorted(v for (sy, v) in lines if sy == system)
    png = f'{num:03d}_m{int(measure):03d}.png'
    page = system_crop(doc, measures, int(measure), out_dir / png)
    flagged = {(x['verse'], x['measure'], x['onset'], x['voice']) for x in xs}
    compared = {(x['ref_verse'], x['measure'], o, vo) for x in xs for (o, vo, _) in x['near']}
    rows = []
    for v in verses:
        words = [((v, m_no, on, vo), txt) for (m_no, on, vo, txt) in lines[(system, v)]]
        rows.append(f'<tr><th>verse {v}</th><td>{lyric_line_html(words, flagged, compared)}</td></tr>')
    notes = [_note_html(x) for x in xs]
    return (f'<div class="g"><h3>song {num} &ndash; PDF page {page}, measure {measure} '
            f'(the marked measure of the printed line is yellow)</h3>'
            f'<img src="{png}"><table>{"".join(rows)}</table><ul>{"".join(notes)}</ul></div>')


def build(pdf, xml_dir, out_dir, songs=None, skip_hyphen=True, kinds=('other-voice', 'other-onset')):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf)
    X.set_german_note_names(X.has_german_note_names(doc))
    by_num = {s.number: s for s in X.find_songs(doc)}
    body, total = [], 0
    files = sorted(Path(xml_dir).glob('*.musicxml'))
    if songs:
        files = [f for f in files if int(re.match(r'\d+', f.name).group()) in songs]
    for f in files:
        num = int(re.match(r'\d+', f.name).group())
        lines = {}
        found = [x for x in C.check_song(f, lines) if x['kind'] in kinds and not (skip_hyphen and x['hyphen'])]
        if not found:
            continue
        measures = X.build_song(doc, by_num[num], {}, [])[0]
        title = f.stem[4:].replace('_', ' ')
        body.append(f'<h2 id="s{num}">{num}. {html.escape(title)}</h2>')
        groups = {}
        for x in found:
            groups.setdefault((x['system'], x['measure']), []).append(x)
        for (system, measure), xs in groups.items():
            total += 1
            body.append(_group_html(doc, measures, out_dir, num, lines, system, measure, xs))
    page_html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Verse note check</title>
<style>body{{font:15px sans-serif;margin:16px;max-width:1100px}}
.g{{border-top:2px solid #999;margin-top:28px;padding-top:6px}}
img{{max-width:100%;border:1px solid #ccc}}
table{{border-collapse:collapse;margin:8px 0}} th{{text-align:left;padding:2px 10px 2px 0;white-space:nowrap}}
b.q{{background:#ffe08a;color:#900;padding:0 2px}} u.c{{text-decoration-color:#06c;text-decoration-thickness:2px}}
.k{{color:#777}}</style></head><body>
<h1>Verse note check ({total} questioned measures)</h1>
<p><b>bold</b> = questioned syllable, <u class="c">underlined</u> = the syllable it was compared with
(in another verse, in the same measure). Lyric rows stacked under each other belong to the same note.</p>
{''.join(body)}</body></html>"""
    (out_dir / 'index.html').write_text(page_html, encoding='utf-8')
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdf')
    ap.add_argument('xml_dir')
    ap.add_argument('out_dir')
    ap.add_argument('-s', '--songs', nargs='*', type=int)
    ap.add_argument('--all-kinds', action='store_true', help='keep findings with a hyphenated token too')
    a = ap.parse_args()
    n = build(a.pdf, a.xml_dir, a.out_dir, a.songs, skip_hyphen=not a.all_kinds)
    print(f'{n} measures -> {Path(a.out_dir) / "index.html"}')


if __name__ == '__main__':
    main()
