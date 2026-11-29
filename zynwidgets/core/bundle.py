# SPDX-License-Identifier: GPL-3.0-or-later
"""Files in a plugin's own bundle (zw.plugin_file): data a widget reads at runtime, such as the
models.json of AMYboard's macro_osc. The bundle comes from zynthian's lilv world when the host has
loaded it (never built here: that takes seconds), else <dir>/<bundle> on the LV2 path."""

import os
import sys
import urllib.parse

LV2_DIRS = ("~/.lv2", "~/.local/lib/lv2", "/usr/local/lib/lv2", "/usr/lib/lv2", "/usr/lib/x86_64-linux-gnu/lv2",
            "/usr/lib/aarch64-linux-gnu/lv2", "/zynthian/zynthian-plugins/lv2")


def lilv_bundle(uri):
    """The plugin's bundle directory from zynthian's lilv world, if one is loaded, else None"""
    m = sys.modules.get("zyngine.zynthian_lv2")
    world = (getattr(m, "_world", None) or m.__dict__.get("world")) if m else None
    if world is None or not uri:
        return None
    try:
        plugin = world.get_all_plugins().get_by_uri(world.new_uri(uri))
        if plugin is None:
            return None
        return urllib.parse.unquote(urllib.parse.urlparse(str(plugin.get_bundle_uri())).path)
    except Exception:
        return None


def lv2_dirs():
    """LV2_PATH, then the usual directories"""
    paths = [p for p in os.environ.get("LV2_PATH", "").split(os.pathsep) if p] + list(LV2_DIRS)
    out = []
    for p in paths:
        p = os.path.expanduser(p)
        if p not in out:
            out.append(p)
    return out


def plugin_file(uri, name, bundle=None):
    """The path of file name in the bundle of the plugin with this URI, or None. bundle: the
    bundle's directory name to look for on the LV2 path when zynthian's lilv world isn't loaded
    (default: the URI's last path element + ".lv2")"""
    dirs = [lilv_bundle(uri)]
    bundle = bundle or (uri.rstrip("/").rsplit("/", 1)[-1].split("#")[0] + ".lv2" if uri else None)
    if bundle:
        dirs += [os.path.join(d, bundle) for d in lv2_dirs()]
    for d in dirs:
        if d and os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


_rate = None


def sample_rate(default=48000.0):
    """The audio sample rate the plugins run at: JACK's, from zynthian (zynautoconnect) when the
    widget runs inside zynthian, else default (tests, headless). Cached once known"""
    global _rate
    if _rate:
        return _rate
    ac = sys.modules.get("zynautoconnect")
    try:
        r = float(ac.get_jackd_samplerate()) if ac is not None else 0.0
    except Exception:
        r = 0.0
    if r > 0:
        _rate = r
        return r
    return float(default)
