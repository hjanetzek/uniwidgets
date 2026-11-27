# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Q-4, a manual QML port of dmtry3's widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
"Eka by dmtry3"): the 4-band EQ curve over the 24-band live spectrum, draggable band nodes
(frequency sideways, gain up/down; double tap: 0 dB) and HPF/LPF handles (double tap: off), the
selected band's info and a Q slider, IN/OUT meters, buttons B1-B4 (tap: select and its control
page, long press: band off/on), TYPE, SOLO, AUTO (long press: bypass). The selected band follows
the control page (g_b1..g_b4) as on Tk. QML: EkaQ4.qml."""

import math
import time

from PySide6.QtCore import Slot

from zynthian_widgets_qt.ports.base import PortModel, points
from zynthian_widgets_qt.ports.eka_q4 import logic as L

QML = "EkaQ4.qml"
DOUBLE_TAP_SEC = 0.35
PICK_PX = 28.0


class Model(PortModel):
    REFRESH_SEC = 0.08
    CTL_SYMS = tuple(L.DEFAULTS)

    def ctl_key(self):
        k = super().ctl_key()
        return None if k is None else (k, self.current_group(), self.selected)

    def __init__(self, control, parent=None):
        super().__init__(control, parent)
        self.selected = 0
        self.last_group = None
        self.saved_types = [0, 0, 0, 0]
        self.spec = [L.SPEC_FLOOR] * L.SPEC_BINS
        self.hold = [L.SPEC_FLOOR, L.SPEC_FLOOR]
        self.levels = [L.SPEC_FLOOR, L.SPEC_FLOOR]
        self._curve_key = None
        self._curves = ([], [])
        self._spec_pts = ([], [])
        self._nodes = {}            # key -> (x, y) in pixels of the graph
        self._drag = None
        self._last_tap = (None, 0.0)

    def resized(self):
        super().resized()
        self._curve_key = None
        self._spec_pts = ([], [])

    def set_processor(self, processor):
        self.last_group = None
        super().set_processor(processor)

    def _follow_page(self):
        group = self.current_group()
        if group != self.last_group:
            self.last_group = group
            if group in ("g_b1", "g_b2", "g_b3", "g_b4"):
                self.selected = int(group[-1]) - 1

    def compute(self, fresh):
        self._follow_page()
        st = {k: self.ctl(k, d) for k, d in L.DEFAULTS.items()}
        byp = st["bypass"] >= 0.5
        gw, gh = self.plot("graph")
        if fresh:
            for i, k in enumerate(("in_peak", "out_peak")):
                v = L.clamp(self.mon(k, L.SPEC_FLOOR), L.SPEC_FLOOR, 12.0)
                self.levels[i] = v
                self.hold[i] = v if v >= self.hold[i] else max(v, self.hold[i] - 1.2)
            for i in range(L.SPEC_BINS):
                raw = L.clamp(self.mon(f"spec_{i}", L.SPEC_FLOOR), L.SPEC_FLOOR, 0.0)
                self.spec[i] = raw if raw >= self.spec[i] else self.spec[i] - 2.2
            line = []
            for i, v in enumerate(self.spec):
                norm = L.clamp((v - L.SPEC_FLOOR) / -L.SPEC_FLOOR, 0.0, 1.0)
                line += (L.spectrum_x(i) * gw, gh - norm * gh * 0.92)
            self._spec_pts = (points([0.0, gh] + line + [gw, gh]), points(line))

        key = (tuple(st.values()), self.selected, gw, gh)
        if key != self._curve_key:
            self._curve_key = key
            g_st, b_st = L.build_stage_coeffs(st)
            total = list(g_st) + [c for b in b_st for c in b]
            sel = b_st[self.selected]
            self._curves = (points(L.response(total, gw, gh)), points(L.response(sel, gw, gh)) if sel else [])

        solo = int(round(st["solo_band"]))
        y0 = 1.0 - L.db_frac(0.0)
        nodes = []
        self._nodes = {}
        for idx, col, _fmin, _fmax, _qmin, _qmax, types, off_idx in L.BAND_SPECS:
            p = f"b{idx + 1}"
            btype = int(round(st[p + "_type"]))
            off = btype == off_idx
            notch = idx in (1, 2) and btype == 1
            nx = L.freq_frac(st[p + "_freq"])
            ny = y0 if (off or notch) else 1.0 - L.db_frac(st[p + "_gain"])
            nodes.append({"x": nx, "y": ny, "color": col, "off": off, "sel": idx == self.selected,
                          "solo": solo == idx + 1 and not byp})
            self._nodes[f"b{idx}"] = (nx * gw, ny * gh)
        hx, lx = L.freq_frac(st["hpf_freq"]), L.freq_frac(st["lpf_freq"])
        self._nodes["hpf"] = (hx * gw, y0 * gh)
        self._nodes["lpf"] = (lx * gw, y0 * gh)

        badges = []
        if byp:
            badges.append("BYPASS")
        else:
            if abs(st["tilt_db"]) >= 0.05:
                badges.append(f"TILT {st['tilt_db']:+.1f}dB")
            if abs(st["scale_pct"] - 100.0) >= 0.5:
                badges.append(f"SCALE {st['scale_pct']:.0f}%")
            if solo > 0:
                badges.append(f"SOLO B{solo}")

        sb = L.BAND_SPECS[self.selected]
        p = f"b{self.selected + 1}"
        t_idx = int(L.clamp(round(st[p + "_type"]), 0, len(sb[6]) - 1))
        qfrac = math.log(L.clamp(st[p + "_q"], sb[4], sb[5]) / sb[4]) / math.log(sb[5] / sb[4])
        mfrac = lambda v: L.clamp((v - L.SPEC_FLOOR) / (6.0 - L.SPEC_FLOOR), 0.0, 1.0)
        return {
            "bypass": byp, "selected": self.selected, "solo": solo,
            "specFill": self._spec_pts[0], "specLine": self._spec_pts[1],
            "total": self._curves[0], "sel": self._curves[1],
            "nodes": nodes,
            "hpfX": hx, "hpfOn": st["hpf_freq"] > 20.5, "lpfX": lx, "lpfOn": st["lpf_freq"] < 19900.0, "zeroY": y0,
            "badge": " · ".join(badges),
            "info": f"B{self.selected + 1} {sb[6][t_idx]} · {L.fmt_freq(st[p + '_freq'])} · {st[p + '_gain']:+.1f} dB",
            "typeName": sb[6][t_idx],
            "q": qfrac, "qText": f"Q {st[p + '_q']:.2f}",
            "meters": [mfrac(v) for v in self.levels], "holds": [mfrac(v) for v in self.hold],
            "hot": [v > -0.5 for v in self.levels],
            "bandOff": [int(round(st[f"b{i + 1}_type"])) == L.BAND_SPECS[i][7] for i in range(4)],
            "auto": st["auto_gain"] >= 0.5,
        }

    # Touch (EkaQ4.qml); graph coordinates in pixels of the "graph" plot

    def _select_band(self, idx):
        self.selected = idx
        self.last_group = f"g_b{idx + 1}"
        self.select_group(self.last_group)

    def _apply_node(self, key, x, y):
        gw, gh = self.plot("graph")
        freq = L.frac_freq(x / gw)
        if key == "hpf":
            self.put("hpf_freq", round(L.clamp(freq, 20.0, 600.0), 1))
        elif key == "lpf":
            self.put("lpf_freq", round(L.clamp(freq, 2000.0, 20000.0), 1))
        else:
            idx = int(key[1:])
            spec = L.BAND_SPECS[idx]
            self.put(f"b{idx + 1}_freq", round(L.clamp(freq, spec[2], spec[3]), 1))
            self.put(f"b{idx + 1}_gain", round(L.frac_db(1.0 - y / gh), 2))

    @Slot(float, float)
    def graphPress(self, x, y):
        best, best_d2 = None, PICK_PX * PICK_PX
        for k, (nx, ny) in self._nodes.items():
            d2 = (x - nx) ** 2 + (y - ny) ** 2
            if d2 <= best_d2:
                best, best_d2 = k, d2
        if best is None:
            best = f"b{self.selected}"
        now = time.monotonic()
        prev, t = self._last_tap
        self._last_tap = (best, now)
        if prev == best and now - t <= DOUBLE_TAP_SEC:
            if best == "hpf":
                self.put("hpf_freq", 20.0)
            elif best == "lpf":
                self.put("lpf_freq", 20000.0)
            else:
                self.put(f"b{int(best[1:]) + 1}_gain", 0.0)
            self._last_tap = (None, 0.0)
            self._drag = None
            self.refresh()
            return
        if best.startswith("b"):
            self._select_band(int(best[1:]))
        else:
            self.select_group("g_cuts")
        self._drag = best
        self._apply_node(best, x, y)
        self.refresh()

    @Slot(float, float)
    def graphMove(self, x, y):
        if self._drag:
            self._apply_node(self._drag, x, y)
            self.refresh()

    @Slot()
    def graphRelease(self):
        self._drag = None

    @Slot(float)
    def setQ(self, t):
        spec = L.BAND_SPECS[self.selected]
        self.put(f"b{self.selected + 1}_q", round(spec[4] * (spec[5] / spec[4]) ** L.clamp(t, 0.0, 1.0), 2))
        self.refresh()

    @Slot(int)
    def selectBand(self, idx):
        self._select_band(idx)
        self.refresh()

    @Slot(int)
    def toggleBandOff(self, idx):
        sym = f"b{idx + 1}_type"
        off = L.BAND_SPECS[idx][7]
        cur = int(round(self.ctl(sym)))
        if cur == off:
            self.put(sym, self.saved_types[idx] if self.saved_types[idx] != off else 0)
        else:
            self.saved_types[idx] = cur
            self.put(sym, off)
        self.refresh()

    @Slot()
    def cycleType(self):
        idx = self.selected
        types, off = L.BAND_SPECS[idx][6], L.BAND_SPECS[idx][7]
        nxt = (int(round(self.ctl(f"b{idx + 1}_type"))) + 1) % len(types)
        if nxt != off:
            self.saved_types[idx] = nxt
        self.put(f"b{idx + 1}_type", nxt)
        self.refresh()

    @Slot()
    def toggleSolo(self):
        want = self.selected + 1
        self.put("solo_band", 0 if int(round(self.ctl("solo_band"))) == want else want)
        self.refresh()
