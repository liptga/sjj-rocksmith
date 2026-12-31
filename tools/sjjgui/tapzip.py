"""Tap-file export / import (zip) of the song list window; no Tk."""
import re
import zipfile
from pathlib import Path

from sjjrs import config


def marks_dir(cfg):
    """The folder of the tap files (next to the recordings)."""
    return config.data_dir(cfg) / cfg['recordings']['dir']


def marks_name_re(cfg):
    """The file name of a tap file of the recording language, e.g. sjjm_H_007_marks.txt (the Android app's
    MARKS_NAME)."""
    return re.compile(rf'sjjm_{re.escape(cfg["recordings"]["language"])}_\d{{3}}_marks\.txt')


def export_taps(cfg, zip_path):
    """Writes every tap file of marks_dir(cfg) into the root of a zip (the Android app's export format, which its
    import reads back); returns the number of files. Written to a .part file first."""
    pat = marks_name_re(cfg)
    files = sorted(p for p in marks_dir(cfg).glob('*_marks.txt') if pat.fullmatch(p.name))
    if not files:
        return 0
    zip_path = Path(zip_path)
    part = zip_path.with_name(zip_path.name + '.part')
    with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)
    part.replace(zip_path)
    return len(files)


def zip_taps(cfg, zip_path):
    """The tap files in the root of a zip: {name: bytes}. Entries in subfolders and other files are ignored."""
    pat = marks_name_re(cfg)
    with zipfile.ZipFile(zip_path) as z:
        return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir() and pat.fullmatch(i.filename)}


def import_plan(cfg, taps):
    """(names that overwrite an existing tap file, those of them whose content differs)."""
    folder = marks_dir(cfg)
    existing = sorted(name for name in taps if (folder / name).exists())
    differ = [name for name in existing if (folder / name).read_bytes() != taps[name]]
    return existing, differ


def import_taps(cfg, taps):
    """Writes the tap files of zip_taps() into marks_dir(cfg)."""
    folder = marks_dir(cfg)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in taps.items():
        (folder / name).write_bytes(data)
