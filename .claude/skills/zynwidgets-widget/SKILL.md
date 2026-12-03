---
name: zynwidgets-widget
description: Make a zynthian widget for an LV2 plugin as a zynwidgets declaration (one Python file that runs natively in zynthian's Tk UI and in the Qt UI), from the plugin's TTL and port groups, and check it headless with zw-check. Use when the user wants a new zynthian widget with zynwidgets, or to change, extend or fix a declaration in a zynwidgets bundle.
---

# A zynthian widget with zynwidgets

A **declaration** is a `zyngui:widget` bundle whose module derives `zw.Widget`, returns a node tree
from `build()` and exports it with `zw.export`. It imports only `zynwidgets` (and the standard
library): the same file is a Tk widget in upstream zynthian and is drawn natively by the Qt UI.
Reference: `docs/api.md` (API), `docs/widget-library-design.md` (design), the examples
`declarations/kr106-zyngui.lv2` (tables + components), `declarations/edrumsynth-zyngui.lv2`
(voices, engine-dependent pages, pads), `examples/eka_q4-zyngui.lv2` (Plot + drawing callback).
Paths are relative to the zynwidgets repository's root.

## Method (small decisions, one topic at a time)

1. **Read the plugin**: its TTL (symbols, ranges, enums, units, `pg:group`, output ports), and its
   README/manual if there is one. `uv run --no-project python -c "import sys; sys.path.insert(0, '.');
   from zynwidgets.testing import ttl_ports; ..."` lists the ports; upstream's
   `zynthian-lv2-plugin` skill has `scripts/lv2_ports.py` (lilv) for installed plugins.
2. **Draft**: `.claude/skills/zynwidgets-widget/scripts/new_decl.py --ttl T --uri U --name N -o DIR`
   writes a working first bundle (sections from the port groups, in fours; tabs of up to four
   sections; meters for level outputs).
3. **Propose the layout** to the user in a short `SPEC.md` in the bundle, then refine with them:
   tabs (or voices), sections = encoder groups (at most 4 controls each; `group=` to split a
   section), which controls are faders, selectors, toggles or knobs (`zw.auto` picks by the
   controller: toggle, enum <= 4 options -> segments, larger enum -> stepped fader), labels, the
   arrows (`zw.Nav`), meters, and a visual (a `Plot` with a `draw` callback) only where the
   components don't cover it. Defaults the user can accept; don't ask about everything.
4. **Write the declaration** (rules below), the help page (`zyngui:help`) and the manifest.
5. **Check**: `tools/zw-check BUNDLE [--ttl FILE] --shots DIR` — fix every error; look at the
   images of both backends side by side (800x480 and 1280x800). Warnings about ports not shown:
   show them or list them in the class' `left_out` (glob patterns). Put the bundle's own tests in
   `test_*.py` next to the module (zw-check runs them; `zynwidgets.testing.instance(cls, proc)`
   gives a runtime with a recording host).
6. **On a device or VM**: copy the bundle to `~/.local/share/zynthian/plugins/lv2-widgets/` (or put
   it in `declarations/` and run `tools/deploy.sh`), restart the UI, test with the
   zynthian-operator skill and screenshots. zynwidgets must be installed there (`tools/deploy.sh`).

## Rules for declarations

- `API = (0, 1)` at module level; `zynthian_widget_<name> = zw.export(Class)`; the file name is
  `zynthian_widget_<name>.py`.
- No tkinter / Qt / zyngui imports, no colours other than roles (`"text"`, `"select"`, `"panel"`,
  ... `zw.ROLES`) and `zw.Color("#rrggbb")` for colours that carry meaning (bands, modes). Prefer
  the semantic roles for switches and groups: `accent="mute"`, `"solo"`, `"play"`, `"record"`,
  `"active"`, `"warning"`, `"alert"` (neutral while off, filled when on), `"group_1"`..`"group_6"`
  for voice / band families (docs/api.md, Roles; needs `API = (0, 2)`).
- Layout: sliders (faders, knobs, vertical steppers) get about half the widget's height; never
  cramp them to a quarter of the screen with buttons below. The section does this by default:
  buttons, toggles and selectors go in a band below only while the sliders keep >= 0.4 of the
  widget's height, else in columns beside the full-height sliders. Leave selectors in a column
  vertical (no `cols=`); `switches="below"|"right"|"left"`, `split=` (the sliders' share of the
  height below / of the width beside) or `cols=` only where the default reads worse. Size sections
  by their columns (a switch column ~1.4 faders). For an order the default doesn't give (a slider
  after the switches) put the controls in a `zw.Row` inside the section. Check at 800x480.
- `build()` is cheap and has no side effects; it is called again when a `zw.state` field or a
  value it read with `self.value()` changes. Live values never pass through `build()`.
- Bind by symbol; a missing symbol shows "N/A" (list version-dependent ones in `optional`).
  Override `resolve(self, processor)` only when symbols need mapping (KR-106).
- Put `zw.NativeButton("Z")`, `zw.LearnButton()` and `zw.OptionsButton()` in the header (or use
  `zw.Header(...)`): MIDI learn and controller options for every control, in both UIs.
- Behaviour rules go in `@zw.on_set(*syms)` (before a user change is written; return True to
  write it), `@zw.on_change(*syms)` (after any change), `@zw.on_state(*names)`.
- Drawing callbacks (`Plot(draw=...)`, `Canvas(draw=...)`) read values and monitors through
  `self.value` / `self.monitor` (that is how redraws are triggered) and draw with `g.line`,
  `g.polyline`, `g.polygon`, `g.rect`, `g.arc`, `g.ellipse`, `g.text`; axis units via
  `plot.map(xs, ys)`.
- Step sequencers: `zw.Steps` (rows x cols cells: a bit mask per row, a playhead per row,
  flashes, the selected cell, intensity; sources are monitor symbols or callables) with
  `on_tap(row, col)` / `on_long(row, col)`; never hand-roll trigger edges: `self.pulse(sym)` /
  `on_tap=zw.pulse(sym)` (1, then 0 a hold later). Inputs the plugin reads back through outputs
  (a selected step's fields): copy them with `@zw.on_monitor` so the knobs start at the plugin's
  value, but not while the user's own change is on its way (see eDrumSynth's SEQ page). Values
  that select or need fine tuning (a pattern, a track, a length, a lock target): `zw.Stepper`
  (− / + around the value, held: repeat) instead of a fader.
  Fake the plugin's outputs in tests (`processor.engine.monitors`, e.g. tests/fake_edrumsynth.py).
- Licence: GPL-3.0-or-later by default (the library is GPL-3.0-or-later), the author's choice
  within that; keep the plugin's and any original widget's attributions.
- Never copy code of widgets without a licence (dmtry3's UI Synths).

## Relation to upstream's skill

Upstream's `zynthian-lv2-plugin` skill (zynthian-ui `.claude/skills/`) generates Tk canvas widgets.
This skill keeps its conversation method, port reader, bundle layout and device tools; only the
widget code differs. It may later become an option there ("widget style: Tk canvas | zynwidgets").
