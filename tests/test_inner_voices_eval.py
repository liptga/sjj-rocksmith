"""tools/inner_voices_eval.py on synthetic songs (the real run needs the 164 MusicXML files)."""
import json
from collections import Counter
from fractions import Fraction as Fr
from types import SimpleNamespace

from music21 import chord, harmony, meter, note, stream

import inner_voices_eval as IE
from conftest import custom_score
from sjjrs import arrange as AR


def _ch(*pitches, ql=1.0):
    return chord.Chord(list(pitches), quarterLength=ql)


def four_part(path):
    """A two-bar four-part song: soprano + alto on the right hand, tenor + bass on the left."""
    rh = [[(0, _ch(72, 67, ql=2)), (2, _ch(74, 65)), (3, _ch(72, 64))],
          [(0, _ch(71, 62, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(72, 60))]]
    lh = [[(0, _ch(60, 48)), (1, _ch(59, 43)), (2, _ch(57, 41)), (3, _ch(55, 48))],
          [(0, _ch(55, 43, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(60, 48))]]
    return custom_score(path, rh, lh)


def lead_sheet(path):
    """A one-staff song (melody + chord symbols): a lead sheet, two bars of C and G7."""
    sc, p = stream.Score(), stream.Part()
    for number, (figure, pitches) in enumerate((('C', (72, 67, 64, 67)), ('G7', (71, 74, 77, 72))), 1):
        m = stream.Measure(number=number)
        if number == 1:
            m.insert(0, meter.TimeSignature('4/4'))
        m.insert(0, harmony.ChordSymbol(figure))
        for i, midi in enumerate(pitches):
            m.insert(i, note.Note(midi, quarterLength=1))
        p.append(m)
    sc.insert(0, p)
    sc.write('musicxml', fp=str(path), makeNotation=False)


def test_positions():
    assert [IE.position(f) for f in (0, 4, 5, 8, 9, 12, 13, 20)] == ['0-4', '0-4', '5-8', '5-8', '9-12', '9-12',
                                                                      '>12', '>12']


def test_part_stats_count_strums_and_notes():
    part = SimpleNamespace(templates=[SimpleNamespace(frets=(-1, -1, -1, -1, 5, 3)),
                                      SimpleNamespace(frets=(-1, -1, 10, 9, -1, -1))],
                           strums=[SimpleNamespace(chord=0), SimpleNamespace(chord=1), SimpleNamespace(chord=1)],
                           notes=[SimpleNamespace(fret=2), SimpleNamespace(fret=14)],
                           info={'events': 6, 'templates': 2, 'highest_fret': 14, 'dropped_notes': 1})
    assert IE.event_frets(part) == [5, 10, 10, 2, 14]
    stats = IE.part_stats(part)
    assert stats == {'events': 6, 'templates': 2, 'highest_fret': 14, 'dropped_notes': 1,
                     'positions': Counter({'9-12': 2, '5-8': 1, '0-4': 1, '>12': 1})}
    part.info.update(bass_moved=3, bass_dropped=4)
    assert IE.part_stats(part)['bass_moved'] == 3
    assert IE.part_stats(part)['bass_dropped'] == 4


def test_three_note_events_count_before_the_bass_moves_or_drops(monkeypatch):
    lines = {'alto': [(Fr(0), Fr(3), 64)], 'tenor': [(Fr(0), Fr(3), 60)],
             'bass': [(Fr(0), Fr(1), 48), (Fr(1), Fr(2), 60), (Fr(2), Fr(3), 28)]}
    monkeypatch.setattr(IE.AR, '_voice_lines', lambda song: (lines, False))
    # three pitches, a unison of bass and tenor (two pitches), three pitches again (the low bass lifted to E2)
    assert [len(p) for _s, _e, p in AR.bass_voice_events(lines)[0]] == [3, 2, 3]
    assert IE.three_note_events(None) == 2
    lines['alto'] = [(Fr(0), Fr(3), 79)]                    # G5: no hand holds it with a bass, both basses dropped
    events, _moved, dropped = AR.bass_voice_events(lines)
    assert [len(p) for _s, _e, p in events] == [2, 2, 2]
    assert dropped == 2
    assert IE.three_note_events(None) == 2
    monkeypatch.setattr(IE.AR, '_voice_lines', lambda song: (None, True))
    assert IE.three_note_events(None) == 0                  # no voices at all


def _stats(events, dropped, positions, **bass):
    return {'events': events, 'templates': 1, 'highest_fret': max(positions), 'dropped_notes': dropped,
            'positions': Counter(IE.position(f) for f in positions), **bass}


def _rows():
    def song(dropped, frets, bass_dropped, three):
        return {'rhythm_voices_simple': _stats(2, 0, [1, 2]), 'rhythm_voices': _stats(len(frets), dropped, frets),
                'rhythm_voices_bass': _stats(4, dropped, [3, 6, 7, 9], bass_moved=1, bass_dropped=bass_dropped,
                                             three_note=three)}
    return [(1, song(0, [1, 2, 3], 0, 10)), (2, song(5, [13, 14, 2], 2, 10)), (3, song(1, [6], 0, 0))]


def test_totals_and_worst():
    t = IE.totals(_rows(), 'rhythm_voices')
    assert (t['songs'], t['events'], t['dropped_notes'], t['highest_fret']) == (3, 7, 6, 14)
    assert t['positions'] == Counter({'0-4': 4, '>12': 2, '5-8': 1})
    t = IE.totals(_rows(), 'rhythm_voices_bass')
    assert (t['bass_moved'], t['bass_dropped'], t['three_note']) == (3, 2, 20)
    assert IE.worst(_rows(), 'rhythm_voices', 'dropped_notes') == [(2, 5), (3, 1)]       # zero counts left out
    assert IE.worst(_rows(), 'rhythm_voices_bass', 'bass_moved', k=2) == [(1, 1), (2, 1)]  # ties by song number


def test_warnings_name_the_stop_conditions():
    assert IE.warnings(_rows()) == ['rhythm_voices_bass drops the bass in 10.0 % of its 20 three-note events',
                                    'rhythm_voices plays 28.6 % of its events above fret 12']
    rows = [(1, _rows()[0][1])]
    assert IE.warnings(rows) == []
    rows[0][1]['rhythm_voices_bass']['three_note'] = 0
    assert IE.warnings(rows) == []                          # no three-note events: no share
    assert IE.warnings([]) == []


def test_report():
    text = IE.report(_rows())
    assert 'rhythm_voices: songs 3, events 7, templates 3, highest fret 14, dropped_notes 6' in text
    assert '  positions: 0-4 57.1 %  5-8 14.3 %  9-12 0.0 %  >12 28.6 %' in text
    assert 'three-note events 20, bass_moved 3 (15.0 %), bass_dropped 2 (10.0 %)' in text
    assert '  worst dropped_notes: 2 (5), 3 (1)' in text
    assert '  worst bass_dropped: 2 (2)' in text
    assert 'WARNING: rhythm_voices plays 28.6 %' in text
    assert 'worst bass_moved' not in text.split('rhythm_voices_bass')[0]      # bass counts only for the bass variant
    assert '  worst dropped_notes: -' in IE.report([(1, _rows()[0][1])])


def test_main_on_a_folder(tmp_path, capsys):
    folder = tmp_path / 'musicxml_H'
    folder.mkdir()
    sg = four_part(folder / '001_Dal.musicxml')
    lead_sheet(folder / '152_Lead.musicxml')
    (folder / 'report.json').write_text(json.dumps([{'number': 1, 'title': 'Dal', 'lyric_lines': 2}]),
                                        encoding='utf-8')
    songs = IE.load_songs(folder)
    assert [(s.number, s.is_lead_sheet) for s in songs] == [(1, False), (152, True)]
    assert [s.number for s in IE.load_songs(folder, lead_sheets=False)] == [1]
    lead_folder = tmp_path / 'musicxml_lead_H'              # where leadsheet.py writes the lead sheets
    lead_folder.mkdir()
    lead_sheet(lead_folder / '153_Lead.musicxml')
    (lead_folder / 'report_lead.json').write_text(json.dumps([{'number': 153, 'title': 'Lead'}]), encoding='utf-8')
    both = IE.load_songs(folder)
    assert [s.number for s in both] == [1, 152, 153]
    assert both[2].title == 'Lead'
    assert [s.number for s in IE.load_songs(folder, lead_sheets=False)] == [1]
    assert [s.number for s in IE.load_songs(lead_folder)] == [153]   # not a musicxml_<lang> folder: no sibling
    (lead_folder / '153_Lead.musicxml').unlink()
    stats = IE.song_stats(sg)
    part = AR.build_rhythm_voices(sg)
    assert stats['rhythm_voices']['events'] == part.info['events'] > 0
    assert sum(stats['rhythm_voices']['positions'].values()) == len(part.strums) + len(part.notes)
    assert stats['rhythm_voices_bass']['three_note'] > 0
    assert 'bass_dropped' in stats['rhythm_voices_bass']
    lead = IE.song_stats(songs[1])                          # the generated voices of the lead sheet
    assert lead['rhythm_voices']['events'] > 0
    assert lead['rhythm_voices_bass']['three_note'] > 0
    IE.main([str(folder)])
    out = capsys.readouterr().out
    four_parts, lead_sheets = out.split('== lead sheets (1 songs)')
    assert four_parts.startswith('== four-part songs (1 songs)')
    assert 'rhythm_voices_simple: songs 1' in four_parts
    assert 'rhythm_voices_bass: songs 1' in lead_sheets
    IE.main([str(folder), '--four-part-only'])
    assert 'lead sheets' not in capsys.readouterr().out


def test_split_totals_the_four_part_songs_and_the_lead_sheets_apart(monkeypatch):
    songs = [SimpleNamespace(number=n, is_lead_sheet=n > 151) for n in (1, 152, 2, 153, 154)]
    monkeypatch.setattr(IE, 'song_stats', lambda song, max_fret=12: _rows()[song.number % 3][1])
    groups = IE.split(songs)
    assert [(t, [n for n, _s in rows]) for t, rows in groups] == [('four-part songs', [1, 2]),
                                                                    ('lead sheets', [152, 153, 154])]
    assert IE.totals(groups[0][1], 'rhythm_voices')['events'] == 3 + 1   # songs 1, 2 -> rows 2 and 3 of _rows
    t = IE.totals(groups[1][1], 'rhythm_voices_bass')
    assert (t['songs'], t['three_note'], t['bass_dropped']) == (3, 20, 2)
    text = IE.group_report(groups)
    assert text.startswith('== four-part songs (2 songs)\nrhythm_voices_simple: songs 2')
    assert '== lead sheets (3 songs)\nrhythm_voices_simple: songs 3' in text
    assert IE.split(songs[:1]) == [('four-part songs', groups[0][1][:1])]   # no lead sheet: no group


def test_main_defaults_to_the_generated_folder(tmp_path, monkeypatch, capsys):
    (tmp_path / 'musicxml_H').mkdir()
    monkeypatch.setattr(IE.config, 'load', lambda path=None: {})
    monkeypatch.setattr(IE.config, 'gen_dir', lambda cfg: tmp_path)
    IE.main([])
    out = capsys.readouterr().out
    assert 'rhythm_voices: songs 0, events 0' in out
    assert 'lead sheets' not in out
