pragma ComponentBehavior: Bound
import qs.Commons as Commons
import qs.Ui as Ui
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

Item {
    id: root
    property var shell: null
    property var manifest: null
    property bool opened: false
    readonly property string pluginId: "io.github.xxtj1xx.plugin-matchmaker"
    readonly property string dir: Quickshell.env("HOME") + "/.config/omarchy/plugins/" + pluginId + "/"
    readonly property var helper: ["python3", "-B", dir + "matchmaker.py"]
    readonly property string storePage: "https://plugins.omarchy.org/plugin.html?id="
    property var hw: []
    property var rows: []
    property var counts: ({fits: 0, compatible: 0, nomatch: 0, wontrun: 0})
    property var catalogInfo: null
    property string message: ""
    property string progress: ""
    property bool scanned: false
    property int section: 0
    property string category: ""
    property var categories: []
    property bool hardwareOpen: true
    readonly property var popupPalette: Commons.Color.popups
    readonly property var typeface: Commons.Style.font
    readonly property var theme: ({bg: popupPalette.background, fg: popupPalette.text,
                                   accent: Commons.Color.accent, warning: Commons.Color.warning,
                                   font: typeface.family})
    property color fg: theme.fg
    property color bg: theme.bg
    property color accent: theme.accent
    property color warn: Qt.tint(theme.warning, Qt.rgba(fg.r, fg.g, fg.b, 0.38))
    property color muted: Qt.tint(bg, Qt.rgba(fg.r, fg.g, fg.b, 0.72))
    property color track: Qt.tint(bg, Qt.rgba(fg.r, fg.g, fg.b, 0.12))
    readonly property var sections: ["Recommended for your gear", "All compatible", "Won't run on this machine"]
    readonly property var badges: ({fits: "FITS YOUR GEAR", compatible: "COMPATIBLE", nomatch: "NO MATCH", wontrun: "WON'T RUN HERE"})

    function s(n) { return Commons.Style.space(n) }
    function count(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",") }
    function sectionCount(i) {
        if (i === 0) return counts.fits
        if (i === 1) return counts.fits + counts.compatible + counts.nomatch
        return counts.wontrun
    }
    function sectionKey(event) {
        // Ctrl+1, Ctrl+2, Ctrl+3 switch sections.
        if ((event.modifiers & Qt.ControlModifier) && event.key >= Qt.Key_1 && event.key <= Qt.Key_3) {
            section = event.key - Qt.Key_1
            event.accepted = true
        }
    }
    function open(payload) {
        filter.text = ""
        opened = true
        load(false)
        Qt.callLater(() => filter.forceActiveFocus())
    }
    function close() {
        opened = false
    }
    function dismiss() {
        if (shell) shell.hide(pluginId)
        else close()
    }
    function load(refresh) {
        if (backend.running) return
        progress = refresh ? "Fetching the store catalog…" : "Reading this machine's hardware…"
        backend.command = helper.concat([refresh ? "refresh" : "scan"])
        backend.timedOut = false
        if (refresh) watchdog.restart()
        backend.running = true
    }
    function openStore(row) {
        // Only ever hand a store page URL to the browser.
        const url = root.storePage + encodeURIComponent(row.id)
        if (row.url === url) Quickshell.execDetached(["xdg-open", url])
    }
    function inSection(r) {
        return section === 0 ? r.verdict === "fits" : section === 1 ? r.verdict !== "wontrun" : r.verdict === "wontrun"
    }
    // Rows in the current section, before the category and text filters.
    readonly property var sectionRows: rows.filter(r => inSection(r))
    // [name, count] for each store category with plugins in this section, largest first.
    readonly property var categoryCounts: {
        const tally = {}
        for (const r of sectionRows) tally[r.category] = (tally[r.category] || 0) + 1
        return categories.filter(c => tally[c]).map(c => [c, tally[c]]).sort((a, b) => b[1] - a[1])
    }
    readonly property var results: {
        const needle = filter.text.trim().toLowerCase()
        return sectionRows.filter(r => (!category || r.category === category)
                           && (!needle || (r.name + " " + r.author + " " + r.description + " " + r.why).toLowerCase().includes(needle)))
    }

    Timer {
        id: watchdog
        interval: 60000
        onTriggered: {
            if (!backend.running) return
            backend.timedOut = true
            backend.signal(9)
            root.progress = ""
            root.message = "Refresh timed out"
        }
    }

    Process {
        id: backend
        property bool timedOut: false
        stdout: SplitParser {
            onRead: line => {
                if (backend.timedOut) return
                let data
                try { data = JSON.parse(line) } catch (e) { return }
                if (data.hardware) {
                    root.hw = data.hardware
                    root.progress = "Matching against the store catalog…"
                } else if (data.results) {
                    root.rows = data.results
                    root.categories = data.categories || []
                    root.counts = data.counts
                    root.catalogInfo = data.catalog
                    root.message = data.message || ""
                    root.progress = ""
                    root.scanned = true
                } else if (data.progress) root.progress = data.progress
            }
        }
        onExited: code => {
            watchdog.stop()
            if (code && !backend.timedOut) root.progress = "Matchmaker backend failed (exit " + code + ")"
        }
    }

    component Label: Text {
        textFormat: Text.PlainText
        color: root.fg
        font.family: root.theme.font
        font.pixelSize: root.s(12)
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component Action: Rectangle {
        id: control
        property alias text: caption.text
        property bool active: false
        signal clicked()
        implicitHeight: root.s(27)
        implicitWidth: caption.implicitWidth + root.s(18)
        radius: root.s(4)
        color: touch.containsMouse && enabled ? root.track : active ? Qt.tint(root.bg, Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.32)) : "transparent"
        border.width: active || activeFocus ? 1 : 0
        border.color: root.accent
        opacity: enabled ? 1 : 0.45
        activeFocusOnTab: true
        Keys.onReturnPressed: clicked()
        Keys.onSpacePressed: clicked()
        Label { id: caption; anchors.centerIn: parent; font.bold: control.active }
        MouseArea {
            id: touch
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: control.clicked()
        }
    }

    Ui.OverlayWindow {
        id: win
        shown: root.opened
        exclusionMode: ExclusionMode.Normal
        WlrLayershell.namespace: root.pluginId
        MouseArea { anchors.fill: parent; onClicked: root.dismiss() }
        Rectangle {
            id: card
            width: Math.min(parent.width - 20, root.s(720))
            height: Math.min(parent.height - root.s(64), root.s(800))
            anchors.centerIn: parent
            color: root.bg
            border.color: root.accent
            border.width: 2
            focus: true
            Keys.onEscapePressed: root.dismiss()
            Keys.onPressed: event => root.sectionKey(event)
            MouseArea { anchors.fill: parent }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: root.s(20)
                spacing: root.s(9)

                RowLayout {
                    Label { text: "󱐦  Plugin Matchmaker"; font.pixelSize: root.s(19); font.bold: true }
                    Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignRight
                        text: root.catalogInfo
                              ? (root.catalogInfo.stale ? "STALE" : "Cached") + " · " + root.count(root.catalogInfo.count) + " plugins · "
                                + Qt.formatDateTime(new Date(root.catalogInfo.fetched * 1000), "MMM d, hh:mm")
                              : "plugins.omarchy.org"
                        color: root.catalogInfo && root.catalogInfo.stale ? root.warn : root.muted
                    }
                    Action { text: "↻ Refresh"; enabled: !backend.running; onClicked: root.load(true) }
                    Action { text: "✕"; onClicked: root.dismiss() }
                }

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: hardware.implicitHeight + root.s(18)
                    color: root.track
                    radius: root.s(5)
                    ColumnLayout {
                        id: hardware
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.margins: root.s(12)
                        spacing: root.s(3)
                        RowLayout {
                            Label { Layout.fillWidth: true; text: "THIS MACHINE"; font.bold: true; font.letterSpacing: 1.3; color: root.muted }
                            Label { text: "Detected live · never leaves this computer"; color: root.muted; font.pixelSize: root.s(11) }
                            Action { text: root.hardwareOpen ? "Hide" : "Show"; onClicked: root.hardwareOpen = !root.hardwareOpen }
                        }
                        Repeater {
                            model: root.hardwareOpen ? root.hw : []
                            RowLayout {
                                id: fact
                                required property var modelData
                                Layout.fillWidth: true
                                Label { Layout.preferredWidth: root.s(74); Layout.alignment: Qt.AlignTop; text: fact.modelData[0]; color: root.muted }
                                Label { Layout.fillWidth: true; text: fact.modelData[1]; wrapMode: Text.Wrap; maximumLineCount: 2 }
                            }
                        }
                        Label { visible: !root.hw.length; text: "Scanning hardware…"; color: root.muted }
                    }
                }

                RowLayout {
                    spacing: root.s(2)
                    Repeater {
                        model: root.sections
                        Action {
                            required property int index
                            required property string modelData
                            Layout.fillWidth: true
                            text: modelData + "  " + root.count(root.sectionCount(index))
                            active: root.section === index
                            onClicked: root.section = index
                        }
                    }
                }

                Flickable {
                    id: categoryBar
                    Layout.fillWidth: true
                    implicitHeight: chips.implicitHeight
                    contentWidth: chips.implicitWidth
                    clip: true
                    flickableDirection: Flickable.HorizontalFlick
                    boundsBehavior: Flickable.StopAtBounds
                    Row {
                        id: chips
                        spacing: root.s(4)
                        Action {
                            text: "All categories  " + root.count(root.sectionRows.length)
                            active: root.category === ""
                            onClicked: root.category = ""
                        }
                        Repeater {
                            model: root.categoryCounts
                            Action {
                                required property var modelData
                                text: modelData[0] + "  " + root.count(modelData[1])
                                active: root.category === modelData[0]
                                onClicked: root.category = root.category === modelData[0] ? "" : modelData[0]
                            }
                        }
                    }
                    WheelHandler {
                        onWheel: event => categoryBar.flick(event.angleDelta.y * 8, 0)
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: root.s(32)
                    color: root.track
                    radius: root.s(4)
                    TextInput {
                        id: filter
                        anchors.fill: parent
                        anchors.leftMargin: root.s(10)
                        anchors.rightMargin: root.s(10)
                        verticalAlignment: Text.AlignVCenter
                        color: root.fg
                        clip: true
                        font.family: root.theme.font
                        font.pixelSize: root.s(12)
                        maximumLength: 100
                        selectByMouse: true
                        Keys.onEscapePressed: root.dismiss()
                        Keys.onPressed: event => root.sectionKey(event)
                        Label { anchors.fill: parent; visible: !filter.text; text: "Filter by name, description or reason  ·  Ctrl+1/2/3 switch sections"; color: root.muted }
                    }
                }

                Label {
                    Layout.fillWidth: true
                    visible: !!text
                    color: root.muted
                    text: root.progress || root.message
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }

                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.results
                    reuseItems: true
                    Controls.ScrollBar.vertical: Controls.ScrollBar {}
                    onModelChanged: positionViewAtBeginning()
                    delegate: Column {
                        id: entry
                        required property var modelData
                        readonly property bool blocked: modelData.verdict === "wontrun"
                        width: list.width - root.s(12)
                        spacing: root.s(4)
                        RowLayout {
                            width: parent.width
                            Label {
                                Layout.fillWidth: true
                                text: entry.modelData.name + (entry.modelData.author ? "  ·  " + entry.modelData.author : "")
                                font.bold: true
                                font.pixelSize: root.s(14)
                            }
                            Label {
                                text: root.badges[entry.modelData.verdict]
                                font.bold: true
                                color: entry.blocked ? root.warn : entry.modelData.verdict === "fits" ? root.accent : root.muted
                            }
                        }
                        Label {
                            width: parent.width
                            text: entry.modelData.description
                            color: root.muted
                            font.pixelSize: root.s(11)
                        }
                        RowLayout {
                            width: parent.width
                            Label {
                                Layout.fillWidth: true
                                text: (entry.blocked ? "⚠  " : entry.modelData.verdict === "fits" ? "✓  " : "")
                                      + entry.modelData.why
                                color: entry.blocked ? root.warn : root.fg
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                            }
                            Action { text: "Open in store ↗"; onClicked: root.openStore(entry.modelData) }
                        }
                        Item { width: 1; height: root.s(3) }
                        Rectangle { width: parent.width; height: 1; color: root.track }
                        Item { width: 1; height: root.s(3) }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: !list.count
                        color: root.muted
                        text: backend.running && !root.scanned ? "Matching…"
                              : !root.catalogInfo ? "No catalog yet · press Refresh while online"
                              : filter.text ? "Nothing matches this filter"
                              : root.category ? "No " + root.category + " plugins in this section"
                              : root.section === 2 ? "Nothing in the store is known to clash with this machine"
                              : root.section === 0 ? "No plugin names hardware found on this machine" : "No plugins"
                    }
                }

                Label {
                    Layout.fillWidth: true
                    text: root.count(root.results.length) + " shown" + (root.category ? " in " + root.category : "") + "  ·  Verdicts read plugin names and descriptions; the store lists no hardware requirements"
                    color: root.muted
                    font.pixelSize: root.s(11)
                }
            }
        }
    }
}
