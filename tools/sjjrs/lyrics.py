"""The lyric lines shown in the tap window: which paragraph (printed line of lyrics) is sung when, and its text.

The markers (`[(mepsParagraphId, start_s, duration_s), ...]`) always end up on the timeline of the recording the
taps are made on (`cfg['recordings']['language']`, Hungarian), while the texts come from the jwpub of the GUI
language. The choice of markers follows the pipeline (tools/jwpub_paragraph_notes.py):

1. the Hungarian markers of manifest.json (else of the media API);
2. for another language its own markers, retimed onto the Hungarian recording (`retime`); its own markers unshifted
   when the Hungarian recording has none but the two recordings are of the same length (`DURATION_TOL_S`);
3. when there are still none (Hungarian 162 and 164), the markers of the first `marker_fallback` language whose
   recording is of the same length. Unlike `jwpub_paragraph_notes.fallback_markers` there is no tap-misfit
   tie-break: for a lyrics hint the first candidate is enough.

The media API answers are cached in `<recordings dir>/media_<lang>.json`, so the window works offline after the first
successful fetch; without network and cache the song simply has no markers.
"""
import bisect
import json
from pathlib import Path

from . import jwpub_align, webtext

FALLBACK_LANGS = ('E', 'X')       # config "recordings.marker_fallback" overrides
DURATION_TOL_S = 0.5              # a recording of another language counts as the same one within this duration difference


def retime(own, ref):
    """`own` markers shifted by the gap between the first marker of `own` and of `ref`, so they land on `ref`'s
    timeline (the two recordings share the official tempo/mix; see jwpub_paragraph_notes.retimed_own_markers).
    [] when either list is empty."""
    if not own or not ref:
        return []
    offset = own[0][1] - ref[0][1]
    return [(pid, round(t - offset, 3), round(dur, 3)) for pid, t, dur in own]


def _cache_path(cfg, data, lang):
    return Path(data) / cfg['recordings']['dir'] / f'media_{lang}.json'


def media_info(cfg, data, lang):
    """{n: (duration_s, markers)} of the language's recordings, from the cache file or else from the media API (then
    the cache is written). {} when the API cannot be reached."""
    path = _cache_path(cfg, data, lang)
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        return {int(n): (dur, [tuple(m) for m in mk]) for n, (dur, mk) in raw.items()}
    except (OSError, ValueError):
        pass                                            # no cache yet, or a broken one: fetch again
    try:
        info = jwpub_align.fetch_media_info(cfg['recordings']['api'], lang)
    except (OSError, ValueError, KeyError):
        return {}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.part')
    tmp.write_text(json.dumps({str(n): [dur, [list(m) for m in mk]] for n, (dur, mk) in info.items()}),
                   encoding='utf-8')
    tmp.replace(path)
    return info


def song_markers(cfg, data, lang, n):
    """(markers, source language) of song n on the timeline of the tapped recording, see the module docstring;
    ([], None) when no recording has markers for the song."""
    rec = cfg['recordings']
    ref_lang = rec['language']
    manifest = jwpub_align.load_manifest_markers(Path(data) / rec['dir'] / 'manifest.json')
    hu = manifest.get(n) or media_info(cfg, data, ref_lang).get(n, (0.0, []))[1]

    def ref_duration():
        return media_info(cfg, data, ref_lang).get(n, (0.0, []))[0]

    if lang != ref_lang:
        dur, own = media_info(cfg, data, lang).get(n, (0.0, []))
        if own and hu:
            return retime(own, hu), lang
        if own and abs(dur - ref_duration()) <= DURATION_TOL_S:
            return own, lang
    if hu:
        return hu, ref_lang
    ref = ref_duration()
    for fl in rec.get('marker_fallback', FALLBACK_LANGS):
        dur, mk = media_info(cfg, data, fl).get(n, (0.0, []))
        if mk and abs(dur - ref) <= DURATION_TOL_S:
            return mk, fl
    return [], None


def song_texts(data, lang, n):
    """{mepsParagraphId: text} of song n from the cached web page text (webtext.load, no network); {} when the cache
    file is missing: run `python tools/make_all.py <n> --from-step text --to-step text`."""
    return webtext.load(data, lang, n)


def line_at(markers, pos):
    """Index of the last marker starting at or before `pos` (s); -1 before the first one."""
    return bisect.bisect_right([m[1] for m in markers], pos) - 1
