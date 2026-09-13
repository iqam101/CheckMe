import datetime
import winreg
from typing import Any, Dict, List, Optional

from .wmi_snapshot import fragment

# Device class GUID for "Display adapters" in HKLM\SYSTEM\...\Control\Class.
DISPLAY_CLASS_GUID = "{4d36e968-e325-11ce-bfc1-08002be10318}"

# Win32_VideoController.AdapterRAM is a 32-bit field. Values at or above this point are
# the saturated reading a >=4 GB adapter produces and must not be shown as real VRAM.
ADAPTER_RAM_SATURATION = 4_290_000_000


def _read_vram_from_registry() -> Dict[str, int]:
    """Map adapter description -> dedicated video memory in bytes, read from the driver key.

    AdapterRAM saturates at 4 GB and reports nonsense for modern cards (commonly
    4293918720 for an 8 GB GPU). The driver writes the true size to
    HardwareInformation.qwMemorySize, which is 64-bit.
    """
    sizes: Dict[str, int] = {}
    base = r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + DISPLAY_CLASS_GUID
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                except OSError:
                    break
                idx += 1
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as key:
                        try:
                            desc = str(winreg.QueryValueEx(key, "DriverDesc")[0]).strip()
                        except OSError:
                            continue
                        size = None
                        for value_name in ("HardwareInformation.qwMemorySize",
                                           "HardwareInformation.MemorySize"):
                            try:
                                raw = winreg.QueryValueEx(key, value_name)[0]
                            except OSError:
                                continue
                            if isinstance(raw, (bytes, bytearray)):
                                size = int.from_bytes(raw, "little")
                            else:
                                try:
                                    size = int(raw)
                                except (TypeError, ValueError):
                                    size = None
                            if size:
                                break
                        if desc and size and size > 0:
                            sizes[desc.lower()] = size
                except OSError:
                    continue
    except OSError:
        pass
    return sizes


def _format_vram(byte_size: Optional[int]) -> str:
    if not byte_size or byte_size <= 0:
        return ""
    mb = byte_size / (1024 * 1024)
    if mb >= 1024:
        return f"{round(mb / 1024, 1)} GB dedicated"
    return f"{round(mb)} MB dedicated"


def _parse_driver_date(raw: Any) -> str:
    if not raw:
        return "Not reported"
    text = str(raw)
    if "Date(" in text:
        try:
            ts = int(text.split("(")[1].split(")")[0]) / 1000.0
            return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        except Exception:
            return text
    return text.split("T")[0].split(" ")[0]


def get_gpu_info(display_info: Optional[Dict[str, Any]] = None, snapshot=None) -> Dict[str, Any]:
    """Retrieve graphics adapters, real VRAM size, and driver details.

    `display_info` is supplied by the auditor so the display enumeration is not repeated
    during a single scan.
    """
    gpus: List[Dict[str, Any]] = []
    primary_gpu = "No graphics adapter reported"

    registry_vram = _read_vram_from_registry()

    controllers = fragment(snapshot, "video_controllers")

    if controllers:
        if isinstance(controllers, dict):
            controllers = [controllers]

        for c in controllers:
            if not isinstance(c, dict):
                continue
            name = (c.get("Name") or "Graphics Adapter").strip()
            manuf = (c.get("AdapterCompatibility") or "Not reported").strip()
            pnp_id = str(c.get("PNPDeviceID") or "")

            lowered = f"{name} {manuf} {pnp_id}".lower()
            is_virtual = any(k in lowered for k in
                             ["iddcx", "virtual", "remote", "citrix", "rdp", "meta driver"])
            is_dedicated = any(k in lowered for k in
                               ["nvidia", "geforce", "radeon", "rtx", "gtx", "quadro", "arc a"])

            # Prefer the 64-bit registry value; fall back to AdapterRAM only when the
            # driver key had nothing and the value is below the 4 GB saturation point.
            vram_bytes = registry_vram.get(name.lower())
            vram_source = "Driver (qwMemorySize)"
            if not vram_bytes:
                try:
                    raw_ram = int(c.get("AdapterRAM") or 0)
                except (TypeError, ValueError):
                    raw_ram = 0
                if 0 < raw_ram < ADAPTER_RAM_SATURATION:
                    vram_bytes = raw_ram
                    vram_source = "WMI AdapterRAM"

            vram_str = _format_vram(vram_bytes)
            if not vram_str:
                vram_str = "Not reported by driver" if is_dedicated else "Shared system memory"
                vram_source = ""

            # VideoModeDescription reads "1366 x 768 x 4294967296 colors"; rebuild it
            # from the width/height and bit depth so it is legible.
            res_str = "Not reported"
            raw_mode = str(c.get("VideoModeDescription") or "")
            bpp = c.get("CurrentBitsPerPixel")
            hz = c.get("CurrentRefreshRate")
            if " x " in raw_mode:
                dims = raw_mode.split(" x ")
                if len(dims) >= 2 and dims[0].strip().isdigit() and dims[1].strip().isdigit():
                    res_str = f"{dims[0].strip()} x {dims[1].strip()}"
                    if bpp:
                        res_str += f", {bpp}-bit"
                    if hz:
                        res_str += f" @ {hz} Hz"
            elif hz and bpp:
                res_str = f"{bpp}-bit @ {hz} Hz"

            revision = "Not reported"
            upper_pnp = pnp_id.upper()
            if "REV_" in upper_pnp:
                revision = upper_pnp.split("REV_")[1].split("\\")[0].split("&")[0]

            if is_virtual:
                gpu_type = "Virtual display adapter"
            elif is_dedicated:
                gpu_type = "Dedicated GPU"
            else:
                gpu_type = "Integrated graphics"

            gpus.append({
                "name": name,
                "type": gpu_type,
                "board_manuf": manuf,
                "video_processor": str(c.get("VideoProcessor") or name),
                "revision": revision,
                "vram": vram_str,
                "vram_bytes": vram_bytes or 0,
                "vram_source": vram_source,
                "driver_version": str(c.get("DriverVersion") or "Not reported"),
                "driver_date": _parse_driver_date(c.get("DriverDate")),
                "resolution": str(res_str),
                "is_dedicated": is_dedicated,
                "is_virtual": is_virtual,
                "status": str(c.get("Status") or "Not reported"),
            })

        # A dedicated GPU is the headline adapter when present; otherwise the first
        # real (non-virtual) adapter is.
        real_gpus = [g for g in gpus if not g["is_virtual"]]
        if real_gpus:
            primary_gpu = next((g["name"] for g in real_gpus if g["is_dedicated"]), real_gpus[0]["name"])

    displays = (display_info or {}).get("displays", [])
    monitors = [{
        "name": d.get("name", "Display"),
        "model_id": d.get("hardware_id", "Not reported"),
        "mode": f"{d.get('resolution')} ({d.get('color_depth')}) @ {d.get('refresh_rate')}",
        "output_type": "Internal panel" if d.get("is_primary") else "External display output",
        "is_primary": d.get("is_primary", False),
    } for d in displays]

    return {
        "primary_gpu": primary_gpu,
        "gpu_count": len(gpus),
        "gpus": gpus,
        "monitors": monitors,
    }
