"""tools/listening_guide.py on synthetic generation folders: every detail found, the times in the arrangement preview's time
base, the examples spread over songs, an empty generation."""
import json
import subprocess
from pathlib import Path

import pytest

import listening_guide as LG
import make_release as MR

SHIFT = 2.0
ROOT = Path(__file__).resolve().parent.parent


def note(t, fret=0, string=0, **extra):
    return {'time': t + SHIFT, 'fret': fret, 'string': string, 'sustain': '0.000', **extra}


def chord(t, cid=0, **extra):
    return {'time': t + SHIFT, 'chordId': cid, 'notes': [{'fret': 3, 'string': 0, 'sustain': '0.000', **extra}]}


def xml(notes=(), chords=(), names=('C',), phrases=()):
    def attrs(d):
        return ' '.join(f'{k}="{v}"' for k, v in d.items() if k != 'notes')
    tpl = ''.join(f'<chordTemplate chordName="{n}"/>' for n in names)
    pits = ''.join(f'<phraseIteration time="{t + SHIFT}"/>' for t in phrases)
    beats = ''.join(f'<ebeat time="{i + SHIFT}" measure="{i // 4 if i % 4 == 0 else -1}"/>' for i in range(64))
    ns = ''.join(f'<note {attrs(n)}/>' for n in notes)
    cs = ''.join(f'<chord {attrs(c)}>' + ''.join(f'<chordNote {attrs(n)}/>' for n in c['notes']) + '</chord>'
                 for c in chords)
    return (f'<song><tuning string0="0" string1="0" string2="0" string3="0"/><chordTemplates>{tpl}</chordTemplates>'
            f'<ebeats>{beats}</ebeats><phraseIterations>{pits}</phraseIterations><levels><level><notes>{ns}</notes>'
            f'<chords>{cs}</chords></level></levels></song>')


def song(gen, n, files, mode='offbeat'):
    d = gen / 'rs' / 'H' / f'{n:03d}'
    d.mkdir(parents=True)
    report = {'rocksmith_shift_s': SHIFT, 'parts': {'rhythm_ska': {'mode': mode}}}
    (d / f'{n:03d}_report.json').write_text(json.dumps(report), encoding='utf-8')
    for key, text in files.items():
        (d / f'{n:03d}_{key}.xml').write_text(text, encoding='utf-8')
    return d


def full_song():
    plain_bass = xml([note(0, 3), note(1, 3), note(4, 5), note(8, 5)])
    groove = [note(0, 0), note(1, 0, mute=1), note(2, 0)]
    busy = [note(4 + i / 4, 0, mute=1) for i in range(8)]
    hammers = [note(13, 3), note(13.25, 5, hammerOn=1), note(14, 3), note(14.25, 4, hammerOn=1)]
    fill = [note(19, 1), note(19.25, 2), note(19.5, 3)]
    return {
        **{k: xml([note(5, 12, harmonic=1)]) for k in LG.HARMONIC_PARTS},
        'rhythm_ska': xml(chords=[chord(1), chord(2)]),
        'lead_ska': xml(chords=[chord(i) for i in range(4, 8)]),
        'bass_bossa': plain_bass,
        # a half step below the note at the bar start 4; a slide at 8.5
        'bass_bossa_expr': xml([note(0, 3), note(3, 4), note(4, 5), note(8, 5), note(8.5, 6, slideTo=8)]),
        'rhythm_bossa': xml(chords=[chord(0), chord(8), chord(9), chord(12), chord(16), chord(20)], names=('C',)),
        'rhythm_bossa_expr': xml(chords=[chord(0, slideTo=4), chord(8, 1), chord(9, 1), chord(12, 2), chord(16, 3),
                                         chord(20, 4)],
                                 names=('C', 'Cadd9', 'Cmaj7', 'C6', 'Am7')),
        'bass_octaves': plain_bass,
        'bass_octaves_expr': xml([note(0, 3), note(1, 3), note(2, 0, mute=1), note(3, 4), note(4, 5),
                                  note(6, 7), note(6.25, 8), note(6.5, 9), note(8, 5, slideTo=9)]),
        'bass_slap': plain_bass,
        'bass_slap_expr': xml(groove + busy + hammers + fill, phrases=[0, 20]),
        'rhythm_funk': xml(chords=[chord(0)] + [chord(4 + i / 4) for i in range(6)]),
    }


def test_every_detail_is_found_in_the_check_tracks_time(tmp_path):
    d = song(tmp_path, 7, full_song())
    places, shift = LG.song_places(d, 7)
    got = {k: [round(t - shift, 2) for t in v] for k, v in places.items()}
    for key in LG.HARMONIC_PARTS:
        assert got[f'harmonic_{key}'] == [5]
    assert got['ska_offbeat'] == [1]
    assert got['staccato'] == [4]
    assert got['bossa_approach'] == [3]
    assert got['bossa_slide'] == [8.5]
    assert got['approach_chord'] == [0]
    assert (got['colour_9'], got['colour_maj7'], got['colour_6'], got['colour_m7']) == ([8], [12], [16], [20])
    assert got['oct_ghost'] == [2]
    assert got['oct_slide'] == [8]
    assert got['oct_approach'] == [3]
    assert got['oct_fill'] == [6]
    assert got['slap_plain'] == [0]
    assert got['slap_busy'] == [4]
    assert got['slap_b7'] == [13.25]
    assert got['slap_third'] == [14.25]
    assert 19 in got['slap_fill']
    assert got['funk_plain'] == [0]
    assert got['funk_busy'] == [4]
    assert set(places) <= {d[0] for d in LG.DETAILS}


def test_the_guide_lists_song_file_and_time(tmp_path):
    song(tmp_path, 7, full_song())
    song(tmp_path, 8, {'rhythm_ska': xml(chords=[chord(61)]), 'lead': xml()}, mode='backbeat')
    text = LG.guide(tmp_path)
    assert '2 songs' in text
    assert '- song 7: 0:01 - `rs/H/007/007_check_rhythm_ska.mp3`' in text
    assert '- song 8: 1:01 - `rs/H/008/008_check_rhythm_ska.mp3`' in text
    assert '(compare `007_check_lead_harmony.mp3`)' in text
    assert LG.VR.VARIANTS['rhythm_ska'].intro['H'] in text
    for _, key, heading, _ in LG.DETAILS:
        assert f'## {heading}' in text


def test_examples_are_spread_over_songs_and_prefer_clear_places():
    found = {1: [0, 1, 2], 2: [10], 3: [10, 30], 4: [5, 6], 5: [7], 6: [8], 7: [9]}
    assert LG.pick_songs(found, {}) == [2, 5, 6, 7, 3]
    assert LG.pick_songs(found, {2: 1, 5: 1})[:3] == [6, 7, 3]
    assert LG.pick_times([50, 0, 1, 20, 2, 40]) == [20, 40, 50]
    assert LG.pick_times([3, 1]) == [1, 3]
    assert LG.clock(125.9) == '2:05'
    assert LG.clock(-1) == '0:00'


def test_an_empty_generation_and_the_command_line(tmp_path, capsys):
    with pytest.raises(SystemExit):
        LG.main(['--gen', str(tmp_path)])
    (tmp_path / 'rs' / 'H' / '001').mkdir(parents=True)
    LG.main(['--gen', str(tmp_path)])
    out = tmp_path / 'listening-guide.md'
    assert str(out) in capsys.readouterr().out
    text = out.read_text(encoding='utf-8')
    assert '0 songs' in text
    assert text.count('No place found.') == len(LG.DETAILS)


def test_the_release_does_not_ship_the_tool():
    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    need = MR.python_files(files, lambda f: (ROOT / f).read_text(encoding='utf-8', errors='ignore'))
    assert not any('listening_guide' in f for f in need)
