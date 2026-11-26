"""Tk font specifications and their metrics.

A Tk font is a tuple (family, size, style...), a string ("Audiowide 12 bold", "{DejaVu Sans} 9"),
a named font ("TkDefaultFont") or a tkinter.font.Font. Positive sizes are points, as Tk:
pixels = points × Tk's scaling (dpi / 72; 96 dpi → 1.333, zynthian's Tk on X11/XWayland),
negative sizes are pixels. The scaling is the setting ZYNTHIAN_QT_TK_POINT_SCALE.

Metrics come from a backend: Qt's QFontMetricsF when a QGuiApplication runs (the UI, the Qt
tests), else an approximation (headless tests: only relative checks are meaningful there)."""

import functools
import os
import re

DEFAULT_FAMILY = "Audiowide"
DEFAULT_SIZE = 10           # points (Tk's TkDefaultFont is about 9-10 points)


def point_scale():
    try:
        return float(os.environ.get("ZYNTHIAN_QT_TK_POINT_SCALE", "") or 96 / 72)
    except ValueError:
        return 96 / 72


class FontKey(tuple):
    """(family, pixel size, bold, italic, underline, overstrike): hashable, the painter's cache key"""
    __slots__ = ()

    def __new__(cls, family, px, bold=False, italic=False, underline=False, overstrike=False):
        return super().__new__(cls, (family, int(px), bool(bold), bool(italic), bool(underline), bool(overstrike)))

    family = property(lambda self: self[0])
    px = property(lambda self: self[1])
    bold = property(lambda self: self[2])
    italic = property(lambda self: self[3])
    underline = property(lambda self: self[4])
    overstrike = property(lambda self: self[5])


def _px(size):
    try:
        size = float(size)
    except (TypeError, ValueError):
        size = DEFAULT_SIZE
    if size < 0:
        return max(1, round(-size))
    if size == 0:
        size = DEFAULT_SIZE
    return max(1, round(size * point_scale()))


def _from_parts(family, size, styles):
    styles = [str(s).lower() for s in styles]
    return FontKey(family or default_family(), _px(size), "bold" in styles, "italic" in styles,
                   "underline" in styles, "overstrike" in styles)


def default_family():
    """zynthian's font family (zynthian_gui_config.font_family, ZYNTHIAN_UI_FONT_FAMILY)"""
    try:
        from zynthian_widgets_qt import loader
        return loader.gui_config().font_family
    except Exception:
        return os.environ.get("ZYNTHIAN_UI_FONT_FAMILY", DEFAULT_FAMILY)


# tkinter.font.Font objects by name (str(font) is its name, which widgets may pass on)
NAMED = {}

_TOKEN = re.compile(r"\{([^}]*)\}|(\S+)")


@functools.lru_cache(maxsize=2048)
def _parse_str(spec):
    tokens = [a if a else b for a, b in _TOKEN.findall(spec)]
    if not tokens:
        return _from_parts(None, DEFAULT_SIZE, ())
    family, rest = tokens[0], tokens[1:]
    size = DEFAULT_SIZE
    if rest and re.fullmatch(r"-?\d+(\.\d+)?", rest[0]):
        size, rest = rest[0], rest[1:]
    return _from_parts(family, size, rest)


def parse(spec):
    """The FontKey of a Tk font specification"""
    if spec is None or spec == "":
        return _from_parts(None, DEFAULT_SIZE, ())
    key = getattr(spec, "font_key", None)
    if key is not None:
        return key() if callable(key) else key
    if isinstance(spec, FontKey):
        return spec
    if isinstance(spec, tuple):
        try:
            return _parse_tuple(spec, point_scale(), default_family())
        except TypeError:
            pass
    if isinstance(spec, (tuple, list)):
        family = spec[0] if spec else None
        size = spec[1] if len(spec) > 1 else DEFAULT_SIZE
        styles = []
        for s in spec[2:]:
            styles.extend(str(s).split())
        return _from_parts(family, size, styles)
    s = str(spec)
    named = NAMED.get(s)
    if named is not None:
        return named.font_key()
    if s in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
             "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont", "TkFixedFont"):
        return _from_parts(None, DEFAULT_SIZE, ())
    return _parse_str(s)


@functools.lru_cache(maxsize=2048)
def _parse_tuple(spec, scale, family):
    """(cached per point scale and default family, which a test or the setting may change)"""
    fam = spec[0] if spec else None
    size = spec[1] if len(spec) > 1 else DEFAULT_SIZE
    styles = []
    for s in spec[2:]:
        styles.extend(str(s).split())
    return _from_parts(fam, size, styles)


# Metrics backends


class ApproxMetrics:
    """Without Qt: a proportional font approximation"""

    def measure(self, key, text):
        return round(0.6 * key.px * len(text) * (1.08 if key.bold else 1.0))

    def metrics(self, key):
        ascent = round(0.8 * key.px)
        descent = max(1, round(0.25 * key.px))
        return {"ascent": ascent, "descent": descent, "linespace": ascent + descent, "fixed": 0}


class QtMetrics:
    """QFontMetricsF of the font the painter draws with (the same QFont)"""

    def __init__(self):
        self._fonts = {}
        self._fm = {}

    def qfont(self, key):
        f = self._fonts.get(key)
        if f is None:
            from PySide6.QtGui import QFont
            f = QFont(key.family)
            f.setPixelSize(max(1, key.px))
            f.setBold(key.bold)
            f.setItalic(key.italic)
            f.setUnderline(key.underline)
            f.setStrikeOut(key.overstrike)
            f.setHintingPreference(QFont.PreferNoHinting)
            self._fonts[key] = f
        return f

    def fm(self, key):
        m = self._fm.get(key)
        if m is None:
            from PySide6.QtGui import QFontMetricsF
            m = QFontMetricsF(self.qfont(key))
            self._fm[key] = m
        return m

    def measure(self, key, text):
        return round(self.fm(key).horizontalAdvance(text))

    def metrics(self, key):
        m = self.fm(key)
        ascent, descent = round(m.ascent()), round(m.descent())
        return {"ascent": ascent, "descent": descent, "linespace": ascent + descent, "fixed": 0}


_backend = None


def backend():
    global _backend
    if _backend is None:
        try:
            from PySide6.QtGui import QGuiApplication
            _backend = QtMetrics() if QGuiApplication.instance() is not None else ApproxMetrics()
        except Exception:
            _backend = ApproxMetrics()
    return _backend


def set_backend(b):
    global _backend
    _backend = b


def measure(spec, text):
    return backend().measure(parse(spec), str(text))


def metrics(spec):
    return backend().metrics(parse(spec))
