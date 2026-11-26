"""Tk's after() timers. In the UI QTimer.singleShot (QtScheduler, set by the Qt view), in tests a
manual clock (ManualScheduler.advance). Callbacks run guarded: the host's error handler decides."""

import itertools
import logging


class ManualScheduler:
    """For tests: callbacks run when the clock is advanced past their time"""

    def __init__(self):
        self.now = 0.0       # ms
        self._jobs = {}      # handle -> (due, seq, func)
        self._seq = itertools.count()

    def call_later(self, ms, func):
        handle = next(self._seq)
        self._jobs[handle] = (self.now + max(0, ms), handle, func)
        return handle

    def cancel(self, handle):
        self._jobs.pop(handle, None)

    def pending(self):
        return len(self._jobs)

    def advance(self, ms=0):
        """Run what is due within ms (also what those callbacks schedule in time)"""
        end = self.now + ms
        while True:
            due = [j for j in self._jobs.values() if j[0] <= end]
            if not due:
                break
            t, handle, func = min(due)
            del self._jobs[handle]
            self.now = max(self.now, t)
            try:
                func()
            except Exception:
                logging.exception("after() callback")
        self.now = end


class QtScheduler:
    """QTimer single shots in the GUI thread"""

    def __init__(self, parent=None):
        from PySide6.QtCore import QTimer
        self._QTimer = QTimer
        self._parent = parent
        self._timers = {}
        self._seq = itertools.count()

    def call_later(self, ms, func):
        handle = next(self._seq)
        t = self._QTimer(self._parent)
        t.setSingleShot(True)
        t.setInterval(max(0, int(ms)))

        def fire():
            self._timers.pop(handle, None)
            t.deleteLater()
            func()
        t.timeout.connect(fire)
        self._timers[handle] = t
        t.start()
        return handle

    def cancel(self, handle):
        t = self._timers.pop(handle, None)
        if t is not None:
            t.stop()
            t.deleteLater()

    def pending(self):
        return len(self._timers)


_scheduler = ManualScheduler()


def get():
    return _scheduler


def set_scheduler(s):
    global _scheduler
    _scheduler = s
