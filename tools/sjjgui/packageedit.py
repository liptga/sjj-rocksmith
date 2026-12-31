"""The package editor's model: the editing operations on a loaded package configuration (sjjrs.packages), as plain
Python so the editor window only renders and forwards events. No Tk.

The editor works on a deep copy of the loaded configuration; nothing is written until save. The interactions follow
docs/package-editor-wireframe.md: packages are added / removed / reordered, renamed and recoloured (any RGB colour,
set_rgb()); a slot is a list
of entries {variant, tone}, edited by index (inserted, moved, removed, given a tone); a variant goes into the slot of
its own instrument only, and may stand there more than once but not twice with the same tone (a variant dropped again
gets the next tone the slot does not use; an entry moved onto the same entry is moved instead of added twice); the
first two rows of a slot reach a song (main, bonus), the rest are reserves.

A new package (add_package()) starts unfinished: no name, no colour (`rgb` None), empty slots, empty texts, and a
temporary id (`new1`, ...; no folder or DLC-key suffix yet). Typing its name fills its empty (or still name-derived)
title suffixes " [<name>]" and headings "<name>". Its id, folder and DLC-key suffix are given when the result is taken
for saving (result()): the name made ASCII and lower case ("Hugó" -> `hugo`, a number appended when taken; file_key()),
the suffix the shortest unused prefix of it. unfinished() lists every package without a name or colour, or whose name
or colour clashes with another package's; errors() lists those and everything else wrong (package and field named);
can_save() is errors() == []; changed() tells whether the result differs from the loaded file at all.

Every package has a drop_bonus (PK.drop_bonus: the instrument whose bonus goes when a song would get more than
PK.MAX_ARRANGEMENTS arrangements; set_drop_bonus()); a new package gets PK.DROP_BONUS_DEFAULT, result() writes it for
every package (also for a loaded one that had none), and changed() compares the effective values (a loaded package
without one is unchanged as long as it stays the default).

The module functions serve Save and the slot coverage: coverage() counts per slot and entry how many songs
(report_availability(): the variants each generated song has) get two / one / no arrangements; fingerprint() hashes
what goes into a package's generated files (not its name or position); changed_packages() lists the packages whose
fingerprint differs (with the reason the save dialog shows); files_to_delete() lists exactly their projects, covers,
vocals and psarc files. generated_folders() (all of rs/ and dlc/) is only for "Reset".
"""
import copy
import hashlib
import json
import re
import unicodedata
from collections import namedtuple
from pathlib import Path

from sjjgui import songs
from sjjrs import arrange, config
from sjjrs import packages as PK
from sjjrs import variants as VR

NAME_FIELDS = ('title_suffix', 'heading')
REACH, RESERVE = 'reach', 'reserve'
NEW_ID = 'new'                                   # the temporary id of an unsaved package: new1, new2, ...
NEW_LABEL = '(new package)'                      # how messages name a package without a name
FALLBACK_KEY = 'package'                         # the file key of a name with no ASCII letter or digit
# One row of a slot: variant key, tone name, tone number (catalogue order), whether it is the variant's default tone,
# and 'reach' or 'reserve'
Row = namedtuple('Row', 'variant tone number default reach')
# The coverage of one slot over the songs (coverage()): songs with two arrangements, with one, with none, and per entry
# of the slot the number of songs it plays in
SlotCoverage = namedtuple('SlotCoverage', 'two one none used')
# The availability rule of the variants a song may lack (the registry's `available` is a function): the info popup's text
_NEEDS_BASS_STEM = 'only songs with a bass stem cache (tools/bass_stem.py)'
AVAILABILITY = {'bass_stem': _NEEDS_BASS_STEM,
                'rhythm_stembass': _NEEDS_BASS_STEM,
                'bass_arp_expr': _NEEDS_BASS_STEM,
                'bass_arp_high_expr': _NEEDS_BASS_STEM}


class EditError(ValueError):
    """An editing operation that is not allowed (wrong instrument, unknown colour or tone, removing the last package)."""


def availability(key):
    """The availability rule of variant `key` for the info popup; None when every song has it."""
    return AVAILABILITY.get(key)


def generated_folders(cfg):
    """The generated folders of the current version a changed layout deletes (all languages): rs/ and dlc/ under
    config.gen_dir (sjj_rs writes rs/, build_dlc rocksmith.dlc_dir)."""
    gen = config.gen_dir(cfg)
    return [gen / 'rs', gen / cfg.get('rocksmith', {}).get('dlc_dir', 'dlc')]


def _body(cfg):
    return {k: cfg[k] for k in ('tones', 'packages')}


def _effective_body(cfg):
    """_body() with every package's drop_bonus made explicit (PK.drop_bonus), for comparing configurations."""
    body = copy.deepcopy(_body(cfg))
    for p in body['packages']:
        p['drop_bonus'] = PK.drop_bonus(p)
    return body


# --- coverage, fingerprints and the files a save deletes ---------------------------------------------------------------

def report_availability(gen_dir, lang):
    """{song number: PK.Available (the variant keys, carrying the dropped equivalent ones)} of the language `lang` from
    the generated reports (`<gen_dir>/rs/<lang>/NNN/NNN_report.json` -> `parts` and `dropped`, read by PK.available as
    make_projects does); a song without a report is left out."""
    out = {}
    root = Path(gen_dir) / 'rs' / lang
    for song in sorted(root.glob('[0-9][0-9][0-9]')) if root.is_dir() else ():
        report = song / f'{song.name}_report.json'
        if report.is_file():
            rep = json.loads(report.read_text(encoding='utf-8'))
            out[int(song.name)] = PK.available(rep.get('parts') or {}, rep.get('dropped'))
    return out


def coverage(cfg, availability):
    """{package id: {instrument: SlotCoverage}} of the configuration `cfg` over the songs `availability`
    ({n: set(variant keys)}), by PK.resolve per song: the number of songs the slot gets two arrangements in, one, none
    (a fallback to the first package's slot counts; a bonus dropped by the PK.MAX_ARRANGEMENTS cap makes that song
    'one' for the package's PK.drop_bonus instrument), and per entry of the slot (by index) the number of songs it plays
    in."""
    out = {p['id']: {inst: SlotCoverage(0, 0, 0, [0] * len(p[inst])) for inst in VR.INSTRUMENTS}
           for p in cfg['packages']}
    for avail in availability.values():
        resolved = PK.resolve(cfg, avail)
        for p in cfg['packages']:
            for inst in VR.INSTRUMENTS:
                got = resolved.get(p['id'], {}).get(inst, [])
                cov = out[p['id']][inst]
                field = ('none', 'one', 'two')[min(len(got), PK.SLOTS)]
                out[p['id']][inst] = cov = cov._replace(**{field: getattr(cov, field) + 1})
                for i, e in enumerate(p[inst]):
                    if e in got:
                        cov.used[i] += 1
    return out


def fingerprint(cfg, pid):
    """sha256 (hex) of what goes into the generated files of package `pid`: its rgb, text, title_text, title suffixes,
    headings, folder and DLC-key suffix (the same id may come with others from a
    loaded file), its slots' entries in order with the full catalogue entry of each tone, the first package's entries
    for every slot of its own that is empty (the fallback), and its effective PK.drop_bonus. Not in it: the name and
    the package order."""
    pkgs = cfg['packages']
    pkg = next(p for p in pkgs if p['id'] == pid)
    first = pkgs[0]

    def entries(slot):
        return [[e['variant'], e['tone'], cfg['tones'].get(e['tone'])] for e in slot]

    data = {'rgb': pkg.get('rgb'), 'text': pkg.get('text'), 'title_text': pkg.get('title_text'),
            'title_suffix': pkg['title_suffix'], 'heading': pkg['heading'], 'drop_bonus': PK.drop_bonus(pkg),
            'folder': pkg.get('folder'), 'dlc_suffix': pkg.get('dlc_suffix'),
            'slots': {inst: entries(pkg[inst]) for inst in VR.INSTRUMENTS},
            'fallback': {inst: entries(first[inst]) for inst in VR.INSTRUMENTS if not pkg[inst]}}
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def _slot_change(old_cfg, new_cfg, old, new):
    """The reasons the slots (incl. the fallback) of a package kept under one id differ: 'arrangements changed' when
    the variants (in order) differ, else 'the tone of <variant> changed' for every entry whose tone or tone settings
    differ."""
    def effective(cfg, pkg, inst):
        return pkg[inst] or cfg['packages'][0][inst]

    reasons = []
    for inst in VR.INSTRUMENTS:
        a, b = effective(old_cfg, old, inst), effective(new_cfg, new, inst)
        if PK.keys(a) != PK.keys(b):
            reasons.append('arrangements changed')
            continue
        reasons += [f'the tone of {x["variant"]} changed' for x, y in zip(a, b)
                    if x['tone'] != y['tone'] or old_cfg['tones'].get(x['tone']) != new_cfg['tones'].get(y['tone'])]
    return list(dict.fromkeys(reasons))


def changed_packages(old_cfg, new_cfg):
    """[(package id, reason)] of the packages whose generated files a save of `new_cfg` over `old_cfg` makes outdated:
    'new package', 'removed', or (fingerprint() differs) the reasons joined by ', ' among 'colour changed', 'the tone
    of <variant> changed', 'arrangements changed', 'the dropped bonus changed' (PK.drop_bonus), 'texts changed', 'file key changed' (folder / DLC-key suffix). The new configuration's packages in order, then the
    removed ones; unchanged packages (also renamed or moved ones) are not listed."""
    old = {p['id']: p for p in old_cfg['packages']}
    new_ids = {p['id'] for p in new_cfg['packages']}
    out = []
    for p in new_cfg['packages']:
        q = old.get(p['id'])
        if q is None:
            out.append((p['id'], 'new package'))
            continue
        if fingerprint(old_cfg, p['id']) == fingerprint(new_cfg, p['id']):
            continue
        reasons = ['colour changed'] if any(q.get(k) != p.get(k) for k in ('rgb', 'text', 'title_text')) else []
        reasons += _slot_change(old_cfg, new_cfg, q, p)
        reasons += ['the dropped bonus changed'] if PK.drop_bonus(q) != PK.drop_bonus(p) else []
        reasons += ['texts changed'] if any(q[k] != p[k] for k in NAME_FIELDS) else []
        reasons += ['file key changed'] if any(q[k] != p[k] for k in ('folder', 'dlc_suffix')) else []
        out.append((p['id'], ', '.join(reasons)))
    return out + [(pid, 'removed') for pid in old if pid not in new_ids]


def files_to_delete(old_cfg, changed, gen_dir, dlc_dir):
    """The existing generated files of the packages `changed` (changed_packages()' pairs, or package ids) as they were
    under `old_cfg` (a new package has none), sorted: in every language folder `<gen_dir>/rs/<lang>/`, per song folder
    NNN, the package's project (`<folder>/NNN<dlc_suffix>.rs2dlc`, `NNN.rs2dlc` for folder ''), cover and vocals
    (arrange.package_file / vocals_file); and in every language folder of `dlc_dir` its psarc files, assigned to
    packages by the song table's rule (songs.psarc_owners over the old title suffixes). The variant XMLs and check
    audio, which packages share, are never listed."""
    ids = {c if isinstance(c, str) else c[0] for c in changed}
    pkgs = [p for p in old_cfg['packages'] if p['id'] in ids]
    out = []
    rs = Path(gen_dir) / 'rs'
    for lang in sorted(d for d in rs.iterdir() if d.is_dir()) if rs.is_dir() else ():
        for song in sorted(lang.glob('[0-9][0-9][0-9]')):
            n = int(song.name)
            for p in pkgs:
                out += [f for f in (song / p['folder'] / f'{n:03d}{p["dlc_suffix"]}.rs2dlc',
                                    song / arrange.package_file(n, 'cover', p['folder'], 'png'),
                                    song / arrange.vocals_file(n, p['folder'])) if f.is_file()]
    dlc = Path(dlc_dir)
    for lang in sorted(d for d in dlc.iterdir() if d.is_dir()) if dlc.is_dir() else ():
        suffixes = songs.psarc_suffixes(old_cfg, lang.name)
        out += [f for f in sorted(lang.glob('*.psarc')) if songs.psarc_owners(f.name, suffixes) & ids]
    return sorted(set(out))


def file_key(name):
    """A package name made a folder / file key: ASCII (accents dropped), lower case, letters and digits only
    ("Hugó" -> "hugo"); FALLBACK_KEY when nothing is left."""
    ascii_name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]', '', ascii_name.lower()) or FALLBACK_KEY


def new_suffix(key, taken):
    """The shortest prefix of `key` not in `taken` (a DLC-key suffix); `key` + a number when every prefix is taken."""
    for i in range(1, len(key) + 1):
        if key[:i] not in taken:
            return key[:i]
    n = 2
    while f'{key}{n}' in taken:
        n += 1
    return f'{key}{n}'


def _name_texts(name):
    """The title suffix and heading a new package's name suggests (empty texts for a blank name)."""
    name = name.strip()
    return {'title_suffix': f' [{name}]' if name else '', 'heading': name}


class PackageEditor:
    """An editing copy of the package configuration `cfg` (as sjjrs.packages.load returns it)."""

    def __init__(self, cfg):
        self.saved = copy.deepcopy(cfg)
        self.cfg = copy.deepcopy(cfg)
        self.new = set()                         # ids of the packages added since loading (temporary ids)

    # --- reading ---------------------------------------------------------------------------------------------------

    @property
    def packages(self):
        return self.cfg['packages']

    def ids(self):
        return [p['id'] for p in self.packages]

    def package(self, pid):
        for p in self.packages:
            if p['id'] == pid:
                return p
        raise EditError(f'no package {pid!r}')

    def slot(self, pid, instrument):
        """The entries {variant, tone} of a package's slot, in priority order (the list itself)."""
        if instrument not in VR.INSTRUMENTS:
            raise EditError(f'no instrument {instrument!r}')
        return self.package(pid)[instrument]

    def rows(self, pid, instrument):
        """[Row] of a slot's entries: variant, tone, tone number, whether it is the variant's default tone, and
        'reach' or 'reserve' (only the first two (available) entries reach a song)."""
        numbers = self.tone_numbers()
        return [Row(e['variant'], e['tone'], numbers.get(e['tone']), e['tone'] == VR.VARIANTS[e['variant']].tone,
                    REACH if i < PK.SLOTS else RESERVE) for i, e in enumerate(self.slot(pid, instrument))]

    def label(self, pid):
        """How messages name a package: its name, or NEW_LABEL while it has none."""
        name = self.package(pid)['name']
        return (name.strip() if isinstance(name, str) else '') or NEW_LABEL

    def is_new(self, pid):
        """Whether a package was added since loading (its id, folder and DLC-key suffix are given at save time)."""
        return pid in self.new

    def tone_numbers(self):
        """{tone name: its number 1..n in catalogue order} (the numbers the editor shows)."""
        return {name: i for i, name in enumerate(self.cfg['tones'], 1)}

    def tones_for(self, instrument):
        """The catalogue tone names an arrangement of `instrument` can play, in catalogue order."""
        return [n for n, t in self.cfg['tones'].items() if PK.fits(t, instrument)]

    def override(self, pid, instrument, i):
        """The tone of entry `i` of a slot when it is not its variant's default tone, else None."""
        e = self.slot(pid, instrument)[i]
        return None if e['tone'] == VR.VARIANTS[e['variant']].tone else e['tone']

    def accepts(self, instrument, key):
        """Whether the slot of `instrument` accepts variant `key` (a drop target check)."""
        v = VR.VARIANTS.get(key)
        return v is not None and v.instrument == instrument

    # --- packages --------------------------------------------------------------------------------------------------

    def add_package(self, after=None):
        """Insert a new, unfinished package after package `after` (default: at the end) and return its temporary id
        (NEW_ID + a number): no name, no colour (rgb None), empty texts and slots; no folder or DLC-key suffix yet
        (result() gives id, folder and suffix from the name)."""
        pid, n = f'{NEW_ID}1', 2
        while pid in self.ids():
            pid, n = f'{NEW_ID}{n}', n + 1
        pkg = {'id': pid, 'name': '', 'rgb': None, 'folder': None, 'dlc_suffix': None,
               'title_suffix': dict.fromkeys(PK.EDITIONS, ''), 'heading': dict.fromkeys(PK.EDITIONS, ''),
               **{inst: [] for inst in VR.INSTRUMENTS}, 'drop_bonus': PK.DROP_BONUS_DEFAULT}
        at = len(self.packages) if after is None else self.packages.index(self.package(after)) + 1
        self.packages.insert(at, pkg)
        self.new.add(pid)
        return pid

    def remove_package(self, pid):
        if len(self.packages) == 1:
            raise EditError('the last package cannot be removed')
        self.packages.remove(self.package(pid))
        self.new.discard(pid)

    def move_package(self, pid, index):
        """Move a package to position `index` (clamped to the list)."""
        pkg = self.package(pid)
        self.packages.remove(pkg)
        self.packages.insert(max(0, min(index, len(self.packages))), pkg)

    def shift_package(self, pid, delta):
        """Move a package up (-1) or down (+1)."""
        self.move_package(pid, max(0, self.ids().index(pid) + delta))

    def set_rgb(self, pid, rgb):
        """Give a package the cover colour `rgb` ([r, g, b]); its text colours then follow from it (PK.cover_colours).
        Refused when it is no colour or too close to another package's (PK.too_close; the message names it)."""
        if not PK.is_rgb(rgb):
            raise EditError(f'{rgb!r} is not a colour (three whole numbers 0..255)')
        pkg = self.package(pid)
        for q in self.packages:
            if q is not pkg and PK.is_rgb(q['rgb']) and PK.too_close(rgb, q['rgb']):
                raise EditError(f'the colour {list(rgb)} is too close to the colour {list(q["rgb"])} of package '
                                f'"{self.label(q["id"])}"')
        pkg['rgb'] = list(rgb)
        pkg.pop('text', None)
        pkg.pop('title_text', None)

    def set_package_name(self, pid, name):
        """Set a package's name (checked by unfinished(): non-empty, unique ignoring case). Renaming never changes
        the id, folder or DLC-key suffix. A new package's empty title suffixes and headings (or those still as its old
        name filled them) become " [<name>]" and "<name>"."""
        pkg = self.package(pid)
        if pid in self.new:
            old, texts = _name_texts(pkg['name']), _name_texts(name)
            for field in NAME_FIELDS:
                for e in PK.EDITIONS:
                    if pkg[field][e] in ('', old[field]):
                        pkg[field][e] = texts[field]
        pkg['name'] = name

    def drop_bonus(self, pid):
        """The instrument whose bonus a package drops over PK.MAX_ARRANGEMENTS (PK.drop_bonus)."""
        return PK.drop_bonus(self.package(pid))

    def set_drop_bonus(self, pid, instrument):
        """Set the instrument (one of VR.INSTRUMENTS) whose bonus a package drops over PK.MAX_ARRANGEMENTS."""
        if instrument not in VR.INSTRUMENTS:
            raise EditError(f'no instrument {instrument!r}')
        self.package(pid)['drop_bonus'] = instrument

    def set_name(self, pid, field, edition, text):
        """Set a package's title suffix or heading of one edition."""
        if field not in NAME_FIELDS or edition not in PK.EDITIONS:
            raise EditError(f'no name field {field!r} / edition {edition!r}')
        self.package(pid)[field][edition] = text

    # --- slot entries ----------------------------------------------------------------------------------------------

    def _find(self, pid, instrument, key, tone, skip=None):
        """The index of the entry (key, tone) in a slot (other than index `skip`), or None."""
        return next((i for i, e in enumerate(self.slot(pid, instrument))
                     if i != skip and e['variant'] == key and e['tone'] == tone), None)

    def _check_tone(self, instrument, key, tone):
        if tone not in self.cfg['tones'] or not PK.fits(self.cfg['tones'][tone], instrument):
            raise EditError(f'tone {tone!r} does not fit the {instrument} variant {key!r}')

    @staticmethod
    def _place(entries, entry, index):
        at = len(entries) if index is None else max(0, min(index, len(entries)))
        entries.insert(at, entry)
        return at

    def _next_tone(self, pid, instrument, key):
        """The tone a variant dropped into a slot gets: its default tone, or when the slot has the variant with it
        already, the next tone of its instrument (catalogue order, after the default, wrapping) the slot does not use,
        else the next one the variant does not play there."""
        default = VR.VARIANTS[key].tone
        if self._find(pid, instrument, key, default) is None:
            return default
        entries = self.slot(pid, instrument)
        names = self.tones_for(instrument)
        at = names.index(default)
        order = names[at + 1:] + names[:at]
        used = {e['tone'] for e in entries}
        mine = {e['tone'] for e in entries if e['variant'] == key}
        tone = next((t for t in order if t not in used), None) or next((t for t in order if t not in mine), None)
        if tone is None:
            raise EditError(f'{key!r} plays every {instrument} tone in this slot already')
        return tone

    def insert_entry(self, pid, instrument, key, index=None, tone=None):
        """Put an entry of variant `key` into a package's slot at `index` (default: the end) and return its index.
        Without `tone` it gets its default tone, or, when the slot has the variant with its default tone already, the
        next tone the slot does not use (_next_tone); with `tone`, an entry with the same variant and tone already in
        the slot is moved there instead. Only the slot of the variant's own instrument accepts it."""
        if not self.accepts(instrument, key):
            raise EditError(f'{key!r} is not a {instrument} variant')
        entry = PK.entry(key, tone or self._next_tone(pid, instrument, key))
        self._check_tone(instrument, key, entry['tone'])
        entries = self.slot(pid, instrument)
        old = self._find(pid, instrument, key, entry['tone'])
        if old is not None:
            entries.pop(old)
            if index is not None and index > old:
                index -= 1
        return self._place(entries, entry, index)

    def move_entry(self, pid, instrument, i, dest, index=None):
        """Move entry `i` of a package's slot into package `dest`'s slot of the same instrument (insert at `index`,
        with its tone) and return its new index there."""
        if dest == pid:
            entries = self.slot(pid, instrument)
            entry = entries.pop(i)
            if index is not None and index > i:
                index -= 1
            return self._place(entries, entry, index)
        entry = self.slot(pid, instrument)[i]
        at = self.insert_entry(dest,instrument, entry['variant'], index, entry['tone'])
        self.remove_entry(pid, instrument, i)
        return at

    def shift_entry(self, pid, instrument, i, delta):
        """Move entry `i` up (-1) or down (+1) inside its slot; returns its new index."""
        entries = self.slot(pid, instrument)
        at = max(0, min(i + delta, len(entries) - 1))
        entries.insert(at, entries.pop(i))
        return at

    def remove_entry(self, pid, instrument, i):
        """Remove entry `i` from a slot."""
        self.slot(pid, instrument).pop(i)

    def clear_slot(self, pid, instrument):
        self.slot(pid, instrument).clear()

    # --- tones -----------------------------------------------------------------------------------------------------

    def set_entry_tone(self, pid, instrument, i, tone):
        """Set the tone entry `i` of a slot plays (refused when the slot has its variant with that tone already)."""
        entry = self.slot(pid, instrument)[i]
        self._check_tone(instrument, entry['variant'], tone)
        if self._find(pid, instrument, entry['variant'], tone, skip=i) is not None:
            raise EditError(f'{entry["variant"]!r} with the tone {tone!r} is in this slot already')
        entry['tone'] = tone

    def default_entry_tone(self, pid, instrument, i):
        """Give entry `i` of a slot its variant's default tone."""
        self.set_entry_tone(pid, instrument, i, VR.VARIANTS[self.slot(pid, instrument)[i]['variant']].tone)

    # --- saving ----------------------------------------------------------------------------------------------------

    def reset_to_default(self):
        """Replace the editing copy's tones and packages with the built-in default (nothing is written)."""
        self._replace(PK.default())

    def reset_to_minimum(self):
        """Replace the editing copy with the built-in minimum: one package with the basic arrangements (nothing is
        written)."""
        self._replace(PK.minimum())

    def _replace(self, cfg):
        self.cfg.update(copy.deepcopy(_body(cfg)))
        self.new.clear()

    def load_file(self, path):
        """Replace the editing copy with the package file `path` (as export_file() or a save wrote it); nothing is
        written, the loaded configuration stays what changed() and a save compare with. EditError when it cannot be
        read or is not a valid package file; the editing copy is then unchanged."""
        try:
            if not Path(path).is_file():
                raise PK.ConfigError(f'{path}: no such file')
            cfg = PK.load(path, force_default=False)
        except (ValueError, TypeError, AttributeError) as e:      # ConfigError, or a hand-broken file
            raise EditError(str(e)) from e
        self.cfg.update(copy.deepcopy(_body(cfg)))
        self.new.clear()

    def export_file(self, path):
        """Write result() as the package file `path` (the schema of data/packages.json); the editing copy and what a
        save compares with are unchanged. EditError when there are errors() or the file cannot be written."""
        errors = self.errors()
        if errors:
            raise EditError('\n'.join(errors))
        try:
            PK.save(self.result(), path)
        except OSError as e:
            raise EditError(f'cannot write {path}: {e}') from e

    def unfinished(self):
        """[(package id, [what is missing or clashing])] of every package without a name or a colour, or whose name
        another package has (ignoring case) or whose colour is too close to another's (PK.too_close); the other
        package is named. In package order; [] when every package is finished."""
        out = []
        for p in self.packages:
            missing = []
            name = p['name'].strip() if isinstance(p['name'], str) else ''
            if not name:
                missing.append('name: not given yet')
            else:
                missing += [f'name: "{name}" is already used by "{self.label(q["id"])}"' for q in self.packages
                            if q is not p and isinstance(q['name'], str) and PK.name_key(q['name']) == PK.name_key(name)]
            if p['rgb'] is None:
                missing.append('colour: not chosen yet')
            elif PK.is_rgb(p['rgb']):
                missing += [f'colour: too close to the colour of "{self.label(q["id"])}"' for q in self.packages
                            if q is not p and PK.is_rgb(q['rgb']) and PK.too_close(p['rgb'], q['rgb'])]
            if missing:
                out.append((p['id'], missing))
        return out

    def errors(self):
        """Everything that blocks a save, each naming the package and the field; [] when the result can be saved.
        The unfinished() packages come first (named by label()); a new package's id, folder and DLC-key suffix are
        not checked before result() gives them."""
        out = []
        pkgs = self.packages
        if not pkgs:
            return ['at least one package is needed']
        out += [f'package {self.label(pid)!r}: {what}' for pid, missing in self.unfinished() for what in missing]
        for field in ('id', 'folder', 'dlc_suffix'):
            out += self._duplicates(field, lambda p, f=field: p[f], skip_new=True)
        for e in PK.EDITIONS:
            out += self._duplicates(f'title suffix ({e})', lambda p, e=e: p['title_suffix'][e])
        out += [f'package {p["id"]!r}: empty heading ({e})' for p in pkgs for e in PK.EDITIONS
                if not p['heading'][e].strip()]
        out += [f'package {pkgs[0]["id"]!r}: the first package needs a {inst} variant (the others fall back to it)'
                for inst in VR.INSTRUMENTS if not pkgs[0][inst]]
        if not out:
            try:
                PK.validate(self.result())
            except PK.ConfigError as e:
                out.append(str(e))
        return out

    def can_save(self):
        """Whether the result can be saved: no errors() (so no unfinished package)."""
        return not self.errors()

    def _duplicates(self, label, value, skip_new=False):
        seen, out = set(), []
        for p in self.packages:
            if skip_new and p['id'] in self.new:
                continue
            v = value(p)
            if v in seen:
                out.append(f'package {p["id"]!r}: duplicate {label} {v!r}')
            seen.add(v)
        return out

    def changed(self):
        """Whether the result differs from the loaded configuration (any change counts, names included; a missing
        drop_bonus counts as its default)."""
        return _effective_body(self.cfg) != _effective_body(self.saved)

    def result(self):
        """A copy of the edited configuration, for sjjrs.packages.save: every new package gets its id and folder
        (file_key() of its name, a number appended when another package has it) and its DLC-key suffix (new_suffix()
        against the other packages' suffixes); every package gets its effective drop_bonus written."""
        cfg = copy.deepcopy(self.cfg)
        for p in cfg['packages']:
            p['drop_bonus'] = PK.drop_bonus(p)
        done = [p for p in cfg['packages'] if p['id'] not in self.new]
        for p in cfg['packages']:
            if p['id'] in self.new:
                taken = {q['id'] for q in done} | {q['folder'] for q in done}
                base = file_key(p['name'] if isinstance(p['name'], str) else '')
                key, n = base, 2
                while key in taken:
                    key, n = f'{base}{n}', n + 1
                p.update(id=key, folder=key, dlc_suffix=new_suffix(key, {q['dlc_suffix'] for q in done}))
                done.append(p)
        return cfg

    def planned_key(self, pid):
        """The folder / file key of a package: its id, or for a new one the key result() would give it now."""
        if pid not in self.new:
            return self.package(pid)['id']
        return self.result()['packages'][self.ids().index(pid)]['id']

