# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Q-4 as a zynwidgets declaration (the escape hatch: a Plot whose curve is drawn by a callback).

Function after dmtry3's Eka Q-4 widget (dmtry3/zynthian-eka, GPL-3.0-or-later, "Eka by dmtry3"):
the 4-band EQ response over the plugin's 24-band live spectrum, draggable band nodes
(frequency sideways, gain up/down; double tap: back to the default) and HPF/LPF nodes, the
selected band's controls, the cuts and output, IN/OUT meters. The biquad functions are copied
from the Eka widget / src/q4_core.c (GPL-3.0-or-later). An example: not installed by default
(the Qt UI's manual Eka Q-4 port wins over it; ZYNTHIAN_QT_WIDGET_PORTS=-eka_q4 shows this)."""

import math

import zynwidgets as zw

API = (0, 1)
SAMPLE_RATE = 48000.0
SPEC_BINS = 24
SPEC_F_MIN = 28.0
SPEC_F_MAX = 16000.0
SPEC_FLOOR = -60.0

BAND_SPECS = (
    # (idx, color, freq_min, freq_max, q_min, q_max, types, off_idx)
    (0, zw.Color("#4dabf7", contrast=True), 20.0, 1000.0, 0.2, 12.0, ("SHELF", "BELL", "PULTEC", "OFF"), 3),
    (1, zw.Color("#63e6be", contrast=True), 60.0, 4000.0, 0.2, 16.0, ("BELL", "NOTCH", "OFF"), 2),
    (2, zw.Color("#ffd43b", contrast=True), 250.0, 12000.0, 0.2, 16.0, ("BELL", "NOTCH", "OFF"), 2),
    (3, zw.Color("#ff8787", contrast=True), 800.0, 20000.0, 0.2, 12.0, ("SHELF", "BELL", "AIR", "OFF"), 3),
)
DEFAULTS = {
    "b1_freq": 100.0, "b1_gain": 0.0, "b1_q": 0.71, "b1_type": 0.0,
    "b2_freq": 400.0, "b2_gain": 0.0, "b2_q": 1.0, "b2_type": 0.0,
    "b3_freq": 2200.0, "b3_gain": 0.0, "b3_q": 1.0, "b3_type": 0.0,
    "b4_freq": 8000.0, "b4_gain": 0.0, "b4_q": 0.71, "b4_type": 0.0,
    "hpf_freq": 20.0, "lpf_freq": 20000.0, "tilt_db": 0.0, "slope": 0.0, "scale_pct": 100.0,
    "solo_band": 0.0, "auto_gain": 0.0, "output_db": 0.0, "bypass": 0.0,
}


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _biquad_mag_sq(b0, b1, b2, a1, a2, w):
    cw = math.cos(w)
    c2w = math.cos(2.0 * w)
    sw = math.sin(w)
    s2w = math.sin(2.0 * w)
    nr = b0 + b1 * cw + b2 * c2w
    ni = -(b1 * sw + b2 * s2w)
    dr = 1.0 + a1 * cw + a2 * c2w
    di = -(a1 * sw + a2 * s2w)
    den = dr * dr + di * di
    if den < 1e-24:
        den = 1e-24
    return (nr * nr + ni * ni) / den


def _mk_hpf(f, q, sr=SAMPLE_RATE):
    f = _clamp(f, 15.0, sr * 0.46)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    inv = 1.0 / (1.0 + alpha)
    return ((1.0 + cw) * 0.5 * inv, -(1.0 + cw) * inv, (1.0 + cw) * 0.5 * inv,
            -2.0 * cw * inv, (1.0 - alpha) * inv)


def _mk_lpf(f, q, sr=SAMPLE_RATE):
    f = _clamp(f, 15.0, sr * 0.46)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    inv = 1.0 / (1.0 + alpha)
    return ((1.0 - cw) * 0.5 * inv, (1.0 - cw) * inv, (1.0 - cw) * 0.5 * inv,
            -2.0 * cw * inv, (1.0 - alpha) * inv)


def _mk_peak(f, q, gdb, sr=SAMPLE_RATE):
    if abs(gdb) < 1e-4:
        return (1.0, 0.0, 0.0, 0.0, 0.0)
    f = _clamp(f, 15.0, sr * 0.46)
    A = 10.0 ** (gdb / 40.0)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    inv = 1.0 / (1.0 + alpha / A)
    return ((1.0 + alpha * A) * inv, -2.0 * cw * inv, (1.0 - alpha * A) * inv,
            -2.0 * cw * inv, (1.0 - alpha / A) * inv)


def _mk_low_shelf(f, q, gdb, sr=SAMPLE_RATE):
    if abs(gdb) < 1e-4:
        return (1.0, 0.0, 0.0, 0.0, 0.0)
    f = _clamp(f, 15.0, sr * 0.46)
    A = 10.0 ** (gdb / 40.0)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    sq = 2.0 * math.sqrt(A) * alpha
    inv = 1.0 / ((A + 1.0) + (A - 1.0) * cw + sq)
    return (A * ((A + 1.0) - (A - 1.0) * cw + sq) * inv,
            2.0 * A * ((A - 1.0) - (A + 1.0) * cw) * inv,
            A * ((A + 1.0) - (A - 1.0) * cw - sq) * inv,
            -2.0 * ((A - 1.0) + (A + 1.0) * cw) * inv,
            ((A + 1.0) + (A - 1.0) * cw - sq) * inv)


def _mk_high_shelf(f, q, gdb, sr=SAMPLE_RATE):
    if abs(gdb) < 1e-4:
        return (1.0, 0.0, 0.0, 0.0, 0.0)
    f = _clamp(f, 15.0, sr * 0.46)
    A = 10.0 ** (gdb / 40.0)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    sq = 2.0 * math.sqrt(A) * alpha
    inv = 1.0 / ((A + 1.0) - (A - 1.0) * cw + sq)
    return (A * ((A + 1.0) + (A - 1.0) * cw + sq) * inv,
            -2.0 * A * ((A - 1.0) + (A + 1.0) * cw) * inv,
            A * ((A + 1.0) + (A - 1.0) * cw - sq) * inv,
            2.0 * ((A - 1.0) - (A + 1.0) * cw) * inv,
            ((A + 1.0) - (A - 1.0) * cw - sq) * inv)


def _mk_notch(f, q, sr=SAMPLE_RATE):
    f = _clamp(f, 15.0, sr * 0.46)
    w0 = 2.0 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    inv = 1.0 / (1.0 + alpha)
    return (inv, -2.0 * cw * inv, inv, -2.0 * cw * inv, (1.0 - alpha) * inv)


def build_stage_coeffs(state):
    """Build per-band and global biquad coefficient lists matching src/q4_core.c."""
    scale = _clamp(state["scale_pct"], 0.0, 200.0) * 0.01
    global_stages = []
    band_stages = [[], [], [], []]

    hpf = state["hpf_freq"]
    lpf = state["lpf_freq"]
    s24 = state["slope"] >= 0.5
    if hpf > 20.5:
        if s24:
            global_stages.append(_mk_hpf(hpf, 0.54119610))
            global_stages.append(_mk_hpf(hpf, 1.30656296))
        else:
            global_stages.append(_mk_hpf(hpf, 0.70710678))
    if lpf < 19900.0:
        if s24:
            global_stages.append(_mk_lpf(lpf, 0.54119610))
            global_stages.append(_mk_lpf(lpf, 1.30656296))
        else:
            global_stages.append(_mk_lpf(lpf, 0.70710678))

    tilt = _clamp(state["tilt_db"], -6.0, 6.0) * scale
    if abs(tilt) > 1e-4:
        global_stages.append(_mk_low_shelf(1000.0, 0.5, -tilt))
        global_stages.append(_mk_high_shelf(1000.0, 0.5, tilt))

    # Band 1
    f1, g1, q1, t1 = state["b1_freq"], state["b1_gain"] * scale, state["b1_q"], int(round(state["b1_type"]))
    if t1 == 0:
        band_stages[0].append(_mk_low_shelf(f1, q1, g1))
    elif t1 == 1:
        band_stages[0].append(_mk_peak(f1, q1, g1))
    elif t1 == 2:
        band_stages[0].append(_mk_low_shelf(f1, q1, g1))
        if abs(g1) > 1e-4:
            band_stages[0].append(_mk_peak(f1 * 1.75, 1.2, -0.35 * g1))

    # Band 2 & 3
    for bi in (1, 2):
        pfx = f"b{bi + 1}"
        fb, gb, qb, tb = state[f"{pfx}_freq"], state[f"{pfx}_gain"] * scale, state[f"{pfx}_q"], int(round(state[f"{pfx}_type"]))
        if tb == 0:
            band_stages[bi].append(_mk_peak(fb, qb, gb))
        elif tb == 1 and scale > 0.01:
            band_stages[bi].append(_mk_notch(fb, qb))

    # Band 4
    f4, g4, q4, t4 = state["b4_freq"], state["b4_gain"] * scale, state["b4_q"], int(round(state["b4_type"]))
    if t4 == 0:
        band_stages[3].append(_mk_high_shelf(f4, q4, g4))
    elif t4 == 1:
        band_stages[3].append(_mk_peak(f4, q4, g4))
    elif t4 == 2:
        band_stages[3].append(_mk_high_shelf(min(19500.0, f4 * 1.15), 0.55, g4))

    return global_stages, band_stages


def eval_stages_db(stages, f_hz, sr=SAMPLE_RATE):
    w = 2.0 * math.pi * f_hz / sr
    m2 = 1.0
    for c in stages:
        m2 *= _biquad_mag_sq(c[0], c[1], c[2], c[3], c[4], w)
    return 10.0 * math.log10(max(m2, 1e-12))


COLORS = [spec[1] for spec in BAND_SPECS]


def fmt_freq(v, z=None):
    return f"{v / 1000.0:.2f}k" if v >= 1000.0 else f"{v:.0f}"


class EkaQ4(zw.Widget):
    title = "EKA Q-4"
    band = zw.state(0, count=4)
    nav = zw.Nav(updown="band", leftright="group")
    monitor_hz = 12
    left_out = ("solo_band",)       # (the original's SOLO button: a later version)

    def build(self):
        b = self.band + 1
        plot = zw.Plot(
            x=zw.LogAxis(20, 20000, grid=[50, 100, 200, 500, 1000, 2000, 5000, 10000]),
            y=zw.Axis(-18, 18, grid=[-12, -6, 0, 6, 12]), draw=self.curve, fps=15, weight=10,
            handles=[zw.Handle(x=f"b{i}_freq", y=f"b{i}_gain", color=COLORS[i - 1], label=str(i),
                               on_tap=zw.select(self, band=i - 1), on_double=zw.reset) for i in range(1, 5)]
            + [zw.Handle(x="hpf_freq", color="text_off", label="H", on_double=zw.reset),
               zw.Handle(x="lpf_freq", color="text_off", label="L", on_double=zw.reset)])
        return zw.Column(
            zw.Row(zw.Label(["EKA ", ("Q-4", "select")], weight=30), zw.NativeButton("Z", weight=7),
                   zw.TabBar(["B1", "B2", "B3", "B4"], bind="band", weight=50),
                   zw.Toggle("bypass", label="BYPASS", weight=13), weight=1),
            zw.Row(plot, zw.Meter("in_peak", lo=-60, hi=12, label="IN", weight=0.6),
                   zw.Meter("out_peak", lo=-60, hi=12, label="OUT", weight=0.6), weight=5.5),
            zw.Row(zw.Section(f"BAND {b}", zw.Knob(f"b{b}_freq", label="FREQ", fmt=fmt_freq),
                              zw.Knob(f"b{b}_gain", label="GAIN", fmt=zw.fixed(1, signed=True)),
                              zw.Knob(f"b{b}_q", label="Q", fmt=zw.fixed(2)), zw.auto(f"b{b}_type", label="TYPE"),
                              accent=COLORS[b - 1], split=0.55, weight=4),
                   zw.Section("CUTS", zw.Knob("hpf_freq", label="HPF", fmt=fmt_freq),
                              zw.Knob("lpf_freq", label="LPF", fmt=fmt_freq),
                              zw.Knob("tilt_db", label="TILT", fmt=zw.fixed(1, signed=True)),
                              zw.auto("slope", label="24 dB"), split=0.55, weight=4),
                   zw.Section("OUT", zw.Knob("output_db", label="LEVEL", fmt=zw.fixed(1, signed=True)),
                              zw.Knob("scale_pct", label="SCALE", fmt=lambda v, z: "%d%%" % v),
                              zw.auto("auto_gain", label="AUTO"), split=0.55, weight=3), weight=4))

    def curve(self, g, plot):
        st = {k: self.value(k, d) for k, d in DEFAULTS.items()}
        glob, bands = build_stage_coeffs(st)
        _, _, w, h = plot.rect
        # the live spectrum (monitors: redrawn at most fps times a second)
        ratio = (SPEC_F_MAX / SPEC_F_MIN) ** (1.0 / (SPEC_BINS - 1))
        line = []
        for i in range(SPEC_BINS):
            v = _clamp(self.monitor(f"spec_{i}", SPEC_FLOOR), SPEC_FLOOR, 0.0)
            line += [w * plot.x.norm(SPEC_F_MIN * ratio ** i), h - (v - SPEC_FLOOR) / -SPEC_FLOOR * h * 0.92]
        g.polygon([line[0], h] + line + [line[-2], h], role="bar")
        fs = plot.x.samples(84)
        sel = self.band
        if st[f"b{sel + 1}_type"] < len(BAND_SPECS[sel][6]) - 1:
            db = [eval_stages_db(bands[sel], f) for f in fs]
            g.polyline(plot.map(fs, db), color=COLORS[sel], width=1)
        allst = glob + [s for b in bands for s in b]
        total = [eval_stages_db(allst, f) for f in fs]
        g.polygon(plot.map_fill(fs, total, base=0), role="fill")
        g.polyline(plot.map(fs, total), role="line", width=2)


zynthian_widget_eka_q4 = zw.export(EkaQ4)
