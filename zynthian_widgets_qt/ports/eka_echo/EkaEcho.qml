// SPDX-License-Identifier: GPL-3.0-or-later
// Eka Echo: a manual QML port of dmtry3's Tk widget (dmtry3/zynthian-eka, GPL-3.0-or-later,
// "Eka by dmtry3"): the tap map and the FX screen. Chrome from the theme, L/R and mode accents
// from the plugin. Model: model.py.
import QtQuick
import QtQuick.Shapes
import "../components"

Rectangle {
    id: root
    property var model: null
    property var theme: null
    readonly property var s: model ? model.state : ({})
    readonly property bool byp: s.bypass === true
    readonly property color lCol: byp ? pal.bypass : (s.freeze ? "#74c0fc" : "#4dabf7")
    readonly property color rCol: byp ? pal.bypass : (s.freeze ? "#74c0fc" : "#63e6be")
    readonly property real fs: Math.max(10, height * 0.03)
    readonly property int pad: Math.max(6, Math.round(width * 0.008))
    readonly property real btnH: Math.max(36, height * 0.12)
    readonly property real toneH: Math.max(28, height * 0.095)
    readonly property real meterW: Math.max(60, width * 0.09)

    PortTheme { id: pal; src: root.theme }
    color: pal.background
    onModelChanged: if (model) model.setPlot("taps", tapPanel.width, tapPanel.height)

    // The wet signal ribbon (L up, R down) in an area; used in both screens. One Shape with a
    // multi-segment path per side: one scene graph node (96 moving Rectangles cost the software
    // renderer about a quarter of a core: each is a dirty region)
    component Ribbon: Shape {
        id: rib
        property real amount: 0.25
        function segs(vals, dir) {
            const out = []
            const n = vals ? vals.length : 0
            const mid = height / 2
            for (let i = 0; i < n; i++) {
                if (vals[i] <= 0.03)
                    continue
                const x = i * width / Math.max(1, n - 1)
                out.push([Qt.point(x, mid), Qt.point(x, mid + dir * vals[i] * height * amount)])
            }
            return out
        }
        ShapePath {
            strokeColor: root.byp ? Qt.darker(pal.bypass, 3) : "#1e3852"
            strokeWidth: 2; fillColor: "transparent"; capStyle: ShapePath.FlatCap
            PathMultiline { paths: rib.segs(root.s.wetL, -1) }
        }
        ShapePath {
            strokeColor: root.byp ? Qt.darker(pal.bypass, 3) : "#1a3c35"
            strokeWidth: 2; fillColor: "transparent"; capStyle: ShapePath.FlatCap
            PathMultiline { paths: rib.segs(root.s.wetR, 1) }
        }
    }
    component Hdr: Text {
        font.pixelSize: root.fs * 0.9; font.bold: true; font.family: pal.textFamily
        color: root.byp ? pal.bypass : pal.text
    }

    // ---- Tap map ----
    Panel {
        id: tapPanel
        visible: !root.s.fxView
        th: pal
        x: root.pad; y: root.pad
        width: root.width - 2 * root.pad - root.meterW - 6
        height: root.height - 2 * root.pad - root.btnH - root.toneH - 12
        clip: true
        onWidthChanged: if (root.model) root.model.setPlot("taps", width, height)
        readonly property real mid: height / 2
        readonly property real half: Math.max(10, height * 0.46)

        Rectangle { y: tapPanel.mid; width: parent.width; height: 1.4; color: pal.zero; opacity: 0.6 }
        Repeater {
            model: root.s.ticks || []
            Item {
                required property var modelData
                Rectangle { x: modelData.x * tapPanel.width; y: 18; width: 1; height: tapPanel.height - 32; color: pal.grid }
                Text {
                    x: modelData.x * tapPanel.width - width / 2; y: tapPanel.height - height - 2
                    font.pixelSize: root.fs * 0.85; font.family: pal.textFamily
                    color: root.s.sync && !root.byp ? "#63e6be" : pal.label
                    text: modelData.label
                }
            }
        }
        Ribbon { anchors.fill: parent; amount: 0.46 * 0.55 }
        Repeater {
            model: root.s.taps || []
            Item {
                required property var modelData
                readonly property real hpx: modelData.amp * tapPanel.half * 0.82
                readonly property color c: modelData.up ? root.lCol : root.rCol
                Rectangle {
                    x: modelData.x * tapPanel.width - 1.2; width: 2.4
                    y: modelData.up ? tapPanel.mid - parent.hpx : tapPanel.mid; height: parent.hpx
                    color: parent.c
                }
                Rectangle {
                    width: 5; height: 5; radius: 2.5
                    x: modelData.x * tapPanel.width - 2.5
                    y: (modelData.up ? tapPanel.mid - parent.hpx : tapPanel.mid + parent.hpx) - 2.5
                    color: parent.c
                }
            }
        }
        Repeater {
            model: [["L", true], ["R", false]]
            Item {
                required property var modelData
                readonly property bool isLeft: modelData[1]
                readonly property real hx: (isLeft ? root.s.lx : root.s.rx) * tapPanel.width
                readonly property real hy: tapPanel.mid + (isLeft ? -1 : 1) * (root.s.dist || 0.5) * tapPanel.half
                Handle {
                    th: pal; r: 12; cx: parent.hx; cy: parent.hy
                    accent: parent.isLeft ? root.lCol : root.rCol; selected: true
                    text: parent.modelData[0]
                }
                Text {
                    readonly property bool rightSide: parent.hx < tapPanel.width - 46
                    x: rightSide ? parent.hx + 16 : parent.hx - 16 - width
                    y: parent.hy - height / 2
                    font.pixelSize: root.fs * 0.85; font.bold: true; font.family: pal.textFamily
                    color: parent.isLeft ? root.lCol : root.rCol
                    text: parent.isLeft ? (root.s.ltag || "") : (root.s.rtag || "")
                }
            }
        }
        Hdr { x: 6; y: 4; text: root.s.header || "" }
        Hdr {
            anchors.right: parent.right; anchors.rightMargin: 6; y: 4
            color: root.byp ? pal.bypass : (root.s.badgeColor || pal.text)
            text: root.s.badge || ""
        }
        MouseArea {
            anchors.fill: parent
            preventStealing: true
            onPressed: (e) => root.model.tapDrag(e.x / width, e.y / height, true)
            onPositionChanged: (e) => root.model.tapDrag(e.x / width, e.y / height, false)
            onReleased: root.model.release()
        }
    }
    // The loop filter: drag the nearer edge
    Panel {
        visible: !root.s.fxView
        th: pal
        x: tapPanel.x; y: tapPanel.y + tapPanel.height + 5
        width: tapPanel.width; height: root.toneH
        Item {
            id: toneIn
            anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
            Rectangle {
                x: (root.s.hpfX || 0) * toneIn.width; y: 2
                width: ((root.s.lpfX || 1) - (root.s.hpfX || 0)) * toneIn.width; height: toneIn.height - 4
                color: root.byp ? Qt.darker(pal.bypass, 3) : Qt.rgba(pal.line.r, pal.line.g, pal.line.b, 0.25)
            }
            Rectangle { x: (root.s.hpfX || 0) * toneIn.width - 1; y: 2; width: 2.2; height: toneIn.height - 4; color: root.lCol }
            Rectangle { x: (root.s.lpfX || 1) * toneIn.width - 1; y: 2; width: 2.2; height: toneIn.height - 4; color: root.rCol }
        }
        Text {
            anchors.fill: parent; anchors.margins: 4
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8
            font.pixelSize: root.fs * 0.9; font.bold: true; font.family: pal.textFamily
            color: root.byp ? pal.bypass : pal.text
            text: root.s.tone || ""
        }
        MouseArea {
            anchors.fill: parent
            preventStealing: true
            function f(mx) { return (mx - 8) / (width - 16) }
            onPressed: (e) => root.model.toneDrag(f(e.x), true)
            onPositionChanged: (e) => root.model.toneDrag(f(e.x), false)
            onReleased: root.model.release()
        }
    }

    // ---- FX screen ----
    Panel {
        id: fxPanel
        visible: root.s.fxView === true
        th: pal
        x: root.pad; y: root.pad
        width: tapPanel.width; height: tapPanel.height + root.toneH + 5
        Hdr { x: 8; y: 5; text: root.s.header || "" }
        Hdr {
            anchors.right: parent.right; anchors.rightMargin: 8; y: 5
            color: root.byp ? pal.bypass : (root.s.badgeColor || pal.text)
            text: root.s.badge || ""
        }
        readonly property real washH: Math.max(30, Math.min(38, height * 0.17))
        Rectangle {
            id: xy
            x: 8; y: root.fs * 1.8
            width: parent.width - 16; height: parent.height - fxPanel.washH - y - 14
            color: pal.track
            border.color: pal.panelLine
            radius: Math.min(pal.radius, 6)
            clip: true
            Ribbon { anchors.fill: parent; amount: 0.34 }
            Repeater {
                model: [[-0.5, "0.5x"], [0, "1x"], [0.5, "2x"]]
                Item {
                    required property var modelData
                    Rectangle { x: xy.width / 2 + modelData[0] * xy.width / 2; width: modelData[0] === 0 ? 1.4 : 1; height: xy.height; color: modelData[0] === 0 ? pal.zero : pal.grid }
                    Text {
                        x: xy.width / 2 + modelData[0] * xy.width / 2 - width / 2; y: xy.height - height - 3
                        font.pixelSize: root.fs * 0.75; font.bold: true; font.family: pal.textFamily; color: pal.label
                        text: modelData[1]
                    }
                }
            }
            Rectangle { y: xy.height / 2; width: xy.width; height: 1.4; color: pal.zero }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: 3; font.pixelSize: root.fs * 0.75; font.bold: true; color: root.byp ? pal.label : "#63e6be"; text: "▲ HPF" }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: xy.height - height - root.fs * 1.4; font.pixelSize: root.fs * 0.75; font.bold: true; color: root.byp ? pal.label : "#4dabf7"; text: "▼ LPF" }
            Text { x: 5; y: xy.height / 2 - height - 3; font.pixelSize: root.fs * 0.75; color: pal.label; text: "0.25x" }
            Text { x: xy.width - width - 5; y: xy.height / 2 - height - 3; font.pixelSize: root.fs * 0.75; color: pal.label; text: "4x" }
            readonly property real px: (root.s.padX !== undefined ? root.s.padX : 0.5) * width
            readonly property real py: (root.s.padY !== undefined ? root.s.padY : 0.5) * height
            readonly property color pc: root.byp ? pal.bypass : (root.s.padColor || pal.text)
            Rectangle { visible: root.s.padActive === true; x: xy.px; width: 1.2; height: xy.height; color: pal.grid }
            Rectangle { visible: root.s.padActive === true; y: xy.py; width: xy.width; height: 1.2; color: pal.grid }
            Polyline {
                visible: root.s.padActive === true
                anchors.fill: parent
                path: [Qt.point(xy.width / 2, xy.height / 2), Qt.point(xy.px, xy.py)]
                strokeColor: xy.pc; strokeWidth: 2.2
            }
            Handle { th: pal; r: 12; cx: xy.px; cy: xy.py; accent: xy.pc; selected: true }
            Rectangle { x: xy.px - 3; y: xy.py - 3; width: 6; height: 6; radius: 3; color: pal.onText }
            Hdr { x: 6; y: 4; text: root.s.readout || "" }
            Hdr {
                visible: root.s.snap === true
                anchors.right: parent.right; anchors.rightMargin: 6; y: 4
                color: root.byp ? pal.bypass : "#63e6be"; text: "SPRING"
            }
            MouseArea {
                anchors.fill: parent
                preventStealing: true
                onPressed: (e) => root.model.padDrag(e.x / width, e.y / height, true)
                onPositionChanged: (e) => root.model.padDrag(e.x / width, e.y / height, false)
                onReleased: root.model.release()
            }
        }
        ValueBar {
            th: pal
            x: 8; y: xy.y + xy.height + 6
            width: zbtn.x - 6 - x; height: fxPanel.washH
            value: root.s.wash || 0
            accent: root.byp ? pal.bypass : "#da77f2"
            text: root.s.washText || ""
            fontSize: root.fs
            onMoved: (f) => root.model.washDrag(f, false)
            onReleased: root.model.release()
        }
        TouchButton {
            id: zbtn
            th: pal
            x: parent.width - 8 - width; y: xy.y + xy.height + 6
            width: 42; height: fxPanel.washH
            text: "0"
            accent: root.byp ? pal.bypass : "#da77f2"
            on: root.s.washOn === true && !root.byp
            onTapped: root.model.button("z_wash_fx")
        }
    }

    // Meters IN, DK (ducking, down), OUT
    Row {
        x: tapPanel.x + tapPanel.width + 6; y: root.pad
        width: root.width - x - root.pad; height: tapPanel.height + root.toneH + 5
        spacing: 4
        Repeater {
            model: ["IN", "DK", "OUT"]
            LevelMeter {
                required property int index
                required property string modelData
                th: pal
                width: (parent.width - 8) / 3; height: parent.height
                label: modelData
                down: index === 1
                value: root.s.meters ? root.s.meters[index] : 0
                hold: root.s.holds ? root.s.holds[index] : -1
                color: root.byp ? pal.bypass : (root.s.hot && root.s.hot[index] ? pal.meterHigh : ["#4dabf7", "#ff922b", "#63e6be"][index])
            }
        }
    }

    // Buttons (the last: TRAILS, long press: bypass)
    Row {
        x: root.pad; y: root.height - root.pad - root.btnH
        width: root.width - 2 * root.pad; height: root.btnH
        spacing: 5
        readonly property real bw: (width - 5 * spacing) / 6
        readonly property var main: [
            ["mode", root.s.mode || "", root.s.modeColor || "#4dabf7", false],
            ["route", root.s.route || "", root.s.routeColor || "#63e6be", false],
            ["sync", root.s.sync ? "SYNC" : "FREE", "#63e6be", root.s.sync === true],
            ["fx", root.s.fxNonzero ? "FX *" : "FX", "#da77f2", root.s.fxNonzero === true],
            ["freeze", "FREEZE", "#74c0fc", root.s.freeze === true]]
        readonly property var fx: [
            ["fx", "MAIN", "#4dabf7", false],
            ["link", root.s.link ? "LINK" : "L ONLY", "#da77f2", root.s.link === true],
            ["snap", root.s.snap ? "SNAP 0" : "HOLD", "#63e6be", root.s.snap === true],
            ["zero", "ZERO 0", "#ffd43b", root.s.fxNonzero === true],
            ["freeze", "FREEZE", "#74c0fc", root.s.freeze === true]]
        Repeater {
            model: root.s.fxView ? parent.fx : parent.main
            TouchButton {
                required property var modelData
                th: pal
                width: parent.bw; height: parent.height
                fontSize: root.fs * 1.1
                text: modelData[1]
                accent: root.byp ? pal.bypass : modelData[2]
                on: modelData[3] && !root.byp
                onTapped: root.model.button(modelData[0])
            }
        }
        TouchButton {
            th: pal
            width: parent.bw; height: parent.height
            fontSize: root.fs * 1.1
            text: root.byp ? "BYPASS" : (root.s.trails ? "MUTE IN" : "TRAILS")
            accent: root.byp ? pal.textOff : "#ffd43b"
            on: root.byp || root.s.trails === true
            longMs: 450
            onTapped: root.model.button("trails")
            onLongPressed: root.model.toggleBypass()
        }
    }
}
