# uniwidgets: one widget definition for zynthian's Tk and Qt UIs (design)

State: phases 1-5 implemented as 0.1 (2026-11-27): the core, both backends, KR-106 and
eDrumSynth as declarations in both UIs, the escape hatch with Eka Q-4 as an example, uw-check and
the two skills. The library is **`uniwidgets`** (imported as `zw`); the decisions are in
section 11. Usage: README.md and docs/api.md.

Evidence it is built on:
- the shim and the manual ports in this repository (README);
- an analysis of the existing third-party widgets: dmtry3's 33 UI Synths widgets share the same
  15-20 copied methods; a "description + kit" idea; measurements of manual ports vs the shim;
- the KR-106 and eDrumSynth ports. Both are generic components (Fader, Selector, TouchButton,
  Section, TabBar) plus data tables. The model code is mostly the same binding logic written
  twice (`_page_items`, `compute`, `_bind_knobs`, `zynpot`, `cuia`).

## 1. Goals and non-goals

**Goals**
- **One definition, both UIs.** A widget file runs in Tk zynthian (upstream) and in the Qt UI
  (the Qt Quick port), with the same function, gestures and layout.
- **Widget code never imports tkinter or Qt.** It imports only `uniwidgets`. The backend is
  chosen by the host UI at run time.
- **Binding logic written once**: controllers by symbol, encoder groups, pages, navigation,
  following the native page, value text, monitor polling. KR-106 and eDrumSynth each wrote
  about 250 lines of this by hand.
- **Theme-neutral**: colours are roles, so Qt themes (tk, classic, galactica, enterprise) and
  Tk's `zynthian_gui_config` palette both apply.
- **Cheap on the slow paths**: Tk on a Pi (canvas item updates, no redraw-all) and Qt's
  software renderer (few moving scene graph nodes).
- **Agents can write widgets** with the library (a skill), so that new widgets don't need
  hand-written Tk canvas code or a Qt port.

**Non-goals**
- Widgets with their own JACK client, shared memory or threads (Eka Pads/Tape/Roll). They stay
  Tk widgets on the shim, or use a later extension API (section 3.4).
- Bespoke visuals beyond the escape hatch, such as the DX7 algorithm diagram, a goniometer at
  60 fps or a granular cloud. A widget can draw them with the drawing API, but there are no
  ready-made components for them.
- Replacing zynthian's built-in widgets (envelope, filter, drawbar, waveform). They could be
  migrated later; that is not needed for this.
- Pixel-identical output in both UIs. The goal is the same layout, function and roles; fonts and
  antialiasing may differ.
- Reading dmtry3's widgets automatically. They have no licence, and their code is mostly
  drawing (section 1 of the analysis).

## 2. Architecture

```
widget file (declaration)          imports only uniwidgets
        │
uniwidgets.core   (no UI imports)  binding, groups, tabs, navigation, layout solver, gestures,
        │                          formatting, monitors, display lists, theme roles
   ┌────┴─────┐
uniwidgets.tk   uniwidgets.qt      backends: hosts + components (+ a painter for the hatch)
   │                 │
zynthian_gui_control  ChainControl (the shim's hook, widgetType "decl")
```

### 2.1 The UI-independent core

The core holds everything the KR-106 and eDrumSynth models and `ports/base.py` do today, with no
Qt objects in it:

| Concern | Core |
|---|---|
| **Binding** | `zw.Param("vcf_freq")` names an input controller by symbol and resolves it on `set_processor` (optionally by display name, as KR-106 does). A missing symbol gives a disabled control ("N/A"), never an exception. Reads go through `zctrl.value` and writes through `set_value` / `nudge`. Values are watched by comparison, like the grid model's `ValueWatcher`, not through `is_dirty`, which the control slots consume |
| **Kinds** | `zw.auto(sym)` picks the component from the zctrl: a toggle → Toggle, an enum with ≤4 options → segmented Selector, a larger enum → stepped Fader, anything else → Fader. This is the eDrumSynth `kind()` rule |
| **Encoder groups** | Each Section is a group of at most 4 controls by default (`group=` can override this). Touching a control selects its group. Then "the knobs follow the group": the host binds the four knobs (`set_zcontroller(i, zctrl)`, which exists in both UIs). `zynpot(i, d)` steps the non-continuous ones (selectors, toggles) |
| **Pages, voices, tabs** | Widget state (`zw.state(...)`, e.g. `tab`, `voice`). `build()` is called again when the state it read changes (dependency tracking, section 3.1) |
| **Navigation** | The arrows have defaults: up/down = tab, left/right = group (both configurable, e.g. up/down = voice). There is also Z / collapse to the native pages (the host's collapse) and **follow page**: when the user picks a native control page, the widget selects the tab and group that hold it (as the Tk widgets' `_follow_page` and Q-4 do) |
| **Formatting** | The value text comes from the zctrl (`get_value2label`, unit) unless a `fmt=` callable is given (KR-106's `slider_text`) |
| **Monitors** | Polled only when the declaration uses them (`zw.Meter(monitor=...)`, `self.monitor(sym)`), at `monitor_hz` (default 10). A widget without monitors skips `get_monitors_dict` (the KR-106 lesson) |
| **Gestures** | The core handles the semantic gestures for both UIs: tap, double tap (reset to default), long press, and the value changes they cause. Drags stay local in the backend: Qt's QML components move the fader / knob / handle at once and send only the resulting value (throttled, and on release), with no Python round trip per pointer move (that round trip made the shim's sliders lag); Tk is Python anyway, so its raw pointer events go through the core's hit testing on the solved layout (also used by the headless tests) (section 11, decision 6) |
| **Auditioning** | `zw.Pad(label, note=36)` / `self.note(note, vel)` sends through `lib_zyncore.ui_send_note_on` on the processor's channel, as eDrumSynth does. Both UIs have this path |
| **Help** | The bundle's `zyngui:help` page, unchanged. Both UIs show it |
| **Lifecycle** | `set_processor`, `show`, `hide`, `refresh` (the host's tick: Tk about 32 ms, Qt 50 ms), `resize`, `destroy`. `MULTI_INSTANCE` as today |
| **Layout solver** | Rows, columns, weights, minimum sizes and margins become rectangles in Python. Both backends place items at the same rectangles, so the layouts match and screenshots can be compared |

**How it plugs in.** No change to the widget selection: a declaration ships as a normal
`zynthian_widget_<name>.py` (section 4.1).
- **Tk:** `zw.export()` returns a `zynthian_widget_base` subclass (the Tk backend's
  `DeclHost`). `zynthian_gui_control.show_widget` creates it like any widget and forwards
  `zynpot_cb`, `switch`, `cuia_*` and `update()` → `refresh_gui()`.
- **Qt:** the hook in `zynqt/widget_shim.py` already gets every page whose widget has no Qt view.
  Before it loads a module with the tkinter stand-in, it checks for a declaration and, if there
  is one, creates `uniwidgets.qt.DeclView`. Otherwise the module goes to the shim as now. The
  view takes the same calls as the shim's view (refresh, knobs, switches, CUIAs, collapse,
  theme), so ChainControl needs no new code.

### 2.2 Components, two backends

| Component | What | Qt (QML, theme tokens) | Tk (canvas items) |
|---|---|---|---|
| `Fader` | vertical/horizontal; `steps=` for stepped | `Fader.qml` (exists) | rect track + rect fill + text ×2 |
| `Knob` | rotary, for dense pages | Shape arc | arc ×2 + text |
| `Selector` | segments / stepped list | `Selector.qml` (exists) | rect + text per option |
| `Stepper` | − / + around a value (fine tuning: a pattern, a track, a length); held: repeat; vertical: + / value / − with the sliders, full height | `Stepper.qml` (TouchButtons) | 2 buttons + rect + text |
| `Toggle`, `Button` | on/off, momentary, long press | `TouchButton.qml` (exists) | round rect + text |
| `Section` | titled frame with an accent, = encoder group | `Section.qml` (exists) | rect + title bar |
| `TabBar` | tabs/voices | `TabBar.qml` (exists) | rects + texts |
| `Meter` | level, GR, peak hold, from a monitor | `LevelMeter.qml` / `ValueBar.qml` (exist) | 1-2 rects |
| `Plot` | curve area with log-freq/dB or linear axes, grid lines, handles | `Polyline`, `GridLines`, `Handle` (exist) + hatch | lines + polyline items |
| `XY` | 2D pad on two params | `Handle` + Panel | rect + oval |
| `Pads`, `Steps` | pad / step grid (audition, toggles) | TouchButton row / `StepGrid.qml` | rects + texts |
| `Label`, `Value` | static text, live value text | Text | text item |
| `Row`, `Column`, `Grid`, `Stack`, `Spacer` | layout (weights, min size) | solved in core | solved in core |

- **Qt:** a generic `DeclView.qml` places the solved nodes with a Repeater and a
  `DelegateChooser` by component type. Values come from a list model with per-row
  `dataChanged`, not from one state map, so a moving fader dirties one delegate. The existing
  `ports/components/*.qml` and `PortTheme.qml` become the library's QML.
- **Tk:** each component creates its canvas items once per `build()` and keeps the item ids.
  `update(value)` calls `coords` / `itemconfigure` only when the value changed. A rebuild
  deletes the component's tag. Colours come from `zynthian_gui_config` (section 5).

### 2.3 The escape hatch: a drawing API

For visuals the components don't cover (an EQ curve, a transfer curve, a delay tap map, a
step-sequencer lane), a `Canvas` node (or a `Plot`'s `draw=`) gets a callback that draws into a
backend-neutral **display list**:

```python
g.line(x0, y0, x1, y1, role="grid", width=1, dash=(2, 2))
g.polyline(points, role="line", width=2)           # points flat or [(x, y)]
g.polygon(points, role="fill", outline=None)
g.rect(x, y, w, h, role="panel", radius=3)
g.arc(cx, cy, r, start, extent, role="accent", width=3)
g.ellipse(cx, cy, rx, ry, role="select")
g.text(x, y, "1k", role="label", size=0.8, anchor="n")
g.image("logo.png", x, y, w, h)                    # bundle-relative, cached
```

- Coordinates are pixels of the node, or axis units through `plot.map(...)` (log frequency, dB).
- The callback runs **only when its dependencies change** (the values and monitors it read,
  tracked as in `build()`, plus the size), and at most at `fps=` (default 15) for live data.
- **Tk:** the list is diffed against the last one by position (and an optional `key=`). Kept
  items get `coords` / `itemconfigure`, new ones are created, extra ones deleted. In steady
  state this means no `create_*` per frame.
- **Qt:** the list is painted by the shim's `Painter` (`qt/painter.py`) into one
  `QQuickPaintedItem`, which is already proven with 48 widgets. As an option, polylines and
  polygons can become one `Shape` (`PathMultiline`) per role, the cheaper path on the software
  renderer (Echo: 35 % → 11 %).

Later, a separate **extension API** (`zw.Extension`) could cover a widget's own data source (a
shared memory reader, a file) by a poll callback in the core, still without UI imports. It is
not part of v1.

## 3. The declaration API

A widget is a class derived from `zw.Widget` with class attributes for identity and tables, a
`build()` method that returns a node tree, and handlers. The module exports it for both UIs with
`zw.export`.

### 3.1 Rules
- `build(self)` returns the tree for the current state. It is called again when anything it read
  changes: `self.tab`, other `zw.state` fields, `self.value(sym)`. `build()` should be cheap and
  must not have side effects.
- Values are bound by symbol (`"vcf_freq"`). Live values never pass through `build()`: components
  read them themselves.
- Sizes are relative: `weight=` (share of the parent), `min=` (pixels at the reference size
  590×440, scaled with the area). Text sizes are fractions of the cell.
- Events: `on_tap=`, `on_long=`, `on_double=` on a node; `@zw.on_set(*syms)` intercepts a user
  change before it is written (return True: write it as well); `@zw.on_change(*syms)` runs after
  any change, also from MIDI or presets.
- State: `tab = zw.state(0)`. It is per instance and survives `set_processor` for the same
  processor. It is not saved in snapshots; the plugin's controllers are the persistent state.

### 3.2 Example: a KR-106-like synth (tables + components)

```python
# zynthian_widget_kr106.py
import uniwidgets as zw

API = (1, 0)
BAND = {"red": zw.Color("#c8342a"), "blue": zw.Color("#2f6fb0"), "white": zw.role("text_off")}
PAGES = {
    "SYNTH": [("LFO", "white", ["p3", "p4", "p32"]),
              ("DCO", "red",   ["p5", "p6", "p7", "p8", "p23", "p24", "p25", "p29", "p33"]),
              ("HPF", "white", ["p9"]),
              ("VCF", "blue",  ["p10", "p11", "p12", "p13", "p14", "p34"])],
    "ENV":   [("VCA", "white", ["p15", "p35"]), ("ENVELOPE", "red", ["p16", "p17", "p18", "p19", "p43"]),
              ("CHORUS", "blue", ["p26", "p27", "p28"]), ("MASTER", "white", ["p44", "p37"])],
    # PLAY, SET ...
}
GROUPS = {"p5": 1, "p6": 1, "p7": 1, "p8": 1, "p23": 2, "p24": 2, "p25": 2}   # DCO: 3 knob groups

class KR106(zw.Widget):
    title = "ULTRAMASTER KR-106"
    tab = zw.state(0)
    nav = zw.Nav(updown="tab", leftright="group")

    def build(self):
        sections = PAGES[list(PAGES)[self.tab]]
        return zw.Column(
            zw.Row(zw.Label(self.title, weight=4), zw.NativeButton("Z"),
                   zw.TabBar(list(PAGES), bind="tab", weight=6), weight=1),
            zw.Row(*(zw.Section(title, *(zw.auto(s, group=GROUPS.get(s)) for s in syms),
                                accent=BAND[band], weight=len(syms))
                     for title, band, syms in sections), weight=11))

    # CHORUS: OFF is exclusive, I and II independent
    @zw.on_set("p26", "p27", "p28")
    def chorus(self, sym, on):
        if sym == "p26" and on:
            self.set("p27", 0); self.set("p28", 0)
        elif sym != "p26":
            self.set("p26", 0 if (on or self.value("p27" if sym == "p28" else "p28")) else 1)
        return True          # let the library write `on` to sym

zynthian_widget_kr106 = zw.export(KR106)
```

Compared with today's port (model 256 + QML 152 + tables), the binding, layout and QML go away.
What is left is the tables and the chorus rule.

### 3.3 Example: an eDrumSynth-like drum view (voices, engine-dependent pages, pads)

```python
import uniwidgets as zw
from .tables import SLOTS, SOUND, MOD, GLOBAL, ENGINES   # plain data, no UI

API = (1, 0)

class EDrumSynth(zw.Widget):
    voice = zw.state(0)
    tab = zw.state(0)
    nav = zw.Nav(updown="voice", leftright="group")

    def build(self):
        prefix, _, _, pads = SLOTS[self.voice]
        engine = int(self.value(prefix + "_mix_engine"))      # read -> rebuild when it changes
        page = [SOUND, MOD, GLOBAL][self.tab]
        sections = [zw.Section(title, *(zw.auto(f"{prefix}_{suf}", label=lb)
                                        for suf, lb, engines in items if engine in engines))
                    for title, items in page]
        return zw.Column(
            zw.Row(zw.TabBar([s[1] for s in SLOTS], bind="voice",
                             sub=[ENGINES[int(self.value(p + "_mix_engine"))] for p, *_ in SLOTS]),
                   zw.Selector("master_midi_mode", options=["KIT", "MULTI"]),
                   zw.Toggle("master_lxr_cc", label="LXR CC"), zw.NativeButton("Z"), weight=1),
            zw.Pads([zw.Pad(lb, note=n) for lb, n in pads], weight=1),
            zw.TabBar(["SOUND", "MOD", "FX / MASTER"], bind="tab", weight=1),
            zw.Row(*[s for s in sections if s.children], weight=8))

zynthian_widget_edrumsynth = zw.export(EDrumSynth)
```

### 3.4 Example: an EQ with a custom curve (the escape hatch)

```python
import uniwidgets as zw
from .biquad import band_db                                # pure math

API = (1, 0)
BANDS = [zw.Color("#e0a030"), zw.Color("#40b0e0"), zw.Color("#a0e040"), zw.Color("#e05080")]

class Eq4(zw.Widget):
    band = zw.state(0)

    def build(self):
        plot = zw.Plot(x=zw.LogAxis(20, 20000), y=zw.Axis(-18, 18, grid=6),
                       draw=self.curve, fps=15, weight=3,
                       handles=[zw.Handle(x=f"b{i}_freq", y=f"b{i}_gain", color=c,
                                          on_double=zw.reset, on_tap=zw.select(self, band=i - 1))
                                for i, c in enumerate(BANDS, 1)])
        return zw.Column(plot,
                         zw.Row(*(zw.Section(f"B{i}", zw.auto(f"b{i}_freq"), zw.auto(f"b{i}_gain"),
                                             zw.auto(f"b{i}_q"), zw.auto(f"b{i}_type"), accent=c)
                                  for i, c in enumerate(BANDS, 1)),
                                zw.Meter(monitor="out_l"), zw.Meter(monitor="out_r"), weight=2))

    def curve(self, g, plot):
        fs = plot.x.samples(128)
        total = [0.0] * len(fs)
        for i in range(4):
            db = [band_db(self.values(f"b{i+1}_freq", f"b{i+1}_gain", f"b{i+1}_q", f"b{i+1}_type"), f)
                  for f in fs]
            total = [a + b for a, b in zip(total, db)]
            if i == self.band:
                g.polyline(plot.map(fs, db), color=BANDS[i], width=1)
        g.polygon(plot.map_fill(fs, total, base=0), role="fill")
        g.polyline(plot.map(fs, total), role="line", width=2)
        spec = [self.monitor(f"spec{k}") for k in range(24)]      # live: capped at fps
        g.bars(plot.map_bins(spec), role="bar")

zynthian_widget_eq4 = zw.export(Eq4)
```

## 4. Packaging and discovery

### 4.1 The bundle
A declaration is shipped as an ordinary `zyngui:widget` extension bundle, so **both UIs find it
with today's code** (`zynthian_lv2.get_plugin_zyngui_widget`, `custom_gui_fpath`):

```turtle
<https://kayrock.org/kr106> ui:ui <http://zynthian.org/plugins/zyngui/user/kr106#kr106> .
<http://zynthian.org/plugins/zyngui/user/kr106#kr106>
    a zyngui:widget ;
    ui:binary <zynthian_widget_kr106.py> ;
    zyngui:apiVersion 1 ;                    # the Tk module contract, unchanged
    zyngui:help <zynthian_widget_kr106.html> .
```

- On Tk, the module is a normal widget module: `zynthian_widget_kr106` is the class that
  `zw.export` returned. The Tk backend is imported lazily, so importing the module doesn't load
  tkinter.
- On Qt, the hook imports the module, sees that `zynthian_widget_kr106.__zw_decl__` is set, and
  renders it natively. Without the library or without the hook, the Qt UI keeps today's
  behaviour (shim or note).
- Optional, later: a `zyngui:declaration` property in the zyngui ontology. That would let
  tooling recognise declarations without importing them.

### 4.2 Installing the library
| Option | + | − |
|---|---|---|
| **A. A separate package** (`uniwidgets`: Debian package / zynthian-sys install step on ZynthianOS, a package of the Qt image) | one copy, updated independently; zynthian-ui unchanged | another dependency for widget packages |
| **B. In zynthian-ui** (`zyngui/zw/` or a top-level package) | always present; versioned with the UI | needs upstream acceptance first |
| **C. Vendored in each bundle** | no dependency | version skew (the first import wins in a process), duplicated code |

Proposal: **A now, B as the goal** once upstream agrees. No C: if the library is missing, `zw.export`
fails with a clear log line ("needs uniwidgets ≥ 1.0") and the widget shows zynthian's
"can't show" note. A widget package in zynthian-packages names the library in its description
until the catalog can express dependencies.

### 4.3 Versioning
- The declaration states `API = (major, minor)`. The library accepts the same major with a minor
  ≤ its own, and refuses anything else with a log line.
- Within a major version, changes are additive only: new components, new keyword arguments with
  defaults.
- `zyngui:apiVersion` stays 1 (it versions the Tk module contract, which `export` fulfils).

### 4.4 The shim and the ports
- **The shim stays** as the fallback for every legacy Tk widget (dmtry3, Eka, upstream
  bundles). Declarations bypass it.
- **The manual ports become reference implementations, then declarations.** KR-106 and
  eDrumSynth migrate first (phase 3). The Eka ports (Press, Q-4, Echo) migrate once Plot and
  the hatch are there. Until then they stay in the `ports/` registry, which wins over a
  declaration for the same URI.
- `ports/components/*.qml` and `PortTheme.qml` move into `uniwidgets/qt/qml/`.

## 5. Theming

- Declarations use **roles**, not colours: `background`, `panel`, `panel_line`, `text`,
  `text_off`, `label`, `accent`, `select`, `select_text`, `frame_active`, `button`, `on_text`,
  `line`, `fill`, `bar`, `grid`, `zero`, `meter_low`, `meter_high`, `bypass`. These are the
  `PortTheme.qml` tokens. Semantic roles (API 0.2: `mute`, `solo`, `active`, `warning`, `alert`,
  `play`, `record`, `value`, `group_1` .. `group_6`) name what a control means; the state roles
  draw a switch neutral while off (api.md, Roles). Fonts: `font` (title/brand) and `text_font`; `caps`, `radius` and
  `pill` come from the theme.
- **Qt:** roles map 1:1 to `PortTheme` (from zynthian-ui's `Theme`), so every theme applies.
- **Tk:** a fixed table maps roles to `zynthian_gui_config` (`color_bg`, `color_panel_bg`,
  `color_panel_tx`, `color_on`, `color_off`, `color_hl`, `color_tx`, `color_tx_off`,
  `color_warn`, ...) and `font_family`. Roles that Tk lacks get derived shades.
- **Allowed exception:** colours that carry meaning (KR-106 bands, EQ bands, Echo modes) are
  `zw.Color("#rrggbb")`. They are kept in every theme. A colour can be marked `contrast=True` so
  that its text picks black or white.

## 6. Performance

- **Bind to changes, not ticks.** Each host tick runs one comparison pass over the shown
  controls (as `ValueWatcher`). Only changed components update: one `dataChanged` row (Qt), a
  `coords` / `itemconfigure` (Tk).
- **Rebuilds are rare**: a new tab, voice or engine. They are measured, with a budget of under
  30 ms on a Pi 4 for a 60-control page.
- **Live visuals** have a frame cap (`fps=`, default 15). Monitors are polled at `monitor_hz`,
  and only while they are used.
- **Software renderer** (section 11): few moving nodes. A meter is one rect, curves are one
  Shape per role or one painted item, and static chrome is never repainted. Example: Echo's
  ribbon cost 35 % as 96 Rectangles and 11 % as one Shape.
- **Tk:** no `delete("all")` per frame, which the dmtry3 widgets do. The hatch's diff keeps
  item counts stable, and text widths are measured once per size.
- **Stats:** the core times build, update and draw per widget, as the shim's `Stats`
  (`ZYNTHIAN_QT_TK_STATS`). The harness reports the same numbers.

## 7. Agent skills

### 7.1 `uniwidgets-widget` (authors)
"Make a zynthian widget for plugin X with uniwidgets." It lives in this repository under
`.claude/skills/uniwidgets-widget/` (later in the library's repository). It is installed by
linking it to `~/.claude/skills/`, the same way as upstream's skill.

1. **Reads** the plugin's TTL (`lv2_ports.py`, reused from upstream's skill): symbols, ranges,
   enums, units, port groups, designations, output ports (monitors). It also reads the
   plugin's README or manual, if there is one, for the sections.
2. **Proposes** the tabs, sections (= encoder groups of ≤4) and visual one topic at a time, in a
   `SPEC.md`, as upstream's skill does (small decisions, defaults the user can accept).
3. **Generates** the bundle: manifest, `zynthian_widget_<name>.py` (tables + `build()`) and the
   help page. It uses a component first and the hatch only for visuals that are not covered.
4. **Checks** with `uw-check <bundle>`:
   - every symbol exists in the TTL;
   - every port is shown or deliberately left out;
   - groups have ≤4 controls;
   - no tkinter/Qt imports, no colours other than roles and `zw.Color`;
   - the headless harness renders both backends at 800×480 and 1280×800 (screenshots side by
     side);
   - a scripted tap/drag/knob pass;
   - update and draw times.
5. **Tests on a device** with upstream's `zyn_device.sh` and the zynthian-operator skill.

**Compared with upstream's `zynthian-lv2-plugin` skill** (zynthian-ui `.claude/skills/`, case B,
`new_widget.py`): upstream's skill generates a Tk widget, by default a bar per output port, and
then edits hand-written canvas code. That code runs only on Tk, and every widget re-implements
binding and layout. The new skill keeps upstream's conversation method, its port reader, its
bundle and package layout (`<name>.zyngui.lv2`, `package/`) and its device tools. Only the
widget code differs. Ideally it becomes **an option of upstream's skill** ("widget style:
Tk canvas | uniwidgets") rather than a competitor (section 10).

### 7.2 `uniwidgets-migrate` (porting existing Tk widgets)
Input: an existing Tk widget module. The skill:
- extracts its tables (pages, groups, labels, enums) and its gestures;
- maps its `_draw*` methods to components where they match (faders, pills, tabs, meters) and the
  rest to hatch callbacks;
- runs the old widget on the shim next to the new declaration in the harness and compares them
  (layout overlap, the same controls reachable, the same knob bindings).

It is used for widgets whose licence allows it: Eka (GPL-3.0-or-later), KR-106. dmtry3's UI
Synths only with the author's agreement and a licence.

## 8. Testing

- **Headless harness** (`uniwidgets.testing`, pytest, no display):
  - a fake processor built from a TTL or a port map, as in `tests/fakes.py`;
  - the core runs against a **recording backend**: the solved layout, node values and display
    lists as data, for unit tests of binding, groups, navigation and gestures;
  - the **Tk backend** draws into the shim's recording canvas (`canvas.ItemStore`, the tkinter
    stand-in), so it needs no X server, and item counts per update can be checked;
  - the **Qt backend** runs offscreen (`QT_QPA_PLATFORM=offscreen`, as `test_ports_qt.py`);
  - screenshots of both are written for review, with a diff only between runs of the same
    backend (regressions), not between the two backends.
- **zynthian-ui integration** (in the QEMU VMs, as usual):
  - Tk: `show_widget` creates the exported class from a bundle;
  - Qt: the hook picks `DeclView` and the ports/shim precedence holds;
  - knobs follow the group in both;
  - screenshots of the Tk and the Qt VM (`tools/vm/`) side by side.

## 9. Migration plan

| Phase | Work | Size |
|---|---|---|
| 1 | **Extract the core** from `ports/base.py` and the KR-106/eDrumSynth models: binding, groups, navigation, follow page, monitors, gestures, the layout solver, the recording backend and its tests | 4-5 days |
| 2 | **Qt backend** on the existing QML components (`DeclView`, list model, hook detection), then the **Tk backend** for Fader, Selector, Toggle/Button, Section, TabBar, Meter, Label/Value, Pads | 3 days Qt, 5-6 days Tk |
| 3 | **KR-106 and eDrumSynth as declarations**, in both UIs. Compare with the ports and Tk zynthian, measure on the Duet and the Pi 4, then retire the two ports | 3 days |
| 4 | **Escape hatch + Plot/XY/Knob**: display list, Tk diffing, Qt painter/Shape. Then Eka Q-4 or Echo as the test case | 5 days |
| 5 | **Skills and docs**: `uniwidgets-widget` with `uw-check`, `uniwidgets-migrate`, an API reference, a guide with the three examples | 4 days |
| 6 | **Talk to upstream and the authors**: jofemodo (the library in zynthian-ui or zynthian-sys, the skill option), Nicolaz71 (KR-106 as a declaration upstream), dmtry3 (a licence; a declaration-based template instead of `GEMINI.md`) | ongoing; start after phase 3, with screenshots of both UIs |

That is about 5-6 weeks of focused work up to phase 5. Phase 6 could start earlier with this
document, if feedback is wanted before building.

## 10. Risks and open questions

- **Upstream acceptance.** Tk zynthian runs the widgets only if the library is installed there.
  Without upstream, declarations reach Tk users only through a separate package. Ask jofemodo
  early: library in zynthian-ui or a package, and the skill as an option of upstream's skill.
- **API stability.** A v1 that has to be kept. To limit the risk, freeze it only after phase 4
  (three or four real widgets, including one with the hatch), and mark it `0.x` until then.
- **Expressiveness.** The dmtry3 style (dense pills, custom boxes) may not fit the components.
  The hatch covers it at the cost of more code. Is a "theme pack" for that look wanted, or only
  zynthian's themes?
- **Behaviour differences.** Encoder binding through `set_zcontroller` must behave the same in
  both UIs (the native page list, MIDI learn). Collapse/Z on Tk needs a small, defined host
  behaviour: hide the widget and show the page list.
- **Licensing.** Decided: GPL-3.0-or-later for the library (decision 2).
- **Naming.** Decided: the repository and the package are `uniwidgets` (decision 3).
- **Gesture recogniser on Qt.** Decided (section 11, decision 6): drags stay in QML, only the
  resulting value goes to the core; the core handles tap, long press, double tap and the value
  changes.

## 11. Decisions (2026-11-27) and how they were implemented

1. **A separate package first**, not in zynthian-ui (it may move there later; option A of 4.2).
   The skill may later be offered as an option of upstream's `zynthian-lv2-plugin` skill, not now.
2. **Licence: GPL-3.0-or-later**, as zynthian; per-file attributions kept. The eDrumSynth
   declaration is GPL-3.0-only, like mdt-lv2. Generated widgets default to GPL-3.0-or-later.
3. **The name is zynwidgets** (import `zw`; renamed uniwidgets later, decision 8). The repository
   was renamed; one package holds the library (`zynwidgets`, `zynwidgets.core`, `.tk`, `.qt`), the
   shim (`zynwidgets.shim`, formerly `zynthian_widgets_qt`) and the Eka ports (`zynwidgets.ports`).
   zynthian-ui's hook loads `zynwidgets.hook` (the old `zynthian_widgets_qt.qt.hook` as a
   fallback); the setting stays `ZYNTHIAN_QT_WIDGET_SHIM`. `tools/deploy.sh` installs to
   `~/.local/share/zynwidgets` and `-x` removes the old `~/.local/share/zynthian-widgets-qt` and its
   setting.
4. **0.x until phase 4 is done** and reviewed: `API = (0, 1)`.
5. **Theming options** (e.g. a pack for dmtry3's dense look): later, not now.
6. **Qt gestures stay in QML**: drags are local, only the resulting value goes to the Python core
   (throttled to 40 ms, and on release); the core handles semantic gestures and value changes.
7. **No upstream or author contact yet** ("have it work first"): phase 6 is skipped for now.
8. **Renamed uniwidgets** (2026-12-09): one declaration serves several UIs, not only zynthian's
   (zynthian's Tk and Qt UIs, the standalone runner, the AMYX app). The repository and the package
   are renamed; declarations keep `import uniwidgets as zw` (the `zw` alias stays, less churn), the
   QML modules are `UniWidgets` and `UniWidgets.Standalone`, the variables `UW_*`. The old names
   stayed for a transition (an alias package, the old QML modules, `ZW_*`, `tools/zw-check`) and
   were removed on 2026-12-11, before the first release.

Implementation notes (where the result differs from sections 2-9):
- The declaration's Qt view reuses the shim's view as the host (a declaration is shown like a
  manual port: `DeclModel` + `DeclView.qml`), so zynthian-ui's hook needed no new calls.
- Display lists use one diff (`core.draw.CanvasDiff`) for both backends: onto the real Tk canvas,
  and onto the shim's recording canvas that the shim's painter paints on Qt.
- Tk collapse (Z): `hide_widgets()` and the native controllers enabled; the next page shown
  brings the widget back.
- Tk draws a knob's controller only while `zctrl.is_dirty`: the core marks the zctrls it binds.
- Eka Q-4 as a declaration lives in `examples/` (not installed): the Qt UI's manual Eka ports stay
  for now and win over a declaration for the same URI.
- uw-check knows a class' `optional` (symbols a plugin version may lack) and `left_out` (input
  ports not shown, glob patterns).
- `Steps` (a step grid: masks, playheads, flashes, selection, intensity; tap / long press per
  cell) and `zw.pulse` (trigger ports' 1/0 edges from the tick) are in, with `@zw.on_monitor`;
  eDrumSynth's SEQ page uses them. Qt: static cells whose colours bind to the state, one moving
  playhead item per row; Tk: items created once, only changed cells reconfigured.
- A section's layout (2026-12-03): the sliders get about half the widget's height, and never
  less because of switches below them ("don't cramp the sliders to a 1/4 screen height"). Where
  the switches fit in a band below with the sliders keeping `SLIDER_MIN_FRACTION` (0.4) of the
  widget area's height (sections over most of the height, KR-106), they go below as before
  (`BELOW_SPLIT` 0.62 of the body, 0.5 with more than four switches); otherwise (half-height
  sections: bazz_voice, eDrumSynth, the EQs) the sliders take the body's full height and the
  switches stand in columns beside them: about 1.4 slider widths each (`layout.SWITCH_COL`), one
  column up to four switches, more while a cell would get shorter than `SWITCH_MIN_H` (34
  reference pixels); a selector takes one cell per segment row (the runtime gives the solver each
  selector's segment count), vertical unless the declaration sets `cols`. The solver passes the
  widget area's height down to the sections. `switches="below"|"right"|"left"` overrides the
  choice; `split` is the sliders' share of the height (below) or of the width (beside). For any
  other order (a slider after the switches) the section takes a `Row` of its controls.
- Not done yet: a `zyngui:declaration` ontology property, measurements on
  the Duet and the Pi 4 (budget in section 6), a Shape path for Qt display lists, and the Eka Q-4
  declaration in a VM (the Eka plugins aren't packaged for the Qt image).

