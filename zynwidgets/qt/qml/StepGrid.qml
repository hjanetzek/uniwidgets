// A zynwidgets Steps node: a step grid (rows x cols cells at the rectangles the core solved), on/off
// from the state's masks, a playhead per row (one moving item each), trigger flashes on the row
// labels, dimmed rows (muted), the cells past a row's length darker, the selected cell framed, the intensity row's cells shaded by their intensity. The cells
// are static rectangles whose colour binds to the state: a state change recolours, nothing is
// created. pressedCell(i) on a touch (i = row * cols + col), releasedCell(i) on release; each finger
// is its own cell press (several fingers toggle several cells). GPL-3.0-or-later.
import QtQuick

Item {
    id: g
    property var th
    property var props: null
    property var st: null
    signal pressedCell(int i)
    signal releasedCell(int i)

    readonly property int cols: props ? props.cols : 1
    readonly property var cells: props ? props.cells : []
    readonly property color accent: th.c(props ? props.accent : "select")
    readonly property color offA: th.track
    readonly property color offB: Qt.tint(th.track, Qt.rgba(th.panel.r, th.panel.g, th.panel.b, 0.45))
    readonly property color outside: Qt.tint(th.background, Qt.rgba(th.panel.r, th.panel.g, th.panel.b, 0.5))

    function on(r, c) { return st && st.mask && st.mask[r] !== undefined ? ((st.mask[r] >> c) & 1) === 1 : false }
    function fill(i) {
        var r = Math.floor(i / cols), c = i % cols
        var beat = props ? props.beat : 0
        var off = !beat || Math.floor(c / beat) % 2 === 0 ? offA : offB
        if (st && st.len && st.len[r] !== undefined && c >= st.len[r])     // outside the row's length
            return on(r, c) ? Qt.tint(outside, Qt.rgba(accent.r, accent.g, accent.b, 0.25)) : outside
        if (!on(r, c))
            return off
        if (st.dim && ((st.dim >> r) & 1) === 1)
            return Qt.tint(off, Qt.rgba(accent.r, accent.g, accent.b, 0.35))
        if (st.irow === r && st.vel && c < st.vel.length)
            return Qt.tint(off, Qt.rgba(accent.r, accent.g, accent.b, 0.3 + 0.7 * st.vel[c]))
        return accent
    }

    Repeater {
        model: g.props ? g.props.labels.length : 0
        Rectangle {
            required property int index
            readonly property var rc: g.props.labels[index]
            readonly property bool lit: g.st ? ((g.st.flash >> index) & 1) === 1 : false
            x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
            radius: g.th.radius
            color: lit ? g.th.meterLow : g.th.button
            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                fontSizeMode: Text.Fit; minimumPixelSize: 7
                font.pixelSize: Math.max(7, Math.min(parent.height * 0.5, 18)); font.bold: true
                font.family: g.th.fontFamily
                color: parent.lit ? g.th.onText : (g.st && ((g.st.dim >> parent.index) & 1) === 1 ? g.th.label : g.th.textOff)
                text: g.props.names[parent.index] || ""
            }
        }
    }
    Repeater {
        model: g.cells.length
        Rectangle {
            required property int index
            readonly property var rc: g.cells[index]
            x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
            radius: Math.min(g.th.radius, 3)
            color: g.fill(index)
        }
    }
    Repeater {
        model: g.props ? g.props.rows : 0
        Rectangle {
            required property int index
            readonly property int c: g.st && g.st.pos ? g.st.pos[index] : -1
            readonly property var rc: c >= 0 ? g.cells[index * g.cols + c] : [0, 0, 0, 0]
            visible: c >= 0
            x: rc[0]; y: rc[1] + rc[3] * 0.78; width: rc[2]; height: rc[3] * 0.22
            color: g.th.meterLow
        }
    }
    Rectangle {
        readonly property var sel: g.st && g.st.sel ? g.st.sel : [-1, -1]
        readonly property var rc: sel[0] >= 0 ? g.cells[sel[0] * g.cols + sel[1]] : [0, 0, 0, 0]
        visible: sel[0] >= 0
        x: rc[0] + 1; y: rc[1] + 1; width: rc[2] - 2; height: rc[3] - 2
        color: "transparent"
        border.color: g.th.frameActive; border.width: 2
        radius: Math.min(g.th.radius, 3)
    }
    MultiPointTouchArea {
        anchors.fill: parent
        maximumTouchPoints: 10
        property var held: ({})         // touch point id -> its cell
        function cellAt(px, py) {
            for (var i = 0; i < g.cells.length; i++) {
                var r = g.cells[i]
                if (px >= r[0] - 1 && px <= r[0] + r[2] + 1 && py >= r[1] - 1 && py <= r[1] + r[3] + 1)
                    return i
            }
            return -1
        }
        onPressed: (pts) => {
            for (var k = 0; k < pts.length; k++) {
                var i = cellAt(pts[k].x, pts[k].y)
                if (i >= 0) { held[pts[k].pointId] = i; g.pressedCell(i) }
            }
        }
        function up(pts) {
            for (var k = 0; k < pts.length; k++) {
                var i = held[pts[k].pointId]
                if (i !== undefined) { delete held[pts[k].pointId]; g.releasedCell(i) }
            }
        }
        onReleased: (pts) => up(pts)
        onCanceled: (pts) => up(pts)
    }
}
