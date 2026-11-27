# SPDX-License-Identifier: GPL-3.0-only
"""eDrumSynth as a zynwidgets declaration: a drum-machine view of mdt-lv2's eDrumSynth (the LXR
drum engine of Erica Synths' LXR firmware via OpenElixir-02 and MicroDexed-touch; GPL-3.0-only,
as the plugin), the same in zynthian's Tk and Qt UIs. The six voice slots (tap: select, the pad
below: audition its note), the selected voice's SOUND and MOD pages (the MOD sections follow the
slot's engine), FX / MASTER, the global MIDI mode (Kit / Multi) and LXR CC. A section is an
encoder group: a touched control selects it and the four knobs drive it; arrows: up/down the
voice, left/right the group; Z the native controller pages."""

import zynwidgets as zw

API = (0, 1)

PLUGIN_URI = "https://github.com/hjanetzek/mdt-lv2/edrumsynth"
ENGINES = ["drum", "snare", "cymbal", "hihat"]

# (prefix, tab label, stock engine, audition pads: (label, General MIDI note))
SLOTS = [
    ("bd", "BD", 0, (("BD", 36),)),
    ("t1", "TOM 1", 0, (("T1", 48),)),
    ("t2", "TOM 2", 0, (("T2", 43),)),
    ("sd", "SNARE", 1, (("SD", 38),)),
    ("cy", "CYMBAL", 2, (("CY", 49),)),
    ("hh", "HI-HAT", 3, (("CH", 42), ("OH", 46))),
]

ALL = set(range(4))
DRUM, SNARE, CYM, HAT = 0, 1, 2, 3

# Per-voice sections: (title, [(suffix, short label, engines)]); "*" stands for the slot prefix.
# One section = one encoder group (at most four controls).
SOUND = [
    ("MIX", [("mix_engine", "ENGINE", ALL), ("mix_volume", "LEVEL", ALL), ("mix_pan", "PAN", ALL),
             ("mix_drive", "DRIVE", ALL)]),
    ("OSC", [("osc_coarse", "COARSE", ALL), ("osc_fine", "FINE", ALL), ("osc_wave", "WAVE", ALL),
             ("osc_pwm", "PW", ALL)]),
    ("AMP EG", [("ampeg_attack", "ATTACK", ALL), ("ampeg_decay", "DECAY", ALL),
                ("ampeg_decay_closed", "DEC CL", ALL), ("ampeg_decay_open", "DEC OP", ALL),
                ("ampeg_slope", "SLOPE", ALL)]),
    ("FILTER", [("filter_cutoff", "CUTOFF", ALL), ("filter_resonance", "RESO", ALL),
                ("filter_type", "TYPE", ALL), ("filter_drive", "DRIVE", ALL)]),
]
MOD = [
    ("TRANSIENT", [("trans_wave", "WAVE", ALL), ("trans_volume", "LEVEL", ALL), ("trans_freq", "FREQ", ALL)]),
    ("MOD EG", [("modeg_decay", "DECAY", {DRUM, SNARE}), ("modeg_slope", "SLOPE", {DRUM, SNARE}),
                ("modeg_pitch", "PITCH", {DRUM, SNARE})]),
    ("FM", [("fm_amount", "AMOUNT", {DRUM}), ("fm_freq", "FREQ", {DRUM}), ("fm_wave", "WAVE", {DRUM}),
            ("fm_mode", "MODE", {DRUM})]),
    ("NOISE", [("noise_freq", "FREQ", {SNARE}), ("noise_mix", "MIX", {SNARE}), ("noise_repeat", "REPEAT", {SNARE})]),
    ("MOD OSC", [("modosc_freq1", "FREQ 1", {CYM, HAT}), ("modosc_gain1", "GAIN 1", {CYM, HAT}),
                 ("modosc_freq2", "FREQ 2", {CYM, HAT}), ("modosc_gain2", "GAIN 2", {CYM, HAT})]),
    ("MOD WAVE", [("modosc_wave1", "WAVE 1", {CYM, HAT}), ("modosc_wave2", "WAVE 2", {CYM, HAT}),
                  ("modosc_repeat", "REPEAT", {CYM})]),
    ("LFO", [("lfo_freq", "RATE", ALL), ("lfo_amount", "AMOUNT", ALL), ("lfo_wave", "WAVE", ALL),
             ("lfo_sync", "SYNC", ALL)]),
]
GLOBAL = [
    ("FX", [("fx_type", "TYPE"), ("fx_dry_wet", "DRY/WET"), ("fx_p1", "P1"), ("fx_p2", "P2")]),
    ("FX 2", [("fx_p3", "P3"), ("fx_p4", "P4"), ("fx_dist_type", "DIST"), ("fx_delay_type", "DELAY")]),
    ("MASTER", [("master_dj_filter", "DJ FILT"), ("master_dj_reso", "DJ RESO"),
                ("master_sample_rate", "RATE"), ("master_limiter", "LIMIT")]),
]
PAGES = ["SOUND", "MOD", "FX / MASTER"]
MIDI_MODE, LXR_CC = "master_midi_mode", "master_lxr_cc"


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def sections(page, slot, engine, present=None):
    """[(title, [(symbol, label)])] of a page for a voice slot running engine; sections left
    empty for this engine are dropped, at most four controls each (present: the symbols the
    plugin has, None: all)"""
    out = []
    if page == 2:
        src = [(t, [(s, lb) for s, lb in items]) for t, items in GLOBAL]
    else:
        prefix = SLOTS[slot][0]
        src = [(t, [(f"{prefix}_{suf}", lb) for suf, lb, engs in items if engine in engs])
               for t, items in (SOUND if page == 0 else MOD)]
    for title, items in src:
        items = [(s, lb) for s, lb in items if present is None or s in present][:4]
        if items:
            out.append((title, items))
    return out


def engine_of(value):
    try:
        return int(clamp(round(float(value)), 0, 3))
    except (TypeError, ValueError):
        return 0


def audition_chan(midi_mode, chain_chan):
    """The MIDI channel (0-based) of an audition note: Multi mode plays the drum map on
    channel 10; Kit mode takes any channel (the chain's, channel 10 for 'all channels')"""
    if midi_mode >= 0.5 or chain_chan is None or not 0 <= int(chain_chan) < 16:
        return 9
    return int(chain_chan)


class EDrumSynth(zw.Widget):
    title = "eDrumSynth"
    voice = zw.state(0, count=len(SLOTS))
    tab = zw.state(0)
    nav = zw.Nav(updown="voice", leftright="group", keep_group=("voice",))
    # not on the widget's pages (the native pages have them)
    left_out = ("*_lfo_dest_*", "*_lfo_offset", "*_lfo_retrigger", "*_mix_out", "*_mix_sample_rate", "*_mod_vel_*",
                "fx_comp_ratio", "fx_out", "fx_ring_wave")

    def note_chan(self):
        return audition_chan(self.value(MIDI_MODE), getattr(self.processor, "midi_chan", None))

    @zw.on_state("voice")
    def voice_picked(self, name, value):
        if self.tab == 2:
            self.tab = 0

    def voice_cell(self, i, engines):
        prefix, label, stock, pads = SLOTS[i]
        eng = engines[i]
        text = label + ("\n" + ENGINES[eng].upper() if eng != stock else "")
        return zw.Column(
            zw.Button(text, on=lambda i=i: self.voice == i and self.tab != 2, accent="select",
                      on_tap=zw.select(self, voice=i), weight=55),
            zw.Pads(*(zw.Pad(lb, note=n) for lb, n in pads), weight=45), gap=4)

    def build(self):
        engines = [engine_of(self.value(p + "_mix_engine", e)) for p, _, e, _ in SLOTS]
        present = {s for s in self.processor.controllers_dict} if self.processor is not None else None
        page = [zw.Section(title, *(zw.auto(sym, label=lb, cols=2) for sym, lb in items), split=0.66, cols="row")
                for title, items in sections(self.tab, self.voice, engines[self.voice], present)]
        return zw.Column(
            zw.Row(zw.Label(["e", ("DRUM", "select"), "SYNTH"], weight=17), zw.NativeButton("Z", weight=5),
                   zw.LearnButton(weight=9), zw.OptionsButton(weight=7),
                   zw.TabBar(PAGES, bind="tab", weight=34),
                   zw.Selector(MIDI_MODE, options=["KIT", "MULTI"], label="", cols=2, accent="bar", weight=16),
                   zw.Toggle(LXR_CC, label="LXR CC", accent="bar", weight=12), weight=1),
            zw.Row(*(self.voice_cell(i, engines) for i in range(len(SLOTS))), weight=2.4),
            zw.Row(*page, gap=2, weight=8.3))


zynthian_widget_edrumsynth = zw.export(EDrumSynth)
