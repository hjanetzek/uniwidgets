# SPDX-License-Identifier: GPL-3.0-or-later
"""The runner: a plugin's uniwidgets declaration in a window, on the LV2 backend (jalv on JACK) or
on fake values (--demo).

    python -m uniwidgets.standalone <plugin URI | bundle dir> [--theme enterprise] [--size 800x480] [--demo]
"""

import argparse
import logging
import os
import signal
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m uniwidgets.standalone", description=__doc__.split("\n\n")[0])
    ap.add_argument("target", help="a plugin URI (on the LV2 path) or an LV2 bundle directory")
    ap.add_argument("--theme", default="tk", choices=("tk", "classic", "enterprise"))
    ap.add_argument("--size", default="800x480", help="window size WxH (default 800x480)")
    ap.add_argument("--demo", action="store_true", help="fake values, no audio (outputs animate)")
    ap.add_argument("--decl", help="the declaration module (default: found for the URI)")
    ap.add_argument("--jalv", help="the jalv binary (default $UW_JALV, else jalv; zynthian's jalv reports monitors)")
    ap.add_argument("--no-pw-jack", action="store_true", help="run jalv without pw-jack")
    ap.add_argument("--connect", action="store_true", help="link the plugin's audio outputs to the default sink")
    ap.add_argument("--midi", nargs="?", const="", metavar="PATTERNS",
                    help="link MIDI sources to the plugin: all keyboards / MIDI apps (no value), or those matching "
                         "PATTERNS (comma-separated, case-insensitive, e.g. 'kontrol,vmpk')")
    ap.add_argument("--preset", metavar="URI", help="load this LV2 preset at the start (its ports and state)")
    ap.add_argument("--rate", type=float, help="the sample rate the widget assumes (default: jalv's, else 48000)")
    ap.add_argument("--shot", help="save a PNG of the window after --quit seconds (or 2 s) and quit")
    ap.add_argument("--quit", type=float, help="quit after this many seconds")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(name)s: %(message)s")
    w, h = (int(x) for x in a.size.lower().split("x"))

    from uniwidgets import standalone as zs
    from uniwidgets.standalone import lv2
    from uniwidgets.standalone.generic import generic_widget

    if a.demo:
        uri, name, bdir, ports = lv2.resolve(a.target)
        model = zs.DemoModel(uri, name, ports, bdir, rate=a.rate)
    else:
        model = lv2.Lv2Model.open(a.target, jalv=a.jalv, connect=a.connect,
                                  pw_jack=False if a.no_pw_jack else None)
        if a.rate:
            model.rate = a.rate
        if a.preset:
            model.load_preset(a.preset)
        report_midi(lv2, model, a.midi)
    try:
        path = a.decl or zs.find_declaration(model.uri)
        decl = zs.load_declaration(path) if path else None
        if decl is None:
            print(f"no uniwidgets declaration for {model.uri}: a generic page", file=sys.stderr)
            decl = generic_widget(model.name, [p.symbol for p in model.ports() if not p.output])
        return run(zs, model, decl, a.theme, (w, h), a.shot, a.quit)
    finally:
        model.close()


def report_midi(lv2, model, midi):
    """Link MIDI (--midi) and print the MIDI sources, each with the --midi value that picks it"""
    import subprocess
    import time
    linked = []
    if midi is not None:
        time.sleep(0.5)                 # (jalv's ports appear)
        linked = model.connect_midi(midi)
    try:
        outs = subprocess.run(["pw-link", "-o"], capture_output=True, text=True, timeout=3).stdout.split("\n")
    except (OSError, subprocess.SubprocessError):
        return
    lines = lv2.midi_report(outs, linked, exclude=model.jack_name)
    if not lines:
        print("MIDI: no sources found (pw-link -o)", file=sys.stderr)
        return
    if midi is None:
        head = "MIDI sources (none linked: --midi links the unmarked ones, --midi 'A,B' picks by name):"
    else:
        head = f"MIDI sources (* linked to {model.jack_name}:midi_in; - left out without a pattern):"
    print(head, *lines, sep="\n", file=sys.stderr)


def run(zs, model, decl, theme, size, shot=None, quit_after=None):
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ctl = zs.WidgetController(decl, model)
    v = QQuickView()
    zs.register_qml(v.engine())
    v.setTitle(f"{model.name} - uniwidgets")
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.resize(*size)
    v.setInitialProperties({"controller": ctl, "theme": theme})
    v.setSource(QUrl.fromLocalFile(str(zs.WIDGET_PAGE)))
    if v.errors():
        for e in v.errors():
            print(e.toString(), file=sys.stderr)
        return 1
    v.show()
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    keep = QTimer()             # lets Python see SIGINT
    keep.start(200)
    keep.timeout.connect(lambda: None)
    if shot or quit_after:
        def done():
            if shot:
                v.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(1000 * (quit_after or 2.0)), done)
    r = app.exec()
    ctl.close()
    return r


def cli():
    """The entry point (python -m uniwidgets.standalone, the uniwidgets-run command)"""
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    return main()


if __name__ == "__main__":
    sys.exit(cli())
