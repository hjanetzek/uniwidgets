"""API 0.9: the palette roles (the Electra's named colours as the theme has them, as zynthian-ui's
Qt Grid colours Electra / Anton pages) and zw.DisplayList's default palette mapping onto them;
the core headless, the Tk role table, the Qt backend offscreen (zynthian's Theme.palette* tokens
read, else the Electra defaults) and the standalone themes."""

import struct
from types import SimpleNamespace

import pytest

import uniwidgets as zw
from uniwidgets.core import displaylist as D
from uniwidgets.core import theme as TH
from uniwidgets.core.draw import Graphics

PALETTE = ("palette_white", "palette_red", "palette_orange", "palette_blue", "palette_green", "palette_purple")
ELECTRA = {"palette_red": "#f45c51", "palette_orange": "#f49500", "palette_blue": "#529dec",
           "palette_green": "#03a598", "palette_purple": "#c44795"}


def build_list(width, height, ops):
    data = b"ED" + bytes([1, 16]) + struct.pack("<HHIHH", width, height, len(ops), 0, 0)
    for opcode, payload in ops:
        data += struct.pack("<HHI", opcode, 0, len(payload)) + payload
    return data


def colour(argb, idx=255):
    return struct.pack("<IB3x", argb, idx)


def fill(x, y, w, h):
    return (D.OP_FILL_RECT, struct.pack("<4f", x, y, w, h))


# The roles

def test_palette_roles():
    for r in PALETTE + ("palette_background",):
        assert TH.role(r) == r and r in zw.ROLES
        assert TH.check(r) == r
    assert TH.PALETTE_ROLES == PALETTE
    assert not any(TH.off_neutral(r) for r in PALETTE)
    d = TH.palette_defaults("#e0e0e0", "#3a424d")
    assert d == dict(ELECTRA, palette_white="#e0e0e0", palette_background="#3a424d")


def test_palette_color():
    """zynthian-ui Theme.paletteColor: the editor's six -> their roles, others raw, empty white"""
    six = {"FFFFFF": "palette_white", "F45C51": "palette_red", "F49500": "palette_orange",
           "529DEC": "palette_blue", "03A598": "palette_green", "C44795": "palette_purple"}
    for h, r in six.items():
        assert zw.palette_color(h) == r
        assert zw.palette_color("#" + h.lower()) == r
    for raw in ("5A5A5A", "262626", "#00ff00"):
        c = zw.palette_color(raw)
        assert isinstance(c, zw.Color) and c == "#" + raw.lstrip("#").lower()
    assert zw.palette_color("") == "palette_white" and zw.palette_color(None) == "palette_white"
    assert zw.palette_color("12345") == "palette_white"


def test_tk_role_table():
    """Tk: zynthian-ui's Qt tk theme (Theme.qml): Tk's nearest colours, white the text, the
    background the panel plates"""
    from uniwidgets.tk import role_table
    t = role_table(SimpleNamespace())
    assert set(TH.ROLES) <= set(t)
    assert (t["palette_white"], t["palette_red"], t["palette_orange"], t["palette_blue"], t["palette_green"],
            t["palette_purple"], t["palette_background"]) == (
        "#ffffff", "#ff0000", "#ff9000", "#19b1f7", "#00c000", "#ff00ff", "#3a424d")
    cfg = SimpleNamespace(color_tx="#eeeeee", color_on="#aa0000", color_alt2="#aa9000", color_midi="#0000aa",
                          color_hl="#00aa00", color_alt="#aa00aa", color_panel_bg="#202020")
    t = role_table(cfg)
    assert (t["palette_white"], t["palette_red"], t["palette_orange"], t["palette_blue"], t["palette_green"],
            t["palette_purple"], t["palette_background"]) == (
        "#eeeeee", "#aa0000", "#aa9000", "#0000aa", "#00aa00", "#aa00aa", "#202020")


# zw.DisplayList's default palette

def test_colour_map_default():
    m = D.colour_map(None, "palette_background")
    assert {i: m[i] for i in range(6)} == dict(enumerate(PALETTE))
    assert m[D.PALETTE_BACKGROUND] == "palette_background"
    assert D.colour_map(None, "panel")[16] == "panel"
    # an explicit palette keeps its own BACKGROUND, else bg
    assert D.colour_map({16: "#123456"}, "panel")[16] == "#123456"
    assert D.colour_map({4: "active"}, "panel") == {4: "active", 16: "panel"}
    assert D.colour_map(False, "panel") == {}


def test_render_palette_indices():
    """Indices 0..5 -> the palette roles, 16 -> the node's bg, raw ARGB as it is"""
    ops = []
    for idx in range(6):
        ops += [(D.OP_SET_COLOR, colour(0xFF000000, idx)), fill(idx, 0, 1, 1)]
    ops += [(D.OP_SET_COLOR, colour(0x00000000, D.PALETTE_BACKGROUND)), fill(0, 1, 1, 1),
            (D.OP_SET_COLOR, colour(0xFF5A5A5A)), fill(1, 1, 1, 1),
            (D.OP_SET_COLOR, colour(0xFF262626, 255)), fill(2, 1, 1, 1),
            (D.OP_SET_COLOR, colour(0x00000000)), fill(3, 1, 1, 1)]     # transparent raw: not drawn
    dl = D.decode(build_list(6, 2, ops))
    g = Graphics(6, 2)
    D.render(dl, g, 6, 2, D.colour_map(None, "#101010"))
    cols = [dict(i[2])["color"] for i in g.items if i[0] == "rect"]
    assert cols == list(PALETTE) + ["#101010", "#5a5a5a", "#262626"]


class Cell(zw.Widget):
    margin = 0
    API = (0, 9)
    data = b""
    bg = "palette_background"

    def build(self):
        return zw.DisplayList(lambda: (1, self.data), bg=self.bg)


def _green_list():
    """GREEN over the left half, BACKGROUND over the right half"""
    return build_list(2, 1, [(D.OP_SET_COLOR, colour(0xFF000000, 4)), fill(0, 0, 1, 1),
                             (D.OP_SET_COLOR, colour(0, D.PALETTE_BACKGROUND)), fill(1, 0, 1, 1)])


def test_runtime_default_palette():
    from uniwidgets import testing as T
    Cell.data = _green_list()
    rt, _ = T.instance(Cell, T.processor_from_ports("Cell", []), size=(200, 100))
    rt.tick()
    n = next(n for n in rt.nodes if n.kind == "displaylist")
    cols = [dict(i[2])["color"] for i in rt.drawings[n.id] if i[0] == "rect"]
    assert "palette_green" in cols and cols.count("palette_background") >= 1


# Qt: PortTheme reads zynthian's Theme.palette* tokens, else the Electra defaults

def _qt_colours(theme):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor
    from uniwidgets import testing as T
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    render.app()
    Cell.data = _green_list()
    p = T.processor_from_ports("Cell", [])
    m = DeclModel(Cell, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, size=(200, 100), theme=theme)
    m.set_processor(p)
    m.refresh()
    render.settle()
    img = render.grab(v)
    n = next(n for n in m.rt.nodes if n.kind == "displaylist")
    x, y, w, h = n.rect
    px = [QColor(img.pixel(QPoint(int(x + w * f), int(y + h / 2)))).name() for f in (0.25, 0.75)]
    colors = dict(m.colors())
    m.hide()
    return colors, px


def test_qt_zynthian_tokens():
    """In zynthian's Qt UI: the theme's palette* tokens (here a Slate-like override)"""
    theme = {"text": "#fafafa", "panel": "#1c1c1c", "paletteWhite": "#fafafa", "paletteRed": "#f45c51",
             "paletteOrange": "#f49500", "paletteBlue": "#529dec", "paletteGreen": "#11aa22",
             "palettePurple": "#c44795", "paletteBackground": "#1c1c1c"}
    colors, px = _qt_colours(theme)
    assert colors["palette_green"] == "#11aa22" and colors["palette_background"] == "#1c1c1c"
    assert px == ["#11aa22", "#1c1c1c"]


def test_qt_defaults():
    """A theme without the tokens (an older zynthian): the Electra's colours, white the text, the
    background the panel"""
    colors, px = _qt_colours({"text": "#eeeeee", "panel": "#303030"})
    assert {k: colors[k] for k in ELECTRA} == ELECTRA
    assert colors["palette_white"] == "#eeeeee" and colors["palette_background"] == "#303030"
    assert px == ["#03a598", "#303030"]


@pytest.mark.parametrize("name,expect", [
    ("ThemeTk", {"palette_green": "#00c000", "palette_red": "#ff0000", "palette_white": "#ffffff",
                 "palette_background": "#3a424d"}),
    ("ThemeClassic", dict(ELECTRA, palette_white="#ffffff", palette_background="#3a424d")),
    ("ThemeEnterprise", dict(ELECTRA, palette_white="#fe972c", palette_background="#16151b")),
])
def test_standalone_themes(name, expect):
    """uniwidgets.standalone's themes carry the tokens as zynthian-ui's themes have them"""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from uniwidgets.qt import render
    import uniwidgets.standalone as zs
    render.app()
    eng = QQmlEngine()
    zs.register_qml(eng)
    comp = QQmlComponent(eng)
    comp.setData(f"import UniWidgets.Standalone 1.0\n{name} {{}}\n".encode(), QUrl.fromLocalFile("/t.qml"))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    snake = {"palette_white": "paletteWhite", "palette_red": "paletteRed", "palette_orange": "paletteOrange",
             "palette_blue": "paletteBlue", "palette_green": "paletteGreen", "palette_purple": "palettePurple",
             "palette_background": "paletteBackground"}
    for k, v in expect.items():
        assert obj.property(snake[k]).name() == v, k
