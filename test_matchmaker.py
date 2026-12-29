"""Offline regression tests. Run python -B test_matchmaker.py in this directory."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

import inventory
import matcher
import matchmaker
import store

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "fixtures"


def machine(name):
    inv = json.loads((FIXTURES / "inventories" / (name + ".json")).read_text())
    inv["classes"] = inventory.classes(inv)
    return inv


def catalog():
    return store.parse((FIXTURES / "catalog.json").read_bytes())["plugins"]


class MatcherTests(unittest.TestCase):
    def setUp(self):
        self.plugins = {p["id"]: p for p in catalog()}

    def judge(self, plugin_id, inv):
        return matcher.verdict(self.plugins[plugin_id], inv)

    def test_bluetooth_audio_with_earbuds_present(self):
        v, why, device, _ = self.judge("fx.earbuds", machine("intel-laptop-earbuds"))
        self.assertEqual((v, device), ("fits", "Galaxy Buds2 Pro"))
        self.assertIn("Galaxy Buds2 Pro", why)

    def test_bluetooth_audio_with_earbuds_absent(self):
        v, why, device, _ = self.judge("fx.earbuds", machine("intel-laptop-no-earbuds"))
        self.assertEqual((v, device), ("nomatch", ""))
        self.assertIn("None was detected", why)

    def test_bluetooth_audio_without_adapter_is_not_a_warning(self):
        v, why, _, _ = self.judge("fx.earbuds", machine("desktop-nvidia-no-bluetooth"))
        self.assertEqual(v, "nomatch")
        self.assertIn("No Bluetooth adapter", why)

    def test_brand_plugin_needs_that_brand(self):
        v, why, _, _ = self.judge("fx.airpods", machine("intel-laptop-earbuds"))
        self.assertEqual(v, "nomatch")
        self.assertIn("different brand", why)
        v, _, device, strength = self.judge("fx.airpods", machine("mac-arm"))
        self.assertEqual((v, device, strength), ("fits", "AirPods Pro", 3))

    def test_nvidia_only_on_intel_igpu_wont_run(self):
        v, why, _, _ = self.judge("fx.nvidia", machine("intel-laptop-earbuds"))
        self.assertEqual(v, "wontrun")
        self.assertIn("NVIDIA", why)
        self.assertIn("Intel Meteor Lake", why)
        v, _, device, _ = self.judge("fx.nvidia", machine("desktop-nvidia-no-bluetooth"))
        self.assertEqual((v, device), ("fits", "NVIDIA AD104 [GeForce RTX 4070]"))

    def test_mentions_are_not_requirements(self):
        intel = machine("intel-laptop-earbuds")
        for plugin_id in ("fx.gpu-meter", "fx.optional-nvidia", "fx.never-nvidia", "fx.remote-nvidia"):
            with self.subTest(plugin_id):
                self.assertNotEqual(self.judge(plugin_id, intel)[0], "wontrun")

    def test_unknown_gpu_is_unconfirmed_not_wont_run(self):
        inv = machine("intel-laptop-earbuds")
        inv.update(gpus=[], gpuKnown=False)
        v, why, _, _ = self.judge("fx.nvidia", inv)
        self.assertEqual(v, "nomatch")
        self.assertIn("unconfirmed", why)

    def test_arm_only_on_x86_wont_run(self):
        x86 = machine("intel-laptop-earbuds")
        for plugin_id in ("fx.arm-only", "fx.apple-silicon"):
            with self.subTest(plugin_id):
                v, why, _, _ = self.judge(plugin_id, x86)
                self.assertEqual(v, "wontrun")
                self.assertIn("x86_64", why)
        self.assertNotEqual(self.judge("fx.arm-only", machine("mac-arm"))[0], "wontrun")
        self.assertEqual(self.judge("fx.apple-silicon", machine("mac-arm"))[0], "fits")

    def test_x86_only_on_arm_wont_run(self):
        self.assertEqual(self.judge("fx.x86-only", machine("mac-arm"))[0], "wontrun")
        self.assertNotEqual(self.judge("fx.x86-only", machine("intel-laptop-earbuds"))[0], "wontrun")

    def test_both_architectures_listed_is_no_requirement(self):
        for name in ("mac-arm", "intel-laptop-earbuds"):
            self.assertEqual(self.judge("fx.both-arch", machine(name))[0], "compatible")

    def test_native_hyprland_plugin_on_arm_issue_16633(self):
        v, why, _, _ = self.judge("fx.hypr-native", machine("mac-arm"))
        self.assertEqual(v, "wontrun")
        self.assertIn("#16633", why)
        self.assertEqual(self.judge("fx.hypr-native", machine("intel-laptop-earbuds"))[0], "compatible")

    def test_machine_maker(self):
        v, why, _, _ = self.judge("fx.msi", machine("intel-laptop-earbuds"))
        self.assertEqual(v, "wontrun")
        self.assertIn("LENOVO", why)
        self.assertEqual(self.judge("fx.msi", machine("desktop-nvidia-no-bluetooth"))[0], "fits")

    def test_cpu_vendor(self):
        self.assertEqual(self.judge("fx.ryzen", machine("intel-laptop-earbuds"))[0], "wontrun")
        self.assertEqual(self.judge("fx.ryzen", machine("desktop-nvidia-no-bluetooth"))[0], "fits")

    def test_brand_words_without_hardware_meaning(self):
        intel = machine("intel-laptop-earbuds")
        for plugin_id in ("fx.mac-style", "fx.todo", "fx.mpris"):
            with self.subTest(plugin_id):
                self.assertEqual(self.judge(plugin_id, intel)[0], "compatible")

    def test_device_classes(self):
        desktop, laptop = machine("desktop-nvidia-no-bluetooth"), machine("intel-laptop-earbuds")
        self.assertEqual(self.judge("fx.controller", desktop)[0], "fits")
        self.assertEqual(self.judge("fx.controller", laptop)[0], "nomatch")
        self.assertEqual(self.judge("fx.webcam", laptop)[0], "fits")
        self.assertEqual(self.judge("fx.webcam", desktop)[0], "nomatch")
        self.assertEqual(self.judge("fx.never-nvidia", laptop)[2], "ThinkPad X1 Carbon Gen 12")
        self.assertEqual(self.judge("fx.never-nvidia", desktop)[0], "nomatch")

    def test_phone_as_webcam_needs_a_phone(self):
        v, why, _, _ = self.judge("fx.phone-webcam", machine("intel-laptop-earbuds"))
        self.assertEqual(v, "nomatch")
        self.assertIn("phone", why)

    def test_hardware_elsewhere_is_compatible(self):
        v, why, _, _ = self.judge("fx.bambu", machine("intel-laptop-earbuds"))
        self.assertEqual(v, "compatible")
        self.assertIn("can't be checked", why)

    def test_generic_plugin(self):
        for name in ("intel-laptop-earbuds", "desktop-nvidia-no-bluetooth", "mac-arm"):
            v, why, device, _ = self.judge("fx.generic", machine(name))
            self.assertEqual((v, why, device), ("compatible", "No hardware requirement stated.", ""))

    def test_battery_scope_and_model(self):
        inv = machine("intel-laptop-earbuds")
        for name in ("Tesla", "UPS (NUT)", "T480 Batteries", "ZMK keyboard", "Solar inverter"):
            with self.subTest(name):
                description = "ThinkPad T480 batteries" if name.startswith("T480") else "Battery monitor"
                self.assertNotEqual(matcher.verdict(dict(name=name, description=description), inv)[0], "fits")
        self.assertEqual(matcher.verdict(dict(name="Power", description="Laptop battery health"), inv)[0], "fits")
        inv["machine"]["product"] = "ThinkPad T480"
        self.assertEqual(matcher.verdict(dict(name="T480 Batteries", description="ThinkPad T480 batteries"), inv)[0], "fits")

    def test_thinkpad_model_and_generation(self):
        inv = machine("intel-laptop-earbuds")
        yoga = dict(name="Yoga 260 Fold", description="Tablet mode for the Lenovo ThinkPad Yoga 260")
        self.assertEqual(matcher.verdict(yoga, inv)[0], "nomatch")
        row = dict(name="Power Center", description="Power center for ThinkPad T14 Gen 1 with AMD Ryzen 7 PRO 4750U only.")
        self.assertEqual(matcher.verdict(row, inv)[0], "nomatch")
        inv["machine"].update(product="ThinkPad T14 Gen 1", family="ThinkPad T14")
        self.assertEqual(matcher.verdict(row, inv)[0], "nomatch")
        inv["cpu"].update(vendor="amd", model="AMD Ryzen 7 PRO 4750U")
        self.assertEqual(matcher.verdict(row, inv)[0], "fits")
        inv["machine"]["product"] = "ThinkPad T14 Gen 2"
        self.assertEqual(matcher.verdict(row, inv)[0], "nomatch")

    def test_same_maker_different_family(self):
        inv = machine("intel-laptop-earbuds")
        row = dict(name="Legion Control", description="Power modes for Lenovo Legion and LOQ laptops")
        self.assertEqual(matcher.verdict(row, inv)[0], "nomatch")
        inv["machine"].update(product="Legion 5", family="Legion")
        self.assertEqual(matcher.verdict(row, inv)[0], "fits")

    def test_controller_brand(self):
        inv = machine("desktop-nvidia-no-bluetooth")
        row = dict(name="8BitDo Retro", description="Game controller")
        self.assertEqual(matcher.verdict(row, inv)[0], "nomatch")
        inv["classes"]["game-controller"].append("8BitDo Pro")
        self.assertEqual(matcher.verdict(row, inv)[0], "fits")

    def test_empty_catalog(self):
        result = matcher.match([], machine("intel-laptop-earbuds"))
        self.assertEqual(result["results"], [])
        self.assertEqual(result["counts"], dict(fits=0, compatible=0, nomatch=0, wontrun=0, failed=0))

    def test_every_verdict_has_a_reason_and_store_link(self):
        for name in ("intel-laptop-earbuds", "intel-laptop-no-earbuds", "desktop-nvidia-no-bluetooth", "mac-arm"):
            result = matcher.match(catalog(), machine(name))
            self.assertEqual(sum(result["counts"].values()), len(result["results"]))
            for row in result["results"]:
                self.assertTrue(row["why"], row["id"])
                self.assertTrue(row["url"].startswith(store.STORE_PAGE), row["url"])
            order = [matcher.VERDICTS.index(r["verdict"]) for r in result["results"]]
            self.assertEqual(order, sorted(order))

    def test_categories_follow_the_store(self):
        result = matcher.match(catalog(), machine("intel-laptop-earbuds"))
        self.assertEqual(result["categories"], list(matcher.CATEGORIES))
        self.assertTrue(all(r["category"] in matcher.CATEGORIES for r in result["results"]))
        self.assertEqual(matcher.category("Bar widgets"), "Widgets")
        self.assertEqual(matcher.category("Services"), "System")
        self.assertEqual(matcher.category(""), "Other")
        self.assertEqual(matcher.category("<b>Made up</b>"), "Other")
        hardware = {r["id"] for r in result["results"] if r["category"] == "Hardware"}
        self.assertIn("fx.nvidia", hardware)

    def test_store_url_is_encoded(self):
        row = next(r for r in matcher.match(catalog(), machine("mac-arm"))["results"] if r["id"] == "fx.markup")
        self.assertEqual(row["url"], store.STORE_PAGE + "fx.markup")
        self.assertEqual(matcher.STORE, store.STORE_PAGE)


class InventoryTests(unittest.TestCase):
    def tree(self, files, links=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        for rel, target in links:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, root / rel)
        return root

    def runner(self, outputs):
        def run(cmd, timeout=3):
            return outputs.get(" ".join(cmd))
        return run

    def test_laptop_with_earbuds_camera_and_fingerprint(self):
        root = self.tree({
            "proc/cpuinfo": "vendor_id\t: GenuineIntel\nmodel name\t: Intel(R) Core(TM) Ultra 7 155H\n",
            "proc/meminfo": "MemTotal:       16000000 kB\n",
            "sys/class/dmi/id/sys_vendor": "Dell Inc.\n", "sys/class/dmi/id/product_name": "XPS 13 9340\n",
            "sys/class/dmi/id/chassis_type": "10\n",
            "sys/bus/usb/devices/3-7/idVendor": "27c6\n", "sys/bus/usb/devices/3-7/idProduct": "633c\n",
            "sys/bus/usb/devices/3-7/3-7:1.0/bInterfaceClass": "ff\n",
            "sys/bus/usb/devices/usb1/idVendor": "1d6b\n",
            "sys/class/video4linux/video0/name": "Integrated_Webcam_FHD: Integrate\n",
            "sys/class/video4linux/video1/name": "Integrated_Webcam_FHD: Integrate\n",
            "sys/class/power_supply/BAT0/type": "Battery\n", "sys/class/power_supply/BAT0/scope": "System\n",
            "sys/class/power_supply/hid-mouse/type": "Battery\n", "sys/class/power_supply/hid-mouse/scope": "Device\n",
        })
        run = self.runner({
            "lspci -nnmm": '00:02.0 "VGA compatible controller [0300]" "Intel Corporation [8086]" "Meteor Lake-P [Intel Arc Graphics] [7d55]" -r08 "Dell [1028]" "Device [0c00]"\n',
            "lsusb": "Bus 003 Device 002: ID 27c6:633c Shenzhen Goodix Technology Co.,Ltd. Goodix USB2.0 MISC\n",
            "bluetoothctl list": "Controller 00:11:22:33:44:55 host [default]\n",
            "bluetoothctl devices Paired": "Device AA:BB:CC:DD:EE:FF Acme Earbuds\nDevice 11:22:33:44:55:66 Pixel 9\n",
            "bluetoothctl info AA:BB:CC:DD:EE:FF": "\tIcon: audio-headset\n\tConnected: yes\n",
            "bluetoothctl info 11:22:33:44:55:66": "\tClass: 0x005a020c\n\tConnected: no\n",
            "lpstat -e": "",
        })
        inv = inventory.scan(inventory.Probe(root, run, "x86_64"))
        self.assertEqual(inv["cpu"], dict(arch="x86_64", vendor="intel", model="Intel(R) Core(TM) Ultra 7 155H"))
        self.assertEqual((inv["machine"]["vendor"], inv["machine"]["form"]), ("Dell Inc.", "laptop"))
        self.assertEqual(inv["ram"], 16000000 * 1024)
        self.assertEqual([g["vendor"] for g in inv["gpus"]], ["intel"])
        self.assertEqual(inv["classes"]["bluetooth-audio"], ["Acme Earbuds"])
        self.assertEqual(inv["classes"]["phone"], ["Pixel 9"])
        self.assertIn("fingerprint", inv["classes"])
        self.assertEqual(inv["classes"]["webcam"], ["Integrated_Webcam_FHD: Integrate"])
        self.assertTrue(inv["battery"])
        self.assertEqual(len(inv["usb"]), 1)  # root hub skipped

    def test_unpaired_bluetooth_device_does_not_count(self):
        commands = {"bluetoothctl list": "Controller ABC", "bluetoothctl devices Paired": "",
                    "bluetoothctl devices": "Device AA:BB:CC:DD:EE:FF Headphones"}
        self.assertEqual(inventory.Probe(runner=self.runner(commands)).bluetooth()["devices"], [])

    def test_pointer_with_js_handler(self):
        devices = ('N: Name="libvirtualhid Mouse (Absolute)"\nH: Handlers=event2 js0\nB: KEY=1f0000 0 0 0 0\n\n'
                   'N: Name="USB Gamepad"\nH: Handlers=event3 js1\nB: KEY=1000000000000 0 0 0 0\n')
        root = self.tree({"proc/bus/input/devices": devices})
        self.assertEqual(inventory.Probe(root).inputs()["joysticks"], ["USB Gamepad"])

    def test_desktop_without_bluetooth_battery_or_tools(self):
        root = self.tree({
            "proc/cpuinfo": "vendor_id\t: AuthenticAMD\nmodel name\t: AMD Ryzen 9 7950X\n",
            "sys/class/dmi/id/sys_vendor": "To Be Filled By O.E.M.\n", "sys/class/dmi/id/board_vendor": "ASRock\n",
            "sys/class/dmi/id/chassis_type": "3\n",
            "sys/class/drm/card0/device/vendor": "0x10de\n",
            "proc/bus/input/devices": 'I: Bus=0003\nN: Name="Xbox Wireless Controller"\nH: Handlers=event5 js0\n\n',
        })
        inv = inventory.scan(inventory.Probe(root, self.runner({}), "x86_64"))
        self.assertEqual(inv["machine"]["vendor"], "ASRock")
        self.assertEqual(inv["machine"]["form"], "desktop")
        self.assertEqual([g["vendor"] for g in inv["gpus"]], ["nvidia"])  # sysfs fallback without lspci
        self.assertFalse(inv["bluetooth"]["available"])
        self.assertFalse(inv["battery"])
        self.assertEqual(inv["classes"]["game-controller"], ["Xbox Wireless Controller"])
        self.assertNotIn("bluetooth-audio", inv["classes"])

    def test_arm_machine_from_device_tree(self):
        root = self.tree({
            "proc/cpuinfo": "processor\t: 0\nCPU implementer\t: 0x61\n",
            "proc/device-tree/model": "Apple MacBook Air (13-inch, M2, 2022)\x00",
        }, links=[("sys/class/drm/card0/device/driver", "/sys/bus/platform/drivers/asahi")])
        (root / "sys/class/drm/card0/device").mkdir(parents=True, exist_ok=True)
        inv = inventory.scan(inventory.Probe(root, self.runner({}), "arm64"))
        self.assertEqual(inv["cpu"]["arch"], "aarch64")
        self.assertEqual(inv["cpu"]["vendor"], "apple")
        self.assertEqual(inv["machine"]["vendor"], "Apple")
        self.assertEqual([g["vendor"] for g in inv["gpus"]], ["apple"])
        self.assertEqual(inv["ram"], 0)

    def test_empty_root_degrades_to_unknown(self):
        inv = inventory.scan(inventory.Probe(self.tree({}), self.runner({}), "riscv64"))
        self.assertEqual(inv["cpu"]["arch"], "riscv64")
        self.assertEqual((inv["gpus"], inv["gpuKnown"]), ([], False))
        self.assertEqual(inv["classes"], {})
        for plugin in catalog():
            self.assertIn(matcher.verdict(plugin, inv)[0], matcher.VERDICTS)

    def test_control_characters_are_removed(self):
        self.assertEqual(inventory.clean("Ear\x1b[31mbuds\n  Pro"), "Ear [31mbuds Pro")


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "catalog.json"

    def test_parse_validates_and_clips(self):
        plugins = catalog()
        ids = [p["id"] for p in plugins]
        self.assertNotIn("../bad id", ids)
        self.assertNotIn("fx.noname", ids)
        self.assertEqual(ids.count("fx.generic"), 1)
        long = json.dumps(dict(plugins=[dict(id="x.long", name="N" * 500, description="d\x00" * 900, tags="no")]))
        record = store.parse(long.encode())["plugins"][0]
        self.assertEqual((len(record["name"]), len(record["description"]), record["tags"]), (80, 399, []))
        self.assertNotIn("\x00", record["description"])
        with self.assertRaises(ValueError):
            store.parse(b'{"plugins": "nope"}')
        with self.assertRaises(ValueError):
            store.parse(b"<html>")

    def test_size_limit(self):
        class Big(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with patch.object(store, "MAX_BYTES", 100):
            with self.assertRaises(ValueError):
                store.fetch(opener=lambda req, timeout: Big(b'{"plugins":[]}' + b" " * 200))

    def test_dripping_response_times_out(self):
        now = 0

        class Drip(io.BytesIO):
            def read(self, size):
                nonlocal now
                now += 10
                return super().read(1)

        with patch("store.time.monotonic", side_effect=lambda: now):
            with self.assertRaisesRegex(TimeoutError, "timed out"):
                store.fetch(opener=lambda req, timeout: Drip(b'{"plugins":[]}'))
        self.assertEqual(now, 60)

    def test_store_failure_and_compatibility_survive_cache(self):
        records = [dict(id=str(i), name="Laptop battery", status=status,
                        omarchyCompat={"status": "needs-fixes"})
                   for i, status in enumerate(["Compatibility failed", "Manual setup"])]
        data = store.parse(json.dumps(dict(plugins=records)).encode())
        store.save(self.cache, data)
        rows = store.load(self.cache)["plugins"]
        self.assertEqual(rows, data["plugins"])
        result = matcher.match(rows, machine("intel-laptop-earbuds"))
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertEqual(result["counts"]["fits"], 1)
        self.assertEqual(result["results"][-1]["hardware"], "fits")
        self.assertEqual(result["results"][0]["compat"], "needs-fixes")

    def test_oversized_cache_is_missing(self):
        store.save(self.cache, dict(schema=store.SCHEMA, fetched=1, plugins=[]))
        with patch.object(store, "MAX_BYTES", self.cache.stat().st_size - 1), patch("store.json.loads") as decode:
            self.assertIsNone(store.load(self.cache))
            decode.assert_not_called()

    def test_cached_records_are_capped(self):
        plugins = [dict(id=str(i), name="Plugin") for i in range(4)]
        store.save(self.cache, dict(schema=store.SCHEMA, fetched=1, plugins=plugins))
        with patch.object(store, "MAX_PLUGINS", 3):
            self.assertEqual([p["id"] for p in store.load(self.cache)["plugins"]], ["0", "1", "2"])

    def test_only_the_store_url_is_requested(self):
        seen = []

        def opener(request, timeout):
            seen.append((request.full_url, request.get_method(), request.data, timeout))
            return io.BytesIO((FIXTURES / "catalog.json").read_bytes())

        store.refresh(self.cache, opener)
        self.assertEqual(seen, [(store.CATALOG_URL, "GET", None, 30)])
        self.assertTrue(store.CATALOG_URL.startswith("https://"))

    def test_offline_cache_and_failed_refresh(self):
        self.assertIsNone(store.load(self.cache))
        store.refresh(self.cache, lambda r, timeout: io.BytesIO((FIXTURES / "catalog.json").read_bytes()))
        before = self.cache.read_bytes()

        def offline(request, timeout):
            raise OSError("network unreachable")

        with self.assertRaises(OSError):
            store.refresh(self.cache, offline)
        with self.assertRaises(ValueError):
            store.refresh(self.cache, lambda r, timeout: io.BytesIO(b'{"plugins": []}'))
        self.assertEqual(self.cache.read_bytes(), before)
        data = store.load(self.cache)
        self.assertFalse(data["stale"])
        self.assertGreater(len(data["plugins"]), 20)
        with patch("time.time", return_value=time.time() + store.STALE + 1):
            self.assertTrue(store.load(self.cache)["stale"])
        self.cache.write_text('{"schema": 99, "plugins": [], "fetched": 1}')
        self.assertIsNone(store.load(self.cache))

    def test_inventory_is_never_cached(self):
        store.refresh(self.cache, lambda r, timeout: io.BytesIO((FIXTURES / "catalog.json").read_bytes()))
        self.assertEqual(set(json.loads(self.cache.read_text())), {"schema", "fetched", "generatedAt", "plugins"})


class PanelContractTests(unittest.TestCase):
    def run_cli(self, *args, cached=None, inv="intel-laptop-earbuds"):
        out = io.StringIO()
        with patch.object(inventory, "scan", return_value=machine(inv)), \
                patch.object(store, "load", return_value=cached), redirect_stdout(out):
            matchmaker.main(list(args))
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_scan_without_cache(self):
        hardware, result = self.run_cli("scan")
        self.assertEqual(dict(hardware["hardware"])["GPU"], "Intel Meteor Lake-P [Intel Arc Graphics]")
        self.assertIsNone(result["catalog"])
        self.assertIn("Refresh", result["message"])

    def test_scan_with_cache(self):
        data = dict(fetched=1, generatedAt="g", stale=True, plugins=catalog())
        _, result = self.run_cli("scan", cached=data)
        self.assertEqual(result["catalog"]["count"], len(data["plugins"]))
        self.assertTrue(result["catalog"]["stale"])
        self.assertGreater(result["counts"]["wontrun"], 0)
        self.assertGreater(result["counts"]["fits"], 0)

    def test_failed_refresh_falls_back_to_cache(self):
        data = dict(fetched=1, generatedAt="g", stale=False, plugins=catalog())
        with patch.object(store, "refresh", side_effect=OSError("offline")):
            lines = self.run_cli("refresh", cached=data)
        self.assertEqual(lines[0], dict(progress="Fetching the store catalog…"))
        self.assertIn("Refresh failed", lines[-1]["message"])
        self.assertEqual(lines[-1]["catalog"]["count"], len(data["plugins"]))

    def test_incomplete_response_and_empty_cache(self):
        from http.client import IncompleteRead
        with patch.object(store, "refresh", side_effect=IncompleteRead(b"")):
            result = self.run_cli("refresh")[-1]
            self.assertIn("No catalog cached", result["message"])
            self.assertNotIn("showing the cached", result["message"])
            result = self.run_cli("refresh", cached=dict(fetched=1, plugins=catalog()))[-1]
            self.assertIn("showing the cached", result["message"])
            self.assertTrue(result["results"])

    def test_no_bluetooth_summary(self):
        hardware, _ = self.run_cli("scan", inv="desktop-nvidia-no-bluetooth")
        self.assertEqual(dict(hardware["hardware"])["Bluetooth"], "No adapter detected")

    def test_qml_renders_store_text_as_plain_text(self):
        for qml in [*ROOT.glob("*.qml"), *(ROOT / "ui").glob("*.qml")]:
            source = qml.read_text()
            # Every Text-derived element must opt out of rich text.
            for block in re.findall(r"\b(?:Text|Label)\s*\{[^{}]*", source):
                if re.match(r"Text\s*\{", block) or "component" in block:
                    self.assertIn("Text.PlainText", block, f"{qml.name}: {block[:60]}")
            self.assertNotIn("RichText", source)
            self.assertNotIn("StyledText", source)
            self.assertNotIn("AutoText", source)

    def test_no_personal_data_in_package(self):
        banned = re.compile(r"tjj|galaxy book6|tozo|fold8|/home/", re.I)
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix in (".py", ".qml", ".json", ".md", ".in") and path.name != "NOTES.md" \
                    and "__pycache__" not in path.parts and path.name != Path(__file__).name:
                self.assertIsNone(banned.search(path.read_text(errors="replace")), path.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
