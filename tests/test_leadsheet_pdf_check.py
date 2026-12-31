"""leadsheet_pdf_check on synthetic PDFs (drawn with PyMuPDF) and a synthetic MusicXML; the media API is mocked."""
import json

import pymupdf
import pytest

import leadsheet_pdf_check as C

XML = """<?xml version="1.0"?>
<score-partwise><part id="P1">
<measure number="1">
<note><lyric number="1"><syllabic>begin</syllabic><text>tu</text></lyric><lyric number="2"><text>Je</text></lyric></note>
<note><lyric number="1"><syllabic>end</syllabic><text>dom.</text></lyric><lyric number="2"><text>Je</text></lyric></note>
<barline><ending number="1" type="start"/></barline>
</measure>
<measure number="2"><barline><ending number="2" type="start"/></barline>
<note><lyric number="1"><text>ősrégi</text></lyric></note></measure>
</part></score-partwise>
"""


def make_pdf(path, volta_numbers=('1.', '2.'), lyrics=('tu - dom.', 'Je'), hook=True, extra=()):
    doc = pymupdf.open()
    page = doc.new_page(width=510, height=708)
    for k in range(5):                                         # a staff (thin lines)
        page.draw_line((34, 100 + 4 * k), (476, 100 + 4 * k), width=0.37)
    for i, num in enumerate(volta_numbers):                    # the volta brackets: thicker, with a hook at the left end
        x0 = 100 + 150 * i
        page.draw_line((x0, 75), (x0 + 120, 75), width=0.62)
        if hook:
            page.draw_line((x0, 75), (x0, 85), width=0.62)
        page.insert_text((x0 + 2, 84), num, fontsize=9)
    page.draw_line((300, 140), (400, 140), width=0.62)         # a thick line without a hook: no volta
    for i, row in enumerate(lyrics):
        page.insert_text((40, 130 + 10 * i), row, fontsize=9)
    for x, y, text in extra:
        page.insert_text((x, y), text, fontsize=9)
    page.insert_text((40, 690), 'zzz 2018', fontsize=8)        # the footer is left out
    doc.save(path)


@pytest.fixture
def files(tmp_path):
    data, gen = tmp_path / 'data', tmp_path / 'gen'
    (gen / 'musicxml_lead_H').mkdir(parents=True)
    (gen / 'musicxml_lead_H' / '153_Adj.musicxml').write_text(XML, encoding='utf-8')
    C.pdf_path(data, 153, 'H').parent.mkdir(parents=True)
    make_pdf(C.pdf_path(data, 153, 'H'), extra=[(200, 160, 'ssrégi')])
    return data, gen


def test_pdf_facts_read_the_volta_brackets_and_the_text_rows(tmp_path):
    make_pdf(tmp_path / 'a.pdf', volta_numbers=('1.', '\x01'))
    facts = C.pdf_facts(tmp_path / 'a.pdf')
    assert facts['voltas'] == [[1], None]                     # a number the font gives no digits for is None
    assert facts['lines'] == ['tudom', 'je']
    assert 'zzz' not in ''.join(facts['lines'])
    make_pdf(tmp_path / 'b.pdf', hook=False)
    assert C.pdf_facts(tmp_path / 'b.pdf')['voltas'] == []


def test_xml_facts_join_the_syllables_and_keep_each_word_once(files):
    data, gen = files
    facts = C.xml_facts(next((gen / 'musicxml_lead_H').glob('*.musicxml')))
    assert facts == {'voltas': [[1], [2]], 'words': ['je', 'tudom', 'ősrégi']}   # in the order the words end


def test_found_lets_a_garbled_letter_of_the_pdf_match():
    assert C.found('tudom', 'xxtudomyy')
    assert not C.found('tudom', 'tudo')
    assert C.found('ősrégi', 'ssrégi')                        # a long ő printed as another letter (song 162)
    assert C.found('jó', 'j' + chr(0x185))                    # a misencoded letter of the U+0180 block
    assert not C.found('ab', 'xb')


def test_compare_reports_voltas_and_missing_words():
    pdf = {'voltas': [[1], None], 'lines': ['tu', 'je', 'dom']}
    assert C.compare(pdf, {'voltas': [[1], [2]], 'words': ['tudom', 'je']}) == []          # 'tu' + 'dom' two rows apart
    assert C.compare(pdf, {'voltas': [], 'words': ['je']}) == ['voltas: PDF [[1], None], MusicXML []']
    assert C.compare(pdf, {'voltas': [[2], [2]], 'words': ['je']}) == ['voltas: PDF [[1], None], MusicXML [[2], [2]]']
    assert C.compare(pdf, {'voltas': [[1], [3]], 'words': ['jo']}) == ["words not in the PDF: ['jo']"]


def test_check_compares_the_songs_that_have_both_files(files):
    data, gen = files
    assert C.check(data, gen, ['H', 'E'], [152, 153]) == {(153, 'H'): []}


class Response:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_asks_the_media_api_for_the_pdf_of_the_docid(tmp_path, monkeypatch, capsys):
    asked = []

    def urlopen(req, timeout=None):
        asked.append(req.full_url)
        if 'GETPUBMEDIALINKS' in req.full_url:
            pdfs = [] if 'langwritten=X' in req.full_url else [{'file': {'url': 'https://cdn.example/1014269_H.pdf'}}]
            return Response(json.dumps({'files': {'H': {'PDF': pdfs}, 'X': {'PDF': pdfs}}}).encode())
        return Response(b'%PDF-1.4')
    monkeypatch.setattr(C.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    got = C.download(tmp_path, [153], ['H', 'X'])
    assert got == [C.pdf_path(tmp_path, 153, 'H')]
    assert got[0].read_bytes() == b'%PDF-1.4'
    assert 'docid=1014269' in asked[0]
    assert '153 X: the media API lists no PDF' in capsys.readouterr().out
    assert C.download(tmp_path, [153], ['H']) == []          # already there: nothing is asked
    assert len(asked) == 3


def test_main_prints_the_result_and_fails_on_a_difference(files, monkeypatch, capsys):
    data, gen = files
    monkeypatch.setattr(C.config, 'load', lambda path=None: {'data_dir': str(data)})
    assert C.main(['--lang', 'H', '--songs', '153', '--gen', str(gen), '--no-download']) == 0
    assert '153 H: ok' in capsys.readouterr().out
    make_pdf(C.pdf_path(data, 153, 'H'), volta_numbers=('1.',))
    monkeypatch.setattr(C, 'download', lambda *a: [C.pdf_path(data, 153, 'H')])
    assert C.main(['--lang', 'H', '--songs', '153', '--gen', str(gen)]) == 1
    out = capsys.readouterr().out
    assert 'downloaded' in out
    assert 'voltas: PDF [[1]], MusicXML [[1], [2]]' in out
