"""The visual check of the lead sheets (songs 152-164): every system of the printed page with what tools/leadsheet.py read from it
drawn next to the notes, so that a wrong pitch, a wrong length, a missed tie, a lyric on the wrong note or a wrong chord can be
seen at a glance.

    python tools/leadsheet.py -o data/musicxml_lead_H --lang H --review data/leadsheet_review/H

The picture of a system is the SVG itself (every glyph outline and line) with
  * a dot on every head (green: a note, orange: a tied note, blue: a rest, purple: a slash) and a dashed red line at every bar line,
  * under the lyrics, a strip of what was read: the pitch (`F#4`), the length in quarter notes (`1/2`, `~` = tied to the next note),
    the syllables of the verses (`la|xy` = verse 1 | verse 2), the chord symbols, the capo / section texts, and the number and length of
    the measure (red `!` when it does not add up).
`index.html` of the folder lists every song with its log and all pictures.
"""
import html
import sys
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

import svg_lead  # noqa: E402
import svg_score as ss  # noqa: E402
import sjj_extract as sx  # noqa: E402

ABOVE = 14.0            # the picture starts this far above the top line (the chord rows are cut off, the chords are read in the strip)
LYRICS = 40.0           # ... and shows the lyric rows down to this far below the bottom line
STRIP = 34.0            # height of the strip under it
SCALE = 3.2             # pixels (x 100/72) per SVG unit
COLOURS = {'note': '#1a9641', 'tied': '#e08000', 'rest': '#2060d0', 'slash': '#8030c0'}


def outline(d, ox, oy):
    """A matplotlib path of a glyph outline (M, L, C, Z) placed at its origin."""
    verts, codes = [], []
    for c in ss.parse_path(d):
        if c[0] == 'M':
            verts.append((c[1][0] + ox, c[1][1] + oy))
            codes.append(MPath.MOVETO)
        elif c[0] == 'L':
            verts.append((c[1][0] + ox, c[1][1] + oy))
            codes.append(MPath.LINETO)
        elif c[0] == 'C':
            for q in c[1:]:
                verts.append((q[0] + ox, q[1] + oy))
                codes.append(MPath.CURVE4)
        elif verts:
            verts.append(verts[0])
            codes.append(MPath.CLOSEPOLY)
    return MPath(verts, codes)


def drawn_path(p):
    """A matplotlib path of a path of `svg_score.parse_svg`, or None."""
    verts, codes = [], []
    for c in p['cmds']:
        if c[0] == 'M':
            verts.append(c[1])
            codes.append(MPath.MOVETO)
        elif c[0] == 'L':
            verts.append(c[1])
            codes.append(MPath.LINETO)
        elif c[0] == 'C':
            for q in c[1:]:
                verts.append(q)
                codes.append(MPath.CURVE4)
        elif verts:
            verts.append(verts[0])
            codes.append(MPath.CLOSEPOLY)
    return MPath(verts, codes) if verts else None


def fraction(q):
    return str(q)


def note_name(e):
    return sx.m21_pitch_name(e.dia, e.alter).replace('-', 'b')


def _draw_page(ax, parsed, shapes, uses, y0, bottom):
    """The glyphs and the vector lines of the page that fall into the picture."""
    for h, x, y in uses:
        if y0 - 25 < y < bottom + LYRICS:
            ax.add_patch(PathPatch(outline(shapes[h], x, y), fc='k', ec='none', lw=0))
    for p in parsed['paths']:
        path = drawn_path(p)
        if path is None:
            continue
        ys = path.vertices[:, 1]
        if ys.max() < y0 or ys.min() > bottom + LYRICS:
            continue
        ax.add_patch(PathPatch(path, fc='k' if p['fill'] else 'none', ec='k' if p['stroke'] else 'none',
                               lw=max(p['width'], 0.1) * SCALE * 0.72))


def _event_kind(e):
    if e.kind == 'rest':
        return 'rest'
    if e.kind == 'slash':
        return 'slash'
    return 'tied' if (e.tie_start or e.tie_stop) else 'note'


def _draw_event(ax, e, full, base, font, event_length):
    kind = _event_kind(e)
    cx = e.x + (e.right - e.x) / 2
    ax.plot([cx], [e.y], marker='o', ms=SCALE * 0.9, color=COLOURS[kind], alpha=0.55, mec='none')
    ax.plot([cx, cx], [e.y, base], color=COLOURS[kind], lw=0.3, alpha=0.4)
    length = fraction(event_length(e, full)) + ('~' if e.tie_start else '')
    if e.kind == 'note':
        label = note_name(e)
    elif e.kind == 'rest':
        label = 'rest'
    else:
        label = '/'
    ax.text(cx, base + 1, label, fontsize=font, color=COLOURS[kind], ha='center', va='top')
    ax.text(cx, base + 5.5, length, fontsize=font * 0.9, color=COLOURS[kind], ha='center', va='top')
    if e.lyrics:
        sy = '|'.join(e.lyrics[v][0] for v in sorted(e.lyrics))
        ax.text(cx, base + 10.5, sy, fontsize=font * 0.9, color='#1030a0', ha='center', va='top')


def _draw_measure(ax, song, m, top, y1, base, font, bar_length, event_length):
    number = song.measures.index(m) + 1
    ax.plot([m.x0, m.x0], [top - 2, y1], color='#d03030', lw=0.5, ls=(0, (3, 3)))
    full = bar_length(m.ts_eff)
    ok = m.ok
    ax.text(m.x0 + 1, base + 25, f'm{number} {fraction(m.length)}' + ('' if ok else ' !'), fontsize=font,
            color='#d03030' if not ok else '#444', va='top')
    for x, text in m.chords:
        ax.text(x, base + 19, text, fontsize=font, color='#1a7a30', va='top')
    for x, text in m.texts:
        ax.text(x, base + 22.5, text, fontsize=font * 0.85, color='#996600', va='top')
    for e in m.events:
        _draw_event(ax, e, full, base, font, event_length)


def render_system(svg, song, index, out):
    """Writes the picture of system `index` (0-based, in print order of the systems that have measures) to `out` (png)."""
    from leadsheet import bar_length, event_length
    shapes, uses = svg_lead.read_shapes(svg)
    parsed = ss.parse_svg(svg)
    top, bottom, _, _ = song.bands[song.system_bands[index]]
    y0, y1 = top - ABOVE, bottom + LYRICS + STRIP
    width = parsed['size'][0]
    fig = plt.figure(figsize=(width * SCALE / 72, (y1 - y0) * SCALE / 72), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width)
    ax.set_ylim(y1, y0)
    ax.axis('off')
    _draw_page(ax, parsed, shapes, uses, y0, bottom)
    font = 2.4 * SCALE
    base = bottom + LYRICS + 4
    ms = [m for m in song.measures if m.system == song.system_bands[index]]
    ax.axhline(bottom + LYRICS + 1, color='#999', lw=0.5)
    for m in ms:
        _draw_measure(ax, song, m, top, y1, base, font, bar_length, event_length)
    fig.savefig(out)
    plt.close(fig)


def render_song(svg, song, folder):
    """Writes `sNN.png` for every system of the song into `folder`; returns the file names."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for i in range(len(song.system_bands)):
        name = f's{i + 1:02d}.png'
        render_system(svg, song, i, folder / name)
        names.append(name)
    return names


def write_index(folder, entries):
    """`index.html` of the review folder: entries = [(song, [png names])]."""
    folder = Path(folder)
    parts = ['<!doctype html><meta charset="utf-8"><title>Lead sheets: what was read</title>'
             '<style>body{font:14px sans-serif;margin:16px}img{max-width:100%;border:1px solid #ccc;margin:4px 0}'
             '.bad{color:#b00}pre{background:#f4f4f4;padding:6px}</style><h1>Lead sheets: what was read</h1>'
             '<p>Green: note, orange: tied, blue: rest, purple: slash; under the picture the pitch, the length in quarters, the '
             'syllables of the verses (verse 1 | verse 2), the chords and the measure (red = does not add up).</p>']
    for song, names in entries:
        bad = [i + 1 for i, m in enumerate(song.measures) if not m.ok]
        parts.append(f'<h2>{song.number}. {html.escape(song.title)} <small>{len(song.measures)} measures, {song.verses} verses'
                     + (f', <span class="bad">measures off: {bad}</span>' if bad else '') + '</small></h2>')
        if song.log:
            parts.append('<pre>' + html.escape('\n'.join(song.log)) + '</pre>')
        parts += [f'<div><img src="{song.number:03d}/{n}" loading="lazy"></div>' for n in names]
    (folder / 'index.html').write_text('\n'.join(parts), encoding='utf-8')
