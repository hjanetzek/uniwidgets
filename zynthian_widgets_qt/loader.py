"""Loading zynthian widget modules (zynthian_widget_<name>.py) on the shim.

Each module runs with its own __import__: "tkinter", "tkinter.font", "tkinter.constants",
"zyngui.zynthian_widget_base" (also "from zyngui import zynthian_widget_base") and
"PIL.ImageTk" resolve to the shim; everything else (zyngui.zynthian_gui_config, zyngine, math,
numpy, ...) is the real thing. Nothing outside the widget modules sees the stand-ins, and the
Qt process never imports the real tkinter. Modules are cached by path, file mtime and size, as
Tk's zynthian_gui_control.load_widget_module (a changed file is loaded again)."""

import builtins
import importlib
import importlib.util
import logging
import os
import sys
import types
from pathlib import Path

from zynthian_widgets_qt import tk as _tk
from zynthian_widgets_qt import widget_base as _widget_base

_real_import = builtins.__import__
_gui_config = None


def gui_config():
    """zyngui.zynthian_gui_config (colours, font_family, zyngui), or the stand-in set by tests"""
    global _gui_config
    if _gui_config is None:
        try:
            from zyngui import zynthian_gui_config
        except ImportError:
            # Without zynthian-ui (tools, tests without the fakes): its defaults
            import types
            zynthian_gui_config = types.SimpleNamespace(
                color_bg="#000000", color_tx="#ffffff", color_tx_off="#e0e0e0", color_hl="#00c000",
                font_family=os.environ.get("ZYNTHIAN_UI_FONT_FAMILY", "Audiowide"), zyngui=None)
        _gui_config = zynthian_gui_config
    return _gui_config


def set_gui_config(module):
    global _gui_config
    _gui_config = module


class _ZynguiProxy(types.ModuleType):
    """The zyngui package as widget modules see it: zynthian_widget_base is the shim's"""

    def __init__(self):
        super().__init__("zyngui")
        self.zynthian_widget_base = _widget_base

    def __getattr__(self, name):
        if name == "zynthian_gui_config":
            return gui_config()
        if name.startswith("__"):
            raise AttributeError(name)
        return importlib.import_module(f"zyngui.{name}")


_zyngui = _ZynguiProxy()


def _image_tk():
    from zynthian_widgets_qt import image_tk
    return image_tk


def _pil_proxy():
    """PIL with ImageTk the shim's (Image, ImageDraw ... the real ones)"""
    import PIL
    proxy = types.ModuleType("PIL")
    proxy.__dict__.update({k: v for k, v in PIL.__dict__.items() if not k.startswith("__")})
    proxy.ImageTk = _image_tk()

    def getattr_(name):
        if name == "ImageTk":
            return _image_tk()
        return importlib.import_module(f"PIL.{name}")
    proxy.__getattr__ = getattr_
    return proxy


def shim_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level == 0:
        if name in ("tkinter", "Tkinter", "tkinter.constants"):
            return _tk
        if name == "tkinter.font":
            return _tk.font if fromlist else _tk
        if name in ("tkinter.ttk", "tkinter.messagebox", "tkinter.simpledialog"):
            return _tk
        if name == "zyngui.zynthian_widget_base":
            return _widget_base if fromlist else _zyngui
        if name == "zyngui" and fromlist:
            return _zyngui
        if name == "PIL.ImageTk":
            return _image_tk() if fromlist else _pil_proxy()
        if name == "PIL" and fromlist and "ImageTk" in fromlist:
            return _pil_proxy()
    return _real_import(name, globals, locals, fromlist, level)


_builtins = dict(builtins.__dict__)
_builtins["__import__"] = shim_import

_modules = {}   # path -> (module, (mtime_ns, size))


def load(path):
    """The widget module at path (loaded again if the file changed), or raises"""
    st = os.stat(path)
    stamp = (st.st_mtime_ns, st.st_size)
    cached = _modules.get(path)
    if cached and cached[1] == stamp:
        return cached[0]
    name = Path(path).stem
    spec = importlib.util.spec_from_file_location(f"zynthian_widgets_qt.user.{name}", path)
    module = importlib.util.module_from_spec(spec)
    module.__dict__["__builtins__"] = _builtins
    # Some widgets look for files next to them (__file__) or import siblings
    folder = str(Path(path).parent)
    added = folder not in sys.path
    if added:
        sys.path.append(folder)
    # No __pycache__ next to third-party modules (their checkouts, bundles in system directories)
    dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    except Exception:
        _modules.pop(path, None)
        raise
    finally:
        sys.dont_write_bytecode = dont_write
        if added:
            try:
                sys.path.remove(folder)
            except ValueError:
                pass
    if cached:
        logging.info(f"Widget module '{path}' changed => reloaded")
    _modules[path] = (module, stamp)
    return module


def changed(path):
    """True if the file differs from the loaded module (the host destroys the old instances)"""
    cached = _modules.get(path)
    if not cached:
        return False
    try:
        st = os.stat(path)
    except OSError:
        return True
    return cached[1] != (st.st_mtime_ns, st.st_size)


def widget_class(module, path):
    return getattr(module, Path(path).stem)
