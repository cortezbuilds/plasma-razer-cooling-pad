#!/usr/bin/env python3
"""CoolerControl bridge for USB 1532:0f43. RPM is last USB target, not tachometry.
Protocol references:
https://github.com/Benson5650/FanControl.RazerCoolingPadPlugin
https://github.com/hbmartin/razer-cooling-pad-mac
"""

import fcntl
import os
import signal
import sys
import time


def checksum(report):
    value = 0
    for byte in report[3:89]:
        value ^= byte
    return value


def packet(duty):
    if not 0 <= duty <= 100:
        raise ValueError("Duty must be 0..100")
    # Range position: 0% = 500 RPM; 100% = 3200 RPM. Never turns fan off.
    rpm = ((500 + 27 * duty + 25) // 50) * 50
    report = bytearray(91)
    report[2] = 2
    report[6:13] = bytes([3, 13, 1, 1, 5, rpm // 50, 0])
    report[89] = checksum(report)
    return report


def parse(report):
    if (
        len(report) != 91
        or report[0] != 0
        or report[1] != 2
        or report[2] != 2
        or report[6:11] != bytes([3, 13, 1, 1, 5])
        or report[89] != checksum(report)
    ):
        raise ValueError("No valid acknowledged USB fan target; set a speed first")
    rpm = int.from_bytes(report[11:13], "little") * 50
    if not 500 <= rpm <= 3200:
        raise ValueError("USB fan target is out of range")
    return rpm


def discover():
    paths = []
    try:
        with os.scandir("/sys/class/hidraw") as entries:
            for entry in entries:
                try:
                    with open(
                        os.path.join(entry.path, "device/uevent"), encoding="utf-8"
                    ) as uevent:
                        info = uevent.read()
                except FileNotFoundError:
                    continue
                if "HID_ID=0003:00001532:00000F43" in info and any(
                    line.startswith("HID_PHYS=") and line.endswith("/input0")
                    for line in info.splitlines()
                ):
                    paths.append("/dev/" + entry.name)
    except FileNotFoundError:
        pass
    if len(paths) != 1:
        raise RuntimeError(
            f"Expected one cooling pad control interface, found {len(paths)}"
        )
    return paths[0]


def exchange(duty=None):
    with open(discover(), "rb+", buffering=0) as device:
        fcntl.flock(device, fcntl.LOCK_EX)
        sent = None
        if duty is not None:
            sent = packet(duty)
            fcntl.ioctl(device, 0xC05B4806, sent)
            time.sleep(0.15)
        for attempt in range(3):
            reply = bytearray(91)
            fcntl.ioctl(device, 0xC05B4807, reply)
            if reply[1] == 1 and attempt < 2:
                time.sleep(0.1)
                continue
            rpm = parse(reply)
            if sent is not None and reply[11:13] != sent[11:13]:
                raise RuntimeError("Pad acknowledged a different speed")
            return rpm
        raise RuntimeError("Pad did not acknowledge the command")


def parse_args(argv):
    if len(argv) == 1 and argv[0] in ("get-rpm", "get-duty"):
        return argv[0], None
    if len(argv) == 2 and argv[0] == "set-duty":
        try:
            return argv[0], int(argv[1])
        except ValueError:
            pass
    raise ValueError("Usage: razer-cooling-pad.py get-rpm|get-duty|set-duty [0..100]")


def main(argv=None):
    try:
        command, duty = parse_args(sys.argv[1:] if argv is None else argv)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    signal.alarm(3)
    try:
        rpm = exchange(duty)
        print(round((rpm - 500) / 27) if command == "get-duty" else rpm)
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        signal.alarm(0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
