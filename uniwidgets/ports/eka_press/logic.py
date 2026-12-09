# SPDX-License-Identifier: GPL-3.0-or-later
"""Eka Press (dmtry3/zynthian-eka, GPL-3.0-or-later, "Eka by dmtry3"): the compressor's static
curve as its widget draws it (plugins/press/ui/zynthian_widget_eka_press.py: static_reduction_db,
mode_knee_db), without Qt, for the QML port and its tests."""

FLOOR_DB = -60.0
CEIL_DB = 0.0
MAX_GR_DB = 24.0
TRACE_STEPS = 40
CURVE_STEPS = 32

MODES = (("CLEAN", "#4dabf7"), ("OPTO", "#63e6be"), ("PUNCH", "#ff8787"), ("GLUE", "#ffd43b"))
SWITCHES = (("auto_release", "AUTO REL", "#4dabf7"), ("auto_makeup", "AUTO GAIN", "#63e6be"),
            ("sc_listen", "SC LSTN", "#ffa94d"), ("soft_clip", "SOFT CLIP", "#b197fc"))


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def static_reduction_db(level_db, threshold_db, ratio, knee_db):
    r = clamp(ratio, 1.0, 20.0)
    inv_r = 0.0 if r >= 19.9 else 1.0 / r
    slope = 1.0 - inv_r
    if slope <= 1e-6:
        return 0.0
    excess = level_db - threshold_db
    w = clamp(knee_db, 0.0, 30.0)
    if w <= 0.05:
        return slope * excess if excess > 0.0 else 0.0
    half = 0.5 * w
    if excess <= -half:
        return 0.0
    if excess >= half:
        return slope * excess
    t = excess + half
    return slope * (t * t) / (2.0 * w)


def mode_knee_db(knee_db, mode_idx):
    if mode_idx == 1:
        return clamp(knee_db + 6.0, 0.0, 24.0)
    if mode_idx == 2:
        return knee_db * 0.65
    if mode_idx == 3:
        return clamp(knee_db + 3.0, 0.0, 21.0)
    return knee_db


def db_frac(db):
    """dB -> 0..1 of the plot (FLOOR_DB .. CEIL_DB)"""
    return clamp((db - FLOOR_DB) / (CEIL_DB - FLOOR_DB), 0.0, 1.0)


def curve(thresh, ratio, knee, w, h, steps=CURVE_STEPS):
    """The transfer curve in a w x h plot: [x0, y0, x1, y1, ...]"""
    out = []
    for i in range(steps + 1):
        frac = i / steps
        lv = FLOOR_DB + (CEIL_DB - FLOOR_DB) * frac
        y_db = clamp(lv - static_reduction_db(lv, thresh, ratio, knee), FLOOR_DB, CEIL_DB)
        out += (frac * w, h - db_frac(y_db) * h)
    return out


def transfer_from_touch(nx, ny):
    """A touch on the curve plot (0..1 from the left / top) -> (threshold dB, ratio), as Tk"""
    thresh = round(FLOOR_DB + clamp(nx, 0.0, 1.0) * (CEIL_DB - FLOOR_DB), 1)
    ratio = round(clamp(20.0 ** clamp(ny, 0.0, 1.0), 1.0, 20.0), 2)
    return thresh, ratio


def trace(values, w, h, frac, closed_top=None):
    """A ring of values -> polyline points across w; frac(v) is the height fraction; with
    closed_top (y of the base line) a closed polygon for a fill"""
    n = len(values)
    step = w / max(1, n - 1)
    pts = []
    for i, v in enumerate(values):
        pts += (i * step, frac(v))
    if closed_top is not None:
        pts = [0.0, closed_top] + pts + [w, closed_top]
    return pts
