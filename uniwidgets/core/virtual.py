# SPDX-License-Identifier: GPL-3.0-or-later
"""Virtual controllers (API 0.8): controls a declaration owns that are not LV2 ports, e.g. a
firmware's parameters read from shared memory whose changes go back as commands.

A zw.Virtual has the attributes and methods of zynthian's zynthian_controller that the
components, the encoder groups, zynthian's knob widgets (Tk zynthian_gui_controller, the Qt
control screen) and uniwidgets.standalone read, so everything that binds a symbol binds a
virtual key the same way. A user change (touch, knob) calls set_value, which clamps, stores and
calls on_set(value) (the command back); a value from the source is pushed with update(value=)
(no on_set) or read through get=. update() of anything but the value (label, range, labels)
bumps the controller's generation: the runtime rebuilds the tree and rebinds the knobs."""

import math


class Virtual:
    """A declaration-owned controller.

    key       the symbol components bind (zw.Fader(key), zw.auto(key), groups, on_set/on_change)
    value     the current value (a number); get: a callable -> value, read every tick instead
    lo, hi    the range (default 0..1; with labels and no range: 0..n-1, an index per label);
              labels (with ticks, else spread over lo..hi): an enumeration
    label     the name (zynthian's knob title); short: a shorter one (default: label)
    integer, toggle, log: as an LV2 port's properties (integer steps, on/off, logarithmic taper)
    step      a nudge's increment (default: 1 for integers, else zynthian's rule by the range)
    default   reset value (default: the initial value)
    unit      shown after the value text
    text      a callable(value) -> the value's text (a firmware's formatter), else labels / number
    on_set    callable(value): a user change (touch, knob); the command back to the source
    """

    is_virtual = True

    def __init__(self, key, value=None, lo=None, hi=None, label=None, short=None, labels=None, ticks=None,
                 integer=False, toggle=False, log=False, step=None, default=None, unit=None, text=None,
                 on_set=None, get=None):
        self.symbol = str(key)
        self.on_set = on_set
        self.get = get
        self.gen = 0                # bumped by a structural update (label, range, labels)
        # zynthian_controller's attributes the UIs read
        self.engine = None
        self.processor = None
        self.readonly = False
        self.is_path = False
        self.is_trigger = False
        self.is_momentary = False
        self.pressed = False
        self.is_bypass = False
        self.range_reversed = False
        self.midi_cc = None
        self.midi_chan = None
        self.osc_path = None
        self.not_on_gui = False
        self.is_dirty = True
        self.text_serial = 0
        self.value_text_fn = None
        self.group_symbol = "virtual"
        self.group_name = "Virtual"
        self._value = 0.0
        self._configure(value, lo, hi, label, short, labels, ticks, integer, toggle, log, step, default, unit, text)

    # Configuration

    def _configure(self, value, lo, hi, label, short, labels, ticks, integer, toggle, log, step, default, unit,
                   text):
        self.name = str(label) if label is not None else self.symbol
        self.short_name = str(short) if short is not None else self.name
        self.unit = unit
        self.text = text
        self.is_logarithmic = bool(log)
        self.labels = [str(x) for x in labels] if labels else None
        self.ticks = None
        if self.labels and lo is None and hi is None and ticks is None:
            lo, hi = 0.0, float(len(self.labels) - 1)       # (zynthian's: an index per label)
        lo, hi = float(0.0 if lo is None else lo), float(1.0 if hi is None else hi)
        if self.labels:
            n = len(self.labels)
            if ticks is not None and len(ticks) == n:
                self.ticks = [float(t) for t in ticks]
            elif n == 1:
                self.ticks = [hi]
            else:
                self.ticks = [lo + i * (hi - lo) / (n - 1) for i in range(n)]
                if integer or all(float(t).is_integer() for t in (lo, hi)):
                    self.ticks = [float(round(t)) for t in self.ticks]
            lo, hi = min(self.ticks), max(self.ticks)
            self.range_reversed = self.ticks[0] > self.ticks[-1]
        self.is_integer = bool(integer) or bool(toggle)
        self.is_toggle = bool(toggle) or (self.labels is not None and len(self.labels) == 2 and not ticks)
        if hi < lo:
            lo, hi = hi, lo
        self.value_min, self.value_max = lo, hi
        self.value_range = hi - lo
        self.value_mid = lo + self.value_range / 2
        if value is None:
            value = self._value if self.gen else lo
        self._value = self._clamp(value)
        self.value_default = self._clamp(default) if default is not None else self._value
        self._step = None if step is None else float(step)
        self.nudge_factor, self.nudge_factor_fine = self._nudge_factors()
        self.label2value = {str(lb): t for lb, t in zip(self.labels, self.ticks)} if self.labels else None
        self.value2label = {str(t): lb for lb, t in zip(self.labels, self.ticks)} if self.labels else None

    def _nudge_factors(self):
        """zynthian_controller._configure's rule (for its knob widgets), or step"""
        if self._step:
            return self._step, self._step / 10
        r = self.value_range
        if self.is_logarithmic:
            return 0.01, 0.00003
        if self.is_integer or self.is_toggle:
            return 1, 1
        for lim, f, fine in ((2.0, 0.01, 0.001), (20, 0.1, 0.01), (250, 1, 0.1), (2500, 10, 1)):
            if r <= lim:
                return f, fine
        return r / 200, 1.0

    def update(self, **kw):
        """Change the controller as the source says: value= alone is cheap (as a port's value
        change: the bound nodes refresh); any other field (label, short, lo, hi, labels, ticks,
        integer, toggle, log, step, default, unit, text) bumps gen: the runtime rebuilds the tree.
        No on_set: the source already has it. Returns self"""
        fields = ("lo", "hi", "label", "short", "labels", "ticks", "integer", "toggle", "log", "step", "default",
                  "unit", "text")
        if "on_set" in kw:
            self.on_set = kw.pop("on_set")
        if "get" in kw:
            self.get = kw.pop("get")
        value = kw.pop("value", None)
        unknown = set(kw) - set(fields)
        if unknown:
            raise TypeError(f"Virtual.update: unknown fields {sorted(unknown)}")
        if kw:
            cur = {"lo": self.value_min, "hi": self.value_max, "label": self.name,
                   "short": None if self.short_name == self.name else self.short_name,
                   "labels": self.labels, "ticks": self.ticks if self.labels else None, "integer": self.is_integer,
                   "toggle": self.is_toggle and not self.labels, "log": self.is_logarithmic, "step": self._step,
                   "default": self.value_default, "unit": self.unit, "text": self.text}
            if "labels" in kw and "ticks" not in kw:
                cur["ticks"] = None
            new = dict(cur, **kw)
            if new != cur:
                self.gen += 1
                self._configure(value if value is not None else self._value, new["lo"], new["hi"], new["label"],
                                new["short"], new["labels"], new["ticks"], new["integer"], new["toggle"], new["log"],
                                new["step"], new["default"], new["unit"], new["text"])
                self.is_dirty = True
                return self
        if value is not None:
            v = self._clamp(value)
            if v != self._value:
                self._value = v
                self.is_dirty = True
        return self

    # The value

    def _clamp(self, v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return self.value_min
        if not math.isfinite(v):
            return self.value_min
        v = min(self.value_max, max(self.value_min, v))
        if self.is_integer:
            v = float(round(v))
        return v

    @property
    def value(self):
        if self.get is not None:
            try:
                v = self.get()
                if v is not None:
                    return self._clamp(v)
            except Exception:
                pass
        return self._value

    @value.setter
    def value(self, v):
        # (a raw store, as the UIs do with zynthian_controller.value; no on_set)
        self._value = self._clamp(v)
        self.is_dirty = True

    def get_value(self):
        return self.value

    def set_value(self, val, send=True):
        """A user change: clamped (a toggle to its ends, an enumeration to its nearest tick),
        stored, and on_set(value) called"""
        if isinstance(val, str) and self.label2value:
            val = self.label2value.get(val, self._value)
        v = self._clamp(val)
        if self.is_toggle and v not in (self.value_min, self.value_max):
            v = self.value_max if v >= self.value_mid else self.value_min
        elif self.ticks:
            v = min(self.ticks, key=lambda t: abs(t - v))
        if v == self.value:
            return
        self._value = v
        self.is_dirty = True
        if send and callable(self.on_set):
            self.on_set(v)

    def nudge(self, val, send=True, fine=False):
        """A knob's step(s): through the ticks, else by the nudge factor (zynthian's rule)"""
        if not val:
            return False
        if self.ticks:
            i = self.get_value2index() + int(val)
            self.set_value(self.ticks[max(0, min(len(self.ticks) - 1, i))], send)
            return True
        f = self.nudge_factor_fine if fine else self.nudge_factor
        if self.is_logarithmic and self.value_range:
            x = math.log10(1 + 9 * (self.value - self.value_min) / self.value_range)
            x = min(1.0, max(0.0, x + val * f))
            self.set_value(self.value_min + (10 ** x - 1) / 9 * self.value_range, send)
        else:
            self.set_value(self.value + val * f, send)
        return True

    def toggle(self):
        if self.is_toggle:
            self.set_value(self.value_min if self.value != self.value_min else self.value_max)
        elif self.ticks:
            self.set_value(self.ticks[(self.get_value2index() + 1) % len(self.ticks)])

    def reset_value(self):
        self.set_value(self.value_default)

    def press(self, on=True):
        return False

    # Text

    def get_value2index(self, val=None):
        if not self.ticks:
            return None
        v = self.value if val is None else float(val)
        return min(range(len(self.ticks)), key=lambda i: abs(self.ticks[i] - v))

    def get_label2value(self, label):
        return (self.label2value or {}).get(str(label), self.value_min)

    def get_engine_text(self, val=None):
        if self.text is None:
            return None
        try:
            r = self.text(self.value if val is None else val)
            return None if r is None else str(r)
        except Exception:
            return None

    def get_value2label(self, val=None):
        v = self.value if val is None else val
        t = self.get_engine_text(v)
        if t is not None:
            return t
        i = self.get_value2index(v)
        if i is not None:
            return self.labels[i]
        if self.is_integer:
            return str(int(round(v)))
        return f"{v:.3f}"

    def get_ctrl_midi_val(self, value=None):
        v = self.value if value is None else value
        return int(127 * (v - self.value_min) / self.value_range) if self.value_range else 0

    # zynthian_controller's that do nothing here

    def supports_modulation(self):
        return False

    def is_modulated(self):
        return False

    def send_value(self, send=True):
        pass

    def __repr__(self):
        return f"zw.Virtual({self.symbol!r}, value={self.value!r}, lo={self.value_min!r}, hi={self.value_max!r})"


def is_virtual(z):
    return getattr(z, "is_virtual", False) is True
