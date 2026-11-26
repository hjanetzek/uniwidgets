"""Paint cost of widgets with the Qt painter (offscreen QImage), per frame:

    python tests/bench_paint.py [WIDTHxHEIGHT] [widget.py ...]   (needs PySide6)

Reports the widget's update (Python) and the painting (ms), with and without antialiasing, and a
profile of the painting of the first widget with -p."""

import cProfile
import os
import pstats
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

app = QGuiApplication(sys.argv[:1])

import fakes  # noqa: E402
import headless  # noqa: E402
from zynthian_widgets_qt import fonts, scheduler  # noqa: E402
from zynthian_widgets_qt.qt.painter import Painter  # noqa: E402

fonts.set_backend(fonts.QtMetrics())


def bench(path, size, frames=40, aa=True, profile=False):
    proc = fakes.Processor(Path(path).stem[16:], headless.widget_ttl(path))
    host, _ = fakes.make_host(proc, size)
    fonts.set_backend(fonts.QtMetrics())
    host.show_widget(proc, str(path))
    sch = scheduler.get()
    sch.advance(200)
    img = QImage(size[0], size[1], QImage.Format_ARGB32_Premultiplied)
    painter = Painter()
    tu = tp = 0.0
    prof = cProfile.Profile() if profile else None
    for f in range(frames):
        proc.animate_monitors(f * 0.3)
        sch.advance(70)
        t0 = time.perf_counter()
        host.update()
        t1 = time.perf_counter()
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, aa)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        if prof:
            prof.enable()
        painter.paint(p, host)
        if prof:
            prof.disable()
        p.end()
        t2 = time.perf_counter()
        tu += t1 - t0
        tp += t2 - t1
    if prof:
        pstats.Stats(prof).sort_stats("tottime").print_stats(12)
    return 1000 * tu / frames, 1000 * tp / frames, painter.items_painted


if __name__ == "__main__":
    args = sys.argv[1:]
    prof = "-p" in args
    args = [a for a in args if a != "-p"]
    size = (590, 400)
    if args and "x" in args[0] and args[0][0].isdigit():
        size = tuple(int(v) for v in args.pop(0).split("x"))
    for i, w in enumerate(args or headless.all_widgets()):
        u, p_aa, n = bench(w, size)
        _, p_no, _ = bench(w, size, aa=False, profile=prof and i == 0)
        print(f"{Path(w).stem[16:]:48s} items {n:4d}  update {u:5.2f} ms  paint AA {p_aa:5.2f} ms  no AA {p_no:5.2f} ms")
