# SPDX-License-Identifier: GPL-3.0-only
"""eDrumSynth (the LXR drum engine of MicroDexed-touch as an LV2, mdt-lv2, GPL-3.0-only): the
voice slots, pages, sections (= encoder groups) and audition notes of the QML port, from the
plugin's port map (tools/edrumsynth_ports.json, v0.2.0). No Qt here.

Each voice slot runs one of four engines; a section lists only the ports its engine uses (the
port map's "engines"), so the MOD page changes with the slot's engine."""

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
SELECT_MAX = 4          # enums with up to this many options: segment buttons; more: a stepped fader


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


def kind(z):
    """slider / toggle / select / step (an enum with too many options for buttons)"""
    labels = getattr(z, "labels", None)
    if getattr(z, "is_toggle", False):
        # zynthian makes every two-label enum a toggle: named options (FM mode) stay segments
        named = labels and len(labels) == 2 and [str(x).lower() for x in labels] not in (["off", "on"], ["0", "1"])
        return "select" if named else "toggle"
    if labels and len(labels) > 1:
        return "select" if len(labels) <= SELECT_MAX else "step"
    return "slider"


def limits(z):
    try:
        lo, hi = float(z.value_min), float(z.value_max)
        if hi > lo:
            return lo, hi
    except (AttributeError, TypeError, ValueError):
        pass
    return 0.0, 1.0


def choice_values(z):
    ticks = getattr(z, "ticks", None)
    labels = getattr(z, "labels", None) or []
    if ticks and len(ticks) == len(labels):
        return [float(t) for t in ticks]
    lo, hi = limits(z)
    return [float(v) for v in range(int(lo), int(hi) + 1)] or [0.0]


def nearest(values, v):
    return min(range(len(values)), key=lambda n: abs(values[n] - v)) if values else -1


def engine_of(value):
    try:
        return int(clamp(round(float(value)), 0, 3))
    except (TypeError, ValueError):
        return 0


def value_text(z, v, lo, hi):
    labels = getattr(z, "labels", None)
    if labels and len(labels) > 1:
        vals = choice_values(z)
        n = nearest(vals, v)
        return str(labels[n]) if 0 <= n < len(labels) else ""
    if lo < 0 < hi:
        return "%+d" % round(v)
    return "%d" % round(v)


def audition_chan(midi_mode, chain_chan):
    """The MIDI channel (0-based) of an audition note: Multi mode plays the drum map on
    channel 10; Kit mode takes any channel (the chain's, channel 10 for 'all channels')"""
    if midi_mode >= 0.5 or chain_chan is None or not 0 <= int(chain_chan) < 16:
        return 9
    return int(chain_chan)
