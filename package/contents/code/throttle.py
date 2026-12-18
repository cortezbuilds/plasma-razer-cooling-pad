"""One-way thermal telemetry for CoolerControl. No credentials, HID access or fan writes."""

from collections import deque
import ctypes as C
import json
import os
from pathlib import Path
import socket
import time
from typing import NamedTuple

PACKAGE = Path(
    "/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_total_time_ms"
)


def nvidia_bus(root=Path("/sys/bus/pci/devices")):
    """Fail closed on multiple GPUs. Never silently choose GPU zero."""
    buses = []
    for p in root.iterdir():
        try:
            if (p / "vendor").read_text().strip() == "0x10de" and (
                p / "class"
            ).read_text().startswith("0x03"):
                buses.append(p)
        except OSError:
            continue
    return buses[0] if len(buses) == 1 else None


RUN = Path("/run/user") / str(os.getuid()) / "blade-pad"


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def cpu_ms():
    try:
        return int(PACKAGE.read_text())
    except (OSError, ValueError):
        return None


class Field(C.Structure):
    """nvmlFieldValue_t on 64-bit Linux. Read only validated integer fields."""

    _fields_ = [
        ("id", C.c_uint),
        ("scope", C.c_uint),
        ("timestamp", C.c_longlong),
        ("latency", C.c_longlong),
        ("kind", C.c_int),
        ("status", C.c_int),
        ("value", C.c_ulonglong),
    ]


# NVML clock event reasons and the first warm step of the Home GPU curve.
POWER_CAP = 0x04
SW_THERMAL = 0x20
HW_THERMAL = 0x40
GPU_WARM = 52


class ThermalEvidence(NamedTuple):
    policy_ns: int
    core_c: float
    memory_c: int | None

    def cool(self):
        return 0 < self.core_c < GPU_WARM and (
            self.memory_c is None or 0 < self.memory_c < GPU_WARM
        )


def thermal_evidence(lib, device):
    # Keep optional fields separate so older drivers can still report events.
    # NVML thermal policy time, GPU die temperature and memory temperature.
    fields = (Field * 3)(Field(id=75), Field(id=308), Field(id=82))
    if lib.nvmlDeviceGetFieldValues(device, len(fields), fields):
        return None
    policy, core, memory = fields
    if policy.status or policy.kind not in (2, 3) or core.status or core.kind != 0:
        return None
    # NVML_ERROR_NOT_SUPPORTED is normal for memory on laptop GPUs.
    if memory.status != 3 and (memory.status or memory.kind != 1):
        return None
    core_c = C.c_double.from_buffer(core, Field.value.offset).value
    return ThermalEvidence(policy.value, core_c, None if memory.status else memory.value)


class Nvidia:
    def __init__(self):
        self.lib = None
        self.retry_at = 0
        self.bus = None

    def close(self):
        if self.lib is not None:
            self.lib.nvmlShutdown()
            self.lib = None

    def read(self):
        # Do not open NVML to wake a runtime-suspended discrete GPU.
        if now() < self.retry_at:
            return None, None, None, None
        try:
            if self.bus is None:
                self.bus = nvidia_bus()
                if self.bus is None:
                    self.retry_at = now() + 60
                    return None, None, None, None
            if (self.bus / "power/runtime_status").read_text().strip() != "active":
                self.close()
                return None, None, None, None
            if self.lib is None:
                lib = C.CDLL("libnvidia-ml.so.1")
                dev = C.c_void_p()
                if lib.nvmlInit_v2():
                    raise OSError("NVML init")
                self.lib = lib
                if lib.nvmlDeviceGetHandleByPciBusId_v2(
                    self.bus.name.encode("ascii"), C.byref(dev)
                ):
                    raise OSError("NVML GPU")
                self.dev = dev
            # Read both thermal durations and SW power capping in the same batch.
            values = (Field * 3)(Field(id=269), Field(id=270), Field(id=74))
            if self.lib.nvmlDeviceGetFieldValues(self.dev, len(values), values):
                raise OSError("NVML fields")
            software, hardware, power = values
            if any(f.status or f.kind not in (2, 3) for f in (software, hardware)):
                raise OSError("NVML counter unavailable")
            power_ns = power.value if not power.status and power.kind in (2, 3) else None
            flags = C.c_ulonglong()
            get_events = getattr(self.lib, "nvmlDeviceGetCurrentClocksEventReasons", None)
            events = None
            if get_events and not get_events(self.dev, C.byref(flags)):
                events = flags.value
            evidence = thermal_evidence(self.lib, self.dev)
            return (software.value, hardware.value), power_ns, events, evidence
        except (OSError, AttributeError):
            self.close()
            self.bus = None
            self.retry_at = now() + 15
            return None, None, None, None


# Entries are minimum milliseconds in the last ~10 s or ~30 s, and the extra
# minimum demand. CoolerControl decides the final maximum and damps its release.
BANDS = ((2000, 4000, 100), (1200, 2500, 76), (750, 1600, 56), (350, 800, 37))


class Monitor:
    def __init__(self):
        self.history = deque()
        self.prev_t = self.prev_gpu = self.prev_power_ns = None
        self.prev_evidence = None
        self.gpu_until = 0

    def sample(self, t, cpu, gpu, power_ns=None, events=None, evidence=None):
        # Boot, resume, scheduler gaps and counter resets start a fresh interval.
        if self.prev_t is None or not 0 < t - self.prev_t <= 3:
            self.history.clear()
            self.prev_gpu = None
            self.gpu_until = 0
        self.prev_t = t
        if cpu is None or (self.history and cpu < self.history[-1][1]):
            self.history.clear()
        if cpu is not None:
            self.history.append((t, cpu))
        while self.history and t - self.history[0][0] > 30.25:
            self.history.popleft()

        def elapsed(window):
            if cpu is None:
                return None
            return cpu - next(
                v for stamp, v in self.history if t - stamp <= window + 0.25
            )

        short, long = elapsed(10), elapsed(30)
        thermal = events is not None and bool(events & (SW_THERMAL | HW_THERMAL))
        mirrored_event = False
        if gpu is not None and self.prev_gpu is not None:
            # Driver 620 can mirror power-cap time into SW thermal time.
            # Boot can leave a fixed offset. Compare exact interval deltas.
            matching_delta = (
                events is not None
                and power_ns is not None
                and self.prev_power_ns is not None
                and gpu[0] > self.prev_gpu[0]
                and gpu[0] - self.prev_gpu[0] == power_ns - self.prev_power_ns
            )
            # Require independent corroboration for offset counters or a
            # combined SW flag. Never mask standalone thermal or HW flags.
            cool_mirror = (
                matching_delta
                and gpu[1] == self.prev_gpu[1]
                and evidence is not None
                and evidence.cool()
                and self.prev_evidence is not None
                and self.prev_evidence.cool()
                and evidence.policy_ns == self.prev_evidence.policy_ns
            )
            mirrored = cool_mirror or (matching_delta and power_ns == gpu[0])
            mirrored_event = cool_mirror and events == (POWER_CAP | SW_THERMAL)
            thermal = (
                (thermal and not mirrored_event)
                or gpu[1] > self.prev_gpu[1]
                or (gpu[0] > self.prev_gpu[0] and not mirrored)
                or (
                    evidence is not None
                    and self.prev_evidence is not None
                    and evidence.policy_ns > self.prev_evidence.policy_ns
                )
            )
        if thermal:
            self.gpu_until = t + 10
        self.prev_gpu = gpu
        self.prev_power_ns = power_ns
        self.prev_evidence = evidence
        duty, reason = 0, "idle"
        if t < self.gpu_until:
            duty, reason = 100, "GPU thermal slowdown"
        elif cpu is not None:
            for a, b, level in BANDS:
                if short >= a or long >= b:
                    duty, reason = level, "CPU thermal throttling"
                    break
        return dict(
            boottime=t,
            cpu_ms=cpu,
            cpu_10s=short,
            cpu_30s=long,
            gpu_ns=gpu,
            gpu_power_cap_ns=power_ns,
            gpu_events=events,
            gpu_thermal_policy_ns=evidence.policy_ns if evidence else None,
            gpu_mirrored_event=mirrored_event,
            demand=duty,
            reason=reason,
        )


def publish(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text + "\n")
    tmp.replace(path)


def notify(message):
    address = os.getenv("NOTIFY_SOCKET")
    if address:
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode(), address)


def run():
    os.umask(0o077)
    monitor, gpu = Monitor(), Nvidia()
    due = now()
    last = None
    while True:
        t = now()
        record = monitor.sample(t, cpu_ms(), *gpu.read())
        # Temperature-file inputs use thousandths. This is a demand index, not die °C.
        publish(RUN / "demand", str(1000 * record["demand"]))
        publish(RUN / "state.json", json.dumps(record))
        state = (
            record["demand"],
            record["reason"],
            record["cpu_ms"] is not None,
            record["gpu_ns"] is not None,
        )
        if state != last:
            print(
                f"Extra floor {state[0]}% ({state[1]}), CPU 10s/30s "
                f"{record['cpu_10s']}/{record['cpu_30s']} ms, GPU counters "
                f"{'available' if state[3] else 'offline'}",
                flush=True,
            )
        notify(("READY=1\n" if last is None else "") + "WATCHDOG=1")
        last = state
        due += 1
        if due < now():
            due = now() + 1
        time.sleep(max(0, due - now()))


if __name__ == "__main__":
    run()
