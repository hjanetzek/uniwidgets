---
name: uniwidgets-migrate
description: Migrate an existing zynthian Tk widget (a zynthian_widget_*.py drawing on a Tk canvas) to a uniwidgets declaration that runs natively in the Tk and the Qt UI, and compare the two. Use when the user wants to port, convert or replace a Tk canvas widget with uniwidgets.
---

# Migrate a Tk canvas widget to uniwidgets

Input: a Tk widget module (`zynthian_widget_<name>.py`, `zynthian_widget_base` subclass). Output:
a declaration bundle (see the `uniwidgets-widget` skill for the API, the rules and uw-check).
Paths are relative to the uniwidgets repository.

**Licence first.** Only widgets whose licence allows it: Eka (GPL-3.0-or-later, "Eka by dmtry3"),
Nicolaz71's KR-106 (GPL-3.0-or-later), zynthian's own. dmtry3's UI Synths have **no licence**: don't
copy or port their code without the author's agreement. Keep the original's attribution in the
module docstring and help page.

## Steps

1. **Read the widget** and list:
   - its **tables**: pages/tabs, sections, parameter symbols or indices, labels, enum options,
     colours that carry meaning (bands, modes) -> `zw.Color`;
   - its **binding**: how it finds controllers (`controllers_dict`, names, a resolver) -> symbols
     or `resolve()`;
   - its **encoder groups** and knob handling (`zynpot_cb`, `set_zcontroller`) -> sections and
     `group=` keys; arrows (`cuia_arrow_*`) -> `zw.Nav`;
   - its **gestures**: taps, drags, long presses, double taps -> components and `on_tap`,
     `on_long`, `on_double`;
   - its **rules**: side effects of a change (exclusive switches, linked values) -> `@zw.on_set`;
   - its **drawing**: `_draw*` methods. Faders, pills, segmented switches, tabs, meters, value
     text map to components (`Fader`, `Toggle`, `Selector`, `TabBar`, `Meter`, `Value`); curves,
     plots and other visuals become a `Plot`/`Canvas` with a `draw` callback (copy the math, not
     the canvas calls). `delete("all")` per frame and item bookkeeping disappear.
2. **Write the declaration**: tables at the top (copied unchanged where the licence allows, with
   the attribution), then the class. Prefer components; the hatch only for what they don't cover.
3. **Check**: `tools/uw-check BUNDLE --ttl PLUGIN.ttl --shots DIR`.
4. **Compare with the original** side by side:
   - headless: the original on the shim (`uniwidgets.testing.tk_standin()` is for declarations;
     the original runs with `tests/headless.py ORIGINAL.py` and `tests/bench_paint.py`), the
     declaration's images from uw-check: same controls reachable, same knob bindings per group,
     no overlaps;
   - in the VMs of `tools/vm/` (`tk_vm.sh`: upstream's Tk UI, `qt_vm.sh`: the Qt UI): the
     original in the Tk VM, the declaration in both (`tools/deploy.sh -Z -H 127.0.0.1 -P 2272`,
     `tools/deploy.sh -V`; the converter skips a third-party widget
     when a declaration in `declarations/` covers the same plugin URI).
5. **Replace**: put the bundle in `declarations/` (or `examples/` while it is a draft). On Qt a
   manual QML port in `uniwidgets/ports/` for the same URI still wins: retire the port once the
   declaration matches it (remove it from `ports/__init__.py`'s REGISTRY).

## Notes from the migrations so far

- KR-106 (tables + components, a chorus rule in `on_set`, explicit `group=` keys for the DCO and
  VCF groups); eDrumSynth (voices as buttons with `zw.select`, engine-dependent MOD sections read
  the engine with `self.value()` in `build()`, audition pads, `keep_group` for the voice);
  Eka Q-4 (a `Plot` with the biquad response as the draw callback, handles on two controllers,
  meters). Each needed under 100 lines besides the copied tables.
- A touch changes the value at once (the KR-106 original armed the group on the first touch).
