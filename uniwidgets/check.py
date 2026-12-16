# SPDX-License-Identifier: GPL-3.0-or-later
"""uw-check: check a uniwidgets declaration bundle headless (no display, no zynthian).

    python -m uniwidgets.check BUNDLE [--ttl FILE] [--shots DIR] [--sizes 800x480,1280x800] [-q]

- the module: imports only uniwidgets and the standard library; colours only as roles or
  zw.Color; it loads and exports a zw.Widget;
- the manifest: a zyngui:widget with ui:binary, the plugin URI;
- against the plugin's TTL (--ttl, else found on LV2_PATH by the URI): every symbol the tree
  binds exists (or is in the class' `optional`), every input port is shown or matches the class'
  `left_out` (glob patterns), monitors are output ports;
- every state (tabs, voices, ...): the tree builds, encoder groups have at most 4 controls;
- a scripted pass: tap every control, drag faders, turn the knobs, the arrows; no errors;
- both backends render it (PySide6 needed for the images): DIR/<name>-WxH-{qt,tk}.png;
- timings (build, update, draw) and the bundle's own tests (test_*.py in the bundle, pytest).

Exit status 0: no errors (warnings are printed)."""

import argparse
import ast
import fnmatch
import glob
import importlib.util
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

# uniwidgets and the standard library (e.g. sys / importlib for a bundle's loader of a private copy of
# the runtime); FORBIDDEN is checked first (tkinter is standard library but not for declarations)
ALLOWED_IMPORTS = {"uniwidgets"} | set(getattr(sys, "stdlib_module_names", ())) | {
    "math", "re", "logging", "time", "functools", "itertools", "collections", "dataclasses", "enum", "typing",
    "json", "os", "pathlib", "colorsys", "bisect", "random", "sys", "importlib"}
FORBIDDEN = ("tkinter", "PySide6", "PySide2", "PyQt5", "PyQt6", "zyngui", "zynqt", "PIL")


class Report:
    def __init__(self, quiet=False):
        self.errors, self.warnings, self.quiet = [], [], quiet

    def error(self, msg):
        self.errors.append(msg)
        print(f"ERROR: {msg}")

    def warn(self, msg):
        self.warnings.append(msg)
        print(f"warning: {msg}")

    def info(self, msg):
        if not self.quiet:
            print(msg)


def check_source(path, rep):
    tree = ast.parse(Path(path).read_text(), str(path))
    color_args = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for n in names:
                top = n.split(".")[0]
                if top in FORBIDDEN:
                    rep.error(f"{path.name}:{node.lineno}: imports {n} (a declaration imports only uniwidgets)")
                elif top and top not in ALLOWED_IMPORTS and not (isinstance(node, ast.ImportFrom) and node.level):
                    rep.warn(f"{path.name}:{node.lineno}: imports {n} (not the standard library?)")
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name == "Color":
                for a in node.args:
                    color_args.add(id(a))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in color_args:
            if re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", node.value):
                rep.error(f"{path.name}:{node.lineno}: colour {node.value!r} outside zw.Color (use a role)")


def read_manifest(bundle, rep):
    m = Path(bundle) / "manifest.ttl"
    if not m.exists():
        rep.error(f"no manifest.ttl in {bundle}")
        return None, None
    text = m.read_text(errors="replace")
    from uniwidgets.core.bundle import parse_manifest
    man = parse_manifest(text)
    uri = next(iter(man["plugins"]), None)
    wid = next((w for ws in man["plugins"].values() for w in ws if w in man["widgets"]), None)
    info = man["widgets"].get(wid) or next(iter(man["widgets"].values()), {})
    binary, help_ = info.get("binary"), info.get("help")
    if "zyngui:widget" not in text:
        rep.error("manifest: not a zyngui:widget")
    if not uri or not binary:
        rep.error("manifest: needs '<plugin> ui:ui <widget>' and ui:binary")
        return None, None
    mod = Path(bundle) / binary
    if not mod.exists():
        rep.error(f"manifest: ui:binary {binary} missing")
    if help_ and not (Path(bundle) / help_).exists():
        rep.warn(f"manifest: zyngui:help {help_} missing")
    elif not help_:
        rep.warn("manifest: no zyngui:help page")
    return uri, mod


def find_ttl(uri):
    dirs = [d for d in os.environ.get("LV2_PATH", "").split(":") if d]
    dirs += ["/usr/lib/lv2", "/usr/local/lib/lv2", str(Path.home() / ".lv2")]
    for d in dirs:
        for f in glob.glob(f"{d}/*.lv2/*.ttl"):
            try:
                text = Path(f).read_text(errors="replace")
            except OSError:
                continue
            if f"<{uri}>" in text and ("ControlPort" in text or "lv2:Parameter" in text):
                return f
    return None


def load_decl(mod_path):
    from uniwidgets.core.widget import declaration
    spec = importlib.util.spec_from_file_location(f"zwcheck_{mod_path.stem}", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return declaration(getattr(mod, mod_path.stem, None)) or declaration(mod), mod


def state_space(decl, rt):
    """Every combination of the declaration's state fields that the arrows / tabs reach (capped)"""
    from uniwidgets.core.widget import state
    fields = {k: v for k, v in vars(decl).items() if isinstance(v, state)}
    for base in decl.__mro__[1:]:
        for k, v in vars(base).items():
            if isinstance(v, state) and k not in fields:
                fields[k] = v
    counts = {}
    for k in fields:
        counts[k] = rt._tab_count(k) or 1
    combos = [{}]
    for k, n in counts.items():
        combos = [dict(c, **{k: i}) for c in combos for i in range(n)][:128]
    return combos


TOUCH_MIN = 34.0        # reference pixels: the smallest side of a control a finger hits reliably


def free_problems(rt):
    """zw.Free panels (placed freely, so the solver can't keep them apart): overlapping interactive
    children (an error; a backdrop under them is fine) and interactive controls smaller than
    TOUCH_MIN reference pixels (a warning)"""
    out = []
    for f in rt.nodes:
        if f.kind != "free":
            continue
        kids = f.children
        for i, a in enumerate(kids):
            ax, ay, aw, ah = a.rect
            for b in kids[i + 1:]:
                if not (any(n.interactive for n in a.walk()) and any(n.interactive for n in b.walk())):
                    continue
                bx, by, bw, bh = b.rect
                if min(ax + aw, bx + bw) - max(ax, bx) > 1 and min(ay + ah, by + bh) - max(ay, by) > 1:
                    out.append((f"Free: {a!r} and {b!r} overlap", True))
            for n in a.walk():
                if n.interactive and min(n.rect[2], n.rect[3]) / rt.scale < TOUCH_MIN:
                    out.append((f"Free: {n.kind} {n.props.get('sym') or n.props.get('label') or ''} is "
                                f"{min(n.rect[2], n.rect[3]) / rt.scale:.0f} reference px across (< {TOUCH_MIN:.0f}): "
                                "hard to touch", False))
    return out


def run(bundle, ttl=None, shots=None, sizes=((800, 480), (1280, 800)), quiet=False):
    from uniwidgets import testing as T
    from uniwidgets.core import nodes as N
    from uniwidgets.core.gestures import Pointer
    from uniwidgets.core import layout as L
    from uniwidgets.core import marks as M
    from uniwidgets.core.widget import Pulse
    rep = Report(quiet)
    bundle = Path(bundle)
    uri, mod_path = read_manifest(bundle, rep)
    if mod_path is None or not mod_path.exists():
        return rep
    check_source(mod_path, rep)
    errors = []

    class Catch(logging.Handler):
        def emit(self, record):
            if record.levelno >= logging.ERROR:
                errors.append(record.getMessage())
    logging.getLogger().addHandler(Catch())
    try:
        decl, module = load_decl(mod_path)
    except Exception as e:
        rep.error(f"the module doesn't load: {type(e).__name__}: {e}")
        return rep
    if decl is None:
        rep.error("the module exports no zw.Widget (zynthian_widget_<name> = zw.export(Class))")
        return rep
    rep.info(f"{decl.__name__}: {mod_path.name}, plugin {uri}")
    ttl = ttl or (find_ttl(uri) if uri else None)
    if ttl:
        ports = T.ttl_ports(ttl)
        rep.info(f"TTL {ttl}: {sum(not p['out'] for p in ports)} inputs, {sum(p['out'] for p in ports)} outputs")
    else:
        ports = []
        rep.warn("no TTL (--ttl, or the plugin on LV2_PATH): symbols aren't checked")
    proc = T.processor_from_ports(decl.__name__, ports, uri=uri)
    rt, host = T.instance(decl, proc, size=sizes[0])
    used, mons, marks_out = set(), set(), set()
    if rt.error:
        rep.error(f"build(): {rt.error}")
        return rep
    mons.update(rt.events["monitor"])
    inputs = {p["symbol"] for p in ports if not p["out"]}
    outputs = {p["symbol"] for p in ports if p["out"]}
    for combo in state_space(decl, rt):
        for k, v in combo.items():
            setattr(rt.w, k, v)
        rt.tick()
        if rt.error:
            rep.error(f"build() with {combo}: {rt.error}")
            continue
        for n in rt.nodes:
            for s in rt._syms(n):
                used.add(s)
            if n.kind == "fader" and n.props.get("marks"):
                for v, lb in M.out_of_range(n, rt.zctrls.get(n.props.get("sym"))):
                    marks_out.add((n.props.get("sym"), v, lb))
            if n.kind == "meter":
                mons.add(n.props["monitor"])
            elif n.kind == "steps":
                mons.update(n.monitor_syms())
            for f in (n.on_tap, n.on_long, n.on_double):
                if isinstance(f, Pulse):
                    used.update(f.syms)
        for g in rt.groups:
            if len(g) > 4:
                rep.error(f"{combo}: an encoder group has {len(g)} controls (at most 4): {g}")
        for msg, err in free_problems(rt):
            (rep.error if err else rep.warn)(f"{combo}: {msg}" if combo else msg)
        # the scripted pass: every control once
        ptr = Pointer(rt)
        for n in list(rt.nodes):
            if n.kind in ("native",) or not n.interactive or n.id >= len(rt.nodes) or rt.nodes[n.id] is not n:
                continue
            x, y, w, h = n.rect
            if n.kind == "fader":
                g = L.fader_geom(n.rect, rt.scale)
                ptr.down(g["cx"], g["top"])
                ptr.move(g["cx"], g["bottom"])
                ptr.up()
            elif n.kind == "stepper":
                g = L.stepper_geom(n.rect, bool(rt.label(n)), L.stepper_orientation(n))
                for part in ("inc", "dec"):
                    bx, by, bw, bh = g[part]
                    ptr.down(bx + bw / 2, by + bh / 2)
                    ptr.up()
            elif n.kind in ("tabbar",):
                continue
            else:
                ptr.down(x + w / 2, y + h / 2)
                ptr.up()
            if rt.nodes is not None and n.id < len(rt.nodes) and rt.nodes[n.id] is not n:
                break       # rebuilt (a selector changed the tree): the next combination goes on
        for i in range(4):
            rt.zynpot(i, 1)
            rt.zynpot(i, -1)
        for a in ("arrow_right", "arrow_left"):
            rt.cuia(a)
        for k, v in combo.items():
            setattr(rt.w, k, v)
        rt.tick()
        # the controllers build() reads (an engine, a mode): each of their values once
        for s in list(rt.build_deps):
            z = rt.zctrls.get(s)
            vals = (getattr(z, "ticks", None) or [])[:8] if z is not None else []
            old = getattr(z, "value", None)
            for val in vals:
                z.set_value(val)
                rt.tick()
                for n in rt.nodes:
                    used.update(rt._syms(n))
            if vals:
                z.set_value(old)
                rt.tick()
    if ports:
        resolved = set(rt.zctrls)
        optional = set(getattr(decl, "optional", ()))
        for s in sorted(used - resolved):
            if s in optional:
                rep.info(f"optional symbol {s!r} isn't in this plugin version")
            else:
                rep.error(f"symbol {s!r} isn't a control of the plugin")
        pats = tuple(getattr(decl, "left_out", ()))
        left = sorted(s for s in inputs - used if not any(fnmatch.fnmatchcase(s, p) for p in pats))
        if left:
            rep.warn(f"{len(left)} input ports not shown (list them in the class' left_out if deliberate): "
                     + ", ".join(left))
        for m in sorted(mons - outputs):
            rep.error(f"monitor {m!r} isn't an output port")
    for sym, v, lb in sorted(marks_out):
        z = rt.zctrls.get(sym)
        rep.warn(f"Fader {sym!r}: mark {lb!r} at {v:g} is outside the range "
                 f"{getattr(z, 'value_min', '?')}..{getattr(z, 'value_max', '?')} (not drawn)")
    for e in errors:
        rep.error(f"logged: {e}")
    st = rt.stats.summary()
    rep.info("timings (ms per call): " + ", ".join(f"{k} {v['ms']:.2f} (max {v['max_ms']:.2f})"
                                                   for k, v in sorted(st.items())))
    if shots:
        render_both(decl, mod_path, ports, uri, shots, sizes, rep)
    tests = sorted(bundle.glob("test_*.py"))
    if tests:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", *map(str, tests)],
                           env=dict(os.environ, PYTHONPATH=os.pathsep.join(
                               [str(Path(__file__).resolve().parents[1]), str(bundle)]
                               + [p for p in [os.environ.get("PYTHONPATH")] if p])))
        if r.returncode:
            rep.error(f"the bundle's tests failed ({', '.join(t.name for t in tests)})")
    return rep


def render_both(decl, mod_path, ports, uri, shots, sizes, rep):
    try:
        import PySide6  # noqa: F401
    except ImportError:
        rep.warn("no PySide6: no images (uv run --with pyside6-essentials ...)")
        return
    from uniwidgets import testing as T
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    os.makedirs(shots, exist_ok=True)
    render.app()
    name = mod_path.stem[len("zynthian_widget_"):]
    for w, h in sizes:
        proc = T.processor_from_ports(decl.__name__, ports, uri=uri)
        m = DeclModel(decl, adapter.ControlAdapter(T.Backend(proc)))
        v = render.view(m, (w, h))
        m.set_processor(proc)
        m.refresh()
        qt = Path(shots) / f"{name}-{w}x{h}-qt.png"
        render.grab(v, qt)
        v.close()
        with T.tk_standin():
            proc2 = T.processor_from_ports(decl.__name__, ports, uri=uri)
            host, _ = T.make_host(proc2, (w, h))
            if not host.show_widget(proc2, str(mod_path)):
                rep.error(f"Tk backend: {host.error}")
                continue
            host.update()
            tk = Path(shots) / f"{name}-{w}x{h}-tk.png"
            T.paint_shim(host, tk)
        rep.info(f"images: {qt} {tk}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="uw-check", description=__doc__.split("\n\n")[0])
    ap.add_argument("bundle")
    ap.add_argument("--ttl")
    ap.add_argument("--shots", help="write PNGs of both backends here")
    ap.add_argument("--sizes", default="800x480,1280x800")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args(argv)
    sizes = tuple(tuple(int(x) for x in s.lower().split("x")) for s in a.sizes.split(","))
    rep = run(a.bundle, a.ttl, a.shots, sizes, a.quiet)
    print(f"uw-check: {len(rep.errors)} errors, {len(rep.warnings)} warnings")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
