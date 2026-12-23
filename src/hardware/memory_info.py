"""Installed memory modules, channel layout and headroom."""

import re
from typing import Any, Dict, Optional

import psutil

from .utils import clean, to_int
from .wmi_snapshot import first, fragment

# SMBIOS 3.x, Memory Device (type 17), memory type.
MEMORY_TYPES = {20: "DDR", 21: "DDR2", 22: "DDR2 FB-DIMM", 24: "DDR3", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2",
                29: "LPDDR3", 30: "LPDDR4", 32: "HBM", 33: "HBM2", 34: "DDR5", 35: "LPDDR5", 36: "HBM3"}
# Win32_PhysicalMemory.FormFactor uses CIM numbering, where 8 is DIMM (SMBIOS says 9).
FORM_FACTORS = {8: "DIMM", 12: "SO-DIMM"}
# JEDEC JEP-106: bank byte then manufacturer byte. Only the module maker's leading four
# digits count; matching anywhere in the string finds the DRAM chip maker instead.
JEDEC = {"80AD": "SK hynix", "00AD": "SK hynix", "AD00": "SK hynix", "80CE": "Samsung", "00CE": "Samsung",
         "CE00": "Samsung", "802C": "Micron", "002C": "Micron", "2C00": "Micron", "0198": "Kingston",
         "9801": "Kingston", "029E": "Corsair", "9E02": "Corsair", "04CB": "ADATA", "CB04": "ADATA",
         "04CD": "G.Skill", "CD04": "G.Skill", "859B": "Crucial", "9B85": "Crucial", "059B": "Crucial",
         "04EF": "Team Group", "EF04": "Team Group", "830B": "Nanya", "0B83": "Nanya", "8551": "Qimonda"}


def _maker(raw: Any) -> Optional[str]:
    text = clean(raw)
    if not text:
        return None
    code = text.upper().removeprefix("0X").replace(" ", "")
    if re.fullmatch(r"[0-9A-F]{4,}", code):
        return JEDEC.get(code[:4]) or f"Unlisted (JEDEC {code[:4]})"
    return text


def _channel(locator: str, bank: str) -> Optional[str]:
    """Channel letter, only when the firmware's slot label states it.

    'BANK 0' style labels are numbered differently by every vendor, so they are not
    used: a wrong guess would claim dual-channel on a single-channel machine.
    """
    text = f"{locator} {bank}".upper()
    match = re.search(r"CHANNEL\s*-?\s*([A-H])", text) or re.search(r"DIMM[\s_-]*([A-H])(?:[\s_-]*\d)?\b", text)
    return match.group(1) if match else None


def get_memory_info(snapshot=None) -> Dict[str, Any]:
    visible = psutil.virtual_memory().total
    modules = []
    for index, item in enumerate(fragment(snapshot, "memory_modules")):
        locator, bank = clean(item.get("DeviceLocator")) or "", clean(item.get("BankLabel")) or ""
        rated, running = to_int(item.get("Speed")) or None, to_int(item.get("ConfiguredClockSpeed")) or None
        modules.append({
            "slot": locator or bank or f"Module {index + 1}",
            "size_gb": round((to_int(item.get("Capacity")) or 0) / 1024 ** 3, 1) or None,
            "type": MEMORY_TYPES.get(to_int(item.get("SMBIOSMemoryType"))),
            "rated": rated,
            "running": running,
            "maker": _maker(item.get("Manufacturer")),
            "part": clean(item.get("PartNumber")),
            "serial": clean(item.get("SerialNumber")),
            "form": FORM_FACTORS.get(to_int(item.get("FormFactor"))),
            "channel": _channel(locator, bank),
        })

    array = first(snapshot, "memory_array")
    slots = max(to_int(array.get("MemoryDevices")) or 0, len(modules)) or None
    # Both fields are kilobytes. 0x80000000 is the documented 'see the Ex field' marker.
    maximum = to_int(array.get("MaxCapacityEx")) or to_int(array.get("MaxCapacity")) or 0
    max_gb = round(maximum / 1024 ** 2) if maximum else None
    installed = sum(m["size_gb"] or 0 for m in modules) or None
    if max_gb and installed and max_gb < installed:
        max_gb = None  # Some boards understate this; a limit below what is fitted is not one.

    channels = [m["channel"] for m in modules]
    layout = None
    if len(modules) == 1 and modules[0]["form"]:
        layout = "Single channel"
    elif modules and all(channels):
        count = len(set(channels))
        layout = {1: "Single channel", 2: "Dual channel", 4: "Quad channel"}.get(count, f"{count} channels")

    running = [m["running"] for m in modules if m["running"]]
    return {
        "installed_gb": installed,
        "visible_gb": round(visible / 1024 ** 3, 1),
        "type": modules[0]["type"] if modules else None,
        "speed": min(running) if running else None,
        "layout": layout,
        "slots_total": slots,
        "slots_used": len(modules) or None,
        "max_gb": max_gb,
        "modules": modules,
    }
