# SPDX-License-Identifier: GPL-3.0-or-later
"""zynwidgets (import zynwidgets as zw): one widget declaration for zynthian's Tk and Qt UIs.

A widget file derives zw.Widget, returns a node tree from build() and exports the class with
zw.export; it imports nothing but zynwidgets. The host UI picks the backend: zynwidgets.tk
(Tk canvas items) or zynwidgets.qt (QML). The shim for legacy Tk widgets is zynwidgets.shim.
See README.md and docs/."""

__version__ = "0.1.0"

from zynwidgets.core.theme import ROLES, Color, role  # noqa: E402,F401
from zynwidgets.core.nodes import (  # noqa: E402,F401
    Row, Column, Grid, Stack, Spacer, Section, Fader, Knob, Selector, Stepper, Toggle, Value, Button, Pad, Pads,
    TabBar, NativeButton, LearnButton, OptionsButton, Header, Label, Meter, Axis, LogAxis, Handle, Plot, XY, Canvas, Steps, StepRow, auto)
from zynwidgets.core.widget import (  # noqa: E402,F401
    API, Widget, state, Nav, on_set, on_change, on_state, on_monitor, reset, select, pulse, export,
    declaration)
from zynwidgets.core.binding import percent, fixed  # noqa: E402,F401
from zynwidgets.core.bundle import plugin_file, sample_rate, set_sample_rate, set_file_resolver  # noqa: E402,F401
from zynwidgets.core.models import ModelWidget, load_models, parse_models, short_label, wrap_text  # noqa: E402,F401
