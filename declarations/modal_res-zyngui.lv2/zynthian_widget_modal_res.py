# SPDX-License-Identifier: GPL-3.0-or-later
"""AMYX Modal Res as a uniwidgets declaration (zynthian's Tk and Qt UIs).

The plugin (https://github.com/hjanetzek/amyx/dsp/modal_res, MIT, on Emilie Gillet's Rings
code) is a modal / string resonator with six models whose four macros (structure, brightness,
damping, position) mean something else per model. It is an audio effect: it rings from the chain's
audio, struck by notes (strum: Notes) or by the input's onsets (strum: Onsets, at the coarse pitch
from C4), and outputs the resonator only. Page 1: the models (both banks), the info panel
(name, ACTIVE / SWITCHING... from mon_model_active, the macros' meanings, the strum hint:
notes reach an audio effect only from the chain's MIDI tools or in a MIDI+Audio chain), the
macros relabelled per model, the model stepper, in/out meters. Page 2: polyphony, stereo,
chord, pitch, the input.

The models come from models.json in the plugin's bundle (zw.ModelWidget); without it the scale
point labels and generic macro names."""

import re

import uniwidgets as zw

API = (0, 3)   # 0.3: zw.ModelWidget

PLUGIN_URI = "https://github.com/hjanetzek/amyx/dsp/modal_res"
# With 4 voices Rings' chord entries are two-note intervals (the TTL's labels name the chords)
INTERVALS = ["-Oct", "M2", "m3", "M3", "4th", "5th", "M6", "m7", "M7", "Oct", "+-Oct"]
POLY_4 = 2
SYMP_Q = 4
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(n):
    n = int(round(n))
    return f"{NOTES[n % 12]}{n // 12 - 1}"


def caseless(labels):
    """Labels that stay apart in themes that upper-case them: "m7" / "M7" -> "min7" / "maj7" (only
    when two labels differ just by case)"""
    if len({s.upper() for s in labels}) == len(labels):
        return labels
    return [re.sub(r"^M(?=\d|$)", "maj", re.sub(r"^m(?=\d|$)", "min", s)) for s in labels]


class ModalRes(zw.ModelWidget):
    optional = ("note_mode",)               # (plugin builds since 2026-12)
    title = "MODAL RES"
    plugin_uri = PLUGIN_URI
    bundle = "modal_res.lv2"
    macros = ("structure", "brightness", "damping", "position")
    generic = {"structure": "Structure", "brightness": "Brightness", "damping": "Damping", "position": "Position"}
    fallback_banks = [("BASIC", range(0, 3)), ("EXTENDED", range(3, 6))]
    info_inline = True
    page = zw.state(0)
    nav = zw.Nav(updown="page", leftright="group", keep_group=("bank",))
    monitor_hz = 20

    def chords(self):
        """The chord names: the TTL's, the intervals while polyphony is 4"""
        if int(round(self.value("polyphony", 0))) == POLY_4:
            return INTERVALS
        return list(getattr(self.zctrl("chord"), "labels", None) or [])

    def info_lines(self, m):
        out = []
        if m.get("value") == SYMP_Q:
            c = int(round(self.value("chord", 0)))
            names = self.chords()
            out.append(("%s %s" % ("INTERVAL" if names is INTERVALS else "CHORD",
                                   names[c] if 0 <= c < len(names) else c), "select"))
        if int(round(self.value("strum", 0))) == 0:
            fed = self.midi_fed()
            if fed:
                out.append(("STRUM NOTES: played by the chain's notes", "text_off"))
            elif fed is False:
                out.append(("STRUM NOTES: no MIDI reaches this effect; add a MIDI tool to the chain "
                            "(or use a MIDI+Audio chain), else use ONSETS (page 2)", "warning"))
            else:
                out.append(("STRUM NOTES: notes need MIDI routed to this effect; else use ONSETS (page 2)",
                            "warning"))
        else:
            out.append(("ONSETS strike at %s" % note_name(60 + self.value("coarse", 0)), "text_off"))
        return out

    def build(self):
        tabs = zw.TabBar(["1 MODEL", "2 INPUT"], bind="page", weight=14)
        head = zw.Row(zw.Label(["AMY ", ("MODAL RES", "select")], weight=14), zw.NativeButton("Z", weight=4),
                      zw.LearnButton(weight=7), zw.OptionsButton(weight=5), zw.Spacer(weight=3), tabs, weight=1)
        meters = [zw.Meter("mon_in_l", lo=-60, hi=6, label="IN", weight=0.45),
                  zw.Meter("mon_in_r", lo=-60, hi=6, label=" ", weight=0.45),
                  zw.Meter("mon_out_l", lo=-60, hi=6, label="OUT", weight=0.45),
                  zw.Meter("mon_out_r", lo=-60, hi=6, label=" ", weight=0.45)]
        if self.page == 1:
            return zw.Column(head, zw.Row(
                zw.Column(zw.Section("VOICES", zw.Selector("polyphony", label="POLYPHONY", cols=3),
                                     *([zw.Selector("note_mode", label="NOTES", cols=2)]
                                       if self.zctrl("note_mode") is not None else []),
                                     zw.Selector("stereo", label="STEREO", cols=3), cols=1, weight=2),
                          zw.Section("CHORD", zw.Selector("chord", options=caseless(self.chords()), values=list(range(11)),
                                                          label="SYMP. Q ONLY", cols=4),
                                     cols=1, weight=2.2), weight=5),
                zw.Section("PITCH", zw.Fader("coarse", label="COARSE", fmt=lambda v, z: "%+.1f st" % v),
                           zw.Stepper("bend_range", label="BEND RANGE", fmt=lambda v, z: "%d st" % v),
                           cols=1, weight=3),
                zw.Section("INPUT", zw.Fader("input_gain", label="IN GAIN", fmt=lambda v, z: "x%.2f" % v),
                           zw.Fader("level", label="LEVEL", fmt=zw.percent),
                           zw.Selector("exciter", label="EXCITER", cols=3),
                           zw.Selector("strum", label="STRUM", cols=2), cols=1, split=0.5, weight=4),
                *meters, weight=9))
        return zw.Column(
            head,
            zw.Row(self.model_browser(cols=3, tabs=False, weight=9), zw.Canvas(self.draw_info, fps=15, weight=10),
                   *meters, weight=5),
            zw.Row(zw.Section("MODEL", *self.macro_faders(), self.model_stepper(), weight=1), weight=5))


zynthian_widget_modal_res = zw.export(ModalRes)
