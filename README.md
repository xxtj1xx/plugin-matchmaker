# Plugin Matchmaker 1.3.0

Find Omarchy plugins that fit your hardware, check for newer versions and compare options before opening the store. Matchmaker reads local hardware and plugin manifests. It never installs or updates plugins.

![Plugin Matchmaker with sample hardware, installed versions and favorites](preview.jpg)

## What's new in 1.3

1. **Installed and Updates** match store IDs against local manifests. Installed includes disabled plugins. Updates shows newer stable numeric versions, including versions such as 1.10 after 1.9. Unknown versions, prereleases and nonnumeric versions do not trigger update claims. An update badge says nothing about whether the store has verified that version.
2. **Saved** keeps your favorite plugin IDs between sessions. Select Save on a listing and select Saved again to remove it. Only favorites present in the current catalog appear. Conflicts and store warnings remain visible.
3. **Changes** shows new listings and version changes since the previous successful refresh. The first successful download establishes a baseline. A failed request leaves that baseline intact. Version changes include rollbacks.
4. **Search and filters** cover IDs, tags, authors, descriptions, plugin kinds and hardware explanations. Combine a category with Store ready or Manual setup. Store ready requires both Available status and a ready compatibility check. Switch between match order and alphabetical order.
5. **Compare** holds two or three selections across views. Select Compare on each listing, then use the bottom button to see hardware reasons, store checks, versions, categories, authors and descriptions side by side. Back keeps your choices. Clear resets them.

## Reading the results

Recommended highlights matches. Browse also includes general listings and unconfirmed devices. Conflicts covers hardware mismatches. Store failures separates failed marketplace checks, even when the hardware appears to fit. Manual setup and reported issues are shown separately from the hardware estimate.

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
  Escape, ✕ or a click outside closes it. Ctrl+1 through Ctrl+5 switch sections.
- **↻ Refresh** downloads the store catalog. Without a refresh the panel
  works offline from the last cached copy, marked **STALE** after a week.
  A failed refresh keeps the cached copy.
- Choose Show in the hardware summary to expand the local inventory. Store links open in your default browser.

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

- **Hardware conflict** needs a stated requirement *and* a machine known to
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

The matcher distinguishes laptop batteries from external power equipment and accessories. A virtual pointer with a joystick handler does not by itself establish gamepad support. Specific product families and models can further narrow a match.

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
- Favorites are stored as IDs under `$XDG_STATE_HOME/io.github.xxtj1xx.plugin-matchmaker/favorites.json` (default state directory `~/.local/state`). The store cache holds public catalog fields and change labels only. Installed versions and hardware details stay in memory.
- No accounts, no telemetry. Store text is always shown as plain text.

## Development

```sh
python -B -m unittest discover
python -B tests/panel_test.py
python -B lint.py
omarchy plugin validate "$PWD"
```

The Qt panel tests require qmltestrunner and use simulated shell services. The Python tests run offline against `fixtures/`: a catalog and four synthetic
machines (an Intel laptop with and without earbuds, an NVIDIA desktop without
Bluetooth, an Apple Silicon Mac). The lint helper runs Qt's `qmllint` with
the shell's `Ui` and `Commons` modules under the virtual `qs` prefix.

## Remove completely

1. Remove the widget from the bar, or its entry in `~/.config/omarchy/shell.json`.
2. Delete `~/.local/share/applications/io.github.xxtj1xx.plugin-matchmaker.desktop`,
   `~/.cache/io.github.xxtj1xx.plugin-matchmaker/`,
   `~/.local/state/io.github.xxtj1xx.plugin-matchmaker/` and
   `~/.config/omarchy/plugins/io.github.xxtj1xx.plugin-matchmaker/`.
3. Run `omarchy-shell shell rescanPlugins`.

MIT License.
