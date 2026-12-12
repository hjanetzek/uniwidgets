// A momentary key or button (zw.Momentary): held while a finger is on it (each finger its own:
// Touch.qml), its light (a = 0..1 over the off colour, glow when lit) tinting the cap ("rect",
// "round") or a bar inside a key's capsule ("pill"). Pressed (a finger, a latch, or held by
// something else: echo) draws a bright frame; latched an amber one. GPL-3.0-or-later.
import QtQuick

Item {
    id: m
    property var th
    property string text: ""
    property string sub: ""
    property string shape: "rect"
    property color face: th.button
    property color lightColor: th.active
    property color outline: th.panelLine
    property real a: 0
    property bool glow: false
    property bool down: false
    property bool echo: false
    property bool latched: false
    property bool available: true
    signal pressedDown()
    signal releasedUp()

    readonly property bool pill: shape === "pill"
    readonly property real rad: shape === "round" ? Math.min(width, height) / 2 : (pill ? Math.min(width, height) / 2 : Math.max(2, Math.min(width, height) * 0.1))
    readonly property bool pressedLook: down || echo || touch.held
    // the cap: tinted by the light (rect, round); a key's capsule keeps its face and lights a bar
    readonly property color cap: pill ? face : Qt.tint(face, Qt.rgba(lightColor.r, lightColor.g, lightColor.b, a))
    readonly property real lum: 0.3 * cap.r + 0.59 * cap.g + 0.11 * cap.b

    // glow behind a lit light
    Rectangle {
        visible: m.glow && !m.pill
        anchors.centerIn: cap
        width: cap.width + Math.max(4, m.height * 0.14); height: cap.height + Math.max(4, m.height * 0.14)
        radius: m.rad + Math.max(2, m.height * 0.07)
        color: m.lightColor; opacity: 0.35
    }
    Rectangle {
        id: cap
        anchors.fill: parent
        anchors.margins: m.pressedLook ? Math.max(1, m.height * 0.02) : 0
        radius: m.rad
        color: m.pressedLook ? Qt.darker(m.cap, 1.15) : m.cap
        border.color: m.latched ? m.th.warning : (m.pressedLook ? m.th.frameActive : m.outline)
        border.width: m.latched || m.pressedLook ? Math.max(2, m.height * 0.05) : 1
        opacity: m.available ? 1 : 0.5
        // a key's light: a bar in its upper part, with its glow
        Rectangle {
            visible: m.pill
            x: parent.width * 0.28; width: parent.width * 0.44
            y: parent.height * 0.12; height: parent.height * 0.22
            radius: width / 2
            color: Qt.tint(m.th.background, Qt.rgba(m.lightColor.r, m.lightColor.g, m.lightColor.b, Math.max(0.08, m.a)))
            border.color: m.glow ? m.lightColor : "transparent"; border.width: m.glow ? 2 : 0
        }
    }
    Text {
        anchors.left: parent.left; anchors.right: parent.right
        anchors.margins: 2
        y: m.pill ? parent.height * 0.42 : (m.sub ? parent.height * 0.08 : 0)
        height: m.pill ? parent.height * 0.5 : (m.sub ? parent.height * 0.55 : parent.height)
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.Fit; minimumPixelSize: Math.max(6, m.th.minLabelPx)
        font.pixelSize: Math.max(m.th.minLabelPx, Math.min(height * 0.7, m.width * 0.34, 22))
        font.bold: true; font.family: m.th.fontFamily
        color: !m.pill && m.lum > 0.42 ? "#111111" : m.th.text
        text: m.text
    }
    Text {
        visible: m.sub !== "" && !m.pill
        anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 2
        y: parent.height * 0.62; height: parent.height * 0.32
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.Fit; minimumPixelSize: Math.max(6, m.th.minLabelPx)
        font.pixelSize: Math.max(m.th.minLabelPx, height * 0.8)
        font.family: m.th.textFamily
        color: m.lum > 0.42 ? "#2a2a2a" : Qt.darker(m.th.textOff, 1.3)
        text: m.sub
    }
    Touch {
        id: touch
        anchors.fill: parent
        onDown: m.pressedDown()
        onUp: m.releasedUp()
        onCancel: m.releasedUp()
    }
}
