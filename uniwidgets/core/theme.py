# SPDX-License-Identifier: GPL-3.0-or-later
"""Colours as roles: a declaration names a role ("text", "select", ...), each backend maps it to its
theme (Qt: PortTheme from zynthian-ui's Theme; Tk: zynthian_gui_config). Colours that carry
meaning (synth panel bands, EQ bands) are zw.Color("#rrggbb"), kept in every theme.

Semantic roles say what a control means, so each theme can colour it: mute, solo, active (lit /
engaged), warning, alert, play, record, and group_1 .. group_6 (families for grouping controls,
e.g. voices or bands). host: zynthian's own buttons in a widget (Z, MIDI learn, options), one
colour that sets them apart from the plugin's controls. The state roles (STATE_ROLES) draw a switch that is off neutral (an outline
in text_off) and fill only when on: seven muted-looking red rings no longer say "all muted".

Palette roles (API 0.9): the Electra One's named colours as a theme has them, as zynthian-ui's
Qt themes (ThemeBase.qml paletteWhite .. palettePurple, paletteBackground) colour Electra / Anton
pages: palette_white (default the theme's text), palette_red, palette_orange, palette_blue,
palette_green, palette_purple (default the Electra's own colours, PALETTE_DEFAULTS),
palette_background (default the theme's panel: a Grid cell's background). PALETTE_HEX maps the
editor's six colours ("RRGGBB" upper case) to them: palette_color(hex)."""

GROUPS = 6
ROLES = (
    "background", "panel", "panel_line", "text", "text_off", "label", "accent", "select",
    "select_text", "frame_active", "button", "button_text", "on_text", "line", "fill", "bar",
    "grid", "zero", "meter_low", "meter_high", "bypass", "track", "divider",
    "mute", "solo", "active", "warning", "alert", "play", "record", "value", "host",
) + tuple(f"group_{i}" for i in range(1, GROUPS + 1)) + (
    "palette_white", "palette_red", "palette_orange", "palette_blue", "palette_green", "palette_purple",
    "palette_background",
)
# The Electra's named colours: palette index 0..5 -> role (16, BACKGROUND, is a cell's background)
PALETTE_ROLES = ("palette_white", "palette_red", "palette_orange", "palette_blue", "palette_green",
                 "palette_purple")
# the editor's six colours ("RRGGBB" upper case) -> their roles (zynthian-ui Theme.paletteColors)
PALETTE_HEX = {"FFFFFF": "palette_white", "F45C51": "palette_red", "F49500": "palette_orange",
               "529DEC": "palette_blue", "03A598": "palette_green", "C44795": "palette_purple"}
# the roles' defaults where a theme doesn't set them (ThemeBase.qml): the Electra's own colours;
# palette_white is the theme's text and palette_background its panel (palette_defaults)
PALETTE_DEFAULTS = {"palette_red": "#f45c51", "palette_orange": "#f49500", "palette_blue": "#529dec",
                    "palette_green": "#03a598", "palette_purple": "#c44795"}
STATE_ROLES = ("mute", "solo", "active", "warning", "alert", "play", "record")


def off_neutral(c):
    """A switch in this role or colour is neutral while off (STATE_ROLES)"""
    return c in STATE_ROLES


class Color(str):
    """A fixed colour "#rrggbb" (contrast=True: text on it picks black or white)"""

    def __new__(cls, value, contrast=False):
        value = str(value).strip()
        if not (value.startswith("#") and len(value) in (4, 7)):
            raise ValueError(f"zw.Color needs '#rgb' or '#rrggbb', not {value!r}")
        if len(value) == 4:
            value = "#" + "".join(c * 2 for c in value[1:])
        obj = super().__new__(cls, value.lower())
        obj.contrast = contrast
        return obj

    def text_color(self):
        r, g, b = (int(self[i:i + 2], 16) for i in (1, 3, 5))
        return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def palette_defaults(text, panel):
    """The palette roles' default colours for a theme with this text and panel colour"""
    return dict(PALETTE_DEFAULTS, palette_white=text, palette_background=panel)


def palette_color(hexc):
    """A preset's colour ("RRGGBB" or "#rrggbb"; empty: white) as Electra pages colour it: one of
    the editor's six -> its palette role, any other -> that zw.Color, one that isn't a colour ->
    palette_white (zynthian-ui Theme.paletteColor)"""
    k = str(hexc or "").strip().lstrip("#").upper()
    if not k:
        return "palette_white"
    if k in PALETTE_HEX:
        return PALETTE_HEX[k]
    try:
        return Color("#" + k)
    except ValueError:
        return "palette_white"


def role(name):
    """A theme role by name (checked)"""
    if name not in ROLES:
        raise ValueError(f"unknown role {name!r} (roles: {', '.join(ROLES)})")
    return name


def is_color(c):
    return isinstance(c, str) and c.startswith("#")


def check(c, what="colour"):
    """A role name or a '#rrggbb' colour, else ValueError"""
    if c is None or is_color(c) or c in ROLES:
        return c
    raise ValueError(f"{what}: {c!r} is neither a role nor a zw.Color")


def resolve(c, table, default="text"):
    """A role or colour -> '#rrggbb' through a backend's role table"""
    if c is None:
        c = default
    if is_color(c):
        return str(c)
    return table.get(c) or table.get(default) or "#ffffff"


def text_on(c, table):
    """The text colour on a fill of c (a lit button, a section band)"""
    if isinstance(c, Color) and c.contrast:
        return c.text_color()
    hexc = resolve(c, table)
    try:
        return Color(hexc).text_color()
    except ValueError:
        return table.get("on_text", "#000000")


def blend(a, b, t):
    """'#rrggbb' a..b at t (for derived shades)"""
    a, b = Color(a), Color(b)
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


# A light's brightness 0..255 (the levels FAINT 12, DIM 40, MID 96, LIT 255 of LED planes) as the
# share of its colour over the off colour: piecewise linear, so the levels stay apart on screen
LED_RAMP = ((0, 0.0), (12, 0.2), (40, 0.38), (96, 0.62), (255, 1.0))
LED_GLOW = 176          # from here up a light also glows (lit)


def led_alpha(level):
    try:
        v = max(0.0, min(255.0, float(level)))
    except (TypeError, ValueError):
        return 0.0
    if v <= 0:
        return 0.0
    for (a, fa), (b, fb) in zip(LED_RAMP, LED_RAMP[1:]):
        if v <= b:
            return round(fa + (fb - fa) * (v - a) / (b - a), 3)
    return 1.0


def luma(c):
    """'#rrggbb' -> its brightness 0..1 (to pick dark or light text on it)"""
    c = Color(c)
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.3 * r + 0.59 * g + 0.11 * b
