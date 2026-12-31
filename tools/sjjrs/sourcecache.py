"""A JSON cache file paired with a sidecar '<name>.sources.json' recording the sha256 of the files it was learned
from (mp3hash.sha256), so a change to any of them invalidates the cache without a timestamp comparison and
without touching the cached data's own structure."""
import json
from pathlib import Path

from . import mp3hash


def _sidecar(path):
    path = Path(path)
    return path.with_name(path.name + '.sources.json')


def fresh(path, sources):
    """True if `path` and its sidecar exist and the sidecar's stored hashes match exactly the current content of
    `sources` (name -> file path)."""
    path = Path(path)
    sidecar = _sidecar(path)
    if not (path.exists() and sidecar.exists()):
        return False
    try:
        stamp = json.loads(sidecar.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return stamp == {name: mp3hash.sha256(p) for name, p in sources.items()}


def write(path, data, sources):
    """Writes the cache (`data`, as json.dumps) and its sidecar hash stamp of `sources` (name -> file path)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    _sidecar(path).write_text(json.dumps({name: mp3hash.sha256(p) for name, p in sources.items()}, sort_keys=True),
                              encoding='utf-8')
