// One finger (or the mouse) on an item, for the components' presses and drags: down(x, y) at
// once on press, move(x, y), up(inside) on release, cancel() when the system takes the point.
// A MultiPointTouchArea: each item grabs its own touch point, so other fingers on other items
// work at the same time (a MouseArea only gets the first touch point, as the synthesized mouse).
// A second finger on the same item is ignored. GPL-3.0-or-later.
import QtQuick

MultiPointTouchArea {
    id: t
    property bool held: false
    signal down(real x, real y)
    signal move(real x, real y)
    signal up(bool inside)
    signal cancel()

    maximumTouchPoints: 1
    touchPoints: [TouchPoint { id: tp }]
    onPressed: { held = true; t.down(tp.x, tp.y) }
    onUpdated: if (held) t.move(tp.x, tp.y)
    onReleased: if (held) { held = false; t.up(tp.x >= 0 && tp.y >= 0 && tp.x <= width && tp.y <= height) }
    onCanceled: if (held) { held = false; t.cancel() }
}
