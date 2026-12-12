# The runner: plugin widgets as a desktop app

`python -m uniwidgets.standalone` shows an LV2 plugin's uniwidgets declaration in a window on a
desktop, without zynthian. The plugin runs in a `jalv` process on JACK (PipeWire's JACK on most
desktops); the widget sets its controls and reads its outputs (meters, active model, ...) as on a
zynthian. With `--demo` it runs on fake values instead, without audio.

Use it to try a plugin with its widget on a desktop, to develop a declaration with a fast loop,
and as the base for apps that control plugins elsewhere (the API: [standalone.md](standalone.md)).

## Requirements

- Python 3.11+ with PySide6 6.8 or newer (`uv run --with PySide6 ...` needs nothing installed).
- `jalv`, preferably **zynthian's jalv** (see below), and a JACK server: PipeWire with `pw-jack`
  (the default), or a real jackd (`--no-pw-jack`).
- The plugin on the LV2 path (`~/.lv2`, `/usr/lib/lv2`, ... or `LV2_PATH`), or its bundle directory.
- For `--connect`: `pactl` and `pw-link` (PipeWire).

### Which jalv

The runner talks to jalv's console: `set SYMBOL VALUE` for controls, `monitors` for the output
ports. **zynthian's jalv** (github.com/zynthian/jalv, or the fork github.com/hjanetzek/jalv branch
`nura`) prints `#CTR>` / `#MON>` lines with current values. **Stock jalv's console (1.10) reports
wrong output values** (stale, or other ports'): setting controls works, but meters and readbacks
such as an active model don't; the runner warns once when it sees stock jalv.

Build zynthian's jalv once (console only, no GTK/Qt frontends needed):

```sh
git clone -b nura https://github.com/hjanetzek/jalv && cd jalv
meson setup build -Dgtk3=disabled -Dqt5=disabled && ninja -C build
export UW_JALV=$PWD/build/jalv        # or pass --jalv PATH
```

## Quick start

```sh
cd uniwidgets
uv run --with PySide6 python -m uniwidgets.standalone https://github.com/hjanetzek/amyx/dsp/macro_osc \
    --theme enterprise --connect --midi
```

- `target`: a plugin URI on the LV2 path, or an LV2 bundle directory.
- The window shows the declaration found for the plugin (below); the plugin's audio outputs are
  linked to the default output with `--connect`, else connect it in your patchbay (qpwgraph,
  Helvum, Carla, ...). `--midi` links your keyboards and MIDI apps to the plugin's MIDI input
  (`zw_<name>:midi_in`, e.g. `zw_amyx_macro_oscillator:midi_in`), or link them yourself.
- At start the runner prints the MIDI sources it found, each with the `--midi` value that picks
  it (`*` linked, `-` left out by `--midi` without a value), so you can copy the option:

  ```
  MIDI sources (* linked to zw_amyx_modal_resonator:midi_in; - left out without a pattern):
    - Virtual Raw MIDI 5-1:VirMIDI 5-1             --midi 'Virtual Raw MIDI 5-1:VirMIDI 5-1'
    * My Kontrol M32: My Kontrol Keys              --midi 'My Kontrol M32: My Kontrol Keys'
    * VMPK Output:out                              --midi 'VMPK Output:out'
  ```
- `--preset URI` loads an LV2 preset at the start (jalv's `preset` command: its ports and its
  state), e.g. one of FM1Player's banks: `--preset urn:fm1player:preset:zen1:000` runs ZEN-1.
- Close the window to stop jalv.

Without audio, on fake values (outputs animate, nothing is started):

```sh
uv run --with PySide6 python -m uniwidgets.standalone https://github.com/hjanetzek/amyx/dsp/biquad_eq --demo
```

## Options

| Option | Meaning |
|---|---|
| `--theme tk\|classic\|enterprise` | the zynthian theme's colours, corners and fonts (default tk) |
| `--size WxH` | window size (default 800x480, zynthian's V5 screen) |
| `--demo` | fake values from the plugin's TTL, no jalv, no audio |
| `--decl PATH` | the declaration module to use (default: found for the URI) |
| `--jalv PATH` | the jalv binary (default `$UW_JALV`, else `jalv`) |
| `--no-pw-jack` | run jalv directly (a real jackd) instead of under `pw-jack` |
| `--connect` | link the plugin's audio outputs to the default sink (PipeWire) |
| `--midi [PATTERNS]` | link MIDI sources to the plugin's MIDI input at start: without a value every MIDI device and app port (PipeWire's `Midi-Bridge:... (capture)` ports: keyboards, interfaces, VMPK) except Midi Through, virtual raw MIDI ports and other runners; with `PATTERNS` (comma-separated, case-insensitive regular expressions on the port names, e.g. `kontrol,vmpk`) only those, which may include virtual ports |
| `--rate HZ` | the sample rate the widget assumes (default: jalv's, else 48000) |
| `--shot PNG` | save a screenshot after `--quit` seconds (or 2 s) and quit |
| `--quit S` | quit after S seconds |
| `-v` | log what the backend does (the jalv command line, warnings) |

## Where declarations come from

For the plugin's URI the runner looks for a `zyngui:widget` bundle naming it, in this order:

1. this repository's `declarations/` and `examples/`;
2. `$ZYNTHIAN_PLUGINS_DIR/lv2-widgets` (if set);
3. `~/.local/share/zynthian/plugins/lv2-widgets` (where `tools/deploy.sh` installs them);
4. the LV2 path (bundles shipped next to the plugin).

`--decl` overrides it. A plugin without a declaration gets a plain generic page of its controls.
Third-party Tk widgets (the shim) aren't shown by the runner: it renders declarations only.

## What works like on zynthian, and what doesn't

- The widget is the same declaration code as on zynthian: tabs, faders, knobs, steppers, plots,
  meters, model browsers, multitouch, themes. Values are read from jalv at start, set on every
  change (drags throttled to 25/s plus the release value), outputs polled at the declaration's
  rate (10-20 Hz).
- zynthian's own buttons (Z, LEARN, OPT) and the hardware encoders don't exist here: the runner
  drops those buttons and gives their space to the plugin's tabs.
- Notes from pads (zw.Pad) aren't sent by the jalv backend: play the plugin through its MIDI
  input instead.
- No presets, no state saving: jalv starts the plugin with its defaults each time.
- A routing-aware hint (`Widget.midi_fed()`, e.g. Modal Res' strum hint) can't see your patchbay
  and shows its neutral text.

## Developing a declaration on the desktop

1. Edit `declarations/<plugin>-zyngui.lv2/zynthian_widget_<plugin>.py` (see [api.md](api.md) and
   the skill `.claude/skills/uniwidgets-widget`).
2. Check it against the plugin's TTL: `tools/uw-check declarations/<plugin>-zyngui.lv2 --ttl
   <bundle>/<plugin>.ttl` (errors, warnings, and offscreen screenshots of both backends).
3. Look at it: `python -m uniwidgets.standalone <URI> --demo` (fast, no audio), then against the
   real plugin without `--demo`; `--theme` for each theme, `--size` for other screens, `--shot`
   for screenshots in scripts. Restart the runner after an edit (no live reload).
4. Run the tests (README: Running the tests).
5. On zynthian: `tools/deploy.sh -H HOST` installs uniwidgets and the declarations on a device or
   VM (README: Trying it on a device or VM); upstream's Tk UI and the Qt UI then show the same
   widget.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "jalv didn't start" | the URI isn't on the LV2 path (`lv2ls`, `LV2_PATH`), the plugin fails to instantiate (`-v`, or run the printed jalv command yourself), or no JACK server (`pw-jack` missing: install pipewire-jack, or `--no-pw-jack` with jackd) |
| Meters stay empty | nothing reaches the plugin (connect audio / MIDI), or stock jalv (use zynthian's jalv: `UW_JALV`) |
| An active model / readback lags or sticks ("SWITCHING...") | stock jalv's monitors; with zynthian's jalv it follows within a few ms |
| No sound | outputs not connected: `--connect`, or link `zw_<name>:out_*` in your patchbay |
| Keys don't play it | MIDI not linked: `--midi`, or link the keyboard's `(capture)` port to `zw_<name>:midi_in`. A keyboard routed *into* a virtual raw MIDI port (VirMIDI) doesn't come out of that port's capture side: link the keyboard itself. Notes sent in the first moment after a new link may be lost |
| A device plugged in after the start isn't linked | `--midi` links once at start: link it in the patchbay (or keep the links with a qpwgraph patchbay: the runner's name `zw_<name>` stays the same) |
| "no uniwidgets declaration ... a generic page" | no bundle names the URI in the places above; `--decl` to point at one |
| Wrong EQ curve at the top | the widget assumes jalv's rate; `--rate` if JACK runs at another one |

## Several plugins, other backends

One runner shows one plugin. Several runners can run side by side, also of the same plugin: the second gets the JACK name `zw_<name>_2`, the next `_3` (only the first keeps the plain name a qpwgraph patchbay remembers). An app with several instances (side by side, tabs), or with another
backend than jalv (e.g. a hardware board over SysEx), uses the API directly: a `ParamModel` per
instance and a `WidgetPage` per instance in its own QML scene ([standalone.md](standalone.md),
with a backend skeleton).
