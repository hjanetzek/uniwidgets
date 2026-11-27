# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Echo, a manual QML port of dmtry3's widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
"Eka by dmtry3"). Two screens as on Tk:
- the tap map: the echo impulses (L up, R down, ping-pong alternating), the live wet ribbon,
  draggable L/R handles (time sideways, snapped to tempo divisions when synced; feedback by the
  distance from the middle; linked times keep their ratio), the loop filter bar (drag the
  nearer edge), IN/DK/OUT meters, buttons MODE, ROUTE, SYNC, FX, FREEZE, TRAILS (long: bypass);
- the FX screen: an X-Y pad (time FX x, filter FX y; SNAP springs back on release), the wash
  slider with its 0 button, buttons MAIN, LINK, HOLD/SNAP 0, ZERO 0, FREEZE, TRAILS.
Buttons select the matching control page; when synced the time knobs are titled with their
division (Tk: zctrl.short_name). QML: EkaEcho.qml."""

from PySide6.QtCore import Slot

from zynthian_widgets_qt.ports.base import PortModel
from zynthian_widgets_qt.ports.eka_echo import logic as L

QML = "EkaEcho.qml"


class Model(PortModel):
    REFRESH_SEC = 0.08
    CTL_SYMS = tuple(L.DEFAULTS)

    def ctl_key(self):
        k = super().ctl_key()
        return None if k is None else (k, self.fx_view, self.fx_snap)

    def __init__(self, control, parent=None):
        super().__init__(control, parent)
        self.wet = ([L.FLOOR_DB] * L.TRACE_STEPS, [L.FLOOR_DB] * L.TRACE_STEPS)
        self.hold = [L.FLOOR_DB, 0.0, L.FLOOR_DB]
        self.levels = [L.FLOOR_DB, 0.0, L.FLOOR_DB]
        self.bpm = 120.0
        self.act = (375.0, 500.0)
        self.fx_view = False
        self.fx_snap = False
        self._titles = {}
        self._drag = None

    def _read(self):
        st = {k: self.ctl(k, d) for k, d in L.DEFAULTS.items()}
        st["mode"] = int(L.clamp(round(st["mode"]), 0, 3))
        st["routing"] = int(L.clamp(round(st["routing"]), 0, 2))
        return st

    def _sync_titles(self, st):
        if st["sync"] >= 0.5:
            want = {"time_l": f"Time L {L.nearest_division(st['time_l'], self.bpm)[0]}",
                    "time_r": f"Time R {L.nearest_division(st['time_r'], self.bpm)[0]}"}
        else:
            want = {"time_l": "Time L", "time_r": "Time R"}
        if want == self._titles:
            return
        self._titles = dict(want)
        for sym, title in want.items():
            z = self.processor.controllers_dict.get(sym)
            if z is not None:
                try:
                    z.short_name = title
                except Exception:
                    pass
            for zgc in getattr(self.control, "zgui_controllers", None) or ():
                if getattr(zgc, "zctrl", None) is z:
                    zgc.set_title(title)

    def compute(self, fresh):
        st = self._read()
        if st["fx_zero"] >= 0.5:
            for s in ("time_fx", "filter_fx", "wash_fx", "fx_zero"):
                self.put(s, 0)
                st[s] = 0.0
        byp = st["bypass"] >= 0.5
        if fresh:
            mon = lambda k, d, hi: L.clamp(self.mon(k, d), L.FLOOR_DB if d < 0 else 0.0, hi)
            self.levels = [mon("in_peak", L.FLOOR_DB, 12.0), mon("duck_db", 0.0, 24.0), mon("out_peak", L.FLOOR_DB, 12.0)]
            self.bpm = L.clamp(self.mon("host_bpm", 120.0), 20.0, 400.0)
            self.act = (L.clamp(self.mon("actual_ms_l", st["time_l"]), L.MIN_MS, L.MAX_MS),
                        L.clamp(self.mon("actual_ms_r", st["time_r"]), L.MIN_MS, L.MAX_MS))
            for i in (0, 2):
                v = self.levels[i]
                self.hold[i] = v if v >= self.hold[i] else max(v, self.hold[i] - 1.2)
            d = self.levels[1]
            self.hold[1] = d if d >= self.hold[1] else max(d, self.hold[1] - 0.8)
            for ring, k in zip(self.wet, ("wet_l_db", "wet_r_db")):
                ring.pop(0)
                ring.append(L.clamp(self.mon(k, L.FLOOR_DB), L.FLOOR_DB, 12.0))
        self._sync_titles(st)

        sync = st["sync"] >= 0.5
        bpm = self.bpm
        mode_name, mode_col = L.MODES[st["mode"]]
        if byp:
            badge, badge_col = "BYPASS", ""
        elif st["freeze"] >= 0.5:
            badge, badge_col = "FREEZE", "#74c0fc"
        elif st["trails"] >= 0.5:
            badge, badge_col = "TRAILS (MUTE IN)", "#ffd43b"
        else:
            badge, badge_col = f"{mode_name} · {bpm:.0f} BPM", mode_col
        wet = [[round(L.clamp((v - L.FLOOR_DB) / -L.FLOOR_DB, 0.0, 1.0), 3) for v in ring] for ring in self.wet]
        tfx, ffx, wfx = st["time_fx"], st["filter_fx"], st["wash_fx"]
        fx_nonzero = abs(tfx) >= 0.75 or abs(ffx) >= 0.75 or wfx >= 0.75
        mfrac = lambda v: L.clamp((v - L.FLOOR_DB) / (6.0 - L.FLOOR_DB), 0.0, 1.0)
        out = {
            "bypass": byp, "fxView": self.fx_view, "snap": self.fx_snap, "sync": sync,
            "mode": mode_name, "modeColor": mode_col, "route": L.ROUTINGS[st["routing"]][0],
            "routeColor": L.ROUTINGS[st["routing"]][1],
            "freeze": st["freeze"] >= 0.5, "trails": st["trails"] >= 0.5, "link": st["time_link"] >= 0.5,
            "fxNonzero": fx_nonzero, "badge": badge, "badgeColor": badge_col, "wetL": wet[0], "wetR": wet[1],
            "meters": [mfrac(self.levels[0]), L.clamp(self.levels[1] / 24.0, 0.0, 1.0), mfrac(self.levels[2])],
            "holds": [mfrac(self.hold[0]), -1, mfrac(self.hold[2])],
            "hot": [self.levels[0] > -0.5, False, self.levels[2] > -0.5],
        }
        if self.fx_view:
            link = "LINK" if out["link"] else "L ONLY"
            if sync:
                hdr = (f"FX · {L.nearest_division(st['time_l'], bpm)[0]}/{L.nearest_division(st['time_r'], bpm)[0]}"
                       f" → {L.fmt_sync_ms(self.act[0], bpm)}/{L.fmt_sync_ms(self.act[1], bpm)} · {link}")
            else:
                hdr = f"FX · {st['time_l']:.0f}/{st['time_r']:.0f}ms → {self.act[0]:.0f}/{self.act[1]:.0f}ms · {link}"
            mult = 1.0 if abs(tfx) < 0.75 else 2.0 ** (2.0 * tfx * 0.01)
            flt = f"HPF {ffx:+.0f}%" if ffx > 0.5 else (f"LPF {ffx:+.0f}%" if ffx < -0.5 else "FLAT")
            if abs(tfx) >= abs(ffx) and abs(tfx) >= 0.75:
                pcol = "#4dabf7" if tfx < 0 else "#ffa94d"
            elif abs(ffx) >= 0.75:
                pcol = "#63e6be" if ffx > 0 else "#4dabf7"
            else:
                pcol = ""
            out.update(header=hdr, padX=0.5 + L.clamp(tfx / 100.0, -1, 1) * 0.5, padY=0.5 - L.clamp(ffx / 100.0, -1, 1) * 0.5,
                       padActive=abs(tfx) >= 0.75 or abs(ffx) >= 0.75, padColor=pcol,
                       readout=f"TIME {tfx:+.0f}% ({mult:.2f}x) · {flt}", wash=L.clamp(wfx / 100.0, 0, 1),
                       washText=f"WASH FX  {wfx:.0f}%", washOn=wfx >= 0.75)
            return out

        fx_active = abs(tfx) >= 0.75
        ms_l = self.act[0] if (sync or fx_active) else st["time_l"]
        ms_r = self.act[1] if (sync or (fx_active and out["link"])) else st["time_r"]
        fb = L.effective_feedback(st)
        dist = L.handle_dist(st["feedback"])
        tw, _ = self.plot("taps")
        fx_tag = f" · FX {tfx:+.0f}%" if fx_active else ""
        if sync:
            tl, tr = L.fmt_sync_ms(ms_l, bpm), L.fmt_sync_ms(ms_r, bpm)
            hdr = f"L {tl} · R {tr}{fx_tag} · FB {st['feedback']:.0f}% · MIX {st['mix']:.0f}%"
        else:
            tl = tr = ""
            hdr = f"L {ms_l:.0f}ms · R {ms_r:.0f}ms{fx_tag} · FB {st['feedback']:.0f}% · MIX {st['mix']:.0f}%"
        hpf, lpf, ffx_on = L.effective_filter(st["hpf_hz"], st["lpf_hz"], ffx)
        out.update(
            header=hdr,
            ticks=[{"x": x, "label": lbl} for x, lbl in L.time_ticks(sync, bpm, tw)],
            taps=[{"x": x, "amp": a, "up": up} for x, a, up in L.taps(ms_l, ms_r, fb, st["routing"] == 1)],
            lx=L.ms_frac(ms_l), rx=L.ms_frac(ms_r), dist=dist, ltag=tl, rtag=tr,
            hpfX=L.freq_frac(hpf), lpfX=max(L.freq_frac(lpf), L.freq_frac(hpf) + 0.005),
            tone=f"LOOP HPF {L.fmt_freq(hpf)} — LPF {L.fmt_freq(lpf)}{' [FX]' if ffx_on else ''}"
                 f"  ·  DRV {st['drive_pct']:.0f}%  ·  MOD {st['mod_depth']:.0f}%",
        )
        return out

    # Touch (EkaEcho.qml): fractions of the area touched

    @Slot(float, float, bool)
    def tapDrag(self, fx, fy, first):
        if first:
            which = "L" if fy <= 0.5 else "R"
            tl, tr = max(L.MIN_MS, self.ctl("time_l", 375.0)), max(L.MIN_MS, self.ctl("time_r", 500.0))
            self._drag = ("tap", which, tr / tl if which == "L" else tl / tr)
            self.select_group("g_time", "Time")
        if not self._drag or self._drag[0] != "tap":
            return
        _, which, ratio = self._drag
        ms = L.frac_ms(fx)
        synced = self.ctl("sync", 1.0) >= 0.5
        if synced:
            ms = L.nearest_division(ms, self.bpm)[1]
        sym, other = ("time_l", "time_r") if which == "L" else ("time_r", "time_l")
        new_ms = round(L.clamp(ms, L.MIN_MS, L.MAX_MS), 1)
        self.put(sym, new_ms)
        if self.ctl("time_link", 1.0) >= 0.5:
            o = L.clamp(new_ms * ratio, L.MIN_MS, L.MAX_MS)
            if synced:
                o = L.nearest_division(o, self.bpm)[1]
            self.put(other, round(L.clamp(o, L.MIN_MS, L.MAX_MS), 1))
        d = (0.5 - fy) if which == "L" else (fy - 0.5)
        self.put("feedback", round(L.feedback_from_y(d / 0.46), 1))
        self.refresh()

    @Slot(float, bool)
    def toneDrag(self, fx, first):
        if first:
            st = self._read()
            h, l = L.freq_frac(st["hpf_hz"]), L.freq_frac(st["lpf_hz"])
            self._drag = ("tone", "hpf" if abs(fx - h) <= abs(fx - l) else "lpf")
            self.select_group("g_tone", "Tone")
        if not self._drag or self._drag[0] != "tone":
            return
        f = L.frac_freq(fx)
        if self._drag[1] == "hpf":
            self.put("hpf_hz", round(L.clamp(f, 20.0, 1000.0), 1))
        else:
            self.put("lpf_hz", round(L.clamp(f, 500.0, 20000.0), 1))
        self.refresh()

    @Slot(float, float, bool)
    def padDrag(self, fx, fy, first):
        if first:
            self._drag = ("xy",)
            self.select_group("g_fx", "Effects")
        tfx = (L.clamp(fx, 0, 1) * 2.0 - 1.0) * 100.0
        ffx = (1.0 - L.clamp(fy, 0, 1) * 2.0) * 100.0
        self.put("time_fx", 0.0 if abs(tfx) < 4.0 else round(tfx, 1))
        self.put("filter_fx", 0.0 if abs(ffx) < 4.0 else round(ffx, 1))
        self.refresh()

    @Slot(float, bool)
    def washDrag(self, fx, first):
        if first or self._drag is None:
            self._drag = ("fx", "wash_fx")
            self.select_group("g_fx", "Effects")
        self.put("wash_fx", round(L.clamp(fx, 0, 1) * 100.0, 1))
        self.refresh()

    @Slot()
    def release(self):
        d, self._drag = self._drag, None
        if d and self.fx_snap:
            if d[0] == "xy":
                self.put("time_fx", 0.0)
                self.put("filter_fx", 0.0)
            elif d[0] == "fx":
                self.put(d[1], 0.0)
        self.refresh()

    @Slot(str)
    def button(self, key):
        """A short tap on a button (Tk's _on_press per key)"""
        if key == "fx":
            self.fx_view = not self.fx_view
            self.select_group(*(("g_fx", "Effects") if self.fx_view else ("g_time", "Time")))
        elif key == "zero":
            for s in ("time_fx", "filter_fx", "wash_fx"):
                self.put(s, 0.0)
            self.select_group("g_fx", "Effects")
        elif key == "z_wash_fx":
            self.put("wash_fx", 0.0)
            self.select_group("g_fx", "Effects")
        elif key == "mode":
            self.put("mode", (int(round(self.ctl("mode", 1.0))) + 1) % len(L.MODES))
            self.select_group("g_mode", "Mode & Sync")
        elif key == "route":
            self.put("routing", (int(round(self.ctl("routing"))) + 1) % len(L.ROUTINGS))
            self.select_group("g_mode", "Mode & Sync")
        elif key == "sync":
            self.toggle_ctl("sync", 1.0)
            self.select_group("g_mode", "Mode & Sync")
        elif key == "link":
            self.toggle_ctl("time_link", 1.0)
            self.select_group("g_fx", "Effects")
        elif key == "snap":
            self.fx_snap = not self.fx_snap
            self.select_group("g_fx", "Effects")
        elif key == "freeze":
            self.toggle_ctl("freeze")
            self.select_group("g_perf", "Perform")
        elif key == "trails":
            self.toggle_ctl("trails")
            self.select_group("g_perf", "Perform")
        self.refresh()

    @Slot()
    def toggleBypass(self):
        self.toggle_ctl("bypass")
        self.select_group("g_perf", "Perform")
        self.refresh()
