"""Attached displays: identity from EDID, current mode from Win32."""

import ctypes
import math
from ctypes import wintypes
from typing import Any, Dict, Optional

from .gpu_info import classify
from .utils import registry, to_int
from .wmi_snapshot import fragment

# EDID three-letter manufacturer codes for common panel and monitor makers.
MAKERS = {"CMN": "Innolux", "AUO": "AU Optronics", "BOE": "BOE", "LGD": "LG Display", "SDC": "Samsung Display",
          "SEC": "Samsung", "SAM": "Samsung", "SHP": "Sharp", "IVO": "InfoVision", "CSO": "CSOT", "DEL": "Dell",
          "HWP": "HP", "HPN": "HP", "LEN": "Lenovo", "ACR": "Acer", "AUS": "ASUS", "BNQ": "BenQ", "AOC": "AOC",
          "MSI": "MSI", "VSC": "ViewSonic", "APP": "Apple", "GSM": "LG", "PHL": "Philips", "SNY": "Sony",
          "IVM": "iiyama", "GBT": "Gigabyte", "HSD": "HannStar", "NEC": "NEC", "XMI": "Xiaomi"}
# D3DKMDT_VIDEO_OUTPUT_TECHNOLOGY
LINKS = {0: "VGA", 4: "DVI", 5: "HDMI", 6: "Built-in (LVDS)", 10: "DisplayPort", 11: "Built-in (eDP)",
         13: "Built-in", 15: "Miracast (wireless)", 16: "Indirect (USB or virtual)", 17: "Virtual",
         0x80000000: "Built-in"}
BUILT_IN = {6, 11, 13, 0x80000000}


class DEVMODEW(ctypes.Structure):
    _fields_ = [("name", wintypes.WCHAR * 32), ("spec", wintypes.WORD), ("driver", wintypes.WORD),
                ("size", wintypes.WORD), ("extra", wintypes.WORD), ("fields", wintypes.DWORD),
                ("x", wintypes.LONG), ("y", wintypes.LONG), ("orientation", wintypes.DWORD),
                ("fixed", wintypes.DWORD), ("shorts", ctypes.c_short * 5), ("form", wintypes.WCHAR * 32),
                ("log_pixels", wintypes.WORD), ("bpp", wintypes.DWORD), ("width", wintypes.DWORD),
                ("height", wintypes.DWORD), ("flags", wintypes.DWORD), ("frequency", wintypes.DWORD),
                ("rest", wintypes.DWORD * 8)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32), ("string", wintypes.WCHAR * 128),
                ("flags", wintypes.DWORD), ("id", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]


def parse_edid(edid: Optional[bytes]) -> Dict[str, Any]:
    """Maker, name, native resolution, diagonal and year from a raw EDID block."""
    if not isinstance(edid, bytes) or len(edid) < 128 or edid[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return {}
    word = int.from_bytes(edid[8:10], "big")
    code = "".join(chr(((word >> shift) & 31) + 64) for shift in (10, 5, 0))
    name = None
    for offset in (54, 72, 90, 108):
        if edid[offset:offset + 4] == b"\x00\x00\x00\xfc":
            name = edid[offset + 5:offset + 18].split(b"\n")[0].decode("ascii", "ignore").strip() or None
    # The first detailed timing is the panel's native mode; it also carries its size in mm.
    timing = edid[54:72]
    width = height = diagonal = None
    if timing[0] or timing[1]:
        width, height = timing[2] | (timing[4] & 0xF0) << 4, timing[5] | (timing[7] & 0xF0) << 4
        across, down = timing[12] | (timing[14] & 0xF0) << 4, timing[13] | (timing[14] & 0x0F) << 8
        if not (across and down):
            across, down = edid[21] * 10, edid[22] * 10
        if across > 100 and down > 60:
            diagonal = round(math.hypot(across, down) / 25.4, 1)
    return {"code": code, "maker": MAKERS.get(code, code), "name": name,
            "native": (width, height) if width and height else None, "diagonal": diagonal,
            "year": 1990 + edid[17] if edid[17] else None}


def get_display_info(snapshot=None) -> Dict[str, Any]:
    user32 = ctypes.windll.user32
    links = {str(r.get("InstanceName", "")).upper().rsplit("_", 1)[0]: to_int(r.get("VideoOutputTechnology"))
             for r in fragment(snapshot, "monitor_links")}
    displays = []
    index = 0
    while True:
        adapter = DISPLAY_DEVICEW(cb=ctypes.sizeof(DISPLAY_DEVICEW))
        if not user32.EnumDisplayDevicesW(None, index, ctypes.byref(adapter), 0):
            break
        index += 1
        if not adapter.flags & 0x1:  # DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
            continue
        monitor = DISPLAY_DEVICEW(cb=ctypes.sizeof(DISPLAY_DEVICEW))
        # Flag 1 returns the interface path, \\?\DISPLAY#CMN14C3#4&1112cff6&0&UID265988#{...},
        # which identifies this exact screen in both the registry and WMI.
        found = user32.EnumDisplayDevicesW(adapter.name, 0, ctypes.byref(monitor), 1)
        parts = monitor.id.split("#") if found else []
        instance = f"DISPLAY\\{parts[1]}\\{parts[2]}" if len(parts) >= 3 else ""
        edid = parse_edid(registry(rf"SYSTEM\CurrentControlSet\Enum\{instance}\Device Parameters", "EDID")
                          if instance else None)
        link = links.get(instance.upper())

        mode = DEVMODEW(size=ctypes.sizeof(DEVMODEW))
        ok = user32.EnumDisplaySettingsW(adapter.name, -1, ctypes.byref(mode))
        maker, name = edid.get("maker"), edid.get("name")
        if name and maker and maker.lower() not in name.lower():
            name = f"{maker} {name}"
        # A software display claims whatever connector it likes, so its link is not shown.
        virtual = classify(adapter.string, adapter.id) == "virtual"
        built_in = link in BUILT_IN if link is not None and not virtual else None
        displays.append({
            "name": name or (f"{maker} {'panel' if built_in else 'display'}" if maker else None) or "Unnamed display",
            "panel_id": parts[1] if len(parts) >= 3 else None,
            "mode": f"{mode.width} × {mode.height}" if ok and mode.width else None,
            "refresh": f"{mode.frequency} Hz" if ok and mode.frequency > 1 else None,
            "native": "{} × {}".format(*edid["native"]) if edid.get("native") else None,
            # A rotated screen reports its sides swapped, so compare them unordered.
            "is_native": (sorted(edid["native"]) == sorted((mode.width, mode.height))
                          if ok and edid.get("native") else None),
            "size": f"{edid['diagonal']}\"" if edid.get("diagonal") else None,
            "year": edid.get("year"),
            "link": "Virtual (software)" if virtual else LINKS.get(link),
            "virtual": virtual,
            "built_in": built_in,
            "is_primary": bool(adapter.flags & 0x4),
            "adapter": adapter.string or None,
        })
    displays.sort(key=lambda d: not d["is_primary"])
    return {"displays": displays}
