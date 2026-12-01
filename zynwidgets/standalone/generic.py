# SPDX-License-Identifier: GPL-3.0-or-later
"""A plain declaration for a plugin without one: its input ports as faders / toggles / selectors,
eight per page in sections of four, a tab per page (the runner uses it)."""

import zynwidgets as zw

PER_PAGE = 8


def generic_widget(name, symbols):
    """A zw.Widget class for these input symbols"""
    pages = [symbols[i:i + PER_PAGE] for i in range(0, len(symbols), PER_PAGE)] or [[]]
    tabs = [str(i + 1) for i in range(len(pages))]

    class Generic(zw.Widget):
        API = (0, 4)
        title = name
        tab = zw.state(0)

        def build(self):
            syms = pages[min(self.tab, len(pages) - 1)]
            head = [zw.Label(name.upper(), weight=10)]
            if len(pages) > 1:
                head.append(zw.TabBar(tabs[:12], bind="tab", weight=min(12, len(tabs)) * 1.5))
            n0 = self.tab * PER_PAGE
            secs = [zw.Section(f"{n0 + i + 1}-{n0 + min(i + 4, len(syms))}", *(zw.auto(s) for s in syms[i:i + 4]))
                    for i in range(0, len(syms), 4)]
            return zw.Column(zw.Row(*head, weight=1), zw.Row(*secs, weight=8) if secs else zw.Spacer(8))

    Generic.__name__ = "Generic"
    return Generic
