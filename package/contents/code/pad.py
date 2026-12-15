"""CLI and machine-readable interface for the Plasma widget."""

import argparse
import json
from pathlib import Path
import sys
import time

# The launcher runs Python in isolated mode. Add only this installation.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cc
import control


def parser():
    p = argparse.ArgumentParser(
        prog="razer-pad", description="Razer Laptop Cooling Pad for local CoolerControl"
    )
    command = p.add_subparsers(dest="command")
    command.add_parser("login", help="Store a local CoolerControl access token")
    command.add_parser("devices", help="Show available temperature channels")
    setup = command.add_parser(
        "setup", help="Preview or add profiles without switching the pad"
    )
    setup.add_argument(
        "--apply",
        action="store_true",
        help="Add missing definitions and remember the previous setting",
    )
    setup.add_argument(
        "--with-throttle",
        action="store_true",
        help="Include the optional blade-pad.service sensor",
    )
    setup.add_argument("--cpu-temp", help="Exact CPU channel name")
    setup.add_argument("--gpu-index", type=int, help="CoolerControl GPU index")
    setup.add_argument("--gpu-temp", help="Exact GPU channel name")
    setup.add_argument(
        "--cpu-only", action="store_true", help="Skip GPU temperature curves"
    )
    setup.add_argument(
        "--original",
        metavar="UID",
        help="Adopt an active Home/Studio setup with a known previous profile UID",
    )
    status = command.add_parser(
        "status", help="Display speed target, temperatures and status"
    )
    status.add_argument(
        "--history",
        action="store_true",
        help="Include up to ten minutes of recent target changes",
    )
    for cmd in ("home", "studio", "original"):
        command.add_parser(cmd, help="Select " + cmd.title())
    for sub in command.choices.values():
        sub.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    return p


def execute(args):
    opts = vars(args).copy()
    cmd = opts.pop("command") or "status"
    opts.pop("json", None)
    if cmd == "login":
        cc.login()
        return dict(message="Local access token saved. Run razer-pad devices.")
    client = cc.Client()
    if cmd == "devices":
        lines = []
        for d in client.call("devices")["devices"]:
            if d["type"] in ("CPU", "GPU", "ServicePlugin"):
                lines.append(f"{d['type']} {d['type_index']}  {d['name']}")
                for key, info in d["info"].get("temps", {}).items():
                    lines.append(f"  {key!r}  {info.get('label', '')}")
        return dict(message="\n".join(lines))
    if cmd == "setup":
        if opts["cpu_only"] and (
            opts["gpu_temp"] is not None or opts["gpu_index"] is not None
        ):
            raise cc.Problem("Choose either --cpu-only or a GPU.")
        missing = control.setup(client, **opts)
        lines = [route + "  " + control.identifier(item) for route, item in missing]
        if opts["apply"]:
            lines.append(
                f"Verified the definitions. Added {len(missing)}. Pad assignment unchanged."
            )
            lines.append(
                "Wait for the averages to populate, then use razer-pad home or the widget."
            )
        else:
            lines.append(
                f"Preview only. {len(missing)} additions. Repeat with --apply to save setup."
            )
        return dict(message="\n".join(lines))
    if cmd == "status":
        return control.snapshot(client, **opts)
    control.choose(client, cmd)
    return dict(message="Selected " + cmd.title(), mode=cmd)


def display(report):
    if "message" in report:
        print(report["message"])
        return
    print(
        f"{report['mode'].title()}   {report['rpm']:,} RPM USB target ({report['duty']}%)   {report['reason']}"
    )
    for sensor, window in [("cpu", 45), ("gpu", 20)]:
        value = report[sensor]
        avg = report["avg_" + sensor]
        if value is not None:
            print(
                f"{sensor.upper()}   {value:.0f} °C"
                + (f"    {avg:.1f} °C over {window} s" if avg is not None else "")
            )
    if report["cpu_ms"] is not None:
        print(f"CPU throttled for {report['cpu_ms']} ms in 30 s")
    if "changes" in report:
        print(
            f"Last 10 min   {report['changes']} target changes across {len(report['points'])} readings"
        )


def main():
    args = parser().parse_args()
    try:
        result = dict(ok=True, **execute(args))
    except cc.Problem as e:
        result = dict(ok=False, reason=str(e))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
        result = dict(
            ok=False,
            reason="Unexpected local settings or CoolerControl response. Check setup and daemon version.",
        )
    result["checked"] = round(time.time() * 1000)
    if getattr(args, "json", False):
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    elif result["ok"]:
        display(result)
    else:
        print(result["reason"], file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
