"""Build the two Max profiles against discovered CoolerControl devices."""

from dataclasses import dataclass
from throttle import GPU_WARM, RUN

PRESETS = {"home": "blade-pad-home", "studio": "blade-pad-studio"}


@dataclass(frozen=True)
class Hardware:
    pad: str
    cpu: str
    cpu_temp: str
    custom: str
    gpu: str | None = None
    gpu_temp: str | None = None


CPU_LONG = "Pad CPU 45s"
GPU_LONG = "Pad GPU 20s"
CPU_FAST = "Pad CPU 6s"
BOOST = "Pad throttle demand index"
SLOW = "blade-pad-gentle"
FAST = "blade-pad-fast"


def average(name, source, channel, seconds):
    return dict(
        id=name,
        metric="Temp",
        cs_type="TimeAverage",
        time_window_seconds=seconds,
        sources=[
            dict(temp_source=dict(device_uid=source, temp_name=channel), weight=1)
        ],
    )


def function(uid, name, delay, deadband, up, down):
    return dict(
        uid=uid,
        name=name,
        f_type="Standard",
        duty_minimum=1,
        duty_maximum=up,
        step_size_min_decreasing=1,
        step_size_max_decreasing=down,
        response_delay=delay,
        deviance=deadband,
        only_downward=True,
        threshold_hopping=False,
        bypass_min_at_extremes=False,
    )


def steps(floor, levels):
    # CoolerControl interpolates, so give each plateau an explicit right edge.
    points = [[0.0, floor]]
    for temp, duty in levels:
        points.extend([[temp - 0.01, points[-1][1]], [float(temp), duty]])
    return points


CPU_BANDS = [(81, 37), (86, 56), (90, 76), (93, 100)]
GPU_BANDS = [(64, 37), (71, 56), (76, 76), (80, 100)]


def rpm(duty):
    return ((500 + 27 * int(duty) + 25) // 50) * 50


def build(hw: Hardware, with_throttle: bool):
    """The fast paths remain independent of the optional file sensor."""
    sensors = [average(CPU_LONG, hw.cpu, hw.cpu_temp, 45)]
    if hw.gpu:
        sensors.append(average(GPU_LONG, hw.gpu, hw.gpu_temp, 20))
    sensors.append(average(CPU_FAST, hw.cpu, hw.cpu_temp, 6))
    if with_throttle:
        sensors.append(
            dict(id=BOOST, metric="Temp", cs_type="File", file_path=str(RUN / "demand"))
        )
    functions = [
        function(SLOW, "Pad - Everyday steps", 40, 3.0, 7, 4),
        function(FAST, "Pad - Heat and throttle response", 15, 2.0, 100, 6),
    ]
    profiles = []

    def graph(uid, name, channel, points, fn=SLOW, source=hw.custom):
        profiles.append(
            dict(
                uid="blade-pad-" + uid,
                name="Pad - " + name,
                p_type="Graph",
                function_uid=fn,
                speed_profile=points,
                temp_source=dict(temp_name=channel, device_uid=source),
            )
        )

    for mode in PRESETS:
        home = mode == "home"
        graph(
            mode + "-cpu",
            mode.title() + " CPU",
            CPU_LONG,
            steps(9, ([(68, 20)] if home else []) + CPU_BANDS),
        )
        if hw.gpu:
            graph(
                mode + "-gpu",
                mode.title() + " GPU",
                GPU_LONG,
                steps(9, ([(GPU_WARM, 20)] if home else []) + GPU_BANDS),
            )
    graph(
        "cpu-hot", "CPU fast response", CPU_FAST, steps(0, [(90, 56), (94, 100)]), FAST
    )
    if hw.gpu:
        graph(
            "gpu-hot",
            "GPU fast response",
            hw.gpu_temp,
            steps(0, [(83, 100)]),
            FAST,
            hw.gpu,
        )
    if with_throttle:
        graph("throttling", "Thermal throttling", BOOST, [[0.0, 0], [100.0, 100]], FAST)
    for mode, uid in PRESETS.items():
        members = [mode + "-cpu"]
        if hw.gpu:
            members.append(mode + "-gpu")
        members.append("cpu-hot")
        if hw.gpu:
            members.append("gpu-hot")
        if with_throttle:
            members.append("throttling")
        profiles.append(
            dict(
                uid=uid,
                name="Blade - " + mode.title(),
                p_type="Mix",
                function_uid="0",
                mix_function_type="Max",
                member_profile_uids=["blade-pad-" + m for m in members],
            )
        )
    return {"custom-sensors": sensors, "functions": functions, "profiles": profiles}
