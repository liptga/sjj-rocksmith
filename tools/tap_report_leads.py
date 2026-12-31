#!/usr/bin/env python3
"""Why a tap file does not fit the score: a detailed, per-paragraph report with score pictures, text and audio slices.

    python tools/tap_report_leads.py 152 154 156         # data/V<version>/tap_report/H/<NNN>/ and .../index.html
    python tools/tap_report_leads.py 152-164 --lang H

For every song it compares, paragraph by paragraph (a paragraph = one printed line of the jwpub with its marker time from
the jw.org media API), the number of taps inside the paragraph's time window with the number of distinct note onsets the
score has there. Where they differ, the report shows what the user needs to fix the tap file (the GUI's tap window, the
Android app's edit / import): the measures with the picture of the system from the generated `leadsheet_review`, the onsets with
their syllables, the taps of the window with their indices in the tap file and the intervals, the mp3 slice of the
window, the same line in the other verses and a guess which tap is extra / which note has none (a line fit of the tap
times against the score positions). It also finds the cases that are NOT tapping mistakes: a song without paragraphs
(no markers from the API, or verse chunks that do not fit) and paragraphs matched to the wrong place of the score.
"""
import argparse
import html
import json
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import audio as AUD  # noqa: E402
from sjjrs import config  # noqa: E402
from sjjrs.tap_fix import MARKER_LEAD_S, onset_lines, window_counts  # noqa: E402
from sjjrs.taps import fmt_t, marks_path, parse_marks  # noqa: E402
import jwpub_paragraph_notes  # noqa: E402
import sjj_rs  # noqa: E402

TABLE_END = '</table>'
NOTE_NAMES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
CSS = ('body{font:14px sans-serif;margin:16px;max-width:1100px}img{max-width:100%;border:1px solid #ccc}'
       'table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #ccc;padding:2px 7px;text-align:right}'
       'td.l,th.l{text-align:left}.bad{color:#b00;font-weight:bold}.ok{color:#080}.guess{background:#fff3b0}'
       '.col{display:flex;gap:24px;flex-wrap:wrap}h3{margin-top:28px;border-top:2px solid #888;padding-top:8px}'
       '.note{background:#f4f4f4;padding:6px 10px}')


def pitch_name(p):
    return f'{NOTE_NAMES[p[0] % 12]}{p[0] // 12 - 1}' if p else '?'


def fit_residual(q, t):
    """Sum of the absolute residuals of the least-squares line t(q); the tempo of a line is nearly constant."""
    q, t = np.asarray(q, float), np.asarray(t, float)
    if len(q) < 3:
        return 0.0
    a, b = np.polyfit(q, t, 1)
    return float(np.abs(t - (a * q + b)).sum())


def guess(q, taps):
    """('extra', index in taps) / ('missing', index in q) with the cost of the best and the second best, or None."""
    n, m = len(q), len(taps)
    if m == n + 1:
        costs = [(fit_residual(q, np.delete(taps, j)), j) for j in range(m)]
        kind = 'extra'
    elif m == n - 1 and m >= 3:
        costs = [(fit_residual(np.delete(q, k), taps), k) for k in range(n)]
        kind = 'missing'
    else:
        return None
    costs.sort()
    return kind, costs[0][1], costs[0][0], costs[1][0] if len(costs) > 1 else None


def system_of_measures(xml_path):
    """{measure number: system index (0-based)} from the new-system marks of a lead sheet MusicXML."""
    root = ET.parse(xml_path).getroot()
    out, system = {}, -1
    for m in root.iter('measure'):
        pr = m.find('print')
        if pr is not None and pr.get('new-system') == 'yes':
            system += 1
        out[int(m.get('number'))] = max(system, 0)
    return out


def findings_without_lines(pn, markers):
    if pn['lines']:
        return None
    if not markers:
        return ('The jw.org media API sends NO markers (paragraph start times) for this song, so the pipeline has no paragraph windows '
                'to assign the taps to. This is not a tapping mistake; a marker-free assignment (the taps in singing order against the '
                'score) would be needed in the pipeline.')
    return (f'The API has {len(markers)} markers but the score has a different verse structure ({pn.get("why")}): the jwpub prints '
            'a verse (or a coda line) that the lead sheet does not carry as a lyric verse. This is a reader / pipeline matter, not a tapping '
            'mistake.')


def wrong_place(lines):
    """Paragraphs whose score position runs backwards inside their verse: a repeated line matched to the first occurrence."""
    bad = []
    last = {}
    for i, ln in enumerate(lines):
        if ln['q0'] is None:
            continue
        v = ln['verse']
        if v in last and ln['q0'] < last[v]:
            bad.append(i)
        else:
            last[v] = ln['q0']
    return bad


def slice_mp3(mp3, t0, t1, out):
    import librosa
    y, sr = librosa.load(str(mp3), sr=22050, mono=True, offset=max(0, t0), duration=t1 - max(0, t0))
    AUD.encode(out, y[:, None], sr, 'mp3')


def one_song(n, lang, data, out_root, review_root, gen=None):
    data = Path(data)
    gen = Path(gen) if gen else data / f'V{config.version()}'
    rs_root = gen / 'rs' / lang
    pn = jwpub_paragraph_notes.cached_paragraph_notes(n, lang, data, rs_root, gen)
    cfg = config.load()
    mp3 = data / cfg['recordings']['dir'] / cfg['recordings']['file_pattern'].format(lang=cfg['recordings']['language'], n=n)
    taps = parse_marks(marks_path(data / cfg['recordings']['dir'], cfg['recordings']['language'], n))
    out = Path(out_root) / f'{n:03d}'
    out.mkdir(parents=True, exist_ok=True)
    lines = pn['lines']
    from sjjrs import jwpub_align
    markers = jwpub_align.load_manifest_markers(data / cfg['recordings']['dir'] / 'manifest.json').get(n)
    parts = [f'<h2 id="s{n}">{n}. {html.escape(pn["title"])}</h2>']
    summary = {'number': n, 'title': pn['title'], 'taps': len(taps), 'onsets': None, 'problems': []}
    why = findings_without_lines(pn, markers)
    if why:
        parts.append(f'<p class="note"><b>{len(taps)} taps, no paragraphs.</b> {html.escape(why)}</p>')
        summary['problems'].append('no paragraph windows: ' + why.split('.')[0])
        return parts, summary
    ulines = onset_lines(lines)
    n_on = sum(len(u['notes']) for u in ulines)
    summary['onsets'] = n_on
    got, want, wrong, unmatched = _line_stats(taps, lines, ulines)
    parts.append(f'<p><b>{len(taps)} taps, {n_on} onsets in the score paragraphs</b> '
                 f'({"difference " + format(len(taps) - n_on, "+d") if len(taps) != n_on else "equal"}).</p>')
    edges0 = ulines[0]['marker_start_s'] - MARKER_LEAD_S
    bad = [i for i in range(len(lines)) if want[i] != got[i] or i in wrong or i in unmatched]
    _paragraph_table(parts, lines, want, got, wrong, unmatched, bad)
    early = _early_taps(parts, summary, taps, ulines, edges0)
    if not bad and not early:
        parts.append('<p class="ok">Every paragraph window has exactly as many taps as onsets; if the pipeline still stops, the totals or the '
                     'order are the problem (see the message of sjj_rs.py).</p>')
    # pictures
    xml, _ = jwpub_paragraph_notes.locate_song(gen, lang, n)
    sysmap = system_of_measures(xml)
    review = Path(review_root) / f'{n:03d}'
    pictures = _pictures_fit(review, sysmap)
    edges = [ln['marker_start_s'] - MARKER_LEAD_S for ln in ulines] + [float('inf')]
    tarr = np.asarray(taps, float)
    first_idx = np.concatenate([[0], np.cumsum(got)])
    for i in bad:
        _report_bad_line(parts, summary, i, lines, ulines, want, got, i in wrong, i in unmatched,
                         (n, mp3, out, edges, tarr, first_idx, pictures, sysmap, review))
    return parts, summary


def _line_stats(taps, lines, ulines):
    """(taps per window, onsets per line, indices of lines matched to the wrong place, indices of unmatched lines)."""
    got = window_counts(taps, ulines)
    want = [len(u['notes']) for u in ulines]
    unmatched = [i for i, ln in enumerate(lines) if not ln['matched'] and ln['jwpub_text'].strip()]
    return got, want, wrong_place(lines), unmatched


def _pictures_fit(review, sysmap):
    """Whether the review folder holds exactly one score picture per system of the lead sheet."""
    n_png = len(list(review.glob('s*.png')))          # a missing folder globs to nothing
    return bool(n_png) and max(sysmap.values()) + 1 == n_png


def _early_taps(parts, summary, taps, ulines, edges0):
    early = [(k + 1, t) for k, t in enumerate(taps) if t < edges0]
    if early:
        summary['problems'].append(f'{len(early)} taps before the first paragraph (tap file #{early[0][0]}-#{early[-1][0]})')
        parts.append(f'<p class="bad">{len(early)} taps lie before the first paragraph window (the first line starts at '
                     f'{fmt_t(ulines[0]["marker_start_s"])}), in the intro: ' + ', '.join(f'#{k} {fmt_t(t)}' for k, t in early)
                     + '. The score has no sung note there, so they are extra (instrument intro?) and have to be deleted from the tap file.</p>')
    return early


def _report_bad_line(parts, summary, i, lines, ulines, want, got, is_wrong, is_unmatched, ctx):
    n, mp3, out, edges, tarr, first_idx, pictures, sysmap, review = ctx
    ln, u = lines[i], ulines[i]
    parts.append(f'<h3>verse {ln["verse"]}, paragraph {ln["mepsParagraphId"]}: {html.escape(ln["jwpub_text"])}</h3>')
    parts.append('<p class="bad">' + ' '.join(_problem_sentences(ln, want[i], got[i], is_wrong, is_unmatched)) + '</p>')
    t0, t1 = edges[i], min(edges[i + 1], ln['marker_start_s'] + ln['marker_duration_s'] + 3.0)
    mine = tarr[(tarr >= edges[i]) & (tarr < edges[i + 1])]
    if ln['q0'] is not None and u['notes']:
        _note_and_tap_tables(parts, n, ln, u, mine, int(first_idx[i]), pictures, sysmap, review, out)
    _same_rhythm_elsewhere(parts, lines, i, u, got, want)
    _audio_slice(parts, n, ln, mp3, t0, t1, out)
    summary['problems'].append(f'verse {ln["verse"]} paragraph {ln["mepsParagraphId"]}: {want[i]} onsets / {got[i]} taps'
                               + (' (wrong place)' if is_wrong else ''))


def _problem_sentences(ln, want_i, got_i, is_wrong, is_unmatched):
    problem = []
    if is_wrong:
        problem.append('The matcher placed this line at the FIRST occurrence of the same words '
                       f'(q {ln["q0"]}-{ln["q1"]}, measure {ln["bar_index_0based"] + 1}), but it comes after the previous line of the verse. '
                       'The onsets below are from the wrong place, so no tap can fit: a matching bug (textmatch), not a tap mistake.')
    if want_i != got_i:
        problem.append(f'{want_i} onsets in the score, {got_i} taps in the time window.')
    if is_unmatched:
        problem.append('The text of this paragraph was not found in the score.')
    return problem


def _audio_slice(parts, n, ln, mp3, t0, t1, out):
    name = f'p{ln["mepsParagraphId"]}_v{ln["verse"]}.mp3'
    try:
        slice_mp3(mp3, t0, t1, out / name)
        parts.append(f'<p>Recording of the window ({fmt_t(t0)} - {fmt_t(t1)}): <audio controls src="{n:03d}/{name}"></audio></p>')
    except Exception as e:       # no audio libs / file: the report is still useful
        parts.append(f'<p>(no audio slice: {html.escape(str(e))})</p>')


def _paragraph_table(parts, lines, want, got, wrong, unmatched, bad):
    parts.append('<table><tr><th class="l">verse / paragraph</th><th>start</th><th class="l">text</th><th>onsets</th><th>taps</th><th class="l">note</th></tr>')
    for i, ln in enumerate(lines):
        if not ln['jwpub_text'].strip():
            continue
        note = ''
        if i in wrong:
            note = 'matched to the wrong place of the score (position runs backwards)'
        elif i in unmatched:
            note = 'text not found in the score'
        cls = ' class="bad"' if i in bad else ''
        parts.append(f'<tr{cls}><td class="l">{ln["verse"]} / {ln["mepsParagraphId"]}</td><td>{fmt_t(ln["marker_start_s"])}</td>'
                     f'<td class="l">{html.escape(ln["jwpub_text"][:50])}</td><td>{want[i]}</td><td>{got[i]}</td><td class="l">{note}</td></tr>')
    parts.append(TABLE_END)


def _syllable(ln, q):
    return ' '.join(x['text'] for x in ln['notes'] if abs(x['q'] - q) < 1e-6)


def _score_pictures(parts, n, ln, measures, first_m, sysmap, review, out):
    for s in sorted({sysmap.get(m, 0) for m in measures}):
        name = f's{n:03d}_{s + 1:02d}.png'
        shutil.copy(review / f's{s + 1:02d}.png', out / name)
        parts.append(f'<div><img src="{n:03d}/{name}"></div>')
    parts.append(f'<p>Measures {measures[0]}-{measures[-1]} of the lead sheet (the green / blue labels under the staff: pitch, length, syllable). '
                 f'The line starts at q = {ln["q0"]}, i.e. measure {first_m}, beat offset {ln["beat_offset_in_first_bar"]}.</p>')


def _guess_sentence(ln, q, mine, k0, g):
    kind, idx, cost, second = g
    what = (f'tap #{k0 + idx + 1} at {fmt_t(mine[idx])} looks EXTRA (delete it)' if kind == 'extra'
            else f'onset #{idx + 1} (q {q[idx]:g}, "{_syllable(ln, q[idx])}") looks like it has NO tap '
                 f'(add one at about the yellow position)')
    sure = '' if second is None or cost <= 0.5 * second else ' - not clear-cut, listen to the slice'
    return (f'<p class="note">Guess (line fit of tap times against score positions): <b>{what}</b>'
            f' (misfit {cost:.2f} s against {second:.2f} s for the next best){sure}.</p>')


def _note_and_tap_tables(parts, n, ln, u, mine, k0, pictures, sysmap, review, out):
    first_m = ln['bar_index_0based'] + 1
    if pictures:
        measures = list(range(first_m, first_m + ln['n_bars']))
        _score_pictures(parts, n, ln, measures, first_m, sysmap, review, out)
    q = [nt['q'] for nt in u['notes']]
    g = guess(q, mine) if len(mine) >= 3 else None
    rows = ['<table><tr><th>#</th><th>q</th><th>pitch</th><th class="l">syllable</th></tr>']
    for j, nt in enumerate(u['notes']):
        cls = ' class="guess"' if g and g[0] == 'missing' and g[1] == j else ''
        rows.append(f'<tr{cls}><td>{j + 1}</td><td>{nt["q"]:g}</td><td>{pitch_name(nt["pitches"])}</td>'
                    f'<td class="l">{html.escape(_syllable(ln, nt["q"]))}</td></tr>')
    rows.append(TABLE_END)
    trows = ['<table><tr><th>tap file #</th><th>time</th><th>since previous</th></tr>']
    for j, tt in enumerate(mine):
        cls = ' class="guess"' if g and g[0] == 'extra' and g[1] == j else ''
        dt = '' if j == 0 else f'{tt - mine[j - 1]:.3f} s'
        trows.append(f'<tr{cls}><td>{k0 + j + 1}</td><td>{fmt_t(tt)}</td><td>{dt}</td></tr>')
    trows.append(TABLE_END)
    parts.append('<div class="col"><div><b>Onsets of the score (one tap each)</b>' + ''.join(rows) + '</div><div><b>Taps in the time window</b>'
                 + ''.join(trows) + '</div></div>')
    if g:
        parts.append(_guess_sentence(ln, q, mine, k0, g))


def _same_rhythm_elsewhere(parts, lines, i, u, got, want):
    """The same line (same rhythm relative to its start) in the other verses."""
    ln = lines[i]
    if ln['q0'] is None:
        return
    mine_rhythm = [round(nt['q'] - ln['q0'], 3) for nt in u['notes']]
    sib = [(j, x) for j, x in enumerate(lines) if j != i and x['q0'] is not None and x['verse'] != ln['verse']
           and [round(nt['q'] - x['q0'], 3) for nt in onset_lines([x])[0]['notes']] == mine_rhythm]
    if sib:
        parts.append('<p>The same rhythm in the other verses (taps in window / onsets): ' + ', '.join(
            f'verse {x["verse"]} para {x["mepsParagraphId"]}: {got[j]}/{want[j]}' for j, x in sib) + '</p>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='+')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--data', default='data')
    ap.add_argument('--gen', default=None, help='the program\'s generated-files root '
                    '(default: --data/V<version>)')
    ap.add_argument('--out', default=None, help='default: --gen/tap_report')
    a = ap.parse_args()
    gen = Path(a.gen) if a.gen else Path(a.data) / f'V{config.version()}'
    out = Path(a.out) if a.out else gen / 'tap_report'
    root = out / a.lang
    review = gen / 'leadsheet_review' / a.lang
    body, rows = [], []
    for n in sjj_rs.parse_songs(a.songs):
        try:
            parts, s = one_song(n, a.lang, a.data, root, review, gen)
        except Exception as e:
            parts = [f'<h2 id="s{n}">{n}</h2><p class="bad">{html.escape(repr(e))}</p>']
            s = {'number': n, 'title': '', 'taps': None, 'onsets': None, 'problems': [repr(e)]}
        body += parts
        rows.append(s)
        print(n, s['taps'], s['onsets'], len(s['problems']), 'problems')
    head = ['<!doctype html><meta charset="utf-8"><title>Tap report</title><style>' + CSS + '</style><h1>Tap report</h1>',
            '<table><tr><th>song</th><th>taps</th><th>onsets</th><th class="l">what is wrong</th></tr>']
    for s in rows:
        head.append(f'<tr><td><a href="#s{s["number"]}">{s["number"]}</a></td><td>{s["taps"]}</td><td>{s["onsets"]}</td>'
                    f'<td class="l">{html.escape("; ".join(s["problems"]) or "nothing found")}</td></tr>')
    head.append(TABLE_END)
    root.mkdir(parents=True, exist_ok=True)
    (root / 'index.html').write_text('\n'.join(head + body), encoding='utf-8')
    print('report:', root / 'index.html')


if __name__ == '__main__':
    main()
