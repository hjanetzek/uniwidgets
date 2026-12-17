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
    // The smallest label (px): text shrunk to fit stops here (enterprise 10, else 7)
    readonly property real minLabelPx: v("minLabelPx", 7)
    // The radius of an outline around a control or group (pill themes: rounded, as their plates)
    readonly property real frameRadius: pill ? Math.max(radius, 8) : radius

    // Semantic colours (docs/api.md, Roles): what a control means, mapped per theme
    readonly property color value: v("valueText", text)                // values (pale in enterprise)
    readonly property color host: v("widgetHost", text)                // zynthian's own buttons: Z, learn, options
    readonly property color mute: v("mute", "#cc0000")
    readonly property color solo: v("solo", "#d0d000")
    readonly property color active: v("buttonOn", "#206030")           // lit / engaged
    readonly property color warning: v("warning", "#ff9000")
    readonly property color alert: v("alert", "#ff0000")
    readonly property color play: v("flagPlay", "#00c000")
    readonly property color record: v("flagRecord", "#b00000")
    // group_1 .. group_6: the theme's section colours (chain control's grid), wrapping
    readonly property var groups: {
        const g = v("controlGridColors", ["#5a9ef0", "#f49500", "#03a598", "#c44795", "#f45c51"])
        const out = []
        for (let i = 0; i < 6; i++)
            out.push(g.length ? g[i % g.length] : select)
        return out
    }

    // The Electra's named colours (palette roles, API 0.9): zynthian-ui's Theme.palette* tokens
    // (ThemeBase.qml; a theme's overrides, e.g. tk's Tk colours or Slate's, apply), else the
    // Electra's own colours, white the theme's text, the background its panel (a Grid cell's)
    readonly property color paletteWhite: v("paletteWhite", text)
    readonly property color paletteRed: v("paletteRed", "#f45c51")
    readonly property color paletteOrange: v("paletteOrange", "#f49500")
    readonly property color paletteBlue: v("paletteBlue", "#529dec")
    readonly property color paletteGreen: v("paletteGreen", "#03a598")
    readonly property color palettePurple: v("palettePurple", "#c44795")
    readonly property color paletteBackground: v("paletteBackground", button)

    // uniwidgets roles (snake_case, as declarations name them) -> the tokens above; "#rrggbb" as is
    readonly property var roles: ({
        background: background, panel: panel, panel_line: panelLine, text: text, text_off: textOff,
        label: label, accent: select, select: select, select_text: selectText, frame_active: frameActive,
        button: button, button_text: buttonText, on_text: onText, line: line, fill: fill, bar: bar,
        grid: grid, zero: zero, meter_low: meterLow, meter_high: meterHigh, bypass: bypass, track: track,
        divider: divider, value: value, host: host, mute: mute, solo: solo, active: active, warning: warning,
        alert: alert, play: play, record: record, group_1: groups[0], group_2: groups[1],
        group_3: groups[2], group_4: groups[3], group_5: groups[4], group_6: groups[5],
        palette_white: paletteWhite, palette_red: paletteRed, palette_orange: paletteOrange,
        palette_blue: paletteBlue, palette_green: paletteGreen, palette_purple: palettePurple,
        palette_background: paletteBackground })
    // The state roles: a switch in one is neutral (text_off) while off, filled when on
    readonly property var stateRoles: ["mute", "solo", "active", "warning", "alert", "play", "record"]
    function offColor(x) { return stateRoles.indexOf(String(x)) >= 0 ? textOff : c(x) }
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
