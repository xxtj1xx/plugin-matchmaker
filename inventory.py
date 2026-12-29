"""Live hardware inventory. Every fact comes from this machine at runtime.

Each probe is optional: a missing tool, file or permission leaves that part
unknown, never guessed. The inventory stays in memory: it is not cached,
logged or sent anywhere.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

# PCI vendor ids for display controllers.
PCI_VENDORS = {"8086": "intel", "10de": "nvidia", "1002": "amd", "1022": "amd",
               "106b": "apple", "5143": "qualcomm", "1af4": "virtual",
               "15ad": "virtual", "1234": "virtual", "1b36": "virtual", "80ee": "virtual"}
# Kernel DRM drivers for GPUs that are not on PCI (SoCs).
DRM_DRIVERS = {"asahi": "apple", "apple": "apple", "msm": "qualcomm", "panfrost": "arm",
               "panthor": "arm", "lima": "arm", "v3d": "broadcom", "vc4": "broadcom",
               "etnaviv": "vivante", "i915": "intel", "xe": "intel", "amdgpu": "amd",
               "radeon": "amd", "nouveau": "nvidia", "nvidia": "nvidia", "virtio_gpu": "virtual"}
CPU_IMPLEMENTERS = {"0x61": "apple", "0x41": "arm", "0x51": "qualcomm", "0x48": "hisilicon",
                    "0x4e": "nvidia", "0x43": "cavium", "0x46": "fujitsu", "0x6d": "microsoft"}
ARCH = {"amd64": "x86_64", "x64": "x86_64", "arm64": "aarch64", "armv8l": "aarch64"}
# USB vendors whose vendor-specific (class ff) interfaces are fingerprint readers.
FINGERPRINT_USB = {"27c6", "138a", "06cb", "10a5", "1c7a", "2808", "04f3", "298d"}
USB_SERIAL = {"2341": "Arduino", "2a03": "Arduino", "303a": "Espressif", "10c4": "Silicon Labs serial",
              "1a86": "CH340 serial", "0403": "FTDI serial", "2e8a": "Raspberry Pi Pico"}
CHASSIS = {**{n: "laptop" for n in (8, 9, 10, 14)}, **{n: "convertible" for n in (31, 32, 30)},
           **{n: "desktop" for n in (3, 4, 5, 6, 7, 13, 15, 16, 35, 36)}}
BT_ICONS = {"audio-headset": "bluetooth-audio", "audio-headphones": "bluetooth-audio",
            "audio-card": "bluetooth-audio", "input-gaming": "game-controller",
            "phone": "phone", "input-tablet": "drawing-tablet",
            "input-keyboard": "keyboard", "input-mouse": "mouse"}
LIMIT = 64  # devices per bus kept


def run(cmd, timeout=3):
    """Output of a read-only command, or None when it is missing or fails."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return done.stdout if done.returncode == 0 else None


def clean(text, size=80):
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(text or "")).strip()
    return re.sub(r"\s+", " ", text)[:size]


class Probe:
    def __init__(self, root="/", runner=run, machine=None):
        self.root = Path(root)
        self.run = runner
        self.uname = machine or os.uname().machine

    def path(self, rel):
        return self.root / rel.lstrip("/")

    def text(self, rel, size=4096):
        try:
            with self.path(rel).open("rb") as stream:
                return stream.read(size).decode("utf-8", "replace").strip("\x00\n ")
        except OSError:
            return ""

    def glob(self, rel, pattern):
        try:
            return sorted(self.path(rel).glob(pattern))[:256]
        except OSError:
            return []

    # --- system ---
    def cpu(self):
        info = {}
        for line in self.text("/proc/cpuinfo", 65536).splitlines():
            key, _, value = line.partition(":")
            info.setdefault(key.strip(), value.strip())
        arch = ARCH.get(self.uname, self.uname)
        vendor = {"GenuineIntel": "intel", "AuthenticAMD": "amd"}.get(info.get("vendor_id", ""))
        if not vendor:
            vendor = CPU_IMPLEMENTERS.get(info.get("CPU implementer", "").lower(), "")
        model = info.get("model name") or info.get("Model") or info.get("Hardware") or ""
        if not model and vendor == "apple":
            model = "Apple Silicon"
        return dict(arch=clean(arch, 20), vendor=vendor, model=clean(model))

    def machine(self):
        dmi = {k: clean(self.text("/sys/class/dmi/id/" + k)) for k in
               ("sys_vendor", "product_name", "product_family", "chassis_type", "board_vendor")}
        tree = clean(self.text("/proc/device-tree/model"))
        vendor = dmi["sys_vendor"] or dmi["board_vendor"]
        if vendor.lower() in ("to be filled by o.e.m.", "system manufacturer", "default string"):
            vendor = dmi["board_vendor"] if dmi["board_vendor"] != vendor else ""
        if not vendor and tree:
            vendor = tree.split()[0]
        try:
            form = CHASSIS.get(int(dmi["chassis_type"]), "")
        except ValueError:
            form = ""
        product = dmi["product_name"] if dmi["product_name"].lower() not in ("", "system product name", "to be filled by o.e.m.") else tree
        return dict(vendor=vendor, product=product, family=dmi["product_family"], form=form)

    def memory(self):
        match = re.search(r"^MemTotal:\s+(\d+)\s+kB", self.text("/proc/meminfo", 8192), re.M)
        return int(match.group(1)) * 1024 if match else 0

    # --- graphics ---
    def gpus(self):
        found = []
        out = self.run(["lspci", "-nnmm"])
        for line in (out or "").splitlines():
            try:
                fields = shlex.split(line)
            except ValueError:
                continue
            if len(fields) < 4 or not re.search(r"\[(0300|0302|0380)\]", fields[1]):
                continue
            vid = re.search(r"\[([0-9a-f]{4})\]$", fields[2])
            vendor = PCI_VENDORS.get(vid.group(1) if vid else "", "")
            name = re.sub(r"\s*\[[0-9a-f]{4}\]$", "", fields[3])
            maker = re.sub(r"\s*\[[0-9a-f]{4}\]$", "", fields[2])
            found.append(dict(vendor=vendor or clean(maker, 20).lower(), name=clean(maker.split()[0] + " " + name), source="pci"))
        if out is None or not found:
            seen = set()
            for card in self.glob("/sys/class/drm", "card[0-9]*"):
                if "-" in card.name:
                    continue
                dev = card / "device"
                pci = self.text(str(dev.relative_to(self.root) / "vendor"))[2:6] if dev.exists() else ""
                try:
                    driver = os.path.basename(os.readlink(dev / "driver"))
                except OSError:
                    driver = ""
                vendor = PCI_VENDORS.get(pci) or DRM_DRIVERS.get(driver, "")
                key = (vendor, driver)
                if (vendor or driver) and key not in seen:
                    seen.add(key)
                    found.append(dict(vendor=vendor, name=clean(f"{vendor.title() or 'GPU'} ({driver or 'drm'})"), source="drm"))
        return found[:8], out is not None or bool(found)

    def npus(self):
        names = []
        for dev in self.glob("/sys/class/accel", "accel*"):
            try:
                names.append(clean(os.path.basename(os.readlink(dev / "device" / "driver"))))
            except OSError:
                names.append("accelerator")
        return names

    # --- buses ---
    def usb(self):
        names = {}
        for line in (self.run(["lsusb"]) or "").splitlines():
            m = re.match(r"Bus \d+ Device \d+: ID ([0-9a-f]{4}):([0-9a-f]{4})\s*(.*)", line)
            if m:
                names[(m.group(1), m.group(2))] = clean(m.group(3))
        devices = []
        for dev in self.glob("/sys/bus/usb/devices", "*"):
            if ":" in dev.name or dev.name.startswith("usb"):
                continue
            rel = str(dev.relative_to(self.root))
            vid, pid = self.text(rel + "/idVendor"), self.text(rel + "/idProduct")
            if not re.fullmatch(r"[0-9a-f]{4}", vid) or vid == "1d6b":
                continue
            classes = {self.text(str(i.relative_to(self.root)) + "/bInterfaceClass").lower()
                       for i in self.glob(rel, dev.name + ":*")}
            product = self.text(rel + "/product") or ""
            maker = self.text(rel + "/manufacturer") or ""
            name = names.get((vid, pid)) or clean(f"{maker} {product}") or f"USB {vid}:{pid}"
            devices.append(dict(name=clean(name), vid=vid, pid=pid, classes=sorted(c for c in classes if c)))
        if not devices:  # no sysfs (containers): lsusb alone
            devices = [dict(name=n, vid=v, pid=p, classes=[]) for (v, p), n in names.items() if v != "1d6b"]
        return devices[:LIMIT]

    def bluetooth(self):
        listing = self.run(["bluetoothctl", "list"])
        if listing is None or not listing.strip():
            return dict(available=False, devices=[])
        out = self.run(["bluetoothctl", "devices", "Paired"])
        if out is None:
            out = self.run(["bluetoothctl", "paired-devices"]) or ""
        deadline = time.monotonic() + 5
        devices = []
        for line in out.splitlines()[:LIMIT]:
            m = re.match(r"Device ([0-9A-F:]{17}) (.*)", line.strip())
            if not m:
                continue
            remaining = deadline - time.monotonic()
            info = ""
            if remaining > 0:
                info = self.run(["bluetoothctl", "info", m.group(1)], timeout=min(2, remaining)) or ""
            icon = re.search(r"^\s*Icon: (\S+)", info, re.M)
            cod = re.search(r"^\s*Class: (0x[0-9a-f]+)", info, re.M)
            kind = BT_ICONS.get(icon.group(1) if icon else "", "")
            if not kind and cod:  # Class of Device major class
                kind = {0x04: "bluetooth-audio", 0x02: "phone"}.get((int(cod.group(1), 16) >> 8) & 0x1f, "")
            devices.append(dict(name=clean(m.group(2)), kind=kind or "other",
                                connected=bool(re.search(r"^\s*Connected: yes", info, re.M))))
        return dict(available=True, devices=devices)

    def inputs(self):
        blocks = self.text("/proc/bus/input/devices", 262144).split("\n\n")
        result = dict(joysticks=[], pens=[], tablet_switch=False)
        for block in blocks:
            name = re.search(r'^N: Name="(.*)"', block, re.M)
            handlers = re.search(r"^H: Handlers=(.*)", block, re.M)
            name = clean(name.group(1)) if name else ""
            if handlers and re.search(r"\bjs\d+", handlers.group(1)):
                # Absolute pointers can expose a js handler. BTN_JOYSTICK
                # and BTN_GAMEPAD occupy bits 0x120 through 0x13f.
                keys = re.search(r"^B: KEY=([a-fA-F0-9 ]+)$", block, re.M)
                buttons = 0
                if keys:
                    for word in keys.group(1).split():
                        buttons = (buttons << (64 if sys.maxsize > 2**32 else 32)) | int(word, 16)
                game_buttons = (buttons >> 0x120) & 0xffffffff
                pointer = re.search(r"mouse|pointer|touchpad|touchscreen", name, re.I)
                if game_buttons or (not pointer and (not keys or re.search(
                        r"gamepad|controller|joystick|steering wheel|flight stick", name, re.I))):
                    result["joysticks"].append(name)
            if re.search(r"\b(pen|stylus|wacom)\b", name, re.I):
                result["pens"].append(name)
            if re.search(r"tablet mode", name, re.I):
                result["tablet_switch"] = True
        return result

    def cameras(self):
        names = []
        for dev in self.glob("/sys/class/video4linux", "video*"):
            name = clean(self.text(str(dev.relative_to(self.root)) + "/name"))
            if name and not re.search(r"metadata|codec|m2m|decoder|encoder", name, re.I):
                names.append(re.sub(r"\s+\d+$", "", name))
        # One entry per camera rather than per raw capture node.
        named = sorted({n for n in names if not re.search(r"isys|capture", n, re.I)})
        return (named or sorted(set(names)))[:8]

    def battery(self):
        return any(self.text(str(p.relative_to(self.root)) + "/type") == "Battery"
                   and self.text(str(p.relative_to(self.root)) + "/scope") != "Device"
                   for p in self.glob("/sys/class/power_supply", "*"))

    def printers(self):
        out = self.run(["lpstat", "-e"], timeout=2)
        return [clean(p) for p in (out or "").split()][:16]


def classes(inv):
    """Device classes present, each with the device names that prove it."""
    found = {}

    def add(kind, name):
        if name and name not in found.setdefault(kind, []):
            found[kind].append(name)

    for dev in inv["bluetooth"]["devices"]:
        if dev["kind"] != "other":
            add(dev["kind"], dev["name"])
        add("bluetooth", dev["name"])
    for dev in inv["usb"]:
        name, c = dev["name"], dev["classes"]
        if "0e" in c:
            add("webcam", name)
        if "07" in c:
            add("printer", name)
        # Many devices carry an audio interface (webcam mics, controllers).
        # Count only ones that present themselves as audio gear.
        if "01" in c and "0e" not in c and re.search(
                r"headset|headphone|earphone|earbud|speaker|\bdac\b|audio|sound|arctis|hyperx|jabra|wireless receiver", name, re.I) \
                and not re.search(r"controller|gamepad|webcam|camera", name, re.I):
            add("usb-audio", name)
        if dev["vid"] == "056a" or re.search(r"wacom|huion|xp-pen|drawing tablet", name, re.I):
            add("drawing-tablet", name)
        if re.search(r"fingerprint", name, re.I) or (dev["vid"] in FINGERPRINT_USB and "ff" in c):
            add("fingerprint", name)
        if re.search(r"gamepad|game ?controller|joystick|xbox|dualsense|dualshock|8bitdo|joy-con", name, re.I):
            add("game-controller", name)
        if "03" in c and re.search(r"keyboard|mouse|receiver|unifying|trackball", name, re.I):
            add("keyboard-mouse", name)
        if dev["vid"] in ("2833", "28de") and re.search(r"quest|rift|oculus|index|hmd|headset", name, re.I):
            add("vr-headset", name)
        if dev["vid"] in USB_SERIAL:
            add("microcontroller", name)
    for name in inv["inputs"]["joysticks"]:
        add("game-controller", name)
    for name in inv["inputs"]["pens"]:
        add("drawing-tablet", name)
    if inv["inputs"]["tablet_switch"] or inv["machine"]["form"] == "convertible":
        add("convertible", inv["machine"]["product"] or "tablet-mode switch")
    for name in inv["cameras"]:
        add("webcam", name)
    for name in inv["printers"]:
        add("printer", name)
    if inv["battery"]:
        add("battery", inv["machine"]["product"] or "internal battery")
    for name in inv["npus"]:
        add("npu", name)
    for gpu in inv["gpus"]:
        add("gpu-" + gpu["vendor"], gpu["name"])
    return found


def scan(probe=None):
    p = probe or Probe()
    gpus, gpu_known = p.gpus()
    inv = dict(cpu=p.cpu(), machine=p.machine(), ram=p.memory(), gpus=gpus, gpuKnown=gpu_known,
               npus=p.npus(), usb=p.usb(), bluetooth=p.bluetooth(), inputs=p.inputs(),
               cameras=p.cameras(), battery=p.battery(), printers=p.printers())
    inv["classes"] = classes(inv)
    return inv


if __name__ == "__main__":
    import json
    print(json.dumps(scan(), indent=1))
