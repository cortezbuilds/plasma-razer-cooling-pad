# Razer Cooling Pad for KDE Plasma 6

Keep an external Razer Laptop Cooling Pad at a steady speed through short CPU and GPU spikes. See what raised the target, how often it changed, and whether the processor reported thermal throttling.

<p><img src="docs/dashboard.png" width="418" alt="Home selected on the Plasma widget with a 1,050 RPM target, a ten-minute stepped trace, CPU and GPU temperatures, and a throttle counter"></p>

*Breeze Dark with simulated readings.* The panel shows a static fan and the requested RPM. The chart tracks acknowledged **USB targets**. Actual fan speed and sound pressure are not measured.

- **Home** holds a low 750 RPM target and adds a 1,050 RPM step for everyday warmth.
- **Studio** skips that warm step. Sustained heat, fast temperature responses and optional throttle boosts still apply.
- **Original** restores the pad assignment saved during setup, including a fixed duty or an unassigned channel.

[CoolerControl](https://docs.coolercontrol.org/) runs the curves continuously. The widget can be closed or removed without interrupting them. Only an explicit preset choice changes the external pad assignment. Laptop firmware keeps control of the internal fans.

## Installation

Built for x86-64 CachyOS with KDE Plasma 6. The reference setup uses Plasma 6.8, CoolerControl 5.1.1 and the Custom Device plugin 0.2.0. Other laptop models and sensor combinations need validation. This is an independent project.

1. Connect **one Razer Laptop Cooling Pad** over USB (ID `1532:0f43`). In CoolerControl look for **Razer Laptop Cooling Pad** and a controllable `fan_target` channel. If either is missing, follow the [one-time USB bridge guide](docs/bridge.md). Keep a single controller in charge of the pad.
2. Check local HTTPS, one-second polling and **Apply on boot** in CoolerControl. Enable custom sensors. Setup checks these assumptions and leaves global settings alone.
3. Build from the repository root as a regular user with `git` and `base-devel` installed. Review the [local PKGBUILD](PKGBUILD) first.

```sh
git clone https://github.com/cortezbuilds/plasma-razer-cooling-pad.git
cd plasma-razer-cooling-pad
makepkg -si
```

This installs the widget, `razer-pad` command and an inactive user service. It also places bridge examples under `/usr/share/doc/plasma-razer-cooling-pad/`. It never installs USB rules, starts a sensor, or adds the widget to your panel automatically.

### Configure once

Under **Access → Access Tokens** in CoolerControl, create a dedicated token with **Write Access** for setup and switching. Enter it at the hidden prompt. A read-only token can monitor a configured pad.

```sh
razer-pad login
razer-pad devices
razer-pad setup
```

`setup` previews the additions. Choose [optional throttle tracking](#optional-throttle-tracking) **before** applying the setup if you want to use hardware counters. The default uses temperature alone and requires no background user service.

```sh
razer-pad setup --apply
# Let CoolerControl collect readings, then select Home.
razer-pad home
razer-pad status --history
```

Right-click the Plasma panel or desktop, select **Add Widgets**, search for **Razer Cooling Pad**, and add it. Profile clicks and the CLI use the same checks. To switch from a terminal use `razer-pad studio`, `razer-pad home` or `razer-pad original`.

**Sensor selection.** Automatic discovery looks for one CPU package or Tctl channel and a GPU core temperature. It refuses ambiguous devices. Use the channel names and GPU index printed by `razer-pad devices`, for example `razer-pad setup --gpu-index 2 --gpu-temp 'GPU Temp' --cpu-temp temp1`. Use `--cpu-only` to omit GPU temperature curves. Repeat the same options with `--apply`. If CoolerControl lists no GPU, setup uses CPU temperatures alone.

**Existing profiles.** Setup compares all required definitions first. It adds only missing entries and stops on a conflicting ID. Rerunning the same setup preserves the recorded original. After a partial failure, fix the error and rerun the same command. If you already run these exact Home or Studio profiles and have no applet state, add `--original PREVIOUS_PROFILE_UID` on the initial preview and apply. Use the actual earlier profile ID, with `--with-throttle` if appropriate. This avoids switching away from the active preset during adoption.

### Optional throttle tracking

The user service samples Linux Intel package throttling time and, when supported, NVIDIA thermal slowdown counters. It runs without a CoolerControl token or direct USB access. It only supplies extra demand. Temperature curves remain active.

```sh
systemctl --user enable --now blade-pad.service
systemctl --user status blade-pad.service
razer-pad setup --with-throttle
razer-pad setup --with-throttle --apply
razer-pad home
```

Use this option on a single-user laptop with at least one working counter. An existing user unit with the same name takes precedence over the system package. Check `systemctl --user cat blade-pad.service` before enabling it. The sensor requires a running user session. On logout or if the file disappears, CoolerControl 5.1.1 can request full speed after its missing-input tolerance expires. Choose temperature-only setup for always-on or shared systems. Restore **Original** before disabling the service.

### Per-user install or portable archive

Alternatively install `python` (3.11+), `kpackage`, `kirigami`, `plasma5support`, Plasma 6 and CoolerControl. From the checkout, `make install` installs a user widget and `~/.local/bin/razer-pad`. Add that directory to your PATH. For optional tracking, `make install-sensor` installs a user unit in the default XDG directories and refuses to replace an existing unit. Then follow the configuration steps above.

`make package` builds `dist/plasma-razer-cooling-pad.plasmoid`. To install just this archive use `kpackagetool6 -t Plasma/Applet -i dist/plasma-razer-cooling-pad.plasmoid`. Substitute `-u` to update. The archive embeds the Python helper. Without the launcher, run it directly, for example

```sh
python3 -IB ~/.local/share/plasma/plasmoids/com.cortezbuilds.razercoolingpad/contents/code/pad.py login
```

Choose one installation method. A per-user copy can shadow a system package.

## How it works

The highest demand wins. Daily work uses a 45-second CPU average and a 20-second GPU average. The everyday function slows increases and delays decreases. A separate six-second CPU average and the current GPU temperature can request more cooling quickly. These are tuning choices for the reference laptop, not universal thermal limits.

| USB target | Duty | CPU average reaches | GPU average reaches |
| ---: | ---: | ---: | ---: |
| 750 RPM | 9% | baseline | baseline |
| 1,050 RPM (Home only) | 20% | 68 °C | 52 °C |
| 1,500 RPM | 37% | 81 °C | 64 °C |
| 2,000 RPM | 56% | 86 °C | 71 °C |
| 2,550 RPM | 76% | 90 °C | 76 °C |
| 3,200 RPM | 100% | 93 °C | 80 °C |

The fast CPU curve requests 56% at 90 °C and 100% at 94 °C. The fast GPU curve requests 100% at 83 °C. The explanation on the dashboard estimates the dominant input from the current readings. Damping may hold a higher target after a spike.

The optional service takes **deltas** of the [Intel package time counter](https://docs.kernel.org/admin-guide/thermal/intel_thermal_throttle.html) on CPU 0. The first matching threshold in [the policy](package/contents/code/throttle.py) sets an extra floor, starting at 350 ms in 10 seconds or 800 ms in 30 seconds.

On a single active NVIDIA card, the service checks [thermal counters](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlFieldValueEnums.html) and [clock events](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlClocksEventReasons.html). Thermal events normally request 100% for ten seconds. Hardware thermal events and increases in thermal policy time take priority.

Some drivers count power-cap time as software thermal time. The service compares the exact increases between samples when event flags are available. The totals can have a fixed offset after reboot if the counters started at different times. When totals differ or both software flags are active, discounting the matching increases requires additional evidence.

- A software thermal flag can be discounted only when paired with software power capping and no other flags.
- Both counters advance together. Hardware thermal time and the separate thermal policy counter stay flat.
- Two consecutive GPU readings are below the first Home warm step (52 °C). The same check applies to memory temperature when the card supports it.

This is a heuristic for conflicting telemetry. A missing core reading or thermal policy counter keeps the combined flag boost active. Unsupported counters stay unavailable. The service skips a sleeping GPU and resets history after a sampling gap. The file sensor named **Pad throttle demand index** represents a percentage even though CoolerControl displays it as a temperature.

## Troubleshooting and rollback

- **No reading** — Check power, USB, the plugin and the last acknowledged target. If necessary set one suitable initial manual duty on the external pad in CoolerControl. The helper requires current CPU and selected GPU readings.
- **Preset refused** — Wait for temperatures below 90 °C CPU and 75 °C GPU. Verify the averages, bridge and optional service. If a separate setting is active, use CoolerControl to return to a known assignment first. The widget refuses to overwrite a different active configuration.
- **Credentials** — The helper uses only the loopback [CoolerControl API](https://docs.coolercontrol.org/development/rest) on HTTPS port 11987 with `/etc/coolercontrol/coolercontrol.crt`. It stores a token and setup record in owner-only files in `~/.config/plasma-razer-cooling-pad/` (or `$XDG_CONFIG_HOME`). The token grants daemon access. Keep it private and revoke it under Access when finished.
- **Restore** — Run `razer-pad original` and verify the assignment in CoolerControl. An unassigned channel releases daemon control and may leave the last speed on the pad. If the applet cannot connect, select the previous setting directly in CoolerControl.
- **Uninstall** — Restore first. Disable the optional sensor if used with `systemctl --user disable --now blade-pad.service`. Remove the package with `sudo pacman -R plasma-razer-cooling-pad` or the user widget with `kpackagetool6 -t Plasma/Applet -r com.cortezbuilds.razercoolingpad`. For a user install, remove only the launcher and unit you installed. Revoke the token. Remove the local state directory only after verifying the restore. CoolerControl definitions are deliberately retained because other channels can reference them. If unused, remove the two mixes, then their graphs, functions and custom sensors through CoolerControl.

## Development

`make test` runs hardware-free tests using the Python standard library. `make check` adds Qt 6 `qmllint` and ShellCheck. `make preview` uses PySide6 with mock data and checks a Studio click, a CPU-only laptop and loss of connection. The [Plasma widget guide](https://develop.kde.org/docs/plasma/widget/setup/) and [testing tools](https://develop.kde.org/docs/plasma/widget/testing/) cover local development.

[MIT license](LICENSE) · Unofficial project, independent of Razer, KDE and CoolerControl.
