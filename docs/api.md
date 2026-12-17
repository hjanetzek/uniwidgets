# uniwidgets API (0.9, `API = (0, 9)`)

A declaration is one Python file in a `zyngui:widget` bundle. It runs as a Tk widget in zynthian's
Tk UI and is drawn natively (QML) by the Qt UI. Until the API is frozen (after the design's phase
4 review) it stays at 0.x: a declaration states `API = (0, 1)`, the library accepts the same major
and a minor up to its own. 0.2 added the semantic colour roles (Roles below): a declaration that
uses them states `API = (0, 2)`. 0.3 added `zw.ModelWidget` (below), 0.4 the per-instance
`self.sample_rate()` / `self.plugin_file()`, 0.5 `zw.Fader(..., marks=)` (scale-point marks, below), 0.6 the
device panel nodes (`zw.Free` / `zw.Place`, `zw.Momentary`, `zw.Led`, `zw.Encoder`, `zw.Image`), the latches and
`self.plugin_pid()` (below), 0.7 the class attribute `sidebar` (no controller column). `sidebar` is only a
wish older libraries and zynthians ignore: a declaration may set it without stating `API = (0, 7)`.
0.8 added what a widget needs for data that isn't in LV2 ports (a plugin's shared memory): the
`tick` hook, `self.invalidate()` / `zw.Canvas(gen=)`, virtual controllers (`zw.Virtual`), coordinate
touches (`on_touch=`), `zw.DisplayList` and the drawing additions ([API 0.8](#data-sources-api-08) below).
0.9 added the palette roles `palette_white` .. `palette_purple`, `palette_background` and
`zw.palette_color(hex)` ([Palette roles](#palette-roles-api-09) below), and `zw.DisplayList`'s default
palette now maps the named colours to them (0.8: to `text`, `alert`, `warning`, `select`,
`active`, `group_5`). A declaration that names the roles states `API = (0, 9)`, or checks
`"palette_green" in zw.ROLES` to run on 0.8 too (a role an older library doesn't know is a
`ValueError` there).
Outside zynthian a declaration runs on `uniwidgets.standalone` against a parameter model:
[standalone.md](standalone.md). The library is imported as `zw` by convention (from its
former name, zynwidgets).

```python
# zynthian_widget_mysynth.py
import uniwidgets as zw

API = (0, 1)

class MySynth(zw.Widget):
    title = "MY SYNTH"
    tab = zw.state(0)
    nav = zw.Nav(updown="tab", leftright="group")

    def build(self):
        page = [("OSC", ["osc_wave", "osc_tune"]), ("VCF", ["cutoff", "reso", "env"])] if self.tab == 0 \
            else [("ENV", ["attack", "decay", "sustain", "release"])]
        return zw.Column(
            zw.Row(zw.Label(["MY ", ("SYNTH", "select")], weight=4), zw.NativeButton("Z"),
                   zw.TabBar(["1 SOUND", "2 ENV"], bind="tab", weight=5), weight=1),
            zw.Row(*(zw.Section(t, *(zw.auto(s) for s in syms)) for t, syms in page), weight=10))

zynthian_widget_mysynth = zw.export(MySynth)
```

## The widget class

| Attribute / method | |
|---|---|
| `title` | a name (not shown unless you put it in a `Label`) |
| `nav = zw.Nav(updown="tab", leftright="group", keep_group=())` | the arrows: a state field name (cycles it), `"group"` (the encoder groups) or `None`. A state change selects the first group of the new tree, except for the states in `keep_group` |
| `x = zw.state(default, count=None)` | per-instance state; setting it rebuilds the tree. `count`: values the arrows cycle through (default: the tabs of a `TabBar` bound to it) |
| `build(self)` | the node tree for the current state; called again when a state field or a value read with `self.value()` changes |
| `resolve(self, processor)` | symbol -> zctrl (default: `processor.controllers_dict`) |
| `note_chan(self)` | the MIDI channel of `self.note()` and pads (default: the processor's) |
| `monitor_hz` | how often monitors are read while used (default 10) |
| `margin` | pixels around the tree at the reference size (default 4) |
| `optional`, `left_out` | for uw-check: symbols that may be missing; input ports not shown (glob patterns) |
| `hide_on_select`, `multi_instance` | as zynthian's widgets (default True, True: one instance per processor) |
| `sidebar` | API 0.7: `False` asks zynthian's control screen to hide its controller column (the four controllers at the right) while the widget is shown, so the widget gets the full width; the knobs keep their controllers, `TOGGLE_SIDEBAR` still shows the column until the widget is left. Default True. Tk: the class's `SIDEBAR`; Qt: the shim view's `sidebar`. A zynthian without the option keeps the column (no error) |
| `cuia_<name>(self, params)`, `switch(self, i, t)` | handle a CUIA / switch yourself (return True) |
| `tick(self, now)`, `tick_hz` | API 0.8: called on every runtime tick (at most `tick_hz` times a second; None: every tick), below |

In the class: `self.value(sym, default)`, `self.values(*syms)`, `self.zctrl(sym)`, `self.set(sym, v)`,
`self.monitor(sym, default)`, `self.note(note, vel)`, `self.pulse(sym)`, `self.now()`, `self.collapse()`,
`self.group`, `self.select_group(i)`, `self.processor`; API 0.6: `self.plugin_pid()`, `self.latch_arm(on=None)`,
`self.latch_armed`, `self.latched()`, `self.unlatch(sym=None)`, and the hook `can_latch(self, sym) -> bool`.

The plugin host's process (API 0.6), for data a plugin shares outside its ports (a screen in a shared
memory file named by its pid): `self.plugin_pid()` is the processor's own `pid()` (uniwidgets.standalone:
the model's; `Lv2Model`: its jalv), else zynthian's `processor.engine.proc.pid`, else None.

Data shipped in the plugin's bundle (a model list, tables): `self.plugin_file(name, bundle=None)` (API 0.4)
returns its path or None: the instance's own file first (uniwidgets.standalone: the ParamModel's
`plugin_file`), else `zw.plugin_file(uri, name, bundle)`: a resolver set with `zw.set_file_resolver(f)`
(`f(uri, name) -> path or None`, process-wide), zynthian's lilv world when the host has loaded it,
else `<dir>/<bundle>` on the LV2 path (`LV2_PATH`, then the usual directories; `bundle` defaults to the
URI's last element + `.lv2`). Read it in the declaration and fall back when it is missing (AMYX
Macro Osc: `models.json`).

Plugins with selectable models whose macros mean something else per model (API 0.3): derive
`zw.ModelWidget` instead of `zw.Widget` and set `plugin_uri`, `bundle`, `macros` (symbols), `generic`
({sym: name}), `fallback_banks` ([(NAME, range)]), `default_model` (`model_sym = "model"`,
`active_sym = "mon_model_active"`). It reads `models.json` from the bundle (models with `bank`, `name`,
`short`, `desc`, `params` {macro: {"short", "text"}}; `banks` with `name`, `first`, `count`), keeps a
`bank` state on the model's bank, and gives `model_browser(cols, tabs=True)` (bank tabs + model
buttons, or with `tabs=False` every bank under its name), `macro_faders()` (labelled per model),
`model_stepper()` (vertical, wrapping), `draw_info` for a `Canvas` (name, ACTIVE / SWITCHING... from
the active-model monitor, description, macro meanings, then `info_lines(model)` -> [(text, role)]).
Helpers: `zw.load_models(uri, bundle)`, `zw.parse_models(data)`, `zw.short_label`, `zw.wrap_text`.
AMYX Macro Osc and Modal Res use it.

The sample rate the plugin runs at (for curves computed in the declaration, e.g. filter responses):
`self.sample_rate(default=48000.0)` (API 0.4): the instance's (uniwidgets.standalone: the
ParamModel's), else `zw.sample_rate(default)`: a rate set with `zw.set_sample_rate(r)`
(process-wide), else JACK's from zynthian, inside zynthian, else the default (tests).

Trigger ports (`pprops:trigger`: a plugin acts on a rising edge above 0.5 and needs a 0 before the
next 1): `self.pulse(sym)` writes 1 now and 0 one hold (60 ms) later, from the UI's tick, so the
plugin sees each value in a `run()`; a 0 first if the port was left high; pulses while one runs
queue behind it (one write per tick). `on_tap=zw.pulse("clear", ...)` does it from a node.

Events:

- `@zw.on_set(*syms)`: `f(self, sym, value)` before a user change (touch, knob) is written; return
  True to have the library write it too (the KR-106 chorus rule);
- `@zw.on_change(*syms)`: `f(self, sym, value)` after any change (MIDI, presets too);
- `@zw.on_state(*names)`: `f(self, name, value)` after a state field changed;
- `@zw.on_monitor(*syms)`: `f(self, sym, value)` after a monitor (output port) changed, as polled
  (`monitor_hz`), and once when first read: e.g. to copy a plugin's read back into its input;
- on nodes: `on_tap=`, `on_long=` (`long_ms=`), `on_double=`; callables without arguments, or
  `zw.reset` (the node's controllers back to their defaults), `zw.select(self, tab=2)` (set states).

## Layout

Sizes are relative: `weight=` (the share of the parent), `min=` (pixels at the reference size
590 x 440, zynthian's V5 widget area, scaled with the area). Gaps (`gap=`) and margins (`margin=`)
are reference pixels. The core solves the rectangles; both backends draw at the same ones.

| Node | |
|---|---|
| `Row(*children, gap=4)`, `Column(...)` | side by side / one below the other, by weight |
| `Grid(*children, cols=2)`, `Stack(*children)`, `Spacer(weight)` | |
| `Section(title, *controls, accent=None, title_role=None, split=None, cols=None, switches=None)` | a titled frame and its encoder group(s). The sliders (faders, knobs, meters, vertical steppers) stand side by side; the sliders get about half the widget's height. Where a band of switches (selectors, toggles, buttons, horizontal steppers) below them still leaves the sliders at least 0.4 of the widget area's height, the switches go in a grid below (the sliders take 0.62 of the body, 0.5 with more than four switches). Otherwise the sliders take the body's full height and the switches are stacked in columns beside them: a column about 1.4 slider widths wide, one column up to four switches, more while a cell would get shorter than about 34 reference pixels, each switch's height by its cells (a selector one per segment row, plus its label; leave `cols` off for vertical segments). `switches="below"`, `"right"` or `"left"` overrides the choice. `split`: the sliders' share of the body's **height** when the switches are below, of its **width** when they are beside. `cols`: the switch grid's columns (below) or the switch columns (beside); `"row"`: one per switch. A section of only switches lays them out in a grid (`cols`: its columns). A section with a `Row`/`Column`/`Grid` child stacks its children instead (use one when the order of sliders and switches matters, e.g. a slider after the switches). Without `accent` the band lights when its group is selected |

## Components

| Node | |
|---|---|
| `auto(sym, label=None, group=None, **kw)` | the component the controller's kind asks for: toggle -> `Toggle`, enum of 2-4 named options -> `Selector`, a larger enum -> stepped `Fader`, else `Fader` |
| `Fader(sym, label=None, fmt=None, steps=None, marks=None)` | label above, value text below; `fmt(value, zctrl) -> str` (`zw.percent`, `zw.fixed(digits, signed=False)`); `marks`: labelled marks on the travel (below) |
| `Knob(sym, label=None, fmt=None)` | a rotary control (vertical drag); in a cell at least 1.6 times as wide as high (a grid cell: Anton's pages) the label and value sit at the left, the arc at the right (anton-fixes) |
| `Selector(sym, options=None, values=None, label=None, cols=None)` | all options as segments |
| `Stepper(sym, label=None, fmt=None, step=None, wrap=False, repeat_ms=400, repeat_every=80, orientation="horizontal")` | a value to fine-tune (which pattern, a track, a length): − and + buttons around its text, label above. A tap steps once, holding a button repeats (after `repeat_ms`, every `repeat_every` ms); a tap on the text selects its group, whose knob steps it too. `step`: the increment (default: the enum's next value, 1 for an integer controller, 1/100 of the range otherwise); at the ends it clamps (the button dims), `wrap=True` wraps around. In a section it is a switch (below or beside the sliders; or put steppers in a `Row`). `orientation="vertical"`: + on top, the value in the middle, − below (the label above); in a section it stands with the sliders, as tall as the faders |
| `Toggle(sym, label=None)` | on/off on a controller |
| `Value(sym, fmt=None, role="text", size=0.6)` | the value as text |
| `Button(label, on=None, accent=None, on_tap=..., on_long=..., on_double=...)` | `on`: a callable -> lit |
| `Pad(label, note=60, vel=100)`, `Pads(*pads)` | audition pads (note on while pressed) |
| `TabBar(tabs, bind="tab", sub=None)` | tabs bound to a state field (or `on_tap=f(i)`) |
| `NativeButton("Z")` | collapses the widget to zynthian's own controller pages |
| `LearnButton("LEARN")` | MIDI learn mode: while lit, tapping a control starts MIDI learn for its controller (zynthian's chain MIDI learn); the control is framed and shows "??" until a CC binds it, and every control shows its binding (Qt; the Tk UI of upstream lacks the helper). Tap again or BACK to leave |
| `OptionsButton("OPT")` | options mode: while lit, tapping a control opens its controller options (as a long press on zynthian's control screen). It stays lit after the menu closes, until tapped again or BACK |
| `Header(*children)` | a row of the children plus Z, LEARN and OPT |
| `Label(text or spans, role="text", size=0.7, align="left")` | spans: `["ULTRAMASTER ", ("KR-106", "select")]` |
| `Meter(monitor, lo=-60, hi=0, label=None)` | a level from an output port |
| `XY(xsym, ysym, label=None)` | a 2D pad on two controllers |
| `Plot(x=Axis, y=Axis, draw=None, handles=[], fps=15)` | a curve area: axes in plugin units (`zw.Axis(lo, hi, grid=n or [values])`, `zw.LogAxis(lo, hi)`), grid lines, `zw.Handle(x=sym, y=sym, color, label, on_tap, on_double)` |
| `Canvas(draw, fps=15, gen=None, on_touch=None)` | a free drawing area; API 0.8: `gen`, `on_touch` (below) |
| `DisplayList(source, fps=30, palette=None, on_touch=None, fit="stretch", bg="panel", glyphs=False, long_ms=500)` | API 0.8: an "ED" display list (Anton's Lua widgets), below |
| `Free(ref_w, ref_h, *Place(child, x, y, w, h))` | children placed freely (API 0.6), below |
| `Image(source, fps=30, smooth=None, snap=0.08, label=None, bg="background")` | a buffer image, below |
| `Momentary(sym, label=None, sub=None, value=1, led=None, held=None, color="active", shape="rect", latch=True, long_latch=False, min_hold_ms=30, latch_max_ms=None, long_ms=450, face="button")` | a momentary key or button, below |
| `Led(source, color="active", shape="round", label=None)` | a light, below |
| `Encoder(sym, label=None, caption=None, turns=None, detent_px=8, wrap=True, deg_per_detent=15, face="button")` | an endless knob on a relative port, below |
| `Steps(rows, cols=16, ...)` | a step grid (below) |

### Scale-point marks on faders

A fader shows labelled marks on its travel: a short tick across the slot and the label centred on
it below the tick (above it where it would reach the value text), in `text_off` at the theme's
small label size, on a patch of the section's background; over the fill, under the cap (a cap on
the mark hides it; the value text then says what it is). A mark at the end of the travel stays
visible: the label sits between the travel's end and the value text.

- `zw.Fader(sym, marks=[(value, label), ...])` (API 0.5): these marks; `marks=False`: none.
- Default (`marks=None`): the plugin's LV2 scale point, **only on a continuous control** with a
  **single** point: not a toggle, not an enumeration, not a stepped fader (`steps=`, an enum), and
  not a port with two or more points, which zynthian makes a selector of just those points (its
  options already show them). bazz_voice: "Gate" on `vca_env`, "Off" on `level`.
- Marks outside the controller's range are not drawn (uw-check warns about explicit ones). The
  position is the fader's own mapping: linear, or for a logarithmic controller (`is_logarithmic`,
  `pprops:logarithmic`) zynthian's taper `f = log10(1 + 9 (v - min) / (max - min))`, which faders,
  knobs and XY pads use since 0.5 (as zynthian's control screen and nudges).
- Where the points come from: inside zynthian its zctrls don't carry a single scale point (the
  jalv engine drops it), so they come from zynthian's LV2 port description of the processor's
  plugin (`zyngine.zynthian_lv2.plugin_ports_cache` / `get_plugin_ports(engine.plugin_url)`: its
  `scale_points`, `is_toggled`, `is_enumeration`), read through `sys.modules` without importing
  zynthian. In `uniwidgets.standalone` and the test harness the zctrl carries them
  (`scale_points`, `is_enumeration`, from the PortInfo / TTL). `uniwidgets.core.marks` has the rule.

### Steps

```python
zw.Steps([zw.StepRow("BD", mask="out_grid_bd", pos="out_pos_bd"), ...], cols=16,
         flash="out_flash", dimmed="out_mutes", selected=lambda: (self.value("track"), self.value("step")),
         offset=lambda: 16 * self.value("page"), intensity=[f"out_vel{i}" for i in range(1, 17)],
         intensity_row=lambda: self.value("track"), on_tap=self.tap, on_long=self.pick, long_ms=450)
```

Rows x cols cells. A *source* is a monitor symbol (an output port), a callable -> value, or a
constant. Per row (`StepRow(label, mask, pos, length=None)`): `mask` bit c = column c on; `pos` the row's
playing step (-1 none), shown at `pos - offset` when on the grid (`offset`: the first column's
step, e.g. the page x 16); `length` the row's steps (the cells from step `length` on are drawn
darker, as outside; None or < 0: all inside). For the grid: `flash` and `dimmed` bit masks (bit r = row r: lit
label, dim row), `selected` -> (row, col) or None (framed), `intensity`: cols sources in
0..`intensity_max` (127) shading the on cells of `intensity_row` (default the selected row),
`labels=True` (a label column), `beat=4` (a wider gap, alternating shades). `on_tap(row, col)`
fires on press, or with `on_long(row, col)` on release unless the long press fired. A sequencer
maps the tap to its own ports, e.g. select + pulse the step button:

```python
def tap(self, row, col):
    self.set("track", row); self.set("step", col); self.pulse(f"button{col + 1}")
```

Qt draws it as static cells whose colours bind to the state, one moving playhead item per row;
Tk creates its items once and updates only the cells whose colour changed.

While LEARN or OPT is lit (only one at a time), taps don't change values and drags don't move
anything; the tapped control's group is selected so its knob slot is the one learned / shown.

Every control binds by symbol and has `label=`, `accent=` (default: its section's accent, else
`"select"`), `group=` (an encoder group key inside its section; default: in fours).

### Device panels (API 0.6)

For an instrument's own panel (a hardware unit emulated with its screen, keys, buttons, knobs and
lights) rather than a parameter page:

- **`zw.Free(ref_w, ref_h, zw.Place(child, x, y, w, h), ...)`**: each child at its rectangle in the
  container's reference units, scaled uniformly and centred (letterboxed). The section rule (sliders
  about half the widget's height, switches below or beside) is for parameter pages; a panel keeps
  the unit's topology. A `Free` is a scope of encoder groups like a `Section`: its bound controls
  (`Encoder`, `Knob`, ...) form groups by their `group=` key, else in fours. uw-check reports
  overlapping interactive children (error; a backdrop under them is fine) and interactive controls under 34 reference pixels (warning).
- **`zw.Momentary(sym, ...)`**: writes `value` (or `value()`, e.g. a velocity) while a finger holds
  it and 0 when it lets go; each finger presses its own (Qt multitouch: several keys, a button held
  while keys play). A press shorter than `min_hold_ms` is held that long, so the plugin sees it in a
  `run()`. Latches: any press while the widget's latch is armed (`self.latch_arm()`), and with
  `long_latch=True` a long press (`long_ms`), keeps it held until it is tapped again (without
  `long_latch` a hold of any length stays a plain hold: a firmware's own hold gestures); `latch_max_ms` lets go after that long;
  `can_latch(self, sym)` may refuse (a guard against destructive holds); BACK, hiding the widget and
  `self.unlatch()` let go of all. `color` and `accent` may also be sources (callables -> a role or `'#rrggbb'`, read
  every tick as `led` is): a firmware's own pad colours change without a rebuild (anton-fixes). `@zw.on_set(sym)` sees every press (value) and release (0) and may
  refuse it, like any user change. `led`: a source 0..255 drawn as the light in `color` (the cap
  tinted; `shape="pill"`: a bar in a key's capsule), with a glow from 176 (`zw.led_alpha(level)`:
  the ramp OFF 0, FAINT 12 -> 0.2, DIM 40 -> 0.38, MID 96 -> 0.62, LIT 255 -> 1). `held`: a source,
  true while something else holds it (drawn pressed: an echo of MIDI-held keys). `label` / `sub` may
  be callables (the firmware's own names). Drawn pressed with a bright frame; latched with an amber
  one (`warning`).
- **`zw.Led(source, color, shape)`**: a light alone (the same ramp).
- **`zw.Encoder(sym, ...)`**: an endless knob on a *relative* port (a change of the value = that many
  detents). A vertical drag turns it a detent every `detent_px` reference pixels; the encoder group's
  knob a detent per step. The written value wraps inside the port's range (`wrap=True`), so it turns
  without end; the plugin reads the change wrap-aware (`((v - last + 64) mod 128) - 64` for 0..127).
  The pointer turns by `turns` (a source of detents, e.g. what the plugin counted) or by what the
  widget gave; `caption`: a second line (a callable: what the knob controls now).
- **`zw.Image(source, ...)`**: `source() -> (data, w, h, seq)` or None, `data` RGB888 bytes. Polled
  up to `fps` times a second (Qt: a timer of the model's at that rate, not the 50 ms tick; Tk: the
  32 ms refresh), redrawn only when `seq` moved. Centred with its aspect kept, at an integer scale
  (nearest: pixel art stays sharp) when one is within `snap` of the fitting scale, else smooth
  (`smooth=True` / `False` forces it; `layout.image_geom`). Qt: one `QQuickPaintedItem` per image
  holding a `QImage` (only it repaints); Tk: a `PhotoImage` filled from PPM data (no PIL), zoomed by
  Tk's `copy -zoom`, a smooth scale through PIL when it is installed. `label` shows while there is
  no frame.

All sources (`led`, `held`, `turns`, `Led`'s) are read every tick and with each image poll, so lights
follow the image's rate. A source is a monitor symbol, a callable or a constant (as `Steps`').

## Data sources (API 0.8)

For a widget whose data isn't in LV2 ports: a plugin that publishes its state in shared memory
and takes commands back (Anton's controls, pages and Lua widgets). A declaration using any of
this states `API = (0, 8)`.

```python
import uniwidgets as zw

API = (0, 8)

class Shm(zw.Widget):
    tick_hz = 30                                # (None: every runtime tick)

    def __init__(self):
        self.src = MySource()                   # the declaration's own reader
        self.gen = -1

    def tick(self, now):                        # the UI thread, every tick while the host ticks it
        if self.src.generation() == self.gen:   # cheap when idle: one word read
            return
        self.gen = self.src.generation()
        page = self.src.page()
        self.set_virtuals([zw.Virtual(c.key, value=c.value, lo=c.lo, hi=c.hi, label=c.name,
                                      labels=c.options or None, text=c.format,
                                      on_set=lambda v, c=c: self.src.command(c.key, v))
                           for c in page.controls])
        for c in page.values():                 # values only: no rebuild
            self.virtual(c.key).update(value=c.value)
        self.invalidate("scope")

    def build(self):
        return zw.Row(zw.Section("PAGE", *(zw.auto(k) for k in self.virtuals)),
                      zw.Canvas(self.draw_scope, key="scope"),
                      zw.DisplayList(self.src.widget_frame, on_touch=self.src.touch))
```

**The tick hook.** `tick(self, now)` on the declaration is called at the start of every runtime
tick, before the runtime looks for changed values, so what it changes (virtual values, a new
set, invalidations, state fields) shows in the same tick. `now` is the host's clock (seconds,
monotonic; the tests' fake clock). `tick_hz` limits it to that many calls a second. Rates: the Tk
UI ticks on zynthian's `refresh_gui` (about 32 ms), the Qt UI on the control screen's 50 ms tick,
`uniwidgets.standalone` on its controller's `refresh()` (50 ms). Both UIs tick a widget only while
it is shown: no calls while hidden. Threading: the UI thread (Tk: under the widget's lock, as
every runtime call), so the hook may call anything of the widget; keep it short (it delays the
tick), do blocking reads elsewhere. A widget without `tick` costs nothing.

**Data-driven redraws.** A `Canvas`, `Plot` or `DisplayList` is redrawn when what its `draw`
read changed (values, monitors) or the size, and since 0.8 also:
- `zw.Canvas(draw, gen=callable)`: `gen()` (any comparable value, e.g. a shared memory
  generation word) is read every tick; the canvas is redrawn when it moved, not per tick;
- `self.invalidate(target=None)`: a node of the current tree, a node key (`key=`), or None
  (every drawn node) is redrawn at its next tick.

Both keep the node's `fps`: a change sooner than `1/fps` after the last drawing is drawn at a
later tick (since 0.8 also for value changes, which before were dropped).

**Virtual controllers.** `zw.Virtual(key, value=None, lo=None, hi=None, label=None, short=None,
labels=None, ticks=None, integer=False, toggle=False, log=False, step=None, default=None, unit=None,
text=None, on_set=None, get=None)` is a controller the declaration owns. `self.set_virtuals(list
or {key: Virtual})` makes the set the widget's: their keys bind like port symbols (`zw.auto(key)`,
`zw.Fader(key)`, `zw.Selector(key)`, `zw.Stepper(key)`, `zw.Toggle`, `zw.Knob`, `zw.Value`,
`zw.Encoder`, `zw.Momentary`, `self.value(key)`, `@zw.on_set(key)`, `@zw.on_change(key)`; a key that
is also a port's symbol hides the port). `self.virtual(key)`, `self.virtuals` read the set.
- Range and kind: `lo`..`hi` (default 0..1); `labels` make an enumeration (values `ticks`, else
  0..n-1, or spread over `lo`..`hi` when given), two labels a toggle (`zw.auto` then picks a
  toggle for off/on, else segments, a stepped fader for more than four); `integer`, `toggle`,
  `log` as the LV2 port properties; `step` a knob's increment (default zynthian's rule by the
  range); `text(value) -> str` the value's text (a firmware's formatter), else the label or the
  number, then `unit`.
- A user change (a touch, a knob through the encoder group, a stepper, a selector) calls
  `on_set(value)` with the clamped value (and the declaration's `@zw.on_set(key)` handlers first,
  as for ports); the value is kept (shown at once) until the source says otherwise.
- From the source: `v.update(value=x)` stores without `on_set` and the bound nodes refresh at the
  next tick (cheap); `get=callable` reads the value every tick instead. `v.update(label=..., lo=,
  hi=, labels=, ...)` (anything but the value) bumps `v.gen`: the runtime rebuilds the tree and
  rebinds the knobs (the names zynthian's knobs show).
- Dynamic pages: call `set_virtuals` with the page's controls when the page changes (e.g. when
  the source's layout generation moves): a different set rebuilds the tree, the same objects
  again change nothing; `build()` lists what is there (`self.virtuals`).
- zynthian's knobs: the selected encoder group binds its virtuals to the four knobs
  (`set_zcontroller`), which show their names and value texts and turn them (through the
  runtime: selectors step, continuous ones nudge, Tk and Qt alike). `zw.Virtual` has the
  attributes zynthian's controller widgets read (`value_min`, `labels`, `ticks`, `nudge`,
  `get_value2label`, `is_dirty`, ...).
- Not supported for virtuals: **MIDI learn** and the **controller options** (LEARN / OPT taps on
  a virtual control do nothing; a CC can't be bound, as zynthian's MIDI learn binds its own
  controllers), zynthian's native controller pages and presets / snapshots (the source keeps its
  own state), modulation. uw-check sees only the virtuals the declaration sets without its source.

**Coordinate touches.** `on_touch(event, x, y, tid)` on a `Canvas` (x, y in node pixels) or a
`DisplayList` (in the list's logical coordinates, through `fit`): `"down"`, `"move"`, `"up"` from
the backend, and made by the core: `"long"` once while a touch is held `long_ms` (500) without
moving more than 10 reference pixels, `"click"` after the up of a tap, `"double"` instead for a
second tap within 0.35 s near the first; no click after a long or a drag (Anton's
`anton_touch_control` sequence). `tid`: 0, 1, ... the lowest free per touching finger on that
node. Qt: every finger its own point (`TouchPad.qml`, a MultiPointTouchArea; the mouse is one);
Tk: one pointer (tid 0). Hiding the widget sends `"up"` for every point still down.

**Display lists.** `zw.DisplayList(source, ...)` draws Anton's "ED" format 1 (electra-one
`docs/display-list.md`): `source() -> (gen, data)` or None, `data` the list's bytes. It is polled
up to `fps` times a second (Qt: the model's image timer; Tk: each tick), decoded in Python
(`uniwidgets.core.displaylist.decode`) and drawn only when `gen` moved (a frame that doesn't
decode keeps the last picture). Drawn through the drawing layer below, the same items in both
backends, in the unit's pixel model scaled to the node (`fit="stretch"`, or `"aspect"`
letterboxed in `bg`), clipped to it. `palette`: {ED palette index: role or `zw.Color`}; None maps
the named colours 0..5 to the palette roles (API 0.9: WHITE `palette_white`, RED `palette_red`,
ORANGE `palette_orange`, BLUE `palette_blue`, GREEN `palette_green`, PURPLE `palette_purple`, as
zynthian-ui's Grid draws Lua widgets; 0.8 mapped them to `text`, `alert`, `warning`, `select`,
`active`, `group_5`), False keeps the list's own; BACKGROUND (16) is `bg` unless given: pass the
cell's background (`bg="palette_background"` on a Grid-like page). Colours a list gives as ARGB
(palette index 255) are always drawn as they are.
Text is drawn per word (a run of bytes 0x21-0x7E) at the firmware's pen of its first byte, in
the family (Liberation Sans, Open Sans, DejaVu Sans Mono; the theme's font where missing), the
pixel size (scaled) and the weight (bold from 600: Tk and the Qt canvas have regular and bold);
`glyphs=True` (and family 1, the unit's narrowed face, always) puts every glyph at its own pen.
Other bytes are not drawn (the unit draws them as spaces). `BITMAP` ops (over the op cap) are
raw images, nearest neighbour. Cost: a typical widget frame (10-50 items) is 0.1-0.5 ms on the
host and 0.3-1.5 ms on a Chromebook Duet to decode, draw and diff; a 981x416 step grid (150 ops)
2 / 8 ms; at the op cap (4096 ops) 14 / 75 ms per changed frame, so a widget rate of 15-30 fps for
small lists is fine, large ones want a lower `fps`.

**The drawing additions** (`g` in a draw callback, API 0.8):

```python
g.text(x, y, "Face", px=11, family="Open Sans", weight=700, anchor="baseline")  # absolute size, pen + baseline
g.arc(cx, cy, r, start, extent, style="pieslice", color="#529dec")              # filled (or "chord"); ry= ellipse
g.image_rgb(x, y, w, h, rgb_bytes, pw, ph)                                      # raw RGB888, nearest
g.clip(x, y, w, h) ... g.clip()                                                 # clip what follows
g.line(x0, y0, x1, y1, cap="projecting")                                        # Tk's capstyle
```

`px` has no theme minimum. Clipping is geometric (Tk canvases can't clip): rectangles are cut,
lines and polygons cut at the edge, images cropped, ellipses, arcs and text that lie wholly
outside dropped (a partly outside one is drawn whole).

## Encoder groups and knobs

A section's bound controls form encoder groups of at most four (in order, or by `group=` key).
Touching a control selects its group; the four knobs then drive it (`set_zcontroller`, in both
UIs): continuous controls nudge, selectors and stepped faders step, toggles switch. Left/right
(by default) select the previous/next group. When the user picks one of zynthian's own
controller pages, the widget selects the group (and the tab, through `nav.updown`) that holds it.

## The drawing callback (escape hatch)

`draw(g, node)` runs when what it read (`self.value`, `self.monitor`) or the size changed, at most
`fps` times a second. `g` is a display list in node pixels; colours are roles or `zw.Color`
(`role=` or `color=`):

```python
g.line(x0, y0, x1, y1, role="grid", width=1, dash=None)
g.polyline(points, role="line", width=2, smooth=False)   # [x0, y0, x1, y1, ...] or [(x, y)]
g.polygon(points, role="fill", outline=None)
g.rect(x, y, w, h, role="panel", radius=0)
g.bars([(x, y, w, h), ...], role="bar")
g.arc(cx, cy, r, start, extent, role="accent", width=3)
g.ellipse(cx, cy, rx, ry, role="select")
g.text(x, y, "1k", role="label", size=0.8, anchor="center")
```

A `Plot` maps axis units: `plot.map(xs, ys)`, `plot.map_fill(xs, ys, base=0)`, `plot.x.samples(n)`,
`plot.px(x, y)`, `plot.value_at(px, py)`; its grid lines are drawn for you. On Tk the list is
diffed onto the canvas (steady state: `coords` / `itemconfigure` only); on Qt it is painted by
the shim's painter into one item.

## Roles

`background panel panel_line text text_off label accent select select_text frame_active button
button_text on_text line fill bar grid zero meter_low meter_high bypass track divider`, the
semantic roles and (API 0.9) the palette roles below. Qt maps
them to the theme (`PortTheme.qml`, from zynthian-ui's Theme); Tk to `zynthian_gui_config`.
`zw.Color("#rrggbb", contrast=False)` is a fixed colour, kept in every theme.

**Semantic roles** (API 0.2) say what a control *means*, so each theme colours it in its own
language (enterprise: LCARS families, no green; tk: zynthian's status colours). Prefer them over a
visual role (`meter_high` for a mute) or a fixed colour:

| Role | Meaning | Qt (zynthian-ui token) | Tk |
|---|---|---|---|
| `mute` | a mute switch | `mute` | the mixer's `#cc0000` |
| `solo` | a solo switch | `solo` | `color_ml` |
| `active` | lit / engaged (an effect on, a mode on) | `buttonOn` | `color_on` |
| `warning` | needs attention (clipping soon, a limit) | `warning` | `color_warn` |
| `alert` | a fault, something destructive | `alert` | `color_error` |
| `play` | running / playing | `flagPlay` | `color_hl` |
| `record` | recording / armed | `flagRecord` | `color_low_on` |
| `value` | a value's text (vs. its label) | `valueText` | `color_tx` |
| `host` | zynthian's own buttons in a widget: Z, LEARN, OPT (one colour, apart from the plugin's controls) | `widgetHost` (default `text`) | `color_tx` |
| `group_1` .. `group_6` | colour families for grouping controls (voices, bands, sections) | `controlGridColors` (chain control's section colours, wrapping) | the control grid's section colours |

The **state roles** `mute solo active warning alert play record` draw a toggle or button that is
**off as a neutral outline** (`text_off`) and fill only when on (dark text on it): a row of seven
mute switches in red outlines no longer reads as "all muted". Any other accent keeps the
outlined-in-the-accent look when off.

```python
zw.Section("MUTES", *(zw.Toggle(f"mute_{s}", label=s.upper(), accent="mute") for s in voices), cols=4)
zw.Toggle("play", label="PLAY", accent="play")
zw.Section("OSC", ..., accent="group_2")
```

### Palette roles (API 0.9)

The Electra One's six named colours as the theme has them, the same tokens zynthian-ui's Qt UI
colours Electra and Anton pages (its Grid layouts) with, so a widget that shows such a page
(electra-one's Anton widget) looks like the Grid:

| Role | Electra colour | Qt (zynthian-ui token; default) | Tk (zynthian's tk theme) |
|---|---|---|---|
| `palette_white` | WHITE `FFFFFF` | `paletteWhite`; the theme's `text` | `color_tx` |
| `palette_red` | RED `F45C51` | `paletteRed`; `#f45c51` | `color_on` |
| `palette_orange` | ORANGE `F49500` | `paletteOrange`; `#f49500` | `color_alt2` |
| `palette_blue` | BLUE `529DEC` | `paletteBlue`; `#529dec` | `color_midi` |
| `palette_green` | GREEN `03A598` | `paletteGreen`; `#03a598` | `color_hl` |
| `palette_purple` | PURPLE `C44795` | `palettePurple`; `#c44795` | `color_alt` |
| `palette_background` | BACKGROUND (16) | `paletteBackground`; the theme's `panel` | `color_panel_bg` |

In zynthian's Qt UI the tokens come from its Theme (ThemeBase.qml), so a theme's overrides apply:
tk gives Tk's nearest colours (as the Tk column), classic, galactica and enterprise the Electra's
own, Slate builds its whole look from them. Without the tokens (an older zynthian-ui) the
defaults above. uniwidgets.standalone's themes carry the values of zynthian-ui's (`ThemeTk`: Tk's,
`ThemeClassic` / `ThemeEnterprise`: the Electra's, white their text, background their panel).

`zw.palette_color(hex)` maps a preset's colour as zynthian-ui's `Theme.paletteColor` does: one of
the editor's six (`"03A598"`, `"#03a598"`) -> its role, an empty one -> `palette_white`, any
other -> that `zw.Color` (Step Seq's `5A5A5A` stays grey):

```python
zw.Knob(sym, accent=zw.palette_color(control_colour))      # "03A598" -> "palette_green"
zw.DisplayList(src, bg="palette_background")              # 0..5 -> palette_*, 16 -> the cell
```

**Theme sizes**: the Qt side also takes the theme's smallest label size (`minLabelPx` in
zynthian-ui's Theme: 7 px, enterprise 10 px). Labels and values shrunk to fit stop there, and a
`draw` callback's `g.text` never goes below it. Pill themes (`pillButtons`, enterprise) draw fader
caps filled in the accent, stepper ends filled in the `active` colour and section bands with round
ends; selection frames follow the theme's corners.

## Behaviour in the two UIs

- **Tk**: `zw.export` returns a `zynthian_widget_base` subclass; zynthian creates it like any
  widget. Canvas items are created once per build; pointer events go through the core's hit
  testing. Z hides the widget and shows the page list (the next page shown brings it back).
- **Qt**: the hook (zynthian-ui `zynqt/widget_shim.py`, `ZYNTHIAN_QT_WIDGET_SHIM`) sees
  `__zw_decl__` and shows `DeclView.qml`. Drags stay in QML (faders, knobs, XY, plot handles); the
  resulting value goes to Python at most every 40 ms and on release. **Multitouch**: each
  component takes its own touch points (`Touch.qml`, a MultiPointTouchArea; the step grid one per
  finger), and the core keeps one press per finger (`press(nid, sub)` / `release(nid, sub)`): a
  finger can hold or drag a fader while others tap buttons, pads, steps or hold a Stepper; the
  encoder group follows the newest touch. Tk has one pointer. A manual port in
  `uniwidgets/ports/` for the same plugin still wins (`ZYNTHIAN_QT_WIDGET_PORTS=-name` turns it off).

## Testing

`uniwidgets.testing`: `ttl_ports(path)`, `processor_from_ports(name, ports, monitors, uri)`,
`instance(cls, processor, size) -> (runtime, host)` (a recording host with a fake clock, the four
knobs in `host.control.knobs`), `tk_standin()` (the Tk backend on the shim's tkinter stand-in),
`paint_shim(host, png)`. `uniwidgets.qt.render`: `app()`, `view(model, size)`, `grab(view, png)`.
`tools/uw-check BUNDLE` runs all checks (`python -m uniwidgets.check -h`).
