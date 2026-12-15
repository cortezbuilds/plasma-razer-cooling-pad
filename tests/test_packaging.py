from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from package import archive

ROOT = Path(__file__).resolve().parents[1]


class PackagingTests(unittest.TestCase):
    def test_artifact(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "widget.plasmoid"
            archive(out)
            data = out.read_bytes()
            archive(out)
            self.assertEqual(out.read_bytes(), data)
            with ZipFile(out) as bundle:
                self.assertIsNone(bundle.testzip())
                meta = json.loads(bundle.read("metadata.json"))
                self.assertEqual(meta["KPlugin"]["License"], "MIT")
                self.assertIn(
                    "pkgver=" + meta["KPlugin"]["Version"],
                    (ROOT / "PKGBUILD").read_text(),
                )
                self.assertIn(
                    meta["KPlugin"]["Id"],
                    (ROOT / "packaging/blade-pad.service").read_text(),
                )
                self.assertIn("contents/ui/main.qml", bundle.namelist())
                self.assertEqual(
                    set(bundle.namelist()),
                    {"LICENSE"}
                    | {
                        str(p.relative_to(ROOT / "package"))
                        for p in (ROOT / "package").rglob("*")
                        if p.suffix in (".json", ".py", ".qml")
                    },
                )
                bundle.extractall(td)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(Path(td) / "contents/code/pad.py"),
                    "status",
                    "--json",
                ],
                env={"XDG_CONFIG_HOME": td},
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            result = json.loads(proc.stdout)
            self.assertFalse(result["ok"])
            self.assertIn("razer-pad login", result["reason"])
