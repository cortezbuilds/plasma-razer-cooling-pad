"""Reproducible, allowlisted Plasma archive. No local configuration or telemetry."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = (
    "metadata.json",
    "contents/code/cc.py",
    "contents/code/control.py",
    "contents/code/pad.py",
    "contents/code/policy.py",
    "contents/code/throttle.py",
    "contents/ui/main.qml",
    "contents/ui/Dashboard.qml",
    "contents/ui/Fan.qml",
    "contents/ui/History.qml",
)


def archive(destination):
    destination.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(destination, "w") as bundle:
        for name in ("LICENSE", *CONTENTS):
            path = ROOT / name if name == "LICENSE" else ROOT / "package" / name
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(
                info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9
            )


if __name__ == "__main__":
    archive(ROOT / "dist/plasma-razer-cooling-pad.plasmoid")
