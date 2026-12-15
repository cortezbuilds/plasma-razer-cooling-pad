# Connect the USB pad to CoolerControl

Skip this guide if CoolerControl already shows a working **Razer Laptop Cooling Pad** with a `fan_target` duty channel. Do not register two controllers for the same fan.

The supplied bridge supports **USB 1532:0f43** on x86-64 Linux. It uses the pad's hidraw control interface, validates acknowledgements and exits on a missing or ambiguous match. The plugin runs commands once per poll. The widget never opens a USB device.

## One-time setup

1. Install the upstream [CoolerControl Custom Device plugin](https://gitlab.com/coolercontrol/cc-plugin-custom-device) for your version of CoolerControl. Review the upstream install instructions and confirm the plugin appears in the CoolerControl UI. The configuration here targets version 0.2.0.
2. Check that the plugin account and group `cc-plugin-user` exist. Review [the Python bridge](../bridge/razer_pad.py) and [the USB rule](../bridge/71-coolercontrol-razer-pad.rules). The rule grants the plugin group read and write access to this pad model's hidraw interfaces. Use the unprivileged plugin account with this rule. Keep the command file and its parent directories owned by root.
3. From the repository root or `/usr/share/doc/plasma-razer-cooling-pad`, install the two reviewed files. Check for any existing local versions first. Reconnect the pad after reloading the rules.

```sh
getent group cc-plugin-user
sudo install -Dm644 bridge/razer_pad.py /usr/local/lib/razer-cooling-pad/razer_pad.py
sudo install -Dm644 bridge/71-coolercontrol-razer-pad.rules /etc/udev/rules.d/71-coolercontrol-razer-pad.rules
sudo udevadm control --reload-rules
```

4. Open **Plugins → Custom Device**. Add one device and one fan channel from [device.json](../bridge/device.json). Preserve unrelated plugin entries. The JSON is a single device example. The exact device label and channel ID are important for discovery.

| Field | Value |
| --- | --- |
| Device ID | `razer-laptop-cooling-pad-0f43` |
| Device label | `Razer Laptop Cooling Pad` |
| Channel ID | `fan_target` |
| Channel label | `Fan USB target (acknowledged duty)` |
| `get_duty` | `/usr/bin/python3 -I /usr/local/lib/razer-cooling-pad/razer_pad.py get-duty` |
| `set_duty` | `/usr/bin/python3 -I /usr/local/lib/razer-cooling-pad/razer_pad.py set-duty {duty}` |

Leave `get_rpm`, manual enable, reset and temperatures empty. Save changes. Restart the daemon if the plugin requests it. Confirm the new channel can be controlled from CoolerControl before configuring the applet. If the pad has never received a speed command after power-up, set a suitable initial fixed duty on **this pad only** to establish a valid acknowledgement.

## Readback and recovery

The pad can acknowledge a requested target in increments of 50 RPM. The plugin maps 0–100% onto a command range of 500–3,200 RPM. Even a 0% command can spin the fan. Hardware may cap the actual speed. The bridge deliberately exposes duty alone because the response carries no tachometer measurement.

If detection fails, check `lsusb -d 1532:0f43`, the plugin log and hidraw permissions. A supported device has one `/input0` control interface. A read-only check after a valid command is

```sh
sudo -u cc-plugin-user /usr/bin/python3 -I /usr/local/lib/razer-cooling-pad/razer_pad.py get-duty
```

To remove the bridge, first restore the earlier pad assignment and check whether it depends on this plugin. Only if nothing relies on the bridge, remove this device in the plugin UI, then remove the installed rule and command file, reload udev rules and reconnect the pad. Leave shared plugin settings intact.

Protocol references include [Benson5650's FanControl plugin](https://github.com/Benson5650/FanControl.RazerCoolingPadPlugin) and [hbmartin's macOS utility](https://github.com/hbmartin/razer-cooling-pad-mac). This repository includes its own Python bridge. The upstream Custom Device plugin is installed separately.
