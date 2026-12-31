"""Mutation-killing test for sjj_rs.write_index (exact index.html)."""
import html

import sjj_rs


def _player(n, key, lab):
    return (f'<div class="p">{lab}<br><audio controls preload="none" '
            f'src="{n:03d}/{n:03d}_check_{key}.mp3"></audio></div>')


def _ok(n, parts=None):
    r = {'number': n, 'title': 'T<%d>é' % n, 'status': 'ok', 'why': ['w1', 'w<2>'],
         'structure': [('verse', 1, 0.0, 8.0)], 'capo': {'rhythm': 0, 'rhythm_simple': 2},
         'timing': {'tap_fixes': {'corrected': 1, 'removed': 2, 'ritardando?': 3}, 'bpm_median': 90,
                    'note_onsets': {k: {'hit_pct': 50, 'random_pct': 20, 'shift_s': 0.0} for k in ('lead', 'bass')}}}
    if parts is not None:
        r['parts'] = parts
    if n == 2:
        r['dropped'] = {'bass_expr': 'bass'}
    return r


def test_write_index_exact_html(tmp_path, monkeypatch):
    seen = {}
    real = sjj_rs.Path.write_text

    def rec(self, data, *args, **kw):
        seen[self.name] = (args, kw.get('encoding'))
        return real(self, data, *args, **kw)
    monkeypatch.setattr(sjj_rs.Path, 'write_text', rec)
    (tmp_path / 'H' / '012').mkdir(parents=True)
    (tmp_path / 'H' / '012' / '012_paragraph_notes.json').write_text('{}', encoding='utf-8')
    reports = [{'number': 12, 'status': 'error', 'why': ['A' * 300 + 'tail<é']},
               {'number': 9, 'status': 'no-taps', 'why': ['x' * 199 + 'yz']},
               _ok(2, {'bass': 1, 'bass_dropd': 1, 'bass_walk': 0}), _ok(1)]
    for n, keys in ((1, sjj_rs.OLD_REPORT_PARTS), (2, ('bass', 'bass_dropd', 'bass_walk'))):
        _audio(tmp_path, n, (*keys, 'vocals'))
    sjj_rs.write_index(reports, tmp_path, 'H')
    assert seen['index.html'] == ((), 'utf-8')
    got = (tmp_path / 'H' / 'index.html').read_bytes().decode('utf-8').replace('\r\n', '\n')

    def row(n, parts):
        keys = parts + [('vocals', 'vocals')]
        players = ''.join(_player(n, k, lab) for k, lab in keys)
        return (f'<tr><td><a href="{n:03d}/{n:03d}_report.json">{n}</a></td><td>{html.escape("T<%d>é" % n)}</td>'
                '<td style="color:#2e7d32;font-weight:bold">ok</td>'
                '<td>v1<br>taps fixed 1c 2r 3rit, note onsets 50/50/20%<br>90 bpm, capo 0 / 2</td>'
                f'<td>{players}</td><td>{"bass_expr -&gt; bass" if n == 2 else ""}</td><td>w1; w&lt;2&gt;</td></tr>')
    exp = ('<!doctype html><meta charset="utf-8"><title>Rocksmith check</title>'
           '<style>body{font:14px sans-serif;margin:16px}td,th{border-bottom:1px solid #ccc;padding:4px 8px;vertical-align:top}'
           '.p{display:inline-block;margin-right:6px;font-size:11px}audio{height:28px;width:150px}</style>'
           '<h2>Rocksmith arrangements (H): 4 songs</h2>'
           '<p>Listen to the check files per song (recording + metronome + the synthesized part). '
           'Start with the songs marked <b>check</b>.</p>'
           '<table><tr><th>#</th><th>title</th><th>status</th><th>timing</th><th>check audio</th><th>dropped (equivalent -&gt; kept)</th><th>notes</th></tr>'
           + row(1, [('lead', 'lead'), ('rhythm', 'rhythm'), ('rhythm_simple', 'simple'), ('rhythm_power', 'power'),
                     ('rhythm_finger', 'finger'), ('bass', 'bass')])
           + row(2, [('bass', 'bass'), ('bass_dropd', 'bass dropd'), ('bass_walk', 'bass walk')])
           + f'<tr><td>9</td><td colspan="7" style="color:#777">no-taps: {"x" * 198}yz</td></tr>'.replace(
               'x' * 198 + 'yz', ('x' * 199 + 'yz')[-200:])
           + '<tr><td>12<br><a href="012/012_paragraph_notes.json">paragraph notes</a></td>'
           '<td colspan="7" style="color:#c62828">error: ' + html.escape(('A' * 300 + 'tail<é')[-200:]) + '</td></tr>'
           + '</table>')
    assert got == exp


def _audio(root, n, keys):
    folder = root / 'H' / f'{n:03d}'
    folder.mkdir(parents=True, exist_ok=True)
    for k in keys:
        (folder / f'{n:03d}_check_{k}.mp3').write_bytes(b'')


def test_write_index_lists_every_registry_variant_in_order(tmp_path):
    parts = {k: 0 for k in ('bass_stem', 'rhythm_arp', 'lead', 'lead_expr', 'bass_melody_expr')}
    _audio(tmp_path, 4, (*parts, 'vocals'))
    sjj_rs.write_index([_ok(4, parts)], tmp_path, 'H')
    got = (tmp_path / 'H' / 'index.html').read_text(encoding='utf-8')
    want = [('lead', 'lead'), ('lead_expr', 'lead expr'), ('rhythm_arp', 'rhythm arp'),
            ('bass_melody_expr', 'bass melody expr'), ('bass_stem', 'bass stem'), ('vocals', 'vocals')]
    assert ''.join(_player(4, k, lab) for k, lab in want) in got


def test_write_index_links_only_existing_check_audio(tmp_path):
    _audio(tmp_path, 5, ('lead',))
    (tmp_path / 'H' / '006').mkdir(parents=True)
    sjj_rs.write_index([_ok(5, {'lead': 0, 'rhythm': 0}), _ok(6, {'lead': 0})], tmp_path, 'H')
    got = (tmp_path / 'H' / 'index.html').read_text(encoding='utf-8')
    assert _player(5, 'lead', 'lead') in got
    assert '005_check_rhythm.mp3' not in got
    assert '005_check_vocals.mp3' not in got
    assert '<td>no check audio (made with --no-check-audio)</td>' in got


def test_write_index_check_status_colour(tmp_path):
    r = _ok(3)
    r['status'] = 'check'
    (tmp_path / 'H').mkdir()
    sjj_rs.write_index([r], tmp_path, 'H')
    got = (tmp_path / 'H' / 'index.html').read_text(encoding='utf-8')
    assert '<td style="color:#ef6c00;font-weight:bold">check</td>' in got
