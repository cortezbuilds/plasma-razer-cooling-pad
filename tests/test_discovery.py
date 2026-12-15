from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "package/contents/code"))

from cc import check_usb, discover, Problem, save


def devices():
    return [
        dict(
            type="CPU",
            type_index=1,
            uid="proc",
            info={
                "temps": {
                    "temp8": {"label": "CPU Temp Package Id 0"},
                    "temp1": {"label": "CPU Temp Core 1"},
                }
            },
        ),
        dict(
            type="GPU",
            type_index=7,
            uid="card",
            info={
                "temps": {
                    "GPU Temp": {"label": "GPU Temp"},
                    "GPU Temp Hotspot": {"label": "GPU Temp Hotspot"},
                }
            },
        ),
        dict(type="CustomSensors", type_index=1, uid="virtual"),
        dict(
            type="ServicePlugin",
            type_index=0,
            uid="pad",
            name="Razer Laptop Cooling Pad",
            info={
                "channels": {
                    "fan_target": {
                        "speed_options": {
                            "fixed_enabled": True,
                            "min_duty": 0,
                            "max_duty": 100,
                        }
                    }
                }
            },
        ),
    ]


class DiscoveryTests(unittest.TestCase):
    def test_sensors(self):
        ds = devices()
        self.assertEqual(discover(ds).cpu_temp, "temp8")
        self.assertEqual(discover(ds).gpu_temp, "GPU Temp")
        ds[0]["info"]["temps"] = {"temp2": {"label": "CPU Temp Tctl"}}
        self.assertEqual(discover(ds).cpu_temp, "temp2")
        ds.append(dict(ds[1], type_index=9, uid="igpu"))
        with self.assertRaises(Problem):
            discover(ds)
        self.assertEqual(discover(ds, gpu_index=9).gpu, "igpu")
        self.assertIsNone(discover(ds, cpu_only=True).gpu)
        with self.assertRaises(Problem):
            discover(ds, cpu_temp="absent", cpu_only=True)

    def test_ambiguity(self):
        d = devices()
        with self.assertRaises(Problem):
            discover(d + [d[-1]])
        with self.assertRaises(Problem):
            discover(d[:-1])
        d[-1]["info"]["channels"]["fan_target"]["speed_options"]["fixed_enabled"] = (
            False
        )
        with self.assertRaises(Problem):
            discover(d)

    def test_usb(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(Problem):
                check_usb(root)
            for i in [1, 0, 2]:
                path = root / f"hidraw{i}" / "device" / "uevent"
                path.parent.mkdir(parents=True)
                path.write_text(
                    f"HID_ID=0003:00001532:00000F43\nHID_PHYS=usb-test/input{int(i == 1)}\n"
                )
                if i == 0:
                    check_usb(root)
                else:
                    with self.assertRaises(Problem):
                        check_usb(root)

    def test_private_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings" / "file"
            save(p, "first")
            save(p, "second")
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual(p.read_text(), "second\n")

    def test_token_permissions_and_links(self):
        import cc
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            token = Path(d) / "access-token"
            save(token, "sample")
            with patch.object(cc, "TOKEN", token):
                self.assertEqual(cc.read_token(), "sample")
                token.chmod(0o644)
                with self.assertRaises(Problem):
                    cc.read_token()
                moved = token.rename(token.with_name("target"))
                moved.chmod(0o600)
                token.symlink_to(moved)
                with self.assertRaises(Problem):
                    cc.read_token()
