# zynthian-widgets-qt

Third-party zynthian widgets (Tk code, `zynthian_widget_*.py`) in the Qt UI of zynthian-ui (the
Nura port), without porting them: a **Tk canvas shim**. Widget modules get a `tkinter` stand-in
whose `Canvas` records items (a display list); a `QQuickPaintedItem` paints them with QPainter, as
the Organelle's `OledDisplay` does (it works with the software renderer too). An adapter gives the
widgets the parts of `zynthian_gui_control` they use, on the Qt `ChainControl`.

Background, per-widget table, design and plan: zynthian-stuff
`results/2026-11-26-third-party-widgets-analysis.md`. State: phases 0-2 (shim core, control
adapter, converter); the KR-106 overlay and the bulk of the dmtry3 widgets are phase 3.

## Layout

| Path | What |
|---|---|
| `zynthian_widgets_qt/tk/` | the `tkinter` stand-in: `Frame`, `Canvas`, `PhotoImage`, variables, constants; `tk/font.py` = `tkinter.font` |
| `zynthian_widgets_qt/canvas.py` | the item store: Tk's item semantics (ids, tags, stacking, defaults, `coords`, `itemconfigure`, `bbox`, `find_*`) |
| `zynthian_widgets_qt/fonts.py`, `colors.py` | Tk font specs (points -> pixels) and metrics; Tk colours |
| `zynthian_widgets_qt/widget_base.py` | `zyngui.zynthian_widget_base` on the stand-in |
| `zynthian_widgets_qt/loader.py` | loads widget modules with their own `__import__` (`tkinter`, `tkinter.font`, `zyngui.zynthian_widget_base`, `PIL.ImageTk` -> shim; the rest real) |
| `zynthian_widgets_qt/host.py` | the widget host (no Qt): instances, `set_processor`, display, update, pointer, knobs, CUIAs; every call guarded, a widget failing 20 times is given up |
| `zynthian_widgets_qt/adapter.py` | `widget.zyngui_control` / `widget.zyngui` on a backend |
| `zynthian_widgets_qt/qt/` | `view.py` (`TkWidgetView`, `TkCanvas`), `painter.py` (QPainter), `control.py` (the backend on `ChainControl`), `hook.py` (what zynthian-ui calls) |
| `zynthian_widgets_qt/qml/TkWidgetArea.qml` | the widget's area on chain control: a bar (name, collapse) and the canvas |
| `tools/convert_widgets.py` | the converter (below) |
| `tests/` | unit tests, headless runs of every widget, `headless.py` (item counts, timings), `bench_paint.py` (paint cost, needs PySide6) |
| `widgets/` | the third-party repositories as submodules: `dmtry3` (UI Synths), `eka` (Eka plugins), `nicolaz71` (KR-106) |

## How it plugs into zynthian-ui

zynthian-ui's hook (branch `qt-widget-shim`: `zynqt/widget_shim.py` and a few lines in
`ChainControl`, `ZynUI._run_cuia`, `ChainControlScreen.qml`, `ControlGrid.qml`, `ThemeBase.qml`)
loads this package when **`ZYNTHIAN_QT_WIDGET_SHIM`** names the directory that holds
`zynthian_widgets_qt` (e.g. `export ZYNTHIAN_QT_WIDGET_SHIM=$HOME/zynthian-widgets-qt` in
`~/.config/zynthian/zynthian_custom_config.sh`; zynthian reads it at every start, also on
`RESTART_UI`). Unset, nothing changes: such widgets show the "can't show" note.

With it, a page whose processor has a widget without a Qt view (`custom_gui_fpath`, i.e. a
`zyngui:widget` bundle, not one of the widgets the Qt UI draws itself) gets `widgetType` "tk":
the shim creates the widget (one per processor with `MULTI_INSTANCE`), the 50 ms refresh calls its
`update()`, knobs, switches and CUIAs go to the widget first (`zynpot_cb`, `switch`, `cuia_*`),
as in Tk. The stock widgets (envelope, filter, waveform, drawbars, the plugin widgets) are
unchanged.

### Placement (the user's rule, for testing)

Third-party widgets are not squeezed into the grid layouts' widget strip, nor full screen. The
theme token **`thirdPartyWidgetPlacement`** (`ThemeBase.qml`, default **`overlay`**) or the
setting **`ZYNTHIAN_QT_THIRD_PARTY_WIDGET_PLACEMENT`** chooses, in every layout (v5, grid4x6,
grid8x6):

- `overlay` (default): over the page list (v5; the controllers stay at the right) or the grid;
  the bar collapses it, a bar at the bottom brings it back. Chosen as default because the
  widgets are laid out for zynthian's V5 widget area (about 590 x 440) and bring their own tabs;
- `lowerHalf`, `lowerThird`: that part of the chain control screen; the page list or grid keeps
  the rest.

Below `ZYNTHIAN_QT_TK_WIDGET_MIN_SIZE` (default `560x400`) the widget is laid out at a larger
virtual size and painted scaled down (keeps the area's aspect). In select mode the widget hides
(Tk's `hide_on_select_mode`).

### Other settings

| Variable | Default | |
|---|---|---|
| `ZYNTHIAN_QT_TK_POINT_SCALE` | 1.333 (96 dpi / 72) | Tk font points -> pixels, as zynthian's Tk on X11 |
| `ZYNTHIAN_QT_TK_WIDGET_FPS` | 0 (every 50 ms tick) | caps the widgets' `update()` rate (the throttle) |
| `ZYNTHIAN_QT_TK_ANTIALIAS` | 1 | QPainter antialiasing (0: faster, Tk-like hard edges) |
| `ZYNTHIAN_QT_TK_RENDER_TARGET` | image | `fbo`: paint into an OpenGL framebuffer object (faster where the GL scene graph runs) |
| `ZYNTHIAN_QT_TK_STATS` | - | a file: the shim's timings as JSON every 2 s |

Fonts: the widgets use `zynthian_gui_config.font_family` (Audiowide) and their own families.
Audiowide is installed on Nura (`/usr/share/fonts/zynthian/Audiowide`); a missing family falls
back to Qt's substitute (other metrics, the widgets that `measure()` text adapt).

## The converter

```
tools/convert_widgets.py [-o DIR] [--link] [--only NAME...] [--list] [SOURCE...]
```

Turns the submodules' widgets into `zyngui:widget` extension bundles in
`$ZYNTHIAN_PLUGINS_DIR/lv2-widgets` (default `~/.local/share/zynthian/plugins/lv2-widgets`, on
LV2_PATH for zynthian, found while it runs), the mechanism current zynthian-ui reads:

- UI Synths: loose `zynthian_widget_<plugin NAME>.py` files (the old `widgets_user` lookup); the
  URI of the NAME from lilv or the TTL on LV2_PATH. Not installed plugins (Argotlunar2, OB-Xf,
  Vitalium) are skipped; ZynAddSubFX can't have a bundle (not LV2);
- Eka: one per plugin, the URI from the plugin's own TTL in the submodule, its LICENSE copied;
- KR-106: already a bundle (with its `zyngui:help` page), copied as is.

Run it where zynthian runs (it needs the plugins installed to know their URIs). Each bundle is
`<name>-zyngui.lv2/` with `manifest.ttl` (`<uri> ui:ui <http://zynthian.org/plugins/zyngui/user/<name>#<name>>`,
`a zyngui:widget`, `ui:binary`, `zyngui:apiVersion 1`) and a copy of the module (`--link`:
symlinks). The bundles serve Tk zynthian too (on Nura the `zynthian-ui-tomita` package's
LV2_PATH lacks `lv2-widgets`: use `-o ~/.local/share/zynthian/plugins/lv2` there).

## Trying it on a device or VM

```
tools/deploy.sh [-H HOST] [-u USER] [-P PORT] [-V]     # default: kick-duet.local, jeff
tools/deploy.sh ... -x                                  # remove it all again
```

Copies the shim and the widget sources to `~/.local/share/zynthian-widgets-qt` on the device,
runs the converter there for the plugins installed (bundles in
`~/.local/share/zynthian/plugins/lv2-widgets`, listed for `-x`), sets `ZYNTHIAN_QT_WIDGET_SHIM`
in `~/.config/zynthian/zynthian_custom_config.sh` and restarts zynthian (RESTART_UI). No sudo.
The device's zynthian-ui needs the hook (zynthian-ui branch `qt-widget-shim`, synced with its
`tools/sync_ui.sh -H HOST -u USER -R`; the next package upgrade replaces it).

## Manual QML ports

`zynthian_widgets_qt/ports/` holds hand-written Qt Quick versions of some widgets; the view
shows a port instead of the Tk widget when one is registered for the processor's plugin URI
(`ports/__init__.py`, `REGISTRY`). Each port is a package with a model (`model.py`, a
`ports.base.PortModel`: controllers, monitors, control pages, one state map per refresh, curves
computed in Python per plot size), its pure logic (`logic.py`, tested without Qt) and its QML.
Reusable QML pieces are in `ports/components/` (`PortTheme` maps zynthian-ui's `Theme` tokens,
`Panel`, `TouchButton` with long press, `LevelMeter`, `Polyline` on Shapes, `Handle`,
`ValueBar`, `GridLines`); zynthian-ui passes the theme to the area (`theme`, branch
`qt-widget-shim`). Ported so far: Eka Press, Q-4 and Echo (dmtry3/zynthian-eka,
GPL-3.0-or-later, "Eka by dmtry3"; the ports are reimplementations, the DSP-mirroring math
follows the Eka sources).

| Variable | Default | |
|---|---|---|
| `ZYNTHIAN_QT_WIDGET_PORTS` | 1 | `0`: no ports (the shim shows the Tk widgets); `eka_q4,eka_echo`: only those; `-eka_press`: all but those |

For the software renderer, keep moving parts in few scene graph nodes (one `Shape` with a
`PathMultiline` rather than many moving `Rectangle`s: each is a dirty region). Comparison with
the shim: zynthian-stuff `results/2026-11-26-third-party-widgets-analysis.md`, section 11.

## Running the tests

On any machine (pure Python, no Qt): `uv run --no-project --with pytest python -m pytest tests`.
Widgets whose plugin TTL is on the LV2 path get its controllers; three Eka widgets need a
configured zynthian (`ZYNTHIAN_WIDGET_TESTS_FULL=1`). `python tests/headless.py [widget.py...]`
prints item counts and timings; `python tests/bench_paint.py [WxH] [widget.py...]` the paint cost
(needs PySide6, e.g. the desktop venv). The ports' models with fake processors:
`uv run --no-project --with pytest --with "pyside6-essentials==6.12.*" python -m pytest tests/test_ports_qt.py`.

Looks and touch are checked in the QEMU compare VMs (Tk reference next to the Qt UI):
screenshots in zynthian-stuff `ui-parity/shots/widget-shim/`.

## Licensing

- This shim, the converter and the tests: GPL-3.0-or-later (as zynthian-ui). They contain no
  code of the third-party widgets.
- dmtry3/zynthian-ui-synths has **no licence**: it is only referenced as a submodule, never
  copied into this repository; the converter reorganises the files on the user's own machine.
  Don't package or redistribute its widgets until the author adds a licence.
- dmtry3/zynthian-eka (GPL-3.0-or-later, "Eka by dmtry3") and Nicolaz71/zynthian-widgets
  ("Ultramaster KR-106 UI by Nicola Sulas (Nicolaz71)", GPL-3.0): may be packaged, run and
  ported with their notices and licences kept.
