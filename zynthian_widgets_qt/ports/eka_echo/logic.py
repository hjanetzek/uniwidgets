# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Echo (dmtry3/zynthian-eka, GPL-3.0-or-later, "Eka by dmtry3"): tempo divisions, the
time and frequency axes and the echo taps as its widget computes them
(plugins/echo/ui/zynthian_widget_eka_echo.py), without Qt, for the QML port and its tests."""

import math

TRACE_STEPS = 48
MIN_MS = 5.0
MAX_MS = 2500.0
F_MIN = 20.0
F_MAX = 20000.0
FLOOR_DB = -60.0

DIVISIONS = (
    ("1/64", 1.0 / 16.0), ("1/32T", 1.0 / 12.0), ("1/64.", 3.0 / 32.0), ("1/32", 1.0 / 8.0),
    ("1/16T", 1.0 / 6.0), ("1/32.", 3.0 / 16.0), ("1/16", 1.0 / 4.0), ("1/8T", 1.0 / 3.0),
    ("1/16.", 3.0 / 8.0), ("1/8", 1.0 / 2.0), ("1/4T", 2.0 / 3.0), ("1/8.", 3.0 / 4.0),
    ("1/4", 1.0), ("1/2T", 4.0 / 3.0), ("1/4.", 1.5), ("1/2", 2.0), ("1/2.", 3.0), ("1 bar", 4.0),
)
MODES = (("CLEAN", "#4dabf7"), ("TAPE", "#ffa94d"), ("BBD", "#ff8787"), ("DIFF", "#b197fc"))
ROUTINGS = (("STEREO", "#63e6be"), ("PINGPONG", "#ffd43b"), ("CROSS", "#74c0fc"))
DEFAULTS = {
    "time_l": 375.0, "time_r": 500.0, "feedback": 42.0, "mix": 35.0, "mode": 1.0, "routing": 0.0,
    "sync": 1.0, "width": 100.0, "hpf_hz": 80.0, "lpf_hz": 8500.0, "drive_pct": 15.0,
    "diffuse_pct": 0.0, "mod_rate": 0.6, "mod_depth": 18.0, "duck_pct": 0.0, "duck_rel": 220.0,
    "freeze": 0.0, "trails": 0.0, "output_db": 0.0, "bypass": 0.0, "time_fx": 0.0,
    "time_link": 1.0, "filter_fx": 0.0, "wash_fx": 0.0, "fx_zero": 0.0,
}


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def fmt_freq(f):
    return f"{f / 1000.0:.1f}k" if f >= 1000.0 else f"{f:.0f}Hz"


def nearest_division(ms, bpm):
    bpm = clamp(bpm, 20.0, 400.0)
    q_ms = 60000.0 / bpm
    log_t = math.log(clamp(ms, MIN_MS, MAX_MS))
    best_lbl, best_ms, best_err = "1/4", ms, 1e9
    for lbl, mult in DIVISIONS:
        cand = q_ms * mult
        if cand < MIN_MS or cand > MAX_MS:
            continue
        err = abs(math.log(cand) - log_t)
        if err < best_err:
            best_err, best_lbl, best_ms = err, lbl, cand
    return best_lbl, best_ms


def fmt_sync_ms(ms, bpm):
    lbl, q_ms = nearest_division(ms, bpm)
    return lbl if abs(ms - q_ms) / max(1.0, q_ms) <= 0.025 else f"{ms:.0f}ms"


def ms_frac(ms):
    return math.sqrt(clamp((ms - MIN_MS) / (MAX_MS - MIN_MS), 0.0, 1.0))


def frac_ms(t):
    t = clamp(t, 0.0, 1.0)
    return MIN_MS + t * t * (MAX_MS - MIN_MS)


def freq_frac(f):
    return math.log(clamp(f, F_MIN, F_MAX) / F_MIN) / math.log(F_MAX / F_MIN)


def frac_freq(t):
    return F_MIN * ((F_MAX / F_MIN) ** clamp(t, 0.0, 1.0))


def time_ticks(sync, bpm, width_px):
    """[(x fraction, label)] of the tap map's grid: tempo divisions (sync) or milliseconds"""
    out = []
    if sync:
        q_ms = 60000.0 / bpm
        last = -1e9
        for lbl, mult in (("1/16", 0.25), ("1/8", 0.5), ("1/4", 1.0), ("1/2", 2.0), ("1 bar", 4.0)):
            ms = q_ms * mult
            if MIN_MS <= ms <= MAX_MS:
                x = ms_frac(ms)
                if (x - last) * width_px >= 32.0:
                    out.append((x, lbl))
                    last = x
    else:
        for ms, lbl in ((100, "100"), (250, "250"), (500, "500"), (1000, "1s"), (1500, "1.5s"), (2000, "2s")):
            out.append((ms_frac(ms), lbl))
    return out


def effective_feedback(st):
    wash = clamp(st["wash_fx"], 0.0, 100.0) * 0.01
    if st["freeze"] >= 0.5:
        return 0.96
    fb = clamp(st["feedback"] * 0.01, 0.0, 1.05)
    if wash > 1e-4:
        w_fb = wash * (0.45 + 0.55 * wash)
        fb = clamp(fb + w_fb * (max(fb, 0.94) - fb), 0.0, 1.05)
    return fb


def taps(ms_l, ms_r, fb, pingpong):
    """The echo impulses: [(x fraction, amplitude 0..1, up (left))]"""
    out = []
    if pingpong:
        amp, t, left = 0.92, ms_l, True
        pp_lr, pp_rl = min(0.70 + 0.30 * fb, 0.94), min(fb, 0.94)
        for _ in range(18):
            if t > MAX_MS or amp < 0.05:
                break
            out.append((ms_frac(t), amp, left))
            amp *= pp_lr if left else pp_rl
            t += ms_r if left else ms_l
            left = not left
    else:
        for t_ms, up in ((ms_l, True), (ms_r, False)):
            amp, t = 0.92, t_ms
            for _ in range(16):
                if t > MAX_MS or amp < 0.05:
                    break
                out.append((ms_frac(t), amp, up))
                amp *= min(fb, 0.94)
                t += t_ms
    return out


def effective_filter(hpf, lpf, filter_fx):
    eff_hpf = clamp(hpf, 20.0, 1000.0)
    eff_lpf = clamp(lpf, 500.0, 20000.0)
    ffx = clamp(filter_fx, -100.0, 100.0) * 0.01
    if ffx < -0.005:
        eff_lpf = min(eff_lpf, 20000.0 * ((280.0 / 20000.0) ** (-ffx)))
    elif ffx > 0.005:
        eff_hpf = max(eff_hpf, 20.0 * ((3200.0 / 20.0) ** ffx))
    if eff_hpf > eff_lpf * 0.85:
        eff_hpf = eff_lpf * 0.85
    return eff_hpf, eff_lpf, abs(ffx) > 0.005


def feedback_from_y(dist_frac):
    """Distance of a tap handle from the middle line (fraction of half the height) -> feedback %"""
    return clamp((dist_frac - 0.18) / 0.72, 0.0, 1.0) * 110.0


def handle_dist(feedback):
    return 0.18 + clamp(feedback / 110.0, 0.0, 1.0) * 0.72
