"""tkinter.font for the shim: Font with measure / metrics / actual, from zynthian_widgets_qt.fonts"""

import itertools

from zynthian_widgets_qt import fonts as _fonts

NORMAL = "normal"
ROMAN = "roman"
BOLD = "bold"
ITALIC = "italic"

_count = itertools.count(1)


class Font:
    def __init__(self, root=None, font=None, name=None, exists=False, **options):
        if font is not None:
            key = _fonts.parse(font)
            self._opts = {"family": key.family, "size": -key.px,
                          "weight": BOLD if key.bold else NORMAL,
                          "slant": ITALIC if key.italic else ROMAN,
                          "underline": int(key.underline), "overstrike": int(key.overstrike)}
        else:
            self._opts = {"family": _fonts.default_family(), "size": _fonts.DEFAULT_SIZE,
                          "weight": NORMAL, "slant": ROMAN, "underline": 0, "overstrike": 0}
        self._opts.update(options)
        self.name = name or f"font{next(_count)}"
        _fonts.NAMED[self.name] = self

    def __str__(self):
        return self.name

    def __eq__(self, other):
        return isinstance(other, Font) and other.font_key() == self.font_key()

    def __hash__(self):
        return hash(self.name)

    def font_key(self):
        o = self._opts
        styles = []
        if str(o.get("weight", NORMAL)) == BOLD:
            styles.append("bold")
        if str(o.get("slant", ROMAN)) == ITALIC:
            styles.append("italic")
        if o.get("underline"):
            styles.append("underline")
        if o.get("overstrike"):
            styles.append("overstrike")
        return _fonts._from_parts(o.get("family"), o.get("size", _fonts.DEFAULT_SIZE), styles)

    def configure(self, **options):
        if not options:
            return dict(self._opts)
        self._opts.update(options)

    config = configure

    def cget(self, option):
        return self._opts.get(option)

    __getitem__ = cget

    def __setitem__(self, key, value):
        self._opts[key] = value

    def actual(self, option=None, displayof=None):
        d = dict(self._opts)
        if option is not None:
            return d.get(option)
        return d

    def copy(self):
        return Font(**self._opts)

    def measure(self, text, displayof=None):
        return _fonts.backend().measure(self.font_key(), str(text))

    def metrics(self, *options, **kw):
        m = _fonts.backend().metrics(self.font_key())
        if len(options) == 1:
            return m[options[0].lstrip("-")]
        if options:
            return {o.lstrip("-"): m[o.lstrip("-")] for o in options}
        return m


def families(root=None, displayof=None):
    try:
        from PySide6.QtGui import QFontDatabase, QGuiApplication
        if QGuiApplication.instance() is not None:
            return tuple(QFontDatabase.families())
    except Exception:
        pass
    return (_fonts.default_family(),)


def names(root=None):
    return tuple(_fonts.NAMED)


def nametofont(name, root=None):
    f = _fonts.NAMED.get(str(name))
    if f is None:
        f = Font(name=str(name))
    return f
