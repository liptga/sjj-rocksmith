"""Mutation tests of sjj_rs.process_song: every collaborator is faked and its calls are recorded, so the exact
arguments, the part specs, the vocal line/segment arithmetic, the file encodings and the beat map are pinned."""
import dataclasses
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_rs  # noqa: E402
from sjjrs import arrange as AR  # noqa: E402
from sjjrs import packages as PK  # noqa: E402


def _slot(*keys):
    """Slot entries of `keys`, each with its variant's default tone."""
    return [PK.entry(k) for k in keys]


def _part(name, slot=None, capo=None, notes=()):
    return SimpleNamespace(name=name, info={'slot': slot, 'name': name}, capo=capo, notes=list(notes))


class _Env:
    def __init__(self, monkeypatch, tmp_path):
        self.c = c = {k: [] for k in ('locate', 'score', 'pn', 'taps', 'load', 'active', 'plan', 'ixml', 'book',
                                      'write', 'breaks', 'vfv', 'gap', 'intro', 'intro_lines', 'intro_tones', 'vxml', 'cover', 'palette',
                                      'ogg', 'oggy', 'stereo', 'mono', 'resample', 'enc', 'mix', 'mixv', 'mixk', 'mixvk', 'clicks', 'notes', 'seg_events', 'tl',
                                      'sections')}
        self.y = np.zeros(44100)
        self.song = SimpleNamespace(title='Tit', has_repeat='HR', first_ts='4/4', pickup=0.5)
        S = SimpleNamespace
        self.segs = [
            S(kind='intro', verse=0, a=0, b=1, pos=1.0, length=3.0, muted=True),
            S(kind='verse', verse=1, a=0, b=4, pos=10, length=4, muted=False),
            S(kind='verse', verse=2, a=2, b=6, pos=20, length=4, muted=False),
            S(kind='verse', verse=3, a=5, b=8, pos=30, length=3, muted=False),
            S(kind='verse', verse=4, a=0, b=2, pos=40, length=2, muted=False),
            S(kind='verse', verse=5, a=0, b=1, pos=50, length=1, muted=True),
            S(kind='intro', verse=0, a=0, b=1, pos=60, length=1, muted=False)]
        self.plan = S(segments=self.segs, report={}, time_at=lambda p: p * 2)
        self.tl = S(shift=0.25, ebeats=lambda: [(1.5, 1), (2.0, 2)], beat_seconds=lambda: 0.5)
        self.parts = {'lead': _part('lead', notes=[1, 2]), 'legato': _part('lg'), 'rhythm_False': _part('r', capo=1),
                      'rhythm_True': _part('rs', capo=2), 'power': _part('p'), 'finger': _part('f', capo=3),
                      'arp': _part('a', capo=3), 'pattern': _part('pt', capo=4), 'full': _part('fu', capo=1),
                      'boomchick': _part('bc', capo=1), 'triads': _part('tr', capo=1)}
        self.parts['pattern'].info['intro'] = 'D-DU'
        self.bass = {'bass': _part('b', 'main', notes=[3]), 'bass_high': _part('bh', 'alternative', notes=[4]),
                     'bass_dropd': _part('bd', 'bonus', notes=[5])}
        starts = {1: ([1, 3], {3}), 2: ([2, 4], {2, 6}), 3: ([8], set()), 4: ([], set()), 5: ([], set())}
        vocs = {1: [(0, 1, 'x'), (4, 5, 'excl')], 2: [(2, 9, 'y'), (3, 5, 'z')]}
        P = monkeypatch.setattr
        P(sjj_rs.config, 'version', lambda: '9')
        P(sjj_rs.config, 'load', lambda: {'jwpub': {'dir': 'jwd', 'file_pattern': 'f_{lang}.jwpub'}})
        P(sjj_rs, 'locate_song', lambda *a: c['locate'].append(a) or ('XML', 'REPORT'))
        P(sjj_rs, 'SongScore', lambda *a: c['score'].append(a) or self.song)
        self.pn = {'lines': ['L1']}
        P(sjj_rs.jwpub_paragraph_notes, 'cached_paragraph_notes', lambda *a: c['pn'].append(a) or self.pn)
        self.mapped, self.changed = False, None
        P(sjj_rs.TAPS, 'load_taps',
          lambda *a: c['taps'].append(a) or S(taps=[1.0], fixes=['F'], mapped=self.mapped))
        P(sjj_rs.librosa, 'load', lambda *a, **k: c['load'].append((a, k)) or (self.y, 22050))
        P(sjj_rs.tapcheck, 'active_start', lambda *a: c['active'].append(a) or 0.7)
        P(sjj_rs.tapsync, 'plan_from_taps', lambda *a: c['plan'].append(a) or self.plan)
        P(sjj_rs.rsxml, 'Timeline', lambda *a: c['tl'].append(a) or self.tl)
        P(AR, 'build_lead', lambda s: self.parts['lead'])
        P(AR, 'build_lead_expr', lambda s: self.parts['legato'])
        P(AR, 'build_rhythm', lambda s, flag: self.parts[f'rhythm_{flag}'])
        P(AR, 'build_rhythm_power', lambda s: self.parts['power'])
        P(AR, 'build_rhythm_finger', lambda s: self.parts['finger'])
        P(AR, 'build_rhythm_arp', lambda s: self.parts['arp'])
        P(AR, 'build_rhythm_pattern', lambda s: self.parts['pattern'])
        P(AR, 'build_rhythm_full', lambda s: self.parts['full'])
        P(AR, 'build_rhythm_boomchick', lambda s: self.parts['boomchick'])
        P(AR, 'build_rhythm_triads', lambda s: self.parts['triads'])
        P(AR, 'build_lead_melody_chords', lambda s: None)     # the new guitar variants: "the song cannot have it"
        P(AR, 'build_bassline', lambda s, source, key: None)
        P(AR, 'bass_parts', lambda s, cfg, everything=False: dict(self.bass))
        P(sjj_rs.jwpub_align, 'book_names', lambda *a: c['book'].append(a) or 'BOOK')
        P(sjj_rs.rsxml, 'instrument_xml', lambda *a: c['ixml'].append(a) or f'xml-{a[0].name}-é')
        self.sections = [(0, 'verse'), (2, 'chorus')]
        P(sjj_rs.SEC, 'song_sections', lambda *a: c['sections'].append(a) or (self.sections, 'score', ['SEC-WHY']))
        P(AR, 'paragraph_breaks', lambda *a: c['breaks'].append(a) or (list(starts[a[1]][0]), set(starts[a[1]][1])))
        P(AR, 'vocals_for_verse', lambda *a: c['vfv'].append(a) or vocs.get(a[1], []))
        P(AR, 'add_gap_lines', lambda *a: c['gap'].append(a) or list(a[0]))
        cfg = PK.default()            # two packages: blue's own basses and green's; every guitar variant built
        self.reserves = ['rhythm_arp', 'rhythm_pattern', 'rhythm_full', 'rhythm_boomchick', 'rhythm_triads']
        cfg['packages'] = [dict(cfg['packages'][0], bass=_slot('bass', 'bass_dropd'), lead=_slot('lead', 'lead_expr'),
                                rhythm=_slot('rhythm', 'rhythm_simple', *self.reserves)),     # blue's reserves
                           dict(next(p for p in cfg['packages'] if p['id'] == 'green'), bass=_slot('bass_high'),
                                lead=_slot('lead_melody_chords', 'lead', 'lead_expr'),   # the layout before 2026-12-19
                                rhythm=_slot('rhythm_power', 'rhythm_bassline_chords', 'rhythm_finger'))]
        self.cfg = cfg
        P(sjj_rs, 'package_config', lambda: cfg)
        P(AR, 'intro_lines', lambda pkg, slots, lang, details, tones: c['intro_lines'].append(
            (pkg['id'], slots['bass'], lang, details)) or c['intro_tones'].append(tones)
          or ('lines', pkg['id'], slots['bass'], lang))
        P(sjj_rs, 'intro_items', lambda seg, tl, lines: c['intro'].append((seg, tl, lines)) or [('I', seg.pos)])
        P(sjj_rs.rsxml, 'vocals_xml', lambda *a: c['vxml'].append(a) or ('vox-é', 7))
        P(sjj_rs, 'make_cover', lambda *a: c['cover'].append((*a[:3], a[3]['id'])) or c['palette'].append(a[3]))
        P(sjj_rs.AU, 'rocksmith_ogg', lambda *a, y=None: c['ogg'].append(a) or c['oggy'].append(y))
        self.y44 = np.ones((2, 8))
        P(sjj_rs.AU, 'load_stereo', lambda *a: c['stereo'].append(a) or self.y44)
        P(sjj_rs.librosa, 'to_mono', lambda y: c['mono'].append(y) or 'MONO')
        P(sjj_rs.librosa, 'resample', lambda y, **k: c['resample'].append((y, k)) or self.y)
        P(sjj_rs.AU, 'encode', lambda *a: c['enc'].append(a))
        P(sjj_rs.AU, 'click_track', lambda *a: c['clicks'].append(a) or 'CLICKS')
        P(sjj_rs.AU, 'check_recording', lambda y: 'REC')
        P(sjj_rs.AU, 'check_part', lambda *a, clicks=None: c['mix'].append(a) or c['mixk'].append(clicks) or 'MIX')
        P(sjj_rs.AU, 'check_vocals',
          lambda *a, clicks=None: c['mixv'].append(a) or c['mixvk'].append(clicks) or 'MIXV')
        P(sjj_rs.tapcheck, 'check_notes', lambda *a: c['notes'].append(a) or {'hit_pct': 1})
        P(sjj_rs.rsxml, 'seg_events', lambda notes, plan, f, g: [(0, 0, p, 0) for p in notes])
        P(sjj_rs, 'judge', lambda rep: ('ok', []))
        P(sjj_rs.mp3hash, 'warning', lambda p: self.changed)
        P(sjj_rs.taphash, 'sha256', lambda p: 'SHA')
        orig = Path.write_text

        def write_text(path, text, encoding=None, **k):
            c['write'].append((path.name, encoding))
            return orig(path, text, encoding='utf-8')
        P(Path, 'write_text', write_text)


def _marks(root, lang_code='H', n=5):
    m = root / 'mp3'
    m.mkdir(parents=True, exist_ok=True)
    (m / f'sjjm_{lang_code}_{n:03d}_marks.txt').write_text('x', encoding='utf-8')


def test_defaults_gen_and_reference(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path / 'data')
    sjj_rs.process_song(5)                                    # every default: lang H, data/, data/rs, audio on
    c = env.c
    data, out_root = Path('data'), Path('data/rs')
    gen = data / 'V9'
    assert c['locate'][0] == (gen, 'H', 5)
    assert c['score'][0] == ('XML', 'REPORT')
    assert c['pn'][0] == (5, 'H', data, out_root / 'H', gen)
    assert c['taps'][0] == (5, env.pn, data / 'mp3' / 'sjjm_H_005_marks.txt', None)   # same language: no reference
    mp3 = str(data / 'mp3' / 'sjjm_H_005.mp3')
    assert c['load'] == []                                    # with audio the recording is decoded once, stereo ...
    assert c['stereo'] == [(mp3,)]
    assert c['mono'] == [env.y44]
    assert c['resample'] == [('MONO', {'orig_sr': 44100, 'target_sr': sjj_rs.tapcheck.SR})]   # ... and derived
    assert c['oggy'][0] is env.y44                            # the same signal goes to the ogg
    assert c['book'][0] == (data / 'jwd' / 'f_H.jwpub',)
    assert c['ogg'] == [(out_root / 'H' / '005' / '005.ogg', str(data / 'mp3' / 'sjjm_H_005.mp3'), 0.25)]
    assert (out_root / 'H' / '005' / '005_report.json').exists()


def test_other_language_explicit_gen_and_nested_output(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    d = tmp_path / 'd'
    _marks(d)
    out_root, g = tmp_path / 'a' / 'b' / 'o', tmp_path / 'gg'
    sjj_rs.process_song(5, 'E', str(d), str(out_root), gen=str(g))     # the output folders do not exist yet
    c = env.c
    assert c['locate'][0] == (g, 'E', 5)
    assert c['pn'][0] == (5, 'E', d, out_root / 'E', g)
    _, _, _, reference = c['taps'][0]
    assert callable(reference)
    reference()
    assert c['pn'][1] == (5, 'H', d, out_root / 'H', g)
    assert c['book'][0] == (d / 'jwd' / 'f_E.jwpub',)
    details = {'rhythm_pattern': 'D-DU'}                     # a part's own intro detail (its info['intro'])
    assert c['intro_lines'][0] == ('blue', _slot('bass', 'bass_dropd'), 'E', details)   # in the edition's language
    assert c['intro_lines'][1] == ('green', _slot('bass_high'), 'E', details)
    assert c['intro_tones'][0] is env.cfg['tones']           # the configuration's catalogue labels a repeated variant
    # marks_root takes the tap file from elsewhere
    m = tmp_path / 'mr'
    m.mkdir()
    (m / 'sjjm_H_005_marks.txt').write_text('x', encoding='utf-8')
    (d / 'mp3' / 'sjjm_H_005_marks.txt').unlink()
    sjj_rs.process_song(5, 'H', d, out_root, marks_root=m, gen=g)
    assert c['taps'][-1][2] == m / 'sjjm_H_005_marks.txt'


def test_plan_and_part_specs(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    c = env.c
    assert c['plan'][0] == (env.song, env.pn, [1.0], 2.0, 0.7, ['F'])      # 44100 samples at 22050 Hz
    assert c['active'][0][0] is env.y
    assert c['active'][0][1] == 22050
    assert c['tl'][0] == (env.song, env.plan)
    got = {a[0].name: a[1:] for a in c['ixml']}
    assert all(a[1] is env.tl and a[2] is env.song and a[3] == 5 and a[4] == 'Tit' and a[9] == 'BOOK' for a in c['ixml'])
    spec = {a[0].name: a[5:9] for a in c['ixml']}
    assert spec == {'lead': ('Lead', 'lead', 1, 0), 'lg': ('Lead', 'lead', 1, 0), 'r': ('Rhythm', 'rhythm', 1, 0),
                    'rs': ('Rhythm', 'rhythm', 0, 1), 'p': ('Rhythm', 'rhythm', 1, 0),
                    'f': ('Rhythm', 'rhythm', 0, 1), 'a': ('Rhythm', 'rhythm', 1, 0), 'pt': ('Rhythm', 'rhythm', 1, 0),
                    'fu': ('Rhythm', 'rhythm', 1, 0), 'bc': ('Rhythm', 'rhythm', 1, 0), 'tr': ('Rhythm', 'rhythm', 1, 0), 'b': ('Bass', 'bass', 1, 0),
                    'bh': ('Bass', 'bass', 0, 0), 'bd': ('Bass', 'bass', 0, 1)}
    assert len(got) == 14
    out = tmp_path / 'o' / 'H' / '005'
    for key in ('lead', 'lead_expr', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger', 'rhythm_arp', 'rhythm_pattern', 'rhythm_full',
            'rhythm_boomchick', 'rhythm_triads', 'bass',
                'bass_high', 'bass_dropd'):
        assert (out / f'005_{key}.xml').read_text(encoding='utf-8').endswith('-é')
    rep = json.loads((out / '005_report.json').read_text(encoding='utf-8'))
    assert rep['capo'] == {'rhythm': 1, 'rhythm_simple': 2, 'rhythm_finger': 3}
    assert 'seconds' in rep
    assert rep['number'] == 5
    assert rep['lang'] == 'H'
    # the encodings of every text file written
    enc = dict(c['write'])
    assert all(v == 'utf-8' for k, v in c['write'] if not k.endswith('.csv'))
    assert {k for k, _ in c['write']} >= {'005_vocals.xml', '005_vocals_green.xml', '005_report.json', '005_lead.xml'}
    # note onset check of lead and the first bass variant
    assert [(a[0] is env.y, a[1], a[2]) for a in c['notes']] == [(True, [2, 4], 22050), (True, [6], 22050)]
    assert rep['timing']['note_onsets'] == {'lead': {'hit_pct': 1}, 'bass': {'hit_pct': 1}}


def test_only_the_variants_some_package_lists_are_built(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    env.cfg['packages'][0]['rhythm'] = _slot('rhythm', 'rhythm_simple')       # the reserves are listed nowhere now
    env.cfg['packages'][0]['lead'] = _slot('lead')
    env.cfg['packages'][1]['lead'] = _slot('lead')                            # green's lead_expr too
    out = tmp_path / 'o' / 'H' / '005'
    out.mkdir(parents=True)
    for name in ('005_rhythm_arp.xml', '005_check_rhythm_arp.mp3', '005_lead_expr.xml'):   # an earlier run's
        (out / name).write_text('old', encoding='utf-8')
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert {a[0].name for a in env.c['ixml']} == {'lead', 'r', 'rs', 'p', 'f', 'b', 'bh', 'bd'}
    assert not any((out / n).exists() for n in ('005_rhythm_arp.xml', '005_check_rhythm_arp.mp3', '005_lead_expr.xml'))
    assert env.c['intro_lines'][0][3] == {}                 # no pattern built: no intro detail


def test_a_configuration_without_the_report_rhythms_and_lead(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    for p in env.cfg['packages']:
        p.update(lead=_slot('lead_expr'), rhythm=_slot('rhythm_power', 'rhythm_arp'))
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    rep = json.loads((tmp_path / 'o' / 'H' / '005' / '005_report.json').read_text(encoding='utf-8'))
    assert rep['capo'] == {}                                 # neither rhythm nor rhythm_simple nor rhythm_finger built
    assert sjj_rs.capo_text(rep) == '- / -'
    assert sjj_rs.capo_text({'capo': {'rhythm': 2}}, '/') == '2/-'
    assert env.c['notes'][0][1] == []                        # the lead onsets come from lead_expr (no notes)


def test_sections_reach_only_the_variants_that_ask_for_them(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    (tmp_path / 'mp3' / 'sjjm_H_005_text.json').write_text(json.dumps({'paragraphs': {'4': '(REFRÉN)'}}), encoding='utf-8')
    monkeypatch.setitem(sjj_rs.VR.VARIANTS, 'rhythm_power',
                        dataclasses.replace(sjj_rs.VR.VARIANTS['rhythm_power'], sections=True))
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    c = env.c
    assert c['sections'] == [(env.song, ['L1'], {4: '(REFRÉN)'})]
    assert {a[0].name: a[10] for a in c['ixml']} == {'lead': None, 'lg': env.sections, 'r': None, 'rs': None, 'p': env.sections, 'f': None,
                                                     'a': env.sections, 'pt': env.sections, 'fu': env.sections, 'bc': env.sections, 'tr': env.sections, 'b': None, 'bh': None, 'bd': None}
    rep = json.loads((tmp_path / 'o' / 'H' / '005' / '005_report.json').read_text(encoding='utf-8'))
    assert rep['sections'] == {'source': 'score', 'list': [[0.0, 'verse'], [2.0, 'chorus']], 'why': ['SEC-WHY']}


def test_vocal_lines_segments_and_intro(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    c = env.c
    assert c['breaks'] == [(['L1'], v, 'HR') for v in (1, 2, 3, 4, 5)]       # every verse segment, after the intro one
    # starts or None: an empty list of paragraph starts reaches vocals_for_verse as None
    assert c['vfv'] == [(env.song, 1, [1, 3]), (env.song, 2, [2, 4]), (env.song, 3, [8]), (env.song, 4, None),
                        (env.song, 5, None)]
    items = [(10.0, 11.0, 'x'), (20.0, 24.0, 'y'), (21.0, 23.0, 'z')]
    assert len(c['gap']) == 1
    assert c['gap'][0][0] == items
    assert c['gap'][0][1] == {13.0, 20.0, 30.0, 40.0, 50.0}
    assert c['gap'][0][2] == sjj_rs.rsxml.EMPTY_LINE
    # intro lines only of the silent intro segment
    assert [(s.pos, s.kind) for s, _, _ in c['intro']] == [(1.0, 'intro'), (1.0, 'intro')]
    assert all(t is env.tl for _, t, _ in c['intro'])
    assert [lines for _, _, lines in c['intro']] == [('lines', 'blue', _slot('bass', 'bass_dropd'), 'H'),
                                                     ('lines', 'green', _slot('bass_high'), 'H')]
    assert [a[0] for a in c['vxml']] == [items + [('I', 1.0)]] * 2
    assert all(a[1] is env.tl for a in c['vxml'])
    # the vocals check mix uses the items of the first colour
    assert c['mixv'] == [(22050, env.tl, items + [('I', 1.0)], len(env.y))]


def test_beatmap_covers_and_check_audio(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    c = env.c
    out = tmp_path / 'o' / 'H' / '005'
    assert (out / '005_beatmap.csv').read_text() == (
        'beat;bar;time_in_recording;time_in_rocksmith_ogg\n1;1;1.250;1.500\n2;2;1.750;2.000\n')
    assert c['cover'] == [(out / '005_cover.png', 5, 'Tit', 'blue'), (out / '005_cover_green.png', 5, 'Tit', 'green')]
    assert [p['rgb'] for p in c['palette']] == [p['rgb'] for p in (PK.default()['packages'][0], env.cfg['packages'][1])]   # the packages' own
    names = [(a[0].name, a[3]) for a in c['enc']]
    keys = ['lead', 'lead_expr', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger', 'rhythm_arp', 'rhythm_pattern', 'rhythm_full',
            'rhythm_boomchick', 'rhythm_triads', 'bass',
            'bass_high', 'bass_dropd']
    assert names == [(f'005_check_{k}.mp3', 'mp3') for k in ['recording', *keys, 'vocals']]
    assert c['enc'][0][1] == 'REC'
    assert all(a[1] == 'MIX' and a[2] == 22050 for a in c['enc'][1:-1])
    assert c['enc'][-1][1] == 'MIXV'
    assert len(c['mix']) == 14
    assert c['clicks'] == [(env.tl, 22050, len(env.y))]            # the click track is computed once ...
    assert c['mixk'] == ['CLICKS'] * 14
    assert c['mixvk'] == ['CLICKS']   # ... and shared by every mix
    assert all(a[0] == 22050 and a[1] is env.tl and a[3] == len(env.y) for a in c['mix'])
    assert len(c['ogg']) == 1


def test_no_audio_outputs(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', audio=False, check_audio=False, gen=tmp_path / 'g')
    assert env.c['ogg'] == []
    assert env.c['stereo'] == []
    assert env.c['load'][0][1] == {'sr': sjj_rs.tapcheck.SR, 'mono': True}
    assert env.c['enc'] == []
    assert env.c['mixv'] == []


def test_report_content_status_and_encoding(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    env.song.title = 'Tőt'
    env.tl.shift = 0.12345
    times = iter([100.0])
    monkeypatch.setattr(sjj_rs.time, 'time', lambda: next(times, 102.34))
    env.plan.report['extra'] = np.float32(0.5)      # not JSON serializable without default=float
    _marks(tmp_path)
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    path = tmp_path / 'o' / 'H' / '005' / '005_report.json'
    text = path.read_bytes().decode('utf-8')
    assert 'Tőt' in text
    assert '\n "number": 5' in text
    assert ('005_report.json', 'utf-8') in env.c['write']
    assert rep['seconds'] == 2.3
    assert rep['rocksmith_shift_s'] == 0.123
    assert rep['time_signature'] == '4/4'
    assert rep['pickup'] == 0.5
    assert rep['marks_sha256'] == 'SHA'
    assert rep['capo'] == {'rhythm': 1, 'rhythm_simple': 2, 'rhythm_finger': 3}
    assert rep['status'] == 'check'                # blue's rhythm reserves are built, but no package plays them
    assert rep['why'] == [UNPLAYED]
    assert rep['dropped'] == {}
    assert json.loads(text)['timing']['extra'] == 0.5
    assert json.loads(text)['structure'][1] == ['verse', 1, 0.0, 4.0]
    env.cfg['packages'][0]['rhythm'] = _slot('rhythm', 'rhythm_simple')    # every built arrangement is played
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g', force=True)
    assert rep['status'] == 'ok'
    assert rep['why'] == []


UNPLAYED = sjj_rs.UNPLAYED_WHY + 'rhythm_arp, rhythm_pattern, rhythm_full, rhythm_boomchick, rhythm_triads'


def test_mapped_taps_and_changed_recording_make_the_song_check(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    env.mapped = True
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert rep['status'] == 'check'
    assert rep['why'] == [UNPLAYED, sjj_rs.TAPS.MAPPED_WHY]
    env.changed = 'W!'
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert rep['why'] == ['W!', UNPLAYED, sjj_rs.TAPS.MAPPED_WHY]
    env.mapped = False
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert rep['status'] == 'check'
    assert rep['why'] == ['W!', UNPLAYED]


def test_a_package_change_alone_refreshes_without_the_ogg(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    out = tmp_path / 'o' / 'H' / '005'
    sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    for name in ['005.ogg', '005_check_recording.mp3', '005_check_vocals.mp3', *(f'005_check_{k}.mp3' for k in PK.used(env.cfg))]:
        (out / name).write_bytes(b'x')                        # the faked audio writers made none of them
    c = env.c
    assert len(c['ogg']) == 1
    del c['enc'][:]
    env.cfg['packages'][1]['bass'] = _slot('bass_high', 'bass_walk')      # green gets a variant more
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert rep['refreshed'] is True
    assert len(c['ogg']) == 1                                 # the ogg is kept
    assert len(c['stereo']) == 1                              # nothing new to hear: the recording is not decoded again
    assert len(c['notes']) == 2                               # nor compared with the notes (lead + bass of the first run)
    assert rep['timing']['note_onsets'] == {'lead': {'hit_pct': 1}, 'bass': {'hit_pct': 1}}
    assert c['plan'][-1] == c['plan'][0]                      # the plan is made from the stored length and start
    assert [a[0].name for a in c['enc']] == []                # bass_walk is not made by the faked bass_parts
    env.bass['bass_walk'] = _part('bw', 'bonus', notes=[6])
    env.cfg['packages'][1]['bass'] = _slot('bass_high', 'bass_walk', 'bass')
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    assert rep['refreshed'] is True
    assert len(c['ogg']) == 1
    assert [a[0].name for a in c['enc']] == ['005_check_bass_walk.mp3']
    assert len(c['stereo']) == 2                              # the new check audio needs the recording
    rep = sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g', force=True)
    assert 'refreshed' not in rep
    assert len(c['ogg']) == 2       # --force redoes everything


def test_a_refresh_measures_again_what_the_stored_report_cannot_tell(monkeypatch, tmp_path):
    env = _Env(monkeypatch, tmp_path)
    _marks(tmp_path)
    out = tmp_path / 'o' / 'H' / '005'
    run = lambda: sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    first = run()
    assert first['signal'] == {'seconds': 2.0, 'active_start': 0.7}
    assert first['onset_parts'] == {'lead': 'lead', 'bass': 'bass'}
    for name in ['005.ogg', '005_check_recording.mp3', '005_check_vocals.mp3', *(f'005_check_{k}.mp3' for k in PK.used(env.cfg))]:
        (out / name).write_bytes(b'x')
    c = env.c
    env.cfg['packages'][0]['name'] = 'Renamed'
    del env.bass['bass']                                      # another bass is the first one now
    rep = run()
    assert rep['refreshed'] is True
    assert rep['onset_parts']['bass'] == 'bass_high'
    assert len(c['stereo']) == 2
    assert len(c['notes']) == 4
    report = out / '005_report.json'                          # a report without the measured values
    stored = json.loads(report.read_text(encoding='utf-8'))
    del stored['signal']
    report.write_text(json.dumps(stored), encoding='utf-8')
    env.cfg['packages'][0]['name'] = 'Renamed again'
    assert run()['signal'] == first['signal']
    assert len(c['stereo']) == 3
