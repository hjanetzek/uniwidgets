"""Headless runs of widget modules on the shim (no Qt): load, show, update with moving monitors,
tap a grid of points (tabs, buttons), drag; count items and time the widget's Python.

    uv run python tests/headless.py [widget.py ...]     (default: every widget in widgets/)

Plugin TTLs for the controllers come from the LV2 path (LV2_PATH, /usr/lib/lv2, ~/.lv2) or,
for Eka, from the submodule. A widget whose plugin isn't found runs with no controllers."""

import glob
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fakes  # noqa: E402
from zynthian_widgets_qt import scheduler  # noqa: E402


def norm(name):
    return re.sub(r"\s+", "_", name.strip().lower())


_index = None


def ttl_index():
    """normalised plugin name -> TTL file (the one with its ports)"""
    global _index
    if _index is not None:
        return _index
    _index = {}
    dirs = [d for d in os.environ.get("LV2_PATH", "").split(":") if d] + ["/usr/lib/lv2", "/usr/local/lib/lv2",
                                                                          os.path.expanduser("~/.lv2")]
    files = []
    for d in dirs:
        files += glob.glob(f"{d}/*/*.ttl")
    files += glob.glob(str(ROOT / "widgets/eka/plugins/*/lv2/*.ttl"))
    for f in files:
        if f.endswith(("manifest.ttl", "presets.ttl")):
            continue
        try:
            text = Path(f).read_text(errors="replace")
        except OSError:
            continue
        if "lv2:port" not in text:
            continue
        for name in re.findall(r'doap:name\s+"([^"]+)"', text):
            _index.setdefault(norm(name), f)
    return _index


def widget_ttl(path):
    name = Path(path).stem[len("zynthian_widget_"):]
    idx = ttl_index()
    cands = [name, name.replace("_", " "), name.replace("-", "_")]
    for c in cands:
        if norm(c) in idx:
            return idx[norm(c)]
    if name.startswith("eka_"):
        short = name[4:].replace("_", "").replace("-", "")
        for f in glob.glob(str(ROOT / f"widgets/eka/plugins/{short}/lv2/eka_*.ttl")):
            if not f.endswith(("manifest.ttl", "presets.ttl")):
                return f
    return None


def run(path, size=(590, 440), frames=30, taps=True):
    proc = fakes.Processor(Path(path).stem[len("zynthian_widget_"):], widget_ttl(path))
    host, backend = fakes.make_host(proc, size)
    errors = []

    class Catch(logging.Handler):
        def emit(self, record):
            if record.levelno >= logging.ERROR:
                errors.append(record.getMessage().split("\n")[0])
    h = Catch()
    logging.getLogger().addHandler(h)
    sch = scheduler.get()
    out = {"widget": Path(path).name, "ttl": bool(widget_ttl(path)), "controllers": len(proc.controllers_dict)}
    try:
        t0 = time.perf_counter()
        ok = host.show_widget(proc, str(path))
        out["load_ms"] = round(1000 * (time.perf_counter() - t0), 1)
        if not ok:
            out["error"] = host.error
            return out
        sch.advance(200)
        items = []
        times = []
        for f in range(frames):
            proc.animate_monitors(f * 0.3)
            sch.advance(70)
            t0 = time.perf_counter()
            host.update()
            times.append(time.perf_counter() - t0)
            items.append(sum(len(s._tks_store) for s, _, _ in host.surfaces() if hasattr(s, "_tks_store")))
        out["items"] = max(items) if items else 0
        out["update_ms_max"] = round(1000 * max(times), 2)
        created = sum(s._tks_store.stats_created for s, _, _ in host.surfaces() if hasattr(s, "_tks_store"))
        out["created_per_frame"] = round(created / frames, 1)
        if taps:
            w, hgt = size
            for y in range(10, hgt, 37):
                for x in range(10, w, 53):
                    host.press(x, y)
                    host.motion(x + 15, y + 5)
                    host.release(x + 15, y + 5)
                    sch.advance(400)
                    host.update()
            out["after_taps_items"] = sum(len(s._tks_store) for s, _, _ in host.surfaces() if hasattr(s, "_tks_store"))
        out["rebuilds"] = backend.rebuilds
        out["pages"] = [e["title"] for e in backend.entries if not e["separator"]][:8]
    finally:
        logging.getLogger().removeHandler(h)
        out["errors"] = len(errors)
        if errors:
            out["first_error"] = errors[0][:300]
        for name in list(host.widgets):
            host._destroy(name)
    return out


def all_widgets():
    files = sorted(glob.glob(str(ROOT / "widgets/dmtry3/zynthian_widget_*.py")))
    files += sorted(glob.glob(str(ROOT / "widgets/eka/plugins/*/ui/zynthian_widget_*.py")))
    files += sorted(glob.glob(str(ROOT / "widgets/eka/plugins/*/widget/zynthian_widget_*.py")))
    files += sorted(glob.glob(str(ROOT / "widgets/nicolaz71/*/*/*/zynthian_widget_*.py")))
    return files


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for p in sys.argv[1:] or all_widgets():
        print(json.dumps(run(p)))
