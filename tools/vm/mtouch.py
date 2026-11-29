#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A multitouch touchscreen in a Linux guest (uinput, python-evdev): several fingers tap, hold and
drag from a small command list, through the compositor like a real touch screen (libinput sees
a direct touch device; cage / wlroots map it to the output). For testing touch UIs in a VM whose
compositor has no virtual touch protocol. Needs write access to /dev/uinput (root, or sudo) and
python-evdev (Alpine / postmarketOS: py3-evdev; Debian: python3-evdev).

  mtouch.py [-W 800] [-H 480] [-s SETTLE] CMD ...      (CMD - : read the commands from stdin)

Commands (coordinates in screen pixels, F = a finger 0..9, times in ms):
  down:F,X,Y               finger F touches X,Y
  move:F,X,Y[,MS[,N]]      finger F moves to X,Y (in N steps over MS ms; default: at once)
  up:F                     finger F lifts
  tap:F,X,Y[,MS]           down, held MS (80), up
  drag:F,X0,Y0,X1,Y1[,MS]  down at X0,Y0, moves to X1,Y1 over MS (500), up
  sleep:MS                 waits

Example: hold a fader with finger 0 and move it, tap two buttons with finger 1 meanwhile:
  mtouch.py down:0,400,300 move:0,400,250,300 tap:1,100,60 tap:1,160,60 move:0,400,200,300 up:0
"""

import argparse
import sys
import time

from evdev import AbsInfo, UInput, ecodes as e

SLOTS = 10


class Screen:
    def __init__(self, w, h, name="mtouch"):
        self.w, self.h = w, h
        ax = lambda mx: AbsInfo(0, 0, mx, 0, 0, 0)  # noqa: E731
        cap = {e.EV_KEY: [e.BTN_TOUCH],
               e.EV_ABS: [(e.ABS_X, ax(w - 1)), (e.ABS_Y, ax(h - 1)), (e.ABS_MT_SLOT, ax(SLOTS - 1)),
                          (e.ABS_MT_TRACKING_ID, ax(65535)), (e.ABS_MT_POSITION_X, ax(w - 1)),
                          (e.ABS_MT_POSITION_Y, ax(h - 1))]}
        self.ui = UInput(cap, name=name, input_props=[e.INPUT_PROP_DIRECT])
        self.pos = {}           # finger -> (x, y) while down
        self.tid = 1

    def _xy(self, f, x, y):
        x, y = max(0, min(self.w - 1, int(x))), max(0, min(self.h - 1, int(y)))
        self.ui.write(e.EV_ABS, e.ABS_MT_SLOT, f)
        self.ui.write(e.EV_ABS, e.ABS_MT_POSITION_X, x)
        self.ui.write(e.EV_ABS, e.ABS_MT_POSITION_Y, y)
        self.pos[f] = (x, y)
        if f == min(self.pos):  # (the single-touch axes follow the first finger)
            self.ui.write(e.EV_ABS, e.ABS_X, x)
            self.ui.write(e.EV_ABS, e.ABS_Y, y)

    def down(self, f, x, y):
        if f in self.pos:
            self.up(f)
        first = not self.pos
        self.ui.write(e.EV_ABS, e.ABS_MT_SLOT, f)
        self.ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.tid)
        self.tid = self.tid % 65535 + 1
        self._xy(f, x, y)
        if first:
            self.ui.write(e.EV_KEY, e.BTN_TOUCH, 1)
        self.ui.syn()

    def move(self, f, x, y, ms=0, n=0):
        if f not in self.pos:
            raise SystemExit(f"mtouch: move: finger {f} isn't down")
        x0, y0 = self.pos[f]
        n = max(1, int(n) or (int(ms / 16) if ms else 1))
        for i in range(1, n + 1):
            self._xy(f, x0 + (x - x0) * i / n, y0 + (y - y0) * i / n)
            self.ui.syn()
            if ms:
                time.sleep(ms / 1000 / n)

    def up(self, f):
        if f not in self.pos:
            return
        self.ui.write(e.EV_ABS, e.ABS_MT_SLOT, f)
        self.ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
        del self.pos[f]
        if not self.pos:
            self.ui.write(e.EV_KEY, e.BTN_TOUCH, 0)
        self.ui.syn()

    def close(self):
        for f in list(self.pos):
            self.up(f)
        self.ui.close()


def run(scr, cmd):
    op, _, args = cmd.partition(":")
    a = [float(v) for v in args.split(",")] if args else []
    try:
        if op == "sleep":
            time.sleep(a[0] / 1000)
        elif op == "down":
            scr.down(int(a[0]), a[1], a[2])
        elif op == "move":
            scr.move(int(a[0]), a[1], a[2], *a[3:5])
        elif op == "up":
            scr.up(int(a[0]))
        elif op == "tap":
            scr.down(int(a[0]), a[1], a[2])
            time.sleep((a[3] if len(a) > 3 else 80) / 1000)
            scr.up(int(a[0]))
        elif op == "drag":
            scr.down(int(a[0]), a[1], a[2])
            scr.move(int(a[0]), a[3], a[4], a[5] if len(a) > 5 else 500)
            scr.up(int(a[0]))
        else:
            raise SystemExit(f"mtouch: unknown command {cmd!r}")
    except IndexError:
        raise SystemExit(f"mtouch: {cmd!r}: too few values")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-W", type=int, default=800, help="screen width (pixels)")
    ap.add_argument("-H", type=int, default=480, help="screen height")
    ap.add_argument("-s", "--settle", type=float, default=2.0,
                    help="seconds to wait after creating the device (the compositor must pick it up)")
    ap.add_argument("-n", "--name", default="mtouch", help="the device's name")
    ap.add_argument("cmds", nargs="+")
    o = ap.parse_args()
    cmds = []
    for c in o.cmds:
        cmds += sys.stdin.read().split() if c == "-" else [c]
    scr = Screen(o.W, o.H, o.name)
    try:
        time.sleep(o.settle)
        for c in cmds:
            run(scr, c)
        time.sleep(0.3)
    finally:
        scr.close()


if __name__ == "__main__":
    main()
