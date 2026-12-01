// SPDX-License-Identifier: GPL-3.0-or-later
// A zynwidgets declaration ready to embed in any PySide6 QML scene: DeclView with a theme and its
// own tick. controller: a zynwidgets.standalone.WidgetController (one per plugin instance; several
// pages per scene are fine). theme: "tk" (default), "classic", "enterprise", or any object with
// zynthian-ui Theme tokens. The page ticks the controller every `interval` ms while visible.
import QtQuick
import "../../../../qt/qml"

Item {
    id: page
    property var controller: null
    property var theme: "tk"
    property int interval: 50
    property bool running: visible

    ThemeTk { id: tkTheme }
    ThemeClassic { id: classicTheme }
    ThemeEnterprise { id: enterpriseTheme }
    readonly property var themeObject: typeof theme === "string"
        ? ({ tk: tkTheme, classic: classicTheme, enterprise: enterpriseTheme })[theme] || tkTheme
        : (theme || tkTheme)

    DeclView {
        id: view
        anchors.fill: parent
        theme: page.themeObject
        model: page.controller ? page.controller.declModel : null
    }

    Timer {
        interval: page.interval
        repeat: true
        running: page.running && page.controller !== null
        onTriggered: page.controller.refresh()
    }
}
