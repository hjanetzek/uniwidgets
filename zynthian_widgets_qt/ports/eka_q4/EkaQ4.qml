// SPDX-License-Identifier: GPL-3.0-or-later
// Eka Q-4: a manual QML port of dmtry3's Tk widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
// "Eka by dmtry3"). The response curve and spectrum in the theme's widget colours, the band
// colours from the plugin. Model: model.py (curves, spectrum, node hit test).
import QtQuick
import "../components"

Rectangle {
    id: root
    property var model: null
    property var theme: null
    readonly property var s: model ? model.state : ({})
    readonly property bool byp: s.bypass === true
    readonly property var bandCols: ["#4dabf7", "#63e6be", "#ffd43b", "#ff8787"]
    readonly property color selCol: byp ? pal.bypass : bandCols[s.selected || 0]
    readonly property real fs: Math.max(10, height * 0.03)
    readonly property int pad: Math.max(6, Math.round(width * 0.008))

    PortTheme { id: pal; src: root.theme }
    color: pal.background
    onModelChanged: if (model) model.setPlot("graph", graph.width, graph.height)

    readonly property real btnH: Math.max(34, height * 0.11)
    readonly property real infoH: Math.max(24, height * 0.075)
    readonly property real meterW: Math.max(42, width * 0.065)

    // The graph: grid, spectrum, curves, handles; touch drags the nearest node
    Panel {
        id: graph
        th: pal
        x: root.pad + root.fs * 2.4; y: root.pad
        width: root.width - x - root.pad - root.meterW - 6
        height: root.height - root.pad * 2 - root.btnH - root.infoH - 10
        onWidthChanged: if (root.model) root.model.setPlot("graph", width, height)
        onHeightChanged: if (root.model) root.model.setPlot("graph", width, height)
        readonly property var dbs: [12, 6, 0, -6, -12]
        readonly property var freqs: [50, 100, 200, 500, 1000, 2000, 5000, 10000]
        function fx(f) { return Math.log(f / 20) / Math.log(1000) * width }
        function dy(db) { return (1 - (db + 18) / 36) * height }

        GridLines {
            anchors.fill: parent; th: pal; fontSize: root.fs * 0.85
            xs: graph.freqs.map(f => graph.fx(f))
            xLabels: ["50", "100", "200", "500", "1k", "2k", "5k", "10k"]
            ys: graph.dbs.map(d => graph.dy(d))
            yLabels: ["+12", "+6", "0", "-6", "-12"]
            zeroY: graph.dy(0)
        }
        Polyline { anchors.fill: parent; path: root.s.specFill || []; fillColor: Qt.rgba(pal.bar.r, pal.bar.g, pal.bar.b, root.byp ? 0.08 : 0.18); strokeWidth: 0 }
        Polyline { anchors.fill: parent; path: root.s.specLine || []; strokeColor: root.byp ? pal.label : pal.bar; strokeWidth: 1.2 }
        Polyline { anchors.fill: parent; path: root.s.sel || []; strokeColor: root.selCol; strokeWidth: 1.5; dash: [3, 1.5] }
        Polyline { anchors.fill: parent; path: root.s.total || []; strokeColor: root.byp ? pal.bypass : pal.line; strokeWidth: 2.4 }

        Handle {
            th: pal; r: 8; text: "H"
            cx: (root.s.hpfX || 0) * graph.width; cy: (root.s.zeroY || 0.5) * graph.height
            accent: root.byp ? pal.bypass : "#b197fc"; filled: root.s.hpfOn === true
        }
        Handle {
            th: pal; r: 8; text: "L"
            cx: (root.s.lpfX || 1) * graph.width; cy: (root.s.zeroY || 0.5) * graph.height
            accent: root.byp ? pal.bypass : "#b197fc"; filled: root.s.lpfOn === true
        }
        Repeater {
            model: root.s.nodes || []
            Handle {
                required property var modelData
                required property int index
                th: pal
                r: modelData.sel ? 13 : 10
                cx: modelData.x * graph.width; cy: modelData.y * graph.height
                accent: root.byp ? pal.bypass : modelData.color
                filled: !modelData.off
                selected: modelData.sel
                ring: modelData.solo ? "#ffa94d" : "transparent"
                text: String(index + 1)
            }
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 6; y: 6
            font.pixelSize: root.fs * 0.9; font.bold: true; font.family: pal.textFamily
            color: root.byp ? pal.bypass : (root.s.solo > 0 ? "#ffa94d" : pal.text)
            text: root.s.badge || ""
        }
        MouseArea {
            anchors.fill: parent
            anchors.margins: -14
            preventStealing: true
            onPressed: (e) => root.model.graphPress(e.x - 14, e.y - 14)
            onPositionChanged: (e) => root.model.graphMove(e.x - 14, e.y - 14)
            onReleased: root.model.graphRelease()
            onCanceled: root.model.graphRelease()
        }
    }

    // IN / OUT meters
    Row {
        x: graph.x + graph.width + 6; y: graph.y
        width: root.width - x - root.pad; height: graph.height
        spacing: 4
        Repeater {
            model: ["IN", "OUT"]
            LevelMeter {
                required property int index
                required property string modelData
                th: pal
                width: (parent.width - 4) / 2; height: parent.height
                label: modelData
                value: root.s.meters ? root.s.meters[index] : 0
                hold: root.s.holds ? root.s.holds[index] : -1
                color: root.byp ? pal.bypass : (root.s.hot && root.s.hot[index] ? pal.meterHigh : ["#4dabf7", "#63e6be"][index])
            }
        }
    }

    // The selected band and its Q
    Panel {
        id: info
        th: pal
        x: root.pad; y: graph.y + graph.height + 4
        width: qbar.x - 6 - x; height: root.infoH
        Text {
            anchors.fill: parent; anchors.leftMargin: 8
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8
            font.pixelSize: root.fs; font.bold: true; font.family: pal.textFamily
            color: root.selCol
            text: root.s.info || ""
        }
    }
    ValueBar {
        id: qbar
        th: pal
        x: graph.x + graph.width * 0.62; y: info.y
        width: root.width - root.pad - x; height: root.infoH
        value: root.s.q || 0
        accent: root.selCol
        text: root.s.qText || ""
        fontSize: root.fs
        onMoved: (f) => root.model.setQ(f)
    }

    // B1-B4 (tap: select, long press: band off), TYPE, SOLO, AUTO (long press: bypass)
    Row {
        x: root.pad; y: root.height - root.pad - root.btnH
        width: root.width - 2 * root.pad; height: root.btnH
        spacing: 5
        readonly property real bw: (width - 6 * spacing) / 7
        Repeater {
            model: 4
            TouchButton {
                required property int index
                th: pal
                width: parent.bw; height: parent.height
                fontSize: root.fs * 1.1
                text: "B" + (index + 1)
                accent: root.byp ? pal.bypass : root.bandCols[index]
                on: root.s.selected === index
                dimmed: root.byp || (root.s.bandOff ? root.s.bandOff[index] : false)
                longMs: 450
                onPressedDown: root.model.selectBand(index)
                onLongPressed: root.model.toggleBandOff(index)
            }
        }
        TouchButton {
            th: pal; width: parent.bw; height: parent.height; fontSize: root.fs * 1.1
            text: root.s.typeName || ""
            accent: root.selCol
            dimmed: root.byp
            onTapped: root.model.cycleType()
        }
        TouchButton {
            th: pal; width: parent.bw; height: parent.height; fontSize: root.fs * 1.1
            text: "SOLO"
            accent: root.byp ? pal.bypass : "#ffa94d"
            on: !root.byp && root.s.solo === (root.s.selected || 0) + 1
            dimmed: root.byp
            onTapped: root.model.toggleSolo()
        }
        TouchButton {
            th: pal; width: parent.bw; height: parent.height; fontSize: root.fs * 1.1
            text: root.byp ? "BYPASS" : "AUTO"
            accent: root.byp ? pal.textOff : "#63e6be"
            on: root.byp || root.s.auto === true
            longMs: 450
            onTapped: root.model.toggle("auto_gain")
            onLongPressed: root.model.toggle("bypass")
        }
    }
}
