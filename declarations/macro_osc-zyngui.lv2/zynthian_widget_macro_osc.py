# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYboard Macro Osc as a zynwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyboard/dsp/macro_osc, MIT, on Emilie Gillet's Plaits
code) has 24 synthesis models whose three macros (harmonics, timbre, morph) mean something else
per model. The widget is a model browser: the banks of models.json as tabs, the models as
buttons, the selected model's name, description and macro meanings, and whether the plugin has
switched to it yet (mon_model_active follows a model change ~21 ms later). The macro faders are
relabelled per model. Page 2: the modulation amounts, the envelope mode and the bend range.

The models come from models.json in the plugin's bundle, found at runtime (zynthian's lilv world
if it is loaded, else the LV2 path): models with their bank, name, description and per macro a
short label and a text ({"short", "text"}; older files: a plain string), and the banks. Without
it the scale point labels, generic macro names and Plaits' three banks of eight."""

import json

import zynwidgets as zw

API = (0, 2)   # 0.2: the semantic colour roles (active, warning)

PLUGIN_URI = "https://github.com/hjanetzek/amyboard/dsp/macro_osc"
BUNDLE = "macro_osc.lv2"
MACROS = ("harmonics", "timbre", "morph")
GENERIC = {"harmonics": "Harmonics", "timbre": "Timbre", "morph": "Morph"}
# The fallback for models.json without "banks" (or none): Plaits' banks of eight
BANKS = [("EXTENDED", range(0, 8)), ("CLASSIC", range(8, 16)), ("NOISE & DRUMS", range(16, 24))]
_cache = {}


def parse(data):
    """({value: model dict}, [(BANK NAME, range)]) from models.json data"""
    models, banks = {}, []
    if data.get("port", "model") == "model" and isinstance(data.get("models"), list):
        models = {int(m["value"]): m for m in data["models"] if "value" in m}
    for b in data.get("banks") or ():
        try:
            banks.append((str(b.get("name") or b["id"]).upper(),
                          range(int(b["first"]), int(b["first"]) + int(b["count"]))))
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    return models, banks or BANKS


def load_models(uri=PLUGIN_URI):
    """parse() of the bundle's models.json, or ({}, BANKS) (cached per URI)"""
    if uri in _cache:
        return _cache[uri]
    res = ({}, BANKS)
    try:
        with open(zw.plugin_file(uri, "models.json", bundle=BUNDLE), encoding="utf-8") as f:
            res = parse(json.load(f))
    except (TypeError, OSError, ValueError, KeyError, AttributeError):
        pass
    if res[0]:          # (not cached when missing: zynthian's lilv world may come later)
        _cache[uri] = res
    return res


def short_label(text, n=16):
    """A fader label from a macro's meaning: up to n characters at word boundaries, no trailing
    filler words or parentheses ("Filter resonance and character" -> "FILTER RESONANCE")"""
    words = text.split("(")[0].split()
    out = []
    for w in words:
        if len(" ".join(out + [w])) > n:
            break
        out.append(w)
    while len(out) > 1 and out[-1].lower() in ("and", "the", "of", "vs", "between", "or"):
        out.pop()
    return (" ".join(out) or text[:n]).upper()


def wrap(text, width):
    lines, line = [], ""
    for w in text.split():
        if line and len(line) + 1 + len(w) > width:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}" if line else w
    return lines + [line] if line else lines


class MacroOsc(zw.Widget):
    title = "MACRO OSC"
    page = zw.state(0)
    bank = zw.state(1)
    nav = zw.Nav(updown="page", leftright="group", keep_group=("bank",))
    monitor_hz = 20

    def catalog(self):
        uri = getattr(getattr(self.processor, "engine", None), "plugin_url", None) or PLUGIN_URI
        return load_models(uri)

    def banks(self):
        return self.catalog()[1]

    # models: from the bundle, else the enum's labels
    def models(self):
        m = self.catalog()[0]
        if m:
            return m
        z = self.zctrl("model")
        labels = list(getattr(z, "labels", None) or [])
        return {i: {"value": i, "name": s, "short": s, "desc": "", "params": {}} for i, s in enumerate(labels)}

    def model(self, v):
        m = self.models().get(int(v))
        return m or {"value": int(v), "name": f"Model {int(v) + 1}", "short": str(int(v) + 1), "desc": "", "params": {}}

    @staticmethod
    def macro(m, sym):
        """The macro's meaning ({"short", "text"} or, in older files, a string)"""
        p = m.get("params", {}).get(sym)
        return (p.get("text") or p.get("short")) if isinstance(p, dict) else p or GENERIC[sym]

    @staticmethod
    def macro_short(m, sym):
        p = m.get("params", {}).get(sym)
        if isinstance(p, dict) and p.get("short"):
            return str(p["short"]).upper()
        return short_label(MacroOsc.macro(m, sym))

    def bank_of(self, v, default=0):
        return next((i for i, (_, r) in enumerate(self.banks()) if int(round(v)) in r), default)

    def resolve(self, processor):
        zctrls = super().resolve(processor)
        z = zctrls.get("model")
        if z is not None:       # open on the bank of the model in use (quietly: before the first build)
            self.__dict__.setdefault("_zw_state", {})["bank"] = self.bank_of(getattr(z, "value", 8))
        return zctrls

    @zw.on_change("model")
    def _follow(self, sym, value):
        b = self.bank_of(value, self.bank)
        if b != self.bank:
            self.bank = b

    def _choose(self, v):
        return lambda: self.set("model", v)

    def build(self):
        tabs = zw.TabBar(["1 MODEL", "2 MOD"], bind="page", weight=14)
        head = zw.Row(zw.Label(["AMY ", ("MACRO OSC", "select")], weight=14), zw.NativeButton("Z", weight=4),
                      zw.LearnButton(weight=7), zw.OptionsButton(weight=5), zw.Spacer(weight=3), tabs, weight=1)
        meters = [zw.Meter("mon_out_l", lo=-60, hi=6, label="OUT", weight=0.45),
                  zw.Meter("mon_out_r", lo=-60, hi=6, label=" ", weight=0.45)]
        if self.page == 1:
            return zw.Column(head, zw.Row(
                zw.Section("MODULATION", zw.Fader("fm_amount", label="FM", fmt=zw.fixed(2, signed=True)),
                           zw.Fader("timbre_mod", label="TIMBRE MOD", fmt=zw.fixed(2, signed=True)),
                           zw.Fader("morph_mod", label="MORPH MOD", fmt=zw.fixed(2, signed=True)), weight=6),
                zw.Section("SETUP", zw.Selector("env_mode", label="ENVELOPE", cols=3),
                           zw.Stepper("bend_range", label="BEND RANGE", fmt=lambda v, z: "%d st" % v),
                           cols=1, weight=4),
                *meters, weight=9))
        cur = int(round(self.value("model", 8)))
        m = self.model(cur)
        banks = self.banks()
        names, rng = banks[min(self.bank, len(banks) - 1)]
        buttons = [zw.Button(self.model(v).get("short") or str(v), on=lambda v=v: int(round(self.value("model"))) == v,
                             accent="active", on_tap=self._choose(v)) for v in rng]
        browser = zw.Column(zw.TabBar([b for b, _ in banks], bind="bank", weight=1),
                            zw.Grid(*buttons, cols=4, weight=2.4), weight=11)
        macros = [zw.Fader(s, label=self.macro_short(m, s), fmt=zw.percent) for s in MACROS]
        stepper = zw.Stepper("model", label="MODEL", fmt=lambda v, z: self.model(v)["short"], wrap=True,
                             orientation="vertical")
        return zw.Column(
            head,
            zw.Row(browser, zw.Canvas(self.info, fps=15, weight=8), *meters, weight=5),
            zw.Row(zw.Section("MODEL", *macros, stepper, weight=6),
                   zw.Section("VOICE", zw.Fader("coarse", label="COARSE", fmt=lambda v, z: "%+.1f st" % v),
                              zw.Fader("decay", label="DECAY", fmt=zw.percent),
                              zw.Fader("lpg_color", label="LPG COLOR", fmt=zw.percent),
                              zw.Fader("level", label="LEVEL", fmt=zw.percent), weight=5), weight=5))

    def info(self, g, node):
        _, _, w, h = node.rect
        cur = int(round(self.value("model", 8)))
        act = int(round(self.monitor("mon_model_active", cur)))
        m = self.model(cur)
        g.rect(0, 0, w, h, role="panel", outline="panel_line")
        px = 12 * g.scale
        x, y = 6 * g.scale, 5 * g.scale

        def cols(size):         # characters per line (Audiowide: ~0.62 em wide)
            return max(8, int((w - 2 * x) / (px * size * 0.62)))

        g.text(x, y, m["name"], role="select", size=1.1, anchor="nw", bold=True)
        y += px * 1.5
        if act == cur:
            g.text(x, y, "ACTIVE", role="active", size=0.8, anchor="nw", bold=True)
        else:
            g.text(x, y, "SWITCHING... (playing %s)" % self.model(act)["short"], role="warning", size=0.8,
                   anchor="nw", bold=True)
        y += px * 1.3
        for line in wrap(m.get("desc", ""), cols(0.9))[:3]:
            g.text(x, y, line, role="text", size=0.9, anchor="nw")
            y += px * 1.1
        y += px * 0.4
        for s in MACROS:
            g.text(x, y, s.upper(), role="text_off", size=0.7, anchor="nw", bold=True)
            y += px * 0.85
            for line in wrap(self.macro(m, s), cols(0.85))[:2]:
                g.text(x + px * 0.6, y, line, role="text", size=0.85, anchor="nw")
                y += px * 1.0
            y += px * 0.2


zynthian_widget_macro_osc = zw.export(MacroOsc)
