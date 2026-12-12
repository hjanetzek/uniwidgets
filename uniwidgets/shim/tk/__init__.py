"""A tkinter stand-in for zynthian widgets in the Qt UI: Frame and Canvas record what the widget
does (the widget tree, geometry, bindings, timers, canvas items); a painter draws it
(uniwidgets.shim.qt.painter). The loader (uniwidgets.shim.loader) gives widget modules this
package as "tkinter"; nothing else in the process sees it.

Geometry is simple on purpose: a gridded or packed child fills its parent (the widgets grid one
Canvas into their frame), place() honours x / y / relx / rely / width / height / relwidth /
relheight / anchor. Mouse events go to the deepest mapped widget under the pointer, motion and
release to the one that got the press (Tk's implicit grab)."""

import itertools
import logging

_uniwidgets_standin = True     # (zw.export: this is not the Tk UI)

from uniwidgets.shim import canvas as _canvas
from uniwidgets.shim import colors as _colors
from uniwidgets.shim import scheduler as _scheduler

TkVersion = 8.6
TclVersion = 8.6

# Constants (tkinter.constants)
NO = FALSE = OFF = 0
YES = TRUE = ON = 1
N, S, W, E = "n", "s", "w", "e"
NW, SW, NE, SE = "nw", "sw", "ne", "se"
NS, EW, NSEW = "ns", "ew", "nsew"
CENTER = "center"
NONE, X, Y, BOTH = "none", "x", "y", "both"
LEFT, TOP, RIGHT, BOTTOM = "left", "top", "right", "bottom"
RAISED, SUNKEN, FLAT, RIDGE, GROOVE, SOLID = "raised", "sunken", "flat", "ridge", "groove", "solid"
HORIZONTAL, VERTICAL = "horizontal", "vertical"
NUMERIC = "numeric"
CHAR, WORD = "char", "word"
BASELINE = "baseline"
INSIDE, OUTSIDE = "inside", "outside"
SEL, SEL_FIRST, SEL_LAST, END, INSERT, CURRENT, ANCHOR, ALL = \
    "sel", "sel.first", "sel.last", "end", "insert", "current", "anchor", "all"
NORMAL, DISABLED, ACTIVE, HIDDEN = "normal", "disabled", "active", "hidden"
CASCADE, CHECKBUTTON, COMMAND, RADIOBUTTON, SEPARATOR = "cascade", "checkbutton", "command", "radiobutton", "separator"
SINGLE, BROWSE, MULTIPLE, EXTENDED = "single", "browse", "multiple", "extended"
DOTBOX, UNDERLINE = "dotbox", "underline"
PIESLICE, CHORD, ARC = "pieslice", "chord", "arc"
FIRST, LAST = "first", "last"
BUTT, PROJECTING, ROUND = "butt", "projecting", "round"
BEVEL, MITER = "bevel", "miter"
MOVETO, SCROLL, UNITS, PAGES = "moveto", "scroll", "units", "pages"


class TclError(Exception):
    pass


_warned = set()


class Event:
    """Tk's event object (the fields widgets read)"""

    def __init__(self, widget=None, **kw):
        self.widget = widget
        self.x = self.y = self.x_root = self.y_root = 0
        self.num = "??"
        self.width = self.height = 0
        self.time = 0
        self.delta = 0
        self.state = 0
        self.keysym = self.char = ""
        self.keycode = 0
        self.type = ""
        self.serial = 0
        self.__dict__.update(kw)

    def __repr__(self):
        return f"<Event {self.type} x={self.x} y={self.y} w={self.width} h={self.height}>"


def _norm_sequence(seq):
    """One name per event kind: <Button-1>, <1>, <ButtonPress-1> -> <ButtonPress-1>"""
    s = str(seq).strip()
    if not (s.startswith("<") and s.endswith(">")):
        return s
    parts = s[1:-1].split("-")
    out = []
    for p in parts:
        if p == "Button":
            p = "ButtonPress"
        elif p == "Release":
            p = "ButtonRelease"
        out.append(p)
    # <1> / <Double-1>: a bare number is a button press
    if out and out[-1].isdigit() and (len(out) == 1 or out[-2] not in ("ButtonPress", "ButtonRelease", "B1", "B2", "B3")):
        out.insert(len(out) - 1, "ButtonPress")
    # <Double-ButtonPress-1> -> <Double-1>
    if out[:1] in (["Double"], ["Triple"]) and len(out) == 3 and out[1] == "ButtonPress":
        out = [out[0], out[2]]
    return "<" + "-".join(out) + ">"


class _TkCall:
    """widget.tk: tk.call(...) and friends are accepted and do nothing"""

    def call(self, *args):
        return ""

    def eval(self, *args):
        return ""

    def splitlist(self, s):
        return tuple(str(s).split())

    def getboolean(self, v):
        return bool(v)

    def getint(self, v):
        return int(v)

    def getdouble(self, v):
        return float(v)


_TK = _TkCall()
_ids = itertools.count(1)


class Misc:
    """The common part of every widget: tree, configuration, geometry, bindings, timers"""

    _tks_defaults = {"bg": "#d9d9d9"}
    _tks_paints_bg = False

    def __init__(self, master=None, cnf=None, **kw):
        self.master = master
        self._tks_kids = []
        self._tks_name = f"!{type(self).__name__.lower()}{next(_ids)}"
        self._w = "." + self._tks_name        # Tk's path name (tk.call("raise", w._w))
        self._tks_cfg = dict(self._tks_defaults)
        self._tks_cfg.update(cnf or {})
        self._tks_cfg.update(self._tks_norm_cfg(kw))
        self._tks_geom = (0, 0, 1, 1)          # x, y in the parent, width, height (Tk: 1 x 1 until mapped)
        self._tks_gm = None                    # "grid", "pack", "place" or None
        self._tks_gm_opts = {}
        self._tks_bindings = {}                # normalised sequence -> [(funcid, func)]
        self._tks_afters = {}                  # "after#n" -> scheduler handle
        self._tks_mapped = False
        self._tks_destroyed = False
        self.children = {}
        self.tk = _TK
        self._tks_host = master._tks_host if master is not None else None
        if master is not None:
            master._tks_kids.append(self)
            master.children[self._tks_name] = self

    def __str__(self):
        return "." + self._tks_name

    # Configuration

    @staticmethod
    def _tks_norm_cfg(kw):
        out = {}
        for k, v in kw.items():
            if k == "background":
                k = "bg"
            elif k == "foreground":
                k = "fg"
            out[k] = v
        return out

    def configure(self, cnf=None, **kw):
        if cnf is None and not kw:
            return {k: (k, k, k, None, v) for k, v in self._tks_cfg.items()}
        if isinstance(cnf, str) and not kw:
            return (cnf, cnf, cnf, None, self._tks_cfg.get(cnf))
        kw = self._tks_norm_cfg(dict(cnf or {}, **kw))
        changed = any(self._tks_cfg.get(k, _MISSING) != v for k, v in kw.items())
        self._tks_cfg.update(kw)
        if changed:
            self._tks_notify()

    config = configure

    def cget(self, key):
        return self._tks_cfg.get(self._tks_norm_cfg({key: None}).popitem()[0], "")

    def __getitem__(self, key):
        return self.cget(key)

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def keys(self):
        return list(self._tks_cfg)

    # Change notification: the host repaints

    def _tks_notify(self):
        if self._tks_host is not None:
            self._tks_host.changed()

    # Tree

    def winfo_children(self):
        return list(self._tks_kids)

    def winfo_toplevel(self):
        w = self
        while w.master is not None:
            w = w.master
        return w

    _root = winfo_toplevel

    def nametowidget(self, name):
        name = str(name).rsplit(".", 1)[-1]
        for k in self._tks_kids:
            if k._tks_name == name:
                return k
        raise KeyError(name)

    def winfo_exists(self):
        return 0 if self._tks_destroyed else 1

    def destroy(self):
        if self._tks_destroyed:
            return
        for k in list(self._tks_kids):
            k.destroy()
        for aid in list(self._tks_afters):
            self.after_cancel(aid)
        self._tks_destroyed = True
        self._tks_mapped = False
        if self.master is not None:
            if self in self.master._tks_kids:
                self.master._tks_kids.remove(self)
            self.master.children.pop(self._tks_name, None)
        self._tks_notify()

    # Geometry

    def grid(self, cnf=None, **kw):
        self._tks_manage("grid", dict(cnf or {}, **kw))

    grid_configure = grid

    def pack(self, cnf=None, **kw):
        self._tks_manage("pack", dict(cnf or {}, **kw))

    pack_configure = pack

    def place(self, cnf=None, **kw):
        opts = dict(self._tks_gm_opts) if self._tks_gm == "place" else {}
        opts.update(cnf or {}, **kw)
        self._tks_manage("place", opts)

    place_configure = place

    def _tks_manage(self, gm, opts):
        self._tks_gm = gm
        self._tks_gm_opts = opts
        if self.master is not None:
            self.master._tks_layout()

    def grid_remove(self):
        self._tks_unmanage()

    grid_forget = pack_forget = place_forget = grid_remove

    def _tks_unmanage(self):
        if self._tks_gm is not None:
            self._tks_gm = None
            if self.master is not None:
                self.master._tks_layout()

    def grid_info(self):
        return dict(self._tks_gm_opts) if self._tks_gm == "grid" else {}

    pack_info = place_info = grid_info

    def rowconfigure(self, *args, **kw):
        return None

    columnconfigure = grid_rowconfigure = grid_columnconfigure = rowconfigure

    def grid_propagate(self, flag=None):
        return None

    pack_propagate = grid_propagate

    def grid_slaves(self, *args, **kw):
        return [k for k in self._tks_kids if k._tks_gm == "grid"]

    def place_slaves(self):
        return [k for k in self._tks_kids if k._tks_gm == "place"]

    pack_slaves = grid_slaves

    def tkraise(self, above=None):
        if self.master is not None and self in self.master._tks_kids:
            self.master._tks_kids.remove(self)
            self.master._tks_kids.append(self)
            self._tks_notify()

    lift = tkraise

    def lower(self, below=None):
        if self.master is not None and self in self.master._tks_kids:
            self.master._tks_kids.remove(self)
            self.master._tks_kids.insert(0, self)
            self._tks_notify()

    def _tks_child_geometry(self, child):
        w, h = self._tks_geom[2], self._tks_geom[3]
        if child._tks_gm == "place":
            o = child._tks_gm_opts

            def num(k, d=0.0):
                try:
                    return float(o.get(k, d))
                except (TypeError, ValueError):
                    return d
            cw = num("width") + num("relwidth") * w if ("width" in o or "relwidth" in o) else child._tks_req_size()[0]
            ch = num("height") + num("relheight") * h if ("height" in o or "relheight" in o) else child._tks_req_size()[1]
            x = num("x") + num("relx") * w
            y = num("y") + num("rely") * h
            x, y = _canvas.anchor_origin(x, y, cw, ch, o.get("anchor", "nw"))
            return (int(round(x)), int(round(y)), max(1, int(round(cw))), max(1, int(round(ch))))
        # grid / pack: the whole parent (the widgets grid a single canvas into their frame)
        return (0, 0, w, h)

    def _tks_req_size(self):
        try:
            return (int(float(self._tks_cfg.get("width", 1) or 1)), int(float(self._tks_cfg.get("height", 1) or 1)))
        except (TypeError, ValueError):
            return (1, 1)

    def _tks_layout(self):
        for k in list(self._tks_kids):
            mapped = self._tks_mapped and k._tks_gm is not None
            if k._tks_gm is not None:
                k._tks_set_geometry(*self._tks_child_geometry(k))
            k._tks_set_mapped(mapped)
        self._tks_notify()

    def _tks_set_geometry(self, x, y, w, h):
        old = self._tks_geom
        self._tks_geom = (x, y, w, h)
        if (w, h) != old[2:]:
            self._tks_fire("<Configure>", Event(self, type="Configure", x=x, y=y, width=w, height=h))
        self._tks_layout()

    def _tks_set_mapped(self, mapped):
        if mapped == self._tks_mapped:
            return
        self._tks_mapped = mapped
        self._tks_fire("<Map>" if mapped else "<Unmap>", Event(self, type="Map" if mapped else "Unmap"))
        self._tks_layout()

    def winfo_width(self):
        return self._tks_geom[2]

    def winfo_height(self):
        return self._tks_geom[3]

    def winfo_reqwidth(self):
        return self._tks_req_size()[0]

    def winfo_reqheight(self):
        return self._tks_req_size()[1]

    def winfo_x(self):
        return self._tks_geom[0]

    def winfo_y(self):
        return self._tks_geom[1]

    def winfo_rootx(self):
        return self._tks_abs_pos()[0]

    def winfo_rooty(self):
        return self._tks_abs_pos()[1]

    def _tks_abs_pos(self):
        x = y = 0
        w = self
        while w is not None:
            x += w._tks_geom[0]
            y += w._tks_geom[1]
            w = w.master
        return x, y

    def winfo_ismapped(self):
        return 1 if self._tks_mapped else 0

    def winfo_viewable(self):
        return self.winfo_ismapped()

    def winfo_screenwidth(self):
        return self.winfo_toplevel()._tks_geom[2]

    def winfo_screenheight(self):
        return self.winfo_toplevel()._tks_geom[3]

    def winfo_rgb(self, color):
        return _colors.winfo_rgb(color)

    def winfo_fpixels(self, number):
        return float(number)

    def winfo_pixels(self, number):
        return int(float(number))

    def winfo_id(self):
        return id(self)

    def winfo_class(self):
        return type(self).__name__

    def winfo_name(self):
        return self._tks_name

    def update_idletasks(self):
        return None

    def update(self):
        return None

    def focus_set(self):
        return None

    focus_force = focus = focus_set

    def grab_set(self):
        return None

    grab_release = grab_set

    # Bindings

    def bind(self, sequence=None, func=None, add=None):
        if sequence is None:
            return list(self._tks_bindings)
        seq = _norm_sequence(sequence)
        if func is None:
            return self._tks_bindings.get(seq, [])
        funcid = f"{id(func)}{next(_ids)}"
        if add and str(add).startswith("+"):
            self._tks_bindings.setdefault(seq, []).append((funcid, func))
        else:
            self._tks_bindings[seq] = [(funcid, func)]
        return funcid

    def unbind(self, sequence, funcid=None):
        seq = _norm_sequence(sequence)
        if funcid is None:
            self._tks_bindings.pop(seq, None)
        else:
            self._tks_bindings[seq] = [b for b in self._tks_bindings.get(seq, []) if b[0] != funcid]

    def bind_all(self, sequence=None, func=None, add=None):
        return self.winfo_toplevel().bind(sequence, func, add)

    def unbind_all(self, sequence):
        self.winfo_toplevel().unbind(sequence)

    def has_binding(self, sequence):
        return bool(self._tks_bindings.get(_norm_sequence(sequence)))

    def _tks_fire(self, sequence, event):
        """Call the bindings of an event; True if there were any. The host guards the calls"""
        handlers = self._tks_bindings.get(_norm_sequence(sequence))
        if not handlers:
            return False
        for _, f in list(handlers):
            if self._tks_host is not None:
                if self._tks_host.call(f, event) == "break":
                    break
            elif f(event) == "break":
                break
        return True

    def event_generate(self, sequence, **kw):
        self._tks_fire(sequence, Event(self, **kw))

    # Timers

    def after(self, ms, func=None, *args):
        if func is None:
            return None
        aid = f"after#{next(_ids)}"

        def run():
            self._tks_afters.pop(aid, None)
            if self._tks_destroyed:
                return
            if self._tks_host is not None:
                self._tks_host.call(func, *args)
            else:
                func(*args)
        try:
            ms = int(ms)
        except (TypeError, ValueError):
            ms = 0
        self._tks_afters[aid] = _scheduler.get().call_later(ms, run)
        return aid

    def after_idle(self, func, *args):
        return self.after(0, func, *args)

    def after_cancel(self, aid):
        handle = self._tks_afters.pop(aid, None)
        if handle is not None:
            _scheduler.get().cancel(handle)

    # Misc

    def quit(self):
        return None

    def mainloop(self, n=0):
        return None

    def wait_visibility(self, window=None):
        return None

    def option_add(self, *args, **kw):
        return None


_MISSING = object()


class Tk(Misc):
    def __init__(self, *args, **kw):
        super().__init__(None)
        self._tks_mapped = True

    def title(self, *args):
        return ""

    def geometry(self, *args):
        return ""


class Toplevel(Misc):
    pass


class Frame(Misc):
    _tks_paints_bg = True


class Widget(Misc):
    """Tk widgets the shim doesn't draw (Label, Button, ...): kept in the tree, invisible"""

    def __init__(self, master=None, cnf=None, **kw):
        super().__init__(master, cnf, **kw)
        _canvas.log_once(_warned, type(self).__name__,
                         f"Tk widget shim: tkinter.{type(self).__name__} isn't drawn (only Frame and Canvas are)")


for _n in ("Label", "Button", "Scale", "Entry", "Listbox", "Scrollbar", "Text", "Checkbutton", "Radiobutton",
           "Spinbox", "LabelFrame", "Menu", "Menubutton", "Message", "PanedWindow", "OptionMenu"):
    globals()[_n] = type(_n, (Widget,), {})


class Canvas(Misc):
    """A Canvas: its items in an ItemStore (uniwidgets.shim.canvas), drawn by the painter"""

    _tks_defaults = {"bg": "#d9d9d9", "highlightthickness": 2, "highlightbackground": "#d9d9d9",
                 "borderwidth": 0}
    _tks_paints_bg = True

    def __init__(self, master=None, cnf=None, **kw):
        super().__init__(master, cnf, **kw)
        self._tks_store = _canvas.ItemStore()
        self._tks_store.listeners.append(self._tks_notify)
        self._tks_item_bindings = {}   # (tag, sequence) -> [func]

    # Items

    def _tks_create(self, item_type, args, kw):
        img = kw.get("image")
        if img is not None and not hasattr(img, "_pixels_version"):
            img = PhotoImage._by_name.get(str(img), img)
            kw["image"] = img
        if hasattr(img, "_listeners"):
            img._listeners.add(self._tks_store.changed)
        return self._tks_store.create(item_type, args, kw)

    def create_line(self, *args, **kw):
        return self._tks_create("line", args, kw)

    def create_rectangle(self, *args, **kw):
        return self._tks_create("rectangle", args, kw)

    def create_oval(self, *args, **kw):
        return self._tks_create("oval", args, kw)

    def create_polygon(self, *args, **kw):
        return self._tks_create("polygon", args, kw)

    def create_arc(self, *args, **kw):
        return self._tks_create("arc", args, kw)

    def create_text(self, *args, **kw):
        return self._tks_create("text", args, kw)

    def create_image(self, *args, **kw):
        return self._tks_create("image", args, kw)

    def create_bitmap(self, *args, **kw):
        return self._tks_create("bitmap", args, kw)

    def create_window(self, *args, **kw):
        _canvas.log_once(_warned, "create_window", "Tk widget shim: canvas window items aren't drawn")
        return self._tks_create("window", args, kw)

    def delete(self, *args):
        self._tks_store.delete(*args)

    def coords(self, tag_or_id, *args):
        return self._tks_store.coords(tag_or_id, *args)

    def itemconfigure(self, tag_or_id, cnf=None, **kw):
        img = kw.get("image")
        if img is not None:
            img = PhotoImage._by_name.get(str(img), img) if not hasattr(img, "_pixels_version") else img
            kw["image"] = img
            if hasattr(img, "_listeners"):
                img._listeners.add(self._tks_store.changed)
        return self._tks_store.itemconfigure(tag_or_id, cnf, **kw)

    itemconfig = itemconfigure

    def itemcget(self, tag_or_id, option):
        return self._tks_store.itemcget(tag_or_id, option)

    def move(self, tag_or_id, dx, dy):
        self._tks_store.move(tag_or_id, dx, dy)

    def moveto(self, tag_or_id, x="", y=""):
        self._tks_store.moveto(tag_or_id, x, y)

    def scale(self, tag_or_id, xo, yo, xs, ys):
        self._tks_store.scale(tag_or_id, xo, yo, xs, ys)

    def tag_raise(self, tag_or_id, above=None):
        self._tks_store.tag_raise(tag_or_id, above)

    def tag_lower(self, tag_or_id, below=None):
        self._tks_store.tag_lower(tag_or_id, below)

    # tkinter's Canvas: lift / lower are the items' (tkraise raises the window)
    lift = tag_raise
    lower = tag_lower

    def addtag_withtag(self, newtag, tag_or_id):
        self._tks_store.addtag_withtag(newtag, tag_or_id)

    def addtag_all(self, newtag):
        self._tks_store.addtag_all(newtag)

    def dtag(self, *args):
        self._tks_store.dtag(*args)

    def gettags(self, tag_or_id):
        return self._tks_store.gettags(tag_or_id)

    def type(self, tag_or_id):
        return self._tks_store.type(tag_or_id)

    def find_withtag(self, tag_or_id):
        return self._tks_store.find_withtag(tag_or_id)

    def find_all(self):
        return self._tks_store.find_all()

    def find_overlapping(self, *a):
        return self._tks_store.find_overlapping(*a)

    def find_enclosed(self, *a):
        return self._tks_store.find_enclosed(*a)

    def find_closest(self, *a):
        return self._tks_store.find_closest(*a)

    def find_above(self, tag_or_id):
        ids = self._tks_store.find_all()
        mine = self._tks_store.find_withtag(tag_or_id)
        if not mine:
            return ()
        i = ids.index(mine[-1])
        return (ids[i + 1],) if i + 1 < len(ids) else ()

    def find_below(self, tag_or_id):
        ids = self._tks_store.find_all()
        mine = self._tks_store.find_withtag(tag_or_id)
        if not mine:
            return ()
        i = ids.index(mine[0])
        return (ids[i - 1],) if i > 0 else ()

    def bbox(self, *tags):
        return self._tks_store.bbox(*tags)

    def canvasx(self, x, gridspacing=None):
        return float(x)

    def canvasy(self, y, gridspacing=None):
        return float(y)

    def xview(self, *args):
        return (0.0, 1.0)

    yview = xview_moveto = yview_moveto = xview_scroll = yview_scroll = xview

    def tag_bind(self, tag_or_id, sequence=None, func=None, add=None):
        key = (str(tag_or_id), _norm_sequence(sequence))
        if func is None:
            return self._tks_item_bindings.get(key, [])
        if add and str(add).startswith("+"):
            self._tks_item_bindings.setdefault(key, []).append(func)
        else:
            self._tks_item_bindings[key] = [func]
        return f"{id(func)}"

    def tag_unbind(self, tag_or_id, sequence, funcid=None):
        self._tks_item_bindings.pop((str(tag_or_id), _norm_sequence(sequence)), None)

    def focus(self, *args):
        return ""

    def postscript(self, **kw):
        return ""

    def _tks_fire(self, sequence, event):
        """Item bindings (tag_bind) of the topmost item under the pointer first, then the canvas'"""
        seq = _norm_sequence(sequence)
        handled = False
        if self._tks_item_bindings and hasattr(event, "x"):
            hits = self._tks_store.find_overlapping(event.x, event.y, event.x, event.y)
            for item_id in reversed(hits):
                keys = [str(item_id)] + list(self._tks_store.gettags(item_id)) + ["all"]
                funcs = [f for k in keys for f in self._tks_item_bindings.get((k, seq), [])]
                if funcs:
                    for f in funcs:
                        if self._tks_host is not None:
                            self._tks_host.call(f, event)
                        else:
                            f(event)
                    handled = True
                    break
        return super()._tks_fire(sequence, event) or handled


class PhotoImage:
    """tkinter.PhotoImage: an RGBA pixel buffer (put / get / blank), or an image file the painter
    loads through Qt"""

    _by_name = {}
    _count = itertools.count(1)

    def __init__(self, name=None, cnf=None, master=None, **kw):
        kw = dict(cnf or {}, **kw)
        self.name = name or f"pyimage{next(self._count)}"
        self._file = kw.get("file")
        self._data = kw.get("data")
        w, h = int(kw.get("width", 0) or 0), int(kw.get("height", 0) or 0)
        if self._file and not (w and h):
            w, h = _image_file_size(self._file)
        self._w, self._h = w, h
        self._pixels = bytearray(4 * w * h)      # RGBA, transparent
        self._pixels_version = 0
        self._listeners = set()
        self._by_name[self.name] = self

    def __str__(self):
        return self.name

    def __del__(self):
        pass

    def _changed(self):
        self._pixels_version += 1
        for f in list(self._listeners):
            f()

    def width(self):
        return self._w

    def height(self):
        return self._h

    def configure(self, **kw):
        if "width" in kw or "height" in kw:
            w, h = int(kw.get("width", self._w)), int(kw.get("height", self._h))
            old, ow, oh = self._pixels, self._w, self._h
            self._pixels = bytearray(4 * w * h)
            for y in range(min(h, oh)):
                n = 4 * min(w, ow)
                self._pixels[4 * y * w:4 * y * w + n] = old[4 * y * ow:4 * y * ow + n]
            self._w, self._h = w, h
        if "file" in kw:
            self._file = kw["file"]
        self._changed()

    config = configure

    def blank(self):
        self._pixels = bytearray(4 * self._w * self._h)
        self._file = None
        self._changed()

    def _set_px(self, x, y, rgba):
        if 0 <= x < self._w and 0 <= y < self._h:
            i = 4 * (y * self._w + x)
            self._pixels[i:i + 4] = rgba

    @staticmethod
    def _rgba(color):
        rgb = _colors.parse(color)
        return bytes((rgb[0], rgb[1], rgb[2], 255)) if rgb else bytes((0, 0, 0, 0))

    def put(self, data, to=None):
        if isinstance(data, str):
            rows = _tcl_rows(data)
        else:
            rows = [[c for c in (row if isinstance(row, (list, tuple)) else str(row).split())] for row in data]
        to = tuple(int(v) for v in (to or (0, 0)))
        if len(rows) == 1 and len(rows[0]) == 1 and len(to) == 4:
            # a colour filling a rectangle
            rgba = self._rgba(rows[0][0])
            x1, y1, x2, y2 = to
            x1, x2 = max(0, min(x1, x2)), min(self._w, max(x1, x2))
            y1, y2 = max(0, min(y1, y2)), min(self._h, max(y1, y2))
            if x2 > x1:
                line = rgba * (x2 - x1)
                for y in range(y1, y2):
                    i = 4 * (y * self._w + x1)
                    self._pixels[i:i + len(line)] = line
        else:
            x0, y0 = to[0], to[1]
            for dy, row in enumerate(rows):
                for dx, c in enumerate(row):
                    self._set_px(x0 + dx, y0 + dy, self._rgba(c))
        self._changed()

    def get(self, x, y):
        i = 4 * (int(y) * self._w + int(x))
        return tuple(self._pixels[i:i + 3])

    def copy(self):
        img = PhotoImage(width=self._w, height=self._h)
        img._pixels = bytearray(self._pixels)
        img._file = self._file
        return img

    def _tks_put_rgb(self, data, w, h):
        """RGB888 bytes as the whole image (uniwidgets' zw.Image on the Tk backend)"""
        w, h = int(w), int(h)
        px = bytearray(4 * w * h)
        src = bytes(data)
        px[0::4], px[1::4], px[2::4] = src[0::3], src[1::3], src[2::3]
        px[3::4] = b"\xff" * (w * h)
        self._w, self._h, self._pixels, self._file = w, h, px, None
        self._changed()

    def zoom(self, x, y=""):
        return self.copy()

    def subsample(self, x, y=""):
        return self.copy()

    def transparency_get(self, x, y):
        i = 4 * (int(y) * self._w + int(x))
        return self._pixels[i + 3] == 0

    def transparency_set(self, x, y, boolean):
        i = 4 * (int(y) * self._w + int(x))
        self._pixels[i + 3] = 0 if boolean else 255
        self._changed()


BitmapImage = PhotoImage
Image = PhotoImage


def _image_file_size(path):
    try:
        from PySide6.QtGui import QImageReader
        size = QImageReader(str(path)).size()
        return size.width(), size.height()
    except Exception:
        return 0, 0


def _tcl_rows(data):
    """A Tcl list of rows of colours: "{#a #b} {#c #d}" (or one row "#a #b" = rows of one pixel)"""
    rows, i, n = [], 0, len(data)
    while i < n:
        c = data[i]
        if c.isspace():
            i += 1
        elif c == "{":
            j = data.index("}", i)
            rows.append(data[i + 1:j].split())
            i = j + 1
        else:
            j = i
            while j < n and not data[j].isspace():
                j += 1
            rows.append([data[i:j]])
            i = j
    return rows


class Variable:
    _default = ""

    def __init__(self, master=None, value=None, name=None):
        self._value = self._default if value is None else value
        self._traces = []
        self._tks_name = name or f"PY_VAR{next(_ids)}"

    def __str__(self):
        return self._tks_name

    def set(self, value):
        self._value = value
        for mode, cb in list(self._traces):
            try:
                cb(self._tks_name, "", "write")
            except Exception:
                logging.exception("variable trace")

    def get(self):
        return self._value

    def trace_add(self, mode, callback):
        self._traces.append((mode, callback))
        return str(len(self._traces))

    def trace(self, mode, callback):
        return self.trace_add(mode, callback)

    trace_variable = trace

    def trace_remove(self, mode, cbname):
        return None

    trace_vdelete = trace_remove


class StringVar(Variable):
    _default = ""

    def get(self):
        return str(self._value)


class IntVar(Variable):
    _default = 0

    def get(self):
        return int(self._value)


class DoubleVar(Variable):
    _default = 0.0

    def get(self):
        return float(self._value)


class BooleanVar(Variable):
    _default = False

    def get(self):
        return bool(self._value)


def getboolean(v):
    return _TK.getboolean(v)


from uniwidgets.shim.tk import font  # noqa: E402,F401  (import tkinter.font; tkinter.font.Font)
