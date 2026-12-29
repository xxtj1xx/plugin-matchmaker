"""Local plugin information. No installed versions or preferences enter the store cache."""
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile

import store

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / store.PLUGIN_ID
SAVED = STATE / "favorites.json"


def installed(roots=None):
    standard = roots is None
    if standard:
        roots = [Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy") / "shell/plugins",
                 Path.home() / ".config/omarchy/plugins"]
    versions = {}
    for index, root in enumerate(roots):
        # Omarchy has nested first-party manifests and flat user directories.
        if standard and index == 0:
            paths = (p for depth in (1, 2, 3) for name in ("manifest.json", "*.manifest.json")
                     for p in root.glob("*/" * depth + name))
        else:
            paths = (p for p in root.glob("*/manifest.json") if not p.parent.name.startswith("."))
        for path in paths:
            try:
                if not path.is_file() or path.stat().st_size > 65536:
                    continue
                item = json.loads(path.read_bytes())
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(item, dict) and isinstance(item.get("id"), str) and store.ID.fullmatch(item["id"]):
                versions[item["id"]] = store.text(item.get("version"), 30)
    return versions


def newer(remote, local):
    """Only compare unambiguous stable numeric versions."""
    def parts(version):
        if re.fullmatch(r"v?[0-9]{1,9}(?:\.[0-9]{1,9}){0,2}(?:\+[\w.-]+)?", version):
            numbers = tuple(map(int, version.lstrip("v").split("+")[0].split(".")))
            return numbers + (0,) * (3 - len(numbers))
    a, b = parts(remote), parts(local)
    return bool(a and b and a > b)


def favorites(path=None):
    data = store.read(path or SAVED, [])
    return sorted({x for x in data if isinstance(x, str) and store.ID.fullmatch(x)}) if isinstance(data, list) else []


def set_favorite(plugin_id, enabled, path=None):
    if not store.ID.fullmatch(plugin_id):
        raise ValueError("Invalid plugin ID")
    path = path or SAVED
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ids = set(favorites(path))
        (ids.add if enabled else ids.discard)(plugin_id)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
            json.dump(sorted(ids), tmp)
        try:
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return sorted(ids)


def enrich(rows, data, versions):
    plugins = {p["id"]: p for p in data["plugins"]}
    changes = data.get("changes", {})
    for row in rows:
        key = row["id"]
        plugin = plugins[key]
        version = plugin.get("version", "")
        local = versions.get(key, "")
        row.update(version=version, installed=key in versions, localVersion=local,
                   upgrade=newer(version, local), change=changes.get(key, ""),
                   tags=plugin.get("tags", []), kind=plugin.get("kind", ""))
