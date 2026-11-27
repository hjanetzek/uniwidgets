# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Q-4 (dmtry3/zynthian-eka, GPL-3.0-or-later, "Eka by dmtry3"): the EQ's response as its
widget computes it (plugins/q4/ui/zynthian_widget_eka_q4.py: the biquads of src/q4_core.c), and
the plot mapping, without Qt, for the QML port and its tests. The biquad functions are copied
from the widget (GPL-3.0-or-later)."""

import math

F_MIN = 20.0
F_MAX = 20000.0
DB_RANGE = 18.0
SPEC_BINS = 24
SPEC_F_MIN = 28.0
SPEC_F_MAX = 16000.0
SPEC_FLOOR = -60.0
SAMPLE_RATE = 48000.0
CURVE_POINTS = 84

BAND_SPECS = (
    # (idx, color, freq_min, freq_max, q_min, q_max, types, off_idx)
    (0, "#4dabf7", 20.0, 1000.0, 0.2, 12.0, ("SHELF", "BELL", "PULTEC", "OFF"), 3),
    (1, "#63e6be", 60.0, 4000.0, 0.2, 16.0, ("BELL", "NOTCH", "OFF"), 2),
    (2, "#ffd43b", 250.0, 12000.0, 0.2, 16.0, ("BELL", "NOTCH", "OFF"), 2),
    (3, "#ff8787", 800.0, 20000.0, 0.2, 12.0, ("SHELF", "BELL", "AIR", "OFF"), 3),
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


clamp = _clamp


def fmt_freq(f):
    if f >= 1000.0:
        return f"{f / 1000.0:.2f}k" if f < 10000.0 else f"{f / 1000.0:.1f}k"
    return f"{f:.0f}Hz"


def freq_frac(f):
    return math.log(_clamp(f, F_MIN, F_MAX) / F_MIN) / math.log(F_MAX / F_MIN)


def frac_freq(t):
    return F_MIN * ((F_MAX / F_MIN) ** _clamp(t, 0.0, 1.0))


def db_frac(db):
    """dB -> 0..1 from the bottom"""
    return (_clamp(db, -DB_RANGE, DB_RANGE) + DB_RANGE) / (2.0 * DB_RANGE)


def frac_db(t):
    return -DB_RANGE + _clamp(t, 0.0, 1.0) * 2.0 * DB_RANGE


def response(stages, w, h, n=CURVE_POINTS):
    """The response of stages in a w x h plot: [x0, y0, ...]"""
    out = []
    for i in range(n + 1):
        t = i / n
        out += (t * w, h - db_frac(eval_stages_db(stages, frac_freq(t))) * h)
    return out


def spectrum_x(i):
    ratio = (SPEC_F_MAX / SPEC_F_MIN) ** (1.0 / (SPEC_BINS - 1))
    return freq_frac(SPEC_F_MIN * ratio ** i)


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


