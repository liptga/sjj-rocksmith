"""Mutation step 139: xml_facts, found, compare, check of leadsheet_pdf_check."""
import leadsheet_pdf_check as C


def _xml(folder, body, name='a.musicxml'):
    p = folder / name
    p.write_text('<score-partwise><part><measure>' + body + '</measure></part></score-partwise>', encoding='utf-8')
    return p


def _ly(num, syl, text=None):
    t = '' if text is None else '<text>' + text + '</text>'
    return '<lyric number="' + str(num) + '"><syllabic>' + syl + '</syllabic>' + t + '</lyric>'


def _note(*lyrics):
    return '<note>' + ''.join(lyrics) + '</note>'


def test_xml_facts_endings_and_filters(tmp_path):
    body = ('<barline><ending type="start"/></barline>'              # no number attribute: no numbers
            '<barline><ending number="1, 2" type="start"/></barline>'
            '<barline><ending number="3" type="stop"/></barline>'
            '<tie type="start"/>')                                   # other elements with type=start are not endings
    assert C.xml_facts(_xml(tmp_path, body))['voltas'] == [[], [1, 2]]


def test_xml_facts_words(tmp_path):
    body = ('<forward><lyric number="1"><syllabic>single</syllabic><text>zzz</text></lyric></forward>'  # not a note
            + _note(_ly(1, 'begin', 'ab'))
            + _note(_ly(1, 'middle', 'cd'))
            + _note(_ly(1, 'end', 'ef'))
            + _note(_ly(1, 'begin', 'lost'))                         # never ended: dropped at the next begin
            + _note(_ly(1, 'begin', 'gh'))
            + _note(_ly(1, 'end', 'ij'))
            + _note(_ly(2, 'end', 'kl'))                             # end without begin
            + _note(_ly(2, 'single', None))                          # no text element: no word
            + _note('<lyric number="2"><text>mn</text></lyric>')     # no syllabic: single
            + _note(_ly(1, 'single', 'ab')))
    w =C.xml_facts(_xml(tmp_path, body))['words']
    assert w == ['abcdef', 'ghij', 'kl', 'mn', 'ab']


def test_found_odd_letter_range():
    assert C.found('x', chr(0x180))
    assert C.found('x', chr(0x24f))
    assert not C.found('x', chr(0x250))
    assert not C.found('x', chr(0x17f))


def test_compare_join_window():
    j = C.JOIN_ROWS

    def miss(lines):
        return C.compare({'voltas': [], 'lines': lines}, {'voltas': [], 'words': ['ab']})
    assert miss(['xa', 'bz']) == []
    assert miss(['xa', 'zz', 'bz']) == []
    assert miss(['xa'] + ['zz'] * (j - 1) + ['bz']) == []          # the J-th next row still joins
    assert miss(['xa'] + ['zz'] * j + ['bz']) != []                # the (J+1)-th does not
    assert C.compare({'voltas': [], 'lines': ['ab', 'cd', 'ef']}, {'voltas': [], 'words': ['bc']}) == []
    assert C.compare({'voltas': [], 'lines': ['ab', 'cd', 'ef']}, {'voltas': [], 'words': ['dcb']}) != []


def test_check_needs_both(tmp_path, monkeypatch):
    data, gen = tmp_path / 'data', tmp_path / 'gen'
    (data / 'leadsheet_pdf').mkdir(parents=True)
    folder = gen / 'musicxml_lead_H'
    folder.mkdir(parents=True)
    (data / 'leadsheet_pdf' / '152_H.pdf').write_bytes(b'')          # PDF only
    _xml(folder, '', '153_x.musicxml')                               # MusicXML only
    monkeypatch.setattr(C, 'pdf_facts', lambda p: {'voltas': [], 'lines': []})
    assert C.check(data, gen, ['H'], [152, 153]) == {}
