import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import razer_pad as bridge


class ProtocolTests(unittest.TestCase):
    def test_reference_vector_1850(self):
        report = bridge.packet(50)
        self.assertEqual(report[:13].hex(), "000002000000030d0101052500")
        self.assertEqual(report[89], 0x2E)
        report[1] = 2
        self.assertEqual(bridge.parse(report), 1850)

    def test_limits_never_stop_or_exceed_max(self):
        self.assertEqual(bridge.packet(0)[11], 10)
        self.assertEqual(bridge.packet(100)[11], 64)
        for value in (-1, 101):
            with self.assertRaises(ValueError):
                bridge.packet(value)

    def test_reject_missing_failed_corrupt_or_wrong_response(self):
        with self.assertRaises(ValueError):
            bridge.parse(bytearray(91))
        for index, value in ((1, 3), (7, 0), (89, 0), (11, 255)):
            report = bridge.packet(50)
            report[1] = 2
            report[index] = value
            with self.assertRaises(ValueError):
                bridge.parse(report)


if __name__ == "__main__":
    unittest.main()
