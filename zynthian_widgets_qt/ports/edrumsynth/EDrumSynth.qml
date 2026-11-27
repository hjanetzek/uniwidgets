// SPDX-License-Identifier: GPL-3.0-only
// eDrumSynth (mdt-lv2's LXR drum engine): a drum-machine view built only from the generic
// themed components (TabBar, TouchButton, Fader, Selector, Section). Header: name, Z (the
// native controller pages), the pages, MIDI mode and LXR CC; the voice strip (tap a voice to
// select it, its pad below auditions it); the selected voice's (or the global) sections.
// Model: model.py.
import QtQuick
import "../components"

Rectangle {
    id: root
    property var model: null
    property var theme: null
    readonly property var s: model ? model.state : ({})
    readonly property var vals: s.values || ({})
    readonly property var engines: s.engines || []

    PortTheme { id: pal; src: root.theme }
    color: pal.background

    function v(sym) { return root.vals[sym] || ({}) }

    readonly property real m: Math.max(4, width * 0.006)
    readonly property real headH: Math.max(30, height * 0.085)
    readonly property real stripH: Math.max(64, height * 0.2)

    // Header
    Item {
        id: head
        x: root.m; y: root.m
        width: root.width - 2 * root.m; height: root.headH
        Text {
            id: title
            width: parent.width * 0.2; height: parent.height
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.Fit; minimumPixelSize: 8
            font.pixelSize: parent.height * 0.7; font.bold: true; font.family: pal.fontFamily
            textFormat: Text.StyledText
            color: pal.text
            text: "e<font color='" + pal.select + "'>DRUM</font>SYNTH"
        }
        TouchButton {
            id: zbtn
            th: pal
            x: title.width + root.m; width: parent.height * 1.2; height: parent.height
            text: "Z"
            onTapped: root.model.native()
        }
        TabBar {
            id: tabs
            th: pal
            x: zbtn.x + zbtn.width + root.m; width: parent.width * 0.42; height: parent.height
            tabs: root.model ? root.model.pages : []
            current: root.s.page || 0
            onTapped: (i) => root.model.setPage(i)
        }
        TabBar {
            id: mode
            th: pal
            accent: pal.bar
            x: tabs.x + tabs.width + 2 * root.m; width: parent.width * 0.16; height: parent.height
            tabs: ["KIT", "MULTI"]
            current: root.s.midiMode || 0
            onTapped: (i) => root.model.setMidiMode(i)
        }
        TouchButton {
            th: pal
            accent: pal.bar
            x: mode.x + mode.width + root.m; width: parent.width - x; height: parent.height
            text: "LXR CC"
            on: root.s.lxrCc === true
            onTapped: root.model.toggleLxrCc()
        }
    }

    // The voice strip: select (top) and audition pads (bottom)
    Row {
        id: strip
        x: root.m; y: head.y + head.height + root.m
        width: root.width - 2 * root.m; height: root.stripH
        spacing: root.m
        Repeater {
            model: root.model ? root.model.voices : []
            Item {
                id: vc
                required property var modelData
                required property int index
                width: (strip.width - 5 * strip.spacing) / 6; height: strip.height
                TouchButton {
                    th: pal
                    width: parent.width; height: parent.height * 0.55
                    fontSize: Math.max(10, Math.min(height * 0.3, 20))
                    text: vc.modelData.label + (root.engines[vc.index] && root.engines[vc.index] !== vc.modelData.engine ? "\n" + root.engines[vc.index] : "")
                    on: root.s.voice === vc.index && root.s.page !== 2
                    onPressedDown: root.model.setVoice(vc.index)
                }
                Row {
                    y: parent.height * 0.55 + 4
                    width: parent.width; height: parent.height * 0.45 - 4
                    spacing: 4
                    Repeater {
                        model: vc.modelData.pads
                        TouchButton {
                            required property var modelData
                            th: pal
                            accent: pal.meterLow
                            width: (vc.width - (vc.modelData.pads.length - 1) * 4) / vc.modelData.pads.length
                            height: parent.height
                            text: modelData.label
                            onPressedDown: root.model.pad(modelData.note, true)
                            onReleasedUp: root.model.pad(modelData.note, false)
                        }
                    }
                }
            }
        }
    }

    // The page: its sections (= encoder groups) side by side
    Row {
        id: page
        x: root.m; y: strip.y + strip.height + root.m
        width: root.width - 2 * root.m; height: root.height - y - root.m
        spacing: 2
        Repeater {
            model: root.model ? root.model.layout : []
            Section {
                id: sec
                required property var modelData
                required property int index
                th: pal
                readonly property int n: root.model ? root.model.layout.length : 1
                width: (page.width - page.spacing * (n - 1)) / n
                height: page.height
                title: modelData.title
                readonly property bool sel: root.s.group === index
                accent: sel ? pal.select : pal.button
                titleColor: sel ? pal.selectText : pal.textOff
                readonly property var sliders: modelData.sliders
                readonly property var switches: modelData.switches

                Row {
                    id: faders
                    visible: sec.sliders.length > 0
                    x: 4; width: parent.width - 8
                    height: sec.sliders.length > 0 ? parent.height * (sec.switches.length ? 0.66 : 1) : 0
                    Repeater {
                        model: sec.sliders
                        Fader {
                            required property var modelData
                            th: pal
                            width: faders.width / sec.sliders.length; height: faders.height
                            label: modelData.label
                            value: root.v(modelData.sym).f !== undefined ? root.v(modelData.sym).f : 0
                            text: root.v(modelData.sym).text || ""
                            accent: pal.select
                            selected: sec.sel
                            onMoved: (fr) => root.model.setFraction(modelData.sym, fr)
                        }
                    }
                }
                Row {
                    id: sw
                    x: 4; y: faders.height + (faders.height > 0 ? 4 : 0)
                    width: parent.width - 8; height: parent.height - y
                    spacing: 4
                    Repeater {
                        model: sec.switches
                        Item {
                            id: cell
                            required property var modelData
                            width: (sw.width - (sec.switches.length - 1) * sw.spacing) / sec.switches.length
                            height: sw.height
                            TouchButton {
                                visible: cell.modelData.kind === "toggle"
                                th: pal
                                anchors.centerIn: parent
                                width: parent.width - 4; height: Math.min(parent.height - 4, 56)
                                text: cell.modelData.label
                                accent: pal.select
                                on: root.v(cell.modelData.sym).on === true
                                onTapped: root.model.toggleControl(cell.modelData.sym)
                            }
                            Selector {
                                visible: cell.modelData.kind === "select"
                                anchors.fill: parent
                                th: pal
                                label: cell.modelData.label
                                options: cell.modelData.options || []
                                columns: Math.min(2, options.length)
                                current: root.v(cell.modelData.sym).sel !== undefined ? root.v(cell.modelData.sym).sel : -1
                                accent: pal.select
                                selected: sec.sel
                                onChosen: (n) => root.model.choose(cell.modelData.sym, n)
                            }
                        }
                    }
                }
            }
        }
    }
}
