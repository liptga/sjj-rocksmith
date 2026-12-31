"""leadsheet (songs 152-164: one-staff lead sheets from the jwpub SVGs) on a synthetic song: every glyph is a rectangle of its own
size, and the dictionary that stands for the glyph catalogue maps its hash to the character, the font and the box."""
import types
from fractions import Fraction as Fr

import pytest

import leadsheet as LS
import svg_lead
import svg_score as V
from music21 import converter, expressions, harmony, note, spanner, stream
from test_svg_lead import LINES, square

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
TOP, BOTTOM, SP = 100.0, 116.0, 4.0           # the first staff; the second one is 100 lower
HEAD = [0.0, -2.08, 5.42, 2.06]


def head_y(dia, top=TOP):
    return top + 16 - (dia - 30) * SP / 2


class Sheet:
    """Builds the SVG and the catalogue entries of a synthetic lead sheet."""

    def __init__(self):
        self.glyphs, self.paths, self.dic, self.css = [], [], {}, {}

    def glyph(self, ch, x, y, kind='music', font='Carlito', box=None, ext=None):
        box = box or [0.0, -3.0, 4.0 + 0.01 * ord(ch), 0.0]
        d = square(box[0], box[1], box[2], box[3] + 0.0001 * (len(self.glyphs) + 1))      # one outline per glyph use
        h = V.shape_hash(d)
        self.dic[h] = {'kind': kind, 'char': ch, 'font': font, 'size': 9.0, 'box': box, 'ext': ext or 6.0, 'src': 'x'}
        self.glyphs.append((d, x, y))

    def text(self, s, x, y, step=4.5, **kw):
        for i, ch in enumerate(s):
            self.glyph(ch, x + i * step, y, kind='text', **kw)

    def vline(self, x, y0, y1, w):
        self.paths.append(f'<path d="M{x},{y0}L{x},{y1}" style="fill:none;stroke:#000;stroke-width:{w}"/>')

    def hline(self, y, x0, x1):
        self.paths.append(f'<path d="M{x0},{y}L{x1},{y}" style="fill:none;stroke:#000;stroke-width:.4"/>')

    def beam(self, x0, x1, y, thick=2.0):
        self.paths.append(f'<path d="M{x0},{y + thick / 2}L{x1},{y + thick / 2}L{x1},{y - thick / 2}L{x0},{y - thick / 2}Z" style="fill:#000"/>')

    def curve(self, x0, y0, x1, y1):
        mx = (x0 + x1) / 2
        self.paths.append(f'<path d="M{x0},{y0}C{mx},{y0 + 3} {mx},{y1 + 3} {x1},{y1}C{mx},{y1 + 4} {mx},{y0 + 4} {x0},{y0}Z" '
                          f'style="fill:#000;stroke:#000;stroke-width:.1"/>')

    def staff(self, top, x0=20, x1=300):
        for k in range(5):
            self.hline(top + k * SP, x0, x1)

    def head(self, ch, x, dia, top=TOP, stem=True, up=True, box=None):
        y = head_y(dia, top)
        self.glyph(ch, x, y, box=box or HEAD)
        if stem and ch != 'w':
            sx = x + 5.42 - 0.2 if up else x + 0.2
            self.vline(sx, y - 13 if up else y, y if up else y + 13, 0.37)
        return y

    def svg(self):
        ids = {}
        for d, _, _ in self.glyphs:
            ids.setdefault(d, f's{len(ids)}')
        syms = ''.join(f'<symbol id="{i}"><path d="{d}"/></symbol>' for d, i in ids.items())
        uses = ''.join(f'<use xlink:href="#{ids[d]}" x="{x}" y="{y}"/>' for d, x, y in self.glyphs)
        return f'<svg {NS} width="100%" viewBox="0 0 400 400"><defs>{syms}</defs>{uses}{"".join(self.paths)}</svg>'


def lyric(sheet, y, syllables):
    """A lyric row: [(text, x of the head, joined to the next)]; a hyphen glyph sits after a joined syllable."""
    for text, x, joined in syllables:
        sheet.text(text, x, y, step=4.0)
        if joined:
            sheet.text('-', x + 4.0 * len(text) + 2, y, step=4.0)


def build_sheet():
    s = Sheet()
    # ------------------------------------------------------------------ title and reference
    s.text('152', 20, 40, step=5)
    s.text('Ab', 60, 40, step=5)
    s.text('(Xy)', 60, 60, step=5)
    # ------------------------------------------------------------------ first system: D major, 4/4, pickup, repeat
    s.staff(TOP)
    s.glyph('&', 25, TOP + 12, box=[0.0, -19.6, 11.5, 10.1])
    s.glyph('#', 40, TOP, box=[0.0, -5.4, 4.0, 5.4])
    s.glyph('#', 45, TOP + 6, box=[0.0, -5.4, 4.0, 5.4])
    s.glyph('4', 55, TOP + 4, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    s.glyph('4', 55, TOP + 12, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    for x in (100, 200):
        s.vline(x, TOP, BOTTOM, 0.62)
    s.vline(296, TOP, BOTTOM, 0.62)
    s.vline(299, TOP, BOTTOM, 2.0)
    s.head('œ', 80, 33)                                                    # pickup: A4
    for x in (110, 130):                                                   # beamed eighths B4
        s.head('œ', x, 32)
    s.beam(115.22, 135.22, head_y(32) - 13)
    s.head('œ', 140, 32, box=[0.0, -1.5, 3.0, 1.5], stem=False)           # a cue note is left out
    s.head('œ', 150, 32)
    s.glyph('™', 159, head_y(32))                                          # dotted quarter
    s.head('œ', 180, 32)
    s.glyph('j', 185.22, head_y(32) - 13, box=[0.1, -3.0, 3.1, 5.0])      # an eighth with a flag
    s.glyph('Œ', 192, TOP + 8, box=[0.0, -6.4, 4.2, 5.9])
    s.glyph('#', 203, head_y(33))
    s.head('˙', 210, 33)                                                   # half note with an accidental
    for x in (240, 255, 270):                                              # a triplet of eighths
        s.head('œ', x, 34)
    s.beam(245.22, 275.22, head_y(34) - 13)
    s.glyph('3', 258, TOP - 4, kind='text', font='Carlito-BoldItalic')
    s.head('œ', 285, 32)                                                   # tied to the next system
    s.curve(290.0, head_y(32) + 3, 312.0, head_y(32) + 3)
    # chord rows: capo shapes above the sounding chords
    s.text('Capo2', 22, TOP - 20)
    s.text('G', 75, TOP - 20)
    s.text('D', 135, TOP - 20)
    s.text('D', 75, TOP - 12)
    s.text('A', 135, TOP - 12)
    # lyrics: two verses
    lyric(s, BOTTOM + 14, [('la', 80, False), ('Ni', 110, True), ('ce', 130, False), ('so', 150, False), ('go', 180, False),
                           ('yes', 210, False), ('a', 240, True), ('b', 255, True), ('c', 270, False), ('di', 285, False)])
    lyric(s, BOTTOM + 24, [('x', 80, False), ('y', 110, False), ('z', 130, False), ('q', 150, False)])
    # ------------------------------------------------------------------ second system: volta, repeat sign, slashes, whole rest
    top2 = TOP + 100
    s.staff(top2)
    s.glyph('&', 25, top2 + 12, box=[0.0, -19.6, 11.5, 10.1])
    s.glyph('#', 40, top2, box=[0.0, -5.4, 4.0, 5.4])
    s.glyph('#', 45, top2 + 6, box=[0.0, -5.4, 4.0, 5.4])
    for x in (100, 200):
        s.vline(x, top2, top2 + 16, 0.62)
    s.vline(296, top2, top2 + 16, 0.62)
    s.vline(299, top2, top2 + 16, 2.0)
    s.glyph('™', 290, top2 + 6)                                            # the dots of the repeat sign
    s.glyph('™', 290, top2 + 10)
    s.head('œ', 60, 32, top=top2)                                          # the tied note
    s.glyph('Ó', 80, top2 + 8, box=[0.0, -1.9, 4.4, 0.0])
    s.glyph('Œ', 90, top2 + 8, box=[0.0, -6.4, 4.2, 5.9])
    s.glyph('fermata', 60, top2 - 6, box=[0.0, -3.0, 8.0, 1.0])
    s.curve(22.0, head_y(32, top2) + 3, 58.0, head_y(32, top2) + 3)
    s.glyph('∑', 150, top2 + 6, box=[0.0, 0.0, 6.0, 2.0])                 # a whole-measure rest
    for k, x in enumerate((220, 240, 260, 275)):                           # rhythm slashes
        s.glyph('◆', x, head_y(32, top2), box=[0.0, -1.6, 3.6, 1.6])
        s.vline(x + 3.4, head_y(32, top2) - 13, head_y(32, top2), 0.37)
    s.glyph('.', 227, head_y(32, top2), kind='text')                       # the dot of the first slash (a text full stop)
    s.glyph('j', 278.4, head_y(32, top2) - 13, box=[0.1, -3.0, 3.1, 5.0])
    s.hline(top2 - 15, 100, 190)                                           # the volta bracket
    s.text('1.', 102, top2 - 12)
    s.text('Refrén', 62, top2 - 21, font='Carlito-BoldItalic', step=4.0)
    s.text('G', 112, top2 - 12)
    lyric(s, top2 + 30, [('re', 60, False)])
    return s


@pytest.fixture(scope='module')
def song():
    s = build_sheet()
    return LS.build_song(s.svg(), s.dic, 152, ['Refrén'])


def notes_of(song):
    return [e for m in song.measures for e in m.events if e.kind == 'note']


# ------------------------------------------------------------------------------------------------ the whole song

def test_the_song_reads_title_scripture_and_the_measures_of_both_systems(song):
    assert song.title == 'Ab'
    assert song.scripture == '(Xy)'
    assert len(song.measures) == 6
    assert song.log == []
    assert [m.length for m in song.measures] == [Fr(1), Fr(4), Fr(4), Fr(4), Fr(4), Fr(4)]


def test_key_and_time_signature_are_read(song):
    assert song.measures[0].key == 2
    assert song.measures[0].ts == (4, 4)
    assert all(m.ts_eff == (4, 4) for m in song.measures)


def test_pitches_follow_the_staff_and_the_key_signature_and_accidentals(song):
    ns = notes_of(song)
    assert [(e.dia, e.alter) for e in ns[:2]] == [(33, 0), (32, 0)]
    half = next(e for e in ns if e.char == '˙')
    assert half.acc == 1
    assert half.alter == 1
    # before any key is printed the key is C major: an F (dia 3) is natural (G major would sharpen it)
    f = types.SimpleNamespace(kind='note', dia=3, acc=None, alter='?')
    LS.pitch_alter([types.SimpleNamespace(key=None, events=[f])])
    assert f.alter == 0


def test_rhythm_values_dots_flags_beams_and_triplets(song):
    m2 = song.measures[1]
    values = [LS.event_length(e, Fr(4)) for e in m2.events]
    assert values == [Fr(1, 2), Fr(1, 2), Fr(3, 2), Fr(1, 2), Fr(1)]
    m3 = song.measures[2]
    assert [e.tuplet for e in m3.events] == [None, (3, 2), (3, 2), (3, 2), None]
    assert sum(LS.event_length(e, Fr(4)) for e in m3.events) == 4


def test_a_small_head_is_a_cue_note_and_is_not_read(song):
    assert all(abs(e.x - 140) > 1 for e in notes_of(song))


def test_the_tie_crosses_the_system_break(song):
    ns = notes_of(song)
    last_first_system = next(e for e in ns if abs(e.x - 285) < 1)
    first_second = next(e for e in song.measures[3].events if e.kind == 'note')
    assert last_first_system.tie_start
    assert first_second.tie_stop


def test_repeat_sign_volta_fermata_and_whole_rest(song):
    assert song.measures[2].right_bar == 'final'
    assert song.measures[-1].right_bar == 'end-repeat'
    assert song.measures[4].events[0].char == '∑'
    assert song.measures[4].length == Fr(4)
    assert any(e.fermata for m in song.measures for e in m.events)
    volta = [m for m in song.measures if m.volta]
    assert volta
    assert volta[0].volta[0] == [1]


def test_slashes_are_read_with_their_dot(song):
    slashes = [e for e in song.measures[-1].events if e.kind == 'slash']
    assert len(slashes) == 4
    assert slashes[0].dots == 1


def test_lyrics_syllables_go_on_the_notes_and_the_verses_are_numbered(song):
    first = song.measures[1].events
    assert first[0].lyrics[1] == ('Ni', 'begin')
    assert first[1].lyrics[1] == ('ce', 'end')
    assert first[0].lyrics[2][0] == 'y'
    assert song.verses == 2
    refrain = [e for e in song.measures[3].events if e.lyrics]
    assert refrain
    assert set(refrain[0].lyrics) == {1, 2}              # a row printed once belongs to every verse


def test_chords_texts_and_directions(song):
    chords = [t for m in song.measures for _, t in m.chords]
    assert chords == ['D', 'A', 'G']
    texts = [t for m in song.measures for _, t in m.texts]
    assert 'Capo 2' in texts
    assert 'shape G' in texts
    assert 'Refrén' in texts


def test_the_music21_score_has_notes_chords_ties_beams_and_a_bracket(song, tmp_path):
    sc = LS.build_m21(song)
    fn = tmp_path / 'x.musicxml'
    sc.write('musicxml', fp=str(fn), makeNotation=False)
    back = converter.parse(str(fn))
    part = back.parts[0]
    assert len(part.getElementsByClass(stream.Measure)) == 6
    assert len(list(part.recurse().getElementsByClass(harmony.ChordSymbol))) == 3
    assert any(n.tie is not None for n in part.recurse().getElementsByClass(note.Note))
    assert any(n.beams.beamsList for n in part.recurse().getElementsByClass(note.Note))
    assert list(part.recurse().getElementsByClass(spanner.RepeatBracket))
    assert any(isinstance(e, expressions.Fermata) for n in part.recurse().notes for e in n.expressions)


def test_extract_writes_one_file_per_song_and_a_report(tmp_path, monkeypatch, song, capsys):
    s = build_sheet()
    monkeypatch.setattr(V, 'jwpub_svgs', lambda path: {151: s.svg(), 152: s.svg()})
    import json
    cat = svg_lead.catalogue_path(tmp_path)
    cat.parent.mkdir(parents=True, exist_ok=True)
    cat.write_text(json.dumps(s.dic), encoding='utf-8')
    from conftest import write_web_text
    write_web_text(tmp_path, 'X', 152, {1: 'SONG', 4: '1. la', 5: '(Refrén)'})
    (tmp_path / 'jwpub').mkdir()
    report = LS.extract('X', tmp_path / 'out', data=tmp_path, review=tmp_path / 'review')
    assert [r['number'] for r in report] == [152]
    assert (tmp_path / 'review' / 'index.html').exists()
    assert (tmp_path / 'review' / '152' / 's01.png').exists()
    assert (tmp_path / 'out' / report[0]['file']).exists()
    # mutmut runs only the tests it recorded for a function (cached stats), so this long-standing test id also runs the
    # pinned-wiring checks below
    import test_mutation_step28 as T
    for i, check in enumerate((T.test_extract_passes_exact_paths_and_arguments_and_reports_every_song,
                               T.test_extract_songs_filter_and_the_english_edition_only_for_h,
                               T.test_extract_default_data_folder_is_data_next_to_tools)):
        sub = tmp_path / f'pinned{i}'
        sub.mkdir()
        args = {'tmp_path': sub, 'monkeypatch': monkeypatch}
        capsys.readouterr()
        if 'capsys' in check.__code__.co_varnames[:check.__code__.co_argcount]:
            args['capsys'] = capsys
        check(**args)


# ------------------------------------------------------------------------------------------------ the parts

def test_dedupe_bars_merges_a_double_or_final_bar_and_notes_the_thick_line():
    bars = [(10.0, 0.62), (60.0, 0.62), (62.0, 0.62), (100.0, 0.62), (103.0, 2.0)]
    assert LS.dedupe_bars(bars) == [(10.0, 10.0, False), (60.0, 62.0, False), (100.0, 103.0, True)]


def test_place_syllables_keeps_the_order_and_is_none_for_too_many_syllables():
    class N:
        def __init__(self, x):
            self.x, self.right = x, x + 5

    notes = [N(10), N(40), N(70), N(100)]
    syls = [('a', 38, 44, False), ('b', 98, 104, False)]
    assert LS.place_syllables(syls, notes) == [1, 3]
    assert LS.place_syllables([('a', 0, 1, False)] * 5, notes) is None
    assert LS.place_syllables([], notes) == []


@pytest.mark.parametrize('syls, heads, expected', [
    ([(39, 41), (72, 80)], [(10, 14), (40, 46), (90, 96)], [1, 2]),
    ([(99, 101)], [(0, 6), (85, 95), (90, 94), (95, 101)], [3]),
    ([(18, 32), (21, 29), (33, 47), (54, 68)], [(35, 45), (55, 59), (75, 81), (85, 91), (90, 94)], [0, 1, 2, 3]),
    ([(96, 104)], [(5, 11), (65, 75), (75, 85)], [2]),
    ([(18, 26), (48, 62)], [(0, 6), (15, 21), (75, 81), (95, 101)], [1, 2]),
    ([(57, 65)], [(5, 9), (45, 49), (50, 54), (65, 71), (90, 94)], [2]),
    ([(18, 32), (45, 59), (63, 77)], [(5, 11), (35, 39), (45, 51), (60, 70)], [1, 2, 3]),
])
def test_place_syllables_cost_is_the_nearer_of_middle_and_left_edge_distance(syls, heads, expected):
    class N:
        def __init__(self, x, right):
            self.x, self.right = x, right

    notes = [N(x, r) for x, r in heads]
    assert LS.place_syllables([('a', x0, x1, False) for x0, x1 in syls], notes) == expected


def test_song_starts_empty():
    s = LS.Song(3, 't', 'ref')
    assert (s.number, s.title, s.scripture) == (3, 't', 'ref')
    assert s.measures == []
    assert s.log == []
    assert s.bands == []
    assert s.system_bands == []
    assert s.verses == 0
    assert s.german is False


def test_assign_verses_numbers_the_verse_rows_and_shares_a_refrain_row():
    verse = lambda y, x: (y, [('a', x, x + 5, False)])
    rows = [verse(10, 30), verse(20, 31), verse(15, 300)]
    out = LS.assign_verses(rows, 2)
    assert [(y, v) for y, _, v in out] == [(10, [1]), (15, [1, 2]), (20, [2])]
    assert [v for _, _, v in LS.assign_verses([verse(10, 30)], 2)] == [[1, 2]]
    assert [v for _, _, v in LS.assign_verses([verse(10, 30), verse(20, 30)], 1)] == [[1], [1]]
    assert LS.assign_verses([], 3) == []


def test_section_labels_come_from_the_bracketed_paragraphs():
    texts = {1: '152. SONG', 4: '1. text', 5: '(REFRÉN)', 6: '(REFRÉN)', 7: '(Lásd még: Zsolt 1:1)', 8: '(Átvezetés)'}
    assert LS.section_labels(texts) == ['Refrén', 'Átvezetés']
    assert LS.section_labels(None) == []
    assert LS.skeleton('Átvezetés') == 'atvezetes'
    assert LS.is_subsequence('reren', 'refren')
    assert not LS.is_subsequence('rerenx', 'refren')


def test_norm_chord_reads_german_note_names_only_when_asked():
    assert LS.norm_chord('H7/B', True) == 'B7/Bb'
    assert LS.norm_chord('H7/B', False) == 'H7/B'
    assert LS.norm_chord('FŒ„7', False) == 'Fma7'
    assert LS.norm_chord('H°', True) == 'Bdim'
    assert LS.norm_chord('F#°', False) == 'F#dim'


def test_event_base_and_length_cover_every_head_rest_and_dots():
    def ev(kind, ch, flags=0, beams=0, dots=0):
        e = LS.Ev(kind, 0, 0, ch)
        e.flags, e.beams, e.dots = flags, beams, dots
        e.base = LS.event_base(e)
        return e

    assert LS.event_base(ev('note', 'œ')) == 1
    assert LS.event_base(ev('note', 'œ', flags=2)) == Fr(1, 4)
    assert LS.event_base(ev('note', '˙')) == 2
    assert LS.event_base(ev('note', 'w')) == 4
    assert LS.event_base(ev('slash', '◇')) == 2
    assert LS.event_base(ev('rest', 'Ó')) == 2
    assert LS.event_length(ev('rest', '∑'), Fr(3)) == 3
    assert LS.event_length(ev('note', 'œ', dots=2), Fr(4)) == Fr(7, 4)
    t = ev('note', 'œ', beams=1)
    t.tuplet = (3, 2)
    assert LS.event_length(t, Fr(4)) == Fr(1, 3)


def test_read_keysig_follows_the_order_of_the_sharps_and_flats():
    band = (100.0, 116.0, 20.0, 300.0)
    y = lambda dia: head_y(dia)
    sharps = [(40.0, y(38), '#'), (45.0, y(35), '#'), (50.0, y(39), '#')]
    assert LS.read_keysig(sharps, band, 25.0) == (3, 50.0)
    flats = [(40.0, y(34), 'b'), (45.0, y(37), 'b')]
    assert LS.read_keysig(flats, band, 25.0) == (-2, 45.0)
    assert LS.read_keysig([(40.0, y(30), '#')], band, 25.0) == (0, 25.0)         # not a place of a sharp
    assert LS.read_keysig([(80.0, y(38), '#')], band, 25.0) == (0, 25.0)         # too far from the clef: an accidental of a note
    assert LS.read_keysig([], band, 25.0) == (0, 25.0)


def test_repair_tied_shortens_a_head_that_only_continues_a_tie():
    class S:
        number, log = 1, []

    m = LS.Measure(0, 10, 0)
    m.ts_eff = (4, 4)
    e = LS.Ev('note', 0, 0, 'œ')
    e.tie_stop, e.base = True, Fr(1)
    r = LS.Ev('rest', 5, 0, 'Œ')
    r.base = Fr(1)
    m.events, m.length = [e, r], Fr(9, 2)
    s = S()
    LS.repair_tied(s, 0, m)
    assert e.base == Fr(1, 2)
    assert m.length == 4
    assert s.log
    m2 = LS.Measure(0, 10, 0)
    m2.ts_eff, m2.length, m2.events = (4, 4), Fr(3), []
    LS.repair_tied(s, 0, m2)
    assert m2.length == 3


def test_check_lengths_accepts_pairs_the_pickup_and_the_ends_and_flags_the_rest():
    class S:
        number, log = 1, []

    def meas(length):
        m = LS.Measure(0, 1, 0)
        m.ts_eff, m.length = (4, 4), Fr(length)
        return m

    s = S()
    s.measures = [meas(1), meas(4), meas(3), meas(4), meas(2), meas(2), meas(4), meas(5), meas(4)]
    LS.check_lengths(s)
    assert [m.ok for m in s.measures] == [True, True, True, True, True, True, True, False, True]


# ------------------------------------------------------------------------------------------------ key changes, slashes with a melody

def small_sheet():
    """One system, 4/4, two sharps, three measures: the second starts with naturals (back to C major), the third with a flat; the
    last has rhythm slashes over a sung note and the rests of another voice."""
    s = Sheet()
    s.text('153', 20, 40, step=5)
    s.text('T', 60, 40, step=5)
    s.staff(TOP)
    s.glyph('&', 25, TOP + 12, box=[0.0, -19.6, 11.5, 10.1])
    s.glyph('#', 40, TOP, box=[0.0, -5.4, 4.0, 5.4])
    s.glyph('#', 45, TOP + 6, box=[0.0, -5.4, 4.0, 5.4])
    s.glyph('4', 55, TOP + 4, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    s.glyph('4', 55, TOP + 12, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    for x in (100, 200, 300, 400):
        s.vline(x, TOP, BOTTOM, 0.62)
    s.head('œ', 80, 38, stem=False)                       # F5: F sharp in the key
    s.glyph('Ó', 90, TOP + 8, box=[0.0, -1.9, 4.4, 0.0])
    s.glyph('∑', 150, TOP + 6, box=[0.0, 0.0, 6.0, 2.0])
    s.glyph('n', 103, TOP, box=[0.0, -5.4, 4.0, 5.4])    # the naturals of measure 2
    s.glyph('n', 108, TOP + 6, box=[0.0, -5.4, 4.0, 5.4])
    s.head('w', 130, 38)                                  # F5 in C major
    s.glyph('b', 203, head_y(34), box=[0.0, -6.0, 3.6, 3.0])      # one flat (B): the key of measure 3
    s.head('w', 230, 34)                                  # B4, flat in the key
    for k, x in enumerate((310, 330, 360)):               # slashes: dotted quarter, eighth, quarter
        s.glyph('◆', x, head_y(31), box=[0.0, -1.6, 3.6, 1.6])
        s.vline(x + 3.4, head_y(31) - 13, head_y(31), 0.37)
    s.glyph('.', 315, head_y(31), kind='text')
    s.glyph('j', 333.4, head_y(31) - 13, box=[0.1, -3.0, 3.1, 5.0])
    s.head('œ', 380, 33)                                  # the sung note
    s.glyph('◆', 381, head_y(33), box=[0.0, -1.6, 3.6, 1.6])      # a diamond set on the sung note's head is not a fourth slash
    s.glyph('Ó', 305, TOP + 8, box=[0.0, -1.9, 4.4, 0.0])   # rests of the other voice
    s.glyph('Œ', 345, TOP + 8, box=[0.0, -6.4, 4.2, 5.9])
    return s


def test_a_key_change_inside_a_system_is_read_with_its_naturals_and_flats():
    s = small_sheet()
    song = LS.build_song(s.svg(), s.dic, 153)
    assert [m.key for m in song.measures] == [2, 0, -1, None]
    m2, m3 = song.measures[1], song.measures[2]
    assert m2.events[0].alter == 0
    assert m3.events[0].dia == 34
    assert m3.events[0].alter == -1


def test_slashes_over_a_sung_note_keep_the_slashes_and_the_note_not_the_rests_of_the_other_voice():
    s = small_sheet()
    song = LS.build_song(s.svg(), s.dic, 153)
    last = song.measures[3]
    assert [e.kind for e in last.events] == ['slash', 'slash', 'slash', 'note']
    assert last.length == Fr(4)


# ------------------------------------------------------------------------------------------------ the pictures

def test_review_draws_every_system_and_writes_the_index(song, tmp_path):
    import leadsheet_review as R
    s = build_sheet()
    names = R.render_song(s.svg(), song, tmp_path / '152')
    assert names == ['s01.png', 's02.png']
    assert all((tmp_path / '152' / n).stat().st_size > 5000 for n in names)
    bad = LS.Measure(0, 1, 0)
    bad.ok, bad.length, bad.ts_eff = False, Fr(3), (4, 4)
    song.measures.append(bad)
    try:
        R.write_index(tmp_path, [(song, names)])
    finally:
        song.measures.pop()
    page = (tmp_path / 'index.html').read_text(encoding='utf-8')
    assert '152/s01.png' in page
    assert 'measures off' in page
    assert 'Ab' in page


def test_review_helpers_name_a_note_and_write_a_path():
    import leadsheet_review as R
    e = LS.Ev('note', 0, 0, 'œ')
    e.dia, e.alter = 33, -1
    assert R.note_name(e) == 'Ab4'
    assert R.drawn_path({'cmds': []}) is None
    assert R.drawn_path({'cmds': [('M', (0, 0)), ('L', (1, 0)), ('C', (1, 1), (0, 1), (0, 0)), ('Z',)]}) is not None
    assert R.outline('M0,0L1,0L1,1Z', 5, 5).vertices[0].tolist() == [5, 5]


def test_a_key_printed_at_the_end_of_the_measure_before_a_bar_line_is_the_key_of_the_next_measure():
    s = Sheet()
    s.text('154', 20, 40, step=5)
    s.text('T', 60, 40, step=5)
    s.staff(TOP)
    s.glyph('&', 25, TOP + 12, box=[0.0, -19.6, 11.5, 10.1])
    s.glyph('4', 55, TOP + 4, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    s.glyph('4', 55, TOP + 12, kind='time', box=[0.0, -3.7, 6.2, 3.7])
    for x in (100, 200):
        s.vline(x, TOP, BOTTOM, 0.62)
    s.head('w', 70, 32)
    for k, dia in enumerate((38, 35, 39)):                # F C G sharps: the third one is above the top line
        s.glyph('#', 80 + 5 * k, head_y(dia), box=[0.0, -5.4, 4.0, 5.4])
    s.head('w', 130, 38)
    song = LS.build_song(s.svg(), s.dic, 154)
    assert [m.key for m in song.measures] == [0, 3]
    assert (song.measures[1].events[0].dia, song.measures[1].events[0].alter) == (38, 1)


def test_reconcile_takes_the_english_chord_where_the_hungarian_one_differs():
    def song(chords):
        s = LS.Song(1, 't', '')
        m = LS.Measure(0, 1, 0)
        m.chords = [(i * 10.0, c) for i, c in enumerate(chords)]
        s.measures = [m]
        s.log = []
        return s

    hu, en = song(['G/Bb', 'Dm']), song(['G/B', 'Dm'])
    assert LS.reconcile_chords(hu, en) == 1
    assert [c for _, c in hu.measures[0].chords] == ['G/B', 'Dm']
    assert 'G/Bb read as G/B' in hu.log[0]
    assert LS.reconcile_chords(song(['A']), song(['A', 'B'])) == 0


def test_reconcile_logs_a_measure_whose_chords_shapes_or_volta_differ_from_the_english_edition():
    def song(chords, shapes=(), volta=None):
        s = LS.Song(1, 't', '')
        m = LS.Measure(0, 1, 0)
        m.chords = [(i * 10.0, c) for i, c in enumerate(chords)]
        m.texts = [(0.0, 'Capo 5')] + [(i * 10.0, 'shape ' + c) for i, c in enumerate(shapes)]
        m.volta = volta
        s.measures = [m]
        s.log = []
        return s

    same = song(['F'], ['C'], ([1], 50))
    LS.reconcile_chords(same, song(['F'], ['C'], ([1], 50)))
    assert same.log == []
    lost = song(['F'])                                   # song 153 before the fix: no capo shape, no volta in the Hungarian
    LS.reconcile_chords(lost, song(['F'], ['C'], ([1], 50)))
    assert lost.log == ['song 1: measure 1: (chords, capo shapes, volta) (1, 0, False), the English edition (1, 1, True)']


def test_volta_marks_read_the_number_under_the_left_end_of_a_bracket():
    def glyph(ch, x, y):
        return (x, y, {'kind': 'text', 'char': ch, 'box': [0.0, -6.0, 4.0, 0.0]})

    gl = [glyph('1', 157.1, 681.2), glyph('.', 161.5, 681.2), glyph('C', 168.5, 681.0),          # song 153, system 9
          glyph('2', 291.1, 681.2), glyph('.', 295.5, 681.2), glyph('A', 299.7, 681.0), glyph('m', 305.8, 681.0),
          glyph('x', 400.0, 681.2)]
    hbars = [(155.2, 285.4, 672.4), (289.1, 380.5, 672.4), (398.0, 450.0, 672.4), (100.0, 140.0, 672.4)]
    assert LS.volta_marks(gl, hbars) == [([1], 155.2, 285.4), ([2], 289.1, 380.5)]   # a letter or nothing under it: no volta
    far = [glyph('1', 157.1, 681.2 + 20)]
    assert LS.volta_marks(far, hbars[:1]) == []
    two = [glyph('1', 283.0, 768.4), glyph('.', 287.4, 768.4), glyph('2', 289.6, 768.4), glyph('.', 294.0, 768.4)]
    assert LS.volta_marks(two, [(281.1, 465.7, 759.8)]) == [([1, 2], 281.1, 465.7)]              # song 158: '1.2.'
