"""Every widget of the submodules on the shim, headless: it loads, draws, takes taps and drags
without an exception (the plugins' TTL from the LV2 path where installed). Not for the widgets'
looks: screenshots in the VMs (tools/vm/) are for that (README, "Testing")."""

import logging
import os
from pathlib import Path

import pytest

import fakes
import headless
from uniwidgets.shim import adapter, host, loader, scheduler

WIDGETS = headless.all_widgets()
# Need a configured zynthian (they import zyngine / zynseq, which read its config at import):
# run them with ZYNTHIAN_WIDGET_TESTS_FULL=1 where zynthian runs
NEEDS_ZYNTHIAN = {"zynthian_widget_eka_weave4.py", "zynthian_widget_eka_pads.py", "zynthian_widget_eka_roll.py"}


@pytest.mark.parametrize("path", WIDGETS, ids=[Path(p).stem[16:] for p in WIDGETS])
def test_widget_runs(path):
    if Path(path).name in NEEDS_ZYNTHIAN and not os.environ.get("ZYNTHIAN_WIDGET_TESTS_FULL"):
        pytest.skip("needs a configured zynthian (ZYNTHIAN_WIDGET_TESTS_FULL=1)")
    res = headless.run(path, frames=10)
    assert "error" not in res, res.get("error")
    assert res["errors"] == 0, res.get("first_error")


def _widget_and_ttl(rel):
    """A submodule widget and its plugin's TTL, or skip (a release archive has no submodules;
    the plugin may not be installed)"""
    path = headless.ROOT / rel
    if not path.exists():
        pytest.skip(f"{rel}: the widget submodules aren't checked out")
    ttl = headless.widget_ttl(path)
    if ttl is None:
        pytest.skip(f"{path.name}: its plugin's TTL isn't on the LV2 path")
    return path, ttl


def test_dmtry3_page_rewrite_selects_the_widgets_page():
    """YK Chorus replaces ctrl_screens_dict and selects its page through fill_list / list_data /
    select: the adapter's rows are the Qt page list's"""
    path, ttl = _widget_and_ttl("widgets/dmtry3/zynthian_widget_yk_chorus.py")
    proc = fakes.Processor("YK Chorus", ttl)
    h, backend = fakes.make_host(proc)
    assert h.show_widget(proc, str(path))
    scheduler.get().advance(100)
    assert list(proc.ctrl_screens_dict) == ["YK Chorus"]
    assert backend.entries[backend.row]["title"] == "YK Chorus"
    row = h.control.screen_info
    assert row[2] == "YK Chorus" and row[3] is proc


def test_encoder_rebinding_through_set_zcontroller():
    path, ttl = _widget_and_ttl("widgets/dmtry3/zynthian_widget_calf_multi_chorus.py")
    proc = fakes.Processor("Calf Multi Chorus", ttl)
    h, backend = fakes.make_host(proc)
    assert h.show_widget(proc, str(path))
    ctl = h.control
    z = list(proc.controllers_dict.values())[-1]
    ctl.set_zcontroller(2, z)
    assert backend.knobs[2] is z and ctl.zgui_controllers[2].zctrl is z


def test_a_failing_widget_is_given_up(tmp_path, caplog):
    mod = tmp_path / "zynthian_widget_broken.py"
    mod.write_text(
        "import tkinter\nfrom zyngui import zynthian_widget_base\n"
        "class zynthian_widget_broken(zynthian_widget_base.zynthian_widget_base):\n"
        "    def __init__(self, parent):\n"
        "        super().__init__(parent)\n"
        "        self.widget_canvas = tkinter.Canvas(self)\n"
        "        self.widget_canvas.grid()\n"
        "    def get_monitors(self):\n"
        "        pass\n"
        "    def refresh_gui(self):\n"
        "        raise RuntimeError('boom')\n")
    proc = fakes.Processor("Broken")
    h, _ = fakes.make_host(proc)
    with caplog.at_level(logging.CRITICAL):
        assert h.show_widget(proc, str(mod))
        for _ in range(host.WidgetHost.MAX_ERRORS + 1):
            h.update()
    assert h.current is None and "boom" in h.error
    assert not h.show_widget(proc, str(mod))


def test_modules_get_the_shim_not_tkinter(tmp_path):
    mod = tmp_path / "zynthian_widget_probe.py"
    mod.write_text("import tkinter\nimport tkinter.font\nfrom tkinter import font as f2\n"
                   "from zyngui import zynthian_widget_base, zynthian_gui_config\n"
                   "TK = tkinter\nFONT = tkinter.font\nF2 = f2\nBASE = zynthian_widget_base\nCFG = zynthian_gui_config\n"
                   "class zynthian_widget_probe(zynthian_widget_base.zynthian_widget_base):\n    pass\n")
    loader.set_gui_config(fakes.gui_config())
    m = loader.load(str(mod))
    from uniwidgets.shim import tk, widget_base
    assert m.TK is tk and m.FONT is tk.font and m.F2 is tk.font
    assert m.BASE is widget_base and m.CFG.color_bg == "#000000"
    import sys
    assert sys.modules.get("tkinter") is None or sys.modules["tkinter"] is not tk
    assert adapter  # (imported for the fakes)
