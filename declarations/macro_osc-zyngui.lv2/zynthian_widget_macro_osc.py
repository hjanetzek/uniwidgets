# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYX Macro Osc as a zynwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyx/dsp/macro_osc, MIT, on Emilie Gillet's Plaits
code) has 24 synthesis models whose three macros (harmonics, timbre, morph) mean something else
per model. The widget is a model browser: the banks of models.json as tabs, the models as
buttons, the selected model's name, description and macro meanings, and whether the plugin has
switched to it yet (mon_model_active follows a model change ~21 ms later). The macro faders are
relabelled per model. Page 2: the modulation amounts, the envelope mode and the bend range.

The models come from models.json in the plugin's bundle (zw.ModelWidget); without it the scale
point labels, generic macro names and Plaits' three banks of eight."""

import zynwidgets as zw

API = (0, 3)   # 0.3: zw.ModelWidget

PLUGIN_URI = "https://github.com/hjanetzek/amyx/dsp/macro_osc"
# The fallback for models.json without "banks" (or none): Plaits' banks of eight
BANKS = [("EXTENDED", range(0, 8)), ("CLASSIC", range(8, 16)), ("NOISE & DRUMS", range(16, 24))]


class MacroOsc(zw.ModelWidget):
    title = "MACRO OSC"
    plugin_uri = PLUGIN_URI
    bundle = "macro_osc.lv2"
    macros = ("harmonics", "timbre", "morph")
    generic = {"harmonics": "Harmonics", "timbre": "Timbre", "morph": "Morph"}
    fallback_banks = BANKS
    default_model = 8
    page = zw.state(0)
    bank = zw.state(1)
    nav = zw.Nav(updown="page", leftright="group", keep_group=("bank",))
    monitor_hz = 20
    optional = ("cv1_dest", "cv2_dest")     # only in builds with CV params (AMYX_LV2_CV_PARAMS=ON)

    def build(self):
        tabs = zw.TabBar(["1 MODEL", "2 MOD"], bind="page", weight=14)
        head = zw.Row(zw.Label(["AMY ", ("MACRO OSC", "select")], weight=14), zw.NativeButton("Z", weight=4),
                      zw.LearnButton(weight=7), zw.OptionsButton(weight=5), zw.Spacer(weight=3), tabs, weight=1)
        meters = [zw.Meter("mon_out_l", lo=-60, hi=6, label="OUT", weight=0.45),
                  zw.Meter("mon_out_r", lo=-60, hi=6, label=" ", weight=0.45)]
        if self.page == 1:
            return zw.Column(head, zw.Row(
                zw.Section("MODULATION", zw.Fader("fm_amount", label="FM", fmt=zw.fixed(2, signed=True)),
                           zw.Fader("timbre_mod", label="TIMBRE MOD", fmt=zw.fixed(2, signed=True)),
                           zw.Fader("morph_mod", label="MORPH MOD", fmt=zw.fixed(2, signed=True)), weight=6),
                zw.Section("SETUP", zw.Selector("env_mode", label="ENVELOPE", cols=3),
                           zw.Stepper("bend_range", label="BEND RANGE", fmt=lambda v, z: "%d st" % v),
                           *(zw.Selector(s, label=f"CV {i} TO", cols=3)
                             for i, s in ((1, "cv1_dest"), (2, "cv2_dest")) if self.zctrl(s) is not None),
                           cols=1, weight=4),
                *meters, weight=9))
        return zw.Column(
            head,
            zw.Row(self.model_browser(cols=4, weight=11), zw.Canvas(self.draw_info, fps=15, weight=8), *meters,
                   weight=5),
            zw.Row(zw.Section("MODEL", *self.macro_faders(), self.model_stepper(), weight=6),
                   zw.Section("VOICE", zw.Fader("coarse", label="COARSE", fmt=lambda v, z: "%+.1f st" % v),
                              zw.Fader("decay", label="DECAY", fmt=zw.percent),
                              zw.Fader("lpg_color", label="LPG COLOR", fmt=zw.percent),
                              zw.Fader("level", label="LEVEL", fmt=zw.percent), weight=5), weight=5))


zynthian_widget_macro_osc = zw.export(MacroOsc)
