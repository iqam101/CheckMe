"""Processor identity, topology, cache and virtualisation."""

import ctypes
import platform
import re
from typing import Any, Dict, List, Optional

import psutil

from .utils import clean, registry, to_int
from .wmi_snapshot import first, fragment

_CPU_KEY = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"

# IsProcessorFeaturePresent PF_* codes from winnt.h.
FEATURES = [(6, "SSE"), (10, "SSE2"), (13, "SSE3"), (36, "SSSE3"), (37, "SSE4.1"), (38, "SSE4.2"),
            (39, "AVX"), (40, "AVX2"), (41, "AVX-512F"), (28, "RDRAND"),
            (19, "NEON"), (30, "ARMv8 Crypto"), (31, "ARMv8 CRC32")]
PF_VIRT_FIRMWARE_ENABLED = 21


def _features() -> List[str]:
    check = ctypes.windll.kernel32.IsProcessorFeaturePresent
    return [name for code, name in FEATURES if check(code)]


def _virtualization(record: Dict[str, Any], machine: Dict[str, Any]) -> Optional[str]:
    """Windows reports the firmware flag as False while a hypervisor owns the feature,
    so with Hyper-V, WSL2 or core isolation running, 'False' means the opposite."""
    if machine.get("HypervisorPresent"):
        return "On (in use by Windows)"
    if ctypes.windll.kernel32.IsProcessorFeaturePresent(PF_VIRT_FIRMWARE_ENABLED):
        return "On"
    flag = record.get("VirtualizationFirmwareEnabled")
    return None if flag is None else ("On" if flag else "Off in firmware")


def _kb(size: int) -> Optional[str]:
    if not size:
        return None
    return f"{size / 1024:g} MB" if size >= 1024 else f"{size} KB"


def get_cpu_info(snapshot=None) -> Dict[str, Any]:
    record = first(snapshot, "processor")
    full = clean(registry(_CPU_KEY, "ProcessorNameString")) or clean(record.get("Name"))
    name = None
    if full:
        name = re.sub(r"\((R|TM|C)\)|\bCPU\b|\bProcessor\b|@.*$|\d+-Core", "", full, flags=re.I)
        name = re.sub(r"\s+", " ", name).strip()

    # The rated base clock is printed in Intel's name string. Windows' MaxClockSpeed can be
    # the configured (cTDP-up) figure instead, so it is only the fallback.
    label = re.search(r"@\s*([\d.]+)\s*GHz", full or "", re.I)
    nominal = to_int(record.get("MaxClockSpeed")) or to_int(registry(_CPU_KEY, "~MHz"))

    # Win32_CacheMemory.Level: 3 = L1, 4 = L2, 5 = L3, with several entries per level.
    cache = {3: 0, 4: 0, 5: 0}
    for entry in fragment(snapshot, "cache"):
        level = to_int(entry.get("Level"))
        if level in cache:
            cache[level] += to_int(entry.get("InstalledSize")) or 0

    ident = re.search(r"Family (\d+) Model (\d+) Stepping (\d+)", str(registry(_CPU_KEY, "Identifier") or ""))
    vendor = clean(registry(_CPU_KEY, "VendorIdentifier"))
    return {
        "name": name,
        "full_name": full,
        "vendor": {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(vendor, vendor),
        "architecture": {"AMD64": "64-bit (x64)", "ARM64": "64-bit (ARM64)", "x86": "32-bit"}.get(platform.machine()),
        "cores": psutil.cpu_count(logical=False) or to_int(record.get("NumberOfCores")),
        "threads": psutil.cpu_count(logical=True) or to_int(record.get("NumberOfLogicalProcessors")),
        "base_ghz": float(label.group(1)) if label else (round(nominal / 1000, 2) if nominal else None),
        "nominal_mhz": nominal,
        "l1": _kb(cache[3]),
        "l2": _kb(cache[4] or to_int(record.get("L2CacheSize")) or 0),
        "l3": _kb(cache[5] or to_int(record.get("L3CacheSize")) or 0),
        "socket": clean(record.get("SocketDesignation")),
        "virtualization": _virtualization(record, first(snapshot, "computer_system")),
        "identifier": "Family {}, model {}, stepping {}".format(*ident.groups()) if ident else None,
        "features": _features(),
    }
