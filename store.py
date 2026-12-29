"""The public Omarchy plugin store catalog, fetched only on Refresh.

The one network request in Plugin Matchmaker goes to CATALOG_URL. Nothing is
sent but a plain GET. The catalog is validated, cut down to the fields the
matcher reads and cached, so the panel works offline from the last refresh.
"""
import json
import os
from pathlib import Path
import re
import signal
import time
from urllib.request import Request, urlopen

MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_text())
PLUGIN_ID = MANIFEST["id"]
CATALOG_URL = "https://plugins.omarchy.org/catalog.json"
STORE_PAGE = "https://plugins.omarchy.org/plugin.html?id="
FETCH_TIMEOUT = 60
MAX_BYTES = 48 << 20
MAX_PLUGINS = 20000
SCHEMA = 1
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", re.ASCII)
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / PLUGIN_ID
CACHE_FILE = CACHE / "catalog.json"
STALE = 7 * 86400


def save(path, obj):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":")))
    tmp.replace(path)


def read(path, default=None):
    try:
        with path.open("rb") as cache:
            if os.fstat(cache.fileno()).st_size > MAX_BYTES:
                return default
            body = cache.read(MAX_BYTES + 1)  # Bound reads even if the file grows.
        return json.loads(body) if len(body) <= MAX_BYTES else default
    except (OSError, ValueError):
        return default


def text(value, size):
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]", " ", value)
    return re.sub(r"\s+", " ", value).strip()[:size].rstrip()


def clean(entry):
    """One validated, clipped plugin record, or None."""
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not ID.fullmatch(entry["id"]):
        return None
    name = text(entry.get("name"), 80)
    if not name:
        return None
    tags = entry.get("tags") if isinstance(entry.get("tags"), list) else []
    compat = entry.get("omarchyCompat")
    return dict(id=entry["id"], name=name, description=text(entry.get("description"), 400),
                author=text(entry.get("author"), 60), version=text(entry.get("version"), 30),
                category=text(entry.get("category"), 40), kind=text(entry.get("kind"), 40),
                status=text(entry.get("status"), 40),
                tags=[text(t, 30) for t in tags[:8] if isinstance(t, str)],
                compat=text(compat.get("status"), 30) if isinstance(compat, dict) else text(entry.get("compat"), 30))


def parse(body):
    """Validated catalog from the raw response bytes."""
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get("plugins"), list):
        raise ValueError("Not a plugin catalog")
    plugins, seen = [], set()
    for entry in data["plugins"][:MAX_PLUGINS]:
        record = clean(entry)
        if record and record["id"] not in seen:
            seen.add(record["id"])
            plugins.append(record)
    return dict(schema=SCHEMA, fetched=int(time.time()), generatedAt=text(data.get("generatedAt"), 40), plugins=plugins)


def fetch(url=CATALOG_URL, opener=urlopen):
    def timed_out(*_):
        raise TimeoutError("Catalog request timed out")

    # The standalone helper runs on the main thread. Interrupt even a blocked
    # opener or a single read that keeps receiving bytes without returning.
    deadline = time.monotonic() + FETCH_TIMEOUT
    previous = signal.signal(signal.SIGALRM, timed_out)
    try:
        signal.setitimer(signal.ITIMER_REAL, FETCH_TIMEOUT)
        request = Request(url, headers={"User-Agent": "plugin-matchmaker/" + MANIFEST["version"], "Accept": "application/json"})
        body = bytearray()
        with opener(request, timeout=30) as response:
            while True:
                if time.monotonic() >= deadline:
                    timed_out()
                chunk = response.read(min(65536, MAX_BYTES + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    raise ValueError("Catalog larger than expected")
        if time.monotonic() >= deadline:
            timed_out()
        return parse(body)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def load(path=None):
    """The cached catalog, or None. Adds `stale` when older than a week."""
    data = read(path or CACHE_FILE)
    if (not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("plugins"), list)
            or not isinstance(data.get("fetched"), int)):
        return None
    data["plugins"] = [p for p in map(clean, data["plugins"][:MAX_PLUGINS]) if p]
    changes = data.get("changes")
    if isinstance(changes, dict):
        data["changes"] = {p["id"]: changes[p["id"]] for p in data["plugins"]
                           if changes.get(p["id"]) in ("new", "updated")}
    else:
        data.pop("changes", None)
    data["stale"] = not 0 <= time.time() - data["fetched"] < STALE
    return data


def refresh(path=None, opener=urlopen):
    """Fetch and cache the catalog. On failure the old cache stays as it was."""
    data = fetch(opener=opener)
    if not data["plugins"]:
        raise ValueError("The store returned an empty catalog")
    previous = load(path)
    if previous and previous["plugins"]:
        versions = {p["id"]: p["version"] for p in previous["plugins"]}
        changes = {}
        for row in data["plugins"]:
            key = row["id"]
            if key not in versions:
                changes[key] = "new"
            elif versions[key] and row["version"] and versions[key] != row["version"]:
                changes[key] = "updated"
        data["changes"] = changes
    save(path or CACHE_FILE, data)
    return data
