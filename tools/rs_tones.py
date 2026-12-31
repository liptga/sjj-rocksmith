"""List the tones of Rocksmith 2014 PSARC files (a developer tool).

Used to build the built-in tone catalogue (`tools/sjjrs/packages_default.json` -> `tones`) from tones of the
official game; the program itself never reads PSARC files.

Usage: `python tools/rs_tones.py OUT.json [--game DIR] [PSARC ...]`. Without PSARC files it reads the game's
`songs.psarc` and every `dlc/*.psarc` of the game folder. OUT.json gets one record per (arrangement, tone):
`{psarc, song, artist, arrangement, path_bass, path_lead, path_rhythm, tone}`, `tone` being the tone's JSON as
the manifest stores it. Unreadable files are reported on stderr and skipped.

PSARC format (reference: `Rocksmith2014.PSARC` of Rocksmith2014.NET, the library `tools/RsBuild/` builds on),
all integers big-endian:
- a 32-byte header: `PSAR`, u16 major, u16 minor, `zlib`, u32 ToC length (header included), u32 ToC entry
  size (30), u32 entry count, u32 block size, u32 flags (4 = the ToC is encrypted);
- the ToC (AES-256-CFB, segment size 128, IV zero): the entries (16-byte MD5, u32
  first block index, 40-bit length, 40-bit offset), then the block-size table (u16 entries for a 64 KiB block
  size, u24 / u32 for larger ones; 0 = a full raw block);
- an entry's data is read block by block from its offset: a block that starts with the zlib header 78 DA is
  inflated (its raw bytes are kept when that fails, as some uncompressed audio blocks start with the same
  bytes), any other block is raw. Entry 0 is the manifest: the file names of entries 1..n, one per line.

`is_official` tells the game's own PSARC files (`songs.psarc` and the `<name>_p.psarc` DLC) from custom DLC,
which reuse official tone names.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zlib
from pathlib import Path

from Crypto.Cipher import AES

DEFAULT_GAME = r'C:\Program Files (x86)\Steam\steamapps\common\Rocksmith2014'
TOC_KEY = bytes.fromhex('C53DB23870A1A2F71CAE64061FDD0E1157309DC85204D4C5BFDF25090DF2572C')
HEADER_LEN = 32
FLAG_TOC_ENCRYPTED = 4
_OFFICIAL_DLC = re.compile(r'^[a-z0-9]+_p\.psarc$')


class PsarcError(ValueError):
    """The file is not a PSARC this reader understands."""


def _cipher() -> AES:
    return AES.new(TOC_KEY, AES.MODE_CFB, iv=bytes(16), segment_size=128)


def decrypt_toc(data: bytes) -> bytes:
    """Decrypt an encrypted ToC (CFB is a stream mode: any length works, no padding needed)."""
    return _cipher().decrypt(data)


def encrypt_toc(data: bytes) -> bytes:
    """Encrypt a ToC the way `decrypt_toc` reads it (for tests and tooling)."""
    return _cipher().encrypt(data)


def _block(raw: bytes) -> bytes:
    if raw[:2] == b'\x78\xda':
        try:
            return zlib.decompress(raw)
        except zlib.error:
            pass
    return raw


class Psarc:
    """A PSARC file opened for reading: `names` (entries 1..n) and `read(name)`."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        with open(self.path, 'rb') as f:
            header = f.read(HEADER_LEN)
            if len(header) < HEADER_LEN or header[:4] != b'PSAR':
                raise PsarcError(f'{self.path.name}: not a PSARC file')
            if header[8:12] != b'zlib':
                raise PsarcError(f'{self.path.name}: unsupported compression {header[8:12]!r}')
            toc_len, entry_size, count, self.block_size, flags = struct.unpack('>5I', header[12:32])
            toc = f.read(toc_len - HEADER_LEN)
        if len(toc) != toc_len - HEADER_LEN or entry_size != 30:
            raise PsarcError(f'{self.path.name}: broken table of contents')
        if flags & FLAG_TOC_ENCRYPTED:
            toc = decrypt_toc(toc)
        self.entries = []
        for i in range(count):
            e = toc[i * 30:(i + 1) * 30]
            self.entries.append((struct.unpack('>I', e[16:20])[0],
                                 int.from_bytes(e[20:25], 'big'), int.from_bytes(e[25:30], 'big')))
        if self.block_size <= 0x10000:
            width = 2
        elif self.block_size <= 0x1000000:
            width = 3
        else:
            width = 4
        table = toc[count * 30:]
        self.zlengths = [int.from_bytes(table[i:i + width], 'big')
                         for i in range(0, len(table) - width + 1, width)]
        self.names = self.read_entry(0).decode('utf-8').splitlines() if count else []

    def read_entry(self, index: int) -> bytes:
        zindex, length, offset = self.entries[index]
        out = bytearray()
        with open(self.path, 'rb') as f:
            f.seek(offset)
            while len(out) < length:
                if zindex >= len(self.zlengths):
                    raise PsarcError(f'{self.path.name}: entry {index} runs past the block table')
                size = self.zlengths[zindex] or self.block_size
                raw = f.read(size)
                if not raw:
                    raise PsarcError(f'{self.path.name}: entry {index} is truncated')
                out += raw if self.zlengths[zindex] == 0 else _block(raw)
                zindex += 1
        return bytes(out[:length])

    def read(self, name: str) -> bytes:
        return self.read_entry(self.names.index(name) + 1)


def is_official(psarc_name: str) -> bool:
    """True for the game's own PSARC files: `songs.psarc` or an official DLC `<name>_p.psarc`."""
    name = Path(psarc_name).name
    return name == 'songs.psarc' or bool(_OFFICIAL_DLC.match(name))


def _manifest_tones(archive: Psarc, manifest: dict) -> list[dict]:
    """The tone rows of one parsed arrangement manifest."""
    tones = []
    for entry in (manifest.get('Entries') or {}).values():
        attrs = entry.get('Attributes') or {}
        props = attrs.get('ArrangementProperties') or {}
        for tone in attrs.get('Tones') or []:
            if tone is None:
                continue
            tones.append({'psarc': archive.path.name, 'song': attrs.get('SongName'),
                          'artist': attrs.get('ArtistName'), 'arrangement': attrs.get('ArrangementName'),
                          'path_bass': props.get('pathBass'), 'path_lead': props.get('pathLead'),
                          'path_rhythm': props.get('pathRhythm'), 'tone': tone})
    return tones


def read_tones(path: str | Path) -> list[dict]:
    """The tones of every arrangement manifest (`manifests/**.json`) of one PSARC file."""
    archive = Psarc(path)
    tones = []
    for name in archive.names:
        if not (name.startswith('manifests/') and name.endswith('.json')):
            continue
        manifest = json.loads(archive.read(name).decode('utf-8-sig'))
        tones += _manifest_tones(archive, manifest)
    return tones


def default_files(game: str | Path) -> list[Path]:
    """The game's `songs.psarc` and `dlc/*.psarc`, those that exist."""
    game = Path(game)
    songs = game / 'songs.psarc'
    return ([songs] if songs.is_file() else []) + sorted((game / 'dlc').glob('*.psarc'))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='List the tones of Rocksmith 2014 PSARC files as JSON.')
    ap.add_argument('out', help='output JSON file')
    ap.add_argument('--game', default=DEFAULT_GAME, help='Rocksmith 2014 folder (used without PSARC files)')
    ap.add_argument('psarc', nargs='*', help='PSARC files (default: the game\'s songs.psarc and dlc/*.psarc)')
    args = ap.parse_args(argv)
    files = [Path(p) for p in args.psarc] or default_files(args.game)
    tones = []
    for path in files:
        try:
            tones += read_tones(path)
        except (OSError, ValueError, KeyError, zlib.error) as exc:
            print(f'skipped {path}: {exc}', file=sys.stderr)
    Path(args.out).write_text(json.dumps(tones, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(tones)} tones from {len(files)} files -> {args.out}')
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
