"""The album cover of a package (sjj_rs.make_cover): short arrangement names, the fit of every name, the layout."""
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_rs as S  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402


def entry(key):
    return {'variant': key, 'tone': 'x'}


def test_label():
    assert S.cover_label('lead', 'lead') == 'default'
    assert S.cover_label('lead_expr', 'lead') == 'expr'
    assert S.cover_label('bass_melody_expr', 'bass') == 'melody expr'
    assert S.cover_label('rhythm_bassline_chords', 'rhythm') == 'bassline chords'


@pytest.mark.parametrize('u', [0.5, 1, 2, 4])               # pixels per unit: the 64, 128, 256 and 512 pictures
@pytest.mark.parametrize('width', [48.5, 43.5])               # the name space of the left column and of the right one (behind the "+")
def test_every_variant_name_fits_in_two_lines(width, u):
    """At the real pixel size (small glyphs get wider by the rounding of their advance) every name, at the largest
    size that works, needs at most two lines, none wider than the space."""
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    for key, v in VR.VARIANTS.items():
        size, lines = S.cover_name_lines(d, S.cover_label(key, v.instrument), width, u)
        assert len(lines) <= 2, (key, size)
        assert all(d.textlength(ln, font=S._cover_font('arialbd.ttf', size * u)) <= width * u for ln in lines), key


def test_cover_without_rows_and_with_rows(tmp_path):
    package = PK.default()['packages'][0]
    slots = {'lead': [entry('lead'), entry('lead_expr')], 'rhythm': [entry('rhythm_arp')],
             'bass': [entry('bass_melody'), entry('bass_boomchick')]}
    title = 'A very long title that needs three lines of text to be shown on the cover, even a fourth one maybe'
    plain, rows = tmp_path / 'a.png', tmp_path / 'b.png'
    S.make_cover(plain, 7, 'A short title', package)
    S.make_cover(rows, 104, title, package, slots)
    assert sorted(f.name for f in tmp_path.iterdir()) == ['a.png', 'b.png', 'b128.dds', 'b256.dds', 'b64.dds']
    for path, size in ((plain, 512), (rows, 512)):
        assert Image.open(path).size == (size, size)
    for size in (64, 128, 256):                          # every DDS is drawn at its own size
        assert Image.open(tmp_path / f'b{size}.dds').size == (size, size)
    assert (tmp_path / 'b128.dds').stat().st_size > 128 * 128 * 3        # the 128 one is not compressed
    assert (tmp_path / 'b256.dds').stat().st_size < 256 * 256            # DXT1: half a byte per pixel
    before = rows.stat().st_mtime_ns
    S.make_cover(rows, 104, title, package, slots)
    assert rows.stat().st_mtime_ns == before             # unchanged image: the file is not rewritten


def test_write_covers_removes_the_files_of_dropped_packages(tmp_path):
    package = dict(PK.default()['packages'][0], folder='')
    slots = {'lead': [entry('lead')], 'rhythm': [entry('rhythm')], 'bass': [entry('bass')]}
    S._write_covers(tmp_path, 5, 'Title', [(package, slots)])
    for name in ('005_cover_old.png', '005_cover_old64.dds'):
        (tmp_path / name).write_bytes(b'x')
    S._write_covers(tmp_path, 5, 'Title', [(package, slots)])
    assert sorted(f.name for f in tmp_path.iterdir()) == ['005_cover.png', '005_cover128.dds', '005_cover256.dds',
                                                           '005_cover64.dds']


# ---- the picture itself: whatever arrangements the registry gets later, the cover must still be drawable ---------------

BG, FG, FG2 = (10, 20, 30), (250, 250, 250), (200, 200, 200)
LONG_TITLE = 'Jehova, te vagy a mi Istenünk és a mi oltalmunk örökké és mindörökké, ámen'     # needs three lines


def drawn(size, slots, title='Short title', number=133):
    return S.render_cover(size, number, title, (BG, FG, FG2), slots)


def blank_rows(img, y0, y1):
    """Whether some pixel row y0 <= y < y1 (units of a 128 picture, scaled) holds nothing but the background."""
    u = img.width / 128
    return any(all(img.getpixel((x, y)) == BG for x in range(img.width)) for y in range(int(y0 * u), int(y1 * u)))


def test_labels_are_unique_within_an_instrument():
    """Two arrangements of one instrument with the same short name could not be told apart on the cover."""
    for inst in VR.INSTRUMENTS:
        labels = [S.cover_label(k, inst) for k in VR.of(inst)]
        assert len(labels) == len(set(labels)), [x for x in labels if labels.count(x) > 1]


@pytest.mark.parametrize('size', [64, 128, 256])
def test_nothing_touches_the_edge_whatever_the_variant(size):
    """Every variant, as main and as bonus of its row (both columns, the longest title and a three-digit number), leaves
    a one-unit frame of the picture empty."""
    margin = max(1, size // 128)
    for inst in VR.INSTRUMENTS:
        for key in VR.of(inst):
            slots = {i: [entry(next(iter(VR.of(i))))] for i in VR.INSTRUMENTS}
            slots[inst] = [entry(key), entry(key)]
            img = drawn(size, slots, LONG_TITLE)
            for x in range(size):
                for y in range(size):
                    if min(x, y, size - 1 - x, size - 1 - y) < margin:
                        assert img.getpixel((x, y)) == BG, (key, size, (x, y))


def test_rows_and_title_do_not_run_into_each_other():
    """With a two-line name in every row, and a three-line title, a blank pixel row stays between title and rule, rule
    and first row, and between the rows."""
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    two_line = {inst: next((k for k in VR.of(inst) if len(S.cover_name_lines(d, S.cover_label(k, inst), 43.5)[1]) == 2),
                           None) for inst in VR.INSTRUMENTS}
    slots = {inst: [entry(k or next(iter(VR.of(inst)))), entry(k or next(iter(VR.of(inst))))]
             for inst, k in two_line.items()}
    for size in (128, 256):
        img = drawn(size, slots, LONG_TITLE)
        assert blank_rows(img, 52, 58), 'title and rule'
        assert blank_rows(img, 59, 62), 'rule and the first row'
        assert blank_rows(img, 82, 85), 'lead and rhythm rows'
        assert blank_rows(img, 103, 106), 'rhythm and bass rows'


def test_write_covers_draws_only_new_and_changed_covers(tmp_path, monkeypatch):
    first, second = PK.default()['packages'][:2]
    slots = {'lead': [], 'rhythm': [], 'bass': []}
    keys = S._write_covers(tmp_path, 5, 'Title', [(first, slots)])
    drawn = []
    real = S.make_cover
    monkeypatch.setattr(S, 'make_cover', lambda path, *a: drawn.append(path.name) or real(path, *a))
    names = [S.AR.package_file(5, 'cover', p['folder'], 'png') for p in (first, second)]
    assert list(keys) == names[:1]
    both = S._write_covers(tmp_path, 5, 'Title', [(first, slots), (second, slots)], keys)
    assert drawn == names[1:]                                            # the first one is there already
    assert set(both) == set(names)
    S._write_covers(tmp_path, 5, 'Title', [(dict(first, rgb=[1, 2, 3]), slots), (second, slots)], both)
    assert drawn == [names[1], names[0]]                                 # another colour
    (tmp_path / names[1]).with_name(names[1].replace('.png', '128.dds')).unlink()
    S._write_covers(tmp_path, 5, 'Title', [(first, slots), (second, slots)], both)
    assert drawn[2:] == [names[1]]                                       # a missing file
    S._write_covers(tmp_path, 5, 'Title', [(first, slots), (second, slots)])
    assert drawn[3:] == names                                            # a full run draws everything
