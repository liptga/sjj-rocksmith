"""tools/technique_songs.py: the technique counter and its Markdown table, on hand-made parts."""
from fractions import Fraction as Fr
from pathlib import Path
from types import SimpleNamespace

import pytest
import technique_songs as TS
from conftest import build_score
from sjjrs.score import SongScore
from sjjrs.arrange import Note

ZERO = dict.fromkeys(TS.TECHNIQUES, 0)


def _n(a, b, string, fret, **kw):
    return Note(Fr(a), Fr(b), 40 + fret, string, fret, **kw)


def _part(notes):
    return SimpleNamespace(notes=notes)


def test_count_techniques_follows_the_pairing_rules_of_rsxml():
    notes = [_n(0, 1, 2, 2), _n(1, 2, 2, 4, legato=True),           # hammer-on
             _n(2, 3, 2, 2, legato=True),                           # pull-off
             _n(3, 4, 2, 5, slide=True),                            # slide
             _n(5, 6, 2, 7, legato=True),                           # gap: not paired
             _n(6, 7, 1, 7, legato=True),                           # other string: not paired
             _n(7, 8, 1, 5, fall_off=True),                         # fall-off
             _n(8, 9, 1, 9, slide=True),                            # slide into the note after a fall-off: skipped
             _n(9, 10, 1, 2, fall_off=True),                        # fret < 3: no fall-off
             _n(10, 11, 1, 0, slide=True),                          # slide to an open string: none
             _n(11, 12, 1, 4, slide=True)]                          # slide from an open string: none
    assert TS.count_techniques(_part(notes)) == {**ZERO, 'hammer-on': 1, 'pull-off': 1, 'slide': 1, 'fall-off': 1}
    assert TS.count_techniques(_part(None)) == ZERO


def test_count_techniques_counts_the_flags_of_notes_and_strums():
    from sjjrs.arrange import Strum
    notes = [_n(0, 1, 2, 2, palm_mute=True), _n(1, 2, 2, 12, harmonic=True), _n(2, 3, 2, 7, harmonic=True),
             _n(3, 4, 2, 5, tremolo=True), _n(4, 5, 1, 0, slap=True), _n(5, 6, 2, 2, pop=True)]
    strums = [Strum(Fr(0), Fr(1), 0, 0, palm_mute=True), Strum(Fr(1), Fr(2), 0, 0)]
    expect = {**ZERO, 'palm mute': 2, 'harmonic': 2, 'tremolo': 1, 'slap': 1, 'pop': 1}
    assert TS.count_techniques(SimpleNamespace(notes=notes, strums=strums)) == expect
    assert TS.count_techniques(_part(notes))['palm mute'] == 1                # a part without strums
    assert TS.TECHNIQUES[:4] == ('hammer-on', 'pull-off', 'slide', 'fall-off')  # the old columns first, unchanged
    strums.append(Strum(Fr(2), Fr(3), 0, 0, slide_to=-1))                       # a chord slide (rhythm_bossa_expr)
    assert TS.count_techniques(SimpleNamespace(notes=notes, strums=strums)) == {**expect, 'slide': 1}


def test_count_techniques_counts_dead_notes_and_scratch_strums():
    from sjjrs.arrange import Strum
    notes = [_n(0, 1, 2, 3, mute=True), _n(1, 2, 1, 3, mute=True, slap=True), _n(2, 3, 2, 5)]
    strums = [Strum(Fr(0), Fr(1), 0, 0, mute=True), Strum(Fr(1), Fr(2), 0, 0),
              Strum(Fr(2), Fr(3), 0, 0, mute=True, slide_to=-1)]           # rsxml writes no slide on a scratch
    got = TS.count_techniques(SimpleNamespace(notes=notes, strums=strums))
    assert got == {**ZERO, 'fret-hand mute': 4, 'slap': 1}
    assert TS.TECHNIQUES[-1] == 'fret-hand mute'


def test_song_counts_skips_unavailable_and_missing_variants(monkeypatch):
    def v(avail, part):
        return SimpleNamespace(available=lambda s: avail and s is song, build=lambda s: part)
    song = object()
    monkeypatch.setattr(TS.VR, 'VARIANTS', {'a': v(True, _part([])), 'b': v(False, _part([])), 'c': v(True, None),
                                            'd': v(True, _part([]))})
    assert TS.song_counts(song, ('a', 'b', 'c', 'd')) == {'a': ZERO, 'd': ZERO}
    assert TS.song_counts(song, ('b', 'a')) == {'a': ZERO}                       # an unavailable one does not stop the loop


def test_tally_and_table_name_the_top_songs():
    counts = {n: {'lead_expr': {**ZERO, 'slide': k}} for n, k in ((3, 2), (1, 2), (7, 5), (9, 0))}
    rows = {(k, t): (n, best) for k, t, n, best in TS.tally(counts, top=2)}
    assert rows[('lead_expr', 'slide')] == (3, [7, 1])              # most first, ties by song number
    assert rows[('lead_expr', 'pull-off')] == (0, [])
    assert rows[('bass_expr', 'slide')] == (0, [])
    text = TS.table(TS.tally(counts))
    assert '| lead_expr | slide | 3 | 7, 1, 3 |' in text
    assert '| lead_expr | pull-off | 0 | - |' in text


def test_main_prints_the_table(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(TS, 'load_songs', lambda folder, lead: [SimpleNamespace(number=5)])
    monkeypatch.setattr(TS, 'song_counts', lambda s: {'lead_expr': {**ZERO, 'slide': 1}})
    TS.main(['--xml', str(tmp_path)])
    assert '| lead_expr | slide | 1 | 5 |' in capsys.readouterr().out


def test_every_counted_variant_is_a_registered_expressive_one():
    assert all(k in TS.VR.VARIANTS and k.endswith('_expr') for k in TS.EXPR_VARIANTS)
    score_based = {k for k in TS.VR.VARIANTS if k.endswith('_expr') and k not in ('bass_arp_expr', 'bass_arp_high_expr')}
    assert set(TS.EXPR_VARIANTS) == score_based                     # the stem arpeggios need a bass stem
    assert TS.VARIANTS == TS.EXPR_VARIANTS + TS.STYLE_VARIANTS


def test_every_style_counted_carries_its_technique(tmp_path):
    """The style variants of the table set the technique they are counted for, on a synthetic song (all quarters, so
    no lead_tremolo note: tests/test_lead_styles.py holds its notes longer)."""
    song = SongScore(build_score(tmp_path / '001_x.musicxml'), {'title': 'Song', 'lyric_lines': 2})
    expected = {'rhythm_chug': 'palm mute', 'rhythm_harmonics': 'harmonic', 'bass_slap': 'slap'}
    assert set(expected) <= set(TS.STYLE_VARIANTS)
    counts = TS.song_counts(song, tuple(expected))
    assert all(counts[k][t] > 0 for k, t in expected.items())
    assert counts['bass_slap']['pop'] > 0


def test_count_techniques_sums_boundaries_and_missing_attributes():
    notes = [_n(0, 1, 2, 2), _n(1, 2, 2, 4, legato=True), _n(2, 3, 2, 6, legato=True),     # two hammer-ons
             _n(3, 4, 2, 3, slide=True), _n(4, 5, 2, 8, slide=True),                       # two slides
             _n(6, 7, 3, 1), _n(7, 8, 3, 5, slide=True),                                   # from fret 1: a slide
             _n(9, 10, 3, 5), _n(10, 11, 3, 1, slide=True),                                # to fret 1: a slide
             _n(12, 13, 1, TS.rsxml.FALL_OFF_MIN_FRET, fall_off=True)]                     # exactly the minimum fret
    got = TS.count_techniques(_part(notes))
    assert got == {**ZERO, 'hammer-on': 2, 'slide': 4, 'fall-off': 1}
    bare = SimpleNamespace(notes=[], strums=[SimpleNamespace(slide_to=-1), SimpleNamespace()])   # no mute / flag attributes
    assert TS.count_techniques(bare) == {**ZERO, 'slide': 1}


def test_tally_default_top_is_five_and_table_is_exact():
    counts = {n: {'lead_expr': {**ZERO, 'slide': 1}} for n in range(1, 8)}
    row = next(r for r in TS.tally(counts) if r[:2] == ('lead_expr', 'slide'))
    assert row == ('lead_expr', 'slide', 7, [1, 2, 3, 4, 5])
    assert TS.table([('a', 'slide', 2, [4, 1]), ('b', 'pop', 0, [])]) == (
        '| variant | technique | songs | most in songs |\n|---|---|---|---|\n'
        '| a | slide | 2 | 4, 1 |\n| b | pop | 0 | - |')


def _spy_main(monkeypatch):
    """Runs nothing real: records what main passes on to load_songs / tally / config."""
    seen = {}

    def load_cfg(path):
        seen['config'] = path
        return {}

    monkeypatch.setattr(TS.config, 'load', load_cfg)
    monkeypatch.setattr(TS.config, 'gen_dir', lambda cfg: Path('GEN'))

    def load_songs(folder, lead):
        seen['folder'], seen['lead'] = folder, lead
        return [SimpleNamespace(number=1)]

    def tally(counts, top):
        seen['top'] = top
        assert counts == {1: {'song': 1}}
        return []

    monkeypatch.setattr(TS, 'load_songs', load_songs)
    monkeypatch.setattr(TS, 'song_counts', lambda s: {'song': s.number})
    monkeypatch.setattr(TS, 'tally', tally)
    return seen


def test_main_defaults_use_the_generated_directory(monkeypatch, capsys):
    seen = _spy_main(monkeypatch)
    TS.main([])
    assert seen == {'config': None, 'folder': Path('GEN') / 'musicxml_H', 'lead': True, 'top': 5}
    assert isinstance(seen['top'], int)
    capsys.readouterr()


def test_main_options_are_passed_on(monkeypatch, capsys):
    seen = _spy_main(monkeypatch)
    TS.main(['--lang', 'E', '--config', 'my.json', '--top', '2', '--no-lead-sheets'])
    assert seen == {'config': 'my.json', 'folder': Path('GEN') / 'musicxml_E', 'lead': False, 'top': 2}
    assert isinstance(seen['top'], int)
    seen.clear()
    TS.main(['--xml', 'some/dir'])
    assert seen == {'folder': Path('some/dir'), 'lead': True, 'top': 5}     # config is not even loaded
    capsys.readouterr()


def test_main_help_describes_the_options(monkeypatch):
    import argparse
    seen = {}

    real_add = argparse.ArgumentParser.add_argument

    def add_argument(self, *names, **kw):
        seen[names[0]] = kw.get('help')
        return real_add(self, *names, **kw)

    def parse_args(self, argv=None):
        seen['description'] = self.description
        raise SystemExit

    monkeypatch.setattr(argparse.ArgumentParser, 'add_argument', add_argument)
    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', parse_args)
    with pytest.raises(SystemExit):
        TS.main([])
    assert seen['description'] == TS.__doc__.split('\n')[0]
    assert seen['--xml'] == 'MusicXML folder (default: musicxml_<lang> of the generated directory)'
    assert seen['--config'] == 'settings file (default sjj_config.json)'


def test_load_songs_delegates_to_inner_voices_eval(monkeypatch, tmp_path):
    import sys
    calls = []

    def fake_load(folder, lead_sheets):
        calls.append((folder, lead_sheets))
        return ['songs']

    monkeypatch.setitem(sys.modules, 'inner_voices_eval', SimpleNamespace(load_songs=fake_load))
    assert TS.load_songs(tmp_path) == ['songs']
    assert TS.load_songs(tmp_path, False) == ['songs']
    assert TS.load_songs(tmp_path, lead_sheets=True) == ['songs']
    assert calls == [(tmp_path, True), (tmp_path, False), (tmp_path, True)]
