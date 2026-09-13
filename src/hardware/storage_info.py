import os
from typing import Any, Dict, List, Optional

import psutil

from .utils import format_bytes
from .wmi_snapshot import fragment


def _as_list(data: Any) -> List[Dict[str, Any]]:
    if not data:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return []


def _format_marketing_size(size_bytes: int) -> str:
    """Render capacity the way the drive is sold (decimal GB/TB).

    A 256 GB SSD shows as 238.5 GiB in Windows. Showing only the binary figure makes
    users think capacity is missing, so both are reported.
    """
    if size_bytes <= 0:
        return ""
    gb = size_bytes / 1_000_000_000
    if gb >= 1000:
        return f"{gb / 1000:.1f} TB"
    return f"{round(gb)} GB"


def _classify_media(raw_media: str, bus: str, model: str) -> str:
    """Classify a disk from the data Windows reports, in order of reliability."""
    media = (raw_media or "").strip().upper()
    bus_up = (bus or "").strip().upper()
    model_up = (model or "").strip().upper()

    is_nvme = bus_up == "NVME" or "NVME" in model_up
    if is_nvme:
        return "NVMe SSD"
    if media == "SSD":
        return "SATA SSD" if bus_up in ("SATA", "ATA", "RAID", "SCSI") else "SSD"
    if media == "HDD":
        return "Mechanical HDD"
    if media == "SCM":
        return "Storage class memory"
    if bus_up == "USB":
        return "USB external drive"
    if "SSD" in model_up:
        return "SSD"
    return "Not reported"


def _partition_disk_map(partition_data: Any) -> Dict[str, int]:
    """Map drive letter -> physical disk number."""
    mapping: Dict[str, int] = {}
    for part in _as_list(partition_data):
        letter = str(part.get("DriveLetter") or "").strip()
        try:
            number = int(part.get("DiskNumber"))
        except (TypeError, ValueError):
            continue
        if letter:
            mapping[f"{letter}:".upper()] = number
    return mapping


def get_storage_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve attached physical drives, their media type, SMART health and volumes."""
    info: Dict[str, Any] = {
        "total_storage_gb": 0,
        "total_storage_str": "Not reported",
        "system_drive_type": "Not reported",
        "has_nvme": False,
        "physical_disks": [],
        "partitions": [],
    }

    # 1. MSFT_PhysicalDisk supplies the authoritative MediaType and BusType.
    phys_by_id: Dict[str, Dict[str, Any]] = {}
    for p in _as_list(fragment(snapshot, "physical_disks")):
        dev_id = str(p.get("DeviceId", "")).strip()
        if dev_id:
            phys_by_id[dev_id] = p

    # 2. Only disks currently online are reported - no phantom or detached devices.
    disk_data = fragment(snapshot, "disks")

    letter_to_disk = _partition_disk_map(fragment(snapshot, "partitions"))
    system_drive = os.environ.get("SystemDrive", "C:").rstrip("\\").upper()
    system_disk_number = letter_to_disk.get(system_drive)

    total_bytes = 0
    disks: List[Dict[str, Any]] = []

    for d in _as_list(disk_data):
        try:
            number = int(d.get("Number"))
        except (TypeError, ValueError):
            number = -1
        model = (d.get("FriendlyName") or "Disk").strip()
        try:
            size_b = int(d.get("Size") or 0)
        except (TypeError, ValueError):
            size_b = 0
        health = str(d.get("HealthStatus") or "").strip()
        op_status = str(d.get("OperationalStatus") or "").strip()
        bus = str(d.get("BusType") or "").strip()
        serial = str(d.get("SerialNumber") or "").strip()

        physical = phys_by_id.get(str(number), {})
        raw_media = str(physical.get("MediaType") or "").strip()
        if not bus or bus.upper() in ("RAID", "SCSI", "FIXED"):
            # Get-Disk reports the controller's bus; Get-PhysicalDisk knows the real one.
            phys_bus = str(physical.get("BusType") or "").strip()
            if phys_bus:
                bus = phys_bus

        media_display = _classify_media(raw_media, bus, model)
        if media_display == "NVMe SSD":
            info["has_nvme"] = True

        total_bytes += size_b

        is_healthy = health.upper() in ("HEALTHY", "OK") and op_status.upper() in ("OK", "HEALTHY", "ONLINE")
        if health:
            health_text = "Healthy (SMART OK)" if is_healthy else f"Warning: {health} / {op_status}"
        else:
            health_text = "Health not reported"

        disks.append({
            "disk_number": number,
            "model": model,
            "media_type": media_display,
            "bus_type": bus or "Not reported",
            "size_str": format_bytes(size_b),
            "size_marketing": _format_marketing_size(size_b),
            "size_bytes": size_b,
            "health": health_text,
            "is_healthy": is_healthy,
            "is_system_disk": number == system_disk_number,
            "serial_number": serial or "Not reported",
        })

    info["physical_disks"] = disks
    info["total_storage_gb"] = round(total_bytes / (1024 ** 3))
    info["total_storage_str"] = format_bytes(total_bytes) if total_bytes else "Not reported"

    # 3. The Windows disk decides the machine's responsiveness, so name that one
    #    specifically rather than assuming the fastest drive present is the boot drive.
    system_disk = next((d for d in disks if d["is_system_disk"]), None)
    if system_disk:
        info["system_drive_type"] = system_disk["media_type"]
    elif disks:
        info["system_drive_type"] = disks[0]["media_type"]

    # 4. Mounted volumes.
    partitions: List[Dict[str, Any]] = []
    try:
        for p in psutil.disk_partitions(all=False):
            if not p.device or "cdrom" in p.opts.lower():
                continue
            try:
                usage = psutil.disk_usage(p.mountpoint)
            except (PermissionError, OSError):
                continue
            letter = p.device.rstrip("\\").upper()
            partitions.append({
                "drive_letter": letter,
                "mountpoint": p.mountpoint,
                "file_system": p.fstype or "Not reported",
                "total_gb": round(usage.total / (1024 ** 3), 1),
                "used_gb": round(usage.used / (1024 ** 3), 1),
                "free_gb": round(usage.free / (1024 ** 3), 1),
                "percent_used": usage.percent,
                "disk_number": letter_to_disk.get(letter),
                "is_system_volume": letter == system_drive,
            })
    except Exception:
        pass

    info["partitions"] = partitions
    return info
