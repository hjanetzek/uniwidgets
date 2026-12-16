# uniwidgets

One widget definition for zynthian's Tk and Qt UIs, and a shim for the Tk widgets that exist.

(Formerly called zynwidgets; declarations still import it as `zw`.)

- **The library** (`uniwidgets`, `import uniwidgets as zw`): a widget is a *declaration*, one
  Python file in a `zyngui:widget` bundle that imports only `uniwidgets`. In upstream zynthian
  (Tk) it is a normal Tk widget (canvas items, colours from `zynthian_gui_config`); in zynthian's
  Qt UI ([try it in a VM](#try-zynthians-qt-ui-in-a-vm)) it is drawn natively in QML with the theme. Binding by symbol, encoder groups
  and the knobs, tabs, navigation, value text, monitors, gestures and layout are written once,
  in the core. API: [docs/api.md](docs/api.md); design: [docs/widget-library-design.md](docs/widget-library-design.md).
- **Declarations**: KR-106, eDrumSynth and the AMYX DSP plugins (Biquad EQ, Reverb, Macro Osc, Modal Res) (`declarations/`, installed by `tools/deploy.sh`), Eka
  Q-4 as an example of the drawing callback (`examples/`).
- **The shim** (`uniwidgets.shim`): third-party Tk widgets (`zynthian_widget_*.py`) in the Qt UI
  without porting them: a `tkinter` stand-in whose `Canvas` records items, painted by Qt.
- **The runner** (`python -m uniwidgets.standalone`): a plugin's widget as a desktop app, the
  plugin in jalv on JACK, without zynthian ([docs/runner.md](docs/runner.md)); its API for other
  apps and backends: [docs/standalone.md](docs/standalone.md).
- **Agent skills**: `.claude/skills/uniwidgets-widget` (make a widget for a plugin from its TTL;
  `tools/uw-check`) and `.claude/skills/uniwidgets-migrate` (port a Tk canvas widget). Install by
  linking them into `~/.claude/skills/`.

## Screenshots

eDrumSynth (the LXR drum engine) as a declaration: voices, engine-dependent pages, audition pads and a
sequencer page, in upstream's Tk UI (left) and the Qt UI (right), from the same file. The Qt UI here uses
its `tk` theme, a QML recreation of the original Tk look; its other themes (classic, galactica,
enterprise, v4) restyle the same widget.

![eDrumSynth in Tk and Qt](docs/images/edrumsynth-tk-qt.png)

eDrumSynth's sequencer page (SEQ, eDrumSynth 0.3.2's panel ports) in the Qt UI, playing: the
`Steps` grid (7 tracks x the 16 steps of the page, the playheads, trigger flashes; a tap toggles
a step, a long press selects it; the cells past each track's length darker (here BD 6 steps, SD 12): BD loops over
6 steps), the transport, and the TRACK page's `Stepper`s (− / + around the value: track, length,
Euclid fill and rotation).

![eDrumSynth SEQ in Qt](docs/images/edrumsynth-seq-qt.png)

FM1Player (FM-1 firmware cores as an LV2 instrument), a device widget: the FM-1's panel with the
firmware's live 240x240 screen (here CoralFlower), its keys, buttons, endless knobs and their
captions, from the same declaration in upstream's Tk UI (left, 800x480) and the Qt UI (right, the
enterprise theme on a Duet).

<p>
<img src="docs/images/fm1player-tk.png" width="49%" alt="FM1Player's device widget in upstream zynthian's Tk UI: the panel with the CoralFlower screen, knobs, buttons and keys">
<img src="https://hjanetzek.github.io/zynthian-ease/assets/screens/duet/enterprise-fm1player.webp" width="49%" alt="FM1Player's device widget in zynthian's Qt UI, enterprise theme, on a Duet: the same panel with a chord held">
</p>

The shim next to a manual QML port (Eka Q-4) in the Qt UI's enterprise theme: the shim keeps the
Tk look, ports and declarations follow the theme.

![Eka Q-4: shim and port](docs/images/eka_q4-800x480-enterprise-shim-port.png)

State: API `(0, 7)` (0.x until it is frozen), a separate package; it may move into
zynthian-ui later. GPL-3.0-or-later.

## Layout

| Path | What |
|---|---|
| `uniwidgets/__init__.py` | the public API (`zw.Widget`, components, `zw.export`) |
| `uniwidgets/core/` | the core, no tkinter or Qt: `nodes`, `binding`, `layout` (solver, component geometry), `runtime` (one instance: tree, groups, knobs, navigation, states, monitors, gestures), `gestures` (raw pointer -> semantic), `draw` (display list, canvas diff), `theme` (roles), `widget` (`Widget`, `state`, `Nav`, events, `export`) |
| `uniwidgets/tk/` | the Tk backend (the only module that imports tkinter) |
| `uniwidgets/qt/` | the Qt backend: `model.py` (DeclModel, node list model), `canvas.py` (ZwCanvas), `qml/` (DeclView.qml and the themed components, also used by the manual ports), `render.py` (offscreen) |
| `uniwidgets/hook.py` | what zynthian-ui's hook calls (`register_qml`, `create_view`) |
| `uniwidgets/standalone/` | declarations outside zynthian: the ParamModel and adapters, `WidgetPage.qml` and theme objects (QML `UniWidgets.Standalone`), the LV2 backend (jalv), the runner `python -m uniwidgets.standalone` ([docs/standalone.md](docs/standalone.md)) |
| `uniwidgets/check.py`, `tools/uw-check` | uw-check |
| `uniwidgets/testing.py` | the headless harness: fakes from a TTL (`core/ttl.py`), recording host, the Tk backend on the stand-in |
| `uniwidgets/shim/` | the Tk widget shim: `tk/` (tkinter stand-in), `canvas.py`, `fonts.py`, `colors.py`, `widget_base.py`, `loader.py`, `host.py`, `adapter.py`, `qt/` (view, painter, ChainControl backend), `qml/TkWidgetArea.qml` |
| `uniwidgets/ports/` | manual QML ports of Eka Press, Q-4 and Echo (until their declarations match them) |
| `declarations/`, `examples/` | declaration bundles |
| `tools/` | `deploy.sh`, `convert_widgets.py`, `uw-check`; `vm/`: the Qt and Tk VMs, `mtouch.py` (a multitouch screen in a guest) |
| `pyproject.toml`, `Makefile` | build, install, check ([Installing / packaging](#installing--packaging)) |
| `tests/` | tests (core, Tk, Qt, declarations, shim, Steps; `fake_edrumsynth.py`: a fake sequencer panel); `tests/data/` plugin TTLs |
| `widgets/` | third-party widget repositories as submodules (dmtry3, eka, nicolaz71) |

## Writing a widget

See [docs/api.md](docs/api.md) and the examples. In short: derive `zw.Widget`, return a tree of
`Row`/`Column`/`Section` and components from `build()`, bind them by symbol (`zw.auto(sym)` picks
the component), export with `zynthian_widget_<name> = zw.export(Class)`, ship it as a
`zyngui:widget` bundle (`manifest.ttl` with `ui:binary`, `zyngui:apiVersion 1`, `zyngui:help`).
A panel that wants the whole width sets `sidebar = False` in the class: zynthian's control screen
then hides its controller column while the widget is shown (the knobs still turn the
controllers; a zynthian without the option keeps the column).
For data outside the plugin's ports (API 0.8; examples in [docs/api.md](docs/api.md#data-sources-api-08)):
`def tick(self, now)` polls a source on the UI tick; `self.invalidate(key)` or
`zw.Canvas(draw, gen=lambda: src.gen)` redraws when the data moved;
`self.set_virtuals([zw.Virtual("cutoff", lo=0, hi=127, label="Cutoff", on_set=send)])` gives
components and zynthian's knobs controls that aren't LV2 ports (`v.update(value=x)` from the
source); `on_touch=f(event, x, y, tid)` on a `Canvas` or `DisplayList` reports touches with
coordinates; `zw.DisplayList(lambda: (gen, data))` draws an "ED" display list (Anton's Lua
widgets) in both UIs.
Check it: `tools/uw-check BUNDLE --ttl PLUGIN.ttl --shots DIR` (images of both backends).

## How it plugs into zynthian

- **Tk UI** (upstream, e.g. tomita): nothing to change. zynthian loads the bundle's module and
  creates the class `zw.export` returned. The library has to be importable: `tools/deploy.sh` puts
  it on `PYTHONPATH` in zynthian's `zynthian_custom_config.sh`.
- **Qt UI**: zynthian-ui's hook ([github.com/hjanetzek/zynthian-ui](https://github.com/hjanetzek/zynthian-ui)
  `main`: `zynqt/widget_shim.py` and a few lines in
  `ChainControl`, `ZynUI._run_cuia`, `ChainControlScreen.qml`, `ControlGrid.qml`, `ThemeBase.qml`)
  loads `uniwidgets.hook` when **`ZYNTHIAN_QT_WIDGET_SHIM`** names the directory that holds the
  `uniwidgets` package, else `uniwidgets.hook` from Python's path (a system install). For a page whose processor
  has a widget the Qt UI has no view for, the view shows, in this order: a manual port registered
  for the plugin URI, a declaration (the module imports uniwidgets and exports a `zw.Widget`),
  else the Tk widget on the shim. Unset, such widgets show the "can't show" note.

### The shim in the Qt UI

A page whose widget runs on the shim gets `widgetType` "tk": the shim creates the widget (one per
processor with `MULTI_INSTANCE`), the 50 ms refresh calls its `update()`, knobs, switches and
CUIAs go to the widget first (`zynpot_cb`, `switch`, `cuia_*`), as in Tk. The stock widgets are
unchanged.

#### Placement (for testing)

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

#### Other settings

| Variable | Default | |
|---|---|---|
| `ZYNTHIAN_QT_TK_POINT_SCALE` | 1.333 (96 dpi / 72) | Tk font points -> pixels, as zynthian's Tk on X11 |
| `ZYNTHIAN_QT_TK_WIDGET_FPS` | 0 (every 50 ms tick) | caps the widgets' `update()` rate (the throttle) |
| `ZYNTHIAN_QT_TK_ANTIALIAS` | 1 | QPainter antialiasing (0: faster, Tk-like hard edges) |
| `ZYNTHIAN_QT_TK_RENDER_TARGET` | image | `fbo`: paint into an OpenGL framebuffer object (faster where the GL scene graph runs) |
| `ZYNTHIAN_QT_TK_STATS` | - | a file: the shim's timings as JSON every 2 s |

Fonts: the widgets use `zynthian_gui_config.font_family` (Audiowide) and their own families.
Audiowide is installed in the zynthian Qt image (`/usr/share/fonts/zynthian/Audiowide`); a missing family falls
back to Qt's substitute (other metrics, the widgets that `measure()` text adapt).

### The converter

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
symlinks). The bundles serve Tk zynthian too (in the zynthian Qt image the `zynthian-ui-tomita`
package's LV2_PATH lacks `lv2-widgets`: use `-o ~/.local/share/zynthian/plugins/lv2` there).

## Developing on the host

Widgets can be written and tried on a desktop before going near a zynthian:

1. **Tools:** `uv` (Python 3.11+, PySide6 on demand), a JACK server (PipeWire with `pw-jack`),
   the plugin installed on the LV2 path (`~/.lv2` or `LV2_PATH`), and zynthian's jalv for output
   values (meters, readbacks): `git clone -b nura https://github.com/hjanetzek/jalv && cd jalv &&
   meson setup build -Dgtk3=disabled -Dqt5=disabled && ninja -C build`, then
   `export UW_JALV=$PWD/build/jalv` (stock jalv's console reports wrong output values).
2. **Write** the declaration in `declarations/<plugin>-zyngui.lv2/` ([docs/api.md](docs/api.md),
   or let the skill `uniwidgets-widget` start it from the plugin's TTL).
3. **Check** it: `tools/uw-check declarations/<plugin>-zyngui.lv2 --ttl <bundle>/<plugin>.ttl`.
4. **Look at it** in the runner, on fake values first, then on the real plugin:
   ```sh
   uv run --with PySide6 python -m uniwidgets.standalone <plugin URI> --demo
   uv run --with PySide6 python -m uniwidgets.standalone <plugin URI> --theme enterprise --connect
   ```
   (`--theme tk|classic|enterprise`, `--size WxH`, `--shot file.png --quit 3` for screenshots;
   connect MIDI to `zw_<name>` in your patchbay.) Details and troubleshooting:
   [docs/runner.md](docs/runner.md).
5. **Test**: see [Running the tests](#running-the-tests).
6. **On zynthian**: `tools/deploy.sh` to a device, or one of the VMs below, for the real UIs with
   encoders, MIDI learn and the touch screen.

## Try zynthian's Qt UI in a VM

`tools/vm/qt_vm.sh` runs zynthian's QEMU image (Arch Linux x86_64 with zynthian's Qt Quick UI
in a kiosk, PipeWire, webconf; [about the image](https://github.com/hjanetzek/arch-builds/blob/main/docs/qemu-image.md),
rebuilt weekly and after zynthian-ui releases) in QEMU/KVM on a Linux desktop, in a window at
the V5's 800x480. Needs: QEMU 5.1+ with OpenGL (virtio-vga-gl) and `qemu-img` (on Arch
`qemu-desktop`, on Debian/Ubuntu `qemu-system-x86 qemu-system-gui qemu-system-modules-opengl
qemu-utils`), OVMF (`edk2-ovmf` / `ovmf`), `curl`, an SSH key in `~/.ssh`, `/dev/kvm`, a GPU with a
DRM render node (`/dev/dri/renderD*`: the guest renders through it) and about 5 GB of disk.

Both VM scripts keep their VM in a directory under `ZYN_VM_BASE` (the directory for VM disks,
default `~/.cache`): `uniwidgets-vm` and `uniwidgets-tk-vm`; `-d DIR` (or `UW_VM_DIR`,
`UW_TK_VM_DIR`) picks another one.

```
tools/vm/qt_vm.sh start            # first time: downloads the image (1.7 GB) to $ZYN_VM_BASE/uniwidgets-vm
tools/vm/qt_vm.sh -R 1024x600 start   # another screen size
tools/vm/qt_vm.sh status           # ports; ssh [CMD], shot [FILE], upgrade, stop
```

The download is checked against its `.sha256` and stays as it is: the VM runs on an overlay
(`-r` starts a fresh one, `-r -n` downloads a newer image first, `-i FILE` uses a downloaded
`.qcow2`). The first start logs in with the image's password (user `user`, password
`raspberry`), installs your SSH key, passwordless sudo for `user` and python-evdev (for
`mtouch.py`, below), then prints how to connect: `ssh -p 2222 user@127.0.0.1`, webconf on
http://127.0.0.1:8080, OSC on udp 1370 (ports with `-p`: SSH 2222, the others shifted alike).
The UI's websocket listens inside the VM only; from the host it goes through webconf's bridge,
`ws://127.0.0.1:8080/zynws`. `-H` runs it without a window. `upgrade` runs `pacman -Syu` (Arch
and the zynthian packages). zynthian's factory content packs (about 2 GB, the SFZ chains of some
factory snapshots) are not in the image: `tools/vm/qt_vm.sh ssh sudo zynthian-factory-content`.

The image has a uniwidgets package already. Put your checkout into it and open a widget:

```
tools/deploy.sh -V                 # the library, declarations and widget bundles; restarts the UI
```

(The package's own declaration bundles in `/usr/lib/lv2` are moved aside meanwhile, the same
widget twice would leave none; `tools/deploy.sh -V -x` puts them back.) In the UI add a chain:
Instrument > Ultramaster KR-106. The image enables only a few engines: in the engine list a bold
push (long press) shows all of them, a push enables one, BACK returns. Its control screen shows
the KR-106 declaration, drawn in QML. Shell, logs and a screenshot: `tools/vm/qt_vm.sh ssh`,
`tools/vm/qt_vm.sh shot kr106.png`.

### Touch and multitouch in a VM

QEMU's mouse is one pointer, and cage / wlroots have no virtual touch protocol. `tools/vm/mtouch.py`
makes a multitouch touchscreen inside the guest (uinput, python-evdev: installed by `qt_vm.sh`;
elsewhere `pacman -S python-evdev` / `apt install python3-evdev`); libinput takes it for a real one, so touches go through the
compositor as on a device. It runs a list of finger commands: `down:F,X,Y`, `move:F,X,Y[,MS[,N]]`,
`up:F`, `tap:F,X,Y[,MS]`, `drag:F,X0,Y0,X1,Y1[,MS]`, `sleep:MS` (F: finger 0..9, screen pixels,
`-W`/`-H` the screen size, default 800x480; `-h` for more):

```
scp -P 2222 tools/vm/mtouch.py user@127.0.0.1:/tmp/
ssh -p 2222 user@127.0.0.1 sudo python3 /tmp/mtouch.py \
    down:0,400,300 move:0,400,250,300 tap:1,100,60 tap:1,160,60 move:0,400,200,300 up:0
```

(finger 0 holds and moves a fader while finger 1 taps two buttons). The device lives as long as
the command, and the ssh session's processes end with it: for screenshots while fingers are
held, keep the ssh command running in the background on the host.

### Upstream's Tk UI in a VM

`tools/vm/tk_vm.sh` builds upstream's own x86_64 zynthian (the "virtual zynthian": Debian trixie
plus zynthian-sys' `setup_system_lxc_64bit_trixie.sh`, branch tomita by default), headless, the UI
in a browser through KasmVNC. **Building takes 1-2 hours** (and about 20 GB of disk); after
that it starts in a minute. Needs QEMU, OVMF, `curl`, `mtools`, `dosfstools`, an SSH key, `/dev/kvm`.

```
tools/vm/tk_vm.sh setup            # build (resumes when interrupted), then: start, stop, status, reset
tools/deploy.sh -Z -H 127.0.0.1 -P 2272
```

The UI: https://127.0.0.1:8472 (root / `opensynth`), webconf http://127.0.0.1:8172, SSH
`tools/vm/tk_vm.sh ssh`.

A second Tk VM from a built one, without building again: copy the built disk into a new
directory as its `zos.img` (and as its `zos-built.img`, for `reset`), with the cloud-init seed
and the UEFI variables, then start it with its own directory and port:

```
mkdir NEW && for f in zos.img zos-built.img; do cp --sparse=always --reflink=auto OLD/zos-built.img NEW/$f; done
cp OLD/seed.img OLD/OVMF_VARS.fd NEW/
tools/vm/tk_vm.sh -d NEW -p 2282 start     # webconf, KasmVNC and OSC ports shift with -p
```

## Trying it on a device or VM

```
tools/deploy.sh [-H HOST] [-u USER] [-P PORT] [-V] [-Z] [-k] [-n]   # default: see below
tools/deploy.sh -Z                                                  # ZynthianOS: root@zynthian.local
tools/deploy.sh ... -x                                              # remove it all again
```

The default target is a stock ZynthianOS (tomita) device, `root@zynthian.local`. Your own
default goes in `tools/deploy.env` (not in git; copy `tools/deploy.env.example`): `UW_HOST`,
`UW_USER`, `UW_PORT` and `UW_LAYOUT` (`auto`, the default; `xdg`; `zynthianos`). Options override
it; `-Z` ignores it.

Copies the library, the declarations and the widget sources to the device, runs the converter
there (the declarations instead of the third-party widgets they replace, the bundles listed for
`-x`), sets `ZYNTHIAN_QT_WIDGET_SHIM` and `PYTHONPATH` in zynthian's custom config and restarts
zynthian (RESTART_UI). No sudo, except for the bundles of an installed uniwidgets package that
the deployed ones replace: with passwordless sudo (the VM of `qt_vm.sh`) they go to
`/var/lib/uniwidgets-deploy/shadowed` until `-x`, else a warning. The layout is detected on the device: ZynthianOS when
`$ZYNTHIAN_CONFIG_DIR` (default `/zynthian/config`) holds `zynthian_envars.sh` (sourced, for
`ZYNTHIAN_PLUGINS_DIR` and `LV2_PATH`), else XDG paths in the home directory (the zynthian Qt
image, desktops):

| | XDG (the Qt image) | ZynthianOS (upstream) |
|---|---|---|
| login | `-H`/`-u` or `tools/deploy.env` | `root@zynthian.local` (the default; `-Z`) |
| library | `~/.local/share/uniwidgets` | `$ZYNTHIAN_PLUGINS_DIR/uniwidgets` (`/zynthian/zynthian-plugins/uniwidgets`) |
| bundles | `~/.local/share/zynthian/plugins/lv2-widgets` | `$ZYNTHIAN_PLUGINS_DIR/lv2-widgets` (on upstream's `LV2_PATH`; `lv2.stamp` touched) |
| settings | `~/.config/zynthian/zynthian_custom_config.sh` | `$ZYNTHIAN_CONFIG_DIR/zynthian_custom_config.sh` (sourced by `zynthian.sh`) |
| Python path | `PYTHONPATH` in the settings | the same, and `uniwidgets.pth` in the venv's site-packages (`/zynthian/venv/lib/python3.*/site-packages`): launchers that skip `zynthian.sh`, e.g. upstream's x86_64 "virtual zynthian" service, don't read the settings |

For a local VM (`-H 127.0.0.1`) the host key isn't checked: `-V` is the Qt VM of
`tools/vm/qt_vm.sh`, `-Z -H 127.0.0.1 -P 2272` the Tk VM of `tools/vm/tk_vm.sh`. The Qt UI needs a zynthian-ui with the hook
(github.com/hjanetzek/zynthian-ui `main`); the Tk UI needs nothing else.

## Installing / packaging

For a distribution package (Nura apk, Arch PKGBUILD) or a system-wide install, from a source tree,
without network:

```sh
make                                      # python -m build --wheel --no-isolation -> dist/*.whl
make install DESTDIR="$pkgdir" PREFIX=/usr
```

`make install` puts the Python part in with `python -m installer` (the wheel) and copies what a
wheel can't place. With `PREFIX=/usr`:

| path | what |
|---|---|
| `/usr/lib/python3.X/site-packages/uniwidgets/` (+ `uniwidgets-<version>.dist-info/`) | the package, its QML files inside it |
| `/usr/bin/uw-check`, `/usr/bin/uniwidgets-run` | `python -m uniwidgets.check`, `python -m uniwidgets.standalone` (the runner) |
| `/usr/lib/lv2/<name>-zyngui.lv2/` | the declarations as `zyngui:widget` bundles (`manifest.ttl`, module, help page): zynthian's LV2 scan finds them on its `LV2_PATH`; their plugins come from their own packages |
| `/usr/share/licenses/uniwidgets/LICENSE` | GPL-3.0-or-later (the KR-106 bundle carries its own `LICENSE.txt`) |

`LV2DIR`, `LICENSEDIR` and `PYTHON` can be overridden. Why two tools: `pyproject.toml`
(setuptools) is the standard way distributions build Python packages (`build` + `installer`), but a
wheel can't put files into `$PREFIX/lib/lv2`; the Makefile adds those and is the one documented entry.
`pip install .` alone gives the package and the two commands, without the declarations.

`make check` needs no display: `uw-check` on every declaration against its test TTL in
`tests/data/` (python3 only), then `pytest` on `tests/` with `QT_QPA_PLATFORM=offscreen` (needs
pytest; the Qt tests are skipped without PySide6).

Dependencies:
- build: python3 (3.11+), setuptools (61+), `build`, `installer`;
- run: python3; **PySide6 >= 6.8** for the Qt parts (zynthian's Qt UI, the runner, images in
  uw-check), optional for zynthian's Tk UI; lilv (python3-lilv) optional (the runner reads a
  plugin's ports with it, else from its TTL); jalv for the runner's LV2 backend.

zynthian-ui's Qt UI loads `uniwidgets.hook` from Python's path when `ZYNTHIAN_QT_WIDGET_SHIM` is
unset, so a system install needs no setting; the Tk UI imports `uniwidgets` from the declaration
modules. The version is `uniwidgets.__version__`.

## Manual QML ports

`uniwidgets/ports/` holds hand-written Qt Quick versions of some widgets; the view
shows a port instead of the Tk widget when one is registered for the processor's plugin URI
(`ports/__init__.py`, `REGISTRY`). Each port is a package with a model (`model.py`, a
`ports.base.PortModel`: controllers, monitors, control pages, one state map per refresh, curves
computed in Python per plot size), its pure logic (`logic.py`, tested without Qt) and its QML.
Reusable QML pieces are in `uniwidgets/qt/qml/` (`PortTheme` maps zynthian-ui's `Theme` tokens,
`Panel`, `TouchButton` with long press, `LevelMeter`, `Polyline` on Shapes, `Handle`,
`ValueBar`, `GridLines`); zynthian-ui passes the theme to the area (`theme`). Ported so far: Eka Press, Q-4 and Echo (dmtry3/zynthian-eka,
GPL-3.0-or-later, "Eka by dmtry3"; the ports are reimplementations, the DSP-mirroring math
follows the Eka sources).

| Variable | Default | |
|---|---|---|
| `ZYNTHIAN_QT_WIDGET_PORTS` | 1 | `0`: no ports (the shim shows the Tk widgets); `eka_q4,eka_echo`: only those; `-eka_press`: all but those |

For the software renderer, keep moving parts in few scene graph nodes (one `Shape` with a
`PathMultiline` rather than many moving `Rectangle`s: each is a dirty region). Comparison with
the shim: with GPU rendering the ports cost 3-9 times less CPU than the shim; with the software
renderer they are about even.

## Running the tests

On any machine (pure Python, no Qt): `uv run --no-project --with pytest python -m pytest tests`.
With the Qt backend and the images: `uv run --no-project --with pytest --with "pyside6-essentials==6.12.*"
python -m pytest tests` (`UW_SHOTS=DIR` writes PNGs of both backends). The shim's widgets whose
plugin TTL is on the LV2 path get its controllers; three Eka widgets need a configured zynthian
(`ZYNTHIAN_WIDGET_TESTS_FULL=1`). `python tests/headless.py [widget.py...]` prints the shim's item
counts and timings; `python tests/bench_paint.py [WxH] [widget.py...]` the paint cost.

Looks and touch are checked in the VMs of `tools/vm/` (below), with upstream's Tk UI as the
reference next to the Qt UI.

## Licensing

- The library, the shim, the converter and the tests: GPL-3.0-or-later (as zynthian-ui). They
  contain no code of the third-party widgets. Declarations: the author's choice within the GPL
  (the KR-106 and Eka Q-4 declarations GPL-3.0-or-later with the originals' attributions; the
  eDrumSynth declaration GPL-3.0-only, as mdt-lv2).
- dmtry3/zynthian-ui-synths has **no licence**: it is only referenced as a submodule, never
  copied into this repository; the converter reorganises the files on the user's own machine.
  Don't package or redistribute its widgets until the author adds a licence.
- dmtry3/zynthian-eka (GPL-3.0-or-later, "Eka by dmtry3") and Nicolaz71/zynthian-widgets
  ("Ultramaster KR-106 UI by Nicola Sulas (Nicolaz71)", GPL-3.0): may be packaged, run and
  ported with their notices and licences kept.
