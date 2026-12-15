"""Authenticated, local-only CoolerControl client and device discovery."""

from pathlib import Path
import getpass
import http.client
import json
import os
import re
import ssl
import stat
import tempfile
from urllib.parse import quote

from policy import Hardware

CONFIG = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "plasma-razer-cooling-pad"
)
TOKEN = CONFIG / "access-token"
STATE = CONFIG / "setup.json"
CERT = Path("/etc/coolercontrol/coolercontrol.crt")
CHANNEL = "fan_target"


class Problem(Exception):
    """Short message safe to display on the desktop."""


def save(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        try:
            f.write(text + "\n")
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def read_token():
    try:
        info = TOKEN.lstat()
        if (
            info.st_uid != os.getuid()
            or not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o077
        ):
            raise Problem("Use an owner-only access-token file with mode 0600.")
        return TOKEN.read_text().strip()
    except OSError as e:
        raise Problem(
            "Run razer-pad login to authorize local CoolerControl access."
        ) from e


class Client:
    def __init__(self, token=None):
        token = read_token() if token is None else token
        if not re.fullmatch(r"cc_[A-Za-z0-9_-]+", token):
            raise Problem("Expected a CoolerControl access token starting with cc_.")
        if not CERT.is_file():
            raise Problem(
                "Enable local HTTPS in CoolerControl. The daemon certificate is missing."
            )
        context = ssl.create_default_context(cafile=str(CERT))
        # Some daemon-generated self-signed leaves lack newer CA extensions.
        # Keep hostname and certificate verification enabled against only this PEM.
        context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
        self.conn = http.client.HTTPSConnection(
            "127.0.0.1", 11987, context=context, timeout=4
        )
        self._headers = {
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def call(self, path, method="GET", body=None):
        try:
            self.conn.request(
                method,
                "/" + path,
                body=json.dumps(body) if body is not None else None,
                headers=self._headers,
            )
            res = self.conn.getresponse()
            data = res.read()
            if res.status in (401, 403):
                raise Problem(
                    "Access denied. Check the token and its permissions with razer-pad login."
                )
            if not 200 <= res.status < 300:
                raise Problem(
                    f"CoolerControl returned HTTP {res.status} for {method} {path.split('/')[0]}."
                )
            return json.loads(data) if data else None
        except ssl.SSLError as e:
            raise Problem(
                "Local CoolerControl TLS verification failed. Check the daemon certificate."
            ) from e
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise Problem(
                "Cannot read the local CoolerControl HTTPS API. Check coolercontrold."
            ) from e


def login():
    token = getpass.getpass("Local CoolerControl access token (hidden): ").strip()
    Client(token).call("devices")
    save(TOKEN, token)


def one(items, why):
    if len(items) != 1:
        raise Problem(why)
    return items[0]


def check_usb(root=Path("/sys/class/hidraw")):
    matches = []
    for path in root.glob("hidraw*/device/uevent"):
        try:
            lines = path.read_text().splitlines()
        except OSError:
            continue
        if "HID_ID=0003:00001532:00000F43" in lines and any(
            line.startswith("HID_PHYS=") and line.endswith("/input0") for line in lines
        ):
            matches.append(path)
    if not matches:
        raise Problem("Connect a Razer Laptop Cooling Pad (USB 1532:0f43).")
    one(matches, "Multiple Razer pads detected. Connect one pad at a time.")


def pad_uid(devices):
    matches = []
    for d in devices:
        if d["type"] != "ServicePlugin" or d["name"] != "Razer Laptop Cooling Pad":
            continue
        speed = (
            d["info"].get("channels", {}).get(CHANNEL, {}).get("speed_options") or {}
        )
        if (
            speed.get("fixed_enabled")
            and speed.get("min_duty") == 0
            and speed.get("max_duty") == 100
        ):
            matches.append(d["uid"])
    return one(
        matches,
        "Expected one Razer Laptop Cooling Pad with fan_target in CoolerControl. Check the Custom Device plugin.",
    )


def discover(devices, cpu_temp=None, gpu_index=None, gpu_temp=None, cpu_only=False):
    pad = pad_uid(devices)

    def of_type(kind):
        return [d for d in devices if d["type"] == kind]

    cpu = one(of_type("CPU"), "Expected a single laptop CPU in CoolerControl.")
    custom = one(of_type("CustomSensors"), "Enable custom sensors in CoolerControl.")

    def channel(device, explicit, kind):
        temps = device["info"]["temps"]
        if explicit:
            if explicit not in temps:
                raise Problem(f"Unknown {kind} channel. Check razer-pad devices.")
            return explicit
        if kind == "CPU":
            choices = [
                key
                for key, info in temps.items()
                if re.search(r"\b(package|tctl)\b", info.get("label", ""), re.I)
            ]
        else:
            choices = [
                key
                for key, info in temps.items()
                if key.lower() in ("gpu temp", "edge")
                or info.get("label", "").lower()
                in ("gpu temp", "gpu temp edge", "edge")
            ]
        return one(
            choices,
            f"Cannot identify one {kind} temperature. Check razer-pad devices and specify the channel.",
        )

    key = channel(cpu, cpu_temp, "CPU")
    gpu = None
    if not cpu_only:
        cards = of_type("GPU")
        if cards or gpu_index is not None or gpu_temp is not None:
            gpu = one(
                [d for d in cards if gpu_index is None or d["type_index"] == gpu_index],
                "Select a GPU index from razer-pad devices or choose --cpu-only.",
            )
    return Hardware(
        pad,
        cpu["uid"],
        key,
        custom["uid"],
        gpu["uid"] if gpu else None,
        channel(gpu, gpu_temp, "GPU") if gpu else None,
    )


def settings(pad):
    return "devices/" + quote(pad, safe="") + "/settings"
