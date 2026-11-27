"""Fakes for headless widget runs (zynthian_gui_config, controllers from a plugin's TTL, a
processor / engine with monitors, the control backend): zynwidgets.testing has them."""

from zynwidgets.testing import (  # noqa: F401
    gui_config, ttl_ports, Zctrl, Engine, Processor, Backend, make_host)
