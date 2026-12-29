"""Panel backend. Prints one JSON object per line for the QML panel.

    python -B matchmaker.py scan      inventory + verdicts from the cached catalog
    python -B matchmaker.py refresh   fetch the store catalog, then scan

The hardware inventory goes to stdout for the panel and nowhere else.
"""
from http.client import HTTPException
import json
import sys
from urllib.error import URLError

import inventory
import library
import matcher
import store


def emit(obj):
    print(json.dumps(obj, separators=(",", ":")), flush=True)


def gib(n):
    return f"{n / (1 << 30):.1f} GiB"


def summary(inv):
    """Plain lines for the panel's hardware card."""
    cpu, m = inv["cpu"], inv["machine"]
    bt = inv["bluetooth"]
    rows = [
        ["Machine", (" ".join(x for x in (m["vendor"], m["product"] or m["family"]) if x) or "Unknown")
         + (f" · {m['form']}" if m["form"] else "")],
        ["CPU", " · ".join(x for x in (cpu["model"], cpu["arch"]) if x) or "Unknown"],
        ["GPU", ", ".join(g["name"] for g in inv["gpus"]) or ("None detected" if inv["gpuKnown"] else "Could not detect")],
        ["RAM", gib(inv["ram"]) if inv["ram"] else "Unknown"],
        ["USB", ", ".join(d["name"] for d in inv["usb"]) or "No external devices"],
        ["Bluetooth", ", ".join(d["name"] + (" (connected)" if d["connected"] else "") for d in bt["devices"])
         or "No paired devices" if bt["available"] else "No adapter detected"],
    ]
    extras = [("webcam", "Camera"), ("printer", "Printer"), ("fingerprint", "Fingerprint"), ("npu", "NPU"),
              ("game-controller", "Controller"), ("drawing-tablet", "Pen"), ("convertible", "Tablet mode")]
    found = [f"{label}: {inv['classes'][key][0]}" for key, label in extras if inv["classes"].get(key)]
    if found:
        rows.append(["Also", " · ".join(found)])
    return rows


def scan(catalog=None, message=""):
    inv = inventory.scan()
    emit(dict(hardware=summary(inv), favorites=library.favorites()))
    data = catalog or store.load()
    if not data:
        emit(dict(results=[], counts=dict.fromkeys(matcher.VERDICTS, 0), catalog=None,
                  message=(message + " · " if message else "") + "No catalog cached yet · press Refresh while online"))
        return
    result = matcher.match(data["plugins"], inv)
    library.enrich(result["results"], data, library.installed())
    emit(dict(result, catalog=dict(fetched=data["fetched"], generatedAt=data.get("generatedAt", ""),
                                   hasBaseline="changes" in data, count=len(data["plugins"]), stale=bool(data.get("stale"))),
              message=message + " · showing the cached catalog" if message else ""))


def main(args):
    command = args[0] if args else "scan"
    if command in ("save", "forget") and len(args) == 2:
        try:
            emit(dict(favorites=library.set_favorite(args[1], command == "save")))
        except (OSError, ValueError):
            emit(dict(error="Could not update saved plugins"))
            return 1
        return 0
    if command == "refresh":
        emit(dict(progress="Fetching the store catalog…"))
        try:
            data = store.refresh()
        except (OSError, URLError, HTTPException, ValueError) as error:
            scan(message=f"Refresh failed ({type(error).__name__})")
            return 0
        data["stale"] = False
        return scan(data) or 0
    if command == "scan":
        return scan() or 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
