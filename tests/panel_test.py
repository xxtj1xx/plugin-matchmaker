"""Run MatchPanel offline with fake shell services, two tab sizes and sample listings."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def module(base, name, contents):
    folder = base.joinpath(*name.split("."))
    folder.mkdir(parents=True, exist_ok=True)
    lines = ["module " + name]
    for item, body in contents.items():
        prefix = "singleton " if body.startswith("pragma Singleton") else ""
        lines.append(f"{prefix}{item} 1.0 {item}.qml")
        (folder / f"{item}.qml").write_text(body)
    (folder / "qmldir").write_text("\n".join(lines) + "\n")


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    singleton = "pragma Singleton\nimport QtQuick\nQtObject {"
    module(base, "qs.Commons", {
        "Style": singleton + 'property var font: ({family:"sans-serif"}); function space(n){return n} }',
        "Color": singleton + '''property var popups:({background:"#121c27",text:"#e4edf4"})
            property color accent:"#70e2bc"; property color warning:"#fcb673" }'''})
    module(base, "qs.Ui", {"OverlayWindow": """import QtQuick
        Item {property bool shown; property int exclusionMode; visible:shown; anchors.fill:parent}"""})
    module(base, "Quickshell", {
        "Quickshell": singleton + 'function env(name){return "/test"} function execDetached(args){} }',
        "ExclusionMode": singleton + "enum Options { Normal } }"})
    module(base, "Quickshell.Io", {
        "SplitParser": "import QtQuick\nQtObject {signal read(string line)}",
        "Process": """import QtQuick
            QtObject {
                property var command
                property bool running
                property QtObject stdout
                signal exited(int code)
                function finish() {running=false; exited(0)}
                function stopForTest(code) {running=false; exited(code)}
            }"""})
    source = (ROOT / "ui/MatchPanel.qml").read_text()
    source = source.replace("import Quickshell.Wayland", "").replace("WlrLayershell.namespace: root.pluginId", "")
    source = source.replace("backend.signal(9)", "backend.stopForTest(9)")
    source = source.replace("    id: root", """    id: root
    property alias testWriter: writer
    property alias testBackend: backend
    property alias testSearch: filter.text
    property alias testWatchdog: watchdog""", 1)
    (base / "MatchPanel.qml").write_text(source)
    shutil.copy(ROOT / "tests/tst_Panel.qml", base)
    cmd = shutil.which("qmltestrunner") or "/usr/lib/qt6/bin/qmltestrunner"
    subprocess.run([cmd, "-input", str(base), "-import", str(base)], cwd=base, check=True,
                   env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software"), timeout=60)
