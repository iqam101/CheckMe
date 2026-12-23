"""Graphics adapters."""

import re
from typing import Any, Dict, Optional

from . import native
from .utils import cim_date, clean, format_bytes, to_int
from .wmi_snapshot import fragment


def classify(name: str, pnp_id: str) -> str:
    """'dedicated', 'integrated' or 'virtual'.

    Physical adapters sit on the PCI bus. "Radeon" alone does not mean dedicated: AMD's
    integrated parts are named 'Radeon Graphics', 'Vega 8' or with an M suffix (780M).
    """
    upper = name.upper()
    if not pnp_id.upper().startswith("PCI\\"):
        return "integrated" if any(k in upper for k in ("ADRENO", "MALI")) else "virtual"
    if "VMWARE" in upper or "VIRTUALBOX" in upper or "HYPER-V" in upper:
        return "virtual"
    if "NVIDIA" in upper or "VEN_10DE" in pnp_id.upper():
        return "dedicated"
    if "VEN_8086" in pnp_id.upper():
        return "dedicated" if re.search(r"\bARC\b.*\b[AB]\d{3}", upper) else "integrated"
    if re.search(r"RADEON(\(TM\))?\s*(\w+\s+)?GRAPHICS$|VEGA\s*\d+\s*GRAPHICS|RADEON(\(TM\))?\s*\d{3}M\b"
                 r"|RADEON(\(TM\))?\s*R[2-7]\s*GRAPHICS|RADEON(\(TM\))?\s*VEGA\s*\d+\b", upper):
        return "integrated"
    return "dedicated"


def _memory(kind: str, sizes: Optional[Dict[str, int]]) -> Optional[str]:
    if kind == "virtual" or not sizes:
        return None
    dedicated, shared = format_bytes(sizes["dedicated"]), format_bytes(sizes["shared"])
    if kind == "integrated":
        return f"Shares system memory (up to {shared}, {dedicated} reserved)" if dedicated and shared else None
    return f"{dedicated} dedicated" if dedicated else None


def get_gpu_info(snapshot=None) -> Dict[str, Any]:
    memory = native.graphics_memory()
    adapters = []
    for card in fragment(snapshot, "video_controllers"):
        name = clean(card.get("Name")) or "Unnamed adapter"
        kind = classify(name, str(card.get("PNPDeviceID") or ""))
        width, height = to_int(card.get("CurrentHorizontalResolution")), to_int(card.get("CurrentVerticalResolution"))
        adapters.append({
            "name": name,
            "kind": kind,
            "vendor": clean(card.get("AdapterCompatibility")),
            "memory": _memory(kind, memory.get(name.lower())),
            "driver": clean(card.get("DriverVersion")),
            "driver_date": cim_date(card.get("DriverDate")),
            "mode": f"{width} × {height}" if width and height else None,
            "status": {"OK": "Working", "Error": "Reporting an error", "Degraded": "Degraded"}.get(card.get("Status")),
        })
    order = {"dedicated": 0, "integrated": 1, "virtual": 2}
    adapters.sort(key=lambda a: order[a["kind"]])
    real = [a for a in adapters if a["kind"] != "virtual"]
    return {"adapters": adapters, "primary": real[0]["name"] if real else None}
