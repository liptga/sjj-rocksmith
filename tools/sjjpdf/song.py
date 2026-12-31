"""Song level of the extraction: find the songs (title pages) of the PDF and build one song's measures
(collect systems, parse and solve all measures, pair partial bars, assign alters, attach curves and texts)."""
import re
from collections import Counter
from fractions import Fraction as Fr

from sjjpdf.model import Song
from sjjpdf.text import fix_accents
from sjjpdf.page import Page, find_systems
from sjjpdf.events import parse_system
from sjjpdf.rhythm import solve_measure
from sjjpdf.curves import attach_curves
from sjjpdf.lyrics import attach_text
from sjjpdf.m21out import KS_ALTER


def _scan_span(s, title, refs):
    """Classify one span: append title pieces / scripture pieces; returns ('num', n), ('foot', text) or None."""
    f, sz, t = s['font'], s['size'], s['text'].strip()
    # Sibelius shrinks a title that is too long to fit one line (German song 123: 18.9pt)
    if 'MulberryTextDemi' in f and 18.5 < sz < 21 and s['chars']:
        # an accent glyph may head the span, so take the baseline of its last character
        title.append((round(s['chars'][-1]['origin'][1]), s['chars'][0]['origin'][0], s['text']))
    if not t:
        return None
    if 'MulberryTextDemiItalic' in f and sz > 19 and t.isdigit():
        return 'num', int(t)
    if 'MulberryTextRegular' in f and 10 < sz < 10.4:
        refs.append((round(s['origin'][1]), s['origin'][0], s['text']))
    elif 'MulberryTextRegular' in f and sz < 8.5 and t.startswith('(See also'):
        return 'foot', t
    return None


def _scripture_line(refs):
    """The scripture reference under the title, in the spans of one line: '(Jelen' + 'ések 4:11)' when an accent
    splits the word into spans."""
    for y in sorted({r[0] for r in refs}):
        line = ''.join(t for yy, _, t in sorted(r for r in refs if r[0] == y)).strip()
        if line.startswith('('):
            return line
    return ''


def _scan_title_page(pg):
    """Collect (number, title pieces, scripture reference, footer) of one page by font and size."""
    num, title, foot = None, [], ''
    refs = []
    for b in fix_accents(pg.get_text('rawdict'))['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                s['text'] = ''.join(c['c'] for c in s['chars'])
                r = _scan_span(s, title, refs)
                if r and r[0] == 'num':
                    num = r[1]
                elif r:
                    foot = r[1]
    return num, title, _scripture_line(refs), foot


def _join_title(title):
    """Join the title pieces (baseline, x, text) into one line of text."""
    title.sort()
    lines = {}
    for y, _, t in title:
        lines.setdefault(y, []).append(t)
    ttl = ' '.join(''.join(ts).strip() for _, ts in sorted(lines.items()))
    return re.sub(r'\s+', ' ', ttl)


def find_songs(doc):
    """One Song per title found by font+size (number: MulberryTextDemiItalic > 19pt digits; title:
    MulberryTextDemi 19-21pt; scripture reference: MulberryTextRegular 10-10.4pt, joined across the spans
    of its line since an accent can split it into pieces); later pages with Opus music belong to the same
    song until the next title."""
    songs = []
    for pno in range(len(doc)):
        pg = doc[pno]
        num, title, scr, foot = _scan_title_page(pg)
        if num is not None:
            songs.append(Song(num, _join_title(title), [pno]))
            songs[-1].scripture = scr
            songs[-1].footer = foot
        elif songs:
            # continuation page if it has music
            if any(s['font'].startswith('OpusStd') for b in pg.get_text('dict')['blocks']
                   for l in b.get('lines', []) for s in l['spans']):
                songs[-1].pages.append(pno)
                if foot:
                    songs[-1].footer = foot
    return songs


def _collect_systems(doc, song, pages_cache):
    systems = []
    sid = 0
    for pno in song.pages:
        P = pages_cache.setdefault(pno, Page(doc[pno], pno + 1))
        for s in find_systems(P, sid):
            systems.append(s)
        sid = len(systems)
    return systems


def _apply_signature_changes(ms, info, first, key_now, ts_now):
    """Store the key / time signature changes of one system on its measures; returns the running (key, ts)."""
    k0 = info['key'].get((0, 0), info['key'].get((1, 0), 0))
    if not ms:
        return key_now, ts_now
    if first or k0 != key_now:
        ms[0].key = k0
        key_now = k0
    # sorted (staff, measure): the upper staff's changes in measure order (a change in measure 0 is k0, done above)
    for (stf, mi), f in sorted(info['key'].items()):
        if mi < len(ms) and stf == 0 and f != key_now:
            ms[mi].key = f
            key_now = f
    for (stf, mi), ts in sorted(info['ts'].items(), key=lambda kv: kv[0][1]):
        if ts != ts_now and mi < len(ms):
            ms[mi].ts = ts
            ts_now = ts
    return key_now, ts_now


def _parse_systems(systems, log):
    all_measures = []
    key_now, ts_now = 0, None
    sys_meta = []
    for s in systems:
        ms, info = parse_system(s, log)
        # segments after the last barline that only hold a courtesy key/time signature are not bars
        while ms and not ms[-1].events and len(ms) > 1:
            ms.pop()
        for k, m in enumerate(ms):
            m.idx_in_sys = k
            m.page = s.page.pno
            m.ybox = (s.st[0].top - 6 * s.st[0].sp, s.st[1].bottom + 5 * s.st[1].sp)
            m.edge = (k == 0 or k == len(ms) - 1)
        key_now, ts_now = _apply_signature_changes(ms, info, not all_measures, key_now, ts_now)
        sys_meta.append((s, ms))
        all_measures += ms
    return all_measures, sys_meta


def _solve_all_measures(all_measures, systems, song, log):
    ts = all_measures[0].ts
    labels = Counter()
    for i, m in enumerate(all_measures):
        if m.ts:
            ts = m.ts
        m.ts_eff = ts
        ts_len = Fr(4 * ts[0], ts[1])
        hw = systems[0].st[0].hw
        lab = solve_measure(m, ts_len, hw, log, f'song {song.number} m{i + 1} (p{systems[m.sys_id].page.pno})')
        labels[lab] += 1
    return labels


def _resolve_unpaired_bar(m, i, tl, hw, log):
    """Re-solve the unpaired short bar `m` (index i) as a full bar; undo it when that does not work out."""
    ev_list = list(m.events)
    backup = {e: (list(e.heads), e.onset, e.voice, e.base) for e in ev_list}
    old_len, old_ok = m.length, m.ok
    m.edge = False
    tmp_log = []
    solve_measure(m, tl, hw, tmp_log, '')
    if m.length != tl or not m.ok:
        m.events = ev_list
        for e, (hs, on, v, b) in backup.items():
            e.heads, e.onset, e.voice, e.base = hs, on, v, b
            for h in hs:
                h.ev = e
        m.length, m.ok = old_len, old_ok
    else:
        log[:] = [l for l in log if f' m{i + 1} ' not in l]


def _pair_partial_bars(all_measures, systems, log):
    """Partial bars must pair up (end of one line + start of the next); an unpaired short bar is re-solved
    as a full bar."""
    n = len(all_measures)
    for i, m in enumerate(all_measures):
        tl = Fr(4 * m.ts_eff[0], m.ts_eff[1])
        if m.length is None or m.length >= tl or i == 0 or i == n - 1:
            continue
        prev_ok = all_measures[i - 1].length is not None and all_measures[i - 1].length + m.length == tl
        next_ok = all_measures[i + 1].length is not None and m.length + all_measures[i + 1].length == tl
        if prev_ok or next_ok:
            continue
        _resolve_unpaired_bar(m, i, tl, systems[0].st[0].hw, log)


def _assign_measure_alters(m, key_now):
    memo = {}                                  # (staff, diatonic step) -> the last accidental of the measure
    for e in sorted([e for e in m.events if not e.is_rest], key=lambda e: (e.onset or 0, e.x)):
        for h in sorted(e.heads, key=lambda h: h.x):
            if h.acc is not None:
                memo[e.staff, h.dia] = h.acc
            h.alter = memo.get((e.staff, h.dia), KS_ALTER[key_now][h.dia % 7])


def _assign_alters(all_measures):
    """Accidentals -> alter (per staff & measure)."""
    key_now = 0
    for m in all_measures:
        if m.key is not None:
            key_now = m.key
        m.key_eff = key_now
        _assign_measure_alters(m, key_now)


def build_song(doc, song, pages_cache, log):
    systems = _collect_systems(doc, song, pages_cache)
    all_measures, sys_meta = _parse_systems(systems, log)
    if not all_measures:
        return None, None
    if all_measures[0].ts is None:
        all_measures[0].ts = (4, 4)
        log.append(f'song {song.number}: no time signature found, assuming 4/4')
    labels = _solve_all_measures(all_measures, systems, song, log)
    _pair_partial_bars(all_measures, systems, log)
    _assign_alters(all_measures)
    # ---------------- ties / slurs
    attach_curves(sys_meta)
    # ---------------- chord symbols, lyrics, texts, voltas
    nverses = attach_text(systems, sys_meta, log, song)
    return all_measures, {'labels': labels, 'verses': nverses, 'systems': len(systems)}
