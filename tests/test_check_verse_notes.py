"""check_verse_notes.py: syllables of different verses must sit on the same note."""
import re
from types import SimpleNamespace

import pytest

import check_verse_notes as C
import sjj_extract as X

HEAD = ('<?xml version="1.0"?><score-partwise><part-list/><part id="P1">'
        '<measure number="1"><attributes><divisions>2</divisions></attributes>')
TAIL = '</measure></part></score-partwise>'


def note(step, voice, lyrics, chord=False, dur=2):
    lyr = ''.join(f'<lyric number="{v}"><text>{t}</text></lyric>' for v, t in lyrics.items())
    return (f'<note>{"<chord/>" if chord else ""}<pitch><step>{step}</step><octave>4</octave></pitch>'
            f'<duration>{dur}</duration><voice>{voice}</voice>{lyr}</note>')


def write(tmp_path, body, name='001_x.musicxml'):
    p = tmp_path / name
    p.write_text(HEAD + body + TAIL, encoding='utf-8')
    return p


def test_same_notes_are_clean(tmp_path):
    p = write(tmp_path, note('C', 1, {1: 'a', 2: 'b'}) + note('D', 1, {1: 'c', 2: 'd'}))
    assert C.check_song(p) == []


def test_syllable_on_another_voice_is_flagged(tmp_path):
    body = (note('C', 1, {1: 'a'}) + note('E', 2, {2: 'b'}, chord=True) + '<backup><duration>2</duration></backup>')
    findings = C.check_song(write(tmp_path, body))
    assert {(f['verse'], f['kind']) for f in findings} == {(1, 'other-voice'), (2, 'other-voice')}
    second = next(f for f in findings if f['verse'] == 2)
    assert second['voice'] == 2
    assert second['text'] == 'b'


def test_shifted_syllable_is_other_onset(tmp_path):
    body = note('C', 1, {1: 'a'}) + note('D', 1, {2: 'b'}) + note('E', 1, {1: 'c', 2: 'd'})
    kinds = {(f['verse'], f['kind']) for f in C.check_song(write(tmp_path, body))}
    assert (1, 'other-onset') in kinds
    assert (2, 'other-onset') in kinds


def test_lonely_syllable_is_extra(tmp_path):
    body = note('C', 1, {1: 'a', 2: 'b'}, dur=8) + note('D', 1, {1: 'c'}, dur=8)
    kinds = {f['kind'] for f in C.check_song(write(tmp_path, body))}
    assert kinds == {'extra'}


def test_hyphenated_token_is_marked(tmp_path):
    body = note('C', 1, {1: 'szol-gal'}) + note('D', 1, {2: 'x'}) + note('E', 1, {1: 'c', 2: 'd'})
    assert any(f['hyphen'] for f in C.check_song(write(tmp_path, body)))


def test_lines_collect_lyrics_in_time_order(tmp_path):
    p = write(tmp_path, note('C', 1, {1: 'a'}) + '<backup><duration>2</duration></backup>' + note('E', 2, {1: 'b'}))
    lines = {}
    C.check_song(p, lines)
    assert [t for (_, _, _, t) in lines[(0, 1)]] == ['a', 'b']


def test_main_prints_findings(tmp_path, capsys, monkeypatch):
    write(tmp_path, note('C', 1, {1: 'a'}) + note('D', 1, {2: 'b'}) + note('E', 1, {1: 'c', 2: 'd'}))
    monkeypatch.setattr('sys.argv', ['check_verse_notes.py', str(tmp_path)])
    C.main()
    out = capsys.readouterr().out
    assert '001_x.musicxml' in out
    assert 'TOTAL' in out
    assert '[other-onset]' in out


def test_main_without_findings(tmp_path, capsys, monkeypatch):
    write(tmp_path, note('C', 1, {1: 'a', 2: 'b'}))
    monkeypatch.setattr('sys.argv', ['check_verse_notes.py', str(tmp_path), '-s', '1', '--skip-hyphen', '--same-count'])
    C.main()
    assert 'no findings' in capsys.readouterr().out


def ev(x):
    return SimpleNamespace(x=x, lyrics={})


def test_refrain_pickup_is_shared_by_all_verses():
    a = ev(0)
    a.lyrics = {1: ('id.', 'end'), 2: ('don.', 'end')}     # both verses ended with a full stop
    c = ev(20)
    c.lyrics = {2: ('A', 'single')}
    d = ev(30)
    d.lyrics = {2: ('ke', 'single')}
    e = ev(40)
    e.lyrics = {1: ('x', 'single'), 2: ('y', 'single')}
    X.share_refrain_pickup([a, c, d, e], 0, 2)
    assert c.lyrics == {1: ('A', 'single'), 2: ('A', 'single')}
    assert d.lyrics == {1: ('ke', 'single'), 2: ('ke', 'single')}      # the refrain goes on in that row
    assert e.lyrics == {1: ('x', 'single'), 2: ('y', 'single')}        # until the verses' own text resumes


def test_lowercase_or_unfinished_sentence_is_not_shared():
    a = ev(0)
    a.lyrics = {1: ('id', 'end'), 2: ('don.', 'end')}      # verse 1 has no full stop
    c = ev(20)
    c.lyrics = {2: ('A', 'single')}
    X.share_refrain_pickup([a, c], 0, 2)
    assert c.lyrics == {2: ('A', 'single')}
    low = ev(20)
    low.lyrics = {2: ('a', 'single')}
    a.lyrics = {1: ('id.', 'end'), 2: ('don.', 'end')}
    X.share_refrain_pickup([a, low], 0, 2)
    assert low.lyrics == {2: ('a', 'single')}


def test_refrain_pickup_without_lyrics_does_nothing():
    X.share_refrain_pickup([ev(0)], 0, 3)


# ------------------------------------------------------------------------------------------- exact values

import xml.etree.ElementTree as ET  # noqa: E402


def pitch_el(step, octave, alter=None):
    a = f'<alter>{alter}</alter>' if alter is not None else ''
    return ET.fromstring(f'<pitch><step>{step}</step>{a}<octave>{octave}</octave></pitch>')


def test_midi_of_every_step_octave_and_alteration():
    assert C.midi(None) is None
    assert [C.midi(pitch_el(s, 4)) for s in 'CDEFGAB'] == [60, 62, 64, 65, 67, 69, 71]
    assert C.midi(pitch_el('C', 5)) == 72
    assert C.midi(pitch_el('C', 0)) == 12
    assert C.midi(pitch_el('B', 3, -1)) == 58
    assert C.midi(pitch_el('F', 4, '1')) == 66


def test_measure_notes_reads_onsets_voices_chords_rests_backup_forward_and_lyrics():
    m = ET.fromstring(
        '<measure>'
        '<note><pitch><step>C</step><octave>4</octave></pitch><duration>2</duration><voice>1</voice>'
        '<lyric number="1"><text>a</text></lyric><lyric number="x"><text>no</text></lyric><lyric number="2"/></note>'
        '<note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>2</duration></note>'
        '<note><rest/><duration>2</duration></note>'
        '<note><pitch><step>D</step><octave>4</octave></pitch><duration>4</duration><voice>1</voice>'
        '<lyric><text>b</text></lyric></note>'
        '<backup><duration>8</duration></backup>'
        '<note><pitch><step>G</step><octave>3</octave></pitch><duration>2</duration><voice>2</voice></note>'
        '<forward><duration>2</duration></forward>'
        '<note><pitch><step>A</step><octave>3</octave></pitch><duration>2</duration><voice>2</voice></note>'
        '</measure>')
    got = C.measure_notes(m, 2)
    assert got == [(0.0, 1, 60, {1: 'a'}), (0.0, 1, 64, {}), (2.0, 1, 62, {1: 'b'}),
                   (0.0, 2, 55, {}), (2.0, 2, 57, {})]


def test_measure_notes_without_duration_voice_or_pitch():
    m = ET.fromstring('<measure><note><unpitched/></note><note><pitch><step>C</step><octave>4</octave></pitch>'
                      '<duration>1</duration></note></measure>')
    got = C.measure_notes(m, 1)
    assert got[0][2] is None
    assert got[0][1] == 1
    assert got[1][:3] == (0.0, 1, 60)     # a zero-length note takes no time


SCORE = '''<score-partwise><part id="P1">
<measure number="1"><attributes><divisions>1</divisions></attributes>
%s
</measure>
<measure number="2"><print new-system="yes"/>
%s
</measure>
<measure number="3"><print new-system="no"/>%s</measure>
</part></score-partwise>'''


def n(step, voice, dur, *lyrics):
    ly = ''.join(f'<lyric number="{v}"><text>{t}</text></lyric>' for v, t in lyrics)
    return (f'<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>{dur}</duration>'
            f'<voice>{voice}</voice>{ly}</note>')


def test_check_song_classifies_findings_numbers_the_systems_and_fills_the_lines(tmp_path):
    m1 = n('C', 1, 1, (1, 'a'), (2, 'b')) + n('D', 1, 1, (1, 'c'))                       # verse 2 has no syllable on D
    m2 = n('E', 1, 1, (1, 'x'), (2, 'y')) + '<backup><duration>1</duration></backup>' + n('G', 2, 1, (2, 'z'))
    p = tmp_path / '001_x.musicxml'
    p.write_text(SCORE % (m1, m2, ''), encoding='utf-8')
    lines = {}
    found = C.check_song(p, lines)
    kinds = {(f['measure'], f['verse'], f['text']): f['kind'] for f in found}
    assert kinds == {('1', 1, 'c'): 'other-onset', ('2', 2, 'z'): 'other-voice'}
    z = next(f for f in found if f['text'] == 'z')
    assert (z['system'], z['verse'], z['ref_verse'], z['onset'], z['voice'], z['pitch']) == (1, 2, 1, 0.0, 2, 67)
    assert z['same_count'] is False
    assert z['hyphen'] is False
    assert z['near'] == [(0.0, 1, 'x')]
    assert lines[(0, 1)] == [('1', 0.0, 1, 'a'), ('1', 1.0, 1, 'c')]
    assert lines[(1, 2)] == [('2', 0.0, 1, 'y'), ('2', 0.0, 2, 'z')]


def test_check_song_flags_a_hyphenated_token_and_a_syllable_with_no_neighbour(tmp_path):
    m = n('C', 1, 1, (1, 'te-szt')) + n('D', 1, 1, (2, 'b')) + n('E', 1, 4, (1, 'c'), (2, 'd'))
    p = tmp_path / '002_x.musicxml'
    p.write_text(SCORE % (m, n('F', 1, 1), ''), encoding='utf-8')
    found = {(f['verse'], f['text']): f for f in C.check_song(p)}
    t = found[(1, 'te-szt')]
    assert (t['kind'], t['hyphen'], t['same_count'], t['onset']) == ('other-onset', True, True, 0.0)
    assert t['near'] == [(1.0, 1, 'b')]
    b = found[(2, 'b')]
    assert (b['kind'], b['hyphen'], b['onset']) == ('other-onset', True, 1.0)      # the hyphen of a neighbour counts
    assert (1, 'c') not in found
    assert (2, 'd') not in found                  # the same onset: no finding
    far = tmp_path / '003_x.musicxml'
    far.write_text(SCORE % (n('C', 1, 1, (1, 'a')) + n('D', 1, 4, (2, 'b')), n('F', 1, 1), ''), encoding='utf-8')
    kinds = {(f['verse'], f['text']): f['kind'] for f in C.check_song(far)}
    assert kinds == {(1, 'a'): 'other-onset', (2, 'b'): 'other-onset'}
    far.write_text(SCORE % (n('C', 1, 1, (1, 'a')) + n('D', 1, 4, (1, 'c')) + n('E', 1, 4, (2, 'b')), n('F', 1, 1), ''),
                   encoding='utf-8')
    assert {(f['verse'], f['text']): f['kind'] for f in C.check_song(far)}[(2, 'b')] == 'extra'


# ------------------------------------------------------------------------------------------- mutation step 167

def score(*measures, divisions=1, systems=()):
    out = '<score-partwise><part id="P1">'
    for i, body in enumerate(measures, 1):
        attrs = f'<attributes><divisions>{divisions}</divisions></attributes>' if divisions and i == 1 else ''
        pr = '<print new-system="yes"/>' if i in systems else ''
        out += f'<measure number="{i}">{attrs}{pr}{body}</measure>'
    return out + '</part></score-partwise>'


def run(tmp_path, xml, lines=None):
    p = tmp_path / '001_x.musicxml'
    p.write_text(xml, encoding='utf-8')
    return C.check_song(p, lines)


def test_measure_notes_chord_first_and_chord_after_backup_start_at_the_right_onset():
    first = ET.fromstring('<measure><note><chord/><pitch><step>C</step><octave>4</octave></pitch>'
                          '<duration>1</duration></note></measure>')
    assert C.measure_notes(first, 1)[0][0] == 0.0
    after = ET.fromstring('<measure><note><pitch><step>C</step><octave>4</octave></pitch><duration>2</duration></note>'
                          '<backup><duration>2</duration></backup>'
                          '<note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration></note>'
                          '</measure>')
    assert [x[0] for x in C.measure_notes(after, 1)] == [0.0, 0.0]


def test_check_song_default_divisions_is_one_and_systems_count_up(tmp_path):
    lines = {}
    run(tmp_path, score(n('C', 1, 1, (1, 'a')) + n('D', 1, 1, (1, 'b')), n('E', 1, 1, (1, 'c')),
                        n('F', 1, 1, (1, 'd')), divisions=None, systems=(2, 3)), lines)
    assert lines == {(0, 1): [('1', 0.0, 1, 'a'), ('1', 1.0, 1, 'b')], (1, 1): [('2', 0.0, 1, 'c')],
                     (2, 1): [('3', 0.0, 1, 'd')]}


def test_lines_are_sorted_by_onset_then_voice_and_keep_the_order_of_equal_keys(tmp_path):
    chord = ('<note><chord/><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice>'
             '<lyric number="1"><text>low</text></lyric></note>')
    m1 = (n('G', 2, 1, (1, 'z')) + '<backup><duration>1</duration></backup>' + n('E', 1, 1, (1, 'a'))
          + n('F', 1, 1, (1, 'c')))
    m2 = n('G', 1, 1, (1, 'high')) + chord
    lines = {}
    run(tmp_path, score(m1, m2, systems=(2,)), lines)
    assert [t for (_, _, _, t) in lines[(0, 1)]] == ['a', 'z', 'c']
    assert [t for (_, _, _, t) in lines[(1, 1)]] == ['high', 'low']


def test_a_measure_with_one_verse_does_not_stop_the_check(tmp_path):
    m1 = n('C', 1, 1, (1, 'a'))
    m2 = n('C', 1, 1, (1, 'a')) + n('D', 1, 1, (2, 'b'))
    found = run(tmp_path, score(m1, m2))
    assert {f['measure'] for f in found} == {'2'}


def test_onsets_one_microquarter_apart_are_different_onsets(tmp_path):
    body = n('C', 1, 1, (1, 'a')) + n('D', 1, 1, (2, 'b'))
    found = run(tmp_path, score(body, divisions=1000000))
    assert {(f['verse'], f['kind']) for f in found} == {(1, 'other-onset'), (2, 'other-onset')}


def test_same_onset_on_another_voice_at_a_late_onset_is_other_voice(tmp_path):
    body = (n('C', 1, 1) + n('D', 1, 1, (1, 'a')) + '<backup><duration>1</duration></backup>' + n('E', 2, 1, (2, 'b')))
    found = {f['verse']: f['kind'] for f in run(tmp_path, score(body))}
    assert found == {1: 'other-voice', 2: 'other-voice'}


def test_near_is_measured_as_a_distance_not_a_sum(tmp_path):
    body = n('C', 1, 2) + n('D', 1, 1, (1, 'a')) + n('E', 1, 1, (2, 'b'))
    found = {f['verse']: f for f in run(tmp_path, score(body))}
    assert found[1]['kind'] == 'other-onset'
    assert found[1]['near'] == [(3.0, 1, 'b')]
    assert found[2]['kind'] == 'other-onset'
    assert found[2]['near'] == [(2.0, 1, 'a')]


def test_neighbour_in_voice_one_makes_a_voice_two_syllable_other_voice(tmp_path):
    body = (n('C', 1, 1, (2, 'a')) + n('D', 1, 1) + '<backup><duration>2</duration></backup>'
            + '<forward><duration>1</duration></forward>' + n('E', 2, 1, (1, 'b')))
    found = {f['verse']: f['kind'] for f in run(tmp_path, score(body))}
    assert found == {1: 'other-voice', 2: 'other-onset'}


# ------------------------------------------------------------------------------------------- mutation step 168

def song_dir(tmp_path):
    m_shift = n('C', 1, 1, (1, 'a')) + n('D', 1, 1, (2, 'b')) + n('E', 1, 1, (1, 'c'), (2, 'd'))        # 2 = 2 syllables
    m_voice = (n('C', 1, 1, (2, 'a')) + n('D', 1, 1) + '<backup><duration>2</duration></backup>'
               + '<forward><duration>1</duration></forward>' + n('E', 2, 1, (1, 'b')))
    uneven = n('C', 1, 1, (1, 'a')) + n('D', 1, 1, (2, 'b')) + n('E', 1, 1, (1, 'c'))                   # 2 against 1
    hyph = n('C', 1, 1, (1, 'sz-g')) + n('D', 1, 1, (2, 'b')) + n('E', 1, 1, (1, 'c'), (2, 'd'))
    (tmp_path / '001_x.musicxml').write_text(score(m_shift, m_voice, systems=(1, 2)), encoding='utf-8')
    (tmp_path / '002_x.musicxml').write_text(score(uneven), encoding='utf-8')
    (tmp_path / '003_x.musicxml').write_text(score(hyph), encoding='utf-8')
    (tmp_path / 'report.json').write_text('[{"file": "001_x.musicxml", "pages": [4, 5]}]', encoding='utf-8')


def run_main(monkeypatch, capsys, tmp_path, *args):
    monkeypatch.setattr('sys.argv', ['check_verse_notes.py', str(tmp_path), *args])
    rc = C.main()
    return rc, capsys.readouterr().out


def test_main_full_output(tmp_path, capsys, monkeypatch):
    song_dir(tmp_path)
    rc, out = run_main(monkeypatch, capsys, tmp_path)
    assert rc == 0
    near = 'in verse %d the syllables nearby are: %s   [%s]\n'
    assert out == (
        '\n=== 001_x.musicxml   (PDF page 4, 5)\n'
        '  printed line #1, measure 1  ([..] = the questioned syllable):\n'
        '    verse 1: [a] c\n    verse 2: [b] d\n'
        '      -> verse 1 "a" stands on the note at 0q (voice 1, pitch 60); ' + near % (2, '"b" (1q)', 'other-onset')
        + '      -> verse 2 "b" stands on the note at 1q (voice 1, pitch 62); '
        + near % (1, '"a" (0q), "c" (2q)', 'other-onset')
        + '  printed line #2, measure 2  ([..] = the questioned syllable):\n'
        '    verse 1: [b]\n    verse 2: [a]\n'
        '      -> verse 1 "b" stands on the note at 1q (voice 2, pitch 64); ' + near % (2, '"a" (0q)', 'other-voice')
        + '      -> verse 2 "a" stands on the note at 0q (voice 1, pitch 60); '
        + near % (1, '"b" (1q, voice 2)', 'other-onset')
        + '\n=== 002_x.musicxml   (PDF page ?)\n'
        '  printed line #0, measure 1  ([..] = the questioned syllable):\n'
        '    verse 1: [a] [c]\n    verse 2: [b]\n'
        '      -> verse 1 "a" stands on the note at 0q (voice 1, pitch 60); ' + near % (2, '"b" (1q)', 'other-onset')
        + '      -> verse 1 "c" stands on the note at 2q (voice 1, pitch 64); ' + near % (2, '"b" (1q)', 'other-onset')
        + '      -> verse 2 "b" stands on the note at 1q (voice 1, pitch 62); '
        + near % (1, '"a" (0q), "c" (2q)', 'other-onset')
        + '\n=== 003_x.musicxml   (PDF page ?)\n'
        '  printed line #0, measure 1  ([..] = the questioned syllable):\n'
        '    verse 1: [sz-g] c\n    verse 2: [b] d\n'
        '      -> verse 1 "sz-g" stands on the note at 0q (voice 1, pitch 60); ' + near % (2, '"b" (1q)', 'other-onset')
        + '      -> verse 2 "b" stands on the note at 1q (voice 1, pitch 62); '
        + near % (1, '"sz-g" (0q), "c" (2q)', 'other-onset')
        + "\nTOTAL {'other-onset': 8, 'other-voice': 1}\n")


def files_in(out):
    return re.findall(r'^=== (\d+)_x', out, re.M)


def test_main_filters_songs_counts_hyphens_and_kinds(tmp_path, capsys, monkeypatch):
    song_dir(tmp_path)
    assert files_in(run_main(monkeypatch, capsys, tmp_path, '-s', '2', '3')[1]) == ['002', '003']
    assert files_in(run_main(monkeypatch, capsys, tmp_path, '--songs', '1')[1]) == ['001']
    assert files_in(run_main(monkeypatch, capsys, tmp_path, '--same-count')[1]) == ['001', '003']
    assert files_in(run_main(monkeypatch, capsys, tmp_path, '--skip-hyphen')[1]) == ['001', '002']
    out = run_main(monkeypatch, capsys, tmp_path, '--skip-hyphen', '--same-count')[1]
    assert files_in(out) == ['001']
    assert out.endswith("TOTAL {'other-onset': 3, 'other-voice': 1}\n")
    out = run_main(monkeypatch, capsys, tmp_path, '--kinds', 'other-voice')[1]
    assert files_in(out) == ['001']
    assert out.endswith("TOTAL {'other-voice': 1}\n")
    out = run_main(monkeypatch, capsys, tmp_path, '--kinds', 'other-voice', 'extra')[1]
    assert files_in(out) == ['001']
    assert out.endswith("TOTAL {'other-voice': 1}\n")
    assert run_main(monkeypatch, capsys, tmp_path, '--kinds')[1] == '\nTOTAL no findings\n'


def test_main_without_report_json_and_help_texts(tmp_path, capsys, monkeypatch):
    song_dir(tmp_path)
    (tmp_path / 'report.json').unlink()
    out = run_main(monkeypatch, capsys, tmp_path, '-s', '1')[1]
    assert '=== 001_x.musicxml   (PDF page ?)' in out
    monkeypatch.setenv('COLUMNS', '1000')
    monkeypatch.setattr('sys.argv', ['check_verse_notes.py', '--help'])
    with pytest.raises(SystemExit):
        C.main()
    text = capsys.readouterr().out
    assert 'Check that the verses of a song sit on the same notes.\n\nAll verses of a hymn' in text
    for frag in ('leave out findings that involve a token with an inner hyphen ("szol-gal")',
                 'only measures with equal syllable counts',
                 'default: the two kinds that contradict "stacked verses sit on the same note"; add extra'):
        assert re.search(r'(^|\s)' + re.escape(frag) + r'$', text, re.M)   # exact, not just contained


def test_main_reads_report_json_as_utf8_and_lists_one_sided_verses(tmp_path, capsys, monkeypatch):
    song_dir(tmp_path)
    seen = []
    orig = C.Path.read_text

    def spy(self, *args, **kw):
        seen.append(kw.get('encoding'))
        return orig(self, *args, **kw)
    monkeypatch.setattr(C.Path, 'read_text', spy)
    out = run_main(monkeypatch, capsys, tmp_path, '-s', '1', '--kinds', 'other-voice')[1]
    assert seen == ['utf-8']
    # only verse 1's finding survives the filter: verse 2 is just the reference verse (union, not intersection)
    assert '    verse 1: [b]\n    verse 2: a\n' in out


def test_main_extra_finding_has_a_dash_for_no_neighbours(tmp_path, capsys, monkeypatch):
    far = n('C', 1, 1, (1, 'a')) + n('D', 1, 4, (1, 'c')) + n('E', 1, 4, (2, 'b'))
    (tmp_path / '001_x.musicxml').write_text(score(far, n('F', 1, 1)), encoding='utf-8')
    rc, out = run_main(monkeypatch, capsys, tmp_path, '--kinds', 'extra')
    assert rc == 0
    assert 'in verse 1 the syllables nearby are: -   [extra]\n' in out
    assert out.endswith("TOTAL {'extra': 3}\n")
