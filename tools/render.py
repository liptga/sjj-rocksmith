"""Render a MusicXML file to PNG pages with Verovio (for checking the extraction by eye).

    python tools/render.py song.musicxml out_prefix     # writes out_prefix_1.png ... (first 4 pages)
"""
import re
import sys

import pymupdf
import verovio

src, out = sys.argv[1], sys.argv[2]
tk = verovio.toolkit()
tk.setOptions({'pageWidth': 2100, 'pageHeight': 2970, 'scale': 45, 'adjustPageHeight': True,
               'breaks': 'auto', 'footer': 'none', 'header': 'auto'})
tk.loadFile(src)
n = tk.getPageCount()
for p in range(1, min(n, 4) + 1):
    svg = tk.renderToSVG(p)
    # MuPDF draws Verovio's nested <svg> only when it has an explicit size
    w, h = re.search(r'width="(\d+)px" height="(\d+)px"', svg).groups()
    svg = svg.replace('<svg class="definition-scale"', f'<svg width="{w}" height="{h}" class="definition-scale"', 1)
    page = pymupdf.open(stream=svg.encode(), filetype='svg')[0]
    page.get_pixmap(matrix=pymupdf.Matrix(1200 / page.rect.width, 1200 / page.rect.width), alpha=False).save(
        f'{out}_{p}.png')
print(n, 'pages')
