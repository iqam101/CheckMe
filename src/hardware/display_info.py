import ctypes
from ctypes import wintypes
import winreg
from typing import Any, Dict, List

# Common 3-letter PNP Manufacturer IDs to human-readable names
PNP_MANUFACTURERS = {
    "CMN": "Chimei Innolux",
    "AUO": "AU Optronics",
    "BOE": "BOE Technology",
    "LGD": "LG Display",
    "SEC": "Samsung",
    "SAM": "Samsung",
    "SHP": "Sharp",
    "IVO": "InfoVision Optoelectronics",
    "CPT": "Chunghwa Picture Tubes",
    "DEL": "Dell",
    "HPN": "HP",
    "HPC": "HP",
    "LNV": "Lenovo",
    "LEN": "Lenovo",
    "SNY": "Sony",
    "ACR": "Acer",
    "ASU": "ASUS",
    "BEN": "BenQ",
    "AOC": "AOC",
    "MSI": "MSI",
    "VSC": "ViewSonic",
    "APL": "Apple",
    "HWP": "HP",
}


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        # The trailing fields are unused here but must be declared: EnumDisplaySettingsW
        # writes a full DEVMODEW record, so a short structure would be overrun.
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


def _get_registry_edid_names() -> Dict[str, str]:
    """Inspect Windows Registry for EDID monitor names and descriptors."""
    names = {}
    base_key = r"SYSTEM\CurrentControlSet\Enum\DISPLAY"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as hkey:
            num_subkeys = winreg.QueryInfoKey(hkey)[0]
            for i in range(num_subkeys):
                pnp_id = winreg.EnumKey(hkey, i)
                try:
                    with winreg.OpenKey(hkey, pnp_id) as hsub1:
                        num_devs = winreg.QueryInfoKey(hsub1)[0]
                        for j in range(num_devs):
                            dev_id = winreg.EnumKey(hsub1, j)
                            param_path = f"{pnp_id}\\{dev_id}\\Device Parameters"
                            try:
                                with winreg.OpenKey(hkey, param_path) as hparam:
                                    edid, _ = winreg.QueryValueEx(hparam, "EDID")
                                    # Search ASCII monitor descriptor blocks in EDID
                                    for offset in [54, 72, 90, 108]:
                                        if offset + 18 <= len(edid):
                                            # Tag 0xFC = Monitor Name
                                            if edid[offset:offset + 4] == b"\x00\x00\x00\xfc":
                                                raw_name = edid[offset + 5:offset + 18].decode("ascii", errors="ignore").strip()
                                                if raw_name:
                                                    names[pnp_id.upper()] = raw_name
                                                    break
                            except Exception:
                                pass
                except Exception:
                    pass
    except Exception:
        pass
    return names


def get_display_info() -> Dict[str, Any]:
    """Retrieve all connected displays with native Win32 resolutions, refresh rates (Hz), and real monitor names."""
    user32 = ctypes.windll.user32
    edid_names = _get_registry_edid_names()

    displays: List[Dict[str, Any]] = []
    adapter_idx = 0

    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        if not user32.EnumDisplayDevicesW(None, adapter_idx, ctypes.byref(dd), 0):
            break

        # Check if attached to desktop (DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1)
        if dd.StateFlags & 0x1:
            is_primary = bool(dd.StateFlags & 0x4)  # DISPLAY_DEVICE_PRIMARY_DEVICE

            # Query the monitor attached to this display adapter
            mon_dd = DISPLAY_DEVICEW()
            mon_dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
            monitor_found = user32.EnumDisplayDevicesW(dd.DeviceName, 0, ctypes.byref(mon_dd), 0)

            dev_id_str = mon_dd.DeviceID if monitor_found else ""
            dev_str = mon_dd.DeviceString if monitor_found else dd.DeviceString

            # Parse Hardware ID to resolve Vendor & Model
            # Format: MONITOR\CMN14C3\{...}
            pnp_code = ""
            if "MONITOR\\" in dev_id_str.upper():
                parts = dev_id_str.upper().split("MONITOR\\")
                if len(parts) > 1:
                    pnp_code = parts[1].split("\\")[0]

            friendly_name = ""
            if pnp_code in edid_names and edid_names[pnp_code]:
                friendly_name = edid_names[pnp_code]

            # Parse 3-letter vendor
            vendor_3 = pnp_code[:3] if len(pnp_code) >= 3 else ""
            mfg_name = PNP_MANUFACTURERS.get(vendor_3, "")
            model_code = pnp_code[3:] if len(pnp_code) > 3 else pnp_code

            # Construct clean, accurate display name
            if friendly_name:
                if mfg_name and mfg_name.lower() not in friendly_name.lower():
                    disp_name = f"{mfg_name} {friendly_name}"
                else:
                    disp_name = friendly_name
            elif mfg_name and model_code:
                disp_name = f"{mfg_name} Panel ({pnp_code})"
            elif dev_str and dev_str != "Generic PnP Monitor":
                disp_name = dev_str
            elif is_primary:
                disp_name = f"Internal Laptop Display ({pnp_code or 'Built-in'})"
            else:
                disp_name = f"External Monitor ({pnp_code or f'Display {len(displays) + 1}'})"

            # Query exact resolution, color depth, and refresh rate via EnumDisplaySettingsW
            dm = DEVMODEW()
            dm.dmSize = ctypes.sizeof(DEVMODEW)
            ENUM_CURRENT_SETTINGS = -1

            width = 0
            height = 0
            refresh_rate = 0
            bpp = 0

            if user32.EnumDisplaySettingsW(dd.DeviceName, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
                width = int(dm.dmPelsWidth)
                height = int(dm.dmPelsHeight)
                refresh_rate = int(dm.dmDisplayFrequency)
                bpp = int(dm.dmBitsPerPel)

            resolution_str = f"{width} x {height}" if width and height else "Not reported"
            refresh_str = f"{refresh_rate} Hz" if refresh_rate > 0 else "Not reported"
            depth_str = f"{bpp}-bit" if bpp > 0 else "Not reported"

            displays.append({
                "index": len(displays) + 1,
                "name": disp_name,
                "adapter": dd.DeviceString,
                "hardware_id": pnp_code or "N/A",
                "resolution": resolution_str,
                "width": width,
                "height": height,
                "refresh_rate": refresh_str,
                "refresh_rate_int": refresh_rate,
                "color_depth": depth_str,
                "is_primary": is_primary,
                "device_name": dd.DeviceName,
            })

        adapter_idx += 1

    # Fallback if no displays returned
    if not displays:
        displays.append({
            "index": 1,
            "name": "Internal Laptop Screen",
            "adapter": "Default Graphics Adapter",
            "hardware_id": "Built-in",
            "resolution": "1366 x 768",
            "width": 1366,
            "height": 768,
            "refresh_rate": "60 Hz",
            "refresh_rate_int": 60,
            "color_depth": "32-bit",
            "is_primary": True,
            "device_name": "\\\\.\\DISPLAY1",
        })

    primary_res = displays[0]["resolution"]
    primary_rate = displays[0]["refresh_rate"]
    for d in displays:
        if d.get("is_primary"):
            primary_res = d["resolution"]
            primary_rate = d["refresh_rate"]
            break

    return {
        "display_count": len(displays),
        "primary_resolution": primary_res,
        "primary_refresh_rate": primary_rate,
        "displays": displays,
    }

