import json
import shutil
import sys
from types import SimpleNamespace

import numpy as np
import librosa
import pytest
from PIL import Image

import check_rs
import sjj_rs
from conftest import module_scope, synth_pieces, synthetic_taps
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import config
from sjjrs import packages as PK
from sjjrs import taps as T
import old_layout  # noqa: E402


# ------------------------------------------------------------------------------------------- small helpers

def test_parse_songs():
    assert sjj_rs.parse_songs(['3', '10-12', '7']) == [3, 10, 11, 12, 7]
    assert sjj_rs.parse_songs([]) == []


def report(**kw):
    timing = {'n_taps': 120, 'tap_fixes': {'corrected': 1, 'removed': 0, 'ritardando?': 0, 'kept': 0, 'skipped': 0},
              'bpm_p10_p90': [90, 100], 'log': [], 'bpm_median': 95,
              'note_onsets': {k: {'hit_pct': 50, 'random_pct': 20, 'shift_s': 0.04, 'shift_hit_pct': 52, 'zero_hit_pct': 50}
                              for k in ('lead', 'bass')}}
    timing.update(kw.pop('timing', {}))
    r = {'number': 1, 'title': 'T', 'timing': timing, 'structure': [('verse', 1, 0.0, 8.0), ('verse', 2, 0.0, 8.0)],
         'capo': {'rhythm': 0, 'rhythm_simple': 2}, 'status': 'ok', 'why': [], 'intro_silent': False}
    r.update(kw)
    return r


def test_judge_ok():
    assert sjj_rs.judge(report()) == ('ok', [])


def fixes(**kw):
    return {'tap_fixes': {'corrected': 0, 'removed': 0, 'ritardando?': 0, 'kept': 0, 'skipped': 0, **kw}}


def shifted(shift, at_shift, at_zero):
    return {'note_onsets': {'lead': {'hit_pct': 30, 'random_pct': 20, 'shift_s': shift, 'shift_hit_pct': at_shift,
                                    'zero_hit_pct': at_zero},
                            'bass': {'hit_pct': 30, 'random_pct': 20, 'shift_s': 0.0, 'shift_hit_pct': 30, 'zero_hit_pct': 30}}}


@pytest.mark.parametrize('timing, text', [
    (fixes(corrected=6), '6 stray taps were corrected'),
    (fixes(**{'ritardando?': 2}), '2 line end(s) tapped late'),
    (fixes(kept=1), 'without breaking the order'),
    (shifted(0.15, 60, 10), 'lead notes fit the onsets of the recording 60% at a shift of +150 ms but 10% as tapped'),
    ({'bpm_p10_p90': [60, 120]}, 'tempo varies'),
    ({'log': ['gap of 9.0 s after verse 1: an instrumental interlude?']}, 'interlude'),
])
def test_judge_reasons(timing, text):
    status, why = sjj_rs.judge(report(timing=timing))
    assert status == 'check'
    assert any(text in w for w in why)


@pytest.mark.parametrize('timing', [
    fixes(corrected=5),
    shifted(0.09, 60, 10),                       # a shift below the ~40 ms-plus flux lag margin is not flagged
    shifted(0.15, 35, 20),                       # a shift that does not raise the hit share much is not flagged
    {'note_onsets': None},
])
def test_judge_tolerates_small_deviations(timing):
    assert sjj_rs.judge(report(timing=timing)) == ('ok', [])


def test_make_cover(tmp_path, monkeypatch):
    p = tmp_path / 'c.png'
    sjj_rs.make_cover(p, 7, 'Egy nagyon hosszú dalcím amely több sorba törik a képen belül')
    im = Image.open(p)
    assert im.size == (512, 512)
    assert im.getpixel((2, 2)) == (26, 54, 93)
    assert len({im.getpixel((x, 150)) for x in range(150, 360)}) > 1             # the number is drawn
    sjj_rs.make_cover(tmp_path / 'd.png', 136, 'Rövid')
    packages = PK.default()['packages']
    for package in packages:                                                        # one background per package
        sjj_rs.make_cover(tmp_path / f'{package["id"]}.png', 7, 'Cím', package)
        assert Image.open(tmp_path / f'{package["id"]}.png').getpixel((2, 2)) == tuple(package['rgb'])
    assert len({tuple(p['rgb']) for p in packages}) == len(packages) == 19
    sjj_rs.make_cover(tmp_path / 'own.png', 7, 'Cím', {'rgb': [1, 2, 3]})           # any colour, text computed
    assert Image.open(tmp_path / 'own.png').getpixel((2, 2)) == (1, 2, 3)
    # without the Windows / DejaVu fonts the default font is used
    from PIL import ImageFont
    real = ImageFont.truetype

    def no_font(name, *a, **k):
        if isinstance(name, str):                 # the named system fonts are missing; Pillow's own is not a name
            raise OSError('no font')
        return real(name, *a, **k)
    monkeypatch.setattr(ImageFont, 'truetype', no_font)
    sjj_rs.make_cover(tmp_path / 'e.png', 5, 'Rövid cím')
    assert (tmp_path / 'e.png').exists()
    monkeypatch.setattr(ImageFont, 'truetype', real)


# ------------------------------------------------------------------------------------------- one song, end to end

SPQ = 0.4


@pytest.fixture(scope=module_scope)
def data_dir(tmp_path_factory, long_song):
    """data/ with a 5-second-per-bar synthetic song 5: a short intro (the last bar of the tune), then two verses,
    plus the tap file that matches the audio exactly."""
    d = tmp_path_factory.mktemp('data')
    xml_dir = config.gen_dir({'data_dir': str(d)}) / 'musicxml_H'
    xml_dir.mkdir(parents=True)
    shutil.copy(long_song.path, xml_dir / long_song.path.name)
    (xml_dir / 'report.json').write_text(json.dumps(
        [{'number': 5, 'title': 'Hosszú dal', 'lyric_lines': 2, 'file': long_song.path.name}]), encoding='utf-8')
    y, starts = synth_pieces(long_song, [(40, 48), (0, 48), (0, 48)], spq=SPQ)
    mp3 = d / 'mp3'
    mp3.mkdir()
    AU.encode(mp3 / 'sjjm_H_005.mp3', np.stack([y, y], axis=1), 22050, 'mp3')
    pn, taps = synthetic_taps(long_song, spq=SPQ, t0=starts[1], gap=0.0, verses=2)
    (mp3 / 'sjjm_H_005_marks.txt').write_text(T.marks_text(taps), encoding='utf-8')
    (d / 'pn.json').write_text(json.dumps(pn), encoding='utf-8')
    return d


def put_pn(data_dir, out):
    """The paragraph notes are cached next to the output (they come from the jwpub file, which tests do not have)."""
    folder = out / 'H' / '005'
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(data_dir / 'pn.json', folder / '005_paragraph_notes.json')


@pytest.fixture(scope=module_scope)
def processed(data_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp('rs')
    put_pn(data_dir, out)
    # never the machine's own data/packages.json; the real built-in layout (the other tests here use the old one)
    saved, sjj_rs._PACKAGES = sjj_rs._PACKAGES, old_layout._real_default()
    try:
        rep = sjj_rs.process_song(5, 'H', data_dir, out)
    finally:
        sjj_rs._PACKAGES = saved
    return rep, out / 'H' / '005'


def test_process_song_check_tracks_have_one_length(processed):
    _, folder = processed
    lengths = {p.name: len(librosa.load(p, sr=None)[0]) for p in folder.glob('005_check_*.mp3')}
    assert '005_check_recording.mp3' in lengths
    assert len(set(lengths.values())) == 1, lengths


def test_process_song_writes_all_files(processed):
    rep, folder = processed
    names = {p.name for p in folder.iterdir()}
    assert {'005_lead.xml', '005_rhythm.xml', '005_bass_high.xml', '005_vocals.xml',
            '005.ogg', '005_cover.png', '005_beatmap.csv', '005_report.json', '005_paragraph_notes.json',
            '005_check_lead.mp3', '005_check_rhythm.mp3',
            '005_check_bass_high.mp3', '005_check_vocals.mp3', '005_check_recording.mp3'} <= names
    # this song has no chords: its simple rhythm equals the full one, so it is dropped (not written, in no package)
    assert rep['dropped']['rhythm_simple'] == 'rhythm'
    assert not {'005_rhythm_simple.xml', '005_check_rhythm_simple.mp3'} & names
    assert not set(rep['dropped']) & set(rep['parts'])
    for k in rep['dropped']:
        assert not (folder / f'005_{k}.xml').exists(), k
    assert json.loads((folder / '005_report.json').read_text(encoding='utf-8'))['number'] == 5
    assert rep['title'] == 'Hosszú dal'
    assert rep['lang'] == 'H'
    assert [s[0] for s in rep['structure']] == ['intro', 'verse', 'verse']
    assert rep['intro_silent'] is True
    assert rep['timing']['source'] == 'taps'
    assert rep['timing']['n_taps'] > 0
    assert rep['status'] in ('ok', 'check')
    assert rep['vocal_syllables'] > 0
    assert rep['rocksmith_shift_s'] > 0
    assert {'lead', 'rhythm', 'bass_high', 'bass_melody'} <= set(rep['parts'])   # 'bass' only where few notes are moved
    packages = ('', '_orange', '_yellow', '_red', '_purple', '_brown', '_green', '_teal', '_white', '_lavender',
                '_khaki', '_olive', '_pink', '_mint', '_coral', '_lime', '_slate')    # every package of the default
    assert {p.name for p in folder.glob('005_cover*.png')} == {f'005_cover{s}.png' for s in packages}
    assert {p.name for p in folder.glob('005_vocals*.xml')} == {f'005_vocals{s}.xml' for s in packages}
    bass = [k for k in rep['parts'] if k.startswith('bass')]
    assert {p.name for p in folder.glob('005_bass*.xml')} == {f'005_{k}.xml' for k in bass}
    assert {p.name for p in folder.glob('005_check_bass*.mp3')} == {f'005_check_{k}.mp3' for k in bass}
    assert [rep['parts'][k].get('slot') for k in bass if not k.startswith('bass_chords')][0] == 'main'


def test_process_song_output_passes_the_structure_check(processed, capsys):
    rep, folder = processed
    for p in sorted(folder.glob('005_*.xml')):
        errs = check_rs.check_vocals(p) if '_vocals' in p.stem else check_rs.check_instrument(p)
        assert errs == [], (p.name, errs)


def test_process_song_notes_sit_exactly_on_the_taps(processed, data_dir):
    import re
    rep, folder = processed
    taps = T.parse_marks(data_dir / 'mp3' / 'sjjm_H_005_marks.txt')
    xml = (folder / '005_lead.xml').read_text(encoding='utf-8')
    times = np.array(sorted({float(x) for x in re.findall(r'<note time="([0-9.]+)"', xml)}))
    d = [np.min(np.abs(times - (t + rep['rocksmith_shift_s']))) for t in taps]
    assert max(d) < 0.005


def test_process_song_the_synthetic_tones_fall_on_onsets(processed):
    rep, _ = processed
    nh = rep['timing']['note_onsets']
    assert nh['lead']['hit_pct'] > nh['lead']['random_pct']


def test_process_song_silent_intro_is_announced_in_the_lyrics(processed):
    _, folder = processed
    text = (folder / '005_vocals.xml').read_text(encoding='utf-8')
    assert 'lyric="Lead:"' in text
    assert 'lyric="dallam"' in text    # the intro tells the parts
    assert 'lyric="pop+"' in text                                   # and the style of their tones
    assert 'lyric="Kék"' not in text            # the intro of this song is too short for all: the heading goes first
    green = (folder / '005_vocals_green.xml').read_text(encoding='utf-8')
    assert 'lyric="blues+"' in green     # lead_fills equals lead here: the lead stands in with green's blues tone
    assert 'lyric="blues+"' not in text  # blue's lead tone is another one


def test_process_song_audio_has_a_leading_silence(processed):
    rep, folder = processed
    assert AU.duration(folder / '005.ogg') == pytest.approx(rep['rocksmith_shift_s'] + (8 + 96) * SPQ + 2, abs=0.3)
    beatmap = (folder / '005_beatmap.csv').read_text().splitlines()
    assert beatmap[0] == 'beat;bar;time_in_recording;time_in_rocksmith_ogg'
    assert beatmap[1].startswith('1;1;')


def test_process_song_without_audio(data_dir, tmp_path):
    put_pn(data_dir, tmp_path)
    rep = sjj_rs.process_song(5, 'H', data_dir, tmp_path, audio=False, check_audio=False)
    folder = tmp_path / 'H' / '005'
    assert not (folder / '005.ogg').exists()
    assert not list(folder.glob('*.mp3'))
    assert rep['intro_silent'] is True


def test_process_song_without_a_tap_file_is_skipped(data_dir, tmp_path):
    rep = sjj_rs.process_song(5, 'H', data_dir, tmp_path, marks_root=tmp_path / 'nowhere')
    assert rep['status'] == 'no-taps'
    assert rep['number'] == 5
    assert 'sjjm_H_005_marks.txt' in rep['why'][0]
    assert not (tmp_path / 'H').exists()


def test_process_song_with_a_missing_tap_names_the_paragraph(data_dir, tmp_path):
    put_pn(data_dir, tmp_path)
    marks = tmp_path / 'marks'
    marks.mkdir()
    taps = T.parse_marks(data_dir / 'mp3' / 'sjjm_H_005_marks.txt')
    (marks / 'sjjm_H_005_marks.txt').write_text(T.marks_text(taps[:10] + taps[11:]), encoding='utf-8')
    with pytest.raises(ValueError, match='paragraph'):
        sjj_rs.process_song(5, 'H', data_dir, tmp_path, marks_root=marks)


def test_worker_reports_errors_instead_of_raising(data_dir, tmp_path):
    (tmp_path / 'marks').mkdir()
    (tmp_path / 'marks' / 'sjjm_H_077_marks.txt').write_text('  1  00:01.000  (1.000 s)\n', encoding='utf-8')
    r = sjj_rs._worker((77, dict(lang='H', data=data_dir, out_root=tmp_path, marks_root=tmp_path / 'marks')))
    assert r['status'] == 'error'
    assert r['number'] == 77
    assert r['why']


# ------------------------------------------------------------------------------------------- reports on all songs

def reports():
    good = report(number=1, title='Jó')
    silent = report(number=2, title='Néma intro', intro_silent=True)
    check = report(number=4, title='Meghallgatni', status='check', why=['6 stray taps were corrected'])
    check['structure'] = [('verse', 1, 0.0, 8.0), ('interlude', 0, 0.0, 8.0), ('verse', 2, 0.0, 8.0)]
    err = {'number': 6, 'status': 'error', 'why': ['Traceback ... boom']}
    notaps = {'number': 7, 'status': 'no-taps', 'why': ['no tap file sjjm_H_007_marks.txt']}
    return [good, silent, check, err, notaps]


def test_write_results_groups_the_songs(tmp_path):
    (tmp_path / 'H').mkdir()
    sjj_rs.write_results(reports(), tmp_path, 'H')
    text = (tmp_path / 'H' / 'RESULTS.md').read_text(encoding='utf-8')
    assert '(H, 5 songs)' in text
    assert '**2 songs are good**' in text
    assert '**1 songs need a listen**' in text
    assert '* 1 songs have no tap file yet: [7].' in text
    assert '* 1 songs failed.' in text
    assert '## Failed' in text
    assert '6: Traceback' in text
    assert '6 stray taps were corrected' in text.split('## To check')[1]


def test_write_summary_and_index(tmp_path):
    d = tmp_path / 'H'
    for n in (1, 5):                                  # the index links only check audio that exists
        (d / f'{n:03d}').mkdir(parents=True)
        (d / f'{n:03d}' / f'{n:03d}_check_bass.mp3').write_bytes(b'')
    sjj_rs.write_summary(reports(), tmp_path, 'H')
    assert {p.name for p in d.iterdir() if p.is_file()} == {'summary.json', 'summary.md', 'index.html', 'RESULTS.md'}
    md = (d / 'summary.md').read_text(encoding='utf-8')
    assert md.count('\n| ') >= 5
    assert '**error**' in md
    assert '**no-taps**' in md
    assert json.loads((d / 'summary.json').read_text(encoding='utf-8'))[0]['number'] == 1
    html = (d / 'index.html').read_text(encoding='utf-8')
    assert '<audio controls' in html
    assert '005/005_check_bass.mp3' not in html
    assert '001/001_check_bass.mp3' in html
    assert 'error: ' in html
    assert 'no-taps: ' in html
    assert '#c62828' in html


def test_line_formatting():
    line = sjj_rs._line(report(number=12, title='Valami hosszú cím, ami lerövidül' * 2))
    assert line.startswith(' 12 ')
    assert 'taps 120' in line
    assert 'capo 0/2' in line
    assert 'ERROR' in sjj_rs._line({'number': 3, 'status': 'error', 'why': ['x' * 500]})
    assert 'NO-TAPS' in sjj_rs._line(reports()[-1])


def test_onset_text_shows_the_shift_when_there_is_one():
    t = report()['timing']
    assert sjj_rs.onset_text(t) == '50/50/20% (shift +40 ms)'
    t['note_onsets']['lead']['shift_s'] = 0.0
    assert sjj_rs.onset_text(t) == '50/50/20%'
    assert sjj_rs.onset_text({'note_onsets': None}) == ''


# ------------------------------------------------------------------------------------------- command line

def test_all_variants_builds_what_no_package_lists(data_dir, tmp_path, monkeypatch, processed):
    """Under a one-package layout with one variant per instrument, --all-variants still writes every variant the song
    can have (at least all those the default layout builds), the inputs say so, and the duplicate report reads them."""
    import duplicate_arrangements as DA
    out = tmp_path / 'rs'
    put_pn(data_dir, out)
    small = PK.default()
    small['packages'] = [dict(small['packages'][0], lead=[PK.entry('lead')], rhythm=[PK.entry('rhythm')],
                              bass=[PK.entry('bass')])]
    monkeypatch.setattr(sjj_rs, '_PACKAGES', small)
    first = sjj_rs.process_song(5, 'H', data_dir, out, audio=False, check_audio=False)
    assert set(first['parts']) == {'lead', 'rhythm', 'bass'}
    assert 'all_variants' not in first['inputs']
    rep = sjj_rs.process_song(5, 'H', data_dir, out, audio=False, check_audio=False, all_variants=True)
    assert 'skipped' not in rep
    assert 'refreshed' not in rep          # another input: built again in full
    assert rep['inputs']['all_variants'] is True
    assert set(rep['parts']) >= set(processed[0]['parts']) | {'bass_melody_slap_expr', 'rhythm_triads', 'lead_fills'}
    folder = out / 'H' / '005'
    assert {f.stem.removeprefix('005_') for f in folder.glob('005_*.xml')} >= set(rep['parts'])
    assert [p.get('slot') for k, p in rep['parts'].items() if k.startswith('bass') and k != 'bass'] == [None] * (
        sum(k.startswith('bass') for k in rep['parts']) - 1)                # the unlisted basses are slot-less reserves
    assert len(list(folder.glob('005_vocals*.xml'))) == 1                   # no package made up for them
    classes = DA.analyse(out / 'H')[5]
    assert sorted(k for c in classes for k in c) == sorted(rep['parts'])
    again = sjj_rs.process_song(5, 'H', data_dir, out, audio=False, check_audio=False)
    assert set(again['parts']) == {'lead', 'rhythm', 'bass'}               # a normal run removes the extra XMLs
    assert {f.stem.removeprefix('005_') for f in folder.glob('005_*.xml') if 'vocals' not in f.name} == {
        'lead', 'rhythm', 'bass'}


def test_main_passes_all_variants(tmp_path, monkeypatch):
    seen = stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '1')
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '1', '--all-variants')
    assert [kw['all_variants'] for _, kw in seen] == [False, True]


def run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['sjj_rs.py', *args])
    return sjj_rs.main()


def test_main_needs_songs(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        run_main(monkeypatch)
    assert 'give song numbers' in capsys.readouterr().err


def test_main_summary_only(tmp_path, monkeypatch, capsys):
    folder = tmp_path / 'H' / '001'
    folder.mkdir(parents=True)
    (folder / '001_report.json').write_text(json.dumps(reports()[0]), encoding='utf-8')
    run_main(monkeypatch, '--summary', '--out', str(tmp_path))
    assert 'summary of 1 songs written' in capsys.readouterr().out
    assert (tmp_path / 'H' / 'summary.md').exists()


def stub_process(monkeypatch, tmp_path):
    seen = []

    def fake(n, **kw):
        seen.append((n, kw))
        if n == 3:
            return {'number': n, 'status': 'no-taps', 'why': [f'no tap file for {n}']}
        folder = tmp_path / kw['lang'] / f'{n:03d}'
        folder.mkdir(parents=True, exist_ok=True)
        r = report(number=n, title=f'Dal {n}', status='check' if n == 2 else 'ok')
        (folder / f'{n:03d}_report.json').write_text(json.dumps(r), encoding='utf-8')
        return r
    monkeypatch.setattr(sjj_rs, 'process_song', fake)
    return seen


def test_main_runs_songs_serially_and_lists_the_songs_without_taps(tmp_path, monkeypatch, capsys):
    seen = stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '1-3', '--out', str(tmp_path), '--no-audio', '--no-check-audio',
             '--marks-root', 'taps', '--jobs', '1')
    out = capsys.readouterr().out
    assert [n for n, _ in seen] == [1, 2, 3]
    kw = seen[0][1]
    assert kw['audio'] is False
    assert kw['check_audio'] is False
    assert kw['marks_root'] == 'taps'
    assert kw['lang'] == 'H'
    assert '2 songs in' in out
    assert 'check: [2]' in out
    assert 'without taps (skipped): [3]' in out
    assert (tmp_path / 'H' / 'index.html').exists()
    assert 'no-taps' in (tmp_path / 'H' / 'summary.md').read_text(encoding='utf-8')


def test_main_returns_0_when_all_songs_are_fine_or_only_lack_taps(tmp_path, monkeypatch):
    stub_process(monkeypatch, tmp_path)
    assert run_main(monkeypatch, '1-2', '--out', str(tmp_path), '--jobs', '1') == 0
    assert run_main(monkeypatch, '3', '--out', str(tmp_path), '--jobs', '1') == 0       # only no-taps
    assert run_main(monkeypatch, '--summary', '--out', str(tmp_path)) == 0


def test_a_failing_song_loses_its_old_report_and_makes_main_return_1(tmp_path, monkeypatch, capsys):
    stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '1-2', '--out', str(tmp_path), '--jobs', '1')
    old = tmp_path / 'H' / '002' / '002_report.json'
    keep = tmp_path / 'H' / '002' / '002_other.txt'
    keep.write_text('x', encoding='utf-8')
    assert old.exists()

    def boom(n, **kw):
        if n == 2:
            raise ValueError('tap file edited')
        return {'number': n, 'status': 'ok', 'why': []} if False else stub_ok(n, kw)

    def stub_ok(n, kw):
        r = report(number=n, title=f'Dal {n}')
        (tmp_path / kw['lang'] / f'{n:03d}' / f'{n:03d}_report.json').write_text(json.dumps(r), encoding='utf-8')
        return r
    monkeypatch.setattr(sjj_rs, 'process_song', boom)
    assert run_main(monkeypatch, '1-2', '--out', str(tmp_path), '--jobs', '1') == 1
    assert not old.exists()
    assert keep.exists()
    rows = json.loads((tmp_path / 'H' / 'summary.json').read_text(encoding='utf-8'))
    assert [(r['number'], r['status']) for r in rows if r['number'] == 2] == [(2, 'error')]
    assert any(r['number'] == 1 and r['status'] != 'error' for r in rows)
    assert 'error: [2]' in capsys.readouterr().out


def test_main_all_songs_with_a_pool(tmp_path, monkeypatch, capsys):
    # the worker processes run the real process_song, which finds no tap file in the empty folder
    run_main(monkeypatch, '1-2', '--out', str(tmp_path / 'out'), '--data', str(tmp_path / 'nodata'),
             '--marks-root', str(tmp_path / 'nomarks'), '--jobs', '2')
    out = capsys.readouterr().out
    assert out.count('NO-TAPS') == 2
    assert 'without taps (skipped): [1, 2]' in out


def test_new_variants_keep_the_longest_intro_within_the_word_budget_of_the_old_ones():
    # INTRO_WORD_SECONDS was tuned on the old variants' intros (all fit but song 59's); a package of the new variants
    # (two rhythms and two basses, the lead slot has none) must not need more words
    # than the longest package the old variants can make (a single line may be a word longer: the tone's style)
    NEW = {'bass_walk_expr', 'bass_arp_high', 'bass_arp_expr', 'bass_arp_high_expr', 'rhythm_walk_expr',
           'rhythm_walk_comp'}
    from sjjrs import variants as VR
    heading = {'heading': {lang: '' for lang in 'HEX'}}

    def words(lang, inst, index, key):
        line = AR.intro_lines(heading, {i: ([PK.entry(key)] * (index + 1) if i == inst else [])
                                        for i in VR.INSTRUMENTS}, lang)[-1]
        return len(AR.rs_text(line).split())

    assert NEW
    assert NEW <= set(VR.VARIANTS)
    for lang in 'HEX':
        old_total = new_total = 0
        for inst in VR.INSTRUMENTS:
            for index in (0, 1):
                old = max(words(lang, inst, index, k) for k in VR.of(inst) if k not in NEW)
                got = [words(lang, inst, index, k) for k in VR.of(inst) if k in NEW]
                old_total += old
                new_total += max(got, default=old)
        assert new_total <= old_total, (lang, new_total, old_total)


def test_intro_items_spread_the_lines_and_drop_those_that_do_not_fit():
    from types import SimpleNamespace as NS
    tl = NS(t=lambda pos: float(pos) * 0.5)                                  # half a second per quarter
    green = next(p for p in PK.default()['packages'] if p['id'] == 'green')
    lines = AR.intro_lines(green, {'lead': [PK.entry('lead')], 'rhythm': green['rhythm'][:2], 'bass': green['bass']})
    long_ = sjj_rs.intro_items(NS(pos=0.0, length=40.0), tl, lines)
    words = [w for _, _, w in long_]
    assert words[:2] == ['Zöld', 'csomag+']
    assert 'power' in words
    assert 'basszusvonal,' in words
    assert words[words.index('basszusvonal,') + 1:][:7] == ['kvint,', 'oktáv', '/', '70s', 'hard', 'rock+', 'Basszus:']
    assert [t for t, _, _ in long_] == sorted(t for t, _, _ in long_)
    assert all(s < e for s, e, _ in long_)
    assert sum(w.endswith('+') for w in words) == len(lines) + 1             # one '+' per line and the empty line
    assert words[-1] == ' +'                                            # an empty line before the sung text
    fits = [w for _, _, w in sjj_rs.intro_items(NS(pos=0.0, length=24.0), tl, lines)]
    assert fits == words                                                # just enough room: the heading stays
    short = [w for _, _, w in sjj_rs.intro_items(NS(pos=0.0, length=20.0), tl, lines)]
    assert short[:2] == ['Lead:', 'dallam']                             # too little: the heading goes first,
    assert 'csomag+' not in short
    assert len(short) < len(words) - 2      # then the last lines
    assert short[-2].endswith('+')
    tiny = [w for _, _, w in sjj_rs.intro_items(NS(pos=0.0, length=2.0), tl, lines)]
    assert tiny == ['Lead:', 'dallam', '/', 'indie', 'pop+', ' +']      # the first arrangement line always stays
    assert [w for _, _, w in sjj_rs.intro_items(NS(pos=0.0, length=40.0), tl, ['Vezetőhang'])] == ['Vezetöhang+', ' +']


def test_a_changed_recording_makes_the_song_check(data_dir, tmp_path):
    from sjjrs import mp3hash
    d = tmp_path / 'data'
    shutil.copytree(data_dir, d)
    mp3hash.write_hash(d / 'mp3' / 'sjjm_H_005.mp3')
    out = tmp_path / 'rs'
    put_pn(d, out)
    assert not any('has changed' in w for w in sjj_rs.process_song(5, 'H', d, out)['why'])
    (d / 'mp3' / 'sjjm_H_005.mp3').write_bytes((d / 'mp3' / 'sjjm_H_005.mp3').read_bytes() + b'x')
    rep = sjj_rs.process_song(5, 'H', d, out)
    assert rep['status'] == 'check'
    assert 'has changed' in rep['why'][0]


def test_a_package_change_refreshes_only_that_package(data_dir, tmp_path, monkeypatch):
    """The song is made under a layout without rhythm_triads, then under the default layout, which lists it in purple:
    only purple's files change, the triads get their XML and check audio, the ogg and every other file keep their
    modification time, and a package that is gone loses its files."""
    import os
    out = tmp_path / 'rs'
    put_pn(data_dir, out)
    folder = out / 'H' / '005'
    before = PK.default()
    purple = next(p for p in before['packages'] if p['id'] == 'purple')
    purple['rhythm'] = [PK.entry('rhythm_arp'), PK.entry('rhythm_finger')]
    purple['rgb'], purple['text'], purple['title_text'] = [20, 20, 20], [250, 250, 250], [200, 200, 200]
    purple['lead'] = [dict(purple['lead'][0], tone='lead_jazz'), *purple['lead'][1:]]   # another style in the intro
    # rhythm_bassline_expr: listed only by purple (the old layout); this chordless song's chord rhythms (rhythm_triads
    # and the like) equal its rhythm and are dropped
    before['packages'].append(dict(before['packages'][-1], id='gone', folder='gone', name='Gone'))
    assert 'rhythm_bassline_expr' not in PK.used(before)
    monkeypatch.setattr(sjj_rs, '_PACKAGES', before)
    first = sjj_rs.process_song(5, 'H', data_dir, out)
    assert 'refreshed' not in first
    assert not (folder / '005_rhythm_bassline_expr.xml').exists()
    assert (folder / '005_cover_gone.png').exists()
    assert (folder / '005_vocals_gone.xml').exists()
    old = 1_000_000
    for f in folder.iterdir():
        if f.suffix != '.json':                       # the cached paragraph notes must stay newer than the score
            os.utime(f, (old, old))
    monkeypatch.setattr(sjj_rs, '_PACKAGES', PK.default())
    rep = sjj_rs.process_song(5, 'H', data_dir, out)
    assert rep['refreshed'] is True
    assert 'skipped' not in rep
    assert rep['inputs']['packages'] != first['inputs']['packages']
    assert {k: v for k, v in rep['inputs'].items() if k != 'packages'} == {
        k: v for k, v in first['inputs'].items() if k != 'packages'}
    assert 'rhythm_bassline_expr' in rep['parts']
    for name in ('005_rhythm_bassline_expr.xml', '005_check_rhythm_bassline_expr.mp3', '005_vocals_purple.xml', '005_cover_purple.png'):
        assert (folder / name).stat().st_mtime > old, name                        # new or rewritten
    assert not (folder / '005_cover_gone.png').exists()
    assert not (folder / '005_vocals_gone.xml').exists()
    kept = [f for f in folder.iterdir() if f.suffix in ('.xml', '.png', '.csv', '.ogg', '.mp3')
            and 'purple' not in f.name and 'teal' not in f.name and 'triads' not in f.name   # teal lists triads too
            and 'sky' not in f.name                                                     # and so does sky
            and 'bassline_expr' not in f.name]   # purple's new bass line part
    assert {f.name for f in kept} >= {'005.ogg', '005_lead.xml', '005_cover.png', '005_vocals.xml', '005_beatmap.csv',
                                      '005_check_lead.mp3', '005_check_vocals.mp3', '005_vocals_green.xml'}
    assert [f.name for f in kept if f.stat().st_mtime != old] == []                 # unchanged: not written again
    again = sjj_rs.process_song(5, 'H', data_dir, out)
    assert again['skipped'] is True


class _Font:
    def __init__(self, name, size):
        self.name, self.size = name, size


def _cover_calls(monkeypatch, tmp_path, number, title, package=None, missing=(), widths=None):
    """Run make_cover with recording fakes for the fonts and the text drawing; returns (font names tried, drawn texts)."""
    from PIL import ImageDraw, ImageFont
    tried, drawn = [], []

    def truetype(name, size):
        tried.append(name)
        if name in missing:
            raise OSError('no font')
        return _Font(name, size)

    def textlength(self, text, font=None):
        assert isinstance(font, _Font)
        return (widths or (lambda t: 10 * len(t)))(text)

    def text(self, xy, txt, fill=None, font=None, anchor=None, **k):
        drawn.append((xy, txt, fill, font, anchor))
    monkeypatch.setattr(ImageFont, 'truetype', truetype)
    monkeypatch.setattr(ImageDraw.ImageDraw, 'text', text)
    monkeypatch.setattr(ImageDraw.ImageDraw, 'textlength', textlength)
    sjj_rs.make_cover(tmp_path / 'x.png', number, title, package)
    return tried, drawn


def test_make_cover_font_fallback(monkeypatch, tmp_path):
    tried, _ = _cover_calls(monkeypatch, tmp_path, 7, 'a')
    assert tried == ['arialbd.ttf', 'arialbd.ttf']                              # first font found is used, for both sizes
    tried, _ = _cover_calls(monkeypatch, tmp_path, 7, 'a', missing=('arialbd.ttf',))
    assert tried == ['arialbd.ttf', 'DejaVuSans-Bold.ttf'] * 2
    tried, drawn = _cover_calls(monkeypatch, tmp_path, 7, 'a', missing=('arialbd.ttf', 'DejaVuSans-Bold.ttf'))
    assert tried == ['arialbd.ttf', 'DejaVuSans-Bold.ttf', 'DejaVuSans.ttf'] * 2
    assert drawn[0][3].name == 'DejaVuSans.ttf'


def test_make_cover_default_font_size(monkeypatch, tmp_path):
    from PIL import ImageDraw, ImageFont
    sizes = []
    monkeypatch.setattr(ImageFont, 'truetype', lambda name, size: (_ for _ in ()).throw(OSError('no font')))
    monkeypatch.setattr(ImageFont, 'load_default', lambda size=None: sizes.append(size) or _Font('default', size))
    monkeypatch.setattr(ImageDraw.ImageDraw, 'text', lambda *a, **k: None)
    monkeypatch.setattr(ImageDraw.ImageDraw, 'textlength', lambda self, t, font=None: 1)
    sjj_rs.make_cover(tmp_path / 'x.png', 7, 'a')
    assert sizes == [220, 34]


def test_make_cover_number_and_title_drawing(monkeypatch, tmp_path):
    for number, size in ((99, 220), (7, 220), (100, 190), (136, 190)):
        yellow = next(p for p in PK.default()['packages'] if p['id'] == 'yellow')
        _, drawn = _cover_calls(monkeypatch, tmp_path, number, 'a', package=yellow)
        xy, txt, fill, font, anchor = drawn[0]
        assert (xy, txt, fill, font.size, anchor) == ((256, 150), str(number), (40, 30, 0), size, 'mm')
        assert type(xy[0]) is int                                               # '//' not '/': integer pixel x
    # words wrap at 452 px: exactly 452 still fits, 453 does not; one long word never makes an empty line
    _, drawn = _cover_calls(monkeypatch, tmp_path, 7, 'a b', widths=lambda t: 452 if ' ' in t else 10)
    assert [d[1] for d in drawn[1:]] == ['a b']
    assert all(type(d[0][0]) is int and d[0][0] == 256 for d in drawn[1:])      # title lines: integer centre x
    _, drawn = _cover_calls(monkeypatch, tmp_path, 7, 'a b', widths=lambda t: 453 if ' ' in t else 10)
    assert [d[1] for d in drawn[1:]] == ['a', 'b']
    _, drawn = _cover_calls(monkeypatch, tmp_path, 7, 'longword b', widths=lambda t: 1000 if t == 'longword' else 10)
    assert [d[1] for d in drawn[1:]] == ['longword b']
    # at most 4 title lines, 46 px apart from y = 300, centred, in the title colour and size 34
    _, drawn = _cover_calls(monkeypatch, tmp_path, 7, 'a b c d e f', package=PK.default()['packages'][3],
                            widths=lambda t: 1000 if ' ' in t else 10)
    assert [(d[0], d[1], d[2], d[3].size, d[4]) for d in drawn[1:]] == [
        ((256, y), w, (250, 225, 225), 34, 'mm') for y, w in zip((300, 346, 392, 438), 'abcd')]


def test_write_instruments_keeps_the_check_audio_of_made_basses(tmp_path, monkeypatch):
    """A --no-check-audio run must not delete the check audio of the bass variants it rebuilds; files of a bass
    variant no longer made (or of an old name) go."""
    monkeypatch.setattr(sjj_rs.config, 'load', lambda: {'jwpub': {'dir': 'j', 'file_pattern': '{lang}.jwpub'}})
    monkeypatch.setattr(sjj_rs.jwpub_align, 'book_names', lambda path: {})
    monkeypatch.setattr(sjj_rs.rsxml, 'instrument_xml', lambda *a, **k: '<song/>')
    for name in ('005_bass_high.xml', '005_check_bass_high.mp3', '005_bass_old.xml', '005_check_bass_old.mp3',
                 '005_bass_walk.xml', '005_check_bass_walk.mp3'):
        (tmp_path / name).write_bytes(b'x')
    part = sjj_rs.AR.Part('bass', 4)
    part.info = {'slot': 'main'}
    sjj_rs._write_instruments(tmp_path, 5, {"bass_high": part}, None, SimpleNamespace(title="T"), "H", tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['005_bass_high.xml', '005_check_bass_high.mp3']


def test_write_if_changed_ignores_the_conversion_stamp(tmp_path):
    import os
    p = tmp_path / 'a.xml'
    p.write_text('<song><lastConversionDateTime>11-26-26 22:01</lastConversionDateTime><x/></song>', encoding='utf-8')
    os.utime(p, (1000, 1000))
    later = '<song><lastConversionDateTime>11-27-26 01:15</lastConversionDateTime><x/></song>'
    assert sjj_rs.write_if_changed(p, later) is False
    assert p.stat().st_mtime == 1000
    assert '22:01' in p.read_text(encoding='utf-8')
    changed = '<song><lastConversionDateTime>11-27-26 01:15</lastConversionDateTime><y/></song>'
    assert sjj_rs.write_if_changed(p, changed) is True
    assert p.read_text(encoding='utf-8') == changed


def test_write_if_changed_keeps_an_identical_file(tmp_path):
    import os
    p = tmp_path / 'a.txt'
    assert sjj_rs.write_if_changed(p, 'ő\n') is True
    os.utime(p, (1000, 1000))
    assert sjj_rs.write_if_changed(p, 'ő\n') is False
    assert p.stat().st_mtime == 1000
    assert sjj_rs.write_if_changed(p, 'x\n') is True
    assert p.read_text(encoding='utf-8') == 'x\n'
    b = tmp_path / 'b.png'
    assert sjj_rs.write_if_changed(b, b'\x89PNG') is True
    os.utime(b, (1000, 1000))
    assert sjj_rs.write_if_changed(b, b'\x89PNG') is False
    assert b.stat().st_mtime == 1000
    assert sjj_rs.write_if_changed(b, b'\x89PNG2') is True
    assert b.read_bytes() == b'\x89PNG2'


def test_make_cover_keeps_an_unchanged_cover(tmp_path):
    import os
    p = tmp_path / 'c.png'
    sjj_rs.make_cover(p, 7, 'Cím')
    os.utime(p, (1000, 1000))
    sjj_rs.make_cover(p, 7, 'Cím')
    assert p.stat().st_mtime == 1000
    sjj_rs.make_cover(p, 8, 'Cím')
    assert p.stat().st_mtime > 1000


def test_write_check_audio_only_missing(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sjj_rs.AU, 'click_track', lambda *a: calls.append('clicks') or 'C')
    monkeypatch.setattr(sjj_rs.AU, 'check_recording', lambda y: 'R')
    monkeypatch.setattr(sjj_rs.AU, 'check_part', lambda sr, tl, part, n, clicks=None: part)
    monkeypatch.setattr(sjj_rs.AU, 'check_vocals', lambda *a, clicks=None: 'V')
    monkeypatch.setattr(sjj_rs.AU, 'encode', lambda path, mix, sr, fmt: calls.append((path.name, mix)))
    (tmp_path / '005_check_lead.mp3').write_bytes(b'x')
    parts = {'lead': 'L', 'bass': 'B'}
    sjj_rs._write_check_audio(tmp_path, 5, parts, [0] * 4, 22050, None, [], only_missing=True)
    assert calls == [('005_check_recording.mp3', 'R'), 'clicks', ('005_check_bass.mp3', 'B'),
                     ('005_check_vocals.mp3', 'V')]
    calls.clear()
    for name in ('005_check_recording.mp3', '005_check_bass.mp3', '005_check_vocals.mp3'):
        (tmp_path / name).write_bytes(b'x')
    sjj_rs._write_check_audio(tmp_path, 5, parts, [0] * 4, 22050, None, [], only_missing=True)
    assert calls == []                                          # nothing missing: not even the click track
    sjj_rs._write_check_audio(tmp_path, 5, parts, [0] * 4, 22050, None, [])
    assert calls == [('005_check_recording.mp3', 'R'), 'clicks', ('005_check_lead.mp3', 'L'),
                     ('005_check_bass.mp3', 'B'), ('005_check_vocals.mp3', 'V')]      # the recording once


def test_line_marks_a_refreshed_song():
    assert '(refreshed)' in sjj_rs._line(report(refreshed=True))
    assert '(unchanged)' in sjj_rs._line(report(refreshed=True, skipped=True))
    assert '(refreshed)' not in sjj_rs._line(report())


# ------------------------------------------------------------------------------------------- the recording's tempo

def test_beat_seconds_is_the_median_beat_of_the_sung_part(song):
    from conftest import make_plan
    from sjjrs import rsxml
    assert rsxml.Timeline(song, make_plan(song, spq=0.5)).beat_seconds() == pytest.approx(0.5)
    assert rsxml.Timeline(song, make_plan(song, spq=0.8)).beat_seconds() == pytest.approx(0.8)


def test_beat_seconds_skips_the_intro_and_muted_verses(song):
    from conftest import make_plan
    from sjjrs import rsxml
    plan = make_plan(song, kinds=('intro', 'verse'), spq=0.5)
    end = plan.segments[1].pos                                        # the intro is played at 1.5 s per quarter
    plan.times = np.where(plan.pos <= end, 2.0 + 1.5 * plan.pos, 2.0 + 1.5 * end + 0.5 * (plan.pos - end))
    assert rsxml.Timeline(song, plan).beat_seconds() == pytest.approx(0.5)
    assert rsxml.Timeline(song, make_plan(song, kinds=('verse',), muted=(0,))).beat_seconds() is None


def test_recording_beat_seconds_falls_back_to_the_score(song, monkeypatch):
    from conftest import make_plan
    from sjjrs import rsxml
    assert sjj_rs.recording_beat_seconds(song, rsxml.Timeline(song, make_plan(song, spq=0.6))) == pytest.approx(0.6)
    no_sung = rsxml.Timeline(song, make_plan(song, kinds=('verse',), muted=(0,)))
    assert song.beat_seconds is None                                  # the synthetic score has no tempo mark
    assert sjj_rs.recording_beat_seconds(song, no_sung) is None
    monkeypatch.setattr(song, 'beat_seconds', 0.75)
    assert sjj_rs.recording_beat_seconds(song, no_sung) == 0.75


def test_tempo_mark_beat_seconds():
    from music21 import meter, stream, tempo
    from sjjrs.score import tempo_mark_beat_seconds
    part = stream.Part([stream.Measure([meter.TimeSignature('4/4'), tempo.MetronomeMark(number=120)])])
    sc = stream.Score([part])
    assert tempo_mark_beat_seconds(sc, (4, 4)) == pytest.approx(0.5)
    assert tempo_mark_beat_seconds(sc, (6, 8)) == pytest.approx(0.75)          # a dotted quarter is the beat
    assert tempo_mark_beat_seconds(stream.Score([stream.Part([stream.Measure()])]), (4, 4)) is None


def test_process_song_sets_the_recordings_beat_seconds(data_dir, tmp_path, monkeypatch):
    put_pn(data_dir, tmp_path)
    seen = []
    real = sjj_rs._write_instruments

    def spy(out, n, parts, tl, song, *rest, **kw):
        seen.append(song.beat_seconds)
        return real(out, n, parts, tl, song, *rest, **kw)
    monkeypatch.setattr(sjj_rs, '_write_instruments', spy)
    sjj_rs.process_song(5, 'H', data_dir, tmp_path, audio=False, check_audio=False)
    assert seen == [pytest.approx(SPQ, abs=0.01)]


# ------------------------------------------------------------------------------------------- mutation step 67

def test_intro_items_two_lines_that_do_not_fit_drop_the_heading():
    from types import SimpleNamespace as NS
    tl = NS(t=lambda pos: float(pos) * 0.5)
    got = [w for _, _, w in sjj_rs.intro_items(NS(pos=0.0, length=2.0), tl, ['Zöld csomag', 'Lead: dallam'])]
    assert got == ['Lead:', 'dallam+', ' +']


def test_results_count_the_capo_of_either_rhythm_part_and_good_rows_have_no_notes_column(tmp_path):
    (tmp_path / 'H').mkdir()
    reps = [report(number=1, capo={'rhythm': 3, 'rhythm_simple': 0}),
            report(number=2, capo={'rhythm': 0, 'rhythm_simple': 2}),
            report(number=3, capo={'rhythm': 0, 'rhythm_simple': 0}),
            report(number=4, status='check', why=['why four'])]
    reps[3]['capo'] = {}
    sjj_rs.write_results(reps, tmp_path, 'H')
    text = (tmp_path / 'H' / 'RESULTS.md').read_text(encoding='utf-8')
    assert '* 2 songs have a capo suggestion' in text
    good = text.split('## Good')[1].split('## To check')[0]
    assert 'why four' not in good


def test_index_puts_the_recording_player_first(tmp_path):
    folder = tmp_path / 'H' / '001'
    folder.mkdir(parents=True)
    (folder / '001_check_recording.mp3').write_bytes(b'')
    (folder / '001_check_bass.mp3').write_bytes(b'')
    sjj_rs.write_index([report(number=1)], tmp_path, 'H')
    html = (tmp_path / 'H' / 'index.html').read_text(encoding='utf-8')
    rec, bass = html.index('001/001_check_recording.mp3'), html.index('001/001_check_bass.mp3')
    assert 'recording<br><audio controls preload="none" src="001/001_check_recording.mp3"></audio></div>' in html
    assert rec < bass
    assert 'no check audio' not in html


def test_line_marks_a_refreshed_song_exactly():
    assert ' (refreshed) taps' in sjj_rs._line(report(refreshed=True))


def test_bass_short_scale_option(tmp_path, monkeypatch, capsys):
    seen = stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '1')
    assert seen[-1][1]['bass_short_scale'] is None
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '1', '--bass-short-scale')
    assert seen[-1][1]['bass_short_scale'] is True
    assert seen[-1][0] == 1                                     # the flag takes no value
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        run_main(monkeypatch, '--help')
    out = ' '.join(capsys.readouterr().out.split())
    assert 'the bass has a short scale: a four' in out
    assert 'span in the low positions of the bass parts (default: rocksmith.bass_short_scale of the settings file)' in out


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)


def test_a_song_without_a_bass_part_is_still_checked():
    """The packages may list only bass variants this song cannot have (17 songs have no low-octave bass)."""
    assert sjj_rs._onset_parts({'lead': 1, 'rhythm': 1}) == {'lead': 'lead'}
    assert sjj_rs._onset_parts({'lead': 1, 'bass_high': 1}) == {'lead': 'lead', 'bass': 'bass_high'}
