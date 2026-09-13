import re
from typing import Any, Dict, List

import psutil

from .wmi_snapshot import fragment

# SMBIOS Memory Type mapping (DMTF SMBIOS spec, Memory Device type 17).
SMBIOS_MEMORY_TYPES = {
    0: "Unknown",
    1: "Other",
    2: "DRAM",
    20: "DDR",
    21: "DDR2",
    22: "DDR2 FB-DIMM",
    24: "DDR3",
    25: "FBD2",
    26: "DDR4",
    27: "LPDDR",
    28: "LPDDR2",
    29: "LPDDR3",
    30: "LPDDR4",
    31: "Logical non-volatile device",
    32: "HBM",
    33: "HBM2",
    34: "DDR5",
    35: "LPDDR5",
    36: "HBM3",
}

# SMBIOS Form Factor mapping (DMTF standard).
FORM_FACTORS = {
    1: "Other",
    2: "Unknown",
    3: "SIMM",
    4: "SIP",
    5: "Chip (soldered)",
    6: "DIP",
    7: "ZIP",
    8: "Proprietary",
    9: "DIMM (desktop)",
    10: "TSOP",
    11: "Row of chips (soldered)",
    12: "SODIMM (laptop)",
    13: "SRIMM",
    14: "FB-DIMM",
    15: "Die",
    24: "LPDIMM",
}

# JEDEC manufacturer IDs seen in SMBIOS Manufacturer strings.
MANUFACTURER_MAP = {
    "80AD": "SK Hynix",
    "00AD": "SK Hynix",
    "AD00": "SK Hynix",
    "8AAD": "SK Hynix",
    "80CE": "Samsung",
    "00CE": "Samsung",
    "CE00": "Samsung",
    "802C": "Micron",
    "002C": "Micron",
    "2C00": "Micron",
    "0198": "Kingston",
    "029E": "Corsair",
    "04CB": "A-Data",
    "04CD": "G.Skill",
    "0B0B": "Crucial",
    "059B": "Crucial / Micron",
}

HEX_DIGITS = set("0123456789ABCDEFabcdef")


def decode_manufacturer(raw_mfg: str) -> str:
    """Decode a raw JEDEC manufacturer code into a recognisable brand name."""
    if not raw_mfg:
        return "Not reported"
    cleaned = raw_mfg.strip()
    if not cleaned:
        return "Not reported"
    for code, name in MANUFACTURER_MAP.items():
        if code.lower() in cleaned.lower():
            return name
    # Anything that is not a bare hex code is already a readable vendor name.
    if all(c in HEX_DIGITS for c in cleaned.replace(" ", "")):
        return f"Unrecognised JEDEC code ({cleaned})"
    return cleaned


def _channel_of(locator: str, bank: str) -> str:
    """Derive the memory channel a module sits on from its SMBIOS locator strings.

    OEM firmware labels slots in a handful of conventions: "ChannelA-DIMM0",
    "DIMM A1", "BANK 0" and so on. Counting modules is not enough to prove
    dual-channel operation - two sticks can share one channel.
    """
    text = f"{locator} {bank}".upper()

    match = re.search(r"CHANNEL\s*([A-D])", text)
    if match:
        return match.group(1)
    match = re.search(r"\bCH(?:AN)?\s*([A-D0-3])\b", text)
    if match:
        return match.group(1)
    # "DIMM A1" / "DIMMA" style.
    match = re.search(r"DIMM\s*([A-D])\d*", text)
    if match:
        return match.group(1)
    # Numeric channel conventions: ChannelA is index 0, ChannelB index 1, etc.
    match = re.search(r"\bBANK\s*(\d+)", text)
    if match:
        return match.group(1)
    return ""


def get_memory_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve installed RAM, per-slot module details and real channel configuration."""
    vm = psutil.virtual_memory()
    total_gb = round(vm.total / (1024 ** 3), 1)

    info: Dict[str, Any] = {
        "total_gb": total_gb,
        "used_gb": round(vm.used / (1024 ** 3), 1),
        "available_gb": round(vm.available / (1024 ** 3), 1),
        "percent_used": vm.percent,
        "total_slots": 0,
        "used_slots": 0,
        "max_capacity_gb": 0,
        "primary_type": "Not reported",
        "primary_speed": "Not reported",
        "channel_mode": "Not reported",
        "dual_channel": False,
        "upgrade_advice": "",
        "slots": [],
    }

    # 1. Motherboard memory array: total slots and the board's maximum capacity.
    #    MaxCapacityEx is a 64-bit byte count; the legacy MaxCapacity is a 32-bit KB
    #    value that overflows and is frequently reported as 0 or garbage.
    array_data = fragment(snapshot, "memory_array")
    if array_data:
        item = array_data[0] if isinstance(array_data, list) else array_data
        if isinstance(item, dict):
            try:
                devices = int(item.get("MemoryDevices") or 0)
                if devices > 0:
                    info["total_slots"] = devices
            except (TypeError, ValueError):
                pass

            max_gb = 0
            try:
                max_ex_bytes = int(item.get("MaxCapacityEx") or 0)
                if max_ex_bytes > 0:
                    max_gb = round(max_ex_bytes / (1024 ** 3))
            except (TypeError, ValueError):
                pass
            if not max_gb:
                try:
                    max_kb = int(item.get("MaxCapacity") or 0)
                    if max_kb > 0:
                        max_gb = round(max_kb / (1024 * 1024))
                except (TypeError, ValueError):
                    pass
            info["max_capacity_gb"] = max_gb

    # 2. Installed physical modules.
    mem_data = fragment(snapshot, "memory_modules")

    modules: List[Dict[str, Any]] = []
    channels: List[str] = []

    if mem_data:
        items = [mem_data] if isinstance(mem_data, dict) else mem_data
        items = [i for i in items if isinstance(i, dict)]
        info["used_slots"] = len(items)

        for idx, item in enumerate(items):
            try:
                cap_bytes = int(item.get("Capacity") or 0)
            except (TypeError, ValueError):
                cap_bytes = 0
            cap_gb = round(cap_bytes / (1024 ** 3), 1) if cap_bytes else 0.0

            try:
                smbios_type = int(item.get("SMBIOSMemoryType") or 0)
            except (TypeError, ValueError):
                smbios_type = 0
            mem_type = SMBIOS_MEMORY_TYPES.get(smbios_type, "Not reported")
            if idx == 0 and mem_type not in ("Unknown", "Other", "Not reported"):
                info["primary_type"] = mem_type

            try:
                speed = int(item.get("Speed") or 0)
            except (TypeError, ValueError):
                speed = 0
            try:
                conf_speed = int(item.get("ConfiguredClockSpeed") or 0) or speed
            except (TypeError, ValueError):
                conf_speed = speed
            if idx == 0 and conf_speed:
                info["primary_speed"] = f"{conf_speed} MT/s"

            try:
                raw_ff = int(item.get("FormFactor") or 0)
            except (TypeError, ValueError):
                raw_ff = 0

            locator = (item.get("DeviceLocator") or "").strip()
            bank = (item.get("BankLabel") or "").strip()
            slot_name = locator or bank or f"Slot #{idx + 1}"

            channel = _channel_of(locator, bank)
            channels.append(channel)

            modules.append({
                "slot_name": slot_name,
                "bank_label": bank or "Not reported",
                "channel": channel or "Not reported",
                "capacity_gb": cap_gb,
                "type": mem_type,
                "speed_mhz": speed,
                "configured_speed_mhz": conf_speed,
                "manufacturer": decode_manufacturer(item.get("Manufacturer", "")),
                "part_number": (item.get("PartNumber") or "").strip() or "Not reported",
                "serial_number": (item.get("SerialNumber") or "").strip() or "Not reported",
                "form_factor": FORM_FACTORS.get(raw_ff, "Not reported"),
            })

    info["slots"] = modules

    # Physically installed capacity from SMBIOS. Windows reserves a slice of RAM for
    # firmware and integrated graphics, so psutil reports 15.9 GB on a 16 GB machine -
    # which would otherwise trip "under 16 GB" comparisons.
    installed = sum(m["capacity_gb"] for m in modules)
    info["installed_gb"] = round(installed, 1) if installed > 0 else total_gb

    # 3. Channel mode, derived from the slots the modules actually occupy.
    distinct_channels = {c for c in channels if c}
    if len(modules) <= 1:
        info["channel_mode"] = "Single-channel" if modules else "Not reported"
        info["dual_channel"] = False
    elif len(distinct_channels) >= 2:
        names = {2: "Dual-channel", 3: "Triple-channel", 4: "Quad-channel"}
        info["channel_mode"] = names.get(len(distinct_channels), f"{len(distinct_channels)}-channel")
        info["dual_channel"] = True
    elif distinct_channels:
        # Every module resolved to the same channel - genuinely single-channel.
        info["channel_mode"] = "Single-channel (all modules share one channel)"
        info["dual_channel"] = False
    else:
        # Firmware gave no usable channel labels; report what is known instead of guessing.
        info["channel_mode"] = f"{len(modules)} modules installed (channel layout not reported by firmware)"
        info["dual_channel"] = False

    if info["total_slots"] == 0:
        info["total_slots"] = max(1, len(modules))

    # 4. Expansion advice. Uses installed capacity so it agrees with the headline
    #    figure rather than the slightly lower OS-visible total.
    capacity_gb = info["installed_gb"]
    free_slots = info["total_slots"] - info["used_slots"]
    max_str = f" This board supports up to {info['max_capacity_gb']} GB." if info["max_capacity_gb"] else ""
    if free_slots > 0:
        plural = "slot is" if free_slots == 1 else "slots are"
        info["upgrade_advice"] = f"{free_slots} memory {plural} free for expansion.{max_str}"
    else:
        info["upgrade_advice"] = (
            f"All {info['total_slots']} memory slots are populated ({capacity_gb} GB installed). "
            f"Expansion requires replacing existing modules.{max_str}"
        )

    return info
