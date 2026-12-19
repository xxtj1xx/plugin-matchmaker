# Plugin Matchmaker

Plugin Matchmaker is a bar widget and panel for Omarchy 4.6. It reads this
machine's hardware live and sorts the Omarchy plugin store into three lists:

- **Recommended for your gear**: plugins written for a device, brand, maker
  or chip that is actually here, with the matched device named.
- **All compatible**: everything not known to clash with this machine.
- **Won't run on this machine**: plugins written for other hardware, with
  the reason in plain words: "Needs an NVIDIA GPU. This machine has Intel
  Arc Graphics", or "Made for Apple Silicon Macs (aarch64). This is an
  x86_64 …".

Every verdict says why. **Open in store** opens the plugin's store page.
Nothing is installed from the panel.

## Install

Place the repository contents directly under
`~/.config/omarchy/plugins/io.github.xxtj1xx.plugin-matchmaker/`, then run:

```sh
cd "$HOME/.config/omarchy/plugins/io.github.xxtj1xx.plugin-matchmaker" || exit 1
omarchy plugin validate "$PWD"
omarchy-shell shell rescanPlugins
omarchy plugin enable io.github.xxtj1xx.plugin-matchmaker
omarchy bar put io.github.xxtj1xx.plugin-matchmaker --section right
mkdir -p "$HOME/.local/share/applications"
sed "s|@PLUGIN_DIR@|$PWD|g" launcher.desktop.in > "$HOME/.local/share/applications/io.github.xxtj1xx.plugin-matchmaker.desktop"
```

Requirements: the Omarchy shell and Python 3.11 or later. `lspci`,
`lsusb`, `bluetoothctl` and `lpstat` are used when present. Each one is
optional.

## Use

- Click the puzzle piece, or run
  `omarchy-shell shell toggle io.github.xxtj1xx.plugin-matchmaker`.
  Escape, ✕ or a click outside closes it. Ctrl+1/2/3 switch sections.
- **↻ Refresh** downloads the store catalog. Without a refresh the panel
  works offline from the last cached copy, marked **STALE** after a week.
  A failed refresh keeps the cached copy.
- The filter searches names, descriptions and reasons.

## What it detects

All facts come from the running machine. Nothing is assumed, and a probe
that fails leaves that fact unknown rather than guessed.

| Fact | Source |
| --- | --- |
| CPU architecture, maker, model | `uname`, `/proc/cpuinfo` |
| Machine maker, model, laptop/desktop | `/sys/class/dmi/id`, `/proc/device-tree/model` on ARM |
| RAM | `/proc/meminfo` |
| GPU maker and model | `lspci`, or `/sys/class/drm` drivers for SoC GPUs |
| NPU | `/sys/class/accel` |
| USB devices and their classes | `lsusb`, `/sys/bus/usb/devices` |
| Bluetooth devices, paired and connected | `bluetoothctl` |
| Camera, battery, pen, tablet-mode switch, game controllers | `/sys/class/video4linux`, `/sys/class/power_supply`, `/proc/bus/input/devices` |
| Printers | `lpstat -e` |

## How verdicts are made

The store's catalog has no field for hardware requirements, so the matcher
reads each plugin's name and description. It only acts on wording that
states a requirement: "for MSI laptops", "NVIDIA GPU Control", "Built for
aarch64 only", "requires an Apple Silicon Mac". A passing mention is not a
requirement. Examples are "NVIDIA, AMD or Intel GPUs", "optional NVIDIA
mode", "never wakes the NVIDIA GPU", "a machine you can SSH to", "works on
aarch64 and x86_64" and "macOS-style".

- **Won't run here** needs a stated requirement *and* a machine known to
  disagree: architecture, GPU maker, CPU maker or machine maker. When the
  fact can't be read here, the verdict is **No match** with "could not be
  read" instead. A plugin that builds a native Hyprland plugin is flagged on
  non-x86_64 machines, because Hyprland's function hooks only work on x86_64
  (marketplace issue #16633).
- **Fits your gear** means the plugin names a device, brand, maker or chip
  found here. Exact device names rank first, then brands and makers, then
  device classes (headphones, phone, camera, printer, fingerprint reader,
  NPU, controller, pen), then laptop batteries.
- **No match** means the plugin needs a device or brand that isn't here,
  such as AirPods when the paired earbuds are another brand.
- **Compatible** means no hardware requirement is stated, or the hardware is
  elsewhere (an iPad, a 3D printer, a remote host).

These are reading-based estimates, not guarantees. A plugin whose
description leaves out a requirement will list as compatible.

## Privacy

- The hardware inventory is built in memory each time the panel opens and is
  only shown in the panel. It is never written to disk, logged or sent.
- The only network request is a plain HTTPS GET of
  `https://plugins.omarchy.org/catalog.json`, and only when you press
  Refresh. The response is capped at 48 MiB, validated, cut to the fields
  the matcher uses, and cached in
  `~/.cache/io.github.xxtj1xx.plugin-matchmaker/`.
- No accounts, no telemetry. Store text is always shown as plain text.

## Development

```sh
python -B test_matchmaker.py
python -B lint.py
omarchy plugin validate "$PWD"
```

The tests run offline against `fixtures/`: a catalog and four synthetic
machines (an Intel laptop with and without earbuds, an NVIDIA desktop without
Bluetooth, an Apple Silicon Mac). The lint helper runs Qt's `qmllint` with
the shell's `Ui` and `Commons` modules under the virtual `qs` prefix.

## Remove completely

1. Remove the widget from the bar, or its entry in `~/.config/omarchy/shell.json`.
2. Delete `~/.local/share/applications/io.github.xxtj1xx.plugin-matchmaker.desktop`,
   `~/.cache/io.github.xxtj1xx.plugin-matchmaker/` and
   `~/.config/omarchy/plugins/io.github.xxtj1xx.plugin-matchmaker/`.
3. Run `omarchy-shell shell rescanPlugins`.

MIT License.
