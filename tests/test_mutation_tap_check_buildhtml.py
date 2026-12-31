"""Mutation step 40: exact output of tap_check._build_html."""
import tap_check as TC


def _row(**kw):
    row = {'mepsParagraphId': 7, 'score_text': 'la la', 'raw_marker_s': 61.5, 'computed_start_s': 62.25,
           'diff_start_s': 0.0125, 'next_marker_s': 65.0, 'computed_end_s': 66.5, 'diff_end_s': -0.034,
           'bpm': 96.04, 'fit_max_resid_s': 0.0123, 'segment_mp3': 'seg.mp3', 'viz_png': 'v.png',
           'gate2_error': True}
    row.update(kw)
    return row


class _Out:
    def __init__(self):
        self.calls = []

    def __truediv__(self, name):
        self.name = name
        return self

    def write_text(self, html, *args, **kw):
        self.calls.append((html, args, kw))


def _build(report, n=7, title='T'):
    out = _Out()
    TC._build_html(n, title, report, out)
    assert out.name == 'index.html'
    assert len(out.calls) == 1
    html, args, kw = out.calls[0]
    assert args == ()
    assert kw == {'encoding': 'utf-8'}
    return html


def _report(**kw):
    rep = {'number': 7, 'gate2_errors': [1, 2], 'status': 'check', 'why': ['a', 'b'],
           'verses': {'1': [_row()], '2': []}}
    rep.update(kw)
    return rep


def _verse(s):
    return (
        f'<h2>Verse {s}</h2><p>melody (lead):<br><audio controls src="007_check_lead_v{s}.mp3"></audio></p>'
        f'<p>bass (-12):<br><audio controls src="007_check_bass_v{s}.mp3"></audio></p>'
        f'<details><summary>technical version with clicks</summary>'
        f'<audio controls src="007_check_v{s}.mp3"></audio></details>'
        '<table border=1 cellpadding=4><tr><th>meps</th><th>text</th>'
        '<th>raw marker</th><th>tapped start</th><th>difference</th>'
        '<th>next marker</th><th>tapped end/next start</th><th>difference</th>'
        '<th>BPM</th><th>max. deviation from the line</th><th>mp3 segment</th><th>note map</th></tr>')


def test_build_html_exact_body():
    rep = _report()
    html = _build(rep)
    body = html.split('</head><body>', 1)[1].split('\n<div id="lightbox"', 1)[0]
    expected = (
        '<h1>007 - T (hand-tapped note onsets, with stray taps repaired)</h1>'
        '<p><b>status: <span style="color:#ef6c00">check</span></b> - a; b</p>'
        '<p>The note onsets tapped by ear (data file: data/mp3/sjjm_&lt;lang&gt;_&lt;n&gt;_marks.txt) '
        'are put 1:1, in singing order, onto the notes of the score. Gate 2 shows '
        'how accurate the jw.org marker is.</p>'
        f'<p><b>Gate 2 (tapped note onset &gt;{TC.GATE2_MARGIN_S}s past the next jw.org marker) - '
        'marker accuracy flags: 2</b></p>'
        + TC._fixes_html(rep) +
        '<h2>Whole song, every arrangement preview</h2>'
        '<div id="tracks"><audio id="player" preload="metadata" src="007_check_lead_full.mp3"></audio>'
        '<audio id="rec" preload="metadata"></audio>'
        '<div id="ctl"><button id="play">Play</button>'
        '<input id="pos" type="range" min="0" max="0" step="0.01" value="0">'
        '<span id="time">0:00 / 0:00</span></div>'
        '<div id="vols"><label id="recbox" hidden>Recording <input id="recvol" type="range" min="0" max="100" '
        'value="70"></label> <label>Part <input id="partvol" type="range" min="0" max="100" value="100">'
        '</label></div>'
        f'<div id="drift">{TC.DRIFT_NOTE}</div>'
        '<div id="now">tap check: melody (lead)</div><div class="grp"><b>tap check:</b> '
        '<button class="trk" data-src="007_check_lead_full.mp3" onclick="pick(this)">melody (lead)</button>'
        '<button class="trk" data-src="007_check_bass_full.mp3" onclick="pick(this)">bass (-12)</button>'
        '<button class="trk" data-src="007_check_full.mp3" onclick="pick(this)">with clicks</button></div></div>'
        + _verse('1') + TC._row_html(_row()) + '</table>' + _verse('2') + '</table>')
    assert body == expected


def test_build_html_status_colors_and_defaults():
    for st, col in (('ok', '#2e7d32'), ('check', '#ef6c00'), ('bad', '#c62828'), ('weird', '#000')):
        assert f'style="color:{col}">{st}</span>' in _build(_report(status=st))
    html = _build({'number': 7, 'gate2_errors': [], 'verses': {}})
    assert '<span style="color:#000">?</span></b> - </p>' in html
    assert f'<script>{TC.PLAYER_JS}</script>' in html


def test_song_tracks_reads_the_rs_folder(tmp_path):
    rs, out = tmp_path / 'rs' / 'H' / '007', tmp_path / 'tap_check' / 'H' / '007'
    rs.mkdir(parents=True)
    out.mkdir(parents=True)
    for key in ('vocals', 'bass', 'rhythm_walk_comp', 'lead', 'unknown_key'):
        (rs / f'007_check_{key}.mp3').write_bytes(b'')
    tracks = TC._song_tracks(7, out, rs)
    assert tracks[:3] == TC._song_tracks(7, out, None)
    assert tracks[3:] == [('lead', 'main', '../../../rs/H/007/007_check_lead.mp3'),
                          ('rhythm', 'walk comp', '../../../rs/H/007/007_check_rhythm_walk_comp.mp3'),
                          ('bass', 'main', '../../../rs/H/007/007_check_bass.mp3'),
                          ('lyrics', 'timing', '../../../rs/H/007/007_check_vocals.mp3')]


def test_song_tracks_other_drive(tmp_path, monkeypatch):
    rs = tmp_path / 'rs'
    rs.mkdir()
    (rs / '007_check_lead.mp3').write_bytes(b'')

    def boom(*_a):
        raise ValueError
    monkeypatch.setattr(TC.os.path, 'relpath', boom)
    assert TC._song_tracks(7, tmp_path / 'out', rs)[3][2] == (rs / '007_check_lead.mp3').resolve().as_uri()


def test_player_two_audio_elements_and_recording_paths():
    tracks = [('tap check', 'with clicks', '007_check_full.mp3'),
              ('bass', 'main', '../../../rs/H/007/007_check_bass.mp3'),
              ('rhythm', 'walk comp', 'file:///D:/rs/007/007_check_rhythm_walk_comp.mp3'),
              ('lyrics', 'timing', '../../../rs/H/007/007_check_vocals.mp3')]
    html = TC._player_html(tracks)
    assert html.count('<audio ') == 2
    assert 'controls' not in html
    assert html.count('data-rec="../../../rs/H/007/007_check_recording.mp3"') == 2
    assert 'data-rec="file:///D:/rs/007/007_check_recording.mp3"' in html
    assert '<button class="trk" data-src="007_check_full.mp3" onclick="pick(this)">' in html
    for control in ('id="play"', 'id="pos"', 'id="time"', 'id="recvol"', 'id="partvol"'):
        assert control in html
    assert 'value="70"' in html
    assert 'value="100"' in html
    assert 'drift' in TC.DRIFT_NOTE
    assert 'GUI' in TC.DRIFT_NOTE
    assert TC.DRIFT_NOTE in html


def test_player_script_keeps_the_two_in_step():
    js = TC.PLAYER_JS
    assert 'AudioContext' not in js
    assert 'fetch(' not in js  # file:// pages cannot load into Web Audio
    assert "part.addEventListener('play',playRec)" in js
    assert "part.addEventListener('seeked',syncRec)" in js
    assert 'rec.currentTime=part.currentTime' in js
    assert 'Math.abs(rec.currentTime-part.currentTime)>0.04' in js
    assert "rec.addEventListener('error'" in js
    assert "$('recbox').hidden=true" in js  # an older generation
