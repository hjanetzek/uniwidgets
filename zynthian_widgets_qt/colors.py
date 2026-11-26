"""Tk colour specifications: "#rgb", "#rrggbb", "#rrrgggbbb", "#rrrrggggbbbb", X11 names
("white", "gray20", "dark slate gray"). "" means none (no fill / no outline)."""

import functools

# The X11 names the widgets are likely to use (Tk knows the whole rgb.txt); the gray/grey
# 0..100 levels are computed. Unknown names: None (the painter asks Qt, which knows the SVG
# names, a superset of the common X11 ones).
_NAMES = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 255, 0),
    "blue": (0, 0, 255), "yellow": (255, 255, 0), "cyan": (0, 255, 255), "magenta": (255, 0, 255),
    "orange": (255, 165, 0), "purple": (160, 32, 240), "gray": (190, 190, 190), "grey": (190, 190, 190),
    "darkgray": (169, 169, 169), "darkgrey": (169, 169, 169), "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211), "dimgray": (105, 105, 105), "dimgrey": (105, 105, 105),
    "darkred": (139, 0, 0), "darkgreen": (0, 100, 0), "darkblue": (0, 0, 139), "navy": (0, 0, 128),
    "gold": (255, 215, 0), "pink": (255, 192, 203), "brown": (165, 42, 42), "silver": (192, 192, 192),
    "orangered": (255, 69, 0), "limegreen": (50, 205, 50), "skyblue": (135, 206, 235),
    "steelblue": (70, 130, 180), "slategray": (112, 128, 144), "darkslategray": (47, 79, 79),
    "darkorange": (255, 140, 0), "tomato": (255, 99, 71), "lime": (0, 255, 0),
}


@functools.lru_cache(maxsize=4096)
def parse(spec):
    """(r, g, b) with 8 bits per channel, or None for "" / None / an unknown name"""
    if spec is None:
        return None
    s = str(spec).strip()
    if not s:
        return None
    if s.startswith("#"):
        h = s[1:]
        n = len(h)
        if n in (3, 6, 9, 12):
            d = n // 3
            try:
                vals = [int(h[i * d:(i + 1) * d], 16) for i in range(3)]
            except ValueError:
                return None
            if d == 1:
                return tuple(v * 17 for v in vals)
            # Tk: the most significant 8 bits of each channel
            return tuple(v >> (4 * d - 8) for v in vals)
        return None
    key = s.lower().replace(" ", "")
    if key in _NAMES:
        return _NAMES[key]
    for prefix in ("gray", "grey"):
        if key.startswith(prefix) and key[len(prefix):].isdigit():
            level = int(key[len(prefix):])
            if 0 <= level <= 100:
                v = int(level * 255 / 100 + 0.5)
                return (v, v, v)
    return None


def winfo_rgb(spec):
    """Tk's winfo_rgb: 16 bits per channel (black for unknown names: Tk raises TclError)"""
    rgb = parse(spec)
    if rgb is None:
        if str(spec).strip():
            from zynthian_widgets_qt.tk import TclError
            raise TclError(f'unknown color name "{spec}"')
        rgb = (0, 0, 0)
    return tuple(v * 257 for v in rgb)
