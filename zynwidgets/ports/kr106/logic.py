# SPDX-License-Identifier: GPL-3.0-or-later
"""Ultramaster KR-106 UI (Nicola Sulas / Nicolaz71, zynthian-widgets, GPL-3.0-or-later): the
parameter tables, pages, encoder groups and control resolution of the original widget
(zynthian_widget_kr106_gui.py v0.5.2), copied unchanged except the Tk palette, plus the value
helpers the QML port needs. No Qt here."""
import logging
import re

PLUGIN_URI = "https://kayrock.org/kr106"
WIDGET_VERSION = "0.5.2-tomita-original-r1"

# JUCE ParameterID p0..p55; indices from the original Source/PluginProcessor.h.
# Resolve by URI/symbol first, then by unique displayed name (no DSP changes).
PARAMS = [
    "Bender DCO", "Bender VCF", "Arp Rate", "LFO Rate", "LFO Delay",
    "DCO LFO", "DCO PWM", "DCO Sub", "DCO Noise", "HPF",
    "VCF Freq", "VCF Res", "VCF Env", "VCF LFO", "VCF Kbd",
    "Volume", "Attack", "Decay", "Sustain", "Release",
    "Transpose", "Hold", "Arpeggio", "Pulse", "Saw", "Sub Sw",
    "Chorus Off", "Chorus I", "Chorus II", "Octave", "Arp Mode",
    "Arp Range", "LFO Mode", "PWM Mode", "VCF Env Inv", "VCA Mode",
    "Bender", "Tuning", "Power", "Porta Mode", "Porta Rate",
    "Transpose Offset", "Bender LFO", "ADSR Mode", "Master Volume",
    "Voices", "VCF Oversample", "Ignore Velocity", "Arp Limit Kbd",
    "Arp Sync Host", "LFO Sync Host", "Mono Retrigger", "Send MIDI SysEx",
    "Arp Quantize", "LFO Quantize", "Oscillator Mode"
]
assert len(PARAMS) == 56

# Four pages, all 56 host parameters covered.
# Section entries are (section title, control indices); section widths weighted
# by number of controls so touch targets remain useful on a 5-inch display.
PAGES = [
    ("SYNTH", [
        ("LFO", [3, 4, 32]),
        ("DCO", [5, 6, 7, 8, 23, 24, 25, 29, 33]),
        ("HPF", [9]),
        ("VCF", [10, 11, 12, 13, 14, 34]),
    ]),
    ("ENVELOPE / CHORUS", [
        ("VCA", [15, 35]),
        ("ENVELOPE", [16, 17, 18, 19, 43]),
        ("CHORUS", [26, 27, 28]),
        ("MASTER", [44, 37]),
    ]),
    ("PERFORMANCE", [
        ("ARPEGGIATOR", [22, 21, 49, 30, 31, 53, 2]),
        ("PORTAMENTO", [39, 40, 41]),
        ("BENDER", [0, 1, 36, 42, 51]),
    ]),
    ("SETTINGS", [
        ("VOICE ENGINE", [45, 46, 55, 47]),
        ("HOST / MIDI", [48, 50, 52, 54]),
        ("PLAY", [20, 38]),
    ]),
]
ALL_PAGE_PARAMS = [idx for _, sections in PAGES for _, indices in sections for idx in indices]
assert len(ALL_PAGE_PARAMS) == len(PARAMS) and sorted(ALL_PAGE_PARAMS) == list(range(len(PARAMS)))

# A touch anywhere on a control selects its entire fixed hardware encoder group.
# Order in every tuple maps to Zynthian E1, E2, E3, E4 respectively.
# Groups do NOT cross pages, and no group contains more than four parameters.
ENCODER_GROUPS = [
    (3, 4, 32),                # LFO: RATE, DELAY, MODE
    (5, 6, 7, 8),             # DCO: LFO, PWM, SUB, NOISE
    (23, 24, 25),             # DCO: PULSE, SAW, SUB
    (29, 33),                 # DCO: OCT, PWM SRC
    (9,),                     # HPF
    (10, 11, 12, 34),         # VCF: FREQ, RES, ENV, ENV POL
    (13, 14),                 # VCF: LFO, KBD
    (15, 35),                 # VCA: LEVEL, MODE
    (16, 17, 18, 19),         # ENVELOPE: ADSR
    (43,),                    # ENVELOPE: TYPE
    (26, 27, 28),             # CHORUS: OFF, I, II (I+II independent)
    (44, 37),                 # MASTER: VOLUME, TUNE
    (22, 21, 49, 30),          # ARPEGGIATOR: ON/OFF, HOLD, SYNC, MODE
    (31, 53, 2),              # ARPEGGIATOR: RANGE, ARP DIV, RATE
    (39, 40, 41),             # PORTAMENTO: MODE, RATE, OFFSET
    (0, 1, 36, 42),           # BENDER: DCO, VCF, BEND, LFO
    (51,),                    # MONO RETRIG (visually under BENDER)
    (20, 38),                 # PLAY: TRANS, POWER
    (45, 46, 55, 47),         # VOICE ENGINE
    (48, 50, 52, 54),         # HOST/MIDI
]
GROUP_BY_PARAM = {idx: group for group in ENCODER_GROUPS for idx in group}
# Fixed encoder groups in visual page order for LEFT/RIGHT navigation (no ALT).
# Reuse the exact same group tuples as touchscreen selection; no new mapping.
PAGE_ENCODER_GROUPS = tuple(
    tuple(dict.fromkeys(
        GROUP_BY_PARAM[idx]
        for _label, indices in sections for idx in indices
    ))
    for _page_label, sections in PAGES
)
assert tuple(len(groups) for groups in PAGE_ENCODER_GROUPS) == (7, 5, 5, 3)
assert sum(map(len, PAGE_ENCODER_GROUPS)) == len(ENCODER_GROUPS)

assert len(GROUP_BY_PARAM) == len(PARAMS)
assert set(GROUP_BY_PARAM) == set(range(len(PARAMS)))
assert all(1 <= len(group) <= 4 for group in ENCODER_GROUPS)
assert all(
    sum(idx in indices for _, sections in PAGES for _, indices in sections) == 1
    for group in ENCODER_GROUPS for idx in group
)
assert all(
    len({page for page, (_, sections) in enumerate(PAGES)
         for _, indices in sections for idx in group if idx in indices}) == 1
    for group in ENCODER_GROUPS
)

# Continuous slider controls (others use 2+ position switch-type controls).
CONTINUOUS = {0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14,
              15, 16, 17, 18, 19, 36, 37, 40, 41, 42, 44}
TOGGLES = {20, 21, 22, 23, 24, 25, 26, 27, 28, 38, 47, 48, 49, 50, 51, 52}
# Explicit values avoid invalid intermediate selections in non-contiguous enums.
OPTIONS = {
    9: [0, 1, 2, 3],
    29: [0, 1, 2], 30: [0, 1, 2], 31: [0, 1, 2], 32: [0, 1],
    33: [0, 1, 2], 34: [0, 1], 35: [0, 1], 39: [0, 1, 2],
    43: [0, 1], 45: [6, 8, 10], 46: [1, 2, 4],
    53: list(range(9)), 54: list(range(13)), 55: [0, 1],
}
SWITCH_LABELS = {
    9: ["BOOST", "FLAT", "236 Hz", "754 Hz"],
    29: ["16'", "8'", "4'"], 30: ["UP", "UP/DN", "DOWN"],
    31: ["1 OCT", "2 OCT", "3 OCT"], 32: ["AUTO", "MAN"],
    33: ["LFO", "MAN", "ENV"], 34: ["NORM", "INV"],
    35: ["ENV", "GATE"], 39: ["OFF", "POLY I", "POLY II"],
    43: ["J60", "J106"], 45: ["6", "8", "10"],
    46: ["OFF", "2x", "4x"], 55: ["WAVE", "BLEP"],
    53: ["4 BEATS", "2 BEATS", "1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32"],
}
SHORT_LABELS = {
    0: "DCO", 1: "VCF", 2: "RATE", 3: "RATE", 4: "DELAY", 5: "LFO",
    6: "PWM", 7: "SUB", 8: "NOISE", 9: "HPF", 10: "FREQ", 11: "RES",
    12: "ENV", 13: "LFO", 14: "KBD", 15: "LEVEL", 16: "ATTACK",
    17: "DECAY", 18: "SUSTAIN", 19: "RELEASE", 20: "TRANS",
    21: "HOLD", 22: "ON/OFF", 23: "PULSE", 24: "SAW", 25: "SUB",
    26: "OFF", 27: "I", 28: "II", 29: "OCT", 30: "MODE",
    31: "RANGE", 32: "MODE", 33: "PWM SRC", 34: "ENV POL",
    35: "MODE", 36: "BEND", 37: "TUNE", 38: "POWER",
    39: "MODE", 40: "RATE", 41: "OFFSET", 42: "LFO", 43: "TYPE",
    44: "VOLUME", 45: "VOICES", 46: "OVERSAMP", 47: "IGNORE VEL",
    48: "ARP LIMIT", 49: "SYNC", 50: "LFO SYNC", 51: "MONO RETRIG",
    52: "MIDI SYSEX", 53: "ARP DIV", 54: "LFO DIV", 55: "OSC MODEL",
}



def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def norm(name):
    return "".join(x for x in name.lower() if x.isalnum())


def parameter_id(symbol):
    """Resolve numeric JUCE parameter identities of the ORIGINAL KR-106 only.

    Zynthian/lilv can surface a full URI, an underscored URI symbol, or
    the short pNN name. The processor URI is checked by resolve_controls()
    before this function is used. Never accept custom-fork symbols.
    """
    value = str(symbol or "").strip().lower()
    if "nicksynth" in value:
        return None
    match = re.search(r"(?:^|[_:#/])p([0-9]+)$", value)
    if not match:
        return None
    prefix = value[:match.start()]
    if prefix and "kr106" not in prefix and "kayrock" not in prefix:
        return None
    index = int(match.group(1))
    return index if 0 <= index < len(PARAMS) else None


def resolve_controls(processor):
    """Bind to the ORIGINAL KR-106 already running in Zynthian Tomita.

    Only the official https://kayrock.org/kr106 engine is accepted. Numeric
    JUCE IDs are preferred, followed by unique display names. Names may vary
    between upstream releases; missing and ambiguous controls stay disabled.
    Never instantiate, replace or reconfigure any audio plugin.
    """
    engine = processor.engine
    uri = getattr(engine, "plugin_url", PLUGIN_URI)
    if str(uri) != PLUGIN_URI:
        logging.error("KR-106 ORIGINAL widget: unexpected plugin URI: %s", uri)
        return {}
    sources = [getattr(processor, "controllers_dict", {}) or {},
               getattr(engine, "lv2_zctrl_dict", {}) or {}]
    resolved = {}
    ambiguous = set()
    name_candidates = {}
    for source in sources:
        if not hasattr(source, "items"):
            continue
        candidates = {}
        source_names = {}
        for key, control in source.items():
            if not callable(getattr(control, "set_value", None)):
                continue
            identities = {parameter_id(identity) for identity in
                          (key, getattr(control, "symbol", None),
                           getattr(control, "graph_path", None))}
            identities.discard(None)
            if len(identities) > 1:
                ambiguous.update(identities.difference(resolved))
                continue
            if identities:
                index = identities.pop()
                candidates.setdefault(index, {})[id(control)] = control
            name = norm(str(getattr(control, "name", "")))
            source_names.setdefault(name, {})[id(control)] = control
        # Do not overwrite an earlier source's display-name candidates.
        for name, objects in source_names.items():
            name_candidates.setdefault(name, objects)
        for index, objects in candidates.items():
            if index in resolved:
                continue
            if len(objects) == 1 and index not in ambiguous:
                resolved[index] = next(iter(objects.values()))
            else:
                ambiguous.add(index)
    for index in ambiguous:
        resolved.pop(index, None)
    used = {id(control) for control in resolved.values()}
    for index, name in enumerate(PARAMS):
        if index in resolved or index in ambiguous:
            continue
        candidates = name_candidates.get(norm(name), {})
        if len(candidates) == 1:
            control = next(iter(candidates.values()))
            if id(control) not in used:
                resolved[index] = control
                used.add(id(control))
    return resolved


# Section accents of the original panel (the port maps them to plugin colours)
BAND_COLORS = {
    "LFO": "red", "ARPEGGIATOR": "blue", "CHORUS": "blue", "DCO": "red", "HPF": "red", "VCF": "red",
    "VCA": "red", "ENVELOPE": "red", "VOICE ENGINE": "red", "MASTER": "white", "PLAY": "white",
    "PORTAMENTO": "white", "BENDER": "white", "HOST / MIDI": "blue",
}
# Relative section widths per page (the original's 800 px layout)
PAGE_WIDTHS = {0: [130, 314, 76, 280], 2: [375, 175, 250], 3: [305, 305, 190]}


def kind(idx):
    if idx in CONTINUOUS:
        return "slider"
    if idx in TOGGLES:
        return "toggle"
    return "select"


def limits(z):
    try:
        lo, hi = float(z.value_min), float(z.value_max)
        if hi > lo:
            return lo, hi
    except (AttributeError, TypeError, ValueError):
        pass
    return 0.0, 1.0


def choice_values(idx, z):
    values = OPTIONS.get(idx)
    if values is None:
        if idx in TOGGLES:
            return [0, 1]
        lo, hi = limits(z)
        return list(range(int(lo), int(hi) + 1)) or [0]
    return values


def choice_labels(idx, z, values):
    labels = SWITCH_LABELS.get(idx)
    if labels is not None and len(labels) == len(values):
        return list(labels)
    cand = getattr(z, "labels", None)
    if isinstance(cand, (list, tuple)) and len(cand) == len(values):
        return [str(v) for v in cand]
    return [str(v) for v in values]


def slider_text(idx, v, lo, hi):
    if v is None:
        return "N/A"
    if idx == 41:
        return "%+d" % round(v)
    if idx in (0, 1, 36, 37, 42):
        return "%.2f" % v
    t = clamp((v - lo) / (hi - lo), 0, 1) if hi > lo else 0.5
    return "%d%%" % round(t * 100)


def nearest(values, v):
    return min(range(len(values)), key=lambda n: abs(values[n] - v))
