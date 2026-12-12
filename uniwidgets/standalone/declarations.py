# SPDX-License-Identifier: GPL-3.0-or-later
"""Finding a plugin's uniwidgets declaration outside zynthian: the zyngui:widget bundles in this
repository's declarations/ and examples/, the user's zynthian widget bundles and the LV2 path."""

import os
from pathlib import Path

from uniwidgets.core.bundle import lv2_dirs, uses_library

REPO = Path(__file__).resolve().parents[2]


def widget_dirs():
    """Where declaration bundles are looked for, in order"""
    dirs = [REPO / "declarations", REPO / "examples"]
    plugins = os.environ.get("ZYNTHIAN_PLUGINS_DIR")
    if plugins:
        dirs.append(Path(plugins) / "lv2-widgets")
    dirs.append(Path("~/.local/share/zynthian/plugins/lv2-widgets").expanduser())
    dirs += [Path(d) for d in lv2_dirs()]
    out = []
    for d in dirs:
        if d.is_dir() and d not in out:
            out.append(d)
    return out


def find_declaration(uri, dirs=None):
    """The widget module (path) a zyngui:widget bundle declares for the plugin URI, or None. Only
    modules that import uniwidgets count (a plain Tk widget isn't a declaration)"""
    from uniwidgets.core.bundle import parse_manifest
    for d in dirs or widget_dirs():
        for man in sorted(Path(d).glob("*.lv2/manifest.ttl")):
            try:
                text = man.read_text(errors="replace")
            except OSError:
                continue
            if uri not in text or "zyngui:widget" not in text:
                continue
            m = parse_manifest(text)
            for w in m["plugins"].get(uri, []):
                f = (m["widgets"].get(w) or {}).get("binary")
                if not f or not f.endswith(".py"):
                    continue
                p = man.parent / f
                try:
                    if uses_library(p.read_text(errors="replace")):
                        return str(p)
                except OSError:
                    pass
    return None


def load_declaration(path):
    """The zw.Widget class of a declaration module (None if it isn't one); reloaded when it changes"""
    from uniwidgets.qt import find_declaration as load
    return load(str(path))
