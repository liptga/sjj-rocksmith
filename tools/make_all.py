#!/usr/bin/env python3
"""The whole job in one command: songbook PDF + recordings -> Rocksmith packages (.psarc) of every song.

    python tools/make_all.py                 # everything, for the languages in sjj_config.json
    python tools/make_all.py 136 12-20       # only these songs
    python tools/make_all.py --lang H --from-step align

Steps (each is skipped when its result is already there; --force redoes the chosen steps):
  setup    check the tools: Python packages, .NET SDK, the Rocksmith2014.NET clone, Wwise
  pdf      download the songbook PDF of the language (links: sjj_config.json "scores")
  jwpub    download the JW Library publication of the language (only its unencrypted parts are used: the lead sheet
           graphics, the song titles, the book name)
  extract  PDF -> MusicXML (data/V<version>/musicxml_<lang>)
  leadsheets  songs 152-164 (no PDF: only in the jwpub; the later steps treat them like the others) -> MusicXML
           (data/V<version>/musicxml_lead_<lang>) and the pictures of what was read, to check by eye
           (data/V<version>/leadsheet_review/<lang>/index.html); needs the jwpub of H, E and X for the glyph catalogue
           and the text of songs 152-164 in H, E and X (fetched here when missing). The Hungarian lead sheets are read
           for every language (without the pictures): the taps were made on them, and a song whose melody differs in
           the chosen language (German 156) gets its times from them (sjjrs/taps.py load_taps)
  mp3      download the recordings (api: sjj_config.json "recordings")
  text     the printed lines of every selected song from its jw.org web page (tools/sjjrs/webtext.py, the docids come
           from the recordings' media API answer): data/mp3/sjjm_<lang>_NNN_text.json, gitignored, one polite request
           per second ("text" in sjj_config.json); songs with a cache file are skipped, --force refetches
  beat     the beat tightness of every selected recording (tools/beat_tightness.py, data/mp3/sjjm_H_NNN_beat.json,
           committed to git): only the songs without an up-to-date file (missing, or made on another version of the
           recording) are analysed, with the Python of the Demucs venv (sjj_config.json "beat.python"); skipped when
           every file is up to date, so the release zip needs no Demucs. --force does not redo it (a rerun on the
           same recording gives the same result); use tools/beat_tightness.py --songs N --force for that.
           The same Demucs run also gives the recording's bass stem (data/mp3/sjjm_H_NNN_bass.flac + .json, gitignored,
           source of the bass_stem variant, tools/bass_stem.py): a recording separated for its beat file gets the
           stem too, one whose beat file is up to date but whose stem is missing or outdated gets a bass-only run
           (config "beat.bass_stem": false = no stems). Without the Demucs venv only the count of the missing stems is
           reported and the variant stays unavailable on those songs (a stale beat file still stops the step).
           Then the score table of the tap apps (calibration/song_beat_scores.json, committed) is rewritten when
           a score changed.
  taps     report which songs have a hand-tapped note-onset file (data/mp3/sjjm_H_NNN_marks.txt, made in the
           GUI's tap window - start.cmd, click ✔ / ✘ in the Tap File column - or the Android app,
           checked with tools/tap_check.py)
  align    MusicXML + recording + taps -> Rocksmith arrangements, vocals, audio (data/V<version>/rs/<lang>);
           songs without taps are skipped and listed, songs whose inputs
           (taps, MusicXML, recording, jwpub, code) did not change are not regenerated (--force); then each song's tap debug page (tools/tap_check.py: the
           mepsParagraphId lines with a note map of their taps, data/V<version>/tap_check/<lang>/<NNN>/index.html)
  check    structural check + DLC Builder's arrangement checker on every generated arrangement
  build    projects (.rs2dlc) and packages (.psarc) in data/V<version>/dlc/<lang>

The recordings and scores are copyrighted: everything lands in the gitignored data folder, for personal use.
Everything this program itself generates (as opposed to what it downloads, or the hand-tapped mark files) is
written under data/V<version>/ (the version comes from the VERSION file at the repo root): bumping it keeps the
previous version's files on disk untouched and makes every step above (re)generate fresh output.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sjjrs import config, jwpub_align, packages, progress, rsbuild, songsel, taps, variants, webtext  # noqa: E402
import bass_stem  # noqa: E402
import beat_tightness  # noqa: E402

STEPS = ['setup', 'pdf', 'jwpub', 'extract', 'leadsheets', 'mp3', 'text', 'beat', 'taps', 'align', 'check', 'build']
UA = {'User-Agent': 'Mozilla/5.0 (personal use; sjj-rocksmith)'}
ENV = {**os.environ, 'PYTHONUTF8': '1'}

# The progress bar of the window (sjjrs/progress.py): what each step is called there, and roughly how much of a whole
# run it is (the share of the bar of the steps that run; measured on one full run: the bass stems of the beat step and
# the alignment and packages are the long ones)
STEP_LABEL = {'setup': 'Checking the tools', 'pdf': 'Songbook PDF', 'jwpub': 'JW Library file',
              'extract': 'Reading the scores', 'leadsheets': 'Lead sheets', 'mp3': 'Recordings',
              'text': 'Song texts', 'beat': 'Beat analysis and bass stems', 'taps': 'Tap files',
              'align': 'Arrangements from the taps', 'check': 'Checking the arrangements',
              'build': 'Rocksmith packages'}
# Rough seconds of a step: a fixed part and a part per song that has work to do. Measured from the file times of one
# full run (all 164 songs, 17 packages, a PC with 12 logical processors and a GTX 1050 Ti): the bass stems 14 s per
# song, the alignment 7 s, its tap debug pages + the checks about 4 s, the packages 3 s; the downloads, the song
# texts and the extraction a few minutes together. They only set the steps' shares of the bar and the time estimate;
# inside a step the bar is exact (the tool counts its songs).
STEP_FIXED = {'setup': 25, 'pdf': 10, 'jwpub': 20, 'extract': 35, 'leadsheets': 55, 'mp3': 5, 'text': 5, 'beat': 5,
              'taps': 1, 'align': 10, 'check': 15, 'build': 15}
STEP_PER_SONG = {'mp3': 0.65, 'text': 0.9, 'align': 10, 'check': 1.5, 'build': 3}
BEAT_SECONDS_PER_SONG = 14


def step_weights(cfg, ctx, steps):
    """{step: estimated seconds} of the steps that run now, from the number of songs they have work for (the beat step
    only for the recordings that lack a beat file or a bass stem). Never raises: a failed guess is the fixed part."""
    nums = len(ctx['nums'])
    weights = {}
    for s in steps:
        weights[s] = STEP_FIXED[s] + STEP_PER_SONG.get(s, 0) * nums
    if 'beat' in steps:
        try:
            todo = set(stale_beat_songs(cfg, ctx['nums'])[0])
            if bass_stem_wanted(cfg):
                todo |= set(stale_stem_songs(cfg, ctx['nums']))
            weights['beat'] += BEAT_SECONDS_PER_SONG * len(todo)
        except Exception:                          # an estimate must never stop a run
            weights['beat'] += BEAT_SECONDS_PER_SONG * nums
    return weights


def part_env(lo, hi, text='', base=None):
    """The environment of a child that does the part lo..hi (0..1) of the running step: the step's progress window
    (set in main) narrowed down; `base` is the environment to copy (default: ENV)."""
    base = dict(ENV if base is None else base)
    for key in (progress.ENV_VAR, progress.LABEL_VAR):
        if key in ENV:
            base[key] = ENV[key]
    return progress.child_env(base, lo, hi, text)


class Stop(Exception):
    """A step cannot go on; the message tells the user what to do."""


def run(cmd, **kw):
    print('  $', ' '.join(str(c) for c in cmd), flush=True)
    kw.setdefault('env', ENV)
    return subprocess.run([str(c) for c in cmd], **kw)


def songs_arg(songs):
    return [str(s) for s in songs]


def song_numbers(args, total):
    if not args:
        return list(range(1, total + 1))
    return sorted(set(songsel.parse(args)))


# ---------------------------------------------------------------- setup
find_dotnet = rsbuild.find_dotnet


def _check_python_packages():
    missing = []
    for mod, pkg in (('pymupdf', 'pymupdf'), ('music21', 'music21'), ('librosa', 'librosa'), ('numpy', 'numpy'),
                     ('imageio_ffmpeg', 'imageio-ffmpeg'), ('matplotlib', 'matplotlib')):
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        raise Stop(f'missing Python packages: {", ".join(missing)}\n  run: pip install -r requirements.txt')


def _ensure_clone(rs, clone):
    """Clones the Rocksmith2014.NET repository into `clone` when it is not there yet."""
    repo, commit = rs['rocksmith2014net_repo'], rs.get('rocksmith2014net_commit')
    if (clone / 'samples' / 'DLCBuilder.Domain').exists():
        _warn_clone_commit(repo, commit, clone)
        return
    if not shutil.which('git'):
        raise Stop(f'git is missing; clone {repo} into {clone}')
    clone.parent.mkdir(parents=True, exist_ok=True)
    if commit:
        print(f'  fetching {repo} at {commit} into {clone}')
        g = ['git', '-C', clone]
        steps = [['git', 'init', clone], g + ['remote', 'add', 'origin', repo],
                 g + ['fetch', '--depth', '1', 'origin', commit], g + ['checkout', '--detach', 'FETCH_HEAD']]
        failed = any(run(cmd).returncode for cmd in steps)
        what = 'git fetch'
    else:
        print(f'  cloning {repo} into {clone}')
        failed = bool(run(['git', 'clone', '--depth', '1', repo, clone]).returncode)
        what = 'git clone'
    if failed:
        raise Stop(f'{what} failed; update "rocksmith.rocksmith2014net_repo" / "rocksmith.rocksmith2014net_commit" '
                   f'in {config.path().name} or clone it to {clone} by hand')


def _warn_clone_commit(repo, commit, clone):
    """Warns (never changes anything) when an existing clone is not at the pinned commit."""
    if not commit or not (clone / '.git').exists() or not shutil.which('git'):
        return
    try:
        head = subprocess.run(['git', '-C', str(clone), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    except OSError:
        return
    if head and head != commit:
        print(f'  WARNING: the Rocksmith2014.NET clone {clone} is at {head}, but this version was built and tested '
              f'with {commit}.\n           To switch: git -C "{clone}" fetch --depth 1 {repo} {commit}'
              f' && git -C "{clone}" checkout --detach FETCH_HEAD')


def step_setup(cfg, ctx):
    _check_python_packages()
    dn = find_dotnet()
    if not dn:
        raise Stop('the .NET 10 SDK is missing (needed to build the packages).\n'
                   '  run: winget install Microsoft.DotNet.SDK.10   (or https://dotnet.microsoft.com/download)')
    out = subprocess.run([dn, '--list-sdks'], capture_output=True, text=True).stdout
    if not re.search(r'^1\d\.', out, re.M):
        raise Stop(f'the installed .NET SDKs are too old ({out.strip() or "none"}); the .NET 10 SDK is needed.')
    ctx['dotnet'] = dn
    rs = cfg['rocksmith']
    clone = Path(os.environ.get('RS2014NET') or rs['rocksmith2014net_dir'])
    clone = clone if clone.is_absolute() else (config.ROOT / clone).resolve()
    _ensure_clone(rs, clone)
    ctx['env'] = {**ENV, 'RS2014NET': str(clone)}
    wwise = os.environ.get('WWISEROOT') or next(iter(glob.glob(r'C:\Program Files*\Audiokinetic\Wwise*')), None)
    if wwise:
        print(f'  Wwise: {wwise}')
    else:
        print('  WARNING: Wwise (2019-2023) not found; the audio conversion in the build step will fail.\n'
              '           Install Wwise (as for DLC Builder) or set WWISEROOT.')
    # (re)build the console builder when it is missing or older than its source / the Rocksmith2014.NET checkout
    if rsbuild.ensure(dn, ctx['env'], clone):
        raise Stop('building tools/RsBuild failed (see the messages above)')
    ctx['rsbuild'] = rsbuild.DLL


# ---------------------------------------------------------------- pdf
def download(url, dst):
    req = urllib.request.Request(url, headers=UA)
    tmp = dst.with_suffix('.part')
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)
    if tmp.read_bytes()[:5] != b'%PDF-':
        tmp.unlink()
        raise IOError('the answer is not a PDF')
    tmp.replace(dst)


def step_pdf(cfg, ctx):
    data = config.data_dir(cfg)
    data.mkdir(parents=True, exist_ok=True)
    for lang in ctx['langs']:
        sc = cfg['scores'][lang]
        dst = data / sc['file']
        if dst.exists() and dst.stat().st_size > 100_000 and not ctx['force']:
            print(f'  {lang}: {dst.name} is there')
            continue
        print(f'  {lang}: downloading {sc["url"]}')
        try:
            download(sc['url'], dst)
        except Exception as e:
            raise Stop(f'cannot download the {lang} songbook PDF ({e}).\n'
                       f'  Update scores.{lang}.url in {config.path().name} (find the current link on {sc["source_page"]}),\n'
                       f'  or put the PDF into {dst} by hand.')
        print(f'  {lang}: {dst.stat().st_size / 1e6:.1f} MB saved')


# ---------------------------------------------------------------- jwpub
def step_jwpub(cfg, ctx):
    data = config.data_dir(cfg)
    for lang in ctx['langs']:
        force = bool(ctx.get('force'))
        old = data / cfg['jwpub']['dir'] / cfg['jwpub']['file_pattern'].format(lang=lang)
        there = not force and old.exists() and jwpub_align.valid_jwpub(old)
        try:
            path = jwpub_align.download_jwpub_for(cfg['jwpub'], lang, data, force)
        except Exception as e:
            raise Stop(f'cannot download the {lang} jwpub file ({e}).\n'
                       f'  Update jwpub.{lang}.url in {config.path().name} (find the current link on '
                       f'{cfg["jwpub"][lang]["source_page"]}),\n  or put the file into '
                       f'{data / cfg["jwpub"]["dir"] / cfg["jwpub"]["file_pattern"].format(lang=lang)} by hand.')
        print(f'  {lang}: {path.name} ' + ('is there' if there else 'downloaded'))


# ---------------------------------------------------------------- extract
def step_extract(cfg, ctx):
    data, gen = config.data_dir(cfg), config.gen_dir(cfg)
    for lang in ctx['langs']:
        sc = cfg['scores'][lang]
        out = gen / f'musicxml_{lang}'
        have = len(list(out.glob('*.musicxml'))) if out.exists() else 0
        if have >= ctx['total'] and not ctx['force']:
            print(f'  {lang}: {have} MusicXML files are there')
            continue
        if sc.get('note'):
            print(f'  NOTE ({lang}): {sc["note"]}')
        r = run([sys.executable, HERE / 'sjj_extract.py', data / sc['file'], '-o', out])
        have = len(list(out.glob('*.musicxml')))
        if r.returncode or have < ctx['total']:
            raise Stop(f'the extraction of {sc["file"]} produced {have} of {ctx["total"]} songs.\n'
                       f'  Is it the large-print edition with chord symbols (scores.{lang} in {config.path().name})?')


# ---------------------------------------------------------------- leadsheets
LEAD_SONGS = config.LEAD_SHEETS


def lead_numbers(ctx):
    """The lead sheet numbers to do: all of 152-164, or those of them that are named on the command line."""
    if not ctx['songs']:
        return list(LEAD_SONGS)
    return [n for n in song_numbers(ctx['songs'], 0) if n in LEAD_SONGS]


def lead_jwpubs(cfg, data):
    """The jwpub files of the three editions, which the glyph catalogue of the lead sheets needs."""
    jwpubs = {}
    for lang in 'HEX':
        try:
            jwpubs[lang] = jwpub_align.download_jwpub_for(cfg['jwpub'], lang, data)
        except Exception as e:
            raise Stop(f'the glyph catalogue of the lead sheets needs the {lang} jwpub file and it is missing ({e}).\n'
                       f'  Update jwpub.{lang}.url in {config.path().name}.')
    return jwpubs


def lead_texts(cfg, data, nums):
    """The web text of the lead sheets `nums` in all three editions (their glyph catalogue needs H, E and X)."""
    fetch_texts(cfg, data, 'HEX', nums, False)


def lead_lang(lang, nums, gen, force, pictures=True):
    """Read the lead sheets `nums` of one language edition unless they are all there already. Without `pictures` only the
    MusicXML is made (and looked for), not the review page."""
    out, review = gen / f'musicxml_lead_{lang}', gen / 'leadsheet_review' / lang
    have = [n for n in nums if list(out.glob(f'{n:03d}_*.musicxml'))]     # a missing `out` globs nothing
    if len(have) == len(nums) and (not pictures or (review / 'index.html').exists()) and not force:
        print(f'  {lang}: {len(have)} lead sheets are there' + (f' ({review / "index.html"})' if pictures else ''))
        return
    review_args = ['--review', review] if pictures else []
    r = run([sys.executable, HERE / 'leadsheet.py', '-o', out, '--lang', lang, *review_args, '--songs', *songs_arg(nums)])
    if r.returncode:
        raise Stop(f'reading the lead sheets of the {lang} jwpub failed (see above)')
    if pictures:
        print(f'  {lang}: look at {review / "index.html"} (the notes read from every system, drawn on the page)')


def step_leadsheets(cfg, ctx):
    data, gen = config.data_dir(cfg), config.gen_dir(cfg)
    nums = lead_numbers(ctx)
    if not nums:
        print('  no lead sheet (152-164) among the selection')
        return
    sys.path.insert(0, str(HERE))
    import svg_lead
    jwpubs = lead_jwpubs(cfg, data)
    lead_texts(cfg, data, nums)
    if not svg_lead.catalogue_fresh(jwpubs, data=data):
        r = run([sys.executable, HERE / 'svg_lead.py'])
        if r.returncode or not svg_lead.catalogue_fresh(jwpubs, data=data):
            raise Stop('tools/svg_lead.py could not build the glyph catalogue (see above)')
    for lang in ctx['langs']:
        lead_lang(lang, nums, gen, ctx['force'])
    if taps.REC_LANG not in ctx['langs']:       # the align step's reference where the melody differs from the tapped one
        lead_lang(taps.REC_LANG, nums, gen, ctx['force'], pictures=False)


# ---------------------------------------------------------------- mp3
def mp3_dir(cfg):
    return config.data_dir(cfg) / cfg['recordings']['dir']


def step_mp3(cfg, ctx):
    rec = cfg['recordings']
    d = mp3_dir(cfg)
    want = [d / rec['file_pattern'].format(lang=rec['language'], n=n) for n in ctx['nums']]
    if all(p.exists() for p in want) and (d / 'manifest.json').exists() and not ctx['force']:
        print(f'  {len(want)} recordings are there')
        return
    r = run([sys.executable, HERE / 'download_mp3.py', *songs_arg(ctx['nums'])] if ctx['songs'] else
            [sys.executable, HERE / 'download_mp3.py', '--max-song', max(ctx['nums'])])
    if r.returncode:
        raise Stop('the recordings could not be downloaded completely.\n'
                   f'  If the links changed, update recordings.api in {config.path().name}\n'
                   f'  (the list of the recordings: {rec["source_page"]}) and run again; finished files are kept.')


# ---------------------------------------------------------------- text
def fetch_texts(cfg, data, langs, nums, force):
    """Fetch the text of songs (from the EPUB) `nums` for every language of `langs`; one Stop lists all failed songs."""
    failed = []
    for lang in langs:
        try:
            webtext.fetch_all(cfg, data, lang, nums, force=force)
        except webtext.WebTextError as e:
            failed.append(str(e))
    if failed:
        sep = '\n  '
        raise Stop('the text of some songs could not be fetched from jw.org (EPUB, or the web page for songs missing from it):' + sep + sep.join(failed) + sep +
                   f'Check the EPUB link (text.epub_api in {config.path().name}) and the song docids in the media list '
                   f'({cfg["recordings"]["source_page"]}); for a web-page song open '
                   'https://www.jw.org/finder?wtlocale=<lang>&docid=<docid> in a browser;' + sep +
                   f'tune "text" (pause_s, retries) in {config.path().name}, then run again; finished songs are kept.')


def step_text(cfg, ctx):
    fetch_texts(cfg, config.data_dir(cfg), ctx['langs'], ctx['nums'], ctx['force'])


# ---------------------------------------------------------------- beat
DEFAULT_BEAT_PYTHON = '.venv_demucs/Scripts/python.exe'


def beat_python(cfg):
    """The Python of the Demucs venv (sjj_config.json "beat.python", relative to the repo root;
    the environment variable SJJ_BEAT_PYTHON, set by the window for the python.exe the user chose, wins). The Windows path
    of a venv is tried as <venv>/bin/python on other systems."""
    p = Path(os.environ.get('SJJ_BEAT_PYTHON') or cfg.get('beat', {}).get('python', DEFAULT_BEAT_PYTHON))
    p = config.ROOT / p                    # an absolute p stays as it is
    if os.name != 'nt' and not p.exists() and p.parent.name == 'Scripts':
        p = p.parent.parent / 'bin' / 'python'
    return p


def stale_beat_songs(cfg, nums):
    """(songs of `nums` whose beat file is missing or was made on another version of the recording, songs without a
    recording)."""
    rec, d = cfg['recordings'], mp3_dir(cfg)
    stale, no_mp3 = [], []
    for n in nums:
        mp3 = d / rec['file_pattern'].format(lang=rec['language'], n=n)
        if not mp3.exists():
            no_mp3.append(n)
        elif beat_tightness.read_beat(beat_tightness.beat_path(d, rec['language'], n), mp3) is None:
            stale.append(n)
    return stale, no_mp3


BEAT_S_PER_AUDIO_MIN = 25          # Demucs on CPU: about 25 s per minute of audio (measured on songs 1-20)
BEAT_S_PER_AUDIO_MIN_GPU = 5       # on an NVIDIA card (GTX 1050 Ti: 164 songs, 491 min of audio in 39 min)
BEAT_FALLBACK_MIN = 3.0            # length assumed for a recording whose duration cannot be read


def audio_minutes(path):
    """Duration of a recording in minutes; BEAT_FALLBACK_MIN when it cannot be read."""
    try:
        import soundfile
        return soundfile.info(str(path)).duration / 60
    except Exception:
        return BEAT_FALLBACK_MIN


def bass_stem_wanted(cfg):
    """Whether the beat step also makes the recordings' bass stems: a configured package has a variant made from them,
    and the config does not switch them off ("beat.bass_stem", default true)."""
    return bool(cfg.get('beat', {}).get('bass_stem', True)) and bool(stem_variants(cfg))


def stem_variants(cfg):
    """The variants of the configured packages that need the recording's bass stem, sorted."""
    try:
        used = packages.used(packages.load(packages.user_path(cfg)))
    except packages.ConfigError as e:
        raise Stop(str(e)) from e
    return sorted(k for k in used if variants.needs_stem(k))


def stale_stem_songs(cfg, nums):
    """The songs of `nums` with a recording but without an up-to-date bass stem (tools/bass_stem.py)."""
    rec, d = cfg['recordings'], mp3_dir(cfg)
    return [n for n in nums if (d / rec['file_pattern'].format(lang=rec['language'], n=n)).exists()
            and not bass_stem.available(d, rec['language'], n)]


def beat_plan_message(cfg, songs):
    """What the beat step is about to do, printed before the (long, silent at first) analysis starts."""
    rec, d = cfg['recordings'], mp3_dir(cfg)
    minutes = sum(audio_minutes(d / rec['file_pattern'].format(lang=rec['language'], n=n)) for n in songs)
    cpu, gpu = (max(1, round(minutes * s / 60)) for s in (BEAT_S_PER_AUDIO_MIN, BEAT_S_PER_AUDIO_MIN_GPU))
    return (f'  Beat tightness analysis of {len(songs)} recordings ({minutes:.0f} min of audio) with Demucs:\n'
            f'  about {cpu} min on the CPU, about {gpu} min on an NVIDIA card.\n'
            f'  First the Demucs model loads (downloaded once, about 80 MB), so nothing is printed\n'
            f'  for a minute or two; then one line per finished song.\n'
            f'  The run can be interrupted: finished songs are kept and skipped next time.')


def write_song_scores(cfg):
    """Brings the score table of the tap apps up to date with the beat files (the taps of a song are corrected with
    its score, sjjrs/calibration.py tap_offset_ms)."""
    if beat_tightness.write_song_scores(mp3_dir(cfg), cfg['recordings']['language']):
        print(f'  {beat_tightness.SONG_SCORES.name} (the scores the tap apps correct the taps with) rewritten - '
              'commit it')


def demucs_problem(py):
    """Why the Demucs Python `py` cannot analyse recordings, or None when it can."""
    if not py.exists():
        return f'the Demucs Python is missing ({py})'
    probe = subprocess.run([str(py), '-c', 'import demucs, librosa, soundfile'], capture_output=True, text=True)
    if probe.returncode:
        last = (probe.stderr.strip().splitlines() or ['?'])[-1]
        return f'{py} cannot import demucs / librosa / soundfile ({last})'
    return None


def step_beat(cfg, ctx):
    stale, no_mp3 = stale_beat_songs(cfg, ctx['nums'])
    stem = bass_stem_wanted(cfg)
    no_stem = stale_stem_songs(cfg, ctx['nums']) if stem else []
    todo = sorted(set(stale) | set(no_stem))
    if no_mp3:
        print(f'  without a recording (skipped): {no_mp3}')
    if not stem and cfg.get('beat', {}).get('bass_stem', True):
        print('  no bass stems: no package needs them')
    if not todo:
        print(f'  {len(ctx["nums"]) - len(no_mp3)} beat tightness files are up to date')
        write_song_scores(cfg)
        return
    print(f'  {len(stale)} songs to analyse (missing or outdated beat file): {stale}')
    if no_stem:
        print(f'  {len(no_stem)} recordings without an up-to-date bass stem (needed by {", ".join(stem_variants(cfg))}): {no_stem}')
    py = beat_python(cfg)
    setup = (f'  Set "beat.python" in {config.path().name} to the Python of a venv with Demucs, or create\n'
             f'  the default one (Python 3.11, a large download - about 1 GB):\n'
             + ''.join(f'    {line}\n' for line in beat_tightness.VENV_SETUP))
    problem = demucs_problem(py)
    if problem and not stale:
        print(f'  WARNING: {problem}; the {len(no_stem)} bass stems are not made (the bass_stem variant stays\n'
              f'  unavailable on those songs).\n{setup}')
        write_song_scores(cfg)
        return
    if problem:
        raise Stop(f'{problem}; it is needed to analyse {len(stale)} recordings.\n{setup}')
    print(beat_plan_message(cfg, todo), flush=True)
    cmd = [py, HERE / 'beat_tightness.py', '--songs', *songs_arg(todo), '--data', config.data_dir(cfg),
           '--lang', cfg['recordings']['language']]
    if stem:
        cmd.append('--bass-stem')
    r = run(cmd)
    left, _ = stale_beat_songs(cfg, todo)
    left_stems = stale_stem_songs(cfg, todo) if stem else []
    if r.returncode or left or left_stems:
        raise Stop(f'the beat tightness analysis failed (see above); still missing: {sorted(set(left) | set(left_stems))}')
    made = f' and {len(no_stem)} bass stems (data/mp3, not committed)' if stem else ''
    print(f'  {len(stale)} beat tightness files written next to the recordings - commit them (*_beat.json){made}')
    write_song_scores(cfg)


# ---------------------------------------------------------------- taps
def marks_file(cfg, n):
    """The tap file of song n: the recordings are the same in every language, so there is one per song."""
    rec = cfg['recordings']
    return taps.marks_path(mp3_dir(cfg), rec['language'], n)


def tapped_songs(cfg, nums):
    return [n for n in nums if marks_file(cfg, n).exists()]


def generated_songs(cfg, lang, nums):
    """The songs of `nums` whose Rocksmith arrangements exist (songs without taps or with an error have none)."""
    root = config.gen_dir(cfg) / 'rs' / lang
    return [n for n in nums if (root / f'{n:03d}' / f'{n:03d}_report.json').exists()]


def step_taps(cfg, ctx):
    tapped = tapped_songs(cfg, ctx['nums'])
    missing = [n for n in ctx['nums'] if n not in tapped]
    print(f'  {len(tapped)} of {len(ctx["nums"])} songs have a tap file')
    if missing and len(missing) <= 60:
        print(f'  without taps (skipped by the next steps): {missing}')
    elif missing:
        print(f'  {len(missing)} songs without taps (skipped by the next steps)')


# ---------------------------------------------------------------- align
def step_align(cfg, ctx):
    tapped = tapped_songs(cfg, ctx['nums'])
    if not tapped:
        raise Stop('none of the selected songs has a tap file (data/mp3/sjjm_H_NNN_marks.txt).\n'
                   '  Tap the note onsets in the window (start.cmd: click ✔ / ✘ in the Tap File column) or the\n'
                   '  Android app (android/), check them with tools/tap_check.py, then run again.')
    n_lang = len(ctx['langs'])
    for i, lang in enumerate(ctx['langs']):
        cmd = [sys.executable, HERE / 'sjj_rs.py', '--lang', lang, '--data', config.data_dir(cfg),
               '--gen', config.gen_dir(cfg), '--out', config.gen_dir(cfg) / 'rs',
               '--jobs', config.default_jobs(cfg), *songs_arg(tapped)]
        if ctx['force']:
            cmd.append('--force')
        if ctx.get('bass_short_scale'):
            cmd.append('--bass-short-scale')
        r = run(cmd, env=part_env(i / n_lang, (i + 0.85) / n_lang))
        # the debug pages come before the Stop below: a song the alignment failed on is the one to look at
        debug = run([sys.executable, HERE / 'tap_check.py', '--lang', lang, '--data', config.data_dir(cfg),
                     '--gen', config.gen_dir(cfg), '--marks-root', config.data_dir(cfg) / cfg['recordings']['dir'],
                     '--jobs', config.default_jobs(cfg), *songs_arg(tapped), *(['--force'] if ctx['force'] else [])],
                    env=part_env((i + 0.85) / n_lang, (i + 1) / n_lang))
        if debug.returncode:
            print('  WARNING: the tap debug pages could not be written (see above); the packages are not affected')
        if r.returncode:
            raise Stop('the alignment step reported errors (see above); songs marked "error" in '
                       f'{config.gen_dir(cfg) / "rs" / lang / "RESULTS.md"}')


# ---------------------------------------------------------------- check
def step_check(cfg, ctx):
    bad = 0
    for lang in ctx['langs']:
        root = config.gen_dir(cfg) / 'rs' / lang
        nums = generated_songs(cfg, lang, ctx['nums'])
        if not nums:
            print(f'  {lang}: no generated songs among the selection, nothing to check')
            continue
        bad += run([sys.executable, HERE / 'check_rs.py', root]).returncode != 0
        projects = run([sys.executable, HERE / 'make_projects.py', '--lang', lang, '--data', config.gen_dir(cfg),
                        *songs_arg(nums)], stdout=subprocess.DEVNULL).returncode
        if projects:
            raise Stop('the DLC Builder projects could not be written; the reason is printed above')
        folders = [root / f'{n:03d}' for n in nums]
        r = subprocess.run([ctx['dotnet'], str(ctx['rsbuild']), '--check', *map(str, folders)], env=ctx['env'])
        bad += r.returncode != 0
    if bad:
        raise Stop('the checks found problems (listed above); fix them before building')


# ---------------------------------------------------------------- build
def step_build(cfg, ctx):
    n_lang = len(ctx['langs'])
    for i, lang in enumerate(ctx['langs']):
        nums = generated_songs(cfg, lang, ctx['nums'])
        if not nums:
            print(f'  {lang}: no generated songs among the selection, nothing to build')
            continue
        platforms = ['--platforms', ctx['platforms']] if ctx.get('platforms') else []   # else build_dlc's own default
        r = run([sys.executable, HERE / 'build_dlc.py', '--lang', lang, '--data', config.gen_dir(cfg), *platforms,
                 *songs_arg(nums)], env=part_env(i / n_lang, (i + 1) / n_lang, base=ctx['env']))
        if r.returncode:
            raise Stop('some packages failed to build (see above); run again to retry only those')
        print(f'  packages: {config.gen_dir(cfg) / "dlc" / lang}')


FUNCS = {'setup': step_setup, 'pdf': step_pdf, 'jwpub': step_jwpub, 'extract': step_extract, 'leadsheets': step_leadsheets,
         'mp3': step_mp3, 'text': step_text, 'beat': step_beat, 'taps': step_taps, 'align': step_align, 'check': step_check, 'build': step_build}


def safe_console():
    """Let a character the console's code page cannot show (the ✔ / ✘ of the help and the messages, on a cp1250
    console or a pipe) print as '?' instead of raising UnicodeEncodeError."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')


def main():
    safe_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', help='song numbers or ranges (default: all)')
    ap.add_argument('--lang', nargs='*', help='languages (default: "languages" in the settings file)')
    ap.add_argument('--config', help='settings file (default: sjj_config.json); also passed to the sub-scripts via $SJJ_CONFIG')
    ap.add_argument('--from-step', choices=STEPS, default='setup')
    ap.add_argument('--to-step', choices=STEPS, default='build')
    ap.add_argument('--force', action='store_true', help='redo the downloads / extraction even if the files are there')
    ap.add_argument('--platforms', help='package platforms of the build step: pc and/or mac, comma-separated '
                    '(default: "platforms" under "rocksmith" in the settings file, else pc)')
    ap.add_argument('--bass-short-scale', action='store_true', help='the bass has a short scale: a four-fret hand span '
                    'in the low positions of the bass parts (default: "bass_short_scale" under "rocksmith" in the settings file, else off)')
    a = ap.parse_args()
    if a.config:
        os.environ[config.ENV_VAR] = ENV[config.ENV_VAR] = str(Path(a.config).resolve())
    cfg = config.load()                    # the settings file of $SJJ_CONFIG (set just above) or the default one
    total = cfg['recordings']['songs']
    try:   # no songs given: every score song plus the lead sheets
        nums = song_numbers(a.songs, total) + ([] if a.songs else list(LEAD_SONGS))
    except ValueError as e:
        ap.error(str(e))
    ctx = {'langs': a.lang or cfg['languages'], 'songs': a.songs, 'nums': nums,
           'total': total, 'force': a.force, 'platforms': a.platforms,
           'bass_short_scale': a.bass_short_scale or bool(cfg['rocksmith'].get('bass_short_scale'))}
    for lang in ctx['langs']:
        if lang not in cfg['scores']:
            sys.exit(f'language {lang} has no entry in "scores" of {config.path().name}')
    config.gen_dir(cfg).mkdir(parents=True, exist_ok=True)
    steps = STEPS[STEPS.index(a.from_step):STEPS.index(a.to_step) + 1]
    if a.from_step != 'setup' and any(s in steps for s in ('check', 'build')):
        steps = ['setup'] + steps          # the later steps need the tool locations
    t0 = time.time()
    own = dict(ENV)                        # this process's own part of the window's progress bar (if there is one)
    weights = step_weights(cfg, ctx, steps)
    total_weight = sum(weights.values())
    done_weight = 0
    try:
        for k, s in enumerate(steps, 1):
            print(f'\n== {s} ({time.time() - t0:.0f} s)', flush=True)
            text = f'Step {k}/{len(steps)}: {STEP_LABEL[s]}'
            first, last = done_weight / total_weight, (done_weight + weights[s]) / total_weight
            progress.report(first, text, env=own)
            step_env = progress.child_env(own, first, last, text)      # the step's own part, for its children
            if progress.enabled(own):
                ENV.update(step_env)
                os.environ.update(step_env)
            FUNCS[s](cfg, ctx)
            done_weight += weights[s]
        progress.report(1.0, 'Ready', env=own)
    except Stop as e:
        print(f'\nSTOPPED in step "{s}":\n  {e}', file=sys.stderr)
        sys.exit(1)
    print(f'\nready in {(time.time() - t0) / 60:.1f} min')


if __name__ == '__main__':
    main()
