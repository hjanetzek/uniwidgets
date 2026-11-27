"""The adapter's backend on the Qt UI's ChainControl (zynqt/screens/control.py): its page list
(pages.entries, one row per row: the adapter's list_data), selection (setPage), the page's
controllers (_page_zctrls) and the four knobs (controllers[i]: ControllerProxy.set_zctrl, then
ZynUI.setup_zynpots for the kits' encoder steps). Only reads and the calls ChainControl makes
itself, so the stock pages and widgets behave as before."""

import logging

from zynwidgets.shim import adapter

_warned = set()


class ChainControlBackend(adapter.Backend):
    wide = True
    rows = 4

    def __init__(self, cc, view):
        self.cc = cc
        self.view = view
        self.titles = [None] * 4

    @property
    def zyngui(self):
        return self.cc.ui

    def current_processor(self):
        return self.cc.special_processor or self.cc.ui.current_processor

    def rebuild(self):
        self.cc._build()

    def page_rows(self):
        return self.cc.pages.entries

    def page_row(self):
        return self.cc._page

    def select_row(self, i):
        self.cc.setPage(i)

    def page_zctrls(self):
        return self.cc._page_zctrls

    def set_page_zctrls(self, zctrls):
        self.cc._page_zctrls = list(zctrls)

    def bind_controller(self, i, zctrl):
        cc = self.cc
        if 0 <= i < len(cc.controllers):
            cc.controllers[i].set_zctrl(zctrl)
            try:
                cc.ui.setup_zynpots(cc)
            except Exception as e:
                logging.debug(f"setup_zynpots: {e}")

    def controller_zctrl(self, i):
        cs = self.cc.controllers
        return cs[i].zctrl if 0 <= i < len(cs) else None

    def set_controller_title(self, i, title):
        # The Qt controllers show zctrl.short_name; a title of their own isn't there (yet)
        if 0 <= i < 4:
            self.titles[i] = title

    def shown(self):
        return self.cc.shown and self.view.visible()

    def mode(self):
        return getattr(self.cc, "_mode", "control")

    def midi_learning(self):
        return getattr(self.cc, "midi_learning", 0)

    def midi_learn(self, i, mode):
        self.cc.midi_learn(i, mode)

    def exit_midi_learn(self):
        self.cc.exit_midi_learn()

    def controller_options(self, i):
        from zynqt.screens.controller_options import show_controller_options
        show_controller_options(self.cc, i)

    def cuia(self, name, params):
        if name == "menu":
            return self.cc.show_menu()
        f = getattr(self.cc, "cuia_" + name, None)
        if callable(f):
            return f(params)
        if name not in _warned:
            _warned.add(name)
            logging.warning(f"Tk widget shim: ChainControl has no cuia_{name}")
        return False
