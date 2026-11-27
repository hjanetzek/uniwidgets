# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Press, a manual QML port of dmtry3's widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
"Eka by dmtry3"): transfer curve (drag: threshold sideways, ratio up/down), the scrolling
in/out/gain-reduction timeline, IN/GR/OUT meters, a status line, four switches and the mode
button (tap: next mode, long press: bypass). Same controls and information as the Tk widget;
QML draws it (EkaPress.qml), this model reads the plugin and computes the curves."""

import time

from PySide6.QtCore import Slot

from zynthian_widgets_qt.ports.base import PortModel, points
from zynthian_widgets_qt.ports.eka_press import logic as L

QML = "EkaPress.qml"
PARAMS = ("threshold", "ratio", "makeup", "mix", "attack", "release", "knee", "mode", "sc_hpf",
          "drive", "auto_release", "auto_makeup", "sc_listen", "soft_clip", "bypass")
KNOB_ACTIVE_HOLD_SEC = 0.30
KNOB_MONITOR_SEC = 0.25
DRAG_SEC = 0.04


class Model(PortModel):
    REFRESH_SEC = 0.10
    CTL_SYMS = PARAMS

    def __init__(self, control, parent=None):
        super().__init__(control, parent)
        self.in_ring = [L.FLOOR_DB] * L.TRACE_STEPS
        self.out_ring = [L.FLOOR_DB] * L.TRACE_STEPS
        self.gr_ring = [0.0] * L.TRACE_STEPS
        self.hold = [L.FLOOR_DB, 0.0, L.FLOOR_DB]
        self._params = None
        self._param_ts = 0.0
        self._curve_key = None
        self._curve = []
        self._traces = {}
        self._drag_ts = 0.0
        self._drag_pending = None

    def monitor_interval(self):
        # (Tk: monitor reads slow down while a knob turns, "without blocking on Jalv monitor IPC")
        return KNOB_MONITOR_SEC if time.monotonic() - self._param_ts < KNOB_ACTIVE_HOLD_SEC else self.REFRESH_SEC

    def resized(self):
        super().resized()
        self._curve_key = None
        self._traces = {}

    def compute(self, fresh):
        p = {s: self.ctl(s, d) for s, d in zip(PARAMS, (-18.0, 4.0, 0.0, 100.0, 10.0, 150.0, 6.0, 0.0, 20.0,
                                                        0.0, 0.0, 0.0, 0.0, 1.0, 0.0))}
        key = tuple(p.values())
        if key != self._params:
            self._params = key
            self._param_ts = time.monotonic()
        mode = int(L.clamp(round(p["mode"]), 0, len(L.MODES) - 1))
        byp = p["bypass"] >= 0.5
        in_db = L.clamp(self.mon("in_peak", L.FLOOR_DB), L.FLOOR_DB, 6.0)
        out_db = L.clamp(self.mon("out_peak", L.FLOOR_DB), L.FLOOR_DB, 6.0)
        sc_db = L.clamp(self.mon("sc_peak", L.FLOOR_DB), L.FLOOR_DB, 6.0)
        gr_db = 0.0 if byp else L.clamp(self.mon("gr_db", 0.0), 0.0, 36.0)

        if fresh:
            for ring, v in ((self.in_ring, in_db), (self.out_ring, out_db), (self.gr_ring, gr_db)):
                ring.pop(0)
                ring.append(v)
            self.hold[0] = max(in_db, self.hold[0] - 1.2)
            self.hold[2] = max(out_db, self.hold[2] - 1.2)
            self.hold[1] = 0.0 if byp else max(gr_db, self.hold[1] - 0.8)
            self._traces = {}
        elif byp:
            self.hold[1] = 0.0

        # Transfer curve and the operating point (the "curve" plot)
        cw, ch = self.plot("curve")
        eff_k = L.mode_knee_db(p["knee"], mode)
        ckey = (round(p["threshold"], 2), round(p["ratio"], 3), round(eff_k, 2), cw, ch)
        if ckey != self._curve_key:
            self._curve_key = ckey
            self._curve = points(L.curve(p["threshold"], p["ratio"], eff_k, cw, ch))
        sc = L.clamp(sc_db, L.FLOOR_DB, L.CEIL_DB)
        op_y = L.clamp(sc - gr_db, L.FLOOR_DB, L.CEIL_DB)

        # Timeline (the "trace" plot), recomputed when the rings moved
        if not self._traces:
            tw, th = self.plot("trace")
            audio = max(self.in_ring) > L.FLOOR_DB + 0.05 or max(self.out_ring) > L.FLOOR_DB + 0.05
            grs = max(self.gr_ring) > 0.05
            lvl = lambda v: th - L.db_frac(v) * th
            grf = lambda v: L.clamp(v, 0.0, L.MAX_GR_DB) * th * 0.72 / L.MAX_GR_DB
            self._traces = {
                "inFill": points(L.trace(self.in_ring, tw, th, lvl, th)) if audio else [],
                "outLine": points(L.trace(self.out_ring, tw, th, lvl)) if audio else [],
                "grFill": points(L.trace(self.gr_ring, tw, th, grf, 0.0)) if grs else [],
                "grLine": points(L.trace(self.gr_ring, tw, th, grf)) if grs else [],
            }

        label, _ = L.MODES[mode]
        ratio_txt = "LIM" if p["ratio"] >= 19.9 else f"{p['ratio']:.1f}:1"
        hpf = "OFF" if p["sc_hpf"] <= 20.5 else f"{p['sc_hpf']:.0f}Hz"
        st = {
            "mode": mode, "modeLabel": label, "bypass": byp,
            "thresh": L.db_frac(p["threshold"]),
            "trText": f"{p['threshold']:.0f}dB {ratio_txt}",
            "curve": self._curve,
            "opX": L.db_frac(sc), "opY": L.db_frac(op_y), "opRaw": L.db_frac(sc), "drop": gr_db > 0.2,
            "grText": "BYPASS" if byp else ("GR " + (f"-{gr_db:.1f} dB" if gr_db >= 0.05 else "0.0 dB")),
            "grHot": gr_db >= 0.5,
            "scListen": p["sc_listen"] >= 0.5,
            "meters": [L.db_frac(in_db), L.clamp(gr_db / L.MAX_GR_DB, 0.0, 1.0), L.db_frac(out_db)],
            "holds": [L.db_frac(self.hold[0]), L.clamp(self.hold[1] / L.MAX_GR_DB, 0.0, 1.0), L.db_frac(self.hold[2])],
            "hot": [in_db > -0.5, False, out_db > -0.5],
            "status": f"A {p['attack']:.1f}ms  R {p['release']:.0f}ms  K {p['knee']:.0f}dB  "
                      f"HPF {hpf}  DRV {p['drive']:.0f}%  MIX {p['mix']:.0f}%",
            "switches": [p[s] >= 0.5 for s, _, _ in L.SWITCHES],
        }
        st.update(self._traces)
        return st

    # Touch (EkaPress.qml)

    @Slot(float, float, bool)
    def dragTransfer(self, nx, ny, final):
        """Drag on the curve: threshold from x, ratio from y (0..1 of the plot); throttled as Tk
        (DRAG_SEC), the last position applied on release"""
        now = time.monotonic()
        tr = L.transfer_from_touch(nx, ny)
        if not final and now - self._drag_ts < DRAG_SEC:
            self._drag_pending = tr
            return
        if final and tr is None:
            tr = self._drag_pending
        self._drag_ts = now
        self._drag_pending = None
        if abs(tr[0] - self.ctl("threshold", -18.0)) > 1e-4:
            self.put("threshold", tr[0])
        if abs(tr[1] - self.ctl("ratio", 4.0)) > 1e-4:
            self.put("ratio", tr[1])
        self.refresh()

    @Slot()
    def nextMode(self):
        self.put("mode", (int(L.clamp(round(self.ctl("mode")), 0, 3)) + 1) % len(L.MODES))
        self.refresh()

    @Slot()
    def toggleBypass(self):
        self.toggle_ctl("bypass")
        self.refresh()

    @Slot(int)
    def toggleSwitch(self, i):
        self.toggle_ctl(L.SWITCHES[i][0], 1.0 if i == 3 else 0.0)
        self.refresh()
