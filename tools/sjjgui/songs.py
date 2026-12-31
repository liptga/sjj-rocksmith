"""What the song list shows: resource and package checks, arrangement and popup texts, the song titles (jwpub,
extraction report) and one status row per song. No Tk."""
import json
import re
import sqlite3
import unicodedata
import zipfile

from sjjrs import config, jwpub_align, taphash, variants, webtext
from sjjrs import packages as PK

ALL_SONGS = list(config.ALL_SONGS)


def resources_ready(cfg, lang):
    """The songbook PDF, the jwpub, all recordings with their metadata and the song text files are on disk."""
    data = config.data_dir(cfg)
    pdf = data / cfg['scores'][lang]['file']
    if not (pdf.exists() and pdf.stat().st_size > 100_000):
        return False
    if not (data / cfg['jwpub']['dir'] / cfg['jwpub']['file_pattern'].format(lang=lang)).exists():
        return False
    rec = cfg['recordings']
    mp3 = data / rec['dir']
    return (mp3 / 'manifest.json').exists() and all(
        (mp3 / rec['file_pattern'].format(lang=rec['language'], n=n)).exists()
        and webtext.cache_path(data, lang, n).exists() for n in ALL_SONGS)


def package_config(cfg):
    """The effective package configuration (sjjrs.packages) of the settings `cfg`, read anew on every call so the
    song table follows an edited file; a broken user file falls back to the built-in default (the pipeline itself
    reports it when it runs)."""
    try:
        return PK.load(PK.user_path(cfg))
    except PK.ConfigError:
        return PK.default()


def file_name_suffix(title_suffix):
    """A title suffix the way it ends a package file name: DLC Builder names the psarc after the title, ASCII-folded
    with every run of other characters turned into '-'; compared lowercased (' [szóló]' -> 'szolo', ' [drop D]' ->
    'drop-d'); '' for no suffix."""
    folded = unicodedata.normalize('NFKD', title_suffix).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', folded).strip('-')


def package_colours(cfg, lang, n, pkgs=None):
    """Ids of the packages of song n found in the DLC folder, in configuration order: a psarc belongs to the package
    whose title suffix of the edition `lang` (file_name_suffix) ends its name, the longest suffix first; one that
    no suffix matches belongs to the package(s) without a suffix. `pkgs` is the package configuration (default:
    package_config(cfg))."""
    pkgs = package_config(cfg) if pkgs is None else pkgs
    folder = config.gen_dir(cfg) / cfg['rocksmith'].get('dlc_dir', 'dlc') / lang
    suffixes = psarc_suffixes(pkgs, lang)
    found = set()
    for p in folder.glob(f'*_{n:03d}---*.psarc'):
        found |= psarc_owners(p.name, suffixes)
    return [pid for pid, _ in suffixes if pid in found]


def psarc_suffixes(pkgs, lang):
    """[(package id, file_name_suffix of its title suffix in the edition `lang`)] of the configuration `pkgs`."""
    return [(p['id'], file_name_suffix(p['title_suffix'].get(lang, p['title_suffix']['H']))) for p in pkgs['packages']]


def psarc_owners(name, suffixes):
    """{package id} a psarc file named `name` belongs to, under psarc_suffixes(): the package whose suffix ends the
    name's title part (the longest suffix first, so a suffix that ends another one does not steal its files); a name
    no suffix matches belongs to the package(s) without a suffix."""
    stem = name.rsplit('_v', 1)[0].lower()
    tagged = sorted((s for s in suffixes if s[1]), key=lambda s: -len(s[1]))
    hit = next((pid for pid, suf in tagged if stem.endswith('-' + suf)), None)
    return {hit} if hit else {pid for pid, suf in suffixes if not suf}


def arrangement_text(parts):
    def word(n, name):
        return f'{n}*{name}' if n > 1 else name

    def instrument(key):                    # every registry key starts with its instrument (rhythm_bassline, lead_low)
        return key.partition('_')[0]

    kinds = [instrument(k) for k in parts]
    n_l, n_r, n_b = kinds.count('lead'), kinds.count('rhythm'), kinds.count('bass')
    out = [word(n_l, 'lead')] if n_l else []
    out += [word(n_r, 'rhythm')] if n_r else []
    out += [word(n_b, 'bass')] if n_b else []
    return ', '.join(out + ['vocal'])


VOCAL_DESC = "the lyrics, syllable by syllable, with a short spoken intro naming this package's own arrangements."


def nearest_square(rgb):
    """The Unicode "coloured square" nearest (Euclidean RGB distance to the PALETTE colours) to a package colour."""
    return min(PK.PALETTE.values(),
               key=lambda e: sum((a - b) ** 2 for a, b in zip(e['cover'], rgb)))['square']


def package_columns(pkgs):
    """[(package id, name, square)] of the configuration `pkgs`: the song table has one column per package, right
    before the title column, headed by the package's name; the colour comes from the character itself (the Unicode
    "coloured square" symbol nearest to the package's colour), not from any per-cell styling."""
    return [(p['id'], p['name'], nearest_square(p['rgb'])) for p in pkgs['packages']]


def package_popup_lines(n, title, package, parts, pkgs=None, dropped=None):
    """Lines of the popup shown when a package's square is clicked: for song `n`/`title`, what the arrangements of
    the package with the id `package` are (Rocksmith's own track names: main, then bonus) and how each was built
    (the registry descriptions), resolved by packages.resolve from the variant keys the pipeline made for this song
    (`parts`, i.e. the song's report['parts'], and its `dropped` equivalent ones) under the configuration `pkgs` (default: the built-in one). Each line is
    a `(label, text)` pair; `label` is '' for the title/blank lines, else the bold lead-in (e.g. 'Rhythm:') that
    `PackagePopup` renders in bold and `package_popup_text` just prefixes back onto the line."""
    pkgs = PK.default() if pkgs is None else pkgs
    slots = PK.resolve(pkgs, PK.available(parts, dropped)).get(package, {})
    name = next((p['name'] for p in pkgs['packages'] if p['id'] == package), package.capitalize())
    lines = [('', f'Song {n} - {title}'), ('', f'{name} package'), ('', '')]
    for inst in variants.INSTRUMENTS:
        for prefix, e in zip(('', 'Bonus '), slots.get(inst, [])):
            lines.append((f'{prefix}{inst.capitalize()}:', variants.VARIANTS[e['variant']].description))
    lines.append(('Vocal:', VOCAL_DESC))
    return lines


def package_popup_text(n, title, package, parts, pkgs=None):
    """Plain-text rendering of `package_popup_lines` (label and text on one line, as the popup used to show it
    before it gained bold labels); used by the tests and anywhere the GUI's own rich-text widget isn't wanted."""
    return '\n'.join(f'{label} {text}' if label else text
                     for label, text in package_popup_lines(n, title, package, parts, pkgs))


def jwpub_titles(cfg, data, lang):
    """number -> title (songs 1-164) straight from the downloaded jwpub's own Document table (Title column,
    keyed by ChapterNumber = the song number) - the most direct source, already in the chosen language and
    available as soon as "Download resources" has fetched the jwpub, long before any extraction or build."""
    path = data / cfg['jwpub']['dir'] / cfg['jwpub']['file_pattern'].format(lang=lang)
    if not path.exists():
        return {}
    try:
        db = jwpub_align.extract_db(path)
        con = sqlite3.connect(str(db))
        con.text_factory = lambda b: b.decode('utf-8', 'replace')
        rows = con.execute('select ChapterNumber, Title from Document where ChapterNumber is not null').fetchall()
        con.close()
        return dict(rows)
    except (OSError, sqlite3.Error, zipfile.BadZipFile, KeyError):
        return {}


def xml_titles(gen, lang):
    """number -> title straight from the per-language extraction report (sjj_extract.py / leadsheet.py); a
    fallback for whenever the jwpub itself is missing but an extraction has already run on this machine."""
    titles = {}
    for folder, report in ((f'musicxml_{lang}', 'report.json'), (f'musicxml_lead_{lang}', 'report_lead.json')):
        try:
            entries = json.loads((gen / folder / report).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        titles.update((r['number'], r.get('title', '')) for r in entries)
    return titles


def _apply_report(row, rep, marks_file):
    """Fill the status fields of `row` from the report file `rep`; True when the report is stale."""
    if not rep.exists():
        if not marks_file.exists():
            row['status'] = 'no taps'
            row['why'] = 'the note onsets of this song have not been tapped yet; it is skipped'
        return False
    try:
        r = json.loads(rep.read_text(encoding='utf-8'))
        stale = taphash.stale(r, marks_file)
        row.update(title=r.get('title') or row['title'])
    except (OSError, ValueError):
        row['status'] = 'unreadable report'
        return False
    if stale:
        row.update(status='stale taps', why='the tap file changed since this was last built; rebuild it')
        return True
    try:
        row.update(arr=arrangement_text(r.get('parts', {})), parts=r.get('parts', {}), dropped=r.get('dropped') or {},
                   status=r.get('status', ''), why='; '.join(r.get('why', [])))
    except (OSError, ValueError):
        row['status'] = 'unreadable report'
    return False


def song_rows(cfg, lang, pkgs=None):
    """One dict per song for the list: title, arrangements, packages (ids, under the package configuration `pkgs`,
    default package_config(cfg)), status, problems, files."""
    pkgs = package_config(cfg) if pkgs is None else pkgs
    data, gen = config.data_dir(cfg), config.gen_dir(cfg)
    root = gen / 'rs' / lang
    titles = {**xml_titles(gen, lang), **jwpub_titles(cfg, data, lang)}
    try:
        manifest = json.loads((data / cfg['recordings']['dir'] / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        manifest = {}
    marks = data / cfg['recordings']['dir']
    rows = []
    for n in ALL_SONGS:
        title = titles.get(n) or re.sub(r'^\d+\.\s*', '', manifest.get(str(n), {}).get('title', ''))
        row = {'n': n, 'title': title, 'arr': '', 'parts': {},
               'pkg': package_colours(cfg, lang, n, pkgs), 'status': '', 'why': '', 'play': None,
               'debug': None}
        marks_file = marks / f'sjjm_{cfg["recordings"]["language"]}_{n:03d}_marks.txt'
        row['taps'] = marks_file.exists()
        rep = root / f'{n:03d}' / f'{n:03d}_report.json'
        stale = _apply_report(row, rep, marks_file)
        if stale:
            row['pkg'] = []                                 # built from the old taps: shown as if absent
        else:
            lead = root / f'{n:03d}' / f'{n:03d}_check_lead.mp3'
            row['play'] = lead if lead.exists() else None
            page = gen / 'tap_check' / lang / f'{n:03d}' / 'index.html'   # written by make_all.py's align step
            row['debug'] = page if page.exists() else None
        rows.append(row)
    return rows
