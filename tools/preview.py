"""Render a sample dashboard without opening CoolerControl or touching USB."""

from pathlib import Path
import sys
import time
from PySide6.QtCore import QUrl, Qt, QPoint
from PySide6.QtQuick import QQuickView, QQuickItem
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
DEMO = dict(
    ok=True,
    ready=True,
    mode="home",
    duty=20,
    rpm=1050,
    reason="Sustained CPU warmth",
    cpu=73,
    gpu=45,
    avg_cpu=71.4,
    avg_gpu=46.2,
    with_throttle=True,
    cpu_ms=0,
    gpu_online=True,
    demand=0,
    changes=6,
    points=[
        [600 - i, d]
        for i, d in enumerate(
            [20] * 78
            + [9] * 115
            + [20] * 99
            + [37] * 30
            + [56] * 21
            + [37] * 80
            + [20] * 178
        )
    ],
)


def draw():
    app = QApplication([])
    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.setInitialProperties({"report": DEMO})
    view.setSource(QUrl.fromLocalFile(str(ROOT / "package/contents/ui/Dashboard.qml")))
    if view.status() != QQuickView.Status.Ready:
        raise RuntimeError("Cannot load Dashboard.qml")
    root = view.rootObject()
    view.setColor(app.palette().window().color())
    view.resize(418, 402)
    view.show()

    def settle():
        end = time.monotonic() + 0.2
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    settle()
    if len(sys.argv) > 1:
        assert view.grabWindow().save(sys.argv[1])

    def find(obj, key):
        if obj.objectName() == key:
            return obj
        for child in obj.childItems():
            match = find(child, key)
            if match is not None:
                return match

    studio = find(root, "studio")
    assert isinstance(studio, QQuickItem) and studio.isEnabled()
    selected = []
    root.selectMode.connect(selected.append)
    p = studio.mapToScene(studio.boundingRect().center())
    QTest.mouseClick(
        view,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(round(p.x()), round(p.y())),
    )
    assert selected == ["studio"], selected
    for report in [
        dict(DEMO, gpu=None, avg_gpu=None, with_throttle=False),
        dict(DEMO, ready=False),
        dict(ok=False, reason="Connect the pad."),
    ]:
        root.setProperty("report", report)
        settle()
        assert studio.isEnabled() == bool(report.get("ready"))
    view.close()
    print(
        "Dashboard loaded. Studio click, CPU-only mode and disconnected state passed."
    )


if __name__ == "__main__":
    draw()
