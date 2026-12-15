pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PC

Item {
    id: dash
    required property var report
    property string errorText: ""
    property bool busy: false
    signal selectMode(string mode)
    readonly property bool online: !!report.ok
    readonly property real unit: Kirigami.Units.gridUnit
    readonly property real gap: Kirigami.Units.largeSpacing
    readonly property color accent: Kirigami.Theme.highlightColor
    Layout.minimumWidth: unit * 17
    Layout.preferredWidth: unit * 23
    Layout.minimumHeight: unit * 14
    Layout.preferredHeight: Math.max(unit * 14, content.implicitHeight + 3 * gap + 2 * unit)

    component Caption: PC.Label {
        font: Kirigami.Theme.smallFont
        opacity: 0.78
        textFormat: Text.PlainText
    }
    component Temperature: ColumnLayout {
        id: temp
        required property string label
        required property var reading
        required property var average
        required property int seconds
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        spacing: 2
        RowLayout {
            spacing: dash.gap
            PC.Label { text: temp.label; font.weight: Font.DemiBold }
            PC.Label {
                text: Math.round(temp.reading || 0) + " °C"
                font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.24
            }
        }
        Caption {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: temp.average == null ? qsTr("Average unavailable")
                : qsTr("%1 °C over %2 s").arg(Number(temp.average).toFixed(1)).arg(temp.seconds)
        }
    }

    PC.ScrollView {
        id: scroller
        QQC.ScrollBar.horizontal.policy: QQC.ScrollBar.AlwaysOff
        anchors.fill: parent
        anchors.margins: dash.gap * 1.5
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            id: content
            width: scroller.availableWidth
            spacing: dash.gap * 1.15
            RowLayout {
                Layout.fillWidth: true
                PC.Label {
                    text: qsTr("Razer Cooling Pad")
                    Layout.fillWidth: true
                    font.weight: Font.DemiBold
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.12
                    elide: Text.ElideRight
                }
                PC.Label {
                    visible: dash.online
                    text: dash.report.mode === "home" ? qsTr("Home") : dash.report.mode === "studio" ? qsTr("Studio")
                          : dash.report.mode === "original" ? qsTr("Original") : qsTr("External")
                    font.weight: Font.DemiBold
                    color: Kirigami.Theme.linkColor
                }
            }
            Kirigami.Separator { Layout.fillWidth: true }
            RowLayout {
                spacing: dash.gap * 1.4
                Layout.fillWidth: true
                Fan {
                    implicitWidth: dash.unit * 2.8
                    implicitHeight: implicitWidth
                    ink: dash.online ? dash.accent : Kirigami.Theme.disabledTextColor
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    RowLayout {
                        visible: dash.online
                        spacing: dash.gap * 0.7
                        PC.Label {
                            text: Number(dash.report.rpm || 0).toLocaleString(Qt.locale(), "f", 0)
                            font.pointSize: Kirigami.Theme.defaultFont.pointSize * 2
                            font.weight: Font.DemiBold
                        }
                        PC.Label {
                            text: qsTr("RPM target")
                            opacity: 0.85
                        }
                    }
                    PC.Label {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        text: dash.report.reason || ""
                    }
                }
            }
            PC.Button {
                visible: !dash.online
                icon.name: "help-contents"
                text: qsTr("Setup guide")
                onClicked: Qt.openUrlExternally("https://github.com/cortezbuilds/plasma-razer-cooling-pad#installation")
            }
            ColumnLayout {
                visible: dash.online
                Layout.fillWidth: true
                spacing: dash.gap * 1.35
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    RowLayout {
                        Layout.fillWidth: true
                        Caption {
                            Layout.fillWidth: true
                            text: qsTr("USB command  ·  %1%").arg(dash.report.duty || 0)
                        }
                        Caption {
                            text: dash.report.changes == null ? qsTr("Reading history…")
                                : dash.report.changes === 1 ? qsTr("1 target change")
                                : qsTr("%1 target changes").arg(dash.report.changes)
                        }
                    }
                    History {
                        Layout.fillWidth: true
                        Layout.preferredHeight: dash.unit * 3.9
                        samples: dash.report.points || []
                        Accessible.role: Accessible.Graphic
                        Accessible.name: qsTr("Pad duty over the last ten minutes")
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Caption { Layout.fillWidth: true; text: qsTr("10 min ago") }
                        Caption { text: qsTr("Now") }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: dash.gap * 1.5
                    Temperature {
                        label: qsTr("CPU")
                        reading: dash.report.cpu
                        average: dash.report.avg_cpu
                        seconds: 45
                    }
                    Kirigami.Separator {
                        visible: dash.report.gpu != null
                        Layout.fillHeight: true
                    }
                    Temperature {
                        visible: dash.report.gpu != null
                        label: qsTr("GPU")
                        reading: dash.report.gpu
                        average: dash.report.avg_gpu
                        seconds: 20
                    }
                }
                PC.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: {
                        if (!dash.report.with_throttle) return qsTr("Temperature control only")
                        if (dash.report.demand == null) return qsTr("Throttle sensor offline")
                        const cpu = dash.report.cpu_ms == null ? qsTr("CPU counter unavailable")
                            : qsTr("CPU throttling  %1 ms / 30 s").arg(dash.report.cpu_ms)
                        return cpu + "   ·   " + (dash.report.gpu_online ? qsTr("GPU counters on") : qsTr("GPU counters off"))
                    }
                }
                Kirigami.Separator { Layout.fillWidth: true }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: dash.gap * 0.5
                    Repeater {
                        model: ["home", "studio", "original"]
                        delegate: PC.Button {
                            id: preset
                            required property string modelData
                            objectName: modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            text: modelData === "home" ? qsTr("Home")
                                : modelData === "studio" ? qsTr("Studio") : qsTr("Original")
                            checked: dash.report.mode === modelData
                            checkable: false
                            enabled: !dash.busy && dash.online && dash.report.mode !== "other"
                                && (dash.report.ready || modelData === "original")
                            Accessible.description: PC.ToolTip.text
                            PC.ToolTip.text: modelData === "home" ? qsTr("Quiet steps with a 1,050 RPM warm band")
                                : modelData === "studio" ? qsTr("Skip the warm band and keep fast heat response")
                                : qsTr("Restore the previous CoolerControl assignment")
                            PC.ToolTip.visible: hovered
                            onClicked: if (dash.report.mode !== modelData) dash.selectMode(modelData)
                        }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: dash.busy ? qsTr("Checking the new assignment…") : dash.report.mode === "studio"
                        ? qsTr("Studio skips the warm step and keeps the fast heat response.")
                        : dash.report.mode === "home" ? qsTr("Home uses quiet steps for everyday work.")
                        : qsTr("Home and Studio control only the external pad.")
                }
            }
            PC.Label {
                visible: dash.errorText.length > 0
                Layout.fillWidth: true
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: Kirigami.Theme.negativeTextColor
                text: dash.errorText
            }
        }
    }
}
