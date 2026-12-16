// Coordinate touches (API 0.8: a node's on_touch): every touch point on the item to the model
// as down / move / up / cancel in item pixels with its point id (several fingers at once; the
// mouse is one point). The runtime makes long, click and double. GPL-3.0-or-later.
import QtQuick

MultiPointTouchArea {
    id: t
    property var model: null
    property int nid: -1

    maximumTouchPoints: 10
    function send(ev, pts) {
        if (!t.model || t.nid < 0)
            return
        for (var i = 0; i < pts.length; i++)
            t.model.touch(t.nid, ev, pts[i].x, pts[i].y, pts[i].pointId)
    }
    onPressed: (touchPoints) => send("down", touchPoints)
    onUpdated: (touchPoints) => send("move", touchPoints)
    onReleased: (touchPoints) => send("up", touchPoints)
    onCanceled: (touchPoints) => send("cancel", touchPoints)
}
