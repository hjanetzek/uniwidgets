# uniwidgets outside zynthian (`uniwidgets.standalone`)

A uniwidgets declaration needs a few things zynthian normally provides: a processor with
controllers (zctrls), an engine with monitors, a control screen for the encoder knobs, a clock,
the theme. `uniwidgets.standalone` provides them from one small interface, the **ParamModel**, so
any PySide6 QML app can show any declaration against any parameter source: an LV2 plugin on the
desktop (the bundled jalv backend, `uniwidgets.standalone.lv2`), a board over SysEx, a test fake.

```
 your backend ──ParamModel──> ParamProcessor (zctrls, engine, monitors)
                                   │
                         WidgetController (QObject: the runtime, DeclModel, tick)
                                   │
              QML:  WidgetPage { controller: ...; theme: "enterprise" }
```

State: API 0.5 (with the rest of uniwidgets, `zw.API`). Values are always **plugin units**: what an
LV2 control port holds (an enum's `rdf:value`, a toggle's 0/1). Parameter names are **LV2 port
symbols**.

## The ParamModel

A backend implements this (a `typing.Protocol`; deriving `BaseParamModel` gives the optional parts
and a value cache):

```python
from dataclasses import dataclass, field

@dataclass
class PortInfo:
    symbol: str                     # the LV2 port symbol: the name declarations bind to
    name: str                       # human name (lv2:name)
    output: bool = False            # True: an output (monitor) port, read back, never set
    min: float = 0.0
    max: float = 1.0
    default: float = 0.0
    toggled: bool = False           # lv2:toggled
    integer: bool = False           # lv2:integer (or an enumeration)
    logarithmic: bool = False       # pprops:logarithmic
    trigger: bool = False           # pprops:trigger
    points: list[tuple[float, str]] = field(default_factory=list)  # enum (value, label), sorted by value
    group: str | None = None        # pg:group symbol
    group_name: str | None = None

class ParamModel(Protocol):
    uri: str                        # the plugin URI (declaration lookup, zw.ModelWidget's catalogue)
    name: str                       # a display name ("AMYX Macro Osc")
    bundle_dir: str | None          # the plugin's bundle directory, or None (no files)
    midi_chan: int                  # 0..15, the channel declarations' note() uses by default

    def ports(self) -> list[PortInfo]: ...        # inputs and outputs, in TTL order; fixed for the model's life
    def get(self, symbol: str) -> float: ...      # the current input value (cached: must not block)
    def set(self, symbol: str, value: float) -> None: ...   # a user change: send it (must not block)
    def monitors(self) -> dict[str, float]: ...   # the latest output port values (cached: must not block)

    # optional (BaseParamModel's defaults in brackets)
    def sample_rate(self) -> float | None: ...    # the rate this instance runs at [None: the fallbacks]
    def plugin_file(self, name: str) -> str | None: ...  # a file of the plugin's bundle [bundle_dir/name if it exists]
    def note(self, on: bool, note: int, vel: int, chan: int) -> None: ...  # audition pads [dropped]
    def close(self) -> None: ...                  # stop the transport / process [nothing]
```

Port info helpers: `ports_from_ttl(path)` (uniwidgets' small TTL reader, no lilv),
`bundle_info(bundle_dir, uri=None) -> (uri, name, ports)` (from a bundle's manifest and TTL files,
prefixed names and several plugins per file) and `ports_from_lilv(uri)` (when the Python `lilv`
module is there; None otherwise).

`BaseParamModel(uri, name, ports, bundle_dir=None, midi_chan=0, rate=None)` keeps a value per input
symbol (`values`, the defaults to start with) and the outputs (`mons`). A backend overrides `set()`
(send, then `super().set()`) and `close()`, keeps `mons` current (or pushes them), and reports input
changes from its side with **`self.changed(symbol, value)`**: it updates the cache and calls
`notify()` on every ParamProcessor made on the model (they `attach()` themselves). A model that
doesn't derive BaseParamModel calls `processor.notify()` itself.

```python
class BaseParamModel:
    values: dict[str, float]; mons: dict[str, float]; rate: float | None
    def attach(self, processor): ...             # by ParamProcessor
    def changed(self, symbol, value): ...        # any thread: cache + processors' notify()
```

## The adapters

```python
ParamProcessor(model: ParamModel, page_size=4)
    # what the runtime and DeclModel take as a zynthian processor:
    .controllers_dict  {symbol: ParamZctrl}        # inputs
    .engine            .monitors, .get_monitors_dict() -> model.monitors(), .plugin_url, .jackname
    .midi_chan, .name, .chain = None
    .get_ctrl_screens()                            # zynthian-style pages (pg:group or by fours)
    .sample_rate() -> float | None                 # the model's
    .plugin_file(name) -> str | None               # the model's
    .notify(symbol, value)                         # thread-safe: a value changed in the backend
    .notify_monitors({symbol: value})              # thread-safe: output values (push instead of poll)
    .sync()                                        # GUI thread: apply what notify() brought
                                                   # (WidgetController.refresh calls it)

ParamZctrl          # zynthian's zctrl over one PortInfo: symbol, name, short_name, value_min/max/default,
                    # value, is_toggle, is_integer, is_logarithmic, ticks, labels, group_symbol/name,
                    # set_value(v, send=True) -> model.set(), nudge(), get_value2label(), ...
StandaloneControl   # zynthian's control screen without hardware: the four knob slots (unused unless
                    # the app maps something to them), no native pages, no MIDI learn / options

WidgetController(decl, model, parent=None, host_tools=False)   # QObject, one per plugin instance
    .declModel      # the uniwidgets.qt.model.DeclModel for DeclView / WidgetPage
    .processor      # its ParamProcessor; .runtime: the core's Instance
    .refresh()      # one tick (WidgetPage's timer calls it every 50 ms)
    .zynpot(i, d)   # the encoder knobs, if the app has some (group knob i by d steps)
    .close()        # model.close()

find_declaration(uri, dirs=None) -> path | None   # declarations/ and examples/ here, then
                    # $ZYNTHIAN_PLUGINS_DIR/lv2-widgets, ~/.local/share/zynthian/plugins/lv2-widgets
                    # and the LV2 path: the zyngui:widget bundle whose manifest.ttl names the URI
load_declaration(path) -> zw.Widget subclass
register_qml(engine=None)                         # once per process (idempotent): the QML types and,
                    # given a QQmlEngine, the import path of UniWidgets.Standalone
DemoModel(uri, name, ports, ...)                  # fake values: inputs keep what is set, outputs move
                    # (an output named after an input, mon_model_active / model, follows it)
generic.generic_widget(name, symbols)             # a plain page for a plugin without a declaration
```

`uniwidgets.testing` keeps its fakes (`Zctrl`, `Processor`, `FakeControl`, `ttl_ports`) and its
API; the parts both need live in the standalone module.

zynthian's own host buttons in a declaration (`NativeButton` "Z", `LearnButton`, `OptionsButton`)
are left out by default (`host_tools=False`: the runtime drops them and the spacer next to them
before layout, so the row's other children, usually the tabs, take the width). With
`host_tools=True` they are shown and inert (StandaloneControl has no pages, learn or options).
The encoder groups exist but nothing drives them unless the app calls `WidgetController.zynpot`.

## The update contract and threads

All Qt and runtime objects live on the **GUI thread**. Per WidgetController:

| What | Who, when | Thread |
|---|---|---|
| tick (`refresh()`) | WidgetPage's Timer, every 50 ms while the page is visible | GUI |
| `model.set(sym, v)` | a user change: a drag (throttled to ≤ 25/s per control and on release), a tap, a knob, a declaration's `self.set()` / `pulse()` | GUI; must not block (queue to your transport) |
| `model.get(sym)` | when the adapter is built (initial values) | GUI |
| `model.monitors()` | each tick that is due at the declaration's `monitor_hz` (10-20 Hz), only while it reads monitors | GUI; return the cached latest values |
| `model.changed(sym, v)` / `processor.notify(sym, v)` | the backend, whenever an input value changed on its side (MIDI CC, a preset, the board's knob, the plugin itself) | **any** thread (a lock; applied on the next tick) |
| `processor.notify_monitors(d)` | optional push of output values (merged into what `monitors()` returns) | any thread |
| `model.note(...)` | a pad press / release, a declaration's `self.note()` | GUI; must not block |
| `model.pid()` (optional) | a declaration's `self.plugin_pid()` (API 0.6): the process hosting the plugin, for data it shares by its pid (FM1Player's screen in `/dev/shm`). `Lv2Model`: its jalv's pid; `BaseParamModel`: None | GUI |

- The adapter writes a user change to its zctrl at once (the UI doesn't wait for an echo) and calls
  `set()` (only when the value changed; clamped to the port's range). A notified value for a
  symbol the user changed in the last 0.3 s is taken as an echo and ignored (a drag isn't pulled
  back by late replies); later ones win (the plugin clamped or quantised it).
- Values that change in the backend reach the widget only through `notify()` (or `get()` at
  start): the adapter doesn't poll `get()`. A backend that can only poll polls on its own thread
  and calls `notify()` for what changed. Changes show within one tick (50 ms); `@zw.on_change`
  handlers run, and a declaration that built its tree on a value rebuilds.
- `set()` is never called for output ports.

## Embedding WidgetPage in an app

```python
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from uniwidgets import standalone as zs

app = QGuiApplication([])
engine = QQmlApplicationEngine()
zs.register_qml(engine)                     # before loading QML that imports UniWidgets.Standalone

a = MyBoardModel("http://example.org/amy/macro_osc", ...)        # one ParamModel per instance
b = zs.lv2.Lv2Model.open("http://example.org/amy/modal_res")      # another, a host LV2 plugin
ca = zs.WidgetController(zs.load_declaration(zs.find_declaration(a.uri)), a)
cb = zs.WidgetController(zs.load_declaration(zs.find_declaration(b.uri)), b)
engine.setInitialProperties({"pages": [ca, cb]})
engine.load("main.qml")
app.exec()
```

```qml
// main.qml
import QtQuick
import QtQuick.Window
import UniWidgets.Standalone 1.0

Window {
    required property var pages
    width: 1200; height: 480; visible: true
    Row {
        anchors.fill: parent
        Repeater {
            model: pages
            WidgetPage {
                required property var modelData
                controller: modelData
                theme: "enterprise"          // "tk" (default), "classic", "enterprise", or a theme object
                width: parent.width / 2; height: parent.height
            }
        }
    }
}
```

- Several pages in one scene, side by side or in a `StackLayout` / tabs, each with its own
  controller and ParamModel. A hidden page (`visible: false`) stops its timer.
- `theme`: a name, or any QtObject with zynthian-ui Theme token properties (`ThemeTk {}`,
  `ThemeClassic {}`, `ThemeEnterprise {}` are in the module; GPL-3.0-or-later, the values copied
  from zynthian-ui's Qt themes). Only the tokens PortTheme reads matter (`background`,
  `widgetBackground`, `text`, `select`, `buttonOn`, `pillButtons`, `fontFamily`, `minLabelPx`, ...;
  `uniwidgets/qt/qml/PortTheme.qml` has the list and defaults). Fonts: tk and classic use
  Audiowide, enterprise Antonio; where they aren't installed Qt substitutes (other metrics; the
  layout adapts). An app may install them or set its own `fontFamily`.
- Other WidgetPage properties: `interval` (the tick, 50 ms), `running` (default: `visible`).
- The declaration is laid out for zynthian's widget area (590 x 440 reference, scaled to the
  page's size); keep a similar aspect.
- Process-wide: `register_qml()` (once), the caches of declaration modules and of models.json
  catalogues (both by file path and mtime), and the optional fallbacks `zw.set_sample_rate` /
  `zw.set_file_resolver`. Everything else is per WidgetController.

## Sample rate and bundle files per instance

Declarations ask their own instance:

- `self.sample_rate()` (in a `zw.Widget`): the processor's `sample_rate()` (the ParamModel's),
  else `zw.set_sample_rate(r)` (a process default an app may set), else zynthian's JACK rate,
  else 48000.
- `self.plugin_file(name, bundle=None)`: the processor's `plugin_file(name)` (the ParamModel's:
  e.g. a board app returns its own copy of `models.json`), else a resolver set with
  `zw.set_file_resolver(f)` (`f(uri, name) -> path | None`, process-wide fallback), else zynthian's
  lilv world, else the LV2 path.
- `zw.sample_rate()` and `zw.plugin_file(uri, name)` stay for older declarations (the fallbacks
  above, without the instance). The AMYX declarations use the per-instance methods;
  `zw.ModelWidget` reads `models.json` through `self.plugin_file()` (cached per file path, so a
  host and a board instance of the same plugin may have different catalogues).

## Notes (pads)

`zw.Pad` / `zw.Pads` and `self.note(note, vel)` go to the instance's `model.note(on, note, vel,
chan)`: `on=True` with the pad's velocity at press, `on=False, vel=0` at release; `chan` from the
declaration's `note_chan()` (default the model's `midi_chan`). A model without `note()` drops them.
The LV2 backend has no MIDI path into jalv's console; it drops notes (the user's MIDI keyboard,
patched to the plugin's JACK MIDI input, plays it).

## A backend in a few lines (e.g. a board over SysEx)

```python
import threading
from uniwidgets import standalone as zs

class BoardModel(zs.BaseParamModel):
    """One plugin instance on the board: values out as SysEx, values and outputs back in"""

    def __init__(self, link, slot, uri, ttl, models_json=None):
        super().__init__(uri, name=uri.rsplit("/", 1)[-1], ports=zs.ports_from_ttl(ttl), rate=44100.0)
        self.link, self.slot, self.models_json = link, slot, models_json
        self.index = {p.symbol: i for i, p in enumerate(self.ports())}   # or the board's own ids
        self.symbol = {i: s for s, i in self.index.items()}
        link.subscribe(slot, self._on_sysex)          # called on the MIDI input thread
        self._poll = threading.Event()
        threading.Thread(target=self._poll_outputs, daemon=True).start()

    def set(self, symbol, value):                     # GUI thread: queue it, don't wait
        super().set(symbol, value)
        self.link.send_param(self.slot, self.index[symbol], value)

    def _on_sysex(self, msg):                         # any thread
        sym = self.symbol.get(msg.param)
        if sym in self.values:
            self.changed(sym, msg.value)              # a knob on the board, a preset: to the widget
        elif sym is not None:
            self.mons[sym] = msg.value                # an output port (model_active, levels)

    def _poll_outputs(self):                          # if the board doesn't push its outputs
        while not self._poll.wait(0.1):
            self.link.request_outputs(self.slot)

    def plugin_file(self, name):                      # e.g. the app's copy of models.json
        return self.models_json if name == "models.json" else None

    def note(self, on, note, vel, chan):
        self.link.send_note(chan, note, vel if on else 0)

    def close(self):
        self._poll.set()
        self.link.unsubscribe(self.slot)
```

Then `WidgetController(load_declaration(find_declaration(uri)), BoardModel(...))` and a
`WidgetPage { controller: ... }` per instance, as above.

## The LV2 backend (`uniwidgets.standalone.lv2`)

```python
Lv2Model.open(target, jalv=None, jack_name=None, monitor_hz=15, connect=False, pw_jack=None, midi_chan=0)
resolve(target) -> (uri, name, bundle_dir, ports)   # a URI on the LV2 path or a bundle directory
find_bundle(uri, dirs=None) -> bundle_dir | None
```

Each plugin runs as a **jalv** process on JACK, as in zynthian: `jalv -n zw_<name> -x URI`, under
`pw-jack` when it is installed (PipeWire's JACK; `pw_jack=False` for a JACK server). The bundle's
parent directory is put first on jalv's `LV2_PATH`. A user change is `set SYMBOL VALUE` on jalv's
stdin; a thread sends `monitors` at `monitor_hz` and another reads what jalv prints: input values it
reports become `changed()`, output values the monitors. The sample rate comes from jalv's
`Sample rate:` line. `close()` ends the process (SIGTERM, then SIGKILL after 3 s).

**Which jalv**: zynthian's jalv (github.com/zynthian/jalv; the `jalv` on zynthian and Nura systems)
prints `#CTR> i#sym=v` / `#MON> i#sym=v` and reports current output values. Stock jalv 1.10 answers
`monitors` with `sym = v` lines whose values are stale or belong to other ports (seen with 1.10.0):
values set fine, monitors (meters, a model's ACTIVE state) don't follow. The backend reads both and
warns once on the stock dialect. Pick the binary with `jalv=` or `UW_JALV`; zynthian's builds on a
desktop with meson (`meson setup build -Dgtk3=disabled -Dqt5=disabled -Dsuil=disabled
-Dportaudio=disabled && ninja -C build`, then `UW_JALV=build/jalv`).

Ports come from lilv when the Python bindings are there, else from the bundle's TTL. Audio and
MIDI connections are left to the patchbay (qpwgraph, Helvum, ...); `connect=True` links the audio
outputs to the default sink with `pw-link`. Keep the level low: nothing limits it.

## The runner

```
python -m uniwidgets.standalone <plugin URI | bundle dir> [--theme tk|classic|enterprise] [--size 800x480]
       [--demo] [--decl FILE] [--jalv PATH] [--no-pw-jack] [--connect] [--rate HZ] [--shot PNG] [--quit SEC] [-v]
```

Finds the declaration (or `--decl`), starts the LV2 backend and shows the page in a window. With
no declaration it shows a generic page (eight controls per tab). `--demo`: fake values, no audio
(outputs animate). `--connect`: link the audio outputs to the default sink (default: leave
connections to the patchbay). `--shot`: save a PNG of the window after `--quit` seconds and quit.
Ctrl-C ends it and its jalv.

```
UW_JALV=~/src/jalv/build/jalv python -m uniwidgets.standalone https://github.com/hjanetzek/amyx/dsp/macro_osc --theme enterprise
python -m uniwidgets.standalone /usr/lib/lv2/fil4.lv2 --demo
```
