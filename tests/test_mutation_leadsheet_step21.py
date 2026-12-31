"""Mutation step 21: attach_text of leadsheet.py (lyrics, chord rows, capo/volta texts, direction labels), with the SVG readers stubbed."""
import leadsheet as LS

BANDS = [(100, 140), (300, 340)]


def _rig(monkeypatch, lyric=(), chords=(), voltas=None, dirs=(), notes0=(10, 50, 110, 210), notes1=(295,), german=False):
    """System 0: three measures (0-100, 100-200, 200-300) with notes at notes0; system 1: one measure (0-300) with notes1."""
    song = LS.Song(7, 't', 's')
    song.german = german
    ms0 = [LS.Measure(0, 100, 0), LS.Measure(100, 200, 0), LS.Measure(200, 300, 0)]
    for x in notes0:
        ms0[min(int(x // 100), 2)].events.append(LS.Ev('note', x, 0, 'n', 5))
    ms1 = [LS.Measure(0, 300, 1)]
    for x in notes1:
        ms1[0].events.append(LS.Ev('note', x, 0, 'n', 10))
    ms0[0].events.append(LS.Ev('rest', 5, 0, 'r'))       # not a note: never gets a syllable
    systems = [(ms0, {'hbars': 'v0'}, BANDS[0]), (ms1, {'hbars': 'v1'}, BANDS[1])]
    voltas = voltas or {}
    monkeypatch.setattr(LS, 'lyric_lines', lambda gl, bands: list(lyric))
    monkeypatch.setattr(LS, 'direction_rows', lambda gl, bands, labels: list(dirs))
    monkeypatch.setattr(LS, 'volta_marks', lambda gl, hbars: voltas.get(hbars, []))
    LS.attach_text(song, systems, BANDS, None, list(chords), [])
    return song, ms0, ms1


def _notes(ms):
    return [e for m in ms for e in m.events if e.kind == 'note']


def test_lyric_syllable_kinds_and_row_assignment(monkeypatch):
    syls = [('a', 8, 13, True), ('b', 48, 53, True), ('c', 108, 113, False), ('d', 208, 213, False)]
    song, ms0, ms1 = _rig(monkeypatch, lyric=[(150, syls)])
    assert [n.lyrics for n in _notes(ms0)] == [{1: ('a', 'begin')}, {1: ('b', 'middle')}, {1: ('c', 'end')}, {1: ('d', 'single')}]
    assert _notes(ms1)[0].lyrics == {}
    assert song.verses == 1
    assert song.log == []
    # a row just below the bottom of the first staff stays with the first system; a row at the bottom of the second one too
    song, ms0, ms1 = _rig(monkeypatch, lyric=[(340, [('a', 8, 13, False)])])
    assert _notes(ms0)[0].lyrics == {1: ('a', 'single')}
    assert _notes(ms1)[0].lyrics == {}
    song, ms0, ms1 = _rig(monkeypatch, lyric=[(341, [('a', 293, 303, False)])])
    assert _notes(ms1)[0].lyrics == {1: ('a', 'single')}
    assert _notes(ms0)[0].lyrics == {}
    # no lyric rows: no verses
    song, ms0, ms1 = _rig(monkeypatch)
    assert song.verses == 0


def test_too_many_syllables_logged_and_next_row_still_placed(monkeypatch):
    xs = [8, 48, 108, 208, 250]
    long_row = [(c, x, x + 5, False) for c, x in zip('abcde', xs)]
    short_row = long_row[:4]
    song, ms0, ms1 = _rig(monkeypatch, lyric=[(150, long_row), (160, short_row)])
    assert song.log == ['song 7: system 1 row at y=150: 5 syllables for 4 notes']
    assert song.verses == 2
    assert [n.lyrics for n in _notes(ms0)][0] == {2: ('a', 'single')}
    assert _notes(ms0)[3].lyrics == {2: ('d', 'single')}


def _far(monkeypatch, syl):
    song, ms0, ms1 = _rig(monkeypatch, lyric=[(350.6, [syl])])
    assert _notes(ms1)[0].lyrics == {1: (syl[0], 'single')}
    return song.log


def test_far_syllable_distance_uses_nearer_of_middle_and_left_edge(monkeypatch):
    # note 295..305 (middle 300)
    assert _far(monkeypatch, ('a', 270, 330, False)) == []          # middles agree, left edge far
    assert _far(monkeypatch, ('a', 295, 395, False)) == []          # left edges agree, middles far
    assert _far(monkeypatch, ('a', 283, 293, False)) == []          # exactly FAR_SYLLABLE away: not logged
    assert _far(monkeypatch, ('a', 240, 260, False)) == ["song 7: system 2 row at y=351: 'a' is 50 away from its note"]
    assert _far(monkeypatch, ('a', 282, 292, False)) == ["song 7: system 2 row at y=351: 'a' is 13 away from its note"]


def test_chord_rows_go_to_the_system_below_their_y(monkeypatch):
    rows = [(80, [('C', 10)], ''), (100, [('D', 20)], ''), (120, [('E', 30)], ''), (400, [('F', 40)], '')]
    song, ms0, ms1 = _rig(monkeypatch, chords=rows)
    assert ms0[0].chords == [(10, 'C')]
    assert ms0[0].texts == []
    assert ms1[0].texts == [(20, 'shape D')]
    assert ms1[0].chords == [(30, 'E')]
    assert all(not m.chords and not m.texts for m in ms0[1:])


def test_chord_symbols_measure_choice_shapes_and_german(monkeypatch):
    rows = [(60, [('C', 10), ('H', 150)], 'Kápó a 3. érintőn'), (80, [('G', 20), ('Am', 99), ('H7', 98), ('Dm', -1), ('Em', 500)], '')]
    song, ms0, ms1 = _rig(monkeypatch, chords=rows, german=True)
    m0, m1, m2 = ms0
    assert m0.texts == [(10, 'shape C'), (9, 'Capo 3')]
    assert m1.texts == [(150, 'shape B')]
    assert m0.chords == [(20, 'G'), (98, 'B7'), (-1, 'Dm')]    # x + 1 inside [x0, x1)
    assert m1.chords == [(99, 'Am')]
    assert m2.chords == [(500, 'Em')]                           # beyond the last measure: the last one
    assert m2.texts == []


def test_chord_row_words_capo_text_and_volta_numbers(monkeypatch):
    # the capo text goes to the measure of the first symbol (x - 1), the number is cut out of the words, no number: the words
    song, ms0, ms1 = _rig(monkeypatch, chords=[(60, [('C', 150), ('G', 10)], 'Kápó'), (80, [('D', 30)], '')])
    assert ms0[1].texts == [(150, 'shape C'), (149, 'Kápó')]
    assert ms0[0].texts == [(10, 'shape G')]
    assert ms0[0].chords == [(30, 'D')]
    song, ms0, ms1 = _rig(monkeypatch, chords=[(60, [('C', 150), ('G', 10)], 'Capo fret 3')])
    assert (149, 'Capo 3') in ms0[1].texts
    assert (149, 'Capo 3') not in ms0[0].texts
    # a volta number in the row (also with a stray space) is not a capo text; an empty words string adds nothing
    for words in ('2.', '1 .', '1. 2.'):
        song, ms0, ms1 = _rig(monkeypatch, chords=[(80, [('D', 30)], words)])
        assert ms0[0].texts == []
        assert ms0[0].chords == [(30, 'D')]


def test_volta_goes_to_the_measure_at_x0_plus_two(monkeypatch):
    song, ms0, ms1 = _rig(monkeypatch, voltas={'v0': [([1], 96, 150), ([2], 100, 250)], 'v1': [([3], 0, 40)]})
    assert ms0[0].volta == ([1], 150)
    assert ms0[1].volta == ([2], 250)
    assert ms0[2].volta is None
    assert ms1[0].volta == ([3], 40)


def test_direction_labels_to_their_system(monkeypatch):
    song, ms0, ms1 = _rig(monkeypatch, dirs=[(1, 5, 'Refrén'), (0, 150, 'Vers'), (7, 5, 'lost')])
    assert ms1[0].texts == [(5, 'Refrén')]
    assert ms0[1].texts == [(150, 'Vers')]
    assert ms0[0].texts == []
    assert ms0[2].texts == []
