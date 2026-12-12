# SPDX-License-Identifier: GPL-3.0-or-later
"""A generic LV2 backend for uniwidgets.standalone: each plugin runs as a jalv process on JACK
(PipeWire's JACK on desktops), as in zynthian. Values go to jalv's console (`set SYMBOL VALUE`), the
output ports are polled with `monitors`, and what jalv prints is read back on a thread.

Which jalv: zynthian's (github.com/zynthian/jalv, also on Nura) prints `#CTR> i#sym=v` and
`#MON> i#sym=v` lines and reports current output values. Stock jalv 1.10 answers `monitors` with
`sym = v` lines that are stale or misplaced (seen on 1.10.0): values work, monitors don't. The
backend reads both formats and warns once on the stock one. Choose the binary with jalv= (or
UW_JALV). Audio and MIDI connections are left to the patchbay; connect=True links the audio outputs
to the default sink (pw-link)."""

import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from uniwidgets.core.bundle import lv2_dirs
from uniwidgets.standalone.params import BaseParamModel, bundle_info, ports_from_lilv, ttl_plugins

log = logging.getLogger("uniwidgets.lv2")

_ZYN = re.compile(r"^#(CTR|MON)>\s*(\d*)#(\w+)=(\S+)")
_STOCK = re.compile(r"^(?:>\s*)*(\w+) = (\S+)$")
_RATE = re.compile(r"Sample rate:\s*(\d+)")


def find_bundle(uri, dirs=None):
    """The bundle directory of the plugin with this URI on the LV2 path (its manifest.ttl), or None"""
    tail = uri.rstrip("/").rsplit("/", 1)[-1].rsplit("#", 1)[-1]
    for d in dirs or lv2_dirs():
        for man in sorted(Path(d).glob("*.lv2/manifest.ttl")):
            try:
                text = man.read_text(errors="replace")
                if tail in text and uri in ttl_plugins(text):
                    return str(man.parent)
            except OSError:
                pass
    return None


def resolve(target):
    """(uri, name, bundle_dir, [PortInfo]) for a plugin URI or a bundle directory; ports from lilv
    when its Python bindings are there, else from the bundle's TTL"""
    if os.path.isdir(target):
        info = bundle_info(target)
        if info is None:
            raise ValueError(f"no LV2 plugin in {target}")
        uri, name, ports = info
        return uri, name, os.path.abspath(target), ports_from_lilv(uri) or ports
    bdir = find_bundle(target)
    ports = ports_from_lilv(target)
    name = target.rstrip("/").rsplit("/", 1)[-1]
    if bdir:
        info = bundle_info(bdir, target)
        if info:
            name, ports = info[1], ports or info[2]
    if not ports:
        raise ValueError(f"plugin {target} not found (LV2_PATH: {os.pathsep.join(lv2_dirs())})")
    return target, name, bdir, ports


class Lv2Model(BaseParamModel):
    """A ParamModel over a jalv process. Lv2Model.open(uri or bundle dir, ...) resolves and starts
    it; close() ends it"""

    def __init__(self, uri, name=None, ports=(), bundle_dir=None, jalv=None, jack_name=None, monitor_hz=15,
                 connect=False, pw_jack=None, midi_chan=0, midi=None):
        super().__init__(uri, name, ports, bundle_dir, midi_chan)
        self.jalv = jalv or os.environ.get("UW_JALV") or "jalv"
        self.jack_name = jack_name or "zw_" + re.sub(r"\W+", "_", self.name.lower())
        self._auto_name = jack_name is None     # a free name is picked at start (zw_x, zw_x_2, ...)
        self.monitor_hz = monitor_hz
        self.connect = connect
        self.midi = midi                    # None: no MIDI links; "" the default sources; "a,b": patterns
        self.pw_jack = shutil.which("pw-jack") is not None if pw_jack is None else pw_jack
        self.proc = None
        self.dialect = None                 # "zynthian" / "stock", from the first value line
        self._wlock = threading.Lock()
        self._stop = threading.Event()
        self._outputs = {p.symbol for p in self.ports() if p.output}
        self.lines = 0

    @classmethod
    def open(cls, target, **kw):
        uri, name, bdir, ports = resolve(target)
        m = cls(uri, name, ports, bdir, **kw)
        m.start()
        return m

    # process

    def start(self, timeout=10.0):
        env = dict(os.environ)
        if self.bundle_dir:
            parent = os.path.dirname(os.path.abspath(self.bundle_dir))
            env["LV2_PATH"] = os.pathsep.join([parent] + [p for p in env.get("LV2_PATH", "").split(os.pathsep) if p])
        env.setdefault("QT_QPA_PLATFORM", "offscreen")     # plugins that make a QApplication
        if self._auto_name:
            self.jack_name = free_name(self.jack_name, jack_clients())
        cmd = (["pw-jack"] if self.pw_jack else []) + [self.jalv, "-n", self.jack_name, "-x", self.uri]
        log.info("starting %s", " ".join(cmd))
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, errors="replace", bufsize=1, env=env)
        self._ready = threading.Event()
        threading.Thread(target=self._read, name=f"jalv-out {self.jack_name}", daemon=True).start()
        if not self._ready.wait(timeout):
            err = self.proc.poll()
            self.close()
            raise RuntimeError(f"jalv didn't start ({'exit %s' % err if err is not None else 'no prompt'})")
        if self.proc.poll() is not None:
            raise RuntimeError(f"jalv ended (exit {self.proc.returncode})")
        threading.Thread(target=self._poll, name=f"jalv-mon {self.jack_name}", daemon=True).start()
        if self.connect:
            threading.Timer(0.5, self.connect_playback).start()
        if self.midi is not None:
            threading.Timer(0.5, self.connect_midi).start()

    def close(self):
        self._stop.set()
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            p.stdin.close()
        except OSError:
            pass
        p.terminate()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()

    def pid(self):
        """jalv's process id (pw-jack execs it, so the Popen's pid is jalv's)"""
        p = self.proc
        return p.pid if p is not None and p.poll() is None else None

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def load_preset(self, uri):
        """Load an LV2 preset (jalv's "preset URI": its ports and its state, e.g. a bank's firmware)"""
        self._write(f"preset {uri}")

    def _write(self, line):
        p = self.proc
        if p is None:
            return
        with self._wlock:
            try:
                p.stdin.write(line + "\n")
                p.stdin.flush()
            except (OSError, ValueError):
                log.warning("jalv %s: can't write (ended?)", self.jack_name)

    def _read(self):
        p = self.proc
        for line in p.stdout:
            line = line.strip()
            if not line:
                continue
            self.lines += 1
            if not self._ready.is_set():
                m = _RATE.search(line)
                if m:   # the plugin is instantiated and running (stock jalv shows no prompt line)
                    self.rate = float(m.group(1))
                    threading.Timer(0.3, self._ready.set).start()
            self._parse(line)
        self._ready.set()

    def _parse(self, line):
        m = _ZYN.match(line)
        if m:
            kind, sym, val = m.group(1), m.group(3), m.group(4)
            self.dialect = self.dialect or "zynthian"
        else:
            m = _STOCK.match(line)
            if not m:
                if line.startswith("error"):
                    log.warning("jalv %s: %s", self.jack_name, line)
                return
            sym, val = m.group(1), m.group(2)
            kind = "MON" if sym in self._outputs else "CTR"
            if self.dialect is None:
                self.dialect = "stock"
                log.warning("jalv %s: stock jalv console: its monitors are unreliable (use zynthian's jalv, UW_JALV)",
                            self.jack_name)
        try:
            v = float(val)
        except ValueError:
            return
        if kind == "MON" or sym in self._outputs:
            self.mons[sym] = v
        elif sym in self.values and v != self.values[sym]:
            self.changed(sym, v)

    def _poll(self):
        while not self._stop.wait(1.0 / max(1.0, self.monitor_hz)):
            if not self.running:
                break
            if self._outputs:
                self._write("monitors")

    # ParamModel

    def set(self, symbol, value):
        super().set(symbol, value)
        self._write(f"set {symbol} {float(value):.6f}")

    def connect_midi(self, patterns=None):
        """Link MIDI sources to the plugin's MIDI input (PipeWire, pw-link): the sources matching
        patterns ("a,b": case-insensitive regular expressions), or by default every MIDI device and
        app port (keyboards, VMPK) but "Midi Through", virtual raw MIDI ports and other runners"""
        patterns = self.midi if patterns is None else patterns
        try:
            ins = subprocess.run(["pw-link", "-i"], capture_output=True, text=True, timeout=3).stdout.split("\n")
            outs = subprocess.run(["pw-link", "-o"], capture_output=True, text=True, timeout=3).stdout.split("\n")
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("can't connect MIDI to %s: %s", self.jack_name, e)
            return []
        dst = next((p for p in ins if p.startswith(self.jack_name + ":") and "midi" in p.lower()), None)
        if dst is None:
            log.warning("%s has no MIDI input", self.jack_name)
            return []
        linked = []
        for src in midi_sources(outs, patterns or "", exclude=self.jack_name):
            r = subprocess.run(["pw-link", src, dst], capture_output=True, text=True)
            if r.returncode == 0 or "exists" in r.stderr.lower():
                linked.append(src)
        log.info("%s: MIDI from %s", self.jack_name, ", ".join(linked) or "nothing")
        return linked

    def connect_playback(self):
        """Link the plugin's audio outputs to the default sink's playback ports (PipeWire, pw-link)"""
        try:
            sink = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=3).stdout.strip()
            ins = subprocess.run(["pw-link", "-i"], capture_output=True, text=True, timeout=3).stdout.split("\n")
            outs = subprocess.run(["pw-link", "-o"], capture_output=True, text=True, timeout=3).stdout.split("\n")
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("can't connect %s: %s", self.jack_name, e)
            return
        play = [p for p in ins if sink and p.startswith(sink + ":playback_")][:2]
        mine = [p for p in outs if p.startswith(self.jack_name + ":")]
        audio = [p for p in mine if p.split(":", 1)[1] not in self._outputs and "midi" not in p.lower()][:2]
        for i, o in enumerate(audio):
            if play:
                subprocess.run(["pw-link", o, play[min(i, len(play) - 1)]], capture_output=True)


_MIDI_SKIP = re.compile(r"Midi Through|Virtual Raw MIDI|VirMIDI", re.I)


def midi_sources(outputs, patterns="", exclude=None):
    """The MIDI source ports among pw-link's output ports: PipeWire's ALSA MIDI bridge ports
    ("Midi-Bridge:... (capture)") and other ports named MIDI. patterns ("a,b", case-insensitive
    regular expressions) select by name; without, all but Midi Through, virtual raw MIDI and
    other runners' (zw_*) ports. exclude: a client name to leave out (the plugin itself)"""
    cands = []
    for p in (o.strip() for o in outputs):
        if not p or (exclude and p.startswith(exclude + ":")):
            continue
        if p.startswith("Midi-Bridge:") and p.endswith("(capture)") or "midi" in p.split(":", 1)[-1].lower():
            cands.append(p)
    pats = [re.compile(x.strip(), re.I) for x in patterns.split(",") if x.strip()]
    if pats:
        return [p for p in cands if any(r.search(p) for r in pats)]
    return [p for p in cands if not _MIDI_SKIP.search(p) and not p.startswith("zw_")]


def midi_name(port):
    """A MIDI source port's readable name: without PipeWire's 'Midi-Bridge:' and ' (capture)'"""
    n = port[len("Midi-Bridge:"):] if port.startswith("Midi-Bridge:") else port
    return n[:-len(" (capture)")] if n.endswith(" (capture)") else n


def midi_report(outputs, linked=(), exclude=None):
    """Lines listing the MIDI sources for the runner's start: each with a --midi value that picks
    it, marked linked (*) or left out by the default selection (-)"""
    every = midi_sources(outputs, ".", exclude=exclude)
    default = set(midi_sources(outputs, "", exclude=exclude))
    lines = []
    for p in every:
        mark = "*" if p in linked else ("-" if p not in default else " ")
        lines.append(f"  {mark} {midi_name(p):<44} --midi '{midi_name(p)}'")
    return lines


def jack_clients():
    """The names of the JACK / PipeWire clients that have ports now (pw-link), or an empty set"""
    try:
        out = subprocess.run(["pw-link", "-i", "-o"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.split(":", 1)[0].strip() for line in out.split("\n") if ":" in line}


def free_name(name, taken):
    """name, or name_2, name_3 ... whichever isn't taken (a second instance of a plugin)"""
    if name not in taken:
        return name
    i = 2
    while f"{name}_{i}" in taken:
        i += 1
    return f"{name}_{i}"
