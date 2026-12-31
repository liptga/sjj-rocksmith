"""sjjrs.sections: the section words of the score, the text labels, the section list and its use in rsxml."""
import dataclasses
import json
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import pytest
from music21 import expressions, note

import check_rs
import sjj_rs
from conftest import custom_score, make_plan
from sjjrs import arrange as AR
from sjjrs import rsxml
from sjjrs import sections as S
from sjjrs import variants as VR
from sjjrs.plan import Segment
from sjjrs.score import VMeasure


def vms(origs, keys=None, length=4):
    """Virtual measures of 4 quarters playing the printed measures `origs` in this order."""
    keys = keys or [0] * len(origs)
    return [VMeasure(i, o, Fr(i * length), Fr(length), (4, 4), k, i == 0, 0) for i, (o, k) in enumerate(zip(origs, keys))]


def fake_song(origs, words=(), keys=None):
    """words: [(virtual measure index, offset, name)] -> section_words on the virtual timeline."""
    measures = vms(origs, keys)
    return NS(measures=measures,
              section_words=[(measures[i].start + Fr(off), measures[i].orig, Fr(off), name) for i, off, name in words])


@pytest.mark.parametrize('word, name', [
    ('Refrén', 'chorus'), ('Chorus', 'chorus'), ('Refrain', 'chorus'), ('Átvezetés', 'bridge'), ('Bridge', 'bridge'),
    ('Zwischenteil', 'bridge'), ('Pre-chorus', 'prechorus'), ('Előrefrén', 'prechorus'), ('Befejezés', 'outro'),
    ('Ending', 'outro'), ('Schluss', 'outro'), ('1. versszak', 'verse'), ('Verses 1 2', 'verse'),
    ('1. und2. Strophe', 'verse'), ('1 es 2 versszak', 'verse'),
    ('shape G', None), ('slash', None), ('Capo 2', None), ('R. H.', None), ('Ismétlés', None), ('# #', None), ('', None),
    ('12.', None)])
def test_section_name(word, name):
    assert S.section_name(word) == name


@pytest.mark.parametrize('text, name', [
    ('(REFRÉN)', 'chorus'), ('(1. REFRÉN)', 'chorus'), ('(CHORUS 2)', 'chorus'), ('(ÁTVEZETÉS)', 'bridge'),
    ('(ELŐREFRÉN)', 'prechorus'), ('(PRE-CHORUS)', 'prechorus'), (' (ZWISCHENTEIL) ', 'bridge'),
    ('(Héberek 10:24, 25)', None), ('Refrén', None), ('(1. versszak)', None), ('a (REFRÉN)', None)])
def test_text_label(text, name):
    assert S.text_label(text) == name


def test_every_name_the_helper_gives_is_one_dlc_builder_accepts():
    assert set(S.WORDS.values()) | {'verse'} | set(S.MOD.values()) <= S.DLC_NAMES
    assert 'refrain' not in S.DLC_NAMES
    assert len(S.DLC_NAMES) == 31


def test_the_score_keeps_its_section_words_with_their_positions(tmp_path):
    def bar(word=None, off=0):
        items = [(k, note.Note(60, quarterLength=1)) for k in range(4)]
        return items + ([(off, expressions.TextExpression(word))] if word else [])
    song = custom_score(tmp_path / '001_x.musicxml', [bar('2. versszak'), bar(), bar('Refrén', 3), bar('Kapo')],
                        [[(0, note.Note(40, quarterLength=4))]] * 4)
    assert song.section_words == [(Fr(0), 0, Fr(0), 'verse'), (Fr(11), 2, Fr(3), 'chorus')]
    assert S.score_sections(song) == [(0, 'verse'), (11, 'chorus')]


def test_score_sections_new_pass_after_a_jump_back():
    # two passes of 4 printed measures; the chorus word in measure 2 is read on both passes
    song = fake_song([0, 1, 2, 3, 0, 1, 2, 3], [(2, 0, 'chorus'), (6, 0, 'chorus')])
    assert S.score_sections(song) == [(0, 'verse'), (8, 'chorus'), (16, 'verse'), (24, 'chorus')]


def test_score_sections_a_repeated_verse_starts_a_new_verse_section():
    assert S.score_sections(fake_song([0, 1, 0, 1])) == [(0, 'verse'), (8, 'verse')]


def test_score_sections_jump_forward_keeps_or_changes_the_name():
    # first ending (measure 2) skipped on the second pass: the jump forward to measure 3 stays in the chorus
    song = fake_song([0, 1, 2, 0, 1, 3], [(1, 0, 'chorus'), (4, 0, 'chorus')])
    assert S.score_sections(song) == [(0, 'verse'), (4, 'chorus'), (12, 'verse'), (16, 'chorus')]
    # the second ending lies after the chorus word of the first one: the jump into it starts the chorus
    song = fake_song([0, 1, 2, 0, 1, 3], [(2, 0, 'chorus')])
    assert S.score_sections(song) == [(0, 'verse'), (8, 'chorus'), (12, 'verse'), (20, 'chorus')]
    # a jump forward past the outro word of measure 2 takes that word's name
    song = fake_song([0, 1, 2, 0, 3], [(2, 0, 'outro')])
    assert S.score_sections(song) == [(0, 'verse'), (8, 'outro'), (12, 'verse'), (16, 'outro')]


def test_score_sections_modulation_is_a_section_in_another_key_than_its_first_one():
    song = fake_song([0, 1, 2, 3, 0, 1, 2, 3], [(2, 0, 'chorus'), (6, 0, 'chorus')], keys=[0, 0, 0, 0, 2, 2, 2, 2])
    assert S.score_sections(song) == [(0, 'verse'), (8, 'chorus'), (16, 'modverse'), (24, 'modchorus')]
    # a key change inside a section is no new section
    song = fake_song([0, 1, 2, 3], [(2, 0, 'chorus')], keys=[2, 0, 0, 0])
    assert S.score_sections(song) == [(0, 'verse'), (8, 'chorus')]


def test_sections_that_start_at_the_same_bar_line_keep_the_later_name():
    # a chorus word on the last beat of measure 1 and a bridge word at the start of measure 2: one bar line
    song = fake_song([0, 1, 2, 3], [(1, 3, 'chorus'), (2, 0, 'bridge')])
    assert S.score_sections(song) == [(0, 'verse'), (7, 'bridge')]
    # a word at the very start replaces the first verse
    assert S.score_sections(fake_song([0, 1], [(0, 0, 'chorus')])) == [(0, 'chorus')]


def line(pid, verse, q0):
    return {'mepsParagraphId': pid, 'verse': verse, 'q0': q0}


TEXTS = {3: '(Zsoltárok 1)', 4: 'a', 5: 'b', 6: '(REFRÉN)', 7: 'c', 8: 'd', 9: 'e', 10: '(ÁTVEZETÉS)', 11: 'f',
         12: '(REFRÉN)', 13: 'g'}


def test_text_marks_labels_verses_and_unmatched_lines():
    lines = [line(4, 1, 0.0), line(5, 1, 4.0), line(7, 1, 8.0), line(8, 1, 12.0),
             line(9, 2, 16.0), line(11, 2, None), line(13, 2, 1 / 3 + 20), line(99, 2, 30.0)]
    assert S.text_marks(lines, TEXTS) == [(Fr(8), 'chorus'), (Fr(16), 'verse'), (Fr(61, 3), 'chorus')]


def test_text_marks_a_label_before_a_new_verse_is_dropped():
    texts = {1: 'a', 2: '(REFRÉN)', 3: 'b'}
    assert S.text_marks([line(1, 1, 0.0), line(3, 2, 4.0)], texts) == [(Fr(4), 'verse')]
    assert S.text_marks([], texts) == []


def test_text_sections_a_jump_takes_the_last_mark():
    # the chorus label stands half a beat before the jump back that repeats the chorus (song 155)
    song = fake_song([0, 1, 2, 1, 2])
    assert S.text_sections(song, [(Fr(4), 'chorus'), (Fr(23, 2), 'verse'), (Fr(12), 'chorus')]) == [
        (0, 'verse'), (4, 'chorus'), (Fr(23, 2), 'chorus')]
    assert S.text_sections(song, []) == [(0, 'verse'), (12, 'verse')]


def test_mismatch_compares_only_names_both_sources_have():
    song = fake_song([0, 1, 2, 0, 1, 2])
    score = [(Fr(4), 'chorus'), (Fr(16), 'chorus'), (Fr(8), 'outro')]
    assert S.mismatch(song, score, [(Fr(3), 'chorus'), (Fr(15), 'chorus'), (Fr(6), 'bridge')]) is None
    assert S.mismatch(song, score, []) is None
    assert S.mismatch(song, [], [(Fr(3), 'chorus')]) is None
    got = S.mismatch(song, score, [(Fr(8), 'chorus'), (Fr(20), 'chorus'), (Fr(30), 'chorus')])
    assert got == ('sections of the score and the song text differ: only the score marks chorus at bar 2; '
                   'only the song text marks chorus at bar 3, chorus at the end')
    assert S.mismatch(song, score, [(Fr(4), 'chorus')]) == \
        'sections of the score and the song text differ: only the score marks chorus at bar 2'


def test_song_sections_picks_the_source():
    texts = {1: 'a', 2: '(REFRÉN)', 3: 'b'}
    lines = [line(1, 1, 0.0), line(3, 1, 8.0)]
    # the score prints a chorus: the score wins, the text is only compared
    song = fake_song([0, 1, 2, 3], [(1, 0, 'chorus')])
    got = S.song_sections(song, lines, texts)
    assert got[:2] == ([(0, 'verse'), (4, 'chorus')], 'score')
    assert got[2] == ['sections of the score and the song text differ: only the score marks chorus at bar 2; '
                      'only the song text marks chorus at bar 3']
    # only verse words in the score: the text labels
    song = fake_song([0, 1, 2, 3], [(0, 0, 'verse')])
    assert S.song_sections(song, lines, texts) == ([(0, 'verse'), (8, 'chorus')], 'text', [])
    # neither: the score's verses
    assert S.song_sections(fake_song([0, 1])) == ([(0, 'verse')], 'score', [])


def test_in_segment():
    steps = [(Fr(0), 'verse'), (Fr(8), 'chorus'), (Fr(16), 'verse')]
    assert S.in_segment(steps, Fr(0), Fr(16)) == [(0, 'verse'), (8, 'chorus')]
    assert S.in_segment(steps, Fr(10), Fr(30)) == [(10, 'chorus'), (16, 'verse')]
    assert S.in_segment([(Fr(4), 'chorus')], Fr(0), Fr(8)) == [(0, 'verse'), (4, 'chorus')]


def tl_fake(segments):
    return NS(plan=NS(segments=segments), bars=[dict(pos=1.0)], t=lambda x: x, bar_start_after=lambda x: x)


def test_structure_splits_only_the_verse_segments_when_asked():
    segs = [Segment('intro', Fr(0), Fr(4), pos=0.0), Segment('verse', Fr(0), Fr(16), pos=4.0),
            Segment('verse', Fr(0), Fr(16), pos=20.0), Segment('outro', Fr(12), Fr(16), pos=36.0)]
    steps = [(Fr(0), 'verse'), (Fr(8), 'chorus')]
    secs = rsxml._structure(tl_fake(segs), NS(lines=[]), steps)[2]
    assert secs == [('intro', 1, 1.0), ('verse', 1, 4.0), ('chorus', 1, 12.0), ('verse', 2, 20.0),
                    ('chorus', 2, 28.0), ('outro', 1, 36.0), ('noguitar', 1, 40.0)]
    assert [n for n, *_ in rsxml._structure(tl_fake(segs), NS(lines=[]))[2]] == [
        'intro', 'verse', 'verse', 'outro', 'noguitar']


def test_instrument_xml_with_sections_passes_the_checker(song, tmp_path):
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_lead(song)
    plain = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead')
    assert rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead', sections=None) == plain
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead', sections=[(Fr(0), 'verse'), (Fr(8), 'chorus')])
    assert text.count('<section name="chorus"') == 2
    assert text.count('<section name="verse"') == 2
    p = tmp_path / '001_lead.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_judge_reports_a_section_mismatch():
    timing = {'tap_fixes': {'corrected': 0, 'ritardando?': 0, 'kept': 0}, 'bpm_p10_p90': (80, 90), 'log': []}
    assert sjj_rs.judge({'timing': timing}) == ('ok', [])
    assert sjj_rs.judge({'timing': timing, 'sections': {'why': ['differ']}}) == ('check', ['differ'])


def test_variants_ask_for_sections_only_when_set():
    existing = ('lead', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger',
                *(k for k in VR.of('bass') if k not in ('bass_walk_expr', 'bass_boomchick', 'bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap', 'bass_slap_expr', 'bass_bossa', 'bass_bossa_expr', 'bass_arp', 'bass_arp_high', 'bass_arp_expr', 'bass_arp_high_expr', 'bass_melody_expr', 'bass_melody_octaves', 'bass_melody_octaves_expr', 'bass_melody_slap', 'bass_melody_slap_expr', 'bass_expr', 'bass_high_expr', 'bass_hymn', 'bass_stem')))
    assert not any(VR.VARIANTS[k].sections for k in existing)       # the existing variants keep their sections
    assert VR.VARIANTS['rhythm_arp'].sections                       # the new ones (step 9 on) split the verses
    assert VR.VARIANTS['rhythm_arp_expr'].sections
    assert VR.VARIANTS['rhythm_travis'].sections
    assert VR.VARIANTS['rhythm_roll'].sections
    assert VR.VARIANTS['rhythm_chug'].sections
    assert VR.VARIANTS['rhythm_bossa'].sections
    assert VR.VARIANTS['rhythm_bossa_expr'].sections
    assert VR.VARIANTS['rhythm_pattern'].sections
    assert VR.VARIANTS['rhythm_full'].sections
    assert VR.VARIANTS['rhythm_boomchick'].sections
    assert VR.VARIANTS['rhythm_carter'].sections
    assert VR.VARIANTS['rhythm_walk_comp'].sections
    assert VR.VARIANTS['rhythm_ska'].sections
    assert VR.VARIANTS['rhythm_funk'].sections
    assert VR.VARIANTS['rhythm_triads'].sections
    assert VR.VARIANTS['rhythm_harmonics'].sections
    assert VR.VARIANTS['lead_expr'].sections
    assert VR.VARIANTS['lead_harmony'].sections
    assert VR.VARIANTS['lead_ska'].sections
    assert VR.VARIANTS['lead_chord_melody'].sections
    assert VR.VARIANTS['lead_descant'].sections
    assert VR.VARIANTS['lead_tremolo'].sections
    assert VR.VARIANTS['lead_fills'].sections
    assert VR.VARIANTS['bass_melody_expr'].sections
    assert VR.VARIANTS['bass_expr'].sections
    assert VR.VARIANTS['bass_high_expr'].sections
    assert VR.VARIANTS['bass_hymn'].sections
    assert VR.VARIANTS['bass_boomchick'].sections
    assert VR.VARIANTS['bass_arp'].sections
    assert VR.VARIANTS['bass_eighths'].sections
    assert VR.VARIANTS['bass_octaves'].sections
    assert VR.VARIANTS['bass_slap'].sections
    assert VR.VARIANTS['bass_bossa'].sections
    assert VR.VARIANTS['bass_bossa_expr'].sections
    assert dataclasses.replace(VR.VARIANTS['lead'], sections=True).sections


def test_fingerprint_includes_the_song_text(monkeypatch, tmp_path):
    monkeypatch.setattr(sjj_rs, '_jwpub_files', lambda lang, data: {})
    monkeypatch.setattr(sjj_rs, 'code_hash', lambda: 'C')
    text = tmp_path / 'mp3' / 'sjjm_H_005_text.json'
    text.parent.mkdir()
    text.write_text(json.dumps({'paragraphs': {}}), encoding='utf-8')
    got = sjj_rs.input_fingerprint(5, 'H', tmp_path, tmp_path / 'm', tmp_path / 'x', tmp_path / 'r', False, False)
    assert set(got) == {'text', 'code', 'audio', 'check_audio', 'packages'}


def test_text_marks_leading_label_ids_and_unknown_paragraphs_in_between():
    # a label with the id 0 / -1 before the first line counts (the search starts below every id)
    assert S.text_marks([line(1, 1, 0.0)], {0: '(REFRÉN)', 1: 'a'}) == [(Fr(0), 'chorus')]
    assert S.text_marks([line(0, 1, 0.0)], {-1: '(REFRÉN)', 0: 'a'}) == []
    # a line whose paragraph is unknown is skipped, the lines after it still count
    texts = {1: '(REFRÉN)', 2: 'a'}
    assert S.text_marks([line(99, 1, 0.0), line(2, 1, 4.0)], texts) == [(Fr(4), 'chorus')]


def test_text_marks_label_ranges_are_open_and_a_pending_label_survives_an_unmatched_line():
    # the previous line's own paragraph (a label) and the line's own paragraph are not between them
    assert S.text_marks([line(1, 1, 0.0), line(2, 1, 4.0)], {1: '(REFRÉN)', 2: 'b'}) == []
    assert S.text_marks([line(2, 1, 4.0)], {1: 'a', 2: '(REFRÉN)'}) == []
    # a label passes through a line without a position to the next line without a label in between
    texts = {1: 'a', 2: '(REFRÉN)', 3: 'b', 4: 'c'}
    assert S.text_marks([line(1, 1, 0.0), line(3, 1, None), line(4, 1, 8.0)], texts) == [(Fr(8), 'chorus')]


def test_text_marks_positions_are_rounded_to_96ths():
    assert S.text_marks([line(2, 1, 1 / 97)], {1: '(REFRÉN)', 2: 'a'}) == [(Fr(1, 96), 'chorus')]


def test_text_sections_a_jump_without_a_mark_takes_the_last_mark_before_it():
    # jump forward (measure 4 follows printed measure 2): it keeps the name of the last of three marks
    song = fake_song([0, 1, 2, 3, 5])
    marks = [(Fr(4), 'chorus'), (Fr(8), 'bridge'), (Fr(12), 'verse')]
    assert S.text_sections(song, marks) == [(0, 'verse'), (4, 'chorus'), (8, 'bridge'), (12, 'verse')]
    # a mark exactly at the first measure is its label: a later verse in another key is still the first verse
    song = fake_song([0, 1, 2, 3], keys=[0, 0, 2, 2])
    assert S.text_sections(song, [(Fr(0), 'chorus'), (Fr(8), 'verse')]) == [(0, 'chorus'), (8, 'verse')]


def test_mismatch_lists_the_bars_in_order_of_position():
    song = fake_song([0, 1, 2, 3])
    score = [(Fr(0), 'chorus'), (Fr(8), 'bridge')]
    text = [(Fr(4), 'chorus'), (Fr(12), 'bridge')]
    assert S.mismatch(song, score, text) == (
        'sections of the score and the song text differ: only the score marks chorus at bar 1, bridge at bar 3; '
        'only the song text marks chorus at bar 2, bridge at bar 4')


def test_in_segment_a_section_starting_exactly_at_the_segment_start_is_in_effect():
    steps = [(Fr(0), 'verse'), (Fr(8), 'chorus')]
    assert S.in_segment(steps, Fr(8), Fr(16)) == [(8, 'chorus')]
