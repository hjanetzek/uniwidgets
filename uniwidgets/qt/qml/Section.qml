// A titled section: an accent band with the title, the content below (default property);
// thin dividers between sections are the caller's. GPL-3.0-or-later.
import QtQuick

Rectangle {
    id: sec
    property var th
    property string title: ""
    property color accent: th.select
    property color titleColor: th.selectText
    property real bandHeight: Math.max(18, Math.min(32, height * 0.07))
    default property alias content: body.data
    color: th.panel
    radius: th.panelRadius
    Rectangle {
        id: band
        x: 3; width: parent.width - 6; height: sec.bandHeight
        radius: sec.th.pill ? height / 2 : sec.th.radius
        color: sec.accent
        Text {
            anchors.fill: parent
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: sec.th.minLabelPx
            font.pixelSize: sec.bandHeight * 0.55; font.bold: true; font.family: sec.th.fontFamily
            font.capitalization: sec.th.caps ? Font.AllUppercase : Font.MixedCase
            color: sec.titleColor
            text: sec.title
        }
    }
    Item {
        id: body
        x: 0; y: band.height + 4
        width: parent.width; height: parent.height - y - 4
    }
}
