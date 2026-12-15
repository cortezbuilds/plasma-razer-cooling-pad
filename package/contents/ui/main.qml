pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.plasma.plasma5support as Support

PlasmoidItem {
    id: root
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool panel: vertical || Plasmoid.formFactor === PlasmaCore.Types.Horizontal
    readonly property bool detailed: !panel || expanded
    preferredRepresentation: panel ? compactRepresentation : fullRepresentation

    // Only the local, shell-quoted package path and constant subcommands are executable.
    readonly property string script: decodeURIComponent(Qt.resolvedUrl("../code/pad.py").toString().slice(7))
    readonly property string command: "/usr/bin/python3 -I -B '" + script.replace(/'/g, "'\\''") + "' "
    property var report: ({ ok: false, checked: Date.now(), reason: qsTr("Reading CoolerControl…") })
    property double now: Date.now()
    property string actionError: ""
    property bool busy: false
    readonly property bool stale: Math.abs(now - report.checked) > 35000
    readonly property var view: stale ? ({ok: false, reason: qsTr("Updates stopped. Check Python and plasma5support.")}) : report
    readonly property string title: view.ok ? qsTr("%1 RPM target").arg(view.rpm) : qsTr("Razer Cooling Pad")
    toolTipMainText: title
    toolTipSubText: view.reason || ""
    toolTipTextFormat: Text.PlainText

    function decode(data) {
        try {
            const result = JSON.parse(data.stdout || "")
            if (typeof result.ok === "boolean" && result.checked) return result
        } catch (error) {}
        return {ok:false, checked: Date.now(), reason: qsTr("The helper did not respond. Check the applet installation.")}
    }
    Timer {
        interval: 3000
        repeat: true
        running: true
        onTriggered: root.now = Date.now()
    }
    Support.DataSource {
        engine: "executable"
        connectedSources: [root.command + (root.detailed ? "status --history --json" : "status --json")]
        interval: root.detailed ? 5000 : 15000
        onNewData: (source, data) => {
            const result = root.decode(data)
            if (!root.busy && (!result.ok || result.rpm !== undefined))
                root.report = result
        }
    }
    Support.DataSource {
        id: writer
        engine: "executable"
        interval: 0
        onNewData: (source, data) => {
            disconnectSource(source)
            const result = root.decode(data)
            root.busy = false
            root.actionError = result.ok ? "" : result.reason
            if (result.ok && result.mode) {
                root.report = Object.assign({}, root.report, {mode: result.mode, reason: qsTr("Refreshing the pad…")})
            }
        }
    }
    compactRepresentation: Item {
        Layout.minimumWidth: row.implicitWidth + Kirigami.Units.smallSpacing * 2
        Layout.preferredWidth: Layout.minimumWidth
        Layout.minimumHeight: row.implicitHeight
        Layout.preferredHeight: row.implicitHeight
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: root.title + ". " + root.toolTipSubText
        Accessible.onPressAction: root.expanded = !root.expanded
        Keys.onSpacePressed: root.expanded = !root.expanded
        Keys.onReturnPressed: root.expanded = !root.expanded
        MouseArea {
            anchors.fill: parent
            onClicked: root.expanded = !root.expanded
        }
        RowLayout {
            id: row
            anchors.centerIn: parent
            spacing: Kirigami.Units.smallSpacing
            Fan {
                implicitWidth: Kirigami.Units.iconSizes.smallMedium
                implicitHeight: implicitWidth
                ink: root.view.ok ? Kirigami.Theme.textColor : Kirigami.Theme.neutralTextColor
            }
            PC.Label {
                visible: !root.vertical
                text: root.view.ok ? String(root.view.rpm) : "—"
            }
        }
    }
    fullRepresentation: Dashboard {
        report: root.view
        busy: root.busy
        errorText: root.actionError
        onSelectMode: mode => {
            if (root.busy || !root.view.ok || !["home", "studio", "original"].includes(mode)) return
            root.busy = true
            root.actionError = ""
            writer.connectSource(root.command + mode + " --json")
        }
    }
}
