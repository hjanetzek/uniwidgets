# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYX bazz_voice as a zynwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyx-bazzline/dsp/bazz_voice) is one bass voice of
LXRXXL BAZZLINE (DB-01 style): VCO/FM/wave oscillator with sub and noise, BBD/unison swarm,
drive, a Polivoks or diode filter, accent sweep and slide, a modulator; mono, legato slides with
held keys, velocity > 100 is an accent. This declaration is our own code (GPL-3.0-or-later); the
plugin is under its own (LXR02 Open, non-commercial) licence.

Pages: 1 FILTER (the cutoff's envelope over time, for a plain and an accented note, with the
filter, its envelope and the accent), 2 OSC (oscillator: the mode's own control, FM, mix, swarm,
drive), 3 AMP/MOD (amp, pitch envelope, modulator; its rate follows Free / Tempo).

The envelope view follows the plugin's control-rate maths (bazz_dsp.c: the filter envelope rises
towards 1.25 and stops at 1, then decays exponentially, 0.2 s at most when accented; the accent
adds acc_amt x (0.8 + 1.2 x sweep) octaves, the sweep falling with 0.6 s): it is drawn for
note C3, where key tracking adds nothing, without the modulator."""

import math

import zynwidgets as zw

API = (0, 4)   # 0.2: semantic roles (group_*); 0.4: self.sample_rate()

PLUGIN_URI = "https://github.com/hjanetzek/amyx-bazzline/dsp/bazz_voice"
VCO, FM, WAVE = range(3)
FREE, TEMPO = range(2)
FC_MIN, FC_MAX = 2.0 ** 4.3, 16000.0     # the plugin clamps the filter's cutoff here
SWEEP_TAU = 0.6                           # s: the accent sweep's decay
ACC_DEC_MAX = 0.2                         # s: the accented filter decay ("the 303's short decay")
SPANS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0)
GATE_MAX = 0.015 * 330.0 ** 0.02          # vca_env up to here (the knob's bottom 2 %): the VCA follows the gate
PAGES = ["1 FILTER", "2 OSC", "3 AMP/MOD"]


# formatting (the plugin's units)

def fmt_hz(v, z=None):
    return f"{v / 1000:.2f}k" if v >= 1000 else f"{v:.0f}" if v >= 10 else f"{v:.2f}"


def fmt_s(v, z=None):
    return f"{v:.2f} s" if v >= 1 else f"{v * 1000:.0f} ms" if v >= 0.01 else f"{v * 1000:.1f} ms"


def fmt_pc(v, z=None):
    return f"{v:.0f}%"


def fmt_oct(v, z=None):
    return f"{v:.2f} oct"


def fmt_pan(v, z=None):
    return "C" if abs(v) < 0.5 else f"{'L' if v < 0 else 'R'}{abs(v):.0f}"


def fmt_level(v, z=None):
    """level % -> dB (the plugin's gain: 1.25 x (v/100)^2)"""
    return "-inf" if v <= 0 else f"{20 * math.log10(1.25 * v * v * 1e-4):+.1f} dB"


def fmt_vca_env(v, z=None):
    return "GATE" if v <= GATE_MAX else fmt_s(v)


def fmt_env_cv(v, z=None):
    """pitch env depth % -> semitones (square taper, 0..48 st)"""
    return f"{48 * v * v * 1e-4:.1f} st"


def fmt_bend(v, z=None):
    return f"{v:.0f} st"


# the filter envelope (control-rate maths of bazz_dsp.c, continuous time)

def fenv(t, atk, dec):
    """The filter envelope at t s after a note: 1.25 (1 - e^(-t/atk)) up to 1, then e^(-(t - t1)/dec)"""
    atk, dec = max(atk, 1e-5), max(dec, 1e-5)
    t1 = atk * math.log(5.0)
    if t < t1:
        return 1.25 * (1.0 - math.exp(-t / atk))
    return math.exp(-(t - t1) / dec)


def cutoff_at(t, cutoff, env_oct, atk, dec, acc_amt=0.0, acc_sweep=0.0, accent=False):
    """The filter's cutoff in Hz at t s after a note at C3 from rest (no modulator); accent: a
    single accented note (the sweep starts from 0)"""
    oct_ = math.log2(max(cutoff, 1.0))
    a = acc_amt * 0.01
    if accent:
        sweep = (0.25 + 0.5 * acc_sweep * 0.01) * math.exp(-t / SWEEP_TAU)
        oct_ += env_oct * fenv(t, atk, min(dec, ACC_DEC_MAX)) * (1.0 + a) + a * (0.8 + 1.2 * sweep)
    else:
        oct_ += env_oct * fenv(t, atk, dec)
    return min(max(2.0 ** oct_, FC_MIN), FC_MAX)


def peak(cutoff, env_oct):
    """The plain note's highest cutoff: the envelope at 1"""
    return min(max(cutoff * 2.0 ** env_oct, FC_MIN), FC_MAX)


def span(atk, dec):
    """The time axis' length: the plain envelope's attack and 4 decay constants, rounded up"""
    need = max(atk, 0.0) * math.log(5.0) + 4.0 * max(dec, 0.0)
    return next((s for s in SPANS if s >= need), SPANS[-1])


class BazzVoice(zw.Widget):
    title = "BAZZ VOICE"
    page = zw.state(0)
    nav = zw.Nav(updown="page", leftright="group")
    monitor_hz = 15

    def build(self):
        head = zw.Header(zw.Label(["BAZZ ", ("VOICE", "select")], weight=12),
                         zw.TabBar(PAGES, bind="page", weight=30))
        meters = [zw.Meter("mon_out_l", lo=-60, hi=6, label="OUT", weight=0.45),
                  zw.Meter("mon_out_r", lo=-60, hi=6, label=" ", weight=0.45)]
        if self.page == 1:
            body = self.osc_page()
        elif self.page == 2:
            body = self.amp_mod_page()
        else:
            body = self.filter_page()
        return zw.Column(head, zw.Row(body, *meters, weight=10))

    # 1 FILTER

    def filter_page(self):
        plot = zw.Plot(x=zw.Axis(0, 1), y=zw.LogAxis(20, 20000, grid=[]), draw=self.env_view,
                       handles=[zw.Handle(y="cutoff", label="CUT", on_tap=lambda: self.select_group(0),
                                          on_double=zw.reset)], fps=20, weight=4.4)
        return zw.Column(
            plot,
            zw.Row(zw.Section("FILTER", zw.Fader("cutoff", label="CUTOFF", fmt=fmt_hz),
                              zw.Fader("resonance", label="RESO", fmt=fmt_pc),
                              zw.Selector("fmodel", options=["POLIVOKS", "DIODE"], label="", cols=1),
                              zw.Selector("fmode", options=["BP", "LP"], label="", cols=2),
                              accent="group_1", split=0.62, weight=3.2),
                   zw.Section("FILTER ENV", zw.Fader("vcf_env", label="ENV", fmt=fmt_oct),
                              zw.Fader("vcf_atk", label="ATTACK", fmt=fmt_s),
                              zw.Fader("vcf_dec", label="DECAY", fmt=fmt_s),
                              zw.Fader("keytrack", label="KEYTRK", fmt=fmt_pc), accent="group_2", weight=4),
                   zw.Section("ACCENT", zw.Fader("acc_amt", label="AMOUNT", fmt=fmt_pc),
                              zw.Fader("acc_sweep", label="SWEEP", fmt=fmt_pc),
                              zw.Fader("slide_time", label="SLIDE", fmt=fmt_s), accent="group_4", weight=3),
                   weight=5.6),
            weight=10)

    def env_view(self, g, plot):
        cutoff, env = self.value("cutoff", 279.5), self.value("vcf_env", 3.0)
        atk, dec = self.value("vcf_atk", 0.0005), self.value("vcf_dec", 0.098)
        acc, sweep = self.value("acc_amt", 50.0), self.value("acc_sweep", 35.0)
        _, _, w, h = plot.rect
        T = span(atk, dec)
        xs = plot.x.samples(120)
        ys = [cutoff_at(x * T, cutoff, env, atk, dec) for x in xs]
        # no fill under the curve: opaque in some themes (enterprise), where it hides the curve
        for i in range(1, 4):
            x = w * i / 4
            g.line(x, 0, x, h, role="grid")
            g.text(x + 3, h - 3, fmt_s(i * T / 4), role="text_off", size=0.65, anchor="sw")
        for f, t in ((100, "100"), (1000, "1k"), (10000, "10k")):
            y = plot.px(0, f)[1]
            g.line(0, y, w, y, role="grid")
            g.text(3, y - 1, t, role="text_off", size=0.65, anchor="sw")
        y0 = plot.px(0, cutoff)[1]
        g.line(0, y0, w, y0, role="group_1", width=1, dash=(4, 4))
        if acc > 0:
            ya = [cutoff_at(x * T, cutoff, env, atk, dec, acc, sweep, accent=True) for x in xs]
            g.polyline(plot.map(xs, ya), role="group_4", width=1)
        g.polyline(plot.map(xs, ys), role="line", width=2)
        line = 14 * g.scale
        g.text(w - 6, 4, f"PEAK {fmt_hz(peak(cutoff, env))}", role="line", size=0.8, anchor="ne", bold=True)
        if acc > 0:
            g.text(w - 6, 4 + line, "ACCENT", role="group_4", size=0.75, anchor="ne", bold=True)
        g.text(w - 6, 4 + (2 if acc > 0 else 1) * line, "CUTOFF ENV, C3", role="text_off", size=0.65, anchor="ne")

    # 2 OSC

    def osc_page(self):
        mode = int(round(self.value("osc_mode", VCO)))
        osc = [zw.Selector("osc_mode", options=["VCO", "FM", "WAVE"], label="MODE", cols=3)]
        if mode == VCO:
            osc.append(zw.Selector("wave", options=["SQR", "SAW", "TRI"], label="WAVE", cols=3))
        elif mode == WAVE:
            osc.append(zw.Fader("wave_pos", label="WAVE POS", fmt=fmt_pc))
        osc += [zw.Fader("fm_lvl", label="FM LEVEL", fmt=fmt_pc), zw.Stepper("fm_ratio", label="FM RATIO")]
        return zw.Column(
            zw.Row(zw.Section("OSC", *osc, accent="group_1", cols="row", split=0.55, weight=5),
                   zw.Section("MIX", zw.Fader("sub_lvl", label="SUB", fmt=fmt_pc),
                              zw.Fader("noise_lvl", label="NOISE", fmt=fmt_pc), accent="group_1", weight=2.6),
                   weight=1),
            zw.Row(zw.Section("SWARM", zw.Fader("detune", label="DETUNE", fmt=fmt_pc),
                              zw.Fader("sw_rate", label="RATE", fmt=fmt_hz),
                              zw.Fader("sw_mix", label="MIX", fmt=fmt_pc),
                              zw.Selector("sw_mode", options=["BBD", "UNISON"], label="", cols=1),
                              accent="group_3", split=0.72, weight=4),
                   zw.Section("DRIVE", zw.Fader("drive", label="DRIVE", fmt=fmt_pc),
                              zw.Fader("tone", label="TONE", fmt=fmt_hz),
                              zw.Selector("drive_pos", options=["PRE", "POST"], label="", cols=2),
                              zw.Selector("curve", options=["SOFT", "HARD", "FOLD"], label="", cols=3),
                              accent="group_5", split=0.5, weight=3.6),
                   weight=1),
            weight=10)

    # 3 AMP/MOD

    def amp_mod_page(self):
        sync = int(round(self.value("mod_sync", FREE)))
        wave_dest = "WAVE" if int(round(self.value("osc_mode", VCO))) == WAVE else "FM"
        rate = zw.Stepper("lfo_div", label="DIV", orientation="vertical") if sync == TEMPO \
            else zw.Fader("lfo_rate", label="RATE", fmt=fmt_hz)
        pitch = [zw.Fader("env_cv", label="ENV", fmt=fmt_env_cv), zw.Fader("pitch_dec", label="DECAY", fmt=fmt_s)]
        if self.zctrl("bend_range") is not None:
            pitch.append(zw.Stepper("bend_range", label="BEND", fmt=fmt_bend, orientation="vertical"))
        return zw.Column(
            zw.Row(zw.Section("AMP", zw.Fader("vca_atk", label="ATTACK", fmt=fmt_s),
                              zw.Fader("vca_env", label="DECAY", fmt=fmt_vca_env),
                              zw.Fader("level", label="LEVEL", fmt=fmt_level),
                              zw.Fader("pan", label="PAN", fmt=fmt_pan), accent="group_2", weight=4),
                   zw.Section("PITCH ENV", *pitch, accent="group_6", weight=3), weight=1),
            zw.Row(zw.Section("MOD", zw.Fader("lfo_lvl", label="DEPTH", fmt=fmt_pc),
                              zw.Stepper("mod_wave", label="WAVE", wrap=True, orientation="vertical"),
                              zw.Selector("mod_dest", options=["PITCH", "CUTOFF", "DRIVE", wave_dest], label="TO",
                                          cols=4),
                              zw.Selector("mod_sync", options=["FREE", "TEMPO"], label="SYNC", cols=2),
                              accent="group_3", split=0.45, cols=1, weight=5.4),
                   zw.Section("MOD RATE", rate, accent="group_3", weight=1.6), weight=1),
            weight=10)


zynthian_widget_bazz_voice = zw.export(BazzVoice)
