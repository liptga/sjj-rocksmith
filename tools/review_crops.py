"""Crop measures from the songbook PDF next to a text dump of what the extracted MusicXML holds there,
for checking the extraction by eye.

    python tools/review_crops.py data/sjjls_E.pdf data/musicxml_E out.png 12:4,8 16:17
        (song:measure[,measure...] ...; the image stacks one crop per measure, the dump goes to stdout)
"""
import sys
from pathlib import Path

import pymupdf
from music21 import chord, converter, harmony, note, stream
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import sjj_extract as X


def _voice_events(v):
    evs = []
    for el in v.getElementsByClass((note.Note, chord.Chord, note.Rest)):
        if isinstance(el, note.Rest):
            if el.style.hideObjectOnPrint:
                continue
            s = 'rest'
        else:
            s = '+'.join(p.nameWithOctave for p in el.pitches)
        evs.append(f'{s}({el.quarterLength:g}@{el.offset:g})')
    return evs


def _crop_tile(doc, m, label):
    pg = doc[m.page - 1]
    # the printed measure plus the chord line above it and a little context on both sides
    clip = pymupdf.Rect(max(0, m.x0 - 40), m.ybox[0] - 22, min(pg.rect.width, m.x1 + 25), m.ybox[1] + 4)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    ImageDraw.Draw(im).rectangle([0, 0, 90, 12], fill='yellow')
    ImageDraw.Draw(im).text((2, 0), label, fill='black')
    return im


def dump(fn, mnum):
    sc = converter.parse(str(fn))
    lines = []
    for name, part in zip(('RH', 'LH'), sc.parts):
        m = part.getElementsByClass(stream.Measure)[mnum - 1]
        for cs in m.getElementsByClass(harmony.ChordSymbol):
            lines.append(f'  {name} chord @{cs.offset}: {cs.figure}')
        for vi, v in enumerate(list(m.getElementsByClass(stream.Voice)) or [m], 1):
            evs = _voice_events(v)
            lines.append(f'  {name} v{vi}: ' + ' '.join(evs))
    return '\n'.join(lines)


def main():
    pdf, xmldir, out = sys.argv[1:4]
    X.set_german_note_names(X.has_german_note_names(pymupdf.open(pdf)))
    doc = pymupdf.open(pdf)
    songs = {s.number: s for s in X.find_songs(doc)}
    tiles, cache = [], {}
    for arg in sys.argv[4:]:
        num, ms_ = arg.split(':')
        num = int(num)
        if num not in cache:
            cache[num] = X.build_song(doc, songs[num], {}, [])[0]
        fn = next(Path(xmldir).glob(f'{num:03d}_*.musicxml'))
        for mi in (int(x) for x in ms_.split(',')):
            m = cache[num][mi - 1]
            im = _crop_tile(doc, m, f'{num}:m{mi}')
            tiles.append(im)
            print(f'== {num}:m{mi} (page {m.page})\n{dump(fn, mi)}')
    W = max(t.width for t in tiles)
    img = Image.new('RGB', (W, sum(t.height for t in tiles)), 'white')
    y = 0
    for t in tiles:
        img.paste(t, (0, y))
        y += t.height
    img.save(out)


if __name__ == '__main__':
    main()
