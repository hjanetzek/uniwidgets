// SPDX-License-Identifier: GPL-3.0-or-later
// A uniwidgets declaration in the Qt UI: one delegate per node of the model (uniwidgets.qt.model:
// kind, the rectangle the core solved, static props, state), from the themed components. Drags
// stay in QML (faders, knobs, XY pads, plot handles); only the resulting values go to the
// model, throttled. Multitouch: every component takes its own touch points (Touch.qml, a
// MultiPointTouchArea), so a finger can hold a fader while another taps a button. Loaded by the shim's area (TkWidgetArea.qml) like a manual port: it sets
// model and theme.
import QtQuick
import UniWidgets 1.0

Rectangle {
    id: root
    property var model: null
    property var theme: null

    PortTheme { id: pal; src: root.theme }
    color: pal.background

    function sendSize() { if (root.model && width > 0 && height > 0) root.model.setSize(width, height) }
    function sendTheme() {
        if (root.model) {
            root.model.setTheme(pal.roles, pal.fontFamily, pal.textFamily)
            root.model.setMinText(pal.minLabelPx)
        }
    }
    onWidthChanged: sendSize()
    onHeightChanged: sendSize()
    onModelChanged: { sendTheme(); sendSize() }
    onThemeChanged: sendTheme()

    function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }

    Repeater {
        model: root.model ? root.model.nodes : null
        delegate: Loader {
            id: dl
            required property string kind
            required property real nx
            required property real ny
            required property real nw
            required property real nh
            required property var props
            required property var st
            required property int nid
            x: nx; y: ny; width: nw; height: nh
            sourceComponent: ({
                section: sectionC, fader: faderC, knob: knobC, toggle: toggleC, selector: selectorC,
                tabbar: tabC, button: buttonC, pad: buttonC, native: toolC, learn: toolC, options: toolC,
                label: labelC, value: valueC, meter: meterC, plot: plotC, canvas: canvasC, displaylist: canvasC, xy: xyC,
                steps: stepsC, stepper: stepperC, momentary: momentaryC, led: ledC, encoder: encoderC,
                image: imageC
            })[kind] || null
            onLoaded: item.d = dl
            readonly property bool bound: ["fader", "knob", "toggle", "selector", "xy", "plot", "stepper", "encoder"].indexOf(kind) >= 0
            // MIDI learn / options mode: the learning frame, the binding, and taps instead of drags
            Rectangle {
                z: 2
                anchors.fill: parent
                visible: dl.st.learn === true
                color: "transparent"; radius: pal.radius
                border.color: pal.select; border.width: 3
            }
            Text {
                z: 2
                anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 3
                visible: text !== ""
                font.pixelSize: Math.max(8, Math.min(13, dl.height * 0.05)); font.family: pal.textFamily
                color: pal.select
                text: dl.st.bind || ""
            }
            Touch {
                z: 3
                anchors.fill: parent
                enabled: dl.bound && root.model !== null && root.model.tool !== ""
                onDown: root.model.press(dl.nid)
                onUp: root.model.release(dl.nid)
                onCancel: root.model.release(dl.nid)
            }
        }
    }

    Component {
        id: sectionC
        Section {
            property var d
            th: pal
            title: d ? d.props.title : ""
            readonly property string acc: d ? (d.props.accent || (d.st.sel ? "select" : "button")) : "button"
            accent: pal.c(acc)
            titleColor: !d ? pal.text : (d.props.titleRole ? pal.c(d.props.titleRole)
                        : (d.props.accent || d.st.sel ? pal.textOn(acc) : pal.textOff))
        }
    }
    Component {
        id: faderC
        Fader {
            property var d
            th: pal
            label: d ? d.props.label : ""
            available: d ? d.st.avail !== false : true
            value: d && d.st.f !== undefined ? d.st.f : 0
            text: d ? (d.st.text || "") : ""
            accent: pal.c(d ? d.props.accent : "")
            selected: d ? d.st.sel === true : false
            marks: d && d.props.marks ? d.props.marks : []
            markBg: pal.c(d && d.props.markBg ? d.props.markBg : "panel")
            uiScale: root.model ? root.model.layoutScale : 1
            onPressedDown: root.model.press(d.nid)
            onMoved: (fr) => root.model.setFraction(d.nid, fr)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: knobC
        Knob {
            property var d
            th: pal
            label: d ? d.props.label : ""
            geom: d && d.props.geom ? d.props.geom : null
            available: d ? d.st.avail !== false : true
            value: d && d.st.f !== undefined ? d.st.f : 0
            text: d ? (d.st.text || "") : ""
            accent: pal.c(d ? d.props.accent : "")
            selected: d ? d.st.sel === true : false
            onPressedDown: root.model.press(d.nid)
            onMoved: (fr) => root.model.setFraction(d.nid, fr)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: toggleC
        Rectangle {
            id: tg
            property var d
            color: "transparent"; radius: pal.frameRadius
            border.color: d && d.st.sel ? pal.frameActive : "transparent"; border.width: 2
            TouchButton {
                th: pal
                anchors.centerIn: parent
                width: parent.width - 6; height: Math.max(8, Math.min(parent.height - 6, 72))
                text: tg.d ? tg.d.props.label : ""
                accent: pal.c(tg.d ? tg.d.props.accent : "")
                offColor: pal.offColor(tg.d ? tg.d.props.accent : "")
                on: tg.d ? tg.d.st.on === true : false
                dimmed: tg.d ? tg.d.st.avail === false : false
                onPressedDown: root.model.press(tg.d.nid)
                onReleasedUp: root.model.release(tg.d.nid)
            }
        }
    }
    Component {
        id: selectorC
        Selector {
            property var d
            th: pal
            label: d ? d.props.label : ""
            options: d ? d.props.options : []
            columns: d && d.props.cols > 0 ? d.props.cols : 1
            current: d && d.st.cur !== undefined ? d.st.cur : -1
            accent: pal.c(d ? d.props.accent : "")
            selected: d ? d.st.sel === true : false
            available: d ? d.st.avail !== false : true
            onChosen: (n) => root.model.choose(d.nid, n)
        }
    }
    Component {
        id: stepperC
        Stepper {
            property var d
            th: pal
            geom: d ? d.props.geom : null
            vertical: d ? d.props.vertical === true : false
            label: d ? d.props.label : ""
            text: d ? (d.st.text || "") : ""
            accent: pal.c(d ? d.props.accent : "")
            selected: d ? d.st.sel === true : false
            available: d ? d.st.avail !== false : true
            canDec: d ? d.st.dec !== false : true
            canInc: d ? d.st.inc !== false : true
            down: d && d.st.down !== undefined ? d.st.down : -1
            onPressedPart: (i) => root.model.pressSub(d.nid, i)
            onReleasedPart: (i) => root.model.releaseSub(d.nid, i)
        }
    }
    Component {
        id: tabC
        TabBar {
            property var d
            th: pal
            accent: pal.c(d ? d.props.accent : "select")
            tabs: d ? d.props.tabs.map((t, i) => d.props.sub[i] ? t + "\n" + d.props.sub[i] : t) : []
            current: d ? d.st.cur : 0
            onTapped: (i) => { root.model.pressSub(d.nid, i); root.model.releaseSub(d.nid, i) }
        }
    }
    Component {
        id: buttonC
        TouchButton {
            property var d
            th: pal
            text: d ? d.props.label : ""
            accent: pal.c(d ? d.props.accent : "text")
            offColor: pal.offColor(d ? d.props.accent : "text")
            on: d ? d.st.on === true : false
            onPressedDown: root.model.press(d.nid)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: toolC
        TouchButton {
            property var d
            th: pal
            text: d ? d.props.label : ""
            accent: pal.host       // zynthian's own buttons (Z, learn, options): one colour
            fontSize: Math.max(pal.minLabelPx, Math.min(height * 0.3, 16))
            on: d ? d.st.on === true : false
            onPressedDown: root.model.press(d.nid)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: labelC
        Text {
            property var d
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: !d || d.props.align === "left" ? Text.AlignLeft
                                 : (d.props.align === "center" ? Text.AlignHCenter : Text.AlignRight)
            leftPadding: 2; rightPadding: 2
            fontSizeMode: Text.Fit; minimumPixelSize: pal.minLabelPx
            font.pixelSize: Math.max(pal.minLabelPx, height * (d ? d.props.size : 0.7))
            font.bold: d ? d.props.bold : true
            font.family: d && d.props.font === "text_font" && pal.textFamily ? pal.textFamily : pal.fontFamily
            textFormat: Text.StyledText
            color: pal.c(d ? d.props.role : "text")
            text: d ? d.props.spans.map(s => s[1] ? "<font color='" + pal.c(s[1]) + "'>" + root.esc(s[0]) + "</font>"
                                                   : root.esc(s[0])).join("") : ""
        }
    }
    Component {
        id: valueC
        Text {
            property var d
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.Fit; minimumPixelSize: pal.minLabelPx
            font.pixelSize: Math.max(pal.minLabelPx, height * (d ? d.props.size : 0.6))
            font.family: pal.textFamily
            color: pal.c(d ? d.props.role : "text")
            text: d ? (d.st.text || "") : ""
        }
    }
    Component {
        id: meterC
        LevelMeter {
            property var d
            th: pal
            value: d && d.st.f !== undefined ? d.st.f : 0
            color: value > 0.95 ? pal.meterHigh : pal.meterLow
            label: d ? d.props.label : ""
        }
    }
    Component {
        id: stepsC
        StepGrid {
            property var d
            th: pal
            props: d ? d.props : null
            st: d ? d.st : null
            onPressedCell: (i) => root.model.pressSub(d.nid, i)
            onReleasedCell: (i) => root.model.releaseSub(d.nid, i)
        }
    }
    Component {
        id: momentaryC
        MomentaryKey {
            property var d
            th: pal
            text: d ? (d.st.text || "") : ""
            sub: d ? (d.st.sub || "") : ""
            shape: d ? d.props.shape : "rect"
            face: pal.c(d ? d.props.face : "button")
            lightColor: pal.c(d ? (d.st.col || d.props.color) : "active")
            outline: pal.c(d ? (d.st.acc || d.props.accent) : "panel_line")
            a: d && d.st.a !== undefined ? d.st.a : 0
            glow: d ? d.st.glow === true : false
            down: d ? d.st.down === true : false
            echo: d ? d.st.echo === true : false
            latched: d ? d.st.latched === true : false
            available: d ? d.st.avail !== false : true
            onPressedDown: root.model.press(d.nid)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: ledC
        LedLight {
            property var d
            th: pal
            lightColor: pal.c(d ? d.props.color : "active")
            shape: d ? d.props.shape : "round"
            label: d ? d.props.label : ""
            a: d && d.st.a !== undefined ? d.st.a : 0
            glow: d ? d.st.glow === true : false
        }
    }
    Component {
        id: encoderC
        EncoderKnob {
            property var d
            th: pal
            label: d ? (d.st.text || "") : ""
            caption: d ? (d.st.caption || "") : ""
            angle: d && d.st.angle !== undefined ? d.st.angle : 0
            accent: pal.c(d ? d.props.accent : "")
            face: pal.c(d ? d.props.face : "button")
            selected: d ? d.st.sel === true : false
            available: d ? d.st.avail !== false : true
            detentPx: d ? d.props.detentPx * (root.model ? root.model.layoutScale : 1) : 8
            onPressedDown: root.model.press(d.nid)
            onTurned: (n) => root.model.turn(d.nid, n)
            onReleasedUp: root.model.release(d.nid)
        }
    }
    Component {
        id: imageC
        Rectangle {
            id: im
            property var d
            color: pal.c(d ? d.props.bg : "background")
            ZwImage {
                anchors.fill: parent
                model: root.model
                nid: im.d ? im.d.nid : -1
                smoothMode: im.d ? im.d.props.smooth : null
                snap: im.d ? im.d.props.snap : 0.08
            }
            Text {
                anchors.fill: parent
                visible: !(im.d && im.d.st.has) && text !== ""
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                font.pixelSize: Math.max(pal.minLabelPx, Math.min(24, parent.height * 0.08)); font.family: pal.fontFamily
                color: pal.label
                text: im.d ? im.d.props.label : ""
            }
        }
    }
    Component {
        id: canvasC
        ZwCanvas {
            id: zc
            property var d
            model: root.model
            nid: d ? d.nid : -1
            // (a canvas or display list with on_touch: its touches with coordinates, API 0.8)
            Loader {
                anchors.fill: parent
                active: zc.d !== undefined && zc.d !== null && zc.d.props.touch === true
                sourceComponent: TouchPad { model: root.model; nid: zc.d ? zc.d.nid : -1 }
            }
        }
    }
    Component {
        id: plotC
        Panel {
            id: pl
            property var d
            th: pal
            readonly property var hs: d && d.st.handles ? d.st.handles : []
            ZwCanvas { anchors.fill: parent; model: root.model; nid: pl.d ? pl.d.nid : -1 }
            Repeater {
                model: pl.hs.length
                Handle {
                    required property int index
                    th: pal
                    r: Math.max(6, Math.min(14, pl.height * 0.04))
                    cx: ma.held && ma.hi === index ? ma.lx : pl.hs[index].x
                    cy: ma.held && ma.hi === index ? ma.ly : pl.hs[index].y
                    accent: pal.c(pl.hs[index].color)
                    text: pl.hs[index].label
                    selected: ma.held && ma.hi === index
                }
            }
            Touch {
                id: ma
                anchors.fill: parent
                property int hi: -1
                property real lx: 0
                property real ly: 0
                property real sx: -1
                property real sy: -1
                function send() { if (hi >= 0 && (lx !== sx || ly !== sy)) { sx = lx; sy = ly; root.model.dragHandle(pl.d.nid, hi, lx, ly) } }
                onDown: (px, py) => {
                    hi = -1
                    var best = Math.pow(28 * Math.max(0.5, pl.height / 300), 2)
                    for (var i = 0; i < pl.hs.length; i++) {
                        var dd = Math.pow(pl.hs[i].x - px, 2) + Math.pow(pl.hs[i].y - py, 2)
                        if (dd <= best) { best = dd; hi = i }
                    }
                    lx = px; ly = py; sx = -1; sy = -1
                    if (hi >= 0) { root.model.pressSub(pl.d.nid, hi); send() }
                    else root.model.press(pl.d.nid)
                }
                onMove: (px, py) => {
                    lx = Math.max(0, Math.min(width, px)); ly = Math.max(0, Math.min(height, py))
                    if (!throttle.running) { send(); throttle.start() }
                }
                function end() { throttle.stop(); send(); root.model.releaseSub(pl.d.nid, hi) }
                onUp: end()
                onCancel: end()
                Timer { id: throttle; interval: 40; onTriggered: if (ma.held) { ma.send(); restart() } }
            }
        }
    }
    Component {
        id: xyC
        Panel {
            id: xy
            property var d
            th: pal
            readonly property real fx: ma2.held ? ma2.fx : (d ? d.st.fx : 0.5)
            readonly property real fy: ma2.held ? ma2.fy : (d ? d.st.fy : 0.5)
            Rectangle { x: 0; width: parent.width; height: 1; y: parent.height * (1 - xy.fy); color: pal.grid }
            Rectangle { y: 0; height: parent.height; width: 1; x: parent.width * xy.fx; color: pal.grid }
            Text {
                x: 4; y: 4; color: pal.label; font.family: pal.textFamily
                font.pixelSize: Math.max(9, parent.height * 0.05); text: xy.d ? xy.d.props.label : ""
            }
            Handle {
                th: pal
                r: Math.max(6, Math.min(16, xy.height * 0.04))
                cx: xy.width * xy.fx; cy: xy.height * (1 - xy.fy)
                accent: pal.c(xy.d ? xy.d.props.accent : "")
                selected: ma2.held
            }
            Touch {
                id: ma2
                anchors.fill: parent
                property real fx: 0.5
                property real fy: 0.5
                property string sent: ""
                function upd(px, py) { fx = Math.max(0, Math.min(1, px / width)); fy = Math.max(0, Math.min(1, 1 - py / height)) }
                function send() { var k = fx + "," + fy; if (k !== sent) { sent = k; root.model.setXY(xy.d.nid, fx, fy) } }
                onDown: (px, py) => { upd(px, py); sent = ""; root.model.press(xy.d.nid); send() }
                onMove: (px, py) => { upd(px, py); if (!throttle2.running) { send(); throttle2.start() } }
                onUp: { throttle2.stop(); send(); root.model.release(xy.d.nid) }
                onCancel: { throttle2.stop(); send(); root.model.release(xy.d.nid) }
                Timer { id: throttle2; interval: 40; onTriggered: if (ma2.held) { ma2.send(); restart() } }
            }
        }
    }
}
