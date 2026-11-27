// The theme tokens a port uses, from zynthian-ui's Theme (src; null: the tk theme's defaults), so
// the ports follow the theme (tk, classic, galactica, enterprise ...). Plugin-specific accents
// (mode and band colours) stay in the ports: they carry meaning. GPL-3.0-or-later.
import QtQuick

QtObject {
    property var src: null
    function v(name, fallback) { return src && src[name] !== undefined ? src[name] : fallback }

    readonly property color background: v("background", "#000000")
    readonly property color panel: v("widgetBackground", "#101418")
    readonly property color panelLine: v("panelHighlight", "#2a323d")
    readonly property color grid: v("widgetGrid", "#2e4a2e")
    readonly property color zero: v("widgetZero", "#808080")
    readonly property color line: v("widgetLine", "#5a9ef0")          // the main curve
    readonly property color fill: v("widgetFill", "#203a58")          // under it
    readonly property color bar: v("widgetBar", "#3a78c0")            // spectrum
    readonly property color label: v("disabled", "#808080")           // small, dim text
    readonly property color text: v("text", "#ffffff")
    readonly property color textOff: v("textOff", "#e0e0e0")
    readonly property color button: v("panel", "#3a424d")
    readonly property color buttonText: v("textOff", "#e0e0e0")
    readonly property color onText: v("background", "#000000")        // text on a lit button
    readonly property color meterLow: v("widgetMeterLow", "#40b040")
    readonly property color meterHigh: v("widgetMeterHigh", "#e04040")
    readonly property color track: Qt.tint(panel, "#1effffff")        // empty meter / slider
    readonly property color select: v("select", "#ff0000")           // the selected item
    readonly property color selectText: v("selectText", "#ffffff")
    readonly property color frameActive: v("frameActive", "#ffffff")  // the active group's frame
    readonly property color divider: v("divider", "#666666")
    readonly property real panelRadius: v("panelRadius", 0)
    readonly property color bypass: v("textBypassed", "#b0b0b0")
    readonly property real radius: v("radius", 3)
    readonly property bool pill: v("pillButtons", false)
    readonly property string fontFamily: v("fontFamily", "Audiowide")
    readonly property string textFamily: v("textFamily", "")
    readonly property bool caps: v("caps", false)

    // zynwidgets roles (snake_case, as declarations name them) -> the tokens above; "#rrggbb" as is
    readonly property var roles: ({
        background: background, panel: panel, panel_line: panelLine, text: text, text_off: textOff,
        label: label, accent: select, select: select, select_text: selectText, frame_active: frameActive,
        button: button, button_text: buttonText, on_text: onText, line: line, fill: fill, bar: bar,
        grid: grid, zero: zero, meter_low: meterLow, meter_high: meterHigh, bypass: bypass, track: track,
        divider: divider })
    function c(x) {
        if (!x) return text
        if (String(x)[0] === "#") return x
        return roles[x] !== undefined ? roles[x] : text
    }
    // black or white text on a fill (the same threshold as the Tk backend)
    function textOn(x) {
        var q = Qt.color(c(x))
        return 0.299 * q.r + 0.587 * q.g + 0.114 * q.b > 0.588 ? "#000000" : "#ffffff"
    }
}
