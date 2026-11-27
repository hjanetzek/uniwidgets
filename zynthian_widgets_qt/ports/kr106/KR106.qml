// SPDX-License-Identifier: GPL-3.0-or-later
// Ultramaster KR-106: a manual QML port of Nicola Sulas' (Nicolaz71) widget (zynthian-widgets,
// GPL-3.0-or-later), built only from the generic themed components (Section, Fader,
// TouchButton, Selector, TabBar): the theme styles it; the layout follows the original's
// pages and sections. Model: model.py.
import QtQuick
import "../components"

Rectangle {
    id: root
    property var model: null
    property var theme: null
    readonly property var s: model ? model.state : ({})
    readonly property var vals: s.values || ({})
    readonly property var group: s.group || []

    PortTheme { id: pal; src: root.theme }
    color: pal.background

    function bandColor(b) { return b === "red" ? pal.select : b === "blue" ? pal.bar : pal.textOff }
    function bandText(b) { return b === "white" ? pal.background : pal.selectText }
    function v(idx) { return root.vals[String(idx)] || ({}) }

    readonly property real headH: Math.max(30, height * 0.085)
    readonly property real m: Math.max(4, width * 0.006)

    // Header: name, Z (the native controller pages), page tabs
    Item {
        id: head
        x: root.m; y: root.m
        width: root.width - 2 * root.m; height: root.headH
        Text {
            width: parent.width * 0.42; height: parent.height
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.Fit; minimumPixelSize: 8
            font.pixelSize: parent.height * 0.7; font.bold: true; font.family: pal.fontFamily
            textFormat: Text.StyledText
            color: pal.text
            text: "ULTRAMASTER <font color='" + pal.select + "'>KR-106</font>"
        }
        TouchButton {
            id: zbtn
            th: pal
            x: parent.width * 0.44; width: parent.height * 1.2; height: parent.height
            text: "Z"
            onTapped: root.model.native()
        }
        TabBar {
            th: pal
            x: zbtn.x + zbtn.width + root.m; width: parent.width - x; height: parent.height
            tabs: root.model ? root.model.pages : []
            current: root.s.page || 0
            onTapped: (i) => root.model.setPage(i)
        }
    }

    // The page: its sections side by side
    Row {
        id: page
        x: root.m; y: head.y + head.height + root.m
        width: root.width - 2 * root.m; height: root.height - y - root.m
        spacing: 2
        Repeater {
            model: root.model ? root.model.layout : []
            Section {
                id: sec
                required property var modelData
                th: pal
                width: (page.width - page.spacing * ((root.model ? root.model.layout.length : 1) - 1)) * modelData.weight
                height: page.height
                title: modelData.title
                accent: root.bandColor(modelData.band)
                titleColor: root.bandText(modelData.band)
                readonly property var sliders: modelData.sliders
                readonly property var switches: modelData.switches
                readonly property real sliderH: switches.length === 0 ? 1 : (switches.length > 4 ? 0.5 : 0.62)
                readonly property int swCols: sliders.length > 0
                    ? (switches.length > 4 ? Math.ceil(switches.length / 2) : Math.max(1, switches.length))
                    : (width > 260 ? Math.min(3, switches.length) : (width > 145 ? Math.min(2, switches.length) : 1))
                readonly property int swRows: Math.max(1, Math.ceil(switches.length / Math.max(1, swCols)))

                Row {
                    id: faders
                    visible: sec.sliders.length > 0
                    x: 4; width: parent.width - 8
                    height: sec.sliders.length > 0 ? parent.height * sec.sliderH : 0
                    Repeater {
                        model: sec.sliders
                        Fader {
                            required property var modelData
                            th: pal
                            width: faders.width / sec.sliders.length; height: faders.height
                            label: modelData.label
                            available: modelData.present
                            value: root.v(modelData.idx).f !== undefined ? root.v(modelData.idx).f : 0
                            text: root.v(modelData.idx).text || ""
                            accent: sec.accent
                            selected: root.group.indexOf(modelData.idx) >= 0
                            onMoved: (fr) => root.model.setFraction(modelData.idx, fr)
                        }
                    }
                }
                Grid {
                    id: sw
                    x: 4; y: faders.height + (faders.height > 0 ? 4 : 0)
                    width: parent.width - 8; height: parent.height - y
                    columns: sec.swCols
                    spacing: 4
                    readonly property real cw: (width - (columns - 1) * spacing) / columns
                    readonly property real ch: Math.min(height, (height - (sec.swRows - 1) * spacing) / sec.swRows)
                    Repeater {
                        model: sec.switches
                        Item {
                            id: cell
                            required property var modelData
                            width: sw.cw; height: sw.ch
                            readonly property bool sel: root.group.indexOf(modelData.idx) >= 0
                            Rectangle {
                                visible: modelData.kind === "toggle"
                                anchors.fill: parent; color: "transparent"; radius: pal.radius
                                border.color: cell.sel ? pal.frameActive : "transparent"; border.width: 2
                                TouchButton {
                                    th: pal
                                    anchors.centerIn: parent
                                    width: parent.width - 6
                                    height: Math.min(parent.height - 6, 72)
                                    text: cell.modelData.label
                                    accent: sec.accent
                                    on: root.v(cell.modelData.idx).on === true
                                    dimmed: !cell.modelData.present
                                    onTapped: root.model.toggleControl(cell.modelData.idx)
                                }
                            }
                            Selector {
                                visible: modelData.kind === "select"
                                anchors.fill: parent
                                th: pal
                                label: cell.modelData.label
                                options: cell.modelData.options || []
                                current: root.v(cell.modelData.idx).sel !== undefined ? root.v(cell.modelData.idx).sel : -1
                                accent: sec.accent
                                selected: cell.sel
                                available: cell.modelData.present
                                onChosen: (n) => root.model.choose(cell.modelData.idx, n)
                            }
                        }
                    }
                }
            }
        }
    }
}
