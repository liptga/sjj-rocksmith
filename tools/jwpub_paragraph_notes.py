"""Per jwpub mepsParagraphId (one printed line of lyrics), which notes of the score actually carry that
text: how many notes, which bars they fall in, and where the first one sits inside its bar.

Reuses the exact word-level match tools/sjjrs/textmatch already relies on
(textmatch.verse_words + match_segments_to_words: a fuzzy alignment of the jwpub paragraph text against
the score's own word sequence) - not the printed-line (engraved staff line) grouping, which turned out too
coarse: one engraved line can hold more than one sung text line (see CLAUDE.md, song 10's "vét!"/"Vidd"
inside one bar), so printed-line boundaries are a layout decision, not a lyric-line boundary.

The word match is not perfect for every line (SequenceMatcher occasionally assigns a trailing word or two
to the wrong neighbour) - compare each entry's jwpub_text against its score_text to see where that happened;
everything else in the entry (q0/q1, bar, notes) follows the SAME matched range, so a short score_text means
a few notes at the edges are misattributed, not that they are missing from the song.

    python tools/jwpub_paragraph_notes.py 10                      # -> data/mp3/010_paragraph_notes.json
    python tools/jwpub_paragraph_notes.py 10 136 --out data/jwpub
    python tools/jwpub_paragraph_notes.py --all --rs-root data/rs_v6/H   # one per song's own output folder,
                                                                          # e.g. for write_index() to link to
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sjj_rs  # noqa: E402  (parse_songs)
from sjjrs import config, jwpub_align, webtext  # noqa: E402
from sjjrs.arrange import rs_text  # noqa: E402
from sjjrs.lyrics import DURATION_TOL_S, FALLBACK_LANGS, retime  # noqa: E402,F401  (shared with the tap window)
from sjjrs.score import SongScore, bar_length, locate_song  # noqa: E402
from sjjrs.song_fixes import verse_plan  # noqa: E402
from sjjrs.textmatch import (match_paragraph_with_borrow, match_segments_to_words,  # noqa: E402
                              normalize_words, verse_words)


def window_misfit(lines, taps):
    """Sum over the paragraphs of |onsets - taps in the paragraph's time window|: 0 = the taps fit the markers."""
    from sjjrs.tap_fix import onset_lines, window_counts
    ul = onset_lines(lines)
    return sum(abs(len(u['notes']) - g) for u, g in zip(ul, window_counts(taps, ul)))


def fallback_markers(n, lang, data, cfg, gen=None):
    """(language, markers) for a song whose own recording has no markers in the API (the Hungarian 162 and 164): the markers of
    another language's recording of the same length (API duration within DURATION_TOL_S of the Hungarian one - the audio is the
    same, only the paragraph start times are other ones). With several candidates the one whose markers fit the tap file of the
    song best (window_misfit) wins, else the first in the order of the languages. (None, []) when no language has markers."""
    rec = cfg['recordings']
    api = rec['api']
    ref = jwpub_align.fetch_media_info(api, rec['language']).get(n, (0.0, []))[0]
    cands = []
    for fl in rec.get('marker_fallback', FALLBACK_LANGS):
        dur, mk = jwpub_align.fetch_media_info(api, fl).get(n, (0.0, []))
        if mk and abs(dur - ref) <= DURATION_TOL_S:
            cands.append((fl, mk))
    if len(cands) > 1:
        from sjjrs.taps import marks_path, parse_marks
        path = marks_path(Path(data) / rec['dir'], rec['language'], n)
        if path.exists():
            taps = parse_marks(path)
            cands.sort(key=lambda c: window_misfit(paragraph_notes(n, lang, data, markers=c[1], gen=gen)['lines'], taps))
    return cands[0] if cands else (None, [])


def retimed_own_markers(n, lang, hu_markers, cfg):
    """The language's OWN markers - correct mepsParagraphId numbering for ITS OWN jwpub document - shifted by a
    constant offset so marker_start_s lands back on the reference recording's timeline (the Hungarian one the hand
    taps were made on). The pid sequence is a per-document running count, not a stable cross-language id: a verse
    that this language splits into a different number of printed lines than the reference recording renumbers
    every later paragraph (song 9: a line that the Hungarian edition prints as one jwpub paragraph is
    two in the English one, so every pid from there on
    is off by one between the editions) - reusing the reference recording's own pid list against this language's
    texts then silently drops or misattributes whichever notes fall after the split, which is what made songs 9
    and 19 fail to align in English. The two recordings share the same official tempo/mix, so the gap between
    their very first marker already is the whole offset (confirmed empirically: well under a second, every song
    checked). [] if the language's own recording has no markers at all - the caller falls back to hu_markers."""
    return retime(jwpub_align.fetch_api_markers(cfg['recordings']['api'], lang, n), hu_markers)


def _plan_entries(song, lv, plan, song_end, texts):
    """The output entries (one per marker) of one verse plan of paragraph_notes."""
    chunk, shown_v, v = plan.markers, plan.verse, plan.text_verse       # v: the verse whose text the score is read in
    q_end = song_end if plan.q_hi is None else plan.q_hi
    texts_v = [texts.get(pid, '') for pid, _, _ in chunk]
    segs = [{'text': t} for t in texts_v]
    words = [w for w in verse_words(song, v) if plan.q_lo <= w[0] < q_end]
    matches = match_segments_to_words(words, segs)
    # a plain, unvalidated q0/q1 per entry (or None), used only to size the borrow window of a
    # neighbouring entry below - never used directly to build output.
    plain_q = [(float(words[m[0]][0]), float(words[m[1]][1])) if m else None for m in matches]
    notes_all = [x for x in _verse_notes(song, v, lv) if plan.q_lo <= x['q'] < q_end]

    out = []
    for idx, (pid, t, dur) in enumerate(chunk):
        entry = {'mepsParagraphId': pid, 'verse': shown_v, 'jwpub_text': texts_v[idx],
                 'marker_start_s': round(t, 3), 'marker_duration_s': round(dur, 3)}
        m = matches[idx]
        orig = _plain_match(words, m)
        found = _line_match(song, v, plan, words, texts_v[idx], orig, plain_q, idx, q_end)
        if found is None:
            entry.update(matched=False, score_text=None, q0=None, q1=None, n_notes=0,
                        bar_index_0based=None, n_bars=0, first_bar_is_pickup=None,
                        beat_offset_in_first_bar=None, notes=[])
            out.append(entry)
            continue
        q0, q1, matched_text, borrowed = found
        # a borrowed line's notes include those of whichever verse actually carries the shared text at
        # each position (allow_borrow=True), same reasoning as match_paragraph_with_borrow itself.
        line_notes = ([x for x in notes_all if q0 <= x['q'] < q1] if not borrowed
                      else _verse_notes(song, v, lv, q0, q1, allow_borrow=True))
        bars_spanned, first_bar, beat_offset = _bar_info(song, q0, q1)
        entry.update(
            matched=True,
            score_text=matched_text,
            q0=float(q0), q1=float(q1), n_notes=len(line_notes),
            bar_index_0based=bars_spanned[0] if bars_spanned else None,
            n_bars=len(bars_spanned),
            first_bar_is_pickup=bool(first_bar and first_bar.length < bar_length(first_bar.ts)),
            beat_offset_in_first_bar=beat_offset,
            notes=[{'q': x['q'], 'pitches': x['pitches'], 'text': x['text']} for x in line_notes],
            borrowed=borrowed,
        )
        out.append(entry)
    return out


def _plain_match(words, m):
    """(q0, q1, text) of the plain match `m` (a word index range) or None."""
    if not m:
        return None
    return float(words[m[0]][0]), float(words[m[1]][1]), ' '.join(w for _, _, w in words[m[0]:m[1] + 1])


def _bar_info(song, q0, q1):
    """(spanned bar indices, first spanned measure or None, beat offset in the first bar or None) of the line q0..q1."""
    bars_spanned = sorted({vm.orig for vm in song.measures if vm.start < q1 and vm.end > q0})
    first_bar = next(vm for vm in song.measures if vm.orig == bars_spanned[0]) if bars_spanned else None
    # offset from the start of a FULL bar of the time signature, ending where this (possibly
    # shorter) bar ends - not from this bar's own, possibly truncated, start. A pickup/anacrusis
    # measure is shorter than a full bar (here 1 quarter of a 4/4 bar), so its own q0=0 is really
    # beat 4 of an implied full measure, not beat 1 - exactly the convention every other line's
    # offset is already stated in (all of them start on a full bar's own beat 4, an upbeat into the
    # next downbeat); using the bar's own truncated start would make the pickup line look like it
    # starts ON the downbeat instead, which the score does not say.
    beat_offset = None
    if first_bar:
        full_len = bar_length(first_bar.ts)
        beat_offset = round(float(q0 - (first_bar.end - full_len)), 3)
    return bars_spanned, first_bar, beat_offset


def _line_match(song, v, plan, words, text, orig, plain_q, idx, q_end):
    """(q0, q1, matched_text, borrowed) of one paragraph, or None when it matches nothing in the score.
    `orig` is its plain match (q0, q1, text) or None."""
    matched_text = orig[2] if orig else None
    if orig is not None and normalize_words(matched_text) == normalize_words(text):
        return orig[0], orig[1], matched_text, False
    # the plain match for this one paragraph is missing words: a refrain shared verbatim by
    # every verse but engraved only once, under a SIBLING verse's own printed row (song
    # 34) - retry with that sibling's own words spliced in,
    # restricted to the window strictly between this verse's own neighbouring matched lines,
    # and keep the retry only if it recovers the paragraph's own text in full.
    q_lo = next((x[1] for x in plain_q[idx - 1::-1] if x is not None), plan.q_lo) if idx else plan.q_lo
    q_hi = next((x[0] for x in plain_q[idx + 1:] if x is not None), q_end)
    got = match_paragraph_with_borrow(song, v, words, text, q_lo, q_hi, orig)
    if got and got[3]:
        return got[0], got[1], got[2], True
    # not borrowed: match_paragraph_with_borrow hands back `orig` itself (or None without one)
    if orig is None:
        return None
    return orig[0], orig[1], matched_text, False


def paragraph_notes(n, lang='H', data='data', markers=None, gen=None):
    """markers: optional pre-fetched [(mepsParagraphId, start_s, duration_s), ...] for this song (see
    jwpub_align.load_manifest_markers / fetch_all_markers) - a batch caller should fetch once for every
    song instead of this function doing its own lookup per song. `data` is the downloads root (the
    recordings, the jwpub files); `gen` is the program's own generated-files root the MusicXML lives
    under (default data/V<version>, see sjjrs.config.gen_dir)."""
    data = Path(data)
    gen = Path(gen) if gen else data / f'V{config.version()}'
    markers_lang = None
    xml, report = locate_song(gen, lang, n)
    song = SongScore(xml, report)

    cfg = config.load()
    rec_lang = cfg['recordings']['language']
    if markers is None:
        manifest_markers = jwpub_align.load_manifest_markers(data / 'mp3' / 'manifest.json')
        hu_markers = manifest_markers.get(n) or jwpub_align.fetch_api_markers(cfg['recordings']['api'], rec_lang, n)
        markers = hu_markers if lang == rec_lang else (retimed_own_markers(n, lang, hu_markers, cfg) or hu_markers)
        if not markers:
            markers_lang, markers = fallback_markers(n, lang, data, cfg, gen)
    texts = webtext.load(data, lang, n)
    if not texts:
        print(f'no web text of song {n} ({lang}); run: python tools/make_all.py {n} --lang {lang} '
              f'--from-step text --to-step text', file=sys.stderr)

    plans = verse_plan(song, markers, texts)
    if plans is None:
        return {'number': n, 'title': song.title, 'lines': [],
               'why': 'marker count does not divide evenly into verses'}

    lv = song.line_verses()
    song_end = float(song.measures[-1].end) if song.measures else 0.0
    out = []
    for plan in plans:
        out.extend(_plan_entries(song, lv, plan, song_end, texts))
    res = {'number': n, 'title': song.title, 'pickup_quarters': float(song.pickup), 'lines': out}
    if markers_lang:
        res['markers_from'] = markers_lang        # the recording of the language has no markers, see fallback_markers
    return res


def cached_paragraph_notes(n, lang, data, rs_root, gen=None):
    """The paragraph notes of song n from <rs_root>/<NNN>/<NNN>_paragraph_notes.json, written first when missing or older
    than the song's MusicXML (a re-extracted score, e.g. a lyric-row fix, must not keep feeding the old notes to the taps)
    or than its text file (a line break changed by a re-fetched text, e.g. a song moved to `text.page_songs`)."""
    p = Path(rs_root) / f'{n:03d}' / f'{n:03d}_paragraph_notes.json'
    gen = Path(gen) if gen else Path(data) / f'V{config.version()}'
    try:
        xml_mtime = locate_song(gen, lang, n)[0].stat().st_mtime
    except FileNotFoundError:
        xml_mtime = None                                # no score to compare with: the file on disk is all there is
    try:
        text_mtime = webtext.cache_path(data, lang, n).stat().st_mtime
    except FileNotFoundError:
        text_mtime = None
    newest = max((t for t in (xml_mtime, text_mtime) if t is not None), default=None)
    if not p.exists() or (newest is not None and p.stat().st_mtime < newest):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(paragraph_notes(n, lang, data, gen=gen), ensure_ascii=False, indent=1), encoding='utf-8')
    return json.loads(p.read_text(encoding='utf-8'))


def _verse_notes(song, v, lv, q0=None, q1=None, allow_borrow=False):
    """[{'q', 'end', 'pitches', 'text'}, ...] of verse v's own sung notes (optionally restricted to
    [q0, q1) and sorted by q). allow_borrow=True additionally falls back to ANY other verse's own text on
    a note where v has none, for notes_in_range of a line that match_paragraph_with_borrow already
    confirmed needs it (see paragraph_notes) - safe only because it is scoped to an already-validated
    narrow range, unlike a blanket per-note fallback (see textmatch.match_paragraph_with_borrow's
    docstring for why that was tried and reverted)."""
    out = []
    for ev in sorted(song.rh_events, key=lambda e: e.start):
        if q0 is not None and not (q0 <= ev.start < q1):
            continue
        syl = song.verse_text(ev, v, lv)
        if not syl and allow_borrow and ev.lyrics:
            syl = ev.lyrics[min(ev.lyrics)]
        if not syl:
            continue
        text, _ = syl
        text = rs_text(text.strip())
        if not text:
            continue
        out.append({'q': float(ev.start), 'end': float(ev.end), 'pitches': list(ev.pitches),
                    'text': text.rstrip('-')})
    out.sort(key=lambda x: x['q'])
    return out


def _write_one(a):
    n, lang, data, out_dir, rs_root, gen = a
    result = paragraph_notes(n, lang, data, gen=gen)
    if rs_root:
        d = Path(rs_root) / f'{n:03d}'
        d.mkdir(parents=True, exist_ok=True)
        p = d / f'{n:03d}_paragraph_notes.json'
    else:
        p = Path(out_dir) / f'{n:03d}_paragraph_notes.json'
    p.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return n, result['title'], len(result['lines']), str(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*')
    ap.add_argument('--all', action='store_true', help='all songs 1-164')
    ap.add_argument('--lang', default='H')
    ap.add_argument('--data', default='data', help='downloads root (recordings, jwpub files)')
    ap.add_argument('--gen', default=None, help='generated-files root the MusicXML lives under '
                    '(default <data>/V<version>, see sjjrs.config.gen_dir)')
    ap.add_argument('--out', default=None, help='flat output folder, default <data>/mp3 (ignored with --rs-root)')
    ap.add_argument('--rs-root', default=None,
                    help="write into <rs-root>/<NNN>/<NNN>_paragraph_notes.json instead, matching an existing "
                         "per-song output tree (e.g. data/rs_v6/H) so write_index()'s index.html can link to it")
    ap.add_argument('--jobs', type=int, default=config.default_jobs())
    a = ap.parse_args()
    songs = list(config.ALL_SONGS) if a.all else sjj_rs.parse_songs(a.songs)
    if not songs:
        ap.error('give song numbers or --all')
    out_dir = Path(a.out) if a.out else Path(a.data) / 'mp3'
    if not a.rs_root:
        out_dir.mkdir(parents=True, exist_ok=True)
    tasks = [(n, a.lang, a.data, str(out_dir), a.rs_root, a.gen) for n in songs]
    if a.jobs > 1:
        with ProcessPoolExecutor(a.jobs) as ex:
            for n, title, n_lines, p in ex.map(_write_one, tasks):
                print(f'{n:03d} {title}: {n_lines} lines -> {p}')
    else:
        for t in tasks:
            n, title, n_lines, p = _write_one(t)
            print(f'{n:03d} {title}: {n_lines} lines -> {p}')


if __name__ == '__main__':
    main()
