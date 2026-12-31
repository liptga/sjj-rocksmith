"""The colour-package configuration: which arrangement variants go into which package of a song, with which tone.

The built-in default is packages_default.json next to this file. A user file (sjj_config.json ->
rocksmith.packages_file, default data/packages.json, gitignored), `{"version": 2, "packages": [...]}`, replaces its
`packages`; the tone catalogue (`tones`) is built in and always the default's. Only files of the current schema are
read (no conversion of older layouts: only the built-in default was ever in use). With the environment variable FORCE_DEFAULT_ENV set
(tests/regress_rs.py does) the user file is ignored.

Schema:
* tones: {name: {instrument (lead, rhythm, bass, or guitar = lead or rhythm), base_tone (the arrangement's BaseTone key
  in the DLC Builder project), in_project (false: not written into the project, DLC Builder adds its own default at
  build time), gear (the DLC Builder tone JSON), and in the built-in catalogue (tools/tone_catalogue.py, derived from
  tones of the official game, every one in_project) also title, description (the editor's info popup), style and
  label {H,E,X} (the intro-text name), which validation does not require}}
* packages: [{id (stable: the arrangement IDs are derived from it), name (free text, unique ignoring case and
  surrounding blanks), rgb [r, g, b] (the cover colour; no two packages within COLOUR_DISTANCE on each channel),
  optional text / title_text [r, g, b] (the cover's number and title colours; computed from rgb when absent, see
  cover_colours()), folder, dlc_suffix, title_suffix {H,E,X}, heading {H,E,X}, lead / rhythm / bass (ordered slot
  entries {"variant": key, "tone": name}: every arrangement names its tone; one variant may stand in a slot more than
  once, each time with another tone), optional drop_bonus (one of lead / rhythm / bass, default DROP_BONUS_DEFAULT:
  the instrument whose bonus arrangement goes when the package would have more than MAX_ARRANGEMENTS)}]

resolve() applies the slot rules: per package and instrument the first two entries whose variant the song has (main,
bonus). A variant the song dropped as equivalent to another (sjjrs.equivalence; the song report's `dropped`, {dropped:
kept}) is never played: the kept one stands in for it after the instrument's listed entries (its reserves included),
with the dropped entry's tone. A variant is played at most once per package: a later entry of the same variant (with
another tone: a tone-only filler) is skipped like an equivalent one. An instrument that yields nothing takes what the first package with any resolved for it; a package still
missing an instrument is not made for that song. A package never gets more than MAX_ARRANGEMENTS playable
arrangements (the vocals do not count): Rocksmith 2014 crashes (access violation on leaving the song) or hides an
arrangement when one package has more (the CDLC community's "Max5 bug"). With two of each instrument the bonus of the
package's drop_bonus instrument goes; should more have to go, the bonuses of the following instruments in
VR.INSTRUMENTS order (wrapping around) go next.
"""
import hashlib
import json
import os
from pathlib import Path

from sjjrs import config
from sjjrs import variants as VR

DEFAULT_PATH = Path(__file__).with_name('packages_default.json')
DEFAULT_USER_FILE = 'data/packages.json'
FORCE_DEFAULT_ENV = 'SJJ_PACKAGES_DEFAULT'      # set to 1: ignore the user file (tests/regress_rs.py)
EDITIONS = ('H', 'E', 'X')
SLOTS = 2                                        # main, bonus
MAX_ARRANGEMENTS = 5                             # playable arrangements per package (the game's limit; vocals excluded)
DROP_BONUS_DEFAULT = 'lead'                      # the instrument whose bonus goes over the cap, unless a package says
TONE_INSTRUMENTS = {'lead': ('lead',), 'rhythm': ('rhythm',), 'bass': ('bass',), 'guitar': ('lead', 'rhythm')}
PACKAGE_FIELDS = ('id', 'name', 'rgb', 'folder', 'dlc_suffix', 'title_suffix', 'heading', *VR.INSTRUMENTS)
VERSION = 2                                      # the user file's schema version (load() reads no other)
COLOUR_DISTANCE = 24                             # two package colours must differ by more on at least one channel
LIGHT_LUMINANCE = 0.4                            # relative luminance above which a cover gets dark text
DARK_TEXT = (30, 30, 30)
# The nine named colours of the first packages: their cover / text / title text RGB triples (the default packages keep
# them), and their Unicode squares, the song table's package symbols (sjjgui.songs).
PALETTE = {
    'blue': {'square': '\U0001f7e6', 'cover': (26, 54, 93), 'text': (255, 255, 255), 'title_text': (220, 230, 245)},
    'green': {'square': '\U0001f7e9', 'cover': (30, 98, 56), 'text': (255, 255, 255), 'title_text': (220, 240, 225)},
    'yellow': {'square': '\U0001f7e8', 'cover': (232, 190, 40), 'text': (40, 30, 0), 'title_text': (60, 45, 0)},
    'red': {'square': '\U0001f7e5', 'cover': (150, 36, 36), 'text': (255, 255, 255), 'title_text': (250, 225, 225)},
    'orange': {'square': '\U0001f7e7', 'cover': (214, 110, 24), 'text': (255, 255, 255), 'title_text': (255, 235, 215)},
    'purple': {'square': '\U0001f7ea', 'cover': (92, 46, 128), 'text': (255, 255, 255), 'title_text': (235, 222, 245)},
    'brown': {'square': '\U0001f7eb', 'cover': (110, 70, 38), 'text': (255, 255, 255), 'title_text': (240, 225, 210)},
    'black': {'square': '⬛', 'cover': (24, 24, 24), 'text': (255, 255, 255), 'title_text': (210, 210, 210)},
    'white': {'square': '⬜', 'cover': (240, 240, 240), 'text': (30, 30, 30), 'title_text': (70, 70, 70)},
}

class ConfigError(ValueError):
    """An invalid package configuration; the message names the offending entry."""


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise ConfigError(f'cannot read the package configuration {path}: {e}') from e


def default():
    """The built-in default configuration."""
    return _read(DEFAULT_PATH)


def minimum():
    """The smallest built-in configuration: the default's first package with only the basic arrangement of each
    instrument, so one package per song and no bass stem. The bass keeps its second entry (the high one) too: some songs
    do not have the first (arrange.bass_parts), and there it takes its place."""
    cfg = default()
    first = cfg['packages'][0]
    for inst, n in (('lead', 1), ('rhythm', 1), ('bass', 2)):
        first[inst] = first[inst][:n]
    cfg['packages'] = [first]
    return cfg


def user_path(cfg=None):
    """The user's package file: sjj_config.json -> rocksmith.packages_file (relative to the repository root)."""
    cfg = config.load() if cfg is None else cfg
    p = Path(cfg.get('rocksmith', {}).get('packages_file', DEFAULT_USER_FILE))
    return p if p.is_absolute() else config.ROOT / p


def load(path=None, force_default=None):
    """The effective, validated configuration: the packages of the user file at `path` (default user_path()) with the
    built-in tone catalogue, or the default alone when that file is missing or `force_default` (default:
    $FORCE_DEFAULT_ENV is set) is true. A user file of another schema than VERSION is an error (no conversion)."""
    if force_default is None:
        force_default = bool(os.environ.get(FORCE_DEFAULT_ENV))
    base = default()
    path = Path(path) if path else None
    if not force_default:
        path = path or user_path()
        if path.exists():
            user = _read(path)
            if not isinstance(user, dict) or user.get('version') != VERSION:
                raise ConfigError(f'{path}: not a package file of schema version {VERSION} '
                                  f'(delete it to use the default packages)')
            if 'packages' in user:
                base['packages'] = user['packages']
    validate(base)
    return base


def save(cfg, path=None):
    """Validate and write `cfg`'s packages as the user file (schema VERSION; the tone catalogue stays built in)."""
    validate(cfg)
    path = Path(path) if path else user_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {'version': VERSION, 'packages': cfg['packages']}
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def config_hash(cfg):
    """A stable hash of the effective configuration (key order and comments do not matter)."""
    body = {k: cfg[k] for k in ('tones', 'packages')}
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _check_tones(tones):
    for name, t in tones.items():
        if not isinstance(t, dict) or t.get('instrument') not in TONE_INSTRUMENTS:
            raise ConfigError(f'tone {name!r}: instrument must be one of {", ".join(TONE_INSTRUMENTS)}')
        for field in ('base_tone', 'in_project', 'gear'):
            if field not in t:
                raise ConfigError(f'tone {name!r}: missing {field!r}')
    for key, v in VR.VARIANTS.items():
        if v.tone not in tones:
            raise ConfigError(f'tone catalogue: the default tone {v.tone!r} of variant {key!r} is missing')
        if not fits(tones[v.tone], v.instrument):
            raise ConfigError(f'tone catalogue: the default tone {v.tone!r} of variant {key!r} is a '
                              f'{tones[v.tone]["instrument"]} tone')


def _check_unique(packages, field, norm=lambda v: v):
    seen = set()
    for p in packages:
        if norm(p[field]) in seen:
            raise ConfigError(f'package {p["id"]!r}: duplicate {field} {p[field]!r}')
        seen.add(norm(p[field]))


def name_key(name):
    """The form two package names are compared in: trimmed, case-insensitive."""
    return name.strip().casefold()


def is_rgb(value):
    """Whether `value` is an [r, g, b] triple of whole numbers 0..255."""
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in value))


def too_close(a, b):
    """Whether two package colours are within COLOUR_DISTANCE of each other on each of R, G and B."""
    return all(abs(x - y) <= COLOUR_DISTANCE for x, y in zip(a, b))


def _check_colours(packages):
    for i, p in enumerate(packages):
        for q in packages[:i]:
            if too_close(p['rgb'], q['rgb']):
                raise ConfigError(f'package {p["id"]!r}: colour {list(p["rgb"])} is too close to the colour '
                                  f'{list(q["rgb"])} of package {q["id"]!r}')


def _check_package(p, tones):
    name = p.get('id') if isinstance(p, dict) else p
    missing = [f for f in PACKAGE_FIELDS if not isinstance(p, dict) or f not in p]
    if missing:
        raise ConfigError(f'package {name!r}: missing {", ".join(missing)}')
    _check_fields(name, p)
    for inst in VR.INSTRUMENTS:
        _check_slot(name, inst, p[inst], tones)


def _check_fields(name, p):
    if not isinstance(p['name'], str) or not p['name'].strip():
        raise ConfigError(f'package {name!r}: the name must not be empty')
    for field in ('rgb', 'text', 'title_text'):
        if field in p and not is_rgb(p[field]):
            raise ConfigError(f'package {name!r}: {field} must be three whole numbers 0..255, not {p[field]!r}')
    for field in ('title_suffix', 'heading'):
        if not isinstance(p[field], dict) or set(p[field]) != set(EDITIONS):
            raise ConfigError(f'package {name!r}: {field} needs exactly the editions {", ".join(EDITIONS)}')
    if 'drop_bonus' in p and p['drop_bonus'] not in VR.INSTRUMENTS:
        raise ConfigError(f'package {name!r}: drop_bonus must be one of {", ".join(VR.INSTRUMENTS)}, '
                          f'not {p["drop_bonus"]!r}')
    if 'tones' in p:
        raise ConfigError(f'package {name!r}: per-package tone overrides are gone, every slot entry names its tone')


def _check_slot(name, inst, slot, tones):
    if not isinstance(slot, list):
        raise ConfigError(f'package {name!r}: {inst} must be a list of slot entries')
    seen = set()
    for e in slot:
        if not isinstance(e, dict) or set(e) != {'variant', 'tone'}:
            raise ConfigError(f'package {name!r}: {inst} entry {e!r} must be {{"variant": key, "tone": name}}')
        key, tone = e['variant'], e['tone']
        v = VR.VARIANTS.get(key)
        if v is None:
            raise ConfigError(f'package {name!r}: unknown variant {key!r} in {inst}')
        if v.instrument != inst:
            raise ConfigError(f'package {name!r}: variant {key!r} is a {v.instrument} variant, listed under {inst}')
        if tone not in tones:
            raise ConfigError(f'package {name!r}: unknown tone {tone!r} for {key!r}')
        if not fits(tones[tone], inst):
            raise ConfigError(f'package {name!r}: tone {tone!r} is a {tones[tone]["instrument"]} tone, '
                              f'{key!r} a {inst} variant')
        if (key, tone) in seen:
            raise ConfigError(f'package {name!r}: {key!r} with the tone {tone!r} stands twice in {inst}')
        seen.add((key, tone))


def validate(cfg):
    """Raise ConfigError naming the first invalid entry: unknown variant or tone, a tone that does not fit its
    variant, a variant twice in a slot with the same tone, a drop_bonus that is no instrument, a leftover per-package `tones`, an empty name, an invalid
    colour, a variant under the wrong instrument, a duplicate id, name, folder or DLC-key suffix, two colours too close, or no
    package at all."""
    for section in ('tones', 'packages'):
        if section not in cfg:
            raise ConfigError(f'package configuration: missing {section!r}')
    _check_tones(cfg['tones'])
    packages = cfg['packages']
    if not isinstance(packages, list) or not packages:
        raise ConfigError('package configuration: at least one package is needed')
    for p in packages:
        _check_package(p, cfg['tones'])
    for field in ('id', 'folder', 'dlc_suffix'):
        _check_unique(packages, field)
    _check_unique(packages, 'name', name_key)
    _check_colours(packages)


def luminance(rgb):
    """The relative luminance (0 black .. 1 white, as WCAG defines it) of an RGB triple."""
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(rgb, other, weight):
    """`rgb` moved `weight` (0..1) of the way towards `other`."""
    return tuple(round(c + (o - c) * weight) for c, o in zip(rgb, other))


def cover_colours(package):
    """(background, text, title text) RGB triples of a package's cover: its rgb, and its text / title_text, or when
    absent white text and a light tint on a dark colour, DARK_TEXT and a dark tint on a light one (LIGHT_LUMINANCE)."""
    bg = tuple(package['rgb'])
    light = luminance(bg) > LIGHT_LUMINANCE
    text = package.get('text') or (DARK_TEXT if light else (255, 255, 255))
    title = package.get('title_text') or (_mix(bg, (0, 0, 0), 0.75) if light else _mix(bg, (255, 255, 255), 0.85))
    return bg, tuple(text), tuple(title)


def fits(tone_entry, instrument):
    """Whether a catalogue tone can be played by an arrangement of `instrument` (a guitar tone by lead and rhythm)."""
    return instrument in TONE_INSTRUMENTS[tone_entry['instrument']]


def entry(key, tone=None):
    """A slot entry: variant `key` playing `tone` (default: the variant's default tone)."""
    return {'variant': key, 'tone': tone or VR.VARIANTS[key].tone}


def keys(entries):
    """The variant keys of a list of slot entries, in order (a key may repeat)."""
    return [e['variant'] for e in entries]


class Available(list):
    """The variant keys a song has (a list, see available()), carrying `dropped` ({dropped variant: the kept one} of
    the song's equivalent arrangements) for resolve()."""

    def __init__(self, keys, dropped=None):
        super().__init__(keys)
        self.dropped = dict(dropped or {})


def available(made, dropped=None):
    """The variant keys a song has by its report's parts `made` (an Available carrying the report's `dropped`). An older
    report lists only some instruments (the first version none, it had one bass): an instrument it does not name has
    every one of its variants."""
    keys = list(made) or ['bass']
    named = {VR.VARIANTS[k].instrument for k in keys if k in VR.VARIANTS}
    return Available(keys + [k for k, v in VR.VARIANTS.items() if v.instrument != 'bass' and v.instrument not in named],
                     dropped)


def used(cfg):
    """The variant keys some package of `cfg` lists (reserves beyond the two slots included): the only ones built."""
    return {e['variant'] for p in cfg['packages'] for inst in VR.INSTRUMENTS for e in p[inst]}


def drop_bonus(package):
    """The instrument whose bonus arrangement package `package` drops over MAX_ARRANGEMENTS (DROP_BONUS_DEFAULT when it
    does not say)."""
    return package.get('drop_bonus', DROP_BONUS_DEFAULT)


def _cap(filled, first):
    """Drop bonuses (last entries) from `filled` {instrument: entries}, in place, starting with instrument `first` and
    going on in VR.INSTRUMENTS order (wrapping around), until at most MAX_ARRANGEMENTS remain; a main is never dropped."""
    order = list(VR.INSTRUMENTS)
    order = order[order.index(first):] + order[:order.index(first)]
    while sum(map(len, filled.values())) > MAX_ARRANGEMENTS:
        inst = next((i for i in order if len(filled[i]) > 1), None)
        if inst is None:
            return
        filled[inst].pop()


def slot_entries(entries, available, dropped=None):
    """The entries of one instrument of a package a song plays, in order, before the SLOTS cut: the listed ones the
    song has and did not drop, then for each dropped one its kept stand-in (with the dropped entry's tone), every
    variant once (a repeat - a tone-only filler, or a stand-in already listed - is skipped)."""
    dropped = dropped or {}
    listed = [e for e in entries if e['variant'] in available and e['variant'] not in dropped]
    standins = [{'variant': dropped[e['variant']], 'tone': e['tone']} for e in entries
                if e['variant'] in dropped and dropped[e['variant']] in available]
    out, seen = [], set()
    for e in listed + standins:
        if e['variant'] not in seen:
            seen.add(e['variant'])
            out.append(e)
    return out


def resolve(cfg, available, dropped=None):
    """{package id: {instrument: [main, bonus]}} of the packages a song with the variants `available` gets; main and
    bonus are slot entries {"variant", "tone"}. `dropped` ({dropped variant: kept}; default `available.dropped` when it
    is an Available) are the song's equivalent arrangements (slot_entries()). A package over MAX_ARRANGEMENTS loses
    the bonus of its drop_bonus() instrument (then of the next instruments, see _cap()), so that instrument has only
    [main]."""
    if dropped is None:
        dropped = getattr(available, 'dropped', {})
    available = set(available)
    raw = {p['id']: {inst: slot_entries(p[inst], available, dropped)[:SLOTS] for inst in VR.INSTRUMENTS}
           for p in cfg['packages']}
    drop = {p['id']: drop_bonus(p) for p in cfg['packages']}
    fallback = {inst: next((s[inst] for s in raw.values() if s[inst]), []) for inst in VR.INSTRUMENTS}
    out = {}
    for pid, slots in raw.items():
        filled = {inst: [dict(e) for e in slots[inst] or fallback[inst]] for inst in VR.INSTRUMENTS}
        if all(filled.values()):
            _cap(filled, drop[pid])
            out[pid] = filled
    return out


def unplayed(cfg, available, dropped=None):
    """The variant keys of `available` (the song's arrangements; `dropped` ones left out) that no package of `cfg`
    plays in the song (resolve()), in registry order: a unique arrangement nobody can play."""
    if dropped is None:
        dropped = getattr(available, 'dropped', {})
    played = {e['variant'] for slots in resolve(cfg, available, dropped).values() for es in slots.values() for e in es}
    return [k for k in VR.VARIANTS if k in set(available) and k not in dropped and k not in played]


def equivalent_in_package(slots, dropped):
    """[(a, b)] pairs of the variants of one resolved package `slots` ({instrument: entries}) that are the same
    arrangement in the song (equal, or equivalent by `dropped` {dropped: kept}): never two of them in one package."""
    keys = [e['variant'] for es in slots.values() for e in es]
    canon = [dropped.get(k, k) for k in keys]
    return [(a, b) for i, a in enumerate(keys) for j, b in enumerate(keys) if i < j and canon[i] == canon[j]]
