#!/usr/bin/env python3
"""Turn third-party zynthian widgets into zyngui:widget LV2 extension bundles, the mechanism
current zynthian-ui (tomita, and the Qt UI) reads, on this machine:

  - dmtry3 "UI Synths" (widgets/dmtry3): loose zynthian_widget_<plugin name>.py files for the old
    widgets_user lookup by plugin NAME;
  - dmtry3 "Eka" (widgets/eka): the same, one per plugin (plugins/*/ui or /widget), the plugins'
    URIs in their own TTL;
  - Nicolaz71's KR-106 (widgets/nicolaz71): already a bundle, copied as it is;
  - uniwidgets declarations (declarations/*-zyngui.lv2): copied as they are; a third-party widget
    for the same plugin URI is then skipped (--no-declarations: the third-party ones instead).

    tools/convert_widgets.py [-o DIR] [--link] [--only NAME...] [--list] [--no-declarations] [SOURCE...]

DIR: $ZYNTHIAN_PLUGINS_DIR/lv2-widgets, else ~/.local/share/zynthian/plugins/lv2-widgets (on
LV2_PATH for zynthian; check_lv2_changes() sees new bundles while it runs). Each bundle is
<name>-zyngui.lv2/ with manifest.ttl and the module (a copy; --link: a symlink, for development).
The plugin URI of a NAME comes from lilv (if the lilv module is there) or from the TTL files on
LV2_PATH (/usr/lib/lv2, /usr/local/lib/lv2, ~/.lv2) and in the Eka submodule. Widgets whose
plugin isn't installed get no bundle (listed); ZynAddSubFX's widget can't have one (it isn't an
LV2 plugin).

Licensing: UI Synths has no licence. This tool only reorganises files on the user's own machine
(as zynthian's migrate_user_widgets.py does); nothing of it is copied into this repository. Eka
and the KR-106 are GPL-3.0-or-later (their LICENSE files go into the bundles)."""

import argparse
import glob
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER_URI = "http://zynthian.org/plugins/zyngui/user"
NOT_LV2 = {"zynaddsubfx"}


def norm(name):
    """Tk's old widget name of a plugin NAME: lowercased, spaces -> _"""
    return name.strip().lower().replace(" ", "_")


def default_out():
    d = os.environ.get("ZYNTHIAN_PLUGINS_DIR")
    if d:
        return Path(d) / "lv2-widgets"
    return Path.home() / ".local/share/zynthian/plugins/lv2-widgets"


# Plugin NAME -> URI


def lv2_dirs():
    dirs = [d for d in os.environ.get("LV2_PATH", "").split(":") if d]
    for d in ("/usr/lib/lv2", "/usr/local/lib/lv2", str(Path.home() / ".lv2"),
              str(Path.home() / ".local/share/zynthian/plugins/lv2")):
        if d not in dirs:
            dirs.append(d)
    return [d for d in dirs if os.path.isdir(d)]


def names_from_lilv():
    try:
        import lilv
    except ImportError:
        return {}
    world = lilv.World()
    world.load_all()
    out = {}
    for p in world.get_all_plugins():
        try:
            out.setdefault(norm(str(p.get_name())), str(p.get_uri()))
        except Exception:
            pass
    return out


_PREFIX = re.compile(r"@prefix\s+([A-Za-z0-9_-]*):\s*<([^>]*)>\s*\.")
# Top-level subjects start a line (blank nodes and the predicates of a subject are indented)
_SUBJECT = re.compile(r"^(<[^>]+>|[A-Za-z][A-Za-z0-9_-]*:[^\s;,.]+)(?=\s)", re.M)


def names_from_ttl(files):
    """plugin NAME -> URI from TTL files (a plugin subject "a lv2:Plugin" and its doap:name)"""
    out = {}
    for f in files:
        try:
            text = Path(f).read_text(errors="replace")
        except OSError:
            continue
        if "doap:name" not in text:
            continue
        prefixes = dict(_PREFIX.findall(text))
        subjects = list(_SUBJECT.finditer(text))
        for i, m in enumerate(subjects):
            end = subjects[i + 1].start() if i + 1 < len(subjects) else len(text)
            block = text[m.start():end]
            types = re.match(r"\S+\s+a\s+([^;.]*)", block)
            if not types or "Plugin" not in types.group(1):
                continue
            name = re.search(r'doap:name\s+"([^"]+)"', block)
            if not name:
                continue
            subj = m.group(1)
            if subj.startswith("<"):
                uri = subj[1:-1]
            else:
                pfx, local = subj.split(":", 1)
                if pfx not in prefixes:
                    continue
                uri = prefixes[pfx] + local
            out.setdefault(norm(name.group(1)), uri)
    return out


def plugin_names(extra_ttl=()):
    names = names_from_lilv()
    files = list(extra_ttl)
    for d in lv2_dirs():
        files += glob.glob(f"{d}/*/*.ttl")
    for k, v in names_from_ttl(files).items():
        names.setdefault(k, v)
    return names


# Sources


def eka_widgets(base):
    """(module path, plugin URI, licence file) of the Eka widgets: URI from the plugin's TTL"""
    out = []
    for plugin in sorted(glob.glob(f"{base}/plugins/*")):
        mods = glob.glob(f"{plugin}/ui/zynthian_widget_*.py") + glob.glob(f"{plugin}/widget/zynthian_widget_*.py")
        if not mods:
            continue
        uri = None
        for ttl in glob.glob(f"{plugin}/lv2/*.ttl"):
            m = re.search(r"<(http[^>]+)>\s*\n?\s*a\s+lv2:Plugin", Path(ttl).read_text(errors="replace"))
            if m:
                uri = m.group(1)
                break
        lic = f"{plugin}/LICENSE" if os.path.isfile(f"{plugin}/LICENSE") else None
        for mod in mods:
            out.append((mod, uri, lic))
    return out


def loose_widgets(base, names):
    """(module path, plugin URI or None) of loose widgets_user files: URI by NAME"""
    out = []
    for mod in sorted(glob.glob(f"{base}/zynthian_widget_*.py")):
        name = Path(mod).stem[len("zynthian_widget_"):]
        out.append((mod, None if name in NOT_LV2 else names.get(name), None))
    return out


def bundles(base):
    """Ready zyngui bundles (*-zyngui.lv2 with a manifest.ttl)"""
    return sorted(str(Path(m).parent) for m in glob.glob(f"{base}/**/*zyngui.lv2/manifest.ttl", recursive=True))


def bundle_uris(bundle):
    """The plugin URIs a zyngui bundle adds a widget to (<uri> ui:ui <...>)"""
    try:
        text = (Path(bundle) / "manifest.ttl").read_text(errors="replace")
    except OSError:
        return set()
    return set(re.findall(r"<([^>]+)>\s+ui:ui\s+<", text))


# Writing


def manifest(uri, name, source, help_file=None):
    help_line = f" ;\n\tzyngui:help <{help_file}>" if help_file else ""
    return f"""# zyngui:widget extension bundle generated by uniwidgets tools/convert_widgets.py
# from {source}
# It adds a widget to an installed plugin; it doesn't declare the plugin. Generated: don't edit.
@prefix ui:     <http://lv2plug.in/ns/extensions/ui#> .
@prefix zyngui: <http://zynthian.org/ns/lv2/zyngui#> .

<{uri}> ui:ui <{USER_URI}/{name}#{name}> .

<{USER_URI}/{name}#{name}>
\ta zyngui:widget ;
\tui:binary <zynthian_widget_{name}.py> ;
\tzyngui:apiVersion 1{help_line} .
"""


def place(src, dst, link):
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    if link:
        dst.symlink_to(Path(src).resolve())
    else:
        shutil.copy2(src, dst)


def write_bundle(out, mod, uri, lic, link, dry):
    name = Path(mod).stem[len("zynthian_widget_"):]
    bundle = out / f"{name}-zyngui.lv2"
    if dry:
        return bundle
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "manifest.ttl").write_text(manifest(uri, name, mod))
    place(mod, bundle / Path(mod).name, link)
    if lic:
        place(lic, bundle / "LICENSE", link)
    return bundle


def copy_bundle(out, src, link, dry):
    dst = out / Path(src).name
    if dry:
        return dst
    if dst.is_symlink():
        dst.unlink()
    elif dst.exists():
        shutil.rmtree(dst)
    if link:
        dst.symlink_to(Path(src).resolve())
    else:
        shutil.copytree(src, dst)
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("sources", nargs="*", help="widget directories (default: widgets/*)")
    ap.add_argument("-o", "--out", type=Path, default=None, help="the lv2-widgets directory")
    ap.add_argument("--link", action="store_true", help="symlink the modules instead of copying them")
    ap.add_argument("--only", nargs="*", default=None, help="widget names (zynthian_widget_<name>.py)")
    ap.add_argument("--list", action="store_true", help="only show what would be done")
    ap.add_argument("--no-declarations", action="store_true",
                    help="the third-party widgets, not the uniwidgets declarations that replace them")
    args = ap.parse_args(argv)
    out = args.out or default_out()
    sources = args.sources or [str(ROOT / "widgets" / d) for d in ("dmtry3", "eka", "nicolaz71")]
    decls = [] if args.no_declarations else bundles(str(ROOT / "declarations"))
    declared = {u: b for b in decls for u in bundle_uris(b)}
    eka_ttl = glob.glob(str(ROOT / "widgets/eka/plugins/*/lv2/*.ttl"))
    names = plugin_names(eka_ttl)

    todo = [("bundle", b, None, None) for b in decls]          # (kind, source, uri, licence)
    for src in sources:
        src = str(Path(src).resolve())
        for b in bundles(src):
            todo.append(("bundle", b, None, None))
        if glob.glob(f"{src}/plugins/*/lv2"):
            todo += [("widget", m, u, lic) for m, u, lic in eka_widgets(src)]
        else:
            todo += [("widget", m, u, lic) for m, u, lic in loose_widgets(src, names)]

    made, skipped = [], []
    for kind, src, uri, lic in todo:
        name = Path(src).stem[len("zynthian_widget_"):] if kind == "widget" else Path(src).name
        if args.only is not None and name not in args.only and Path(src).name not in args.only:
            continue
        replaced = [u for u in (bundle_uris(src) if kind == "bundle" else {uri}) if u in declared]
        if replaced and src not in decls:
            skipped.append((name, f"replaced by the declaration {Path(declared[replaced[0]]).name}"))
        elif kind == "bundle":
            made.append((copy_bundle(out, src, args.link, args.list), "(declaration)" if src in decls else "(bundle)"))
        elif uri is None:
            why = "not an LV2 plugin" if name in NOT_LV2 else "plugin not installed (no URI for its NAME)"
            skipped.append((name, why))
        else:
            made.append((write_bundle(out, src, uri, lic, args.link, args.list), uri))
    for b, uri in made:
        print(f"{'would write' if args.list else 'wrote'} {b}  {uri}")
    for name, why in skipped:
        print(f"skipped {name}: {why}")
    if made and not args.list:
        # zynthian looks for changed LV2 data by the LV2_PATH directories' times
        os.utime(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
