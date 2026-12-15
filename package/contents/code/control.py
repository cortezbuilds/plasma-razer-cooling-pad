"""Plan additions without changing assignments. Only choose() switches the pad."""

from dataclasses import asdict
from datetime import datetime
import json
import time
from urllib.parse import quote

import cc
from cc import Problem
from policy import BOOST, CPU_FAST, CPU_LONG, GPU_LONG, Hardware, PRESETS, build, rpm
from throttle import RUN, now


def telemetry():
    try:
        data = json.loads((RUN / "state.json").read_text())
        if (
            0 <= now() - data["boottime"] < 5
            and data["demand"] in (0, 37, 56, 76, 100)
            and int((RUN / "demand").read_text()) == data["demand"] * 1000
        ):
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return {}


def assignment(client, pad):
    entries = [
        s
        for s in client.call(cc.settings(pad))["settings"]
        if s["channel_name"] == cc.CHANNEL
    ]
    if not entries:
        return {}
    entry = cc.one(entries, "Multiple pad channel settings. Check CoolerControl.")
    setting = {k: v for k, v in entry.items() if k != "channel_name" and v is not None}
    if set(setting) == {"profile_uid"} and isinstance(setting["profile_uid"], str):
        return setting
    if (
        set(setting) == {"speed_fixed"}
        and isinstance(setting["speed_fixed"], int)
        and 0 <= setting["speed_fixed"] <= 100
    ):
        return setting
    if not setting:
        return {}
    raise Problem(
        "Unsupported pad setting. Choose a fixed duty or profile in CoolerControl."
    )


def load():
    if not cc.STATE.exists():
        raise Problem(
            "Run razer-pad setup to preview the profiles, then razer-pad setup --apply."
        )
    return json.loads(cc.STATE.read_text())


def identify(setting, saved):
    if setting == saved["original"]:
        return "original"
    return next(
        (k for k, v in PRESETS.items() if setting == {"profile_uid": v}), "other"
    )


def check_config(client):
    options = client.call("settings")
    if options["poll_rate"] != 1.0 or not options["apply_on_boot"]:
        raise Problem(
            "These curves require 1 s polling and Apply on boot in CoolerControl."
        )


def identifier(item):
    return item.get("uid", item.get("id"))


def plan(client, hw, saved):
    """Check all collisions before the first POST. Ignore daemon-generated fields."""
    missing = []
    for route, items in build(hw, saved["with_throttle"]).items():
        existing = {
            identifier(x): x for x in client.call(route)[route.replace("-", "_")]
        }
        for obj in items:
            key = identifier(obj)
            if key not in existing:
                missing.append((route, obj))
            elif any(existing[key].get(k) != v for k, v in obj.items()):
                raise Problem(
                    f"Conflicting {route} entry {key}. No existing definition will be overwritten."
                )
        prior = saved["original"].get("profile_uid")
        if route == "profiles" and prior and prior not in existing:
            raise Problem("The previous profile is missing. Check CoolerControl.")
    return missing


def timestamp(sample):
    return datetime.fromisoformat(sample["timestamp"]).timestamp()


def samples(client, hw, custom=True):
    latest = {
        d["uid"]: d["status_history"][-1]
        for d in client.call("status")["devices"]
        if d["status_history"]
    }
    for uid in (hw.pad, hw.cpu, hw.gpu, hw.custom if custom else None):
        if uid and (uid not in latest or abs(time.time() - timestamp(latest[uid])) > 6):
            raise Problem(
                "Waiting for fresh pad and temperature readings from CoolerControl."
            )

    def temp(uid, name):
        return next(
            (s["temp"] for s in latest[uid].get("temps", []) if s["name"] == name), None
        )

    cpu = temp(hw.cpu, hw.cpu_temp)
    gpu = temp(hw.gpu, hw.gpu_temp) if hw.gpu else None
    for value in [cpu] + ([gpu] if hw.gpu else []):
        if value is None or not 1 <= value <= 125:
            raise Problem(
                "Missing or implausible temperature. Check the selected sensors."
            )
    duty = next(
        (
            x.get("duty")
            for x in latest[hw.pad].get("channels", [])
            if x["name"] == cc.CHANNEL
        ),
        None,
    )
    if duty is None or not 0 <= duty <= 100:
        raise Problem(
            "No pad target. Check USB and set an initial pad speed in CoolerControl."
        )
    values = (
        {s["name"]: s["temp"] for s in latest[hw.custom]["temps"]} if custom else {}
    )
    return cpu, gpu, values, round(duty)


def service_check():
    sensor = telemetry()
    if not sensor or (sensor.get("cpu_ms") is None and sensor.get("gpu_ns") is None):
        raise Problem(
            "No active thermal counters. Check blade-pad.service or use temperature-only setup."
        )
    return sensor


def setup(client, *, apply=False, original=None, with_throttle=False, **options):
    cc.check_usb()
    hw = cc.discover(client.call("devices")["devices"], **options)
    check_config(client)
    samples(client, hw, custom=False)
    if with_throttle:
        service_check()
    current = assignment(client, hw.pad)
    if cc.STATE.exists():
        saved = load()
        if (
            saved["hardware"] != asdict(hw)
            or saved["with_throttle"] != with_throttle
            or original is not None
        ):
            raise Problem(
                "Existing setup differs. Reuse the initial options and keep the saved original."
            )
        if identify(current, saved) == "other":
            raise Problem("Another pad setting is active. Check CoolerControl.")
    else:
        if current.get("profile_uid") in PRESETS.values():
            if not original or original in PRESETS.values():
                raise Problem(
                    "An existing preset is active. Specify the previous profile UID with --original."
                )
            prior = {"profile_uid": original}
        else:
            if original is not None:
                raise Problem(
                    "--original is only for adopting an active Home or Studio preset."
                )
            prior = current
        saved = dict(hardware=asdict(hw), with_throttle=with_throttle, original=prior)
    missing = plan(client, hw, saved)
    if apply:
        if not cc.STATE.exists():
            cc.save(cc.STATE, json.dumps(saved, indent=2))
        for route, item in missing:
            client.call(route, "POST", item)
        if plan(client, hw, saved):
            raise Problem("Incomplete definitions. Rerun setup with the same options.")
        if assignment(client, hw.pad) != current:
            raise Problem(
                "The pad assignment changed during setup. Check CoolerControl."
            )
    return missing


def hardware(client, saved):
    cc.check_usb()
    hw = Hardware(**saved["hardware"])
    if cc.pad_uid(client.call("devices")["devices"]) != hw.pad:
        raise Problem("The connected pad does not match the saved setup.")
    return hw


def check_inputs(hw, temps, with_throttle):
    for name in [CPU_LONG, CPU_FAST] + ([GPU_LONG] if hw.gpu else []):
        if temps.get(name) is None or not 1 <= temps[name] <= 125:
            raise Problem(
                "Waiting for the pad temperature averages. Check custom sensors."
            )
    if with_throttle and temps.get(BOOST) != service_check()["demand"]:
        raise Problem(
            "Throttle readings disagree. Wait for the next poll and check the service."
        )


def choose(client, mode):
    if mode not in (*PRESETS, "original"):
        raise Problem("Unknown profile.")
    saved = load()
    hw = hardware(client, saved)
    current = assignment(client, hw.pad)
    before = identify(current, saved)
    if before == "other":
        raise Problem("Another setting is active. Switch back in CoolerControl first.")
    if mode == before:
        return
    if mode == "original":
        dest = saved["original"]
    else:
        check_config(client)
        if plan(client, hw, saved):
            raise Problem("Incomplete definitions. Rerun setup with the same options.")
        cpu, gpu, values, _ = samples(client, hw)
        check_inputs(hw, values, saved["with_throttle"])
        if cpu >= 90 or (gpu is not None and gpu >= 75):
            raise Problem("Wait for a cooler moment before changing presets.")
        dest = {"profile_uid": PRESETS[mode]}
    if assignment(client, hw.pad) != current:
        raise Problem("Pad assignment changed. Refresh before trying again.")
    cc.check_usb()
    endpoint = (
        "profile"
        if "profile_uid" in dest
        else "manual"
        if "speed_fixed" in dest
        else "reset"
    )
    client.call(
        cc.settings(hw.pad) + "/" + cc.CHANNEL + "/" + endpoint, "PUT", dest or None
    )
    if assignment(client, hw.pad) != dest:
        raise Problem("Could not confirm the requested setting. Check CoolerControl.")


def history_data(client, pad):
    path = "status/" + quote(pad, safe="") + "/channels/" + cc.CHANNEL + "?all=true"
    end = time.time()
    data = []
    for sample in client.call(path)["status_history"][-610:]:
        stamp = timestamp(sample)
        if 0 <= end - stamp <= 600:
            for c in sample.get("channels", []):
                if c["name"] == cc.CHANNEL and c.get("duty") is not None:
                    data.append([round(end - stamp, 1), round(c["duty"])])
    changes = sum(a[1] != b[1] and a[0] - b[0] < 2.5 for a, b in zip(data, data[1:]))
    return dict(points=data, changes=changes)


def expected(points, t):
    for (a, lo), (b, hi) in zip(points, points[1:]):
        if t < b:
            return round(lo + (hi - lo) * (t - a) / (b - a))
    return points[-1][1]


def explain(mode, hw, with_throttle, values, gpu, duty, sensor):
    if mode == "other":
        return "Another setting is active in CoolerControl"
    if mode == "original":
        return "Following the previous CoolerControl setting"
    graphs = {g["uid"]: g for g in build(hw, with_throttle)["profiles"]}
    reasons = {
        CPU_LONG: "Sustained CPU warmth",
        GPU_LONG: "Sustained GPU warmth",
        CPU_FAST: "Rapid CPU heating",
        BOOST: sensor.get("reason", "Recent throttling"),
    }
    scores = []
    for uid in graphs[PRESETS[mode]]["member_profile_uids"]:
        graph = graphs[uid]
        source = graph["temp_source"]
        key = source["temp_name"]
        fast_gpu = source["device_uid"] == hw.gpu
        temp = gpu if fast_gpu else values[key]
        scores.append(
            (
                expected(graph["speed_profile"], temp),
                "High GPU temperature" if fast_gpu else reasons[key],
            )
        )
    target, reason = max(scores, key=lambda x: x[0])
    if duty > target + 1:
        return "Easing down after a warmer spell"
    if target <= 9:
        return "Quiet baseline"
    return reason


def snapshot(client, history=False):
    saved = load()
    hw = hardware(client, saved)
    mode = identify(assignment(client, hw.pad), saved)
    cpu, gpu, values, duty = samples(client, hw)
    sensor = telemetry() if saved["with_throttle"] else {}
    try:
        check_inputs(hw, values, saved["with_throttle"])
        reason = explain(mode, hw, saved["with_throttle"], values, gpu, duty, sensor)
        ready = mode != "other"
    except Problem as e:
        reason = str(e)
        ready = False
    data = dict(
        mode=mode,
        ready=ready,
        reason=reason,
        duty=duty,
        rpm=rpm(duty),
        cpu=cpu,
        gpu=gpu,
        avg_cpu=values.get(CPU_LONG),
        avg_gpu=values.get(GPU_LONG) if hw.gpu else None,
        with_throttle=saved["with_throttle"],
        cpu_ms=sensor.get("cpu_30s"),
        gpu_online=sensor.get("gpu_ns") is not None,
        demand=sensor.get("demand"),
    )
    if history:
        data.update(history_data(client, hw.pad))
    return data
