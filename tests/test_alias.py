"""zynwidgets, the old name: an alias of uniwidgets (the same module objects, one DeprecationWarning),
and declarations written against it still load. In subprocesses: a fresh sys.modules each."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(code, *args):
    return subprocess.run([sys.executable, "-W", "always::DeprecationWarning", *args, *(["-c", code] if code else [])],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)


def test_same_modules_and_one_warning():
    r = run("""
import zynwidgets as zw, zynwidgets.standalone, zynwidgets.hook
from zynwidgets.core.widget import Widget
import zynwidgets.tk, zynwidgets.check
import uniwidgets, uniwidgets.core.widget, uniwidgets.standalone, uniwidgets.hook, uniwidgets.tk
import zynwidgets as again
import sys
assert zw is uniwidgets and again is uniwidgets
assert zynwidgets.standalone is uniwidgets.standalone and zynwidgets.hook is uniwidgets.hook
assert zynwidgets.tk is uniwidgets.tk and Widget is uniwidgets.core.widget.Widget is zw.Widget
assert sys.modules["zynwidgets.core.widget"] is uniwidgets.core.widget
assert uniwidgets.core.widget.__name__ == "uniwidgets.core.widget"
class W(zw.Widget):
    pass
assert issubclass(W, uniwidgets.Widget)
print("ok")
""")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ok"
    assert r.stderr.count("DeprecationWarning") == 1, r.stderr


def test_missing_submodule():
    r = run("import zynwidgets.nothing_here")
    assert r.returncode != 0 and "ModuleNotFoundError" in r.stderr


def test_python_m_old_name():
    r = run(None, "-m", "zynwidgets.standalone", "--help")
    assert r.returncode == 0, r.stderr
    assert "uniwidgets.standalone" in r.stdout


def test_spec_origin():
    """python -m takes sys.argv[0] from the spec's origin (None: QGuiApplication crashes)"""
    r = run("""
import importlib.util, zynwidgets
s = importlib.util.find_spec("zynwidgets.standalone.__main__")
assert s.origin and s.origin.endswith("uniwidgets/standalone/__main__.py"), s.origin
print("ok")
""")
    assert r.returncode == 0, r.stderr


def test_old_declaration_loads(tmp_path):
    """A declaration installed by an older deploy (import zynwidgets as zw) is found and loads"""
    src = (ROOT / "declarations/biquad_eq-zyngui.lv2/zynthian_widget_biquad_eq.py").read_text()
    assert "import uniwidgets as zw" in src
    old = tmp_path / "zynthian_widget_biquad_eq.py"
    old.write_text(src.replace("uniwidgets", "zynwidgets"))
    r = run(f"""
import uniwidgets
from uniwidgets.qt import find_declaration
d = find_declaration({str(old)!r})
assert d is not None and issubclass(d, uniwidgets.Widget), d
print("ok")
""")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ok"


def test_check_warns_old_name(tmp_path):
    from uniwidgets.check import Report, check_source
    f = tmp_path / "zynthian_widget_x.py"
    f.write_text("import zynwidgets as zw\n")
    rep = Report(quiet=True)
    check_source(f, rep)
    assert not rep.errors and any("old name" in w for w in rep.warnings)
