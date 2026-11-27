// SPDX-License-Identifier: GPL-3.0-or-later
// Eka Press: a manual QML port of dmtry3's Tk widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
// "Eka by dmtry3"). Chrome from the theme (PortTheme), the signal colours (in, out, gain
// reduction) and the mode accents from the plugin. Model: model.py.
import QtQuick
import "../components"

Rectangle {
    id: root
    property var model: null
    property var theme: null
    readonly property var s: model ? model.state : ({})
    readonly property bool byp: s.bypass === true
    readonly property var modes: ["#4dabf7", "#63e6be", "#ff8787", "#ffd43b"]
    readonly property color accent: byp ? pal.bypass : modes[s.mode || 0]
    readonly property color inCol: byp ? Qt.darker(pal.bypass, 2.2) : "#36506c"
    readonly property color outCol: byp ? pal.bypass : "#63e6be"
    readonly property color grCol: byp ? pal.bypass : "#ff922b"
    readonly property color grFillCol: byp ? Qt.darker(pal.bypass, 2.6) : "#5c3314"
    readonly property real fs: Math.max(10, height * 0.032)
    readonly property int m: Math.max(6, Math.round(width * 0.01))

    PortTheme { id: pal; src: root.theme }
    color: pal.background
    onModelChanged: if (model) {
        model.setPlot("curve", curvePanel.width, curvePanel.height)
        model.setPlot("trace", tracePanel.width, tracePanel.height)
    }

    // Layout as the Tk widget: three panels, a status line, five buttons
    readonly property real footerH: Math.max(30, height * 0.11)
    readonly property real statusH: Math.max(18, fs * 1.6)
    readonly property real bodyH: height - footerH - statusH - 3 * m
    readonly property real curveW: (width - 4 * m) * 0.36
    readonly property real meterW: Math.max(84, (width - 4 * m) * 0.19)
    readonly property real traceW: width - 4 * m - curveW - meterW

    // 1. Transfer curve: drag sets threshold (x) and ratio (y)
    Panel {
        id: curvePanel
        th: pal
        x: root.m; y: root.m; width: root.curveW; height: root.bodyH
        clip: true
        onWidthChanged: if (root.model) root.model.setPlot("curve", width, height)
        onHeightChanged: if (root.model) root.model.setPlot("curve", width, height)
        Component.onCompleted: if (root.model) root.model.setPlot("curve", width, height)
        GridLines {
            anchors.fill: parent; th: pal
            xs: [12, 24, 36, 48].map(v => v / 60 * width)
            ys: [12, 24, 36, 48].map(v => v / 60 * height)
        }
        Polyline {   // unity
            anchors.fill: parent
            path: [Qt.point(0, curvePanel.height), Qt.point(curvePanel.width, 0)]
            strokeColor: pal.panelLine; dash: [3, 3]
        }
        Rectangle { x: root.s.thresh * parent.width; width: 1; height: parent.height; color: root.accent; opacity: 0.7 }
        Polyline { anchors.fill: parent; path: root.s.curve || []; strokeColor: root.accent; strokeWidth: 2 }
        Rectangle {
            visible: root.s.drop === true
            x: root.s.opX * parent.width - 1; width: 2
            y: (1 - root.s.opRaw) * parent.height; height: (root.s.opRaw - root.s.opY) * parent.height
            color: root.grCol
        }
        Rectangle {
            width: 9; height: 9; radius: 4.5
            x: root.s.opX * parent.width - 4.5; y: (1 - root.s.opY) * parent.height - 4.5
            color: pal.text; border.color: root.accent; border.width: 2
        }
        Text {
            x: 6; y: 4
            font.pixelSize: root.fs * 1.15; font.bold: true; font.family: pal.fontFamily
            color: root.accent
            text: (root.s.modeLabel || "") + (root.byp ? " (BYP)" : "")
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 6; y: 5
            font.pixelSize: root.fs; font.family: pal.textFamily
            color: root.byp ? pal.bypass : pal.text
            text: root.s.trText || ""
        }
        MouseArea {
            anchors.fill: parent
            preventStealing: true
            function nx(mx) { return mx / width }
            function ny(my) { return my / height }
            onPressed: (e) => root.model.dragTransfer(nx(e.x), ny(e.y), true)
            onPositionChanged: (e) => root.model.dragTransfer(nx(e.x), ny(e.y), false)
            onReleased: (e) => root.model.dragTransfer(nx(e.x), ny(e.y), true)
        }
    }

    // 2. Timeline: input level (fill), output (line), gain reduction from the top
    Panel {
        id: tracePanel
        th: pal
        x: curvePanel.x + curvePanel.width + root.m; y: root.m; width: root.traceW; height: root.bodyH
        clip: true
        onWidthChanged: if (root.model) root.model.setPlot("trace", width, height)
        onHeightChanged: if (root.model) root.model.setPlot("trace", width, height)
        Component.onCompleted: if (root.model) root.model.setPlot("trace", width, height)
        GridLines { anchors.fill: parent; th: pal; ys: [12, 24, 36, 48].map(v => v / 60 * height) }
        Rectangle { y: (1 - root.s.thresh) * parent.height; width: parent.width; height: 1; color: root.accent; opacity: 0.7 }
        Polyline { anchors.fill: parent; path: root.s.inFill || []; fillColor: root.inCol; strokeWidth: 0 }
        Polyline { anchors.fill: parent; path: root.s.outLine || []; strokeColor: root.outCol; strokeWidth: 1.5 }
        Polyline { anchors.fill: parent; path: root.s.grFill || []; fillColor: root.grFillCol; strokeWidth: 0 }
        Polyline { anchors.fill: parent; path: root.s.grLine || []; strokeColor: root.grCol; strokeWidth: 2 }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 8; y: 6
            font.pixelSize: root.fs * 1.4; font.bold: true; font.family: pal.fontFamily
            color: root.byp ? pal.bypass : (root.s.grHot ? root.grCol : pal.label)
            text: root.s.grText || ""
        }
        Text {
            visible: root.s.scListen === true
            x: 8; y: 6
            font.pixelSize: root.fs; font.bold: true; font.family: pal.fontFamily
            color: root.byp ? pal.bypass : "#ffa94d"
            text: "SC LISTEN"
        }
    }

    // 3. Meters: IN, GR (down), OUT
    Panel {
        th: pal
        x: tracePanel.x + tracePanel.width + root.m; y: root.m; width: root.meterW; height: root.bodyH
        Row {
            anchors.fill: parent; anchors.margins: 6
            spacing: 6
            Repeater {
                model: ["IN", "GR", "OUT"]
                LevelMeter {
                    required property int index
                    required property string modelData
                    th: pal
                    width: (parent.width - 12) / 3; height: parent.height
                    label: modelData
                    labelColor: index === 1 ? root.grCol : pal.label
                    down: index === 1
                    value: root.s.meters ? root.s.meters[index] : 0
                    hold: root.s.holds ? root.s.holds[index] : -1
                    color: root.s.hot && root.s.hot[index] && !root.byp ? pal.meterHigh
                         : [root.byp ? pal.bypass : "#4dabf7", root.grCol, root.outCol][index]
                }
            }
        }
    }

    // Status line
    Text {
        x: root.m; y: root.m + root.bodyH + root.m / 2
        width: root.width - 2 * root.m; height: root.statusH
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8
        font.pixelSize: root.fs; font.family: pal.textFamily
        color: root.byp ? pal.bypass : pal.label
        text: root.s.status || ""
    }

    // Footer: four switches and the mode button (long press: bypass)
    Row {
        x: root.m; y: root.height - root.footerH - root.m / 2
        width: root.width - 2 * root.m; height: root.footerH
        spacing: 5
        readonly property real bw: (width - 4 * spacing) / 5
        Repeater {
            model: [["AUTO REL", "#4dabf7"], ["AUTO GAIN", "#63e6be"], ["SC LSTN", "#ffa94d"], ["SOFT CLIP", "#b197fc"]]
            TouchButton {
                required property int index
                required property var modelData
                th: pal
                width: parent.bw; height: parent.height
                text: modelData[0]
                accent: root.byp ? pal.bypass : modelData[1]
                on: root.s.switches ? root.s.switches[index] : false
                dimmed: !on
                onTapped: root.model.toggleSwitch(index)
            }
        }
        TouchButton {
            th: pal
            width: parent.bw; height: parent.height
            text: root.byp ? "BYPASS" : (root.s.modeLabel || "")
            accent: root.accent
            on: true
            longMs: 500
            onTapped: root.model.nextMode()
            onLongPressed: root.model.toggleBypass()
        }
    }
}
