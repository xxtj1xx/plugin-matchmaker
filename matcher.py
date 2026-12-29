"""Decide, from store metadata and a live inventory, whether a plugin fits.

The store has no requirements field, so every verdict comes from explicit
wording in a plugin's name or description. A hardware requirement counts only
when it is stated, as in "for MSI laptops", "NVIDIA GPU Control" or
"requires an Apple Silicon Mac". A passing mention ("NVIDIA/AMD/Intel",
"optional NVIDIA mode", "remote NVIDIA hosts") is not a requirement. A
plugin is flagged "won't run" only when the machine is known to disagree.
"""
import re
from urllib.parse import quote

STORE = "https://plugins.omarchy.org/plugin.html?id="
VERDICTS = ("fits", "compatible", "nomatch", "wontrun", "failed")
# The store's categories (SUBMISSION.md), and where older listings' legacy
# categories belong.
CATEGORIES = ("Widgets", "Productivity", "System", "Hardware", "Desktop", "Appearance",
              "Developer Tools", "Kids", "Other")
LEGACY = {"Bar widgets": "Widgets", "Bars": "Desktop", "Panels": "Widgets", "Overlays": "Desktop",
          "Menus": "Desktop", "Services": "System"}


def category(value):
    value = LEGACY.get(value, value)
    return value if value in CATEGORIES else "Other"
STYLE = r"(?![- ]?(?:style|like|inspired|esque|themed|look))"
NEGATE = re.compile(r"\b(optional(ly)?|remote|over ssh|via ssh|any number of|other machines?|remote hosts?|fleet|never|without|not|no|doesn't|won't|does not|instead of)\b")
# Wording that says a plugin also works beyond the hardware it names.
BROADER = re.compile(r"falls? back|other laptops|and others|any laptop|most laptops|works on any|works with any|and other (?:machines|devices|laptops)|not required|any connected|and compatible|or compatible|other models|any (?:\w+ )?(?:headphones|headsets?|cameras?|webcams?|controllers?|devices?)\b")
# A maker named next to these is a peripheral (a monitor, a mouse), not this machine.
ACCESSORY = re.compile(r"\b(?:monitors?|external displays?|keyboards? and mice|wireless keyboards?|mice|usb receiver|secure link|input source|picture modes?|pip|pbp|ddc(?:util)?)\b")
# Description words that show a name's brand word is about hardware.
HARDWARE = re.compile(r"\b(?:fans?|keyboards?|backlight|battery|charg\w*|rgb|leds?|bios|firmware|thermals?|gpus?|cpus?|laptops?|notebooks?|touch bar|lighting|power|sensors?|hinge|speakers?|dsp|trackpad|function keys|fn|mux|ec|smc|npu|asusctl|supergfxd|hardware)\b(?!-(?:first|driven|centric|only|friendly|based))")
PLACES = r"(?:laptops?|notebooks?|machines?|macbooks?|desktops?|computers?|pcs?|owners?)"


TERM_WORDS = {}


def term(words):
    rx = re.compile(r"\b(?<!-)(?:" + words + r")(?![\w])" + STYLE)
    TERM_WORDS[rx] = words
    return rx


# --- platform dimensions: a plugin may require one value per dimension ---
# value: (specific requirement terms, broad mention terms for multi-vendor detection)
GPU = {
    "nvidia": (term(r"nvidia|cuda|nvml|nvenc|nv broadcast|geforce(?! now)|rtx ?\d{3,4}"), term(r"nvidia|cuda|geforce|nvenc|nvml")),
    "amd": (term(r"radeon|rocm|amdgpu|amd gpus?|amd graphics"), term(r"amd|radeon|rocm|amdgpu")),
    "intel": (term(r"intel gpus?|intel graphics|intel arc|iris xe"), term(r"intel")),
}
CPU = {
    "intel": (term(r"intel npu|intel cpus?|intel core( ultra)?|intel processors?"), term(r"intel")),
    "amd": (term(r"ryzen|ryzenadj|ryzen ai|amd npu|xdna\d?|amdxdna|amd cpus?|amd processors?|amd p-?state"), term(r"amd|ryzen|xdna\d?")),
}
ARCH = {
    "x86_64": (term(r"x86_64|x86-64|x86|amd64"), term(r"x86_64|x86-64|x86|amd64")),
    "aarch64": (term(r"aarch64|arm64|arm|apple silicon|asahi( linux)?|raspberry pi(?! pico)"),
                term(r"aarch64|arm64|arm|apple silicon|asahi")),
}
# Machine makers: plugin wording, and what the DMI vendor/product must contain.
MACHINE = {
    "apple": (term(r"apple silicon|asahi( linux)?|macbooks?( pro| air)?|imac|mac mini|mac pro|mac studio|intel macs?|t2 macs?|apple (?:laptops?|computers?|hardware|macs?)|touch bars?"), r"\bapple\b|macbook|\bimac\b"),
    "msi": (term(r"msi"), r"micro-star|\bmsi\b"),
    "hp": (term(r"hp|omen|victus|elitebook|zbook|spectre x360"), r"\bhp\b|hewlett"),
    "lenovo": (term(r"thinkpad|lenovo|legion|ideapad|yoga slim|loq"), r"lenovo|thinkpad"),
    "framework": (term(r"framework (?:laptop|13|16|desktop|hardware|microphone)"), r"framework"),
    "asus": (term(r"asus|rog|zenbook|vivobook|tuf gaming|asusctl"), r"\basus"),
    "dell": (term(r"dell|alienware|xps"), r"\bdell\b|alienware"),
    "samsung": (term(r"galaxy book\d*( pro| ultra| edge)?|samsung (?:laptops?|notebooks?)"), r"samsung"),
    "microsoft": (term(r"microsoft surface|surface (?:pro|laptop|book|go|studio)"), r"microsoft"),
    "system76": (term(r"system76"), r"system76"),
    "tuxedo": (term(r"tuxedo"), r"tuxedo"),
    "razer": (term(r"razer blade"), r"razer"),
    "acer": (term(r"acer|predator helios|acer nitro"), r"\bacer\b"),
    "gigabyte": (term(r"gigabyte|aorus"), r"gigabyte|aorus"),
    "valve": (term(r"steam deck"), r"valve|jupiter|galileo"),
    "raspberry": (term(r"raspberry pi(?! pico)"), r"raspberry"),
    "huawei": (term(r"huawei|honor|matebook"), r"huawei|honor"),
}
HYPR_NATIVE = re.compile(r"hyprpm|native hyprland plugin|(?:the|a|its|own) [\w-]+ hyprland plugin(?!s)|(?:the|a) hyprland plugin(?!s)|hyprland plugin with hyprpm|builds? (?:and loads? )?(?:the |a )?[\w-]* ?hyprland plugin(?!s)")

# --- device classes: plugin wording -> inventory classes that satisfy it ---
# Order matters: the first class a plugin names is its primary device.
DEVICES = {
    "vr-headset": (term(r"vr headsets?|meta quest|quest \d|oculus|valve index|steamvr|pico \d"), ("vr-headset",), "a VR headset"),
    "headphones": (term(r"airpods|earbuds?|ear buds|headphones?|headsets?|galaxy buds|pixel buds|freebuds|bluetooth audio|bluetooth speakers?|anc|noise[- ]cancell\w*|ldac|aptx"),
                   ("bluetooth-audio", "usb-audio"), "Bluetooth or USB headphones"),
    "game-controller": (term(r"gamepads?|game ?controllers?|joysticks?|dualsense|dualshock|xbox controllers?|8bitdo|joy-?cons?|steam controller|controller buttons?"),
                        ("game-controller",), "a game controller"),
    "drawing-tablet": (term(r"wacom|drawing tablets?|pen tablets?|graphics tablets?|stylus|huion|xp-pen"), ("drawing-tablet",), "a pen or drawing tablet"),
    "phone": (term(r"kde ?connect|kdeconnect|gsconnect|android phones?|your phone|iphones?|scrcpy|adb|phones?"), ("phone",), "a paired phone"),
    "microcontroller": (term(r"arduino|esp32|esp8266|microcontrollers?|serial monitor"), ("microcontroller",), "a USB microcontroller"),
    "keyboard-mouse": (term(r"wireless keyboards?|wireless mice|wireless mouse|keyboards? and mice|usb receivers?|unifying receivers?|bolt receivers?|secure link receivers?"),
                       ("keyboard", "mouse", "keyboard-mouse"), "a wireless keyboard or mouse"),
    "fingerprint": (term(r"fingerprint( reader| sensor)?s?|fprintd"), ("fingerprint",), "a fingerprint reader"),
    "printer": (re.compile(r"(?<!3d )(?<![\w-])(?:printers?|cups|print queues?)(?!\w)"), ("printer",), "a printer"),
    "convertible": (term(r"tablet[- ]mode|convertibles?|2-in-1|auto-?rotat\w*"), ("convertible",), "a convertible with a tablet-mode switch"),
    "webcam": (re.compile(r"(?<!chamber )(?<!security )(?<!ip )(?<!doorbell )(?<!\w)(?:webcams?|web cameras?|cameras?|v4l2)(?!\w)"), ("webcam",), "a camera"),
    "npu": (term(r"npu"), ("npu",), "an NPU"),
    "battery": (term(r"battery|batteries|charge limit|charging threshold|charge threshold"), ("battery",), "a battery"),
}
# Peripheral classes that own a battery mention ("battery levels for headphones").
PERIPHERAL = ("vr-headset", "headphones", "keyboard-mouse", "game-controller", "drawing-tablet", "phone", "microcontroller")
# "Use your phone as a webcam": the phone is the hardware, not a camera.
PROVIDES = re.compile(r"\b(?:as|into) an? (?:virtual |bluetooth |wireless |usb )?(?:webcam|web camera|camera|second (?:display|screen|monitor)|trackpad|touchpad|remote|keyboard|speaker|microphone|mic)\b")
# Comparisons name hardware without needing it ("like a phone's display").
COMPARE = re.compile(r"\blike (?:a|an|your|the) [\w']+|\b[\w-]+ (?:screen|display|experience) your [\w-]+ has\b|\byour [\w-]+ has\b")
# Brands that narrow a device class. (plugin wording, device-name pattern, label)
BRANDS = {
    "8bitdo": (term(r"8bitdo"), r"8bitdo", "8BitDo hardware"),
    "airpods": (term(r"airpods"), r"airpods|beats", "AirPods"),
    "galaxy-buds": (term(r"galaxy buds"), r"galaxy buds|buds\d|buds (pro|live|fe)", "Galaxy Buds"),
    "pixel-buds": (term(r"pixel buds"), r"pixel buds", "Pixel Buds"),
    "sony": (term(r"sony|wh-1000xm\d|wf-1000xm\d"), r"sony|\bw[hf]-", "Sony headphones"),
    "bose": (term(r"bose"), r"bose", "Bose headphones"),
    "nothing": (term(r"nothing (?:ear|earbuds|buds|headphones?|audio)|cmf"), r"nothing|\bcmf\b", "Nothing or CMF audio"),
    "jabra": (term(r"jabra"), r"jabra", "Jabra headsets"),
    "soundcore": (term(r"soundcore|anker"), r"soundcore|anker|liberty", "Soundcore audio"),
    "realme": (term(r"realme"), r"realme", "realme Buds"),
    "qcy": (term(r"qcy|melobuds"), r"qcy|melobuds", "QCY earbuds"),
    "oneplus": (term(r"oneplus"), r"oneplus", "OnePlus earbuds"),
    "xiaomi": (term(r"xiaomi|redmi"), r"xiaomi|redmi", "Xiaomi or Redmi earbuds"),
    "soundpeats": (term(r"soundpeats"), r"soundpeats", "SoundPEATS earbuds"),
    "huawei": (term(r"freebuds"), r"freebuds|huawei", "Huawei FreeBuds"),
    "shure": (term(r"shure|rode(?:caster)?|focusrite|scarlett|blue yeti|audient|fiio|schiit|motu"), r"shure|r[oø]de|focusrite|scarlett|yeti|audient|fiio|schiit|motu", "a specific USB microphone or audio interface"),
    "jbl": (term(r"jbl"), r"jbl", "JBL audio"),
    "sennheiser": (term(r"sennheiser"), r"sennheiser|momentum", "Sennheiser headphones"),
    "edifier": (term(r"edifier"), r"edifier", "Edifier audio"),
    "astro": (term(r"astro a\d+"), r"astro", "Astro headsets"),
    "hyperx": (term(r"hyperx"), r"hyperx", "HyperX headsets"),
    "steelseries": (term(r"steelseries|arctis"), r"steelseries|arctis", "SteelSeries gear"),
    "razer": (term(r"razer|openrazer"), r"razer", "Razer peripherals"),
    "logitech": (term(r"logitech|solaar"), r"logitech|logi\b|\bmx (master|keys|anywhere)", "Logitech peripherals"),
    "corsair": (term(r"corsair"), r"corsair", "Corsair peripherals"),
    "keychron": (term(r"keychron"), r"keychron", "Keychron keyboards"),
    "dualsense": (term(r"dualsense|dualshock|playstation controllers?"), r"dualsense|dualshock|playstation", "a PlayStation controller"),
    "xbox": (term(r"xbox controllers?"), r"xbox", "an Xbox controller"),
    "wacom": (term(r"wacom"), r"wacom", "a Wacom tablet"),
    "elgato": (term(r"elgato|stream deck"), r"elgato|stream deck", "Elgato gear"),
    "gopro": (term(r"gopro"), r"gopro", "a GoPro"),
}
USB_BRANDS = {"1532": "razer", "046d": "logitech", "1038": "steelseries", "1b1c": "corsair",
              "3434": "keychron", "056a": "wacom", "054c": "dualsense", "045e": "xbox", "0fd9": "elgato",
              "2672": "gopro", "0951": "hyperx", "03f0": "hyperx"}
# An unlisted brand right before "Buds"/"earbuds" ("Omapods for Acme Buds").
BUDS = re.compile(r"\b([A-Za-z][\w&-]{1,20})[ -](?:buds|earbuds|pods)\b")
NOT_BRAND = set("""bluetooth wireless wired usb your the a an any all my and or other true in-ear open-ear noise
gaming sport sports favorite favourite paired connected compatible supported own both two left right per
earbud ear new pro of for with from to on in at by these those its their our pair""".split())
# Hardware that lives elsewhere: worth naming, impossible to see from here.
ELSEWHERE = term(r"ipads?|3d printers?|bambu( lab)?|prusa|klipper|octoprint|smart home|home assistant|hue bridge|philips hue|ip cameras?|security cameras?|network cameras?|unifi( protect)?|rtsp|remote hosts?|other machines?|over ssh|nas")
IOS = re.compile(r"iphones?|\bios\b|imessage|airdrop|tether")
ANDROID = re.compile(r"android|\badb\b|scrcpy|kde ?connect|kdeconnect|gsconnect|droid")

LABEL = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel", "x86_64": "x86_64", "aarch64": "ARM (aarch64)",
         "apple": "Apple Mac", "msi": "MSI", "hp": "HP", "lenovo": "Lenovo", "framework": "Framework",
         "asus": "ASUS", "dell": "Dell", "samsung": "Samsung Galaxy Book", "microsoft": "Microsoft Surface",
         "system76": "System76", "tuxedo": "TUXEDO", "razer": "Razer Blade", "acer": "Acer",
         "gigabyte": "Gigabyte", "valve": "Steam Deck", "raspberry": "Raspberry Pi", "huawei": "Huawei or Honor"}


def group_filter(patterns):
    # A single negative result skips all individual patterns in the group.
    patterns = list(patterns)
    words = "|".join(TERM_WORDS[p] for p in patterns if p in TERM_WORDS)
    others = [p.pattern for p in patterns if p not in TERM_WORDS]
    return re.compile("|".join([term(words).pattern, *others]))


ANY_MACHINE = group_filter(rx for rx, _ in MACHINE.values())
ANY_BRAND = group_filter(rx for rx, _, _ in BRANDS.values())
ANY_DEVICE = group_filter(rx for rx, _, _ in DEVICES.values())
ANY_PLATFORM = group_filter(rx for table in (GPU, CPU, ARCH) for pair in table.values() for rx in pair)
EXTERNAL_POWER = term(r"ups|apcupsd|uninterruptible power suppl(?:y|ies)|tesla|vehicles?|electric cars?|electric bikes?|e-bikes?|solar|inverters?|home batteries|power stations?|siri remote")
ACCESSORY_POWER = term(r"keyboards?|mice|mouse|trackpads?|trackballs?|watches|smartwatches?|peripherals?|bluetooth devices?|bluetooth batter(?:y|ies)|zmk")
LENOVO_FAMILY = re.compile(r"\b(?:thinkpad|legion|loq|ideapad|yoga slim)\b")
THINKPAD_MODEL = re.compile(r"\b(?:[txple]\d{2,3}s?|x1(?: carbon| yoga)?|yoga \d{2,3})(?: gen ?\d+)?\b")


def stated(text, name, rx):
    """True when a platform term is a stated requirement, not a mention."""
    body = text[len(name) + 2:]
    if rx.search(name) and (rx.search(body) or HARDWARE.search(body)):
        return True
    for m in rx.finditer(body):
        before = body[max(0, m.start() - 40):m.start()]
        after = body[m.end():m.end() + 30]
        if NEGATE.search(before[-25:]):
            continue
        if (m.start() == 0 or re.search(r"(?:\bfor|requires?|needs?|only on|only for|built for|designed for|made for|exclusively for|tailored for)\s+(?:an?\s+|the\s+|your\s+|any\s+)?(?:[\w-]+\s+)?$", before)
                or re.match(r"[- ]?only\b", after) or re.search(r"\bonly\s+$", before)
                or re.search(r"\bthe\s+$", before) and re.match(r"\s+(?:discrete\s+)?(?:gpu|card|graphics)", after)
                or re.match(r"\s+(?:[\w-]+\s+)?" + PLACES + r"\b", after) or re.search(r"\(\s*$", before)):
            return True
    return False


def requirement(text, name, table):
    """The single value a plugin states it needs in one dimension, or None."""
    broad = {v for v, (_, wide) in table.items() if wide.search(text)}
    if len(broad) > 1:
        return None
    for value, (rx, _) in table.items():
        if rx.search(text) and stated(text, name, rx) and not NEGATE.search(text[:200] if value in GPU else ""):
            return value
    return None


def machine_requirement(text, name):
    if not ANY_MACHINE.search(text) or BROADER.search(text) or ANY_BRAND.search(text):
        return None
    hits = {v for v, (rx, _) in MACHINE.items() if rx.search(text)}
    if "raspberry" in hits:
        hits.discard("apple")
    if len(hits) != 1:
        return None
    value = hits.pop()
    if value == "apple" and len({v for v, (_, wide) in ARCH.items() if wide.search(text)}) > 1:
        return None  # "works on aarch64 (Apple Silicon) and x86_64"
    if ACCESSORY.search(text) and not re.search(r"(?<!not a )\b(?:laptops?|notebooks?)\b", text):
        return None
    return value if stated(text, name, MACHINE[value][0]) else None


def describe(inv):
    """Plain facts about the machine, used in reasons."""
    m = inv["machine"]
    box = " ".join(x for x in (m["vendor"], m["family"] or m["product"]) if x) or "this machine"
    gpus = ", ".join(g["name"] for g in inv["gpus"]) or "no detected GPU"
    return dict(box=box, arch=inv["cpu"]["arch"] or "unknown", gpus=gpus, cpu=inv["cpu"]["model"] or "this CPU")


def device_names(inv):
    return [d["name"] for d in inv["bluetooth"]["devices"]] + [d["name"] for d in inv["usb"]]


def brand_label(brand):
    return BRANDS[brand][2] if brand in BRANDS else brand + " earbuds"


def brand_present(inv, brand):
    pattern = BRANDS[brand][1] if brand in BRANDS else r"\b" + re.escape(brand) + r"\b"
    for name in device_names(inv) + inv["classes"].get("game-controller", []):
        if re.search(pattern, name, re.I):
            return name
    for dev in inv["usb"]:
        if brand in BRANDS and USB_BRANDS.get(dev["vid"]) == brand:
            return dev["name"]
    return None


def device_patterns(inv):
    patterns = []
    for cls, names in inv["classes"].items():
        if cls.startswith("gpu-") or cls in ("battery", "bluetooth"):
            continue
        for owned in names:
            words = [w for w in re.findall(r"[a-z0-9][a-z0-9+-]{2,}", owned.lower()) if w not in NOT_BRAND]
            if len(words) >= 2:
                patterns.append((owned, [re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])") for w in words[:2]]))
    return patterns


def verdict(plugin, inv, prepared=None):
    """(verdict, why, matched device, strength) for one catalog plugin.

    Strength orders Recommended: 4 names a device you own, 3 a brand, maker
    or vendor you have, 2 a device class you have, 1 only a battery.
    """
    name = plugin["name"].lower()
    text = (plugin["name"] + ": " + plugin["description"]).lower()
    text = re.sub(r"\s+", " ", text)
    facts, patterns = prepared or (describe(inv), device_patterns(inv))
    arch = facts["arch"]
    on_arm = arch.startswith(("aarch64", "arm"))
    machine_text = " ".join((inv["machine"]["vendor"], inv["machine"]["product"], inv["machine"]["family"])).lower()
    vendors = {g["vendor"] for g in inv["gpus"]}
    satisfied = []

    # 1. Architecture.
    platform = ANY_PLATFORM.search(text)
    need_arch = platform and requirement(text, name, ARCH)
    need_machine = machine_requirement(text, name)
    if need_machine in ("apple",) and re.search(r"apple silicon|asahi|\bm[1-4]\b", text):
        need_arch = need_arch or "aarch64"
    if need_machine == "raspberry":
        need_arch = need_arch or "aarch64"
    if need_arch and arch == "unknown":
        return "nomatch", f"Built for {LABEL[need_arch]} only. The CPU architecture could not be read here.", "", 0
    if need_arch:
        ok = on_arm if need_arch == "aarch64" else arch == "x86_64"
        if not ok:
            if need_machine == "apple":
                return "wontrun", f"Made for Apple Silicon Macs (aarch64). This is an {arch} {facts['box']}.", "", 0
            return "wontrun", f"Built for {LABEL[need_arch]} only. This machine is {arch}.", "", 0
    if HYPR_NATIVE.search(text) and arch not in ("x86_64", "unknown"):
        return ("wontrun", f"Loads a native Hyprland plugin. Hyprland's function hooks work only on x86_64, "
                f"so on {arch} it can crash the desktop (marketplace issue #16633).", "", 0)

    # 2. Machine maker.
    if need_machine:
        present = re.search(MACHINE[need_machine][1], machine_text) if machine_text.strip() else None
        if not machine_text.strip():
            return "nomatch", f"Made for {LABEL[need_machine]} hardware. The machine maker could not be read here.", "", 0
        if not present:
            return "wontrun", f"Made for {LABEL[need_machine]} hardware. This is a {facts['box']}.", "", 0
        if need_machine == "lenovo":
            families = LENOVO_FAMILY.findall(text)
            if families and not any(f in machine_text for f in families):
                return "nomatch", "The required Lenovo product family was not detected.", "", 0
        satisfied.append(facts["box"])

    if "thinkpad" in text or ("batter" in text and THINKPAD_MODEL.search(name)):
        models = THINKPAD_MODEL.findall(text if "thinkpad" in text else name)
        if models and not any(re.search(r"\b" + model + r"\b", machine_text) for model in models):
            return "nomatch", "Specific model required: " + " or ".join(m.upper() for m in models) + ".", "", 0
        if models and "only" in text:
            processors = re.findall(r"\b(?:amd ryzen|intel core) [3579] (?:pro )?[a-z0-9-]*\d[a-z0-9-]*\b", text)
            if processors and not any(cpu in facts["cpu"].lower() for cpu in processors):
                return "nomatch", "The required processor model could not be confirmed.", "", 0

    # 3. GPU and CPU vendors.
    need_gpu = platform and requirement(text, name, GPU)
    if need_gpu:
        if not inv.get("gpuKnown"):
            return "nomatch", f"Needs an {LABEL[need_gpu]} GPU. No GPU could be detected here, so this is unconfirmed.", "", 0
        if need_gpu not in vendors:
            return "wontrun", f"Needs an {LABEL[need_gpu]} GPU. This machine has {facts['gpus']}.", "", 0
        satisfied.append(next(g["name"] for g in inv["gpus"] if g["vendor"] == need_gpu))
    need_cpu = platform and requirement(text, name, CPU)
    if need_cpu and not inv["cpu"]["vendor"]:
        return "nomatch", f"Needs an {LABEL[need_cpu]} processor. The CPU maker could not be read here.", "", 0
    if need_cpu:
        if need_cpu != inv["cpu"]["vendor"]:
            return "wontrun", f"Needs an {LABEL[need_cpu]} processor. This machine has {facts['cpu']}.", "", 0
        satisfied.append(facts["cpu"])

    # 4. Devices. One primary class per plugin, optionally narrowed by brand.
    dev_text = COMPARE.sub(" ", PROVIDES.sub(" ", text))
    elsewhere = ELSEWHERE.search(dev_text)
    if elsewhere and not satisfied:
        return "compatible", f"Talks to {elsewhere.group(0)} elsewhere, which can't be checked from this machine.", "", 0
    wanted = [k for k, (rx, _, _) in DEVICES.items() if rx.search(dev_text)] if ANY_DEVICE.search(dev_text) else []
    if "battery" in wanted:
        if EXTERNAL_POWER.search(dev_text):
            return "nomatch", "External power equipment or vehicle battery not verified.", "", 0
        if ACCESSORY_POWER.search(dev_text) and not re.search(r"\b(?:laptop|notebook|system|internal) batter", dev_text):
            wanted.remove("battery")
    if "battery" in wanted and re.search(r"(?<!not a )\b(?:laptops?|notebooks?)(?:'s)? batter|\bfor your laptop\b", dev_text):
        wanted = ["battery"]
    elif "battery" in wanted and any(k in wanted for k in PERIPHERAL):
        wanted.remove("battery")
    primary = wanted[0] if wanted else None
    lead = name + " " + dev_text[len(name) + 2:][:140]
    brands = [] if not ANY_BRAND.search(lead) or BROADER.search(text) else [b for b, (rx, _, _) in BRANDS.items() if rx.search(lead)]
    if primary == "headphones" and not brands and not BROADER.search(text):
        for word in BUDS.findall(plugin["name"] + " " + plugin["description"]):
            if word.lower() not in NOT_BRAND and not word.lower().startswith(("oma", "omarchy")):
                brands.append(word)
                break
    for owned, words in (() if brands else patterns):
        if all(rx.search(text) for rx in words):
            return "fits", f"Made for {owned}, which is paired or plugged in here.", owned, 4
    if brands:
        for brand in brands:
            found = brand_present(inv, brand)
            if found:
                return "fits", f"Made for {brand_label(brand)}. Found {found}.", found, 3
        owned = [n for c in DEVICES[primary][1] for n in inv["classes"].get(c, [])] if primary in PERIPHERAL else []
        extra = f" Your {owned[0]} is a different brand." if owned else ""
        return "nomatch", f"Made for {brand_label(brands[0])}, which is not paired or plugged in.{extra}", "", 0
    phones = inv["classes"].get("phone", [])
    if primary == "phone":
        ios, android = IOS.search(dev_text), ANDROID.search(dev_text)
        if ios and not android:
            hits = [n for n in phones if re.search(r"iphone", n, re.I)]
            if hits:
                return "fits", f"Made for iPhone. Found {hits[0]}.", hits[0], 3
            if phones:
                return "nomatch", f"Made for iPhone. Your paired phone, {phones[0]}, is not an iPhone.", "", 0
        elif android and not ios:
            phones = [n for n in phones if not re.search(r"iphone", n, re.I)]
    if primary:
        _, classes, label = DEVICES[primary]
        found = phones if primary == "phone" else [n for c in classes for n in inv["classes"].get(c, [])]
        if found:
            return "fits", f"Uses {label}. Found {found[0]}.", found[0], 1 if primary == "battery" else 2
        if satisfied:
            return "fits", f"Made for this hardware. Matches {satisfied[0]}.", satisfied[0], 3
        if primary in ("headphones", "phone") and not inv["bluetooth"]["available"]:
            return "nomatch", f"Uses {label}. No Bluetooth adapter was detected.", "", 0
        return "nomatch", f"Uses {label}. None was detected on this machine.", "", 0
    if satisfied:
        return "fits", f"Made for this hardware. Matches {satisfied[0]}.", satisfied[0], 3
    if need_arch:
        return "compatible", f"Built for {LABEL[need_arch]}, which matches this machine.", "", 0
    return "compatible", "No hardware requirement stated.", "", 0


def match(catalog, inv):
    results = []
    counts = dict.fromkeys(VERDICTS, 0)
    prepared = describe(inv), device_patterns(inv)
    for plugin in catalog:
        v, why, device, strength = verdict(plugin, inv, prepared)
        hardware = v
        status, compat = plugin.get("status", ""), plugin.get("compat", "")
        if status.casefold() == "compatibility failed":
            v, strength = "failed", 0
        counts[v] += 1
        results.append(dict(hardware=hardware, status=status, compat=compat, id=plugin["id"], name=plugin["name"], author=plugin.get("author", ""),
                            description=plugin["description"][:240], category=category(plugin.get("category", "")),
                            verdict=v, why=why, device=device, strength=strength, url=STORE + quote(plugin["id"], safe="")))
    order = {v: i for i, v in enumerate(VERDICTS)}
    results.sort(key=lambda r: (order[r["verdict"]], -r["strength"],
                                r["compat"] == "needs-fixes", r["name"].lower()))
    return dict(results=results, counts=counts, categories=list(CATEGORIES))
