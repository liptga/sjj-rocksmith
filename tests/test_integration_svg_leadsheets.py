"""The lead sheets (songs 152-164) of the real jwpub files read to MusicXML by tools/leadsheet.py in the three editions (H, E, X).

The editions hold the same music, so the notes (pitch, length, ties, beams of the rhythm slashes) must be the same in all of
them; every measure must add up to its bar (a measure cut by a system break pairs with the next one; the pickup is completed by
the end of a repeated section); every sung line of the jwpub must be printed in the lyrics that sit on the notes; every chord
must be a chord symbol. The chords of the Hungarian songs 162 and 163 differ from the others in two places (a B of the jwpub of
that edition that is printed with the English name).

    pytest tests/test_integration_svg_leadsheets.py -m real_data -q
"""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / 'tools'
sys.path.insert(0, str(TOOLS))

import leadsheet  # noqa: E402
import svg_lead  # noqa: E402
import svg_lead_text  # noqa: E402
import svg_score  # noqa: E402

pytestmark = [pytest.mark.real_data, pytest.mark.slow]

DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
JWPUBS = {lang: DATA / 'jwpub' / f'sjj_{lang}.jwpub' for lang in 'HEX'}
SONGS = range(152, 165)

if not all(p.exists() for p in JWPUBS.values()) or not svg_lead.catalogue_path(DATA).exists():
    pytest.skip('the jwpub files or the glyph catalogue of the lead sheets (python tools/svg_lead.py) are missing', allow_module_level=True)


@pytest.fixture(scope='module')
def songs():
    """{lang: {number: Song}}."""
    from sjjrs import webtext
    dic = json.loads(svg_lead.catalogue_path(DATA).read_text(encoding='utf-8'))
    out = {}
    for lang, path in JWPUBS.items():
        svgs = svg_score.jwpub_svgs(path)
        out[lang] = {}
        for n in SONGS:
            paragraphs = webtext.load(DATA, lang, n)
            song = leadsheet.build_song(svgs[n], dic, n, leadsheet.section_labels(paragraphs))
            song.paragraphs = paragraphs
            out[lang][n] = song
    return out


def note_list(song):
    return [[(e.kind, e.dia, e.alter, str(leadsheet.event_length(e, leadsheet.bar_length(m.ts_eff))), e.tie_start, e.tie_stop)
             for e in m.events] for m in song.measures]


def test_every_measure_adds_up_to_its_bar(songs):
    for lang, by_song in songs.items():
        for n, song in by_song.items():
            bad = [m for m in song.measures if not m.ok]
            assert not bad, f'{lang} {n}: {song.log}'


def test_the_three_editions_hold_the_same_notes(songs):
    for n in SONGS:
        base = note_list(songs['E'][n])
        for lang in 'HX':
            assert note_list(songs[lang][n]) == base, f'{lang} {n}'


def test_every_sung_line_of_the_jwpub_is_in_the_lyrics_of_the_notes(songs):
    from sjjrs.textmatch import join_syllables
    for lang, by_song in songs.items():
        for n, song in by_song.items():
            words = {}
            for m in song.measures:
                for e in m.events:
                    for v, (text, syl) in e.lyrics.items():
                        w = words.setdefault(v, [])
                        if syl in ('middle', 'end') and w:
                            w[-1] = join_syllables(w[-1], text)
                        else:
                            w.append(text)
            streams = [svg_lead_text.letters(''.join(w)) for w in words.values()]
            missing = [pid for pid, text in svg_lead_text.lyric_paragraphs(song.paragraphs).items()
                       if not any(svg_lead_text.letters(text) in s for s in streams)]
            assert not missing, f'{lang} {n}: {missing}'


def test_the_chords_are_chord_symbols_and_the_editions_agree(songs):
    import sjj_extract
    for lang, by_song in songs.items():
        for n, song in by_song.items():
            for m in song.measures:
                for _, text in m.chords:
                    cs = sjj_extract.make_chord_symbol(text)
                    assert cs is not None
                    assert not isinstance(cs, tuple), f'{lang} {n}: {text}'
    different = []
    for n in SONGS:
        a = [[t for _, t in m.chords] for m in songs['E'][n].measures]
        for lang in 'HX':
            b = [[t for _, t in m.chords] for m in songs[lang][n].measures]
            different += [(lang, n, i + 1) for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert sorted(different) == [('H', 162, 11), ('H', 163, 1)]


def test_the_songs_have_their_verses_and_texts(songs):
    for lang, by_song in songs.items():
        for n, song in by_song.items():
            assert song.title
            assert song.scripture.startswith('(')
            assert song.verses >= 1, f'{lang} {n}'


def test_the_key_changes_inside_the_systems_are_read_the_same_in_every_edition(songs):
    """Checked against the pictures of tools/leadsheet_review.py: a key signature after a bar line, naturals that cancel one, and one
    printed at the end of a measure before a repeat sign (157 m43: three sharps again)."""
    expected = {155: [(1, 2), (6, -1), (24, 2), (25, -1)], 156: [(1, 0), (22, -3), (31, 0)], 157: [(1, 3), (39, 1), (43, 3)]}
    for lang, by_song in songs.items():
        for n, want in expected.items():
            got = [(i + 1, m.key) for i, m in enumerate(by_song[n].measures) if m.key is not None]
            assert got == want, f'{lang} {n}: {got}'
        for n, song in by_song.items():
            if n not in expected:
                assert len([m for m in song.measures if m.key is not None]) == 1, f'{lang} {n}'
