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
    property var counts: ({fits: 0, compatible: 0, nomatch: 0, wontrun: 0, failed: 0})
    property var catalogInfo: null
    property string message: ""
    property string progress: ""
    property bool scanned: false
    property int section: 0
    property string category: ""
    property var categories: []
    property bool hardwareOpen: false
    property var favorites: []
    property var selected: []
    property bool comparing: false
    property bool readyOnly: false
    property bool manualOnly: false
    property bool alphabetical: false
    readonly property var compared: selected.map(key => rows.find(r => r.id === key)).filter(Boolean)
    readonly property var totals: [
        counts.fits, counts.fits + counts.compatible + counts.nomatch, counts.wontrun, counts.failed,
        rows.filter(r => favorites.includes(r.id)).length,
        rows.filter(r => r.installed).length, rows.filter(r => r.upgrade).length,
        rows.filter(r => r.change).length
    ]
    function toggleSave(key) {
        if (writer.running || backend.running) return
        writer.command = helper.concat([favorites.includes(key) ? "forget" : "save", key])
        writer.running = true
    }
    function cell(row, field) {
        switch (field) {
        case 0: return row.name
        case 1: return badges[row.verdict] + "\n" + row.why
        case 2: return [row.status, row.compat].filter(Boolean).join(" · ")
        case 3: return versionLine(row)
        case 4: return row.category
        case 5: return row.author
        case 6: return row.description
        default: return ""
        }
    }
    function toggleCompare(key) {
        if (selected.includes(key)) selected = selected.filter(k => k !== key)
        else if (selected.length < 3) selected = selected.concat([key])
        if (selected.length < 2) comparing = false
    }
    function versionLine(row) {
        const local = row.installed ? ("Installed " + row.localVersion).trim() : ""
        const store = row.version && row.version !== row.localVersion ? "Store " + row.version : ""
        return [local, store, row.upgrade ? "Update available" : "",
                row.change === "new" ? "New listing" : row.change === "updated" ? "Version changed" : ""]
                .filter(Boolean).join("  ·  ")
    }
    Process {
        id: writer
        stdout: SplitParser {
            onRead: line => {
                try {
                    const data = JSON.parse(line)
                    if (data.favorites) root.favorites = data.favorites
                    if (data.error) root.message = data.error
                } catch (e) { root.message = "Could not read saved plugins" }
            }
        }
        onExited: code => { if (code) root.message = "Could not save selection" }
    }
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
    readonly property var sections: ["Recommended", "Browse", "Conflicts", "Store failures", "Saved"]
    readonly property var badges: ({fits: "FITS YOUR GEAR", compatible: "COMPATIBLE", nomatch: "NO MATCH", wontrun: "HARDWARE CONFLICT", failed: "STORE CHECK FAILED"})

    function s(n) { return Commons.Style.space(n) }
    function count(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",") }
    onSectionChanged: {
        category = ""
        readyOnly = false
        manualOnly = false
        comparing = false
    }
    function sectionCount(i) { return totals[i] }
    function sectionKey(event) {
        // Ctrl+1 through Ctrl+5 switch sections.
        if ((event.modifiers & Qt.ControlModifier) && event.key >= Qt.Key_1 && event.key <= Qt.Key_5) {
            section = event.key - Qt.Key_1
            event.accepted = true
        }
    }
    function open(payload) {
        message = ""
        filter.text = ""
        opened = true
        load(false)
        Qt.callLater(() => filter.forceActiveFocus())
    }
    function close() {
        comparing = false
        opened = false
    }
    function dismiss() {
        if (comparing) { comparing = false; return }
        if (shell) shell.hide(pluginId)
        else close()
    }
    function load(refresh) {
        if (backend.running || writer.running) return
        if (refresh) message = ""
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
        if (section === 0) return r.verdict === "fits"
        if (section === 1) return r.verdict !== "wontrun" && r.verdict !== "failed"
        if (section === 4) return favorites.includes(r.id)
        if (section === 5) return r.installed
        if (section === 6) return r.upgrade
        if (section === 7) return !!r.change
        return r.verdict === (section === 2 ? "wontrun" : "failed")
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
        const matches = sectionRows.filter(r => (!category || r.category === category)
            && (!readyOnly || (r.compat === "ready" && r.status === "Available" && r.verdict !== "failed"))
            && (!manualOnly || r.status === "Manual setup")
            && (!needle || [r.id, r.name, r.author, r.description, r.why, r.kind, ...(r.tags || [])]
                .join(" ").toLowerCase().includes(needle)))
        return alphabetical ? matches.sort((a,b) => a.name.localeCompare(b.name)) : matches
    }

    Timer {
        id: watchdog
        // Allow for the 60 s download deadline plus probes and matching.
        interval: 120000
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
                    if (data.favorites) root.favorites = data.favorites
                    root.progress = "Matching against the store catalog…"
                } else if (data.results) {
                    root.rows = data.results
                    root.selected = root.selected.filter(key => data.results.some(row => row.id === key))
                    if (root.selected.length < 2) root.comparing = false
                    root.categories = data.categories || []
                    root.counts = data.counts
                    root.catalogInfo = data.catalog
                    root.message = data.message || (root.message === "Refresh timed out" ? root.message : "")
                    root.progress = ""
                    root.scanned = true
                } else if (data.progress) root.progress = data.progress
            }
        }
        onExited: code => {
            watchdog.stop()
            if (backend.timedOut) {
                Qt.callLater(() => root.load(false))
                return
            }
            if (code) root.progress = "Matchmaker backend failed (exit " + code + ")"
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
            width: Math.min(parent.width - 20, root.s(850))
            height: Math.min(parent.height - root.s(64), root.s(860))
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
                visible: !root.comparing
                spacing: root.s(8)

                RowLayout {
                    Label { text: "󱐦  Plugin Matchmaker"; font.pixelSize: root.s(19); font.bold: true }
                    Label { text: root.manifest?.version || ""; color: root.muted }
                    Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignRight
                        text: root.catalogInfo
                              ? (root.catalogInfo.stale ? "STALE" : "Cached") + " · " + root.count(root.catalogInfo.count) + " plugins · "
                                + Qt.formatDateTime(new Date(root.catalogInfo.fetched * 1000), "MMM d, hh:mm")
                              : "plugins.omarchy.org"
                        color: root.catalogInfo && root.catalogInfo.stale ? root.warn : root.muted
                    }
                    Action { text: "↻ Refresh"; enabled: !backend.running && !writer.running; onClicked: root.load(true) }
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
                            Label { Layout.fillWidth: true; text: root.hardwareOpen || !root.hw.length ? "THIS MACHINE" : root.hw[0][1]; font.bold: true; font.letterSpacing: 1.3; color: root.muted }
                            Label { text: "Hardware stays local"; color: root.muted; font.pixelSize: root.s(11) }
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

                RowLayout {
                    Layout.fillWidth: true
                    spacing: root.s(5)
                    Repeater {
                        model: ["Installed", "Updates", "Changes"]
                        Action {
                            required property int index
                            required property string modelData
                            text: modelData + "  " + root.count(root.sectionCount(5 + index))
                            active: root.section === 5 + index
                            onClicked: root.section = 5 + index
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Action {
                        text: "Store ready"
                        active: root.readyOnly
                        onClicked: { root.readyOnly = !root.readyOnly; root.manualOnly = false }
                    }
                    Action {
                        text: "Manual setup"
                        active: root.manualOnly
                        onClicked: { root.manualOnly = !root.manualOnly; root.readyOnly = false }
                    }
                    Action {
                        text: root.alphabetical ? "Sort: A–Z" : "Sort: Match"
                        onClicked: root.alphabetical = !root.alphabetical
                    }
                }

                Flickable {
                    id: categoryBar
                    onContentWidthChanged: contentX = 0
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
                        Label { anchors.fill: parent; visible: !filter.text; text: "Search name, author, ID, tags or hardware  ·  Ctrl+1–5 switch views"; color: root.muted }
                    }
                }

                Label {
                    Layout.fillWidth: true
                    visible: !!text
                    color: root.muted
                    text: root.progress || root.message || (root.section === 7 && root.catalogInfo ?
                          (root.catalogInfo.hasBaseline ? "New listings and version changes since the previous refresh" :
                          "Refresh again to compare against this catalog") : "")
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
                        readonly property bool blocked: modelData.verdict === "wontrun" || modelData.verdict === "failed"
                        readonly property string storeNote: [
                            modelData.status === "Available" || modelData.verdict === "failed" ? "" : modelData.status,
                            modelData.compat === "needs-fixes" ? "Store reports issues" : ""
                        ].filter(Boolean).join(" · ")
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
                            text: [root.versionLine(entry.modelData), entry.storeNote].filter(Boolean).join("  ·  ")
                            visible: !!text
                            color: entry.storeNote ? root.warn : entry.modelData.upgrade ? root.accent : root.muted
                            font.pixelSize: root.s(11)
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
                                text: entry.modelData.verdict === "failed" ? "Store compatibility check failed. Hardware estimate: " + entry.modelData.why
                                      : (entry.blocked ? "⚠  " : entry.modelData.verdict === "fits" ? "✓  " : "")
                                      + entry.modelData.why
                                color: entry.blocked ? root.warn : root.fg
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                            }
                            Action {
                                active: root.favorites.includes(entry.modelData.id)
                                text: active ? "★ Saved" : "☆ Save"
                                enabled: !writer.running && !backend.running
                                onClicked: root.toggleSave(entry.modelData.id)
                            }
                            Action {
                                active: root.selected.includes(entry.modelData.id)
                                enabled: active || root.selected.length < 3
                                text: active ? "✓ Added" : "Compare"
                                onClicked: root.toggleCompare(entry.modelData.id)
                            }
                            Action { text: "Store ↗"; onClicked: root.openStore(entry.modelData) }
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
                              : filter.text || root.readyOnly || root.manualOnly ? "Nothing matches these filters"
                              : root.section === 4 ? "Save a plugin to find it here"
                              : root.section === 5 ? "No installed plugins found in this catalog"
                              : root.section === 6 ? "No newer stable versions detected"
                              : root.section === 7 ? "No catalog changes to show"
                              : root.category ? "No " + root.category + " plugins in this section"
                              : root.section === 3 ? "No failed store checks"
                              : root.section === 2 ? "Nothing in the store is known to clash with this machine"
                              : root.section === 0 ? "No plugin names hardware found on this machine" : "No plugins"
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: root.count(root.results.length) + " shown  ·  " + (root.selected.length ?
                              root.selected.length + " of 3 selected" : "Estimates use store descriptions")
                        color: root.muted
                    }
                    Action { visible: !!root.selected.length; text: "Clear"; onClicked: root.selected = [] }
                    Action {
                        text: "Compare " + root.selected.length
                        enabled: root.compared.length >= 2
                        active: enabled
                        onClicked: root.comparing = true
                    }
                }
            }
            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                visible: root.comparing
                color: root.bg
                MouseArea { anchors.fill: parent }
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: root.s(20)
                    spacing: root.s(16)
                    RowLayout {
                        Label { text: "Compare plugins"; font.bold: true; font.pixelSize: root.s(19); Layout.fillWidth: true }
                        Action { text: "Back"; onClicked: root.comparing = false }
                    }
                    Flickable {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        contentHeight: columns.implicitHeight
                        Controls.ScrollBar.vertical: Controls.ScrollBar {}
                        ColumnLayout {
                            id: columns
                            width: parent.width - root.s(12)
                            spacing: root.s(10)
                            Repeater {
                                model: root.comparing ? ["", "HARDWARE", "STORE CHECK", "VERSIONS", "CATEGORY", "AUTHOR", "DESCRIPTION"] : []
                                ColumnLayout {
                                    id: fieldRow
                                    required property int index
                                    required property string modelData
                                    Layout.fillWidth: true
                                    spacing: root.s(5)
                                    Rectangle {
                                        visible: fieldRow.index > 0
                                        Layout.fillWidth: true
                                        implicitHeight: 1
                                        color: root.track
                                    }
                                    Label {
                                        visible: fieldRow.index > 0
                                        text: fieldRow.modelData
                                        font.bold: true
                                        font.letterSpacing: 1
                                        font.pixelSize: root.s(11)
                                        color: root.muted
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: root.s(22)
                                        Repeater {
                                            model: root.compared
                                            Label {
                                                required property var modelData
                                                Layout.fillWidth: true
                                                Layout.preferredWidth: 1
                                                Layout.minimumWidth: 0
                                                Layout.alignment: Qt.AlignTop
                                                text: root.cell(modelData, fieldRow.index) || "Unknown"
                                                font.bold: fieldRow.index === 0
                                                font.pixelSize: root.s(fieldRow.index === 0 ? 16 : 12)
                                                color: fieldRow.index === 0 ? root.accent : root.fg
                                                wrapMode: Text.Wrap
                                            }
                                        }
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: root.s(22)
                                Repeater {
                                    model: root.compared
                                    Flow {
                                        id: choice
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 1
                                        spacing: root.s(5)
                                        Action { text: "Store ↗"; onClicked: root.openStore(choice.modelData) }
                                        Action { text: "Remove"; onClicked: root.toggleCompare(choice.modelData.id) }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
