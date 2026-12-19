import QtQuick
import Quickshell
import qs.Ui

BarWidget {
    id: root
    moduleName: "io.github.xxtj1xx.plugin-matchmaker"
    implicitWidth: button.implicitWidth
    implicitHeight: button.implicitHeight

    BarIconButton {
        id: button
        anchors.fill: parent
        bar: root.bar
        text: "󱐦"
        tooltipText: "Plugin Matchmaker"
        onPressed: Quickshell.execDetached(["omarchy-shell", "shell", "toggle", root.moduleName])
    }
}
