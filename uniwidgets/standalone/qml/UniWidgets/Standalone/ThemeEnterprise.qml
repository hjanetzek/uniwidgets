// SPDX-License-Identifier: GPL-3.0-or-later
// The zynthian-ui theme enterprise (LCARS-style pill keys; fonts Antonio, a fallback where it isn't installed).
// The tokens PortTheme.qml reads, with the values of zynthian-ui's
// Qt themes (zynqt/qml ThemeBase.qml, Theme.qml, +classic/, +enterprise/; GPL-3.0-or-later, as
// zynthian). Generated from them; a plain object to pass as WidgetPage's theme.
import QtQuick

QtObject {
    property color alert: "#cf6660"
    property color background: "#000000"
    property color buttonOn: "#ffb366"
    property bool caps: true
    property var controlGridColors: ["#fe972c", "#bbc6cb", "#8e6790", "#7e5edb", "#e5af46", "#b08bb2"]
    property color disabled: "#5b5866"
    property color divider: "#5b5866"
    property color flagPlay: "#99ccff"
    property color flagRecord: "#cf6660"
    property string fontFamily: "Antonio"
    property color frameActive: "#bbc6cb"
    property real minLabelPx: 10
    property color mute: "#cf6660"
    property color paletteBackground: "#16151b"
    property color paletteBlue: "#529dec"
    property color paletteGreen: "#03a598"
    property color paletteOrange: "#f49500"
    property color palettePurple: "#c44795"
    property color paletteRed: "#f45c51"
    property color paletteWhite: "#fe972c"
    property color panel: "#16151b"
    property color panelHighlight: "#000000"
    property real panelRadius: 14
    property bool pillButtons: true
    property real radius: 0
    property color select: "#bbc6cb"
    property color selectText: "#000000"
    property color solo: "#7e5edb"
    property color text: "#fe972c"
    property color textBypassed: "#5b5866"
    property string textFamily: "Antonio"
    property color textOff: "#9aa4a9"
    property color valueText: "#d9e0e3"
    property color warning: "#e5af46"
    property color widgetBackground: "#0d0c10"
    property color widgetBar: "#7e5edb"
    property color widgetFill: "#40fe972c"
    property color widgetGrid: "#24222c"
    property color widgetLine: "#fe972c"
    property color widgetMeterHigh: "#cf6660"
    property color widgetMeterLow: "#99ccff"
    property color widgetZero: "#5b5866"
}
