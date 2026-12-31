"""Mutation-killing tests for sjj_extract.norm_chord_text (exact glyph mapping, German B/H remap).
Plain loops instead of parametrize: non-ASCII test ids could trip mutmut's test selection."""
import sjj_extract as SX
import sjjpdf.text

GLYPHS = [
    ('Œ„', 'ma'), ('„ˆˆ', 'add'), ('“', 'sus'), ('‹', 'm'),
    ('º', 'dim'), ('°', 'dim'), ('¨', 'b'), ('©', '#'), ('&', '+'),
    ('C‹©', 'Cm#'), ('B¨', 'Bb'), ('B', 'B'), ('H', 'H'),
]
GERMAN = [
    ('B', 'Bb'), ('H', 'B'), ('Bb', 'Bb'), ('B¨', 'Bb'), ('H‹', 'Bm'), ('B‹/H', 'Bbm/B'),
    ('HB', 'BBb'), ('A', 'A'),
]


def _run(flag, cases):
    old = sjjpdf.text.GERMAN_NOTE_NAMES
    sjjpdf.text.set_german_note_names(flag)
    try:
        return [(src, SX.norm_chord_text(src), want) for src, want in cases]
    finally:
        sjjpdf.text.set_german_note_names(old)


def test_glyph_mapping_non_german():
    for src, got, want in _run(False, GLYPHS):
        assert got == want, src


def test_german_note_names():
    for src, got, want in _run(True, GERMAN):
        assert got == want, src
