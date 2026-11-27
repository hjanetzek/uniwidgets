// A polyline (or a filled polygon) from a list of points (QPointF, from a model). Shapes work
// with the software renderer (QPainter) and the GL one. GPL-3.0-or-later.
import QtQuick
import QtQuick.Shapes

Shape {
    id: s
    property var path: []
    property color strokeColor: "white"
    property real strokeWidth: 1
    property color fillColor: "transparent"
    property var dash: []           // e.g. [3, 3] (in stroke widths)
    preferredRendererType: Shape.GeometryRenderer
    ShapePath {
        strokeColor: s.strokeWidth > 0 ? s.strokeColor : "transparent"
        strokeWidth: s.strokeWidth
        fillColor: s.fillColor
        strokeStyle: s.dash.length ? ShapePath.DashLine : ShapePath.SolidLine
        dashPattern: s.dash.length ? s.dash : [4, 2]
        joinStyle: ShapePath.RoundJoin
        capStyle: ShapePath.FlatCap
        PathPolyline { path: s.path }
    }
}
