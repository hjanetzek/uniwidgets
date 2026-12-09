// A third-party zynthian widget (Tk code on the shim) on chain control: loaded by zynthian-ui's
// ChainControlScreen.qml into a Loader over the control subscreen, which tells it where to go
// (Loader properties): contentWidth, areaY, areaHeight (the placement: overlay = the whole
// content area, lowerHalf / lowerThird = that part of it), tkShown, barColor, textColor,
// fontFamily, theme (zynthian-ui's Theme singleton; may be missing in older hooks),
// hostViewSwitch (true: the host has its own widget / controllers switch, its top bar's view
// button in the daw layout; missing in older hosts). A bar above the widget names it and
// collapses it; collapsed, a bar at the bottom brings it back; neither with hostViewSwitch (the
// widget gets the bar's height). The canvas gets the touches below the bar (press, drag, release). A manual
// port (view.port, view.portUrl: zynwidgets/ports) replaces the canvas: its QML gets
// the model and the theme and takes its own touches.
import QtQuick
import QtQuick.Window
import ZynWidgets 1.0

Item {
    id: root
    property var view: null
    readonly property var area: parent
    // the host switches widget / controllers itself (its top bar): no bars of our own
    readonly property bool hostSwitch: root.area.hostViewSwitch === true
    readonly property int barHeight: hostSwitch ? 0 : 24
    readonly property bool active: view !== null && view.active
    onViewChanged: if (view) { view.setArea(canvas.width, canvas.height); view.setWindow(root.Window.window) }

    Rectangle {
        id: frame
        x: 0
        y: root.area.areaY
        width: root.area.contentWidth
        height: root.area.areaHeight
        visible: root.active && root.area.tkShown
        color: "#000000"

        // Under everything in the frame: takes the touches (all fingers) and clicks that hit no
        // control, e.g. the gaps between a declaration's components. Else they fall through to
        // the control screen below (the page list: a tap changes the page; the controller grid:
        // a drag moves the controller under the gap, not the widget's)
        MultiPointTouchArea {
            anchors.fill: parent
            maximumTouchPoints: 10
            mouseEnabled: true
        }

        Rectangle {
            id: bar
            visible: !root.hostSwitch
            width: parent.width
            height: root.barHeight
            color: root.area.barColor
            Text {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: root.barHeight + 8
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                color: root.area.textColor
                font.family: root.area.fontFamily
                font.pixelSize: 13
                text: root.view ? root.view.title : ""
            }
            Text {
                anchors.right: parent.right
                width: root.barHeight + 8
                height: parent.height
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                color: root.area.textColor
                font.pixelSize: 16
                text: "▾"
            }
            TapHandler { onTapped: root.view.toggleCollapsed() }
        }

        Loader {
            id: port
            x: 0
            y: bar.height
            width: parent.width
            height: parent.height - bar.height
            active: root.view !== null && root.view.port !== null
            source: active ? root.view.portUrl : ""
            onLoaded: {
                item.theme = Qt.binding(() => root.area.theme !== undefined ? root.area.theme : null)
                item.model = Qt.binding(() => root.view ? root.view.port : null)
            }
        }

        TkCanvas {
            id: canvas
            visible: !port.active
            x: 0
            y: bar.height
            width: parent.width
            height: parent.height - bar.height
            view: root.view
            onWidthChanged: if (root.view) root.view.setArea(width, height)
            onHeightChanged: if (root.view) root.view.setArea(width, height)
            Component.onCompleted: if (root.view) root.view.setArea(width, height)
        }
        MouseArea {
            anchors.fill: canvas
            enabled: !port.active
            preventStealing: true
            onPressed: (mouse) => root.view.press(mouse.x, mouse.y)
            onPositionChanged: (mouse) => root.view.move(mouse.x, mouse.y)
            onReleased: (mouse) => root.view.release(mouse.x, mouse.y)
        }
    }

    // Collapsed: a bar at the bottom of the content area brings it back
    Rectangle {
        visible: root.active && root.view.collapsed && !root.hostSwitch
        x: 0
        y: root.area.height - height
        width: root.area.contentWidth
        height: root.barHeight
        color: root.area.barColor
        Text {
            anchors.fill: parent
            anchors.leftMargin: 8
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            color: root.area.textColor
            font.family: root.area.fontFamily
            font.pixelSize: 13
            text: "▴ " + (root.view ? root.view.title : "")
        }
        TapHandler { onTapped: root.view.toggleCollapsed() }
    }
}
