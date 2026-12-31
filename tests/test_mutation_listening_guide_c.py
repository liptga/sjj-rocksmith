"""tools/listening_guide.py: song_places, gap, pick_songs and guide (mutation step 29)."""
import json
from pathlib import Path

import listening_guide as LG
from test_listening_guide import SHIFT, chord, full_song, note, song, xml


def test_report_is_read_as_utf8_and_missing_keys_have_defaults(tmp_path, monkeypatch):
    d = tmp_path / 'rs' / 'H' / '005'
    d.mkdir(parents=True)
    (d / '005_report.json').write_text('{}', encoding='utf-8')
    (d / '005_rhythm_ska.xml').write_text(xml(chords=[chord(1)]), encoding='utf-8')
    seen = []
    real = Path.read_text

    def spy(self, *a, **kw):
        if self.name.endswith('_report.json'):
            seen.append(kw.get('encoding'))
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, 'read_text', spy)
    places, shift = LG.song_places(d, 5)
    assert seen == ['utf-8']
    assert shift == 0.0
    assert places == {'ska_None': [1 + SHIFT]}
    # a report with parts but no rhythm_ska entry, and one with an empty entry
    for parts in ({}, {'rhythm_ska': {}}):
        (d / '005_report.json').write_text(json.dumps({'parts': parts}), encoding='utf-8')
        assert list(LG.song_places(d, 5)[0]) == ['ska_None']


def test_a_harmonic_inside_a_chord_counts(tmp_path):
    d = song(tmp_path, 1, {'lead_expr': xml(chords=[chord(5, harmonic=1)]),
                           'lead_low_expr': xml(chords=[chord(5)])})
    places, _ = LG.song_places(d, 1)
    assert places['harmonic_lead_expr'] == [5 + SHIFT]
    assert places['harmonic_lead_low_expr'] == []


def test_gap_and_clear_songs():
    assert LG.gap([1, 3], 1) == 2
    assert LG.gap([1, 3, 4], 3) == 1
    assert LG.gap([5], 5) == float('inf')
    found = {n: [0, 1] for n in range(1, 6)}
    found[6] = [0, 10, 20, 30]                       # a clear place, though more places than the others
    assert LG.pick_songs(found, {})[0] == 6
    found[6] = [0, LG.CLEAR_GAP]                     # exactly the clear distance counts
    assert LG.pick_songs(found, {})[0] == 6


def test_guide_text_layout(tmp_path):
    text = LG.guide(tmp_path)
    _, key, heading, _ = LG.DETAILS[0]
    name = LG.VR.VARIANTS[key].intro['H']
    assert text.startswith(
        '# Listening guide (H, 0 songs)\n\n'
        'The files are arrangement previews (metronome + the part), relative to the generation folder; the times are in '
        'the arrangement preview. The GUI player and the tap debug page play an arrangement preview together with the recording, '
        'whose volume can be turned down.\n\n'
        f'## {heading}\n\n`{key}`: {name}. Found in 0 song(s).\n\nNo place found.\n\n## ')
    # a language without an intro text falls back to the variant key
    (tmp_path / 'rs' / 'Z' / '001').mkdir(parents=True)
    assert f'`{key}`: {key}. Found in 0 song(s).' in LG.guide(tmp_path, 'Z')


def test_used_counts_spread_the_songs_over_details(tmp_path):
    notes = [note(t, 12, harmonic=1) for t in (5, 15, 25)]
    for n in range(1, 7):
        song(tmp_path, n, {k: xml(notes) for k in LG.HARMONIC_PARTS[:3]})
    text = LG.guide(tmp_path)
    sections = text.split('\n## ')
    picked = []
    for sec in sections[1:4]:
        assert sec.endswith('\n')
        lines = [ln for ln in sec.split('\n') if ln.startswith('- song')]
        picked.append([int(ln.split()[2][:-1]) for ln in lines])
        assert all(': 0:05, 0:15, 0:25 - `rs/H/' in ln for ln in lines)
    assert picked == [[1, 2, 3, 4, 5], [1, 2, 3, 4, 6], [1, 2, 3, 5, 6]]
    assert '\r' not in text
    assert 'XX' not in text


def test_compare_hint_is_appended_to_the_line(tmp_path):
    song(tmp_path, 7, full_song())
    text = LG.guide(tmp_path)
    hints = [ln for ln in text.split('\n') if '(compare' in ln]
    assert hints
    for ln in hints:
        assert ln.startswith('- song 7: ')
        assert '_check_' in ln
        assert '.mp3` (compare `007_check_' in ln


# ---- mutation step 30: main ----

def _help(capsys, monkeypatch):
    monkeypatch.setenv('COLUMNS', '300')
    try:
        LG.main(['--help'])
    except SystemExit:
        pass
    return ' '.join(capsys.readouterr().out.split())


def test_help_texts(capsys, monkeypatch):
    text = _help(capsys, monkeypatch)
    first = ' '.join(LG.__doc__.split('\n\n')[0].split())
    assert first in text
    assert 'the generation folder (default data/V<version>)' in text
    assert 'the Markdown file to write (default <gen>/listening-guide.md)' in text
    assert '--gen GEN' in text
    assert '--out OUT' in text
    # exact surroundings: a substring check alone would let added text slip through
    assert '--gen GEN the generation folder (default data/V<version>) --lang' in text
    assert text.endswith('--out OUT the Markdown file to write (default <gen>/listening-guide.md)')
    assert 'Reads <gen>' not in text
    assert 'XX' not in text
    assert text.count(first) == 1
    assert text.split(first)[1].lstrip().startswith('options:')


def test_main_default_gen_and_missing_generation_message(tmp_path, monkeypatch):
    seen = []
    cfg = object()
    monkeypatch.setattr(LG.config, 'load', lambda *a, **k: cfg)

    def gen_dir(c):
        seen.append(c)
        return tmp_path

    monkeypatch.setattr(LG.config, 'gen_dir', gen_dir)
    try:
        LG.main([])
        raise AssertionError('should exit')
    except SystemExit as e:
        assert e.code == f'no generation in {tmp_path / "rs" / "H"}'
    assert seen == [cfg]
    # an explicit --gen must not consult the configuration
    seen.clear()
    try:
        LG.main(['--gen', str(tmp_path / 'x'), '--lang', 'E'])
    except SystemExit as e:
        assert e.code == f'no generation in {tmp_path / "x" / "rs" / "E"}'
    assert seen == []


def test_main_writes_to_out_with_utf8_and_passes_gen_and_lang(tmp_path, monkeypatch, capsys):
    (tmp_path / 'rs' / 'E').mkdir(parents=True)
    calls = []
    monkeypatch.setattr(LG, 'guide', lambda *a: calls.append(a) or 'é')
    writes = []
    orig = Path.write_text

    def spy(self, data, *a, **k):
        writes.append(k.get('encoding'))
        return orig(self, data, *a, **k)

    monkeypatch.setattr(Path, 'write_text', spy)
    out = tmp_path / 'custom.md'
    LG.main(['--gen', str(tmp_path), '--lang', 'E', '--out', str(out)])
    assert calls == [(tmp_path, 'E')]
    assert writes == ['utf-8']
    assert out.read_bytes() == 'é'.encode('utf-8')
    assert not (tmp_path / 'listening-guide.md').exists()
    assert capsys.readouterr().out.strip() == str(out)
