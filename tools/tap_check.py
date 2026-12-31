"""Check of the hand-tapped note onsets of a song, and the report the user looks at after tapping it.

The taps (the GUI's tap window - start.cmd, Tap File column - or the Android app,
data/mp3/sjjm_<lang>_<NNN>_marks.txt) are assigned to the notes of the score paragraph by paragraph (sjjrs/taps.py)
and stray taps are repaired (sjjrs/tap_fix.py): inside one jwpub paragraph the tempo is nearly constant, so the
tapped time of a note lies close to a line through its neighbours; a tap far from it (more than 3.5 robust sigmas AND
more than 80 ms) gets the value of the line. A late tap on the last note of a line may be a real ritardando, so it is
only reported. The raw tap file is never modified: the corrected taps go to `<n>_marks_fixed.txt` (same format), the
list of changes to `<n>_tap_fixes.json` and the top of `index.html`; the note maps show the raw taps (red x) next to
the corrected ones. The tap count must match the score's onset count (one extra tap in a paragraph is repaired, a
missing tap is an error that names the paragraphs).

Output per song: data/V<version>/tap_check/<lang>/<NNN>/ with index.html (tap-fix table, note maps, per-line mp3
segments), one wide player for every whole-song arrangement preview (sjj_rs.py's arrangement and lyrics tracks
are played together with the recording, each with its own volume), arrangement previews (clicks at the computed line starts/ends and a synthesized lead and bass part over the
recording) and `<n>_tap_report.json`. A missing
`data/V<version>/rs/<lang>/<NNN>/<NNN>_paragraph_notes.json` is generated first.

A song whose inputs (taps, recording, score, code) are those of its stored report is not checked again; when only the list of
arrangement previews changed (a new package with a new arrangement), only its page is written again. `--force` redoes all.

Usage (all songs that have a tap file in data/mp3):
    python tools/tap_check.py --with-marks
    python tools/tap_check.py 1 73 --marks-root data/mp3
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import librosa
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import audio as AUD  # noqa: E402
from sjjrs import config, mp3hash, progress, webtext  # noqa: E402
from sjjrs.filehash import sha256  # noqa: E402
from sjjrs.tap_fix import expand_times, fit_paragraph  # noqa: E402
from sjjrs.taps import MAPPED_WHY, REC_LANG, build_lines, fmt_t, load_taps, marks_path, marks_text, recording_path  # noqa: E402
import jwpub_paragraph_notes  # noqa: E402
import sjj_rs  # noqa: E402  (parse_songs)

TAP_CHECK_GROUP = 'tap check'
TABLE_END = '</table>'

GATE2_MARGIN_S = 1.0


def _segment_mp3(y, sr, t0, t1, path, pad=0.2):
    i0 = max(0, int((t0 - pad) * sr))
    i1 = min(len(y), int((t1 + pad) * sr))
    AUD.encode(path, y[i0:i1][:, None], sr, 'mp3')


def _plot_notemap(notes, note_times, raw_marker, next_marker, path, raw_times=None):
    """The tapped note onsets against their score position, so a rubato/tempo curve within the line
    becomes visible."""
    qs = [nt['q'] for nt in notes]
    fig, ax = plt.subplots(figsize=(6.5, 3.2), dpi=150)
    ax.plot(note_times, qs, 'o-', color='#06c', label='note onset (corrected)')
    if raw_times is not None:
        moved = [i for i, (a, b) in enumerate(zip(raw_times, note_times)) if abs(a - b) > 1e-6]
        if moved:
            ax.plot([raw_times[i] for i in moved], [qs[i] for i in moved], 'x', color='#d33', ms=9, mew=2,
                    label='raw tap')
    ax.axvline(raw_marker, color='#d33', ls='--', lw=1.2, label='raw marker (jw.org)')
    if next_marker is not None:
        ax.axvline(next_marker, color='#999', ls='--', lw=1.0, label='next marker (jw.org)')
    ax.set_xlabel('t (s)', fontsize=9)
    ax.set_ylabel('score (quarters)', fontsize=9)
    ax.tick_params(labelsize=8)
    ax.legend(fontsize=7, loc='best')
    fig.tight_layout(pad=0.4)
    fig.savefig(path)
    plt.close(fig)


def judge(report):
    g2 = len(report['gate2_errors'])
    why, level = [], 0
    if g2:
        why.append(f'gate 2 (tapped note onset >{GATE2_MARGIN_S}s past the jw.org marker of the next '
                   f'line - a sign of marker drift, or of a wrongly assigned tap): {g2}')
        level = max(level, 1)
    if report.get('mapped'):
        why.append(MAPPED_WHY)
        level = max(level, 1)
    return ['ok', 'check'][level], why


def _fix_summary(fixes):
    def count(kind):
        return sum(1 for f in fixes if f['kind'] == kind)
    return (f'tap fixes: {count("corrected")} corrected, {count("removed")} extra tap removed, '
            f'{count("ritardando?")} possible ritardando (left), '
            f'{count("kept")} kept (order), '
            f'{count("skipped")} short lines skipped')


def _line_timing(ln, note_times, next_tap):
    """Returns (tempo, detected_end) of a line from its note times and the next line's first tap."""
    notes = ln['notes']
    tempo = None
    if notes[-1]['q'] > notes[0]['q']:     # false for a single note too
        tempo = (note_times[-1] - note_times[0]) / (notes[-1]['q'] - notes[0]['q'])
    if next_tap is not None:
        return tempo, next_tap
    last_note_dur_q = max(0.0, ln['q1'] - notes[-1]['q'])
    return tempo, note_times[-1] + last_note_dur_q * (tempo or 0.5)


def _line_row(ln, idx, markers, taps, raw_taps, cursor):
    """Builds the report row of one line; returns (row, note_times, raw_times, next_marker, new cursor)."""
    notes = ln['notes']
    onsets = ln['onsets']
    u_times = taps[cursor:cursor + len(onsets)]
    u_raw = raw_taps[cursor:cursor + len(onsets)]
    note_times = expand_times(notes, onsets, u_times)
    raw_times = expand_times(notes, onsets, u_raw)
    fit = fit_paragraph([nt['q'] for nt in onsets], u_raw) if len(onsets) >= 4 else None
    cursor += len(onsets)
    next_tap = taps[cursor] if cursor < len(taps) else None

    detected_start = note_times[0]
    tempo, detected_end = _line_timing(ln, note_times, next_tap)
    bpm = 60.0 / tempo if tempo else None

    next_marker = markers[idx + 1] if idx + 1 < len(markers) else None
    gate2 = bool(next_marker is not None and detected_end > next_marker + GATE2_MARGIN_S)

    row = {
        'mepsParagraphId': ln['mepsParagraphId'], 'line_in_verse': idx + 1,
        'jwpub_text': ln['jwpub_text'], 'score_text': ln['score_text'], 'q0': ln['q0'], 'q1': ln['q1'],
        'raw_marker_s': markers[idx], 'computed_start_s': detected_start,
        'computed_end_s': detected_end, 'next_marker_s': next_marker,
        'diff_start_s': detected_start - markers[idx],
        'diff_end_s': (detected_end - next_marker) if next_marker is not None else None,
        'tempo_s_per_quarter': tempo, 'bpm': bpm,
        'notes': notes, 'note_times': note_times, 'raw_note_times': raw_times,
        'fit_max_resid_s': float(np.abs(fit[3]).max()) if fit else None,
        'gate2_error': gate2,
    }
    return row, note_times, raw_times, next_marker, cursor


def _verse_rows(n, v, lines, taps, raw_taps, cursor, out_dir, report):
    """Rows of one verse (with the notemap pictures); gate-2 errors go into `report`. Returns (rows, cursor)."""
    markers = [l['marker_start_s'] for l in lines]
    verse_out = []
    for idx, ln in enumerate(lines):
        row, note_times, raw_times, next_marker, cursor = _line_row(ln, idx, markers, taps, raw_taps, cursor)
        if row['gate2_error']:
            report['gate2_errors'].append({'verse': v, 'mepsParagraphId': ln['mepsParagraphId'],
                                           'diff_s': row['diff_end_s']})
        viz_name = f'{n:03d}_notemap_meps{ln["mepsParagraphId"]}.png'
        _plot_notemap(ln['notes'], note_times, markers[idx], next_marker, out_dir / viz_name, raw_times)
        row['viz_png'] = viz_name
        verse_out.append(row)
    return verse_out, cursor


def _add_segments(y, sr, verse_out, n, out_dir):
    # A line's computed end is the next tap, which is exactly the next line's computed start (its first
    # onset), so the segment ends at computed_end_s for every line.
    for row in verse_out:
        seg_name = f'{n:03d}_seg_meps{row["mepsParagraphId"]}.mp3'
        _segment_mp3(y, sr, row['computed_start_s'], row['computed_end_s'], out_dir / seg_name)
        row['segment_mp3'] = seg_name


def _code_hash():
    return hashlib.sha256(Path(__file__).read_bytes() + sjj_rs.code_hash().encode()).hexdigest()


def _file_hash(path):
    return sha256(path) if Path(path).is_file() else None


def _inputs(n, lang, data, gen, pn, marks, mp3_path, sr, tracks):
    """Everything the output of a song depends on, in the form json gives it back. `notes` stands for the score, the
    jwpub and the text of `lang`; another language may take the taps over by the recording language's notes
    (load_taps' reference), so it depends on their sources too."""
    inputs = {'code': _code_hash(), 'taps': _file_hash(marks), 'recording': _file_hash(mp3_path), 'sr': sr,
              'notes': hashlib.sha256(json.dumps(pn, sort_keys=True).encode('utf-8')).hexdigest(),
              'tracks': [list(t) for t in tracks]}
    if lang != REC_LANG:
        try:
            score = _file_hash(sjj_rs.locate_song(gen, REC_LANG, n)[0])
        except FileNotFoundError:
            score = None
        inputs['reference'] = [score, _file_hash(webtext.cache_path(data, REC_LANG, n)),
                               _file_hash(sjj_rs._jwpub_files(lang, data)[REC_LANG])]
    return inputs


def _stored_report(n, out_dir):
    """(report, its inputs) of an earlier run whose files all exist, else (None, None)."""
    try:
        report = json.loads((out_dir / f'{n:03d}_tap_report.json').read_text(encoding='utf-8'))
        inputs = report.pop('inputs')
        need = ['index.html', f'{n:03d}_marks_fixed.txt', f'{n:03d}_tap_fixes.json']
        need += [f'{n:03d}_check_{kind}full.mp3' for kind in ('', 'lead_', 'bass_')]
        for v, rows in report['verses'].items():
            need += [f'{n:03d}_check_{kind}v{v}.mp3' for kind in ('', 'lead_', 'bass_')]
            need += [row[key] for row in rows for key in ('viz_png', 'segment_mp3')]
    except (OSError, ValueError, KeyError):
        return None, None
    return (report, inputs) if all((out_dir / f).exists() for f in need) else (None, None)


def _write_report(n, out_dir, report, inputs):
    (out_dir / f'{n:03d}_tap_report.json').write_text(
        json.dumps({**report, 'inputs': inputs}, ensure_ascii=False, indent=1, default=float), encoding='utf-8')


def _unchanged(n, out_dir, inputs):
    """The stored report (with `skipped` set, in memory only) when nothing but the list of arrangement previews changed since it
    was made, else None; for a changed list the page is written again."""
    report, old = _stored_report(n, out_dir)
    if report is None or {**old, 'tracks': None} != {**inputs, 'tracks': None}:
        return None
    if old['tracks'] != inputs['tracks']:
        _build_html(n, report['title'], report, out_dir, inputs['tracks'])
        _write_report(n, out_dir, report, inputs)
    return {**report, 'skipped': True}


def process_song(n, data='data', lang='H', out_root='data/tap_check', marks_root=None, sr=22050, gen=None, force=False):
    data = Path(data)
    gen = Path(gen) if gen else data / f'V{config.version()}'
    pn = jwpub_paragraph_notes.cached_paragraph_notes(n, lang, data, gen / 'rs' / lang, gen)
    mp3_path = recording_path(data / 'mp3', REC_LANG, n)
    marks = marks_path(marks_root or data / 'mp3', REC_LANG, n)
    out_dir = Path(out_root) / lang / f'{n:03d}'
    tracks = _song_tracks(n, out_dir, gen / 'rs' / lang / f'{n:03d}')

    if mp3hash.warning(mp3_path):
        print(f'WARNING song {n}: {mp3hash.warning(mp3_path)}')
    inputs = _inputs(n, lang, data, gen, pn, marks, mp3_path, sr, tracks)
    if not force:
        done = _unchanged(n, out_dir, inputs)
        if done:
            return done
    y, _ = librosa.load(str(mp3_path), sr=sr, mono=True)
    reference = None if lang == REC_LANG else (
        lambda: jwpub_paragraph_notes.cached_paragraph_notes(n, REC_LANG, data, gen / 'rs' / REC_LANG, gen))
    t = load_taps(n, pn, marks, reference)
    raw_taps, taps, fixes = t.raw, t.taps, t.fixes
    by_verse = build_lines(pn)
    verses = sorted(by_verse)
    report = {'number': n, 'title': pn['title'], 'tap_fixes': fixes, 'gate2_errors': [], 'verses': {},
              'mapped': t.mapped}

    out_dir.mkdir(parents=True, exist_ok=True)

    cursor = 0
    for v in verses:
        lines = [ln for ln in by_verse[v] if ln['notes']]     # unmatched lead-sheet markers carry no notes/taps
        if not lines:
            continue
        verse_out, cursor = _verse_rows(n, v, lines, taps, raw_taps, cursor, out_dir, report)
        _add_segments(y, sr, verse_out, n, out_dir)
        report['verses'][str(v)] = verse_out

    report['status'], report['why'] = judge(report)
    report['why'].append(_fix_summary(fixes))
    (out_dir / f'{n:03d}_marks_fixed.txt').write_text(marks_text(taps), encoding='utf-8')
    (out_dir / f'{n:03d}_tap_fixes.json').write_text(
        json.dumps(fixes, ensure_ascii=False, indent=1, default=float), encoding='utf-8')

    (out_dir / f'{n:03d}_tap_report.json').unlink(missing_ok=True)      # written last: it says that the rest is complete
    _build_audio(n, y, sr, report, out_dir)
    _build_html(n, pn['title'], report, out_dir, tracks)
    _write_report(n, out_dir, report, inputs)
    return report


# --------------------------------------------------------------------------------------------- audio

def _click(out, sr, t, freq, amp, dur=0.03, decay=120):
    i0 = int(t * sr)
    m = int(dur * sr)
    end = i0 + m
    if i0 < 0 or end >= len(out):
        return
    k = np.arange(m) / sr
    out[i0:end] += amp * np.sin(2 * np.pi * freq * k) * np.exp(-k * decay)


def _render_verse_check(y, sr, rows, t_lo, t_hi):
    i_lo, i_hi = int(t_lo * sr), int(t_hi * sr)
    lo, hi = max(0, i_lo), min(len(y), i_hi)
    seg = y[lo:hi].copy()
    out = np.zeros(len(seg))
    off = t_lo
    for row in rows:
        _click(out, sr, row['computed_start_s'] - off, 1500, 0.9, dur=0.05, decay=80)
        _click(out, sr, row['raw_marker_s'] - off, 900, 0.5, dur=0.04, decay=100)
        _click(out, sr, row['computed_end_s'] - off, 2000, 0.5, dur=0.05, decay=90)
        for t in row['note_times'][1:]:
            _click(out, sr, t - off, 2600, 0.18, dur=0.015, decay=250)
    mix = 0.75 * seg + out[:len(seg)]
    return mix / max(1.0, np.abs(mix).max() / 0.98)


def _note_span(rows, i, j):
    row = rows[i]
    nt = row['note_times']
    t0 = nt[j]
    n_notes = len(nt)
    if j + 1 < n_notes:
        t1 = nt[j + 1]
    elif i + 1 < len(rows):
        t1 = rows[i + 1]['computed_start_s']
    else:
        t1 = row['computed_end_s']
    return t0, max(t0 + 0.05, t1)


def _render_verse_parts(y, sr, rows):
    t_lo = rows[0]['computed_start_s'] - 1.5
    t_hi = rows[-1]['computed_end_s'] + 2.5
    n = int((t_hi - t_lo) * sr)
    lead, bass = np.zeros(n), np.zeros(n)
    for i, row in enumerate(rows):
        for j, note in enumerate(row['notes']):
            t0, t1 = _note_span(rows, i, j)
            t0, dur = t0 - t_lo, t1 - t0
            hi, lo = max(note['pitches']), min(note['pitches'])
            AUD._tone(lead, sr, t0, dur, hi, 0.22, 1.1, harm=(1.0, 0.45, 0.25))
            AUD._tone(bass, sr, t0, dur, lo - 12, 0.28, 1.6, harm=(1.0, 0.35))
    i_lo = max(0, int(t_lo * sr))
    seg = y[i_lo:i_lo + n]
    seg = np.pad(seg, (0, max(0, n - len(seg))))

    def _mix(part):
        m = 0.65 * seg + part[:n]
        return m / max(1.0, np.abs(m).max() / 0.98)
    return _mix(lead), _mix(bass)


def _build_audio(n, y, sr, report, out_dir):
    for v_str, rows in report['verses'].items():
        t_lo = rows[0]['raw_marker_s'] - 2.0
        t_hi = rows[-1]['computed_end_s'] + 3.0
        mix = _render_verse_check(y, sr, rows, t_lo, t_hi)
        AUD.encode(out_dir / f'{n:03d}_check_v{v_str}.mp3', mix[:, None], sr, 'mp3')
        lead, bass = _render_verse_parts(y, sr, rows)
        AUD.encode(out_dir / f'{n:03d}_check_lead_v{v_str}.mp3', lead[:, None], sr, 'mp3')
        AUD.encode(out_dir / f'{n:03d}_check_bass_v{v_str}.mp3', bass[:, None], sr, 'mp3')

    all_rows = [r for rows in report['verses'].values() for r in rows]
    t_lo = all_rows[0]['raw_marker_s'] - 2.0
    t_hi = all_rows[-1]['computed_end_s'] + 3.0
    mix = _render_verse_check(y, sr, all_rows, t_lo, t_hi)
    AUD.encode(out_dir / f'{n:03d}_check_full.mp3', mix[:, None], sr, 'mp3')
    lead, bass = _render_verse_parts(y, sr, all_rows)
    AUD.encode(out_dir / f'{n:03d}_check_lead_full.mp3', lead[:, None], sr, 'mp3')
    AUD.encode(out_dir / f'{n:03d}_check_bass_full.mp3', bass[:, None], sr, 'mp3')


# ---------------------------------------------------------------------------------------------- html

def _row_html(row):
    g2 = ' class="err"' if row.get('gate2_error') else ''
    seg = f'<audio controls preload="none" src="{row["segment_mp3"]}"></audio>' if row.get('segment_mp3') else ''
    viz = f'<img src="{row["viz_png"]}" loading="lazy" onclick="showImg(this.src)">' if row.get('viz_png') else ''
    bpm = f"{row['bpm']:.1f}" if row.get('bpm') else '-'
    de = row['diff_end_s']
    fr = f"{row['fit_max_resid_s'] * 1000:.0f} ms" if row.get('fit_max_resid_s') is not None else '-'
    de_s = f"{de * 1000:+.0f} ms" if de is not None else '-'
    return (f"<tr><td>{row['mepsParagraphId']}</td><td>{row['score_text']}</td>"
           f"<td>{fmt_t(row['raw_marker_s'])}</td><td>{fmt_t(row['computed_start_s'])}</td>"
           f"<td>{row['diff_start_s'] * 1000:+.0f} ms</td>"
           f"<td{g2}>{fmt_t(row['next_marker_s'])}</td><td{g2}>{fmt_t(row['computed_end_s'])}</td>"
           f"<td{g2}>{de_s}</td><td>{bpm}</td><td>{fr}</td>"
           f"<td>{seg}</td><td>{viz}</td></tr>")


def _fixes_html(report):
    fixes = report.get('tap_fixes', [])
    shown = [f for f in fixes if f['kind'] != 'skipped']
    skipped = [f for f in fixes if f['kind'] == 'skipped']
    out = ['<h2>Tap fixes</h2>',
           '<p>A robust line (Theil-Sen) is fitted per line (meps paragraph) against the score position of the notes; '
           'a tap more than 3.5 robust sigmas and more than 80 ms off the line gets the value of the line. A '
           'late last note of a line may be a real ritardando: that is only reported. The raw marks file is not changed, '
           f'the corrected taps: <code>{report["number"]:03d}_marks_fixed.txt</code>.</p>']
    if shown:
        out.append('<table border=1 cellpadding=4><tr><th>verse</th><th>meps</th><th>note #</th>'
                   '<th>text</th><th>raw</th><th>corrected</th><th>change</th><th>kind</th></tr>')
        for f in shown:
            if f['kind'] == 'removed':
                out.append(f"<tr><td>{f['verse']}</td><td>{f['mepsParagraphId']}</td><td>tap {f['note_index'] + 1}</td>"
                           f"<td>{f['text']}</td><td>{fmt_t(f['raw_s'])}</td><td>(removed)</td><td>-</td>"
                           f"<td>{f['kind']}</td></tr>")
                continue
            out.append(f"<tr><td>{f['verse']}</td><td>{f['mepsParagraphId']}</td><td>{f['note_index'] + 1}</td>"
                       f"<td>{f['text']}</td><td>{fmt_t(f['raw_s'])}</td><td>{fmt_t(f['fixed_s'])}</td>"
                       f"<td>{f['diff_s'] * 1000:+.0f} ms</td><td>{f['kind']}</td></tr>")
        out.append(TABLE_END)
    else:
        out.append('<p><b>No stray tap found.</b></p>')
    if skipped:
        out.append(f'<p>Skipped (&lt;4 notes, too few for the fit): {len(skipped)} lines.</p>')
    return ''.join(out)


def _song_tracks(n, out_dir, rs_dir):
    """(group, label, src) of every whole-song arrangement preview of the song, for the one wide player at the top of the page:
    the tap check's own three (melody, bass, with clicks), then each arrangement's check audio of sjj_rs.py found in
    rs_dir (registry order, then the vocals' lyrics timing), src relative to out_dir."""
    tracks = [(TAP_CHECK_GROUP, 'melody (lead)', f'{n:03d}_check_lead_full.mp3'),
              (TAP_CHECK_GROUP, 'bass (-12)', f'{n:03d}_check_bass_full.mp3'),
              (TAP_CHECK_GROUP, 'with clicks', f'{n:03d}_check_full.mp3')]
    if rs_dir is None:
        return tracks
    for key in [*sjj_rs.VR.VARIANTS, 'vocals']:
        f = Path(rs_dir) / f'{n:03d}_check_{key}.mp3'
        if not f.exists():
            continue
        group = sjj_rs.VR.VARIANTS[key].instrument if key in sjj_rs.VR.VARIANTS else 'lyrics'
        label = key[len(group) + 1:].replace('_', ' ') if key.startswith(group + '_') else 'main'
        try:
            src = Path(os.path.relpath(f, out_dir)).as_posix()
        except ValueError:                              # another drive: no relative path
            src = f.resolve().as_uri()
        tracks.append((group, label if group != 'lyrics' else 'timing', src))
    return tracks


DRIFT_NOTE = ('The browser plays the recording and the part with two separate players, so the recording may drift '
              'slightly against the part (tens of milliseconds). To listen to the exact timing, use the arrangement-preview '
              'player of the program\'s window (the GUI), which plays them sample-exact. The "tap check" tracks have '
              'the recording mixed in.')


def _recording_attr(group, src):
    """data-rec of a track's button: the song's recording next to the arrangement / lyrics arrangement previews of sjj_rs.py
    (metronome + part only). The tap check's own tracks already have the recording mixed in: none."""
    if group == TAP_CHECK_GROUP:
        return ''
    return f' data-rec="{re.sub(r"_check_[^/]*[.]mp3$", "_check_recording.mp3", src)}"'


def _player_html(tracks):
    """One wide player and a row of buttons per track group; a button switches the track, keeping the position, the play
    state and the volumes, so the parts can be compared at the same spot. The player is two <audio> elements driven by
    one set of controls (PLAYER_JS): the selected track and, for sjj_rs.py's tracks, the song's recording."""
    groups = {}
    for group, label, src in tracks:
        groups.setdefault(group, []).append(
            f'<button class="trk" data-src="{src}"{_recording_attr(group, src)} onclick="pick(this)">{label}</button>')
    rows = ''.join(f'<div class="grp"><b>{g}:</b> {"".join(bs)}</div>' for g, bs in groups.items())
    first = tracks[0][2]
    return (f'<div id="tracks"><audio id="player" preload="metadata" src="{first}"></audio>'
            '<audio id="rec" preload="metadata"></audio>'
            '<div id="ctl"><button id="play">Play</button>'
            '<input id="pos" type="range" min="0" max="0" step="0.01" value="0">'
            '<span id="time">0:00 / 0:00</span></div>'
            '<div id="vols"><label id="recbox" hidden>Recording <input id="recvol" type="range" min="0" max="100" '
            'value="70"></label> <label>Part <input id="partvol" type="range" min="0" max="100" value="100">'
            '</label></div>'
            f'<div id="drift">{DRIFT_NOTE}</div>'
            f'<div id="now">{tracks[0][0]}: {tracks[0][1]}</div>{rows}</div>')


# No Web Audio API: the page is opened from file://, where the browser refuses to fetch the files.
PLAYER_JS = """const part=document.getElementById('player'),rec=document.getElementById('rec');
const $=id=>document.getElementById(id);
let withRec=false,noRec=false;
function syncRec(){if(withRec)rec.currentTime=part.currentTime;}
function playRec(){if(withRec){syncRec();rec.play().catch(()=>{});}}
function setRec(b){const src=b.dataset.rec;withRec=!!src&&!noRec;$('recbox').hidden=!withRec;rec.pause();
if(withRec&&rec.getAttribute('src')!==src)rec.src=src;}
function clock(s){s=Math.floor(s||0);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
function show(){$('play').textContent=part.paused?'Play':'Pause';$('pos').max=part.duration||0;
$('pos').value=part.currentTime;$('time').textContent=clock(part.currentTime)+' / '+clock(part.duration);}
function volumes(){rec.volume=$('recvol').value/100;part.volume=$('partvol').value/100;}
function pick(b){const t=part.currentTime,go=!part.paused;
part.src=b.dataset.src;setRec(b);part.addEventListener('loadedmetadata',()=>{
part.currentTime=Math.min(t,part.duration||t);syncRec();if(go)part.play();},{once:true});
document.querySelectorAll('button.trk').forEach(x=>x.classList.toggle('on',x===b));
$('now').textContent=b.parentNode.querySelector('b').textContent+' '+b.textContent;}
['play','pause','emptied','timeupdate','durationchange','seeked'].forEach(e=>part.addEventListener(e,show));
part.addEventListener('play',playRec);part.addEventListener('playing',playRec);
['pause','waiting','ended'].forEach(e=>part.addEventListener(e,()=>rec.pause()));
part.addEventListener('seeked',syncRec);
rec.addEventListener('error',()=>{noRec=true;withRec=false;$('recbox').hidden=true;});
setInterval(()=>{if(withRec&&!part.paused&&!rec.seeking&&Math.abs(rec.currentTime-part.currentTime)>0.04)syncRec();},200);
$('play').addEventListener('click',()=>{if(part.paused){playRec();part.play();}else part.pause();});
$('pos').addEventListener('input',()=>{part.currentTime=+$('pos').value;syncRec();});
$('recvol').addEventListener('input',volumes);$('partvol').addEventListener('input',volumes);
document.addEventListener('DOMContentLoaded',()=>{volumes();const b=document.querySelector('button.trk');
if(b){b.classList.add('on');setRec(b);}});
"""


def _build_html(n, title, report, out_dir, tracks=None):
    """Write the report's index.html (status line, Gate 2 count, tap fixes, the whole-song player of every arrangement preview,
    per-verse audio and tables) into out_dir; tracks: _song_tracks (default: the tap check's own three)."""
    tracks = tracks or _song_tracks(n, out_dir, None)
    g2 = len(report['gate2_errors'])
    status = report.get('status', '?')
    colors = {'ok': '#2e7d32', 'check': '#ef6c00', 'bad': '#c62828'}
    body = [f"<h1>{n:03d} - {title} (hand-tapped note onsets, with stray taps repaired)</h1>",
           f'<p><b>status: <span style="color:{colors.get(status, "#000")}">{status}</span></b>'
           f' - {"; ".join(report.get("why", []))}</p>',
           '<p>The note onsets tapped by ear (data file: data/mp3/sjjm_&lt;lang&gt;_&lt;n&gt;_marks.txt) '
           'are put 1:1, in singing order, onto the notes of the score. Gate 2 shows '
           'how accurate the jw.org marker is.</p>',
           f"<p><b>Gate 2 (tapped note onset &gt;{GATE2_MARGIN_S}s past the next jw.org marker) - "
           f"marker accuracy flags: {g2}</b></p>",
           _fixes_html(report),
           '<h2>Whole song, every arrangement preview</h2>',
           _player_html(tracks)]
    for v_str, rows in report['verses'].items():
        body.append(f"<h2>Verse {v_str}</h2>")
        body.append('<p>melody (lead):<br>'
                    f'<audio controls src="{n:03d}_check_lead_v{v_str}.mp3"></audio></p>')
        body.append('<p>bass (-12):<br>'
                    f'<audio controls src="{n:03d}_check_bass_v{v_str}.mp3"></audio></p>')
        body.append('<details><summary>technical version with clicks</summary>'
                    f'<audio controls src="{n:03d}_check_v{v_str}.mp3"></audio></details>')
        body.append('<table border=1 cellpadding=4><tr>'
                    '<th>meps</th><th>text</th>'
                    '<th>raw marker</th><th>tapped start</th><th>difference</th>'
                    '<th>next marker</th><th>tapped end/next start</th><th>difference</th>'
                    '<th>BPM</th><th>max. deviation from the line</th><th>mp3 segment</th><th>note map</th></tr>')
        body.extend(_row_html(r) for r in rows)
        body.append(TABLE_END)
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<style>body{{font-family:sans-serif}} table{{border-collapse:collapse;margin-bottom:2em}}
td,th{{padding:4px 8px}} tr.err{{background:#fdd}} td.err{{background:#fdd}}
audio{{width:160px}} img{{width:260px;cursor:zoom-in}}
#tracks{{position:sticky;top:0;background:#fff;padding:6px 0;z-index:5;border-bottom:1px solid #ccc}}
#ctl,#vols{{margin:4px 0}} #pos{{width:min(900px,70%);vertical-align:middle}} #play{{width:64px}}
#vols label{{margin-right:2em}} #vols input{{vertical-align:middle}}
#drift{{font-size:12px;color:#777;max-width:1100px}} #now{{font-size:13px;color:#555;margin:2px 0 6px}}
.grp{{margin:3px 0}} .grp b{{display:inline-block;width:80px}}
button.trk{{margin:2px;padding:2px 8px;border:1px solid #999;border-radius:4px;background:#f4f4f4;cursor:pointer}}
button.trk.on{{background:#1565c0;color:#fff;border-color:#1565c0}}
#lightbox{{display:none;position:fixed;inset:0;background:rgba(0,0,0,.8);z-index:9;
  align-items:center;justify-content:center;cursor:zoom-out}}
#lightbox img{{width:auto;max-width:95vw;max-height:95vh;cursor:zoom-out}}</style>
</head><body>{''.join(body)}
<div id="lightbox" onclick="this.style.display='none'"><img id="lightbox-img" src=""></div>
<script>function showImg(src){{document.getElementById('lightbox-img').src=src;
document.getElementById('lightbox').style.display='flex';}}</script>
<script>{PLAYER_JS}</script>
</body></html>"""
    (out_dir / 'index.html').write_text(html, encoding='utf-8')


def _worker(a):
    n, kw = a
    try:
        return process_song(n, **kw)
    except Exception:
        return {'number': n, 'status': 'error', 'why': [traceback.format_exc(limit=3)[-600:]]}


def _n_lines(r):
    return sum(len(rows) for rows in r['verses'].values())


def write_summary(reports, out_root, lang):
    reports = [{k: v for k, v in r.items() if k != 'skipped'} for r in sorted(reports, key=lambda r: r['number'])]
    d = Path(out_root) / lang
    d.mkdir(parents=True, exist_ok=True)
    (d / 'summary.json').write_text(json.dumps(reports, ensure_ascii=False, indent=1, default=float),
                                    encoding='utf-8')
    lines = ['| # | title | status | gate2 | lines | notes |',
             '|---|---|---|---|---|---|']
    for r in reports:
        if r['status'] == 'error':
            lines.append(f"| {r['number']} | | **error** | | | {r['why'][0][-120:]} |")
            continue
        notes = '; '.join(r['why'])
        lines.append(f"| {r['number']} | {r['title']} | {r['status']} | {len(r['gate2_errors'])} | "
                     f"{_n_lines(r)} | {notes} |")
    (d / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    write_index(reports, out_root, lang)


def write_index(reports, out_root, lang):
    import html as html_mod
    rows = []
    colors = {'ok': '#2e7d32', 'check': '#ef6c00', 'bad': '#c62828'}  # error rows are written separately
    for r in sorted(reports, key=lambda r: r['number']):
        n = r['number']
        if r['status'] == 'error':
            rows.append(f'<tr><td>{n}</td><td colspan="5" style="color:#c62828">error: '
                       f'{html_mod.escape(r["why"][0][-200:])}</td></tr>')
            continue
        notes = '; '.join(r['why'])
        rows.append(
            f'<tr><td><a href="{n:03d}/index.html">{n}</a></td><td>{html_mod.escape(r["title"])}</td>'
            f'<td style="color:{colors[r["status"]]};font-weight:bold">{r["status"]}</td>'
            f'<td>g2 {len(r["gate2_errors"])}</td><td>{_n_lines(r)}</td><td>{html_mod.escape(notes)}</td></tr>')
    ok_n = sum(1 for r in reports if r.get('status') == 'ok')
    check_n = sum(1 for r in reports if r.get('status') == 'check')
    bad_n = sum(1 for r in reports if r.get('status') in ('bad', 'error'))
    doc = ('<!doctype html><meta charset="utf-8"><title>tap check</title>'
          '<style>body{font:14px sans-serif;margin:16px}td,th{border-bottom:1px solid #ccc;'
          'padding:4px 8px;vertical-align:top}</style>'
          f'<h2>Tap check ({lang}): {len(reports)} songs</h2>'
          f'<p>ok: {ok_n}, check: {check_n}, bad/error: {bad_n} - hand-tapped note onsets put onto '
          "the score's own notes. Gate 2 flags the accuracy of the jw.org marker.</p>"
          '<table><tr><th>#</th><th>title</th><th>status</th><th>gates</th>'
          '<th>lines</th><th>notes</th></tr>' + ''.join(rows) + TABLE_END)
    (Path(out_root) / lang / 'index.html').write_text(doc, encoding='utf-8')


def _line(r):
    if r['status'] == 'error':
        return f"{r['number']:3d} ERROR {r['why'][0][-160:]}"
    return (f"{r['number']:3d} {r.get('title', '')[:30]:30s} {r['status']:5s}{' (unchanged)' if r.get('skipped') else ''} "
            f"gate2 {len(r['gate2_errors'])} ({_n_lines(r)} lines)")


def _select_songs(a):
    """The song numbers the command line asks for (--with-marks: every tapped song, optionally restricted)."""
    if not a.with_marks:
        return list(config.ALL_SONGS) if a.all else sjj_rs.parse_songs(a.songs)
    songs = sorted(int(m.group(1)) for p in Path(a.marks_root or Path(a.data) / 'mp3').glob(f'sjjm_{REC_LANG}_*_marks.txt')
                   if (m := re.search(r'_(\d+)_marks', p.name)))
    if a.songs:
        wanted = set(sjj_rs.parse_songs(a.songs))
        songs = [n for n in songs if n in wanted]
    return songs


def _run_songs(songs, kw, jobs):
    """Checks the songs (in parallel with jobs > 1), printing one line per finished song; returns the reports."""
    reports = []
    if jobs > 1 and len(songs) > 1:
        AUD.warm_numba()
        with ProcessPoolExecutor(jobs) as ex:
            for r in ex.map(_worker, [(n, kw) for n in songs]):
                reports.append(r)
                print(_line(r), flush=True)
                progress.report(len(reports) / len(songs), f'tap check {len(reports)}/{len(songs)}')
        return reports
    for n in songs:
        r = _worker((n, kw))
        reports.append(r)
        print(_line(r), flush=True)
        progress.report(len(reports) / len(songs), f'tap check {len(reports)}/{len(songs)}')
    return reports


def main():
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', help='song numbers or ranges, e.g. 73; with --with-marks, restricts it '
                    'to these songs instead of every tapped one')
    ap.add_argument('--all', action='store_true', help='all songs 1-164 (only those with a _marks.txt work)')
    ap.add_argument('--with-marks', action='store_true',
                    help='every song that has a _marks.txt in --marks-root (a missing paragraph-notes file is '
                         'generated with jwpub_paragraph_notes.py first)')
    ap.add_argument('--data', default='data', help='downloads root (recordings, tap files, jwpub)')
    ap.add_argument('--gen', default=None, help='generated-files root the MusicXML/rs outputs live under '
                    '(default <data>/V<version>, see sjjrs.config.gen_dir)')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--out', default=None, help='default <gen>/tap_check')
    ap.add_argument('--marks-root', default=None, help='folder of the tap files (default <data>/mp3)')
    ap.add_argument('--jobs', type=int, default=config.default_jobs())
    ap.add_argument('--force', action='store_true', help='check every song again, also the unchanged ones')
    a = ap.parse_args()
    gen = a.gen or str(Path(a.data) / f'V{config.version()}')
    out = a.out or str(Path(gen) / 'tap_check')
    songs = _select_songs(a)
    if not songs:
        ap.error('give song numbers, ranges (e.g. 1-20), --all or --with-marks')
    kw = {'data': a.data, 'lang': a.lang, 'out_root': out, 'marks_root': a.marks_root, 'gen': gen, 'force': a.force}
    t0 = time.time()
    reports = _run_songs(songs, kw, a.jobs)
    if len(songs) > 1:
        write_summary(reports, out, a.lang)
        bad = [r['number'] for r in reports if r['status'] in ('bad', 'error')]
        chk = [r['number'] for r in reports if r['status'] == 'check']
        print(f'\n{len(reports)} songs in {time.time() - t0:.0f} s; check: {chk}; bad/error: {bad}')


if __name__ == '__main__':
    main()
