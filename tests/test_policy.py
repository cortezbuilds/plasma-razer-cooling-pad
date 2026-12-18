import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "package/contents/code"))

from policy import Hardware, build, rpm
from throttle import Monitor, ThermalEvidence, thermal_evidence


class PolicyTests(unittest.TestCase):
    def test_graphs_discover_sources(self):
        groups = build(
            Hardware("dock", "chip", "temp12", "virtual", "card", "edge"), True
        )
        averages = groups["custom-sensors"][:3]
        self.assertEqual([s["time_window_seconds"] for s in averages], [45, 20, 6])
        self.assertEqual(
            averages[0]["sources"][0]["temp_source"],
            {"device_uid": "chip", "temp_name": "temp12"},
        )
        self.assertEqual(averages[1]["sources"][0]["temp_source"]["temp_name"], "edge")
        self.assertEqual(
            [rpm(x) for x in (9, 20, 37, 56, 76, 100)],
            [750, 1050, 1500, 2000, 2550, 3200],
        )
        for p in groups["profiles"]:
            if p["p_type"] == "Mix":
                self.assertEqual(len(p["member_profile_uids"]), 5)
                self.assertEqual(p["mix_function_type"], "Max")
            else:
                pts = p["speed_profile"]
                self.assertTrue(
                    all(
                        a < b and 0 <= u <= v <= 100
                        for (a, u), (b, v) in zip(pts, pts[1:])
                    )
                )
                self.assertEqual(pts[-1][1], 100)

    def test_cpu_only(self):
        groups = build(Hardware("dock", "chip", "package", "virtual"), False)
        self.assertEqual(len(groups["custom-sensors"]), 2)
        self.assertFalse(any("file_path" in s for s in groups["custom-sensors"]))
        for mix in groups["profiles"][-2:]:
            self.assertEqual(len(mix["member_profile_uids"]), 2)
            self.assertIn("blade-pad-cpu-hot", mix["member_profile_uids"])

    def test_home_and_studio(self):
        groups = build(
            Hardware("dock", "chip", "temp1", "virtual", "card", "core"), True
        )
        graphs = {p["uid"]: p for p in groups["profiles"]}

        def score(mode, *temps):
            def value(uid, t):
                pts = graphs[uid]["speed_profile"]
                for (a, x), (b, y) in zip(pts, pts[1:]):
                    if t < b:
                        return round(x + (y - x) * (t - a) / (b - a))
                return pts[-1][1]

            return max(
                value(uid, t)
                for uid, t in zip(
                    graphs["blade-pad-" + mode]["member_profile_uids"],
                    temps,
                    strict=True,
                )
            )

        for mode in ("home", "studio"):
            self.assertEqual(score(mode, 62, 43, 60, 45, 0), 9)
            self.assertEqual(
                score(mode, 75, 53, 80, 54, 0), 20 if mode == "home" else 9
            )
            self.assertEqual(score(mode, 81, 45, 86, 45, 0), 37)
            self.assertEqual(score(mode, 75, 64, 78, 64, 0), 37)
            self.assertEqual(score(mode, 75, 45, 90, 45, 0), 56)
            for t in (
                (75, 45, 94, 45, 0),
                (75, 45, 85, 83, 0),
                (75, 45, 75, 45, 100),
                (93, 45, 80, 45, 0),
                (65, 80, 65, 79, 0),
            ):
                self.assertEqual(score(mode, *t), 100)
            self.assertEqual(score(mode, 80, 50, 80, 50, 76), 76)


class SensorTests(unittest.TestCase):
    def test_increments(self):
        for delta, level in [
            (0, 0),
            (349, 0),
            (350, 37),
            (749, 37),
            (750, 56),
            (1000, 56),
            (1200, 76),
            (2000, 100),
        ]:
            m = Monitor()
            for i in range(10):
                self.assertEqual(m.sample(i, 8000000, None)["demand"], 0)
            self.assertEqual(m.sample(10, 8000000 + delta, None)["demand"], level)

    def test_sustained(self):
        m = Monitor()
        for i in range(31):
            s = m.sample(i, 30 * i, None)
        self.assertEqual((s["cpu_10s"], s["cpu_30s"], s["demand"]), (300, 900, 37))
        for i in range(31, 62):
            s = m.sample(i, 900, None)
        self.assertEqual(s["demand"], 0)

    def test_gpu(self):
        for field in [0, 1]:
            m = Monitor()
            self.assertEqual(m.sample(0, 1, (4, 4))["demand"], 0)
            v = [4, 4]
            v[field] += 1
            self.assertEqual(m.sample(1, 1, v)["demand"], 100)
            for i in range(2, 12):
                s = m.sample(i, 1, v)
            self.assertEqual(s["demand"], 0)

    def test_reboot_offset_and_thermal_overrides(self):
        cool = ThermalEvidence(0, 32, None)
        first, second = 823897151744, 824896831968
        offset = 39542144
        for flags, hw, drift, evidence, demand in [
            (1, 0, 0, cool, 0),
            (4, 0, 0, cool, 0),
            (0x24, 0, 0, cool, 0),
            (0x20, 0, 0, cool, 100),
            (0x40, 0, 0, cool, 100),
            (1, 1, 0, cool, 100),
            (1, 0, 1, cool, 100),
            (1, 0, 0, ThermalEvidence(1, 32, None), 100),
            (1, 0, 0, ThermalEvidence(0, 52, None), 100),
            (1, 0, 0, ThermalEvidence(0, 32, 90), 100),
            (1, 0, 0, None, 100),
            (None, 0, 0, cool, 100),
        ]:
            with self.subTest(flags=flags, hw=hw, drift=drift, evidence=evidence):
                m = Monitor()
                m.sample(0, 0, (first, 0), first + offset, 1, cool)
                result = m.sample(
                    1, 0, (second + drift, hw), second + offset, flags, evidence
                )
                self.assertEqual(result["demand"], demand)

    def test_offset_mirror_preserves_hold_and_cpu_demand(self):
        m = Monitor()
        cool = ThermalEvidence(0, 32, None)
        for i in range(31):
            sw = 1000000000 * i
            flags = 0x40 if i == 0 else 1
            s = m.sample(i, 30 * i, (sw, 0), sw + 39542144, flags, cool)
            self.assertEqual(s["demand"], 100 if i < 10 else 37 if i >= 27 else 0)

    def test_mirrored_power_cap_does_not_override_cpu_bands(self):
        m = Monitor()
        for i in range(31):
            power = 1195987649248 + i * 999646336
            s = m.sample(i, 30 * i, (power, 0), power, 0x04)
            self.assertEqual(s["demand"], 37 if i >= 27 else 0)
        self.assertEqual(s["reason"], "CPU thermal throttling")
        self.assertEqual(m.sample(31, 3000, (power + 1, 0), power + 1, 4)["demand"], 100)

    def test_thermal_flags_and_independent_counters_override_power_cap(self):
        for counters, power, events in [
            ((20, 0), 20, 0x24),
            ((20, 0), 20, 0x44),
            ((20, 1), 20, 0x04),
            ((21, 0), 20, 0x04),
            ((20, 0), None, 0x04),
            ((20, 0), 20, None),
        ]:
            with self.subTest(counters=counters, power=power, events=events):
                m = Monitor()
                m.sample(0, 0, (10, 0), 10, 4)
                self.assertEqual(m.sample(1, 0, counters, power, events)["demand"], 100)

    def test_mirror_does_not_extend_real_thermal_hold(self):
        m = Monitor()
        self.assertEqual(m.sample(0, 0, (1, 0), 1, 0x20)["demand"], 100)
        for i in range(1, 11):
            s = m.sample(i, 0, (i + 1, 0), i + 1, 4)
            self.assertEqual(s["demand"], 100 if i < 10 else 0)

    def test_combined_flags_with_mirrored_counters_release_after_hold(self):
        m = Monitor()
        cool = ThermalEvidence(0, 38.25, None)
        for i in range(31):
            power = 1000000000 * (i + 1)
            s = m.sample(i, 30 * i, (power, 0), power, 0x24, cool)
            self.assertEqual(s["gpu_mirrored_event"], i > 0)
            cpu_demand = 37 if i >= 27 else 0
            self.assertEqual(s["demand"], 100 if i < 10 else cpu_demand)
        self.assertEqual(s["reason"], "CPU thermal throttling")
        resumed = m.sample(40, 900, (power + 1, 0), power + 1, 0x24, cool)
        self.assertEqual(resumed["demand"], 100)

    def test_combined_flags_require_corroboration(self):
        cool = ThermalEvidence(5, 38, None)
        for counters, power, flags, evidence in [
            ((20, 0), 20, 0x24, None),
            ((20, 0), 20, 0x24, ThermalEvidence(5, 52, None)),
            ((20, 0), 20, 0x24, ThermalEvidence(5, 38, 90)),
            ((20, 0), 20, 0x24, ThermalEvidence(5, float("nan"), None)),
            ((20, 0), 20, 0x24, ThermalEvidence(4, 38, None)),
            ((20, 0), 20, 0x24, ThermalEvidence(6, 38, None)),
            ((20, 0), 20, 0x04, ThermalEvidence(6, 38, None)),
            ((20, 0), 20, 0x20, cool),
            ((20, 0), 20, 0x64, cool),
            ((20, 1), 20, 0x24, cool),
            ((20, 0), 19, 0x24, cool),
            ((10, 0), 10, 0x24, cool),
        ]:
            with self.subTest(counters=counters, flags=flags, evidence=evidence):
                m = Monitor()
                m.sample(0, 0, (10, 0), 10, 4, cool)
                s = m.sample(1, 0, counters, power, flags, evidence)
                self.assertEqual(s["demand"], 100)
                self.assertFalse(s["gpu_mirrored_event"])

    def test_optional_nvml_fields(self):
        from unittest.mock import Mock
        import ctypes

        lib = Mock()

        def read(device, count, fields):
            self.assertEqual([f.id for f in fields], [75, 308, 82])
            fields[0].kind = 3
            fields[0].value = 42
            fields[1].value = ctypes.c_uint64.from_buffer_copy(ctypes.c_double(38.25)).value
            fields[2].status = memory_status
            return 0

        lib.nvmlDeviceGetFieldValues.side_effect = read
        memory_status = 3
        self.assertEqual(thermal_evidence(lib, None), ThermalEvidence(42, 38.25, None))
        memory_status = 999
        self.assertIsNone(thermal_evidence(lib, None))

    def test_reset_missing_suspend(self):
        m = Monitor()
        for t, c, g in [
            (0, 10000, (10, 10)),
            (1, 2, (1, 1)),
            (2, None, None),
            (3, 9999, (900, 900)),
            (45, 900000, (990, 990)),
        ]:
            self.assertEqual(m.sample(t, c, g)["demand"], 0)
