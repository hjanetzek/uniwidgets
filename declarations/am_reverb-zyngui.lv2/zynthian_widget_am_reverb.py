# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYboard Reverb as a zynwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyboard/dsp/am_reverb, MIT) is the Clouds/Rings plate
reverb (Griesinger/Dattorro, after Emilie Gillet's eurorack code): mix, time (the loop gain),
diffusion, lowpass (the damping in the loop), and the input gain into the tank. The widget shows
them with the in/out meters and a decay preview: the tail's level over time at low frequencies
and at 2 and 8 kHz, from the loop's gain and damping (the loop is ~0.48 s long at any rate and
applies time and the one-pole lowpass once per half), with the RT60 and the damping cutoff."""

import math

import zynwidgets as zw

API = (0, 2)

PLUGIN_URI = "https://github.com/hjanetzek/amyboard/dsp/am_reverb"
RATE = 48000.0
CLOUDS_SR = 32000.0
LOOP_S = (1653 + 2038 + 3411 + 1913 + 1663 + 4782) / CLOUDS_SR    # the loop's delays (2 x (2 AP + delay))
T_MAX = 10.0
TONES = ((0.0, "line", "LOW"), (2000.0, "group_2", "2k"), (8000.0, "group_4", "8k"))


def lp_coeff(lowpass, rate=RATE):
    """The loop's one-pole coefficient at rate (Clouds' 32 kHz value converted to keep the cutoff)"""
    return 1.0 - (1.0 - min(max(lowpass, 0.0), 1.0)) ** (CLOUDS_SR / rate)


def lp_cutoff(lowpass):
    """The damping's -3 dB-ish cutoff in Hz (as the plugin states it; None: open)"""
    if lowpass >= 0.9999:
        return None
    return -CLOUDS_SR / (2.0 * math.pi) * math.log(1.0 - lowpass)


def loop_db(time, lowpass, freq, rate=RATE):
    """The tail's level change per loop at freq in dB: time and the lowpass twice (both halves)"""
    c = lp_coeff(lowpass, rate)
    w = 2.0 * math.pi * freq / rate
    h2 = c * c / max(1.0 - 2.0 * (1.0 - c) * math.cos(w) + (1.0 - c) ** 2, 1e-30)
    return 2.0 * (20.0 * math.log10(max(time, 1e-6)) + 10.0 * math.log10(max(h2, 1e-30)))


def rt60(time, lowpass=1.0, freq=0.0, rate=RATE):
    """Seconds to fall by 60 dB (math.inf: no decay)"""
    d = loop_db(time, lowpass, freq, rate)
    return 60.0 * LOOP_S / -d if d < 0 else math.inf


def fmt_rt(t):
    return "inf" if t == math.inf else f"{t:.0f} s" if t >= 10 else f"{t:.1f} s"


class AmReverb(zw.Widget):
    title = "AMY REVERB"
    nav = zw.Nav(updown=None, leftright="group")
    monitor_hz = 15

    def build(self):
        meters = [zw.Meter(f"mon_{s}", lo=-60, hi=6, label=lab, weight=0.5)
                  for s, lab in (("in_l", "IN"), ("in_r", " "), ("out_l", "OUT"), ("out_r", " "))]
        plot = zw.Plot(x=zw.Axis(0, T_MAX, grid=[1, 2, 3, 4, 5, 6, 7, 8, 9]), y=zw.Axis(-60, 0, grid=[-48, -36, -24, -12]),
                       draw=self.decay, fps=15, weight=10)
        return zw.Column(
            zw.Header(zw.Label(["AMY ", ("REVERB", "select")], weight=20)),
            zw.Row(plot, *meters, weight=4),
            zw.Row(zw.Section("REVERB", zw.Fader("mix", label="MIX", fmt=zw.percent),
                              zw.Fader("time", label="TIME", fmt=zw.fixed(2)),
                              zw.Fader("diffusion", label="DIFFUSION", fmt=zw.percent),
                              zw.Fader("lowpass", label="LOWPASS", fmt=self.fmt_lp), weight=8),
                   zw.Section("INPUT", zw.Fader("input", label="GAIN", fmt=zw.percent), weight=2.2), weight=5.2))

    @staticmethod
    def fmt_lp(v, z=None):
        fc = lp_cutoff(v)
        return "OPEN" if fc is None or fc >= 20000 else f"{fc / 1000:.1f}k" if fc >= 1000 else f"{fc:.0f}"

    def decay(self, g, plot):
        """The tail's level over time per tone; top right (above the lines, which fall from the top
        left): each tone's RT60 in its colour, and the lowpass cutoff"""
        t, lp = self.value("time", 0.7), self.value("lowpass", 0.7)
        _, _, w, h = plot.rect
        line = 15 * g.scale
        for i, (f, role, lab) in enumerate(TONES):
            d = loop_db(t, lp, f) / LOOP_S            # dB per second
            ts = [0.0, T_MAX] if d >= 0 else [0.0, min(T_MAX, -60.0 / d)]
            g.polyline(plot.map(ts, [x * d for x in ts]), role=role, width=2 if i == 0 else 1)
            g.text(w - 6, 4 + i * line, f"{lab}  {fmt_rt(rt60(t, lp, f))}", role=role, size=0.9, anchor="ne",
                   bold=True)
        g.text(w - 6, 4 + 3 * line, f"RT60   LP {self.fmt_lp(lp)}", role="text_off", size=0.75, anchor="ne")
        for s in (2, 4, 6, 8):
            g.text(plot.px(s, -60)[0] + 3, h - 3, f"{s} s", role="text_off", size=0.65, anchor="sw")


zynthian_widget_am_reverb = zw.export(AmReverb)
