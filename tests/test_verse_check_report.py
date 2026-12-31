"""tools/verse_check_report.py: the HTML pieces, the PDF crop on a tiny PDF, and the report with stubbed inputs."""
import sys
import sjjpdf.text
from types import SimpleNamespace

import pymupdf
import pytest
from PIL import Image

import verse_check_report as V


def test_pitch_name():
    assert V.pitch_name(60) == 'C4'
    assert V.pitch_name(61) == 'C#4'
    assert V.pitch_name(71) == 'B4'
    assert V.pitch_name(None) == '?'


def test_lyric_line_html_marks_the_questioned_and_the_compared_syllables():
    words = [((1, '2', 0.0, 1), 'a<b'), ((1, '2', 1.0, 1), 'te-'), ((1, '2', 2.0, 1), 'ke')]
    out = V.lyric_line_html(words, {(1, '2', 0.0, 1)}, {(1, '2', 1.0, 1)})
    assert out == '<b class="q">a&lt;b</b> <u class="c">te-</u> ke'


@pytest.fixture
def tiny_pdf():
    doc = pymupdf.open()
    doc.new_page(width=300, height=200)
    return doc


def measure(x0, x1, y0=40, y1=120, page=1):
    return SimpleNamespace(x0=x0, x1=x1, ybox=(y0, y1), page=page)


def test_system_crop_renders_the_system_and_shades_the_measure(tiny_pdf, tmp_path):
    ms = [measure(50, 120), measure(120, 200), measure(50, 200, y0=150, y1=190)]
    out = tmp_path / 'crop.png'
    assert V.system_crop(tiny_pdf, ms, 2, out) == 1
    im = Image.open(out)
    assert im.width > 100
    assert im.height > 100
    shaded = im.getpixel((int(0.6 * im.width), im.height // 2))
    assert shaded != (255, 255, 255)                                   # the yellow shade of measure 2


def test_build_writes_the_report_for_a_finding(tmp_path, monkeypatch, tiny_pdf):
    xml = tmp_path / 'xml'
    xml.mkdir()
    (xml / '007_Dal.musicxml').write_text('<x/>')
    (xml / '008_Mas.musicxml').write_text('<x/>')
    finding = {'measure': '2', 'system': 1, 'verse': 1, 'ref_verse': 2, 'onset': 1.0, 'voice': 2, 'pitch': 57,
               'text': 'szo', 'kind': 'other-voice', 'hyphen': False, 'near': [(1.5, 1, 'x')]}

    def fake_check(path, lines):
        if path.name.startswith('007'):
            lines[(1, 1)] = [('2', 1.0, 2, 'szo')]
            lines[(1, 2)] = [('2', 1.5, 1, 'x')]
            return [finding, dict(finding, hyphen=True)]
        return []
    monkeypatch.setattr(V.C, 'check_song', fake_check)
    monkeypatch.setattr(V.pymupdf, 'open', lambda p: tiny_pdf)
    monkeypatch.setattr(V.X, 'has_german_note_names', lambda doc: False)
    monkeypatch.setattr(V.X, 'find_songs', lambda doc: [SimpleNamespace(number=7), SimpleNamespace(number=8)])
    monkeypatch.setattr(V.X, 'build_song', lambda doc, s, a, b: ([measure(50, 120), measure(120, 200)],))
    out = tmp_path / 'out'
    assert V.build('x.pdf', xml, out) == 1                          # the hyphen finding is skipped
    html = (out / 'index.html').read_text(encoding='utf-8')
    assert '7. Dal' in html
    assert '<b class="q">szo</b>' in html
    assert '[other-voice]' in html
    assert 'voice 2' in html
    assert (out / '007_m002.png').exists()
    assert V.build('x.pdf', xml, out, songs=[8]) == 0


def test_main_prints_the_summary(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(V, 'build', lambda *a, **k: 3)
    monkeypatch.setattr(sys, 'argv', ['verse_check_report.py', 'a.pdf', 'xml', str(tmp_path), '-s', '1', '--all-kinds'])
    V.main()
    assert '3 measures' in capsys.readouterr().out


class RecPage:
    """A real page that records how it was rendered."""

    def __init__(self, page, tag, log):
        self._page, self.tag, self.log = page, tag, log
        self.rect = page.rect

    def get_pixmap(self, **kw):
        self.log.append((self.tag, kw))
        return self._page.get_pixmap(**kw)


def rec_doc(log):
    d = pymupdf.open()
    d.new_page(width=400, height=300)
    d.new_page(width=300, height=200)
    return [RecPage(d[0], 'p1', log), RecPage(d[1], 'p2', log)]


def test_system_crop_clip_picks_the_measures_of_the_system_only(tmp_path):
    log = []
    ms = [measure(54, 96, y0=50, y1=130, page=2), measure(96, 144, y0=48, y1=100, page=2),
          measure(200, 290, y0=52, y1=100, page=2),          # 4 pt lower: another system
          measure(280, 299, y0=48, y1=100, page=1),          # same height but another page
          measure(10, 20, y0=150, y1=190, page=2)]           # same page, far below
    assert V.system_crop(rec_doc(log), ms, 2, tmp_path / 'c.png') == 2
    tag, kw = log[0]
    assert tag == 'p2'
    assert kw['dpi'] == V.DPI
    assert kw['clip'] == pymupdf.Rect(24, 26, 164, 122)


def test_system_crop_clip_is_limited_to_the_page(tmp_path):
    log = []
    ms = [measure(10, 295, y0=30, y1=250, page=2)]
    V.system_crop(rec_doc(log), ms, 1, tmp_path / 'c.png')
    assert log[0][1]['clip'] == pymupdf.Rect(0, 8, 300, 200)


def test_system_crop_shade_pixels(tmp_path):
    ms = [measure(54, 96, y0=50, y1=130, page=2), measure(96, 144, y0=48, y1=100, page=2)]
    out = tmp_path / 'c.png'
    V.system_crop(rec_doc([]), ms, 2, out)
    im = Image.open(out)
    assert im.mode == 'RGB'
    assert im.getpixel((10, 50)) == (255, 255, 255)               # outside the measure: untouched
    assert im.getpixel((285, 50)) == (255, 255, 255)
    for px in [(150, 50), (151, 50), (200, 0), (249, 50), (250, 50)]:
        assert im.getpixel(px) == (220, 140, 0)                  # 2 px outline, from the very top
    assert im.getpixel((152, 50)) != (220, 140, 0)
    r, g, b = im.getpixel((200, 50))                              # translucent yellow over white
    assert (r, g, b) == (255, 247, 200)
    assert im.getpixel((149, 50)) == (255, 255, 255)


def test_system_crop_fill_is_exactly_yellow_at_alpha_55_over_a_coloured_page(tmp_path):
    d = pymupdf.open()
    pg = d.new_page(width=300, height=200)
    pg.draw_rect(pg.rect, color=None, fill=(0, 0, 3 / 255))           # background pixel (0, 0, 3)
    ms = [measure(54, 96, y0=50, y1=130), measure(96, 144, y0=48, y1=100)]
    out = tmp_path / 'c.png'
    V.system_crop(d, ms, 2, out)
    im = Image.open(out)
    assert im.getpixel((10, 50)) == (0, 0, 3)
    assert im.getpixel((200, 50)) == (55, 47, 2)                     # (0,0,3) under (255,220,0) at 55/255


def test_build_pins_arguments_and_exact_html(tmp_path, monkeypatch):
    xml = tmp_path / 'xml'
    xml.mkdir()
    for n in ('006_Empty', '007_Dal_Mas', '008_Other'):
        (xml / f'{n}.musicxml').write_text('<x/>')
    base = {'measure': '1', 'system': 1, 'verse': 1, 'ref_verse': 2, 'onset': 1.0, 'voice': 1, 'pitch': 57,
            'text': 'szo', 'kind': 'other-voice', 'hyphen': False, 'near': [(1.5, 1, 'x'), (2.0, 2, 'y')]}
    found = [base, dict(base, kind='other-onset', near=[]), dict(base, kind='unlisted'),
             dict(base, hyphen=True), dict(base, measure='2')]

    def fake_check(path, lines):
        if not path.name.startswith('007'):
            return []
        lines[(1, 1)] = [('1', 1.0, 1, 'szo')]
        lines[(1, 2)] = [('1', 1.5, 1, 'x')]
        lines[(2, 3)] = [('9', 1.0, 1, 'other system')]
        return found
    calls = {'open': [], 'build_song': [], 'crop': [], 'write': []}
    doc, song = object(), SimpleNamespace(number=7)

    def fake_crop(d, measures, mnum, out_png):
        calls['crop'].append((d, mnum, out_png))
        return 3
    real_write = V.Path.write_text

    def spy_write(self, data, *a, **kw):
        calls['write'].append(kw.get('encoding'))
        return real_write(self, data, *a, **kw)
    monkeypatch.setattr(V.Path, 'write_text', spy_write)
    monkeypatch.setattr(V.C, 'check_song', fake_check)
    monkeypatch.setattr(V.pymupdf, 'open', lambda p: calls['open'].append(p) or doc)
    sentinel = object()
    # build() sets the module-wide flag: restored after the test, or every later chord test reads German names
    monkeypatch.setattr(sjjpdf.text, 'GERMAN_NOTE_NAMES', False)
    monkeypatch.setattr(V.X, 'has_german_note_names', lambda d: sentinel if d is doc else None)
    monkeypatch.setattr(V.X, 'find_songs', lambda d: [song] if d is doc else [])
    monkeypatch.setattr(V.X, 'build_song', lambda *a: calls['build_song'].append(a) or ([],))
    monkeypatch.setattr(V, 'system_crop', fake_crop)
    out = tmp_path / 'a' / 'b' / 'out'
    assert V.build('x.pdf', xml, out) == 2                 # two measures; hyphen + unlisted kinds dropped
    assert calls['open'] == ['x.pdf']
    assert sjjpdf.text.GERMAN_NOTE_NAMES is sentinel
    assert calls['build_song'] == [(doc, song, {}, [])]    # only the song with findings
    assert [(c[0], c[1], c[2].name) for c in calls['crop']] == [
        (doc, 1, '007_m001.png'), (doc, 2, '007_m002.png')]
    assert calls['write'] == ['utf-8']
    h = (out / 'index.html').read_text(encoding='utf-8')
    assert '(2 questioned measures)' in h
    assert '<h2 id="s7">7. Dal Mas</h2><div class="g">' in h
    assert '</div><div class="g"><h3>song 7 &ndash; PDF page 3, measure 2' in h
    assert '<img src="007_m001.png"><table><tr><th>verse 1</th><td><b class="q">szo</b></td></tr><tr><th>verse 2</th>' \
           '<td><u class="c">x</u></td></tr></table><ul><li>' in h
    assert ('<li>verse 1 <b class="q">szo</b> (quarter 1, voice 1, A3) &harr; nearby in verse 2: '
            '<u class="c">x</u> (quarter 1.5), <u class="c">y</u> (quarter 2, voice 2) '
            '<span class="k">[other-voice]</span></li><li>verse 1 <b class="q">szo</b> (quarter 1, voice 1, A3) '
            '&harr; nearby in verse 2: - <span class="k">[other-onset]</span></li></ul></div>') in h
    assert 'XX' not in h
    assert 'other system' not in h
    assert '[unlisted]' not in h
    assert h.count('<li>') == 3
    # hyphenated findings are kept on request
    assert V.build('x.pdf', xml, out, skip_hyphen=False) == 2
    assert (out / 'index.html').read_text(encoding='utf-8').count('<li>') == 4


def run_main(monkeypatch, argv):
    calls = []
    monkeypatch.setattr(V, 'build', lambda *a, **k: calls.append((a, k)) or 5)
    monkeypatch.setattr(sys, 'argv', ['verse_check_report.py'] + argv)
    V.main()
    return calls


def test_main_passes_every_argument_to_build(monkeypatch, capsys):
    calls = run_main(monkeypatch, ['a.pdf', 'xmls', 'outd', '-s', '3', '12'])
    assert calls == [(('a.pdf', 'xmls', 'outd', [3, 12]), {'skip_hyphen': True})]
    out = capsys.readouterr().out.strip()
    assert out == '5 measures -> ' + str(V.Path('outd') / 'index.html')


def test_main_songs_default_none_empty_and_all_kinds(monkeypatch):
    calls = run_main(monkeypatch, ['a.pdf', 'x', 'o'])
    assert calls[0][0][3] is None
    assert calls[0][1] == {'skip_hyphen': True}
    calls = run_main(monkeypatch, ['a.pdf', 'x', 'o', '-s', '--all-kinds'])
    assert calls[0][0][3] == []
    assert calls[0][1] == {'skip_hyphen': False}


def test_main_help_shows_the_module_doc_and_option_help(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['verse_check_report.py', '--help'])
    with pytest.raises(SystemExit):
        V.main()
    out = capsys.readouterr().out
    flat = ' '.join(out.split())
    assert '--all-kinds keep findings with a hyphenated token too' in flat
    assert 'too XX' not in flat
    assert 'XXkeep' not in flat
    # RawDescriptionHelpFormatter keeps the doc's line breaks
    doc_lines = [ln.strip() for ln in V.__doc__.strip().splitlines() if ln.strip()]
    assert all(ln in out for ln in doc_lines[:3])
