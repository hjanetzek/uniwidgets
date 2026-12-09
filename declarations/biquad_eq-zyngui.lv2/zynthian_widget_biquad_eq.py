# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYX Biquad EQ as a uniwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyx/dsp/biquad_eq, MIT) is a 4-band RBJ EQ: per
band a type (peak, low/high shelf, low/high pass), freq, gain and Q, then the output gain. The
widget draws its response (the sum, and each band faint in its group colour) on a log frequency
axis, a handle per band (drag: freq sideways, gain up/down; low/high pass: freq only; tap: the
band's encoder group, whose knobs also drive Q and the type; double tap: freq and gain back to
the defaults), the four band sections, the output gain and the in/out meters.

The response is computed here, in Python, from the formulas in the header of the plugin's
biquad_eq.c (RBJ cookbook, Q form for the shelves, f clamped to 0.45 x rate), so both UIs draw
the same curve. The plugin smooths its params over ~20 ms: the curve shows where it settles."""

import math

import uniwidgets as zw

API = (0, 4)   # 0.2: the semantic colour roles (group_1..4); 0.4: self.sample_rate()

PLUGIN_URI = "https://github.com/hjanetzek/amyx/dsp/biquad_eq"
RATE = 48000.0          # the default rate (tests); the widget uses self.sample_rate() (its instance's): only the top octave depends on it
PEAK, LOW_SHELF, HIGH_SHELF, LOW_PASS, HIGH_PASS = range(5)
TYPES = ["PEAK", "LO SHELF", "HI SHELF", "LOW PASS", "HI PASS"]
NO_GAIN = (LOW_PASS, HIGH_PASS)
BANDS = 4
DEFAULTS = {1: (LOW_SHELF, 100.0, 0.0, 0.7071), 2: (PEAK, 500.0, 0.0, 0.7),
            3: (PEAK, 3000.0, 0.0, 0.7), 4: (HIGH_SHELF, 8000.0, 0.0, 0.7071)}
COLORS = [f"group_{b}" for b in range(1, BANDS + 1)]
DB = 18.0


# The plugin's filters (biquad_eq.c header): coefficients normalized by a0, (b0, b1, b2, a1, a2)

def coeffs(kind, freq, gain, q, rate=RATE):
    f = min(max(float(freq), 1.0), 0.45 * rate)
    w0 = 2.0 * math.pi * f / rate
    cw, sw = math.cos(w0), math.sin(w0)
    A = 10.0 ** (float(gain) / 40.0)
    alpha = sw / (2.0 * max(float(q), 1e-6))
    if kind == PEAK:
        b = (1 + alpha * A, -2 * cw, 1 - alpha * A)
        a = (1 + alpha / A, -2 * cw, 1 - alpha / A)
    elif kind in (LOW_SHELF, HIGH_SHELF):
        s = 1 if kind == LOW_SHELF else -1          # the high shelf is the low shelf with cos w0 negated
        sq = 2 * math.sqrt(A) * alpha
        b = (A * ((A + 1) - s * (A - 1) * cw + sq), s * 2 * A * ((A - 1) - s * (A + 1) * cw),
             A * ((A + 1) - s * (A - 1) * cw - sq))
        a = ((A + 1) + s * (A - 1) * cw + sq, -s * 2 * ((A - 1) + s * (A + 1) * cw),
             (A + 1) + s * (A - 1) * cw - sq)
    elif kind == LOW_PASS:
        b = ((1 - cw) / 2, 1 - cw, (1 - cw) / 2)
        a = (1 + alpha, -2 * cw, 1 - alpha)
    else:
        b = ((1 + cw) / 2, -(1 + cw), (1 + cw) / 2)
        a = (1 + alpha, -2 * cw, 1 - alpha)
    return (b[0] / a[0], b[1] / a[0], b[2] / a[0], a[1] / a[0], a[2] / a[0])


def mag_db(c, freq, rate=RATE):
    """|H(e^jw)| of one biquad in dB"""
    b0, b1, b2, a1, a2 = c
    w = 2.0 * math.pi * freq / rate
    c1, c2, s1, s2 = math.cos(w), math.cos(2 * w), math.sin(w), math.sin(2 * w)
    nr, ni = b0 + b1 * c1 + b2 * c2, -(b1 * s1 + b2 * s2)
    dr, di = 1 + a1 * c1 + a2 * c2, -(a1 * s1 + a2 * s2)
    return 10.0 * math.log10(max(nr * nr + ni * ni, 1e-30) / max(dr * dr + di * di, 1e-30))


def response(bands, out_gain, freqs, rate=RATE):
    """(per-band dB lists, the total dB list) for bands [(type, freq, gain, q)] in series, then
    the output gain"""
    per = [[mag_db(coeffs(*b, rate=rate), f, rate) for f in freqs] for b in bands]
    total = [out_gain + sum(col) for col in zip(*per)] if per else [out_gain] * len(freqs)
    return per, total


def fmt_freq(v, z=None):
    return f"{v / 1000.0:.1f}k" if v >= 9950 else f"{v / 1000.0:.2f}k" if v >= 1000 else f"{v:.0f}"


def fmt_type(v, z=None):
    return TYPES[min(max(int(round(v)), 0), len(TYPES) - 1)]


class BiquadEQ(zw.Widget):
    title = "BIQUAD EQ"
    nav = zw.Nav(updown=None, leftright="group")
    monitor_hz = 15

    def _type(self, b):
        return int(round(self.value(f"band{b}_type", DEFAULTS[b][0])))

    def _pick(self, b):
        return lambda: self.select_group(b - 1)     # the band sections are groups 0..3

    def build(self):
        handles = []
        for b in range(1, BANDS + 1):
            flat = self._type(b) in NO_GAIN
            handles.append(zw.Handle(x=f"band{b}_freq", y=None if flat else f"band{b}_gain", color=COLORS[b - 1],
                                     label=str(b), on_tap=self._pick(b), on_double=zw.reset))
        plot = zw.Plot(x=zw.LogAxis(20, 20000, grid=[50, 100, 200, 500, 1000, 2000, 5000, 10000]),
                       y=zw.Axis(-DB, DB, grid=[-12, -6, 0, 6, 12]), draw=self.curve, handles=handles,
                       fps=20, weight=10)
        meters = [zw.Meter(f"mon_{s}", lo=-60, hi=6, label=lab, weight=0.38)
                  for s, lab in (("in_l", "IN"), ("in_r", " "), ("out_l", "OUT"), ("out_r", " "))]
        bands = []
        for b in range(1, BANDS + 1):
            ctl = [zw.Knob(f"band{b}_freq", label="FREQ", fmt=fmt_freq)]
            if self._type(b) not in NO_GAIN:
                ctl.append(zw.Knob(f"band{b}_gain", label="GAIN", fmt=zw.fixed(1, signed=True)))
            ctl.append(zw.Knob(f"band{b}_q", label="Q", fmt=zw.fixed(2)))
            ctl.append(zw.Stepper(f"band{b}_type", label="TYPE", fmt=fmt_type, wrap=True, orientation="vertical",
                                  weight=1.3))
            bands.append(zw.Section(f"BAND {b}", *ctl, accent=COLORS[b - 1], weight=4))
        return zw.Column(
            zw.Header(zw.Label(["AMY ", ("BIQUAD EQ", "select")], weight=20)),
            zw.Row(plot, *meters, weight=5.6),
            zw.Row(*bands, zw.Section("OUT", zw.Fader("out_gain", label="GAIN", fmt=zw.fixed(1, signed=True)),
                                      weight=1.3), weight=3.8))

    def curve(self, g, plot):
        bands = [(self._type(b), self.value(f"band{b}_freq", DEFAULTS[b][1]),
                  self.value(f"band{b}_gain", DEFAULTS[b][2]), self.value(f"band{b}_q", DEFAULTS[b][3]))
                 for b in range(1, BANDS + 1)]
        _, _, w, h = plot.rect
        for f, t in ((100, "100"), (1000, "1k"), (10000, "10k")):
            g.text(plot.px(f, 0)[0] + 3, h - 3, t, role="text_off", size=0.65, anchor="sw")
        for db in (-12, -6, 6, 12):
            g.text(3, plot.px(20, db)[1] - 1, "%+d" % db, role="text_off", size=0.65, anchor="sw")
        fs = plot.x.samples(96)
        per, total = response(bands, self.value("out_gain", 0.0), fs, self.sample_rate(RATE))
        g.polygon(plot.map_fill(fs, total, base=0), role="fill")
        for b, db in enumerate(per):        # over the fill: themes whose fill is opaque keep them visible
            g.polyline(plot.map(fs, db), role=COLORS[b], width=1)
        g.polyline(plot.map(fs, total), role="line", width=2)


zynthian_widget_biquad_eq = zw.export(BiquadEQ)
