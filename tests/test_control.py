from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_discovery import devices
import cc
import control
import policy


class Fake:
    def __init__(self):
        self.devices = devices()
        self.assignment = {"profile_uid": "previous"}
        self.source = {
            "profiles": [{"uid": "previous"}],
            "custom-sensors": [],
            "functions": [],
        }
        self.options = {"poll_rate": 1.0, "apply_on_boot": True}
        self.calls = []
        self.time = datetime.now(timezone.utc).isoformat()
        self.chip = 66
        self.card = 40
        self.target = 9

    def call(self, path, method="GET", body=None):
        if method != "GET":
            self.calls.append((path, method, body))
            if method == "POST":
                self.source[path].append(deepcopy(body))
            else:
                assert method == "PUT" and path.startswith(
                    "devices/pad/settings/fan_target/"
                )
                self.assignment = body or {}
            return
        if path == "devices":
            return {"devices": self.devices}
        if path == "settings":
            return self.options
        if path == "devices/pad/settings":
            return {
                "settings": [dict(self.assignment, channel_name="fan_target")]
                if self.assignment
                else []
            }
        if path == "status":

            def record(uid, **values):
                return dict(
                    uid=uid,
                    status_history=[
                        dict(
                            timestamp=self.time,
                            temps=[dict(name=k, temp=v) for k, v in values.items()],
                            channels=[dict(name="fan_target", duty=self.target)]
                            if uid == "pad"
                            else [],
                        )
                    ],
                )

            return dict(
                devices=[
                    record("pad"),
                    record("proc", temp8=self.chip),
                    record("card", **{"GPU Temp": self.card}),
                    record(
                        "virtual",
                        **{
                            s["id"]: 0 if s["id"] == policy.BOOST else 52
                            for s in self.source["custom-sensors"]
                        },
                    ),
                ]
            )
        if path == "status/pad/channels/fan_target?all=true":
            return dict(
                status_history=[
                    dict(
                        timestamp=self.time, channels=[dict(name="fan_target", duty=v)]
                    )
                    for v in [9, 20, 20, 37]
                ]
            )
        return {path.replace("-", "_"): deepcopy(self.source[path])}


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for obj, name, value in [
            (cc, "STATE", Path(folder.name) / "setup.json"),
            (cc, "check_usb", lambda: None),
            (control, "telemetry", lambda: {}),
        ]:
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_preview_setup_repeat_and_restore(self):
        self.assertEqual(len(control.setup(self.api)), 13)
        self.assertFalse(cc.STATE.exists())
        self.assertFalse(self.api.calls)
        control.setup(self.api, apply=True)
        self.assertTrue(all(call[1] == "POST" for call in self.api.calls))
        self.assertEqual(control.snapshot(self.api)["mode"], "original")
        control.choose(self.api, "home")
        self.assertEqual(control.snapshot(self.api, history=True)["changes"], 2)
        self.assertEqual(control.snapshot(self.api)["mode"], "home")
        self.api.calls.clear()
        control.setup(self.api, apply=True)
        control.choose(self.api, "home")
        self.assertFalse(self.api.calls)
        control.choose(self.api, "studio")
        control.choose(self.api, "original")
        self.assertEqual(self.api.assignment, {"profile_uid": "previous"})

    def test_no_setup_no_write(self):
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "home")
        self.assertFalse(self.api.calls)

    def test_manual_and_unassigned(self):
        for before, route in [({"speed_fixed": 0}, "manual"), ({}, "reset")]:
            self.api.assignment = before
            control.setup(self.api, apply=True)
            control.choose(self.api, "studio")
            control.choose(self.api, "original")
            self.assertEqual(self.api.assignment, before)
            self.assertTrue(self.api.calls[-1][0].endswith("/" + route))
            cc.STATE.unlink()

    def test_conflict_detected_before_writes(self):
        self.api.source["profiles"].append(
            {"uid": "blade-pad-home", "name": "unrelated"}
        )
        with self.assertRaises(cc.Problem):
            control.setup(self.api, apply=True)
        self.assertFalse(self.api.calls)
        self.assertFalse(cc.STATE.exists())

    def test_edited_or_external_assignment(self):
        control.setup(self.api, apply=True)
        self.api.calls.clear()
        self.api.source["profiles"][1]["speed_profile"] = [[50, 2]]
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "home")
        self.api.assignment = {"speed_fixed": 99}
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "original")
        self.assertFalse(self.api.calls)

    def test_no_stale_or_hot_switch(self):
        control.setup(self.api, apply=True)
        self.api.calls.clear()
        self.api.chip = 92
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "studio")
        self.api.chip = 60
        self.api.time = "2010-01-01T10:00:00+00:00"
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "home")
        self.assertFalse(self.api.calls)

    def test_throttle_requires_service_and_restore_works_without_it(self):
        with self.assertRaises(cc.Problem):
            control.setup(self.api, apply=True, with_throttle=True)
        self.assertFalse(self.api.calls)
        with patch.object(
            control, "telemetry", return_value={"demand": 0, "cpu_ms": 12, "cpu_30s": 0}
        ):
            control.setup(self.api, apply=True, with_throttle=True)
            control.choose(self.api, "home")
        with self.assertRaises(cc.Problem):
            control.choose(self.api, "studio")
        control.choose(self.api, "original")

    def test_adoption(self):
        self.api.assignment = {"profile_uid": "blade-pad-home"}
        with self.assertRaises(cc.Problem):
            control.setup(self.api, apply=True)
        self.assertFalse(self.api.calls)
        control.setup(self.api, apply=True, original="previous")
        control.choose(self.api, "original")
        self.assertEqual(self.api.assignment, {"profile_uid": "previous"})

    def test_user_changed_poll_rate(self):
        self.api.options["poll_rate"] = 2
        with self.assertRaises(cc.Problem):
            control.setup(self.api, apply=True)
        self.assertFalse(self.api.calls)

    def test_partial_setup_can_resume_without_switching(self):
        real = self.api.call

        def flaky(path, method="GET", body=None):
            if path == "functions" and method == "POST":
                raise cc.Problem("Interrupted")
            return real(path, method, body)

        with patch.object(self.api, "call", flaky):
            with self.assertRaises(cc.Problem):
                control.setup(self.api, apply=True)
        self.assertEqual(len(self.api.source["custom-sensors"]), 3)
        self.assertEqual(len(control.setup(self.api, apply=True)), 10)
        self.assertFalse(any(c[1] == "PUT" for c in self.api.calls))
        self.assertEqual(control.load()["original"], self.api.assignment)

    def test_no_write_when_pad_assignment_changes_during_preflight(self):
        control.setup(self.api, apply=True)
        self.api.calls.clear()
        with patch.object(
            control,
            "assignment",
            side_effect=[self.api.assignment, {"speed_fixed": 50}],
        ):
            with self.assertRaises(cc.Problem):
                control.choose(self.api, "home")
        self.assertFalse(self.api.calls)

    def test_cpu_only_setup_and_reason(self):
        control.setup(self.api, apply=True, cpu_only=True)
        control.choose(self.api, "home")
        report = control.snapshot(self.api)
        self.assertIsNone(report["gpu"])
        self.assertEqual(report["reason"], "Quiet baseline")
        self.api.target = 37
        self.assertIn("Easing down", control.snapshot(self.api)["reason"])

    def test_usb_missing_after_setup(self):
        control.setup(self.api, apply=True)
        self.api.calls.clear()
        with patch.object(cc, "check_usb", side_effect=cc.Problem("Disconnected")):
            with self.assertRaises(cc.Problem):
                control.choose(self.api, "studio")
        self.assertFalse(self.api.calls)

    def test_polling_never_switches_a_profile(self):
        control.setup(self.api, apply=True)
        self.api.calls.clear()
        control.snapshot(self.api, history=True)
        control.snapshot(self.api, history=False)
        self.assertFalse(self.api.calls)
