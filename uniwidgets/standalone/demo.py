# SPDX-License-Identifier: GPL-3.0-or-later
"""A ParamModel on fake values (no audio): the runner's --demo, tests, and a reference backend."""

import math
import time

from uniwidgets.standalone.params import BaseParamModel


class DemoModel(BaseParamModel):
    """Inputs keep what is set; outputs move within their ranges. An output whose symbol contains an
    input's (mon_model_active and model) follows that input after a short delay, like a plugin
    reporting what it switched to"""

    follow_sec = 0.4

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.t0 = time.monotonic()
        self.sets = []
        self.notes = []
        ins = sorted(self.values, key=len, reverse=True)
        self.follow = {}
        for p in self.ports():
            if p.output:
                src = next((s for s in ins if len(s) >= 4 and s in p.symbol), None)
                if src is not None:
                    self.follow[p.symbol] = src
        self._changed = {}

    def set(self, symbol, value):
        super().set(symbol, value)
        self.sets.append((symbol, float(value)))
        self._changed[symbol] = time.monotonic()

    def monitors(self):
        now = time.monotonic()
        t = now - self.t0
        for p in self.ports():
            if not p.output:
                continue
            src = self.follow.get(p.symbol)
            if src is not None:
                if now - self._changed.get(src, 0.0) >= self.follow_sec:
                    self.mons[p.symbol] = self.values[src]
                continue
            f = 0.5 + 0.5 * math.sin(t * 1.3 + len(p.symbol))
            v = p.min + f * (p.max - p.min)
            self.mons[p.symbol] = round(v) if p.integer else v
        return dict(self.mons)

    def note(self, on, note, vel, chan):
        self.notes.append((on, note, vel, chan))
