"""The manual ports' pure logic (no Qt): curves and mappings as the Eka widgets compute them,
and the registry's choice by plugin URI."""

import math
import types

from zynthian_widgets_qt import ports
from zynthian_widgets_qt.ports.eka_echo import logic as E
from zynthian_widgets_qt.ports.eka_press import logic as P
from zynthian_widgets_qt.ports.eka_q4 import logic as Q


def test_press_curve_below_threshold_is_unity():
    pts = P.curve(-18.0, 4.0, 0.0, 600, 600)
    xs, ys = pts[0::2], pts[1::2]
    # below the threshold the output equals the input (the diagonal)
    for x, y in zip(xs, ys):
        if x / 600 < (P.FLOOR_DB - -30) / P.FLOOR_DB:
            assert abs((600 - y) - x) < 1e-6


def test_press_reduction_and_touch():
    assert P.static_reduction_db(-6.0, -18.0, 4.0, 0.0) == 9.0
    assert P.static_reduction_db(-30.0, -18.0, 4.0, 6.0) == 0.0
    assert P.transfer_from_touch(0.5, 0.0) == (-30.0, 1.0)
    assert P.transfer_from_touch(1.0, 1.0) == (0.0, 20.0)


def test_q4_flat_and_bell():
    g, b = Q.build_stage_coeffs(dict(Q.DEFAULTS))
    assert all(abs(Q.eval_stages_db(g + [c for s in b for c in s], f)) < 1e-6 for f in (50, 1000, 10000))
    st = dict(Q.DEFAULTS, b2_gain=6.0)
    g, b = Q.build_stage_coeffs(st)
    assert abs(Q.eval_stages_db(b[1], 400.0) - 6.0) < 1e-6
    assert abs(Q.frac_freq(Q.freq_frac(1234.0)) - 1234.0) < 1e-6
    assert Q.db_frac(0.0) == 0.5


def test_echo_divisions_and_taps():
    assert E.nearest_division(500.0, 120.0) == ("1/4", 500.0)
    assert E.fmt_sync_ms(375.0, 120.0) == "1/8."
    assert E.fmt_sync_ms(410.0, 120.0) == "410ms"
    t = E.taps(500.0, 500.0, 0.5, False)
    amps_l = [a for _, a, up in t if up]
    assert amps_l == sorted(amps_l, reverse=True) and amps_l[0] == 0.92
    pp = E.taps(300.0, 300.0, 0.5, True)
    assert [up for _, _, up in pp[:4]] == [True, False, True, False]
    assert abs(E.frac_ms(E.ms_frac(800.0)) - 800.0) < 1e-6


def test_registry(monkeypatch):
    proc = types.SimpleNamespace(engine=types.SimpleNamespace(plugin_url=ports.EKA + "q4"))
    monkeypatch.delenv("ZYNTHIAN_QT_WIDGET_PORTS", raising=False)
    assert ports.find(proc) == "eka_q4"
    monkeypatch.setenv("ZYNTHIAN_QT_WIDGET_PORTS", "0")
    assert ports.find(proc) is None
    monkeypatch.setenv("ZYNTHIAN_QT_WIDGET_PORTS", "-eka_q4")
    assert ports.find(proc) is None
    monkeypatch.setenv("ZYNTHIAN_QT_WIDGET_PORTS", "eka_q4,eka_echo")
    assert ports.find(proc) == "eka_q4"
    other = types.SimpleNamespace(engine=types.SimpleNamespace(plugin_url="urn:x"))
    assert ports.find(other) is None
