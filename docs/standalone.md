# zynwidgets outside zynthian (`zynwidgets.standalone`)

A zynwidgets declaration needs a few things zynthian normally provides: a processor with
controllers (zctrls), an engine with monitors, a control screen for the encoder knobs, a clock,
the theme. `zynwidgets.standalone` provides them from one small interface, the **ParamModel**, so
any PySide6 QML app can show any declaration against any parameter source: an LV2 plugin on the
desktop (the bundled jalv backend, `zynwidgets.standalone.lv2`), a board over SysEx, a test fake.

```
 your backend ──ParamModel──> ParamProcessor (zctrls, engine, monitors)
                                   │
                         WidgetController (QObject: the runtime, DeclModel, tick)
                                   │
              QML:  WidgetPage { controller: ...; theme: "enterprise" }
```

State: API 0.3 (with the rest of zynwidgets, `zw.API`). Values are always **plugin units**: what an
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
    name: str                       # a display name ("AMYboard Macro Osc")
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

Port info helpers: `ports_from_ttl(path)` (zynwidgets' small TTL reader, no lilv) and
`ports_from_lilv(uri)` (when the Python `lilv` module is there; None otherwise).

`BaseParamModel(uri, name, ports, bundle_dir=None, midi_chan=0, rate=None)` keeps a value per input
symbol (the defaults to start with) and the monitors; a backend overrides `set()` (send, then
`super().set()`), and reports what arrives with `notify()` / `notify_monitors()` (below).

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

ParamZctrl          # zynthian's zctrl over one PortInfo: symbol, name, short_name, value_min/max/default,
                    # value, is_toggle, is_integer, is_logarithmic, ticks, labels, group_symbol/name,
                    # set_value(v, send=True) -> model.set(), nudge(), get_value2label(), ...
StandaloneControl   # zynthian's control screen without hardware: the four knob slots (unused unless
                    # the app maps something to them), no native pages, no MIDI learn / options

WidgetController(decl, model, parent=None)   # QObject, one per plugin instance
    .declModel      # the zynwidgets.qt.model.DeclModel for DeclView / WidgetPage
    .processor      # its ParamProcessor
    .refresh()      # one tick (WidgetPage's timer calls it every 50 ms)
    .zynpot(i, d)   # the encoder knobs, if the app has some (group knob i by d steps)
    .close()        # model.close()

find_declaration(uri, dirs=None) -> path | None   # declarations/*-zyngui.lv2 here, then
                    # ~/.local/share/zynthian/plugins/lv2-widgets and LV2_PATH: the bundle whose
                    # manifest.ttl names the URI
load_declaration(path) -> zw.Widget subclass
register_qml(engine=None)                         # once per process (idempotent): the QML types and,
                    # given a QQmlEngine, the import path of ZynWidgets.Standalone
```

`zynwidgets.testing` keeps its fakes (`Zctrl`, `Processor`, `FakeControl`, `ttl_ports`) and its
API; the parts both need live in the standalone module.

zynthian's own host buttons in a declaration (`NativeButton` "Z", `LearnButton`, `OptionsButton`)
are hidden in a WidgetPage by default (`hostButtons: false`; their space stays empty), and inert if
shown.

## The update contract and threads

All Qt and runtime objects live on the **GUI thread**. Per WidgetController:

| What | Who, when | Thread |
|---|---|---|
| tick (`refresh()`) | WidgetPage's Timer, every 50 ms while the page is visible | GUI |
| `model.set(sym, v)` | a user change: a drag (throttled to ≤ 25/s per control and on release), a tap, a knob, a declaration's `self.set()` / `pulse()` | GUI; must not block (queue to your transport) |
| `model.get(sym)` | when the adapter is built (initial values) | GUI |
| `model.monitors()` | each tick that is due at the declaration's `monitor_hz` (10-20 Hz), only while it reads monitors | GUI; return the cached latest values |
| `processor.notify(sym, v)` | the backend, whenever an input value changed on its side (MIDI CC, a preset, the board's knob, the plugin itself) | **any** thread (a lock; applied on the next tick) |
| `processor.notify_monitors(d)` | optional push of output values (merged into what `monitors()` returns) | any thread |
| `model.note(...)` | a pad press / release, a declaration's `self.note()` | GUI; must not block |

- The adapter writes a user change to its zctrl at once (the UI doesn't wait for an echo) and calls
  `set()`. An echo through `notify()` with the same value is harmless; a different value wins on
  the next tick (the plugin clamped or quantised it).
- Values that change in the backend reach the widget only through `notify()` (or `get()` at
  start): the adapter doesn't poll `get()`. A backend that can only poll polls on its own thread
  and calls `notify()` for what changed. Changes show within one tick (50 ms); `@zw.on_change`
  handlers run, and a declaration that built its tree on a value rebuilds.
- `set()` is never called for output ports.

## Embedding WidgetPage in an app

```python
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from zynwidgets import standalone as zs

app = QGuiApplication([])
engine = QQmlApplicationEngine()
zs.register_qml(engine)                     # before loading QML that imports ZynWidgets.Standalone

a = MyBoardModel("http://example.org/amy/macro_osc", ...)        # one ParamModel per instance
b = zs.lv2.Lv2Model.start("http://example.org/amy/modal_res")     # another, a host LV2 plugin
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
import ZynWidgets.Standalone 1.0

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
  from zynthian-ui). Only the tokens PortTheme reads matter (`background`, `widgetBackground`,
  `text`, `select`, `buttonOn`, `pillButtons`, `fontFamily`, `minLabelPx`, ...).
- The declaration is laid out for zynthian's widget area (590 x 440 reference, scaled to the
  page's size); keep a similar aspect.
- Process-wide: only `register_qml()` (once) and the declaration module cache (by file path and
  mtime). Nothing else is shared between instances.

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
  above, without the instance). The AMYboard declarations use the per-instance methods;
  `zw.ModelWidget` reads `models.json` through `self.plugin_file()` (cached per file path, so a
  host and a board instance of the same plugin may have different catalogues).

## Notes (pads)

`zw.Pad` / `zw.Pads` and `self.note(note, vel)` go to the instance's `model.note(on, note, vel,
chan)`: `on=True` with the pad's velocity at press, `on=False, vel=0` at release; `chan` from the
declaration's `note_chan()` (default the model's `midi_chan`). A model without `note()` drops them.
The LV2 backend has no MIDI path into jalv's console; it drops notes (the user's MIDI keyboard,
patched to the plugin's JACK MIDI input, plays it).

## The runner

```
python -m zynwidgets.standalone <plugin URI | bundle dir> [--theme tk|classic|enterprise] [--size 800x480] [--demo] [--connect]
```

Finds the declaration, starts the LV2 backend (jalv on JACK) and shows the page in a window.
`--demo`: fake values, no audio (outputs animate). `--connect`: connect the plugin's audio
outputs to the system playback (default: leave connections to the patchbay).
