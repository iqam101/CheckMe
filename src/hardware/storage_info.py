"""Physical drives, their health, and mounted volumes."""

import os
from typing import Any, Dict, Optional

import psutil

from .utils import clean, format_bytes, to_int
from .wmi_snapshot import fragment

_BUS = {1: "SCSI", 3: "ATA", 7: "USB", 8: "RAID controller", 9: "iSCSI", 10: "SAS", 11: "SATA", 12: "SD card",
        13: "MMC", 14: "Virtual", 15: "File-backed virtual", 16: "Storage Spaces", 17: "NVMe", 19: "UFS"}
_HEALTH = {0: "Healthy", 1: "Warning", 2: "Unhealthy"}


def _sold_as(size: int) -> Optional[str]:
    """Decimal capacity, as printed on the drive."""
    if not size:
        return None
    return f"{size / 1e12:.3g} TB" if size >= 995e9 else f"{round(size / 1e9)} GB"


def _kind(media: Optional[int], bus: Optional[int], model: str) -> Optional[str]:
    # Intel RST hides an NVMe drive's bus behind "RAID", but the model still says NVMe.
    if bus == 17 or "NVME" in model.upper():
        return "NVMe SSD"
    if media == 4:
        return "SATA SSD" if bus == 11 else "SSD"
    return {3: "Hard disk (HDD)", 5: "Storage-class memory"}.get(media)


def get_storage_info(snapshot=None) -> Dict[str, Any]:
    physical = {str(p.get("DeviceId")): p for p in fragment(snapshot, "physical_disks")}
    counters = {str(c.get("DeviceId")): c for c in fragment(snapshot, "reliability")}
    letters = {}
    for part in fragment(snapshot, "partitions"):
        letter = str(part.get("DriveLetter") or "")[:1]
        if letter.isalpha():
            letters[f"{letter.upper()}:"] = to_int(part.get("DiskNumber"))
    system_drive = os.environ.get("SystemDrive", "C:").upper()

    drives = []
    for disk in fragment(snapshot, "disks"):
        size = to_int(disk.get("Size")) or 0
        if disk.get("IsOffline") or not size:
            continue
        number = to_int(disk.get("Number"))
        extra = physical.get(str(number), {})
        smart = counters.get(str(number), {})
        model = clean(disk.get("FriendlyName")) or "Unnamed drive"
        bus = to_int(extra.get("BusType")) or to_int(disk.get("BusType"))
        code = to_int(extra.get("HealthStatus"))
        code = to_int(disk.get("HealthStatus")) if code is None else code
        uncorrected = [to_int(smart.get(k)) for k in ("ReadErrorsUncorrected", "WriteErrorsUncorrected")]
        wear, temperature, hours = (to_int(smart.get(k)) for k in ("Wear", "Temperature", "PowerOnHours"))
        drives.append({
            "number": number,
            "model": model,
            "kind": _kind(to_int(extra.get("MediaType")), bus, model),
            "bus": _BUS.get(bus),
            "size": size,
            "size_text": format_bytes(size),
            "sold_as": _sold_as(size),
            "health": _HEALTH.get(code),
            "serial": clean(disk.get("SerialNumber")),
            "firmware": clean(extra.get("FirmwareVersion")),
            "is_system": number is not None and letters.get(system_drive) == number,
            "life_left": 100 - wear if wear is not None and 0 <= wear <= 100 else None,
            "temperature": temperature if temperature and 0 < temperature < 120 else None,
            "hours": hours or None,
            "errors": sum(v for v in uncorrected if v) if any(v is not None for v in uncorrected) else None,
        })
    drives.sort(key=lambda d: (not d["is_system"], d["number"] or 0))

    volumes = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        letter = part.device.rstrip("\\").upper()
        volumes.append({
            "letter": letter,
            "file_system": part.fstype,
            "total": format_bytes(usage.total),
            "used": format_bytes(usage.used),
            "free": format_bytes(usage.free) or "0 MB",
            "percent": usage.percent,
            "disk": letters.get(letter),
            "is_system": letter == system_drive,
        })

    return {
        "drives": drives,
        "volumes": volumes,
        "total_text": format_bytes(sum(d["size"] for d in drives)),
        "system_kind": next((d["kind"] for d in drives if d["is_system"]), None),
        "has_smart": bool(counters),
    }
