"""Tests of tools/rs_tones.py: a tiny PSARC built here is read back."""

import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

import rs_tones as RT

TONE_A = {'Key': 'Song_clean', 'Name': 'Song Clean', 'Volume': '-12.000', 'GearList': {}}
TONE_B = {'Key': 'Song_dist', 'Name': 'Song Dist', 'Volume': '-14.000', 'GearList': {}}
MANIFEST = {'Entries': {
    'ABC': {'Attributes': {'SongName': 'Song', 'ArtistName': 'Artist', 'ArrangementName': 'Lead',
                           'ArrangementProperties': {'pathBass': 0, 'pathLead': 1, 'pathRhythm': 0},
                           'Tones': [TONE_A, None, TONE_B]}},
    'DEF': {'Attributes': {'SongName': 'Song', 'ArrangementName': 'Vocals', 'Tones': None}},
}}


def _blocks(data, block_size, compress):
    """Split data into blocks; return (stored bytes, zlengths) as the PSARC writer does."""
    stored, zlengths = b'', []
    for i in range(0, max(len(data), 1), block_size):
        chunk = data[i:i + block_size]
        packed = zlib.compress(chunk, 9) if compress else chunk
        if compress and len(packed) < len(chunk):
            stored += packed
            zlengths.append(len(packed))
        else:
            stored += chunk
            zlengths.append(0 if len(chunk) == block_size else len(chunk))
    return stored, zlengths


def build_psarc(path, files, block_size=65536, compress=True, encrypt=True, table_pad=b''):
    """Write a PSARC holding `files` ({name: bytes}) with the manifest as entry 0."""
    names = list(files)
    datas = ['\n'.join(names).encode()] + [files[n] for n in names]
    count = len(datas)
    width = 2 if block_size <= 0x10000 else 3 if block_size <= 0x1000000 else 4
    stored, entries, zlengths = [], [], []
    for data in datas:
        body, zl = _blocks(data, block_size, compress)
        entries.append((len(zlengths), len(data)))
        stored.append(body)
        zlengths += zl
    toc_len = 32 + count * 30 + len(zlengths) * width + len(table_pad)
    toc, offset = b'', toc_len
    for (zindex, length), body in zip(entries, stored):
        toc += (hashlib.md5(b'x').digest() + struct.pack('>I', zindex)
                + length.to_bytes(5, 'big') + offset.to_bytes(5, 'big'))
        offset += len(body)
    toc += b''.join(z.to_bytes(width, 'big') for z in zlengths) + table_pad
    header = b'PSAR' + struct.pack('>HH', 1, 4) + b'zlib' + struct.pack(
        '>5I', toc_len, 30, count, block_size, 4 if encrypt else 0)
    path.write_bytes(header + (RT.encrypt_toc(toc) if encrypt else toc) + b''.join(stored))
    return path


@pytest.fixture
def psarc(tmp_path):
    return build_psarc(tmp_path / 'song_p.psarc', {
        'manifests/songs_dlc_song/song_lead.json': json.dumps(MANIFEST).encode(),
        'manifests/songs_dlc_song/songs_dlc_song.hsan': b'{"Entries": {}}',
        'gfxassets/album.dds': bytes(range(256)) * 3,
    })


def test_read_tones(psarc):
    tones = RT.read_tones(psarc)
    assert [t['tone'] for t in tones] == [TONE_A, TONE_B]
    assert tones[0] == {'psarc': 'song_p.psarc', 'song': 'Song', 'artist': 'Artist', 'arrangement': 'Lead',
                        'path_bass': 0, 'path_lead': 1, 'path_rhythm': 0, 'tone': TONE_A}


def test_psarc_names_and_raw_entry(psarc):
    archive = RT.Psarc(psarc)
    assert archive.names[2] == 'gfxassets/album.dds'
    assert archive.read('gfxassets/album.dds') == bytes(range(256)) * 3


@pytest.mark.parametrize('compress,encrypt', [(True, False), (False, True)])
def test_multi_block_entries(tmp_path, compress, encrypt):
    data = bytes(range(200)) + b'a' * 300 + b'\x78\xda not zlib' + bytes(50)
    path = build_psarc(tmp_path / 'x.psarc', {'a.bin': data}, block_size=64,
                       compress=compress, encrypt=encrypt)
    assert RT.Psarc(path).read('a.bin') == data


def test_zlib_header_fallback_and_block_width(tmp_path):
    # a raw (shorter than a block) final block that starts like a zlib stream stays raw;
    # a block size above 64 KiB uses 3-byte block-size entries
    data = b'\x78\xda' + b'q' * 10
    path = build_psarc(tmp_path / 'y.psarc', {'w.wem': data}, block_size=0x20000, compress=False)
    archive = RT.Psarc(path)
    assert archive.read('w.wem') == data


def test_broken_files(tmp_path):
    bad = tmp_path / 'bad.psarc'
    bad.write_bytes(b'NOPE' + bytes(40))
    with pytest.raises(RT.PsarcError, match='not a PSARC'):
        RT.Psarc(bad)
    good = build_psarc(tmp_path / 'g.psarc', {'a': b'hello'})
    raw = bytearray(good.read_bytes())
    raw[8:12] = b'lzma'
    bad.write_bytes(bytes(raw))
    with pytest.raises(RT.PsarcError, match='compression'):
        RT.Psarc(bad)
    bad.write_bytes(good.read_bytes()[:40])
    with pytest.raises(RT.PsarcError, match='table of contents'):
        RT.Psarc(bad)
    toc_len = struct.unpack('>I', good.read_bytes()[12:16])[0]
    bad.write_bytes(good.read_bytes()[:toc_len])
    with pytest.raises(RT.PsarcError, match='truncated'):
        RT.Psarc(bad)


def test_entry_past_block_table(psarc):
    archive = RT.Psarc(psarc)
    archive.zlengths = archive.zlengths[:1]
    with pytest.raises(RT.PsarcError, match='runs past'):
        archive.read_entry(1)


def test_toc_cipher_roundtrip():
    data = bytes(range(37))
    assert RT.encrypt_toc(data) != data
    assert RT.decrypt_toc(RT.encrypt_toc(data)) == data


@pytest.mark.parametrize('name,official', [
    ('songs.psarc', True), ('ccrhaveyou_p.psarc', True), (str(Path('game', 'dlc', 'everlong_p.psarc')), True),
    ('everlong_m.psarc', False), ('My-Song_p.psarc', False), ('custom_v1_p.psarc', False),
    ('songs.psarc.bak', False)])
def test_is_official(name, official):
    assert RT.is_official(name) is official


def test_command_line(psarc, tmp_path, capsys):
    bad = tmp_path / 'broken.psarc'
    bad.write_bytes(b'garbage')
    out = tmp_path / 'tones.json'
    assert RT.main([str(out), str(psarc), str(bad), str(tmp_path / 'missing.psarc')]) == 0
    assert [t['tone']['Key'] for t in json.loads(out.read_text(encoding='utf-8'))] == ['Song_clean', 'Song_dist']
    captured = capsys.readouterr()
    assert 'broken.psarc' in captured.err
    assert 'missing.psarc' in captured.err
    assert '2 tones from 3 files' in captured.out


def test_command_line_game_folder(psarc, tmp_path):
    game = tmp_path / 'game'
    (game / 'dlc').mkdir(parents=True)
    (game / 'songs.psarc').write_bytes(psarc.read_bytes())
    (game / 'dlc' / 'song_p.psarc').write_bytes(psarc.read_bytes())
    assert RT.default_files(game) == [game / 'songs.psarc', game / 'dlc' / 'song_p.psarc']
    out = tmp_path / 'tones.json'
    RT.main([str(out), '--game', str(game)])
    assert [t['psarc'] for t in json.loads(out.read_text(encoding='utf-8'))] == [
        'songs.psarc', 'songs.psarc', 'song_p.psarc', 'song_p.psarc']
    assert RT.default_files(tmp_path / 'nothing') == []


def test_cipher_is_aes_cfb128_without_padding():
    # independent of the module's own helpers: AES-256-CFB, 128-bit segments, zero IV, any length
    from Crypto.Cipher import AES
    data = bytes(range(37))
    expected = AES.new(RT.TOC_KEY, AES.MODE_CFB, iv=bytes(16), segment_size=128).encrypt(data)
    assert RT.encrypt_toc(data) == expected
    assert RT.decrypt_toc(expected) == data


def test_unsupported_compression_message(tmp_path):
    good = build_psarc(tmp_path / 'g.psarc', {'a': b'hello'})
    raw = bytearray(good.read_bytes())
    raw[8:12] = b'lzma'
    bad = tmp_path / 'bad.psarc'
    bad.write_bytes(bytes(raw))
    with pytest.raises(RT.PsarcError) as err:
        RT.Psarc(bad)
    assert str(err.value) == "bad.psarc: unsupported compression b'lzma'"


@pytest.mark.parametrize('block_size', [0x10000, 0x10001, 0x1000000, 0x1000001, 0x80000000])
def test_block_table_width(tmp_path, block_size):
    path = build_psarc(tmp_path / 'w.psarc', {'a.bin': b'hello world'}, block_size=block_size, compress=False)
    archive = RT.Psarc(path)
    assert archive.block_size == block_size
    assert archive.zlengths == [len(b'a.bin'), len(b'hello world')]
    assert archive.read('a.bin') == b'hello world'


def test_table_ignores_trailing_partial_entry(tmp_path):
    path = build_psarc(tmp_path / 't.psarc', {'a.bin': b'hello'}, table_pad=b'\x07')
    assert RT.Psarc(path).zlengths == [len(b'a.bin'), len(b'hello')]


def test_entry_fields_use_full_width(tmp_path):
    path = build_psarc(tmp_path / 'f.psarc', {'a': b'x', 'b': b'y'}, encrypt=False)
    raw = bytearray(path.read_bytes())
    e2 = 32 + 2 * 30  # ToC entry 2
    raw[e2 + 16:e2 + 20] = (0x80000001).to_bytes(4, 'big')
    raw[e2 + 20:e2 + 25] = ((1 << 32) + 5).to_bytes(5, 'big')
    raw[e2 + 25:e2 + 30] = ((1 << 32) + 7).to_bytes(5, 'big')
    path.write_bytes(bytes(raw))
    assert RT.Psarc(path).entries[2] == (0x80000001, (1 << 32) + 5, (1 << 32) + 7)


def test_empty_archive_has_no_names(tmp_path):
    path = tmp_path / 'empty.psarc'
    path.write_bytes(b'PSAR' + struct.pack('>HH', 1, 4) + b'zlib' + struct.pack('>5I', 32, 30, 0, 65536, 0))
    assert RT.Psarc(path).names == []


def test_raw_full_block_is_not_inflated(tmp_path):
    # a stored (zlength 0) block whose bytes happen to be a valid zlib stream stays as it is
    data = zlib.compress(b'z' * 100, 9)
    assert data[:2] == b'\x78\xda'
    path = build_psarc(tmp_path / 'r.psarc', {'a.bin': data}, block_size=len(data), compress=False)
    archive = RT.Psarc(path)
    assert 0 in archive.zlengths
    assert archive.read('a.bin') == data


def test_read_tones_selects_manifest_json_only(tmp_path):
    other = {'Entries': {'X': {'Attributes': {'SongName': 'Two', 'Tones': [TONE_B]}}}}
    path = build_psarc(tmp_path / 'm_p.psarc', {
        'aaa.txt': b'plain',
        'manifests/x/notes.bin': b'\xff not json',
        'other/data.json': b'\xff not json',
        'manifests/x/a.json': b'\xef\xbb\xbf' + json.dumps(MANIFEST).encode(),
        'manifests/x/b.json': json.dumps(other).encode(),
    })
    tones = RT.read_tones(path)
    assert [(t['song'], t['tone']['Key']) for t in tones] == [
        ('Song', 'Song_clean'), ('Song', 'Song_dist'), ('Two', 'Song_dist')]


def test_command_line_help_texts(capsys):
    with pytest.raises(SystemExit):
        RT.main(['--help'])
    text = ' '.join(capsys.readouterr().out.split())
    assert 'XX' not in text
    assert 'List the tones of Rocksmith 2014 PSARC files as JSON.' in text
    assert 'output JSON file' in text
    assert 'Rocksmith 2014 folder (used without PSARC files)' in text
    assert "PSARC files (default: the game's songs.psarc and dlc/*.psarc)" in text


def test_command_line_default_game_and_output_format(psarc, tmp_path, monkeypatch):
    game = tmp_path / 'game'
    game.mkdir()
    (game / 'songs.psarc').write_bytes(psarc.read_bytes())
    monkeypatch.setattr(RT, 'DEFAULT_GAME', str(game))
    monkeypatch.setattr(RT, 'read_tones', lambda path: [{'song': 'Árvíztűrő', 'n': 1}])
    out = tmp_path / 'tones.json'
    written = {}
    real = Path.write_text

    def spy(self, data, *args, **kwargs):
        written.update(kwargs)
        return real(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, 'write_text', spy)
    assert RT.main([str(out)]) == 0
    assert written['encoding'] == 'utf-8'
    raw = out.read_bytes().decode('utf-8').replace('\r\n', '\n')
    assert raw == '[\n {\n  "song": "Árvíztűrő",\n  "n": 1\n }\n]'
