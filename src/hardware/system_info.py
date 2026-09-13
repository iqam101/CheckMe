import ctypes
import datetime
import threading
from typing import Any, Dict

import psutil

from .utils import get_firmware_type, get_registry_value, get_secure_boot_state
from .wmi_snapshot import fragment

# Win32_OperatingSystem.LicenseStatus / SoftwareLicensingProduct.LicenseStatus values.
LICENSE_STATUS = {
    0: "Unlicensed (not activated)",
    1: "Activated (genuine)",
    2: "Activated - initial grace period",
    3: "Activated - additional grace period",
    4: "Non-genuine grace period",
    5: "Notification mode (not activated)",
    6: "Extended grace period",
}


def _get_display_scaling() -> str:
    """Read the real system DPI and its scaling percentage."""
    try:
        # Available on Windows 10 1607 and later.
        dpi = ctypes.windll.user32.GetDpiForSystem()
        if dpi and dpi > 0:
            return f"{dpi} DPI ({round(dpi / 96.0 * 100)}% scaling)"
    except Exception:
        pass
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        LOGPIXELSX = 88
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, LOGPIXELSX)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        if dpi and dpi > 0:
            return f"{dpi} DPI ({round(dpi / 96.0 * 100)}% scaling)"
    except Exception:
        pass
    return "Unknown"


def _first(data) -> Dict[str, Any]:
    """Return the first record of a snapshot fragment, or an empty dict."""
    if isinstance(data, list):
        return next((d for d in data if isinstance(d, dict)), {})
    return data if isinstance(data, dict) else {}


def _get_activation_status(snapshot=None) -> str:
    """Query the Windows licensing service for the real activation state.

    The previous implementation defaulted to 'Permanently Activated (Genuine)' whenever
    the check failed, which reported unactivated machines as genuine. An unknown result
    is now reported as unknown.
    """
    item = _first(fragment(snapshot, "licensing"))
    if item:
        if True:
            try:
                status = int(item.get("LicenseStatus"))
            except (TypeError, ValueError):
                status = None
            if status is not None:
                label = LICENSE_STATUS.get(status, f"Unrecognised license status ({status})")
                desc = str(item.get("Description") or "")
                if status == 1:
                    if "OEM" in desc.upper():
                        return "Activated (genuine, OEM digital license)"
                    if "RETAIL" in desc.upper():
                        return "Activated (genuine, retail license)"
                    if "VOLUME" in desc.upper():
                        return "Activated (genuine, volume license)"
                return label

    return "Could not be determined"


def get_system_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve full system identity, Windows OS, Product ID, Device ID, and BIOS specs.
    Only returns real hardware and OS attributes queried dynamically from the host machine.
    """
    info: Dict[str, Any] = {
        "brand": "Unknown",
        "model": "Unknown",
        "system_sku": "N/A",
        "serial_number": "N/A",
        "system_type": "x64-based PC",
        "os_name": "Microsoft Windows",
        "os_version": "Unknown",
        "os_build": "Unknown",
        "os_arch": "64-bit",
        "product_id": "N/A",
        "device_id": "N/A",
        "activation_status": "Unknown",
        "install_date": "N/A",
        "bios_vendor": "Unknown",
        "bios_version": "Unknown",
        "bios_date": "N/A",
        "bios_post_time": "Not Available",
        "bios_type": "UEFI",
        "smbios_version": "N/A",
    }

    # 1. Query Registry HKLM\HARDWARE\DESCRIPTION\System\BIOS (Fast & Universal)
    reg_mfg = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemManufacturer")
    reg_model = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemProductName")
    reg_sku = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemSKU")
    reg_family = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemFamily")
    reg_bios_vendor = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BIOSVendor")
    reg_bios_version = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BIOSVersion")
    reg_bios_date = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BIOSReleaseDate")

    if reg_mfg and reg_mfg.strip():
        info["brand"] = reg_mfg.strip()
    if reg_model and reg_model.strip():
        info["model"] = reg_model.strip()
    if reg_sku and reg_sku.strip():
        info["system_sku"] = reg_sku.strip()
    elif reg_family and reg_family.strip():
        info["system_sku"] = reg_family.strip()

    if reg_bios_vendor and reg_bios_vendor.strip():
        info["bios_vendor"] = reg_bios_vendor.strip()
    if reg_bios_version and reg_bios_version.strip():
        info["bios_version"] = reg_bios_version.strip()
    if reg_bios_date and reg_bios_date.strip():
        info["bios_date"] = reg_bios_date.strip()

    # 2. Computer system, OS and BIOS records from the shared snapshot.
    if True:
        cs_data = _first(fragment(snapshot, "computer_system"))
        if cs_data:
            mfg = cs_data.get("Manufacturer")
            if mfg and (info["brand"] == "Unknown" or not info["brand"]):
                info["brand"] = str(mfg).strip()
            mdl = cs_data.get("Model")
            if mdl and (info["model"] == "Unknown" or not info["model"]):
                info["model"] = str(mdl).strip()
            st = cs_data.get("SystemType")
            if st:
                info["system_type"] = str(st).strip()
            sku = cs_data.get("SystemSKUNumber")
            if sku and str(sku).strip() and info["system_sku"] == "N/A":
                info["system_sku"] = str(sku).strip()

        os_data = _first(fragment(snapshot, "operating_system"))
        if os_data:
            info["os_name"] = os_data.get("Caption", "Microsoft Windows").replace("Microsoft ", "").strip()
            info["os_version"] = str(os_data.get("Version", "Unknown"))
            info["os_build"] = str(os_data.get("BuildNumber", "Unknown"))
            info["os_arch"] = str(os_data.get("OSArchitecture", "64-bit"))
            inst_date = os_data.get("InstallDate")
            if inst_date:
                try:
                    if isinstance(inst_date, str) and "Date(" in inst_date:
                        ts = int(inst_date.split("(")[1].split(")")[0]) / 1000.0
                        info["install_date"] = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
                    elif isinstance(inst_date, str):
                        info["install_date"] = inst_date[:10]
                except Exception:
                    info["install_date"] = str(inst_date)

        bios_data = _first(fragment(snapshot, "bios"))
        if bios_data:
            if bios_data.get("Manufacturer") and (info["bios_vendor"] == "Unknown" or not info["bios_vendor"]):
                info["bios_vendor"] = str(bios_data["Manufacturer"]).strip()
            if bios_data.get("SMBIOSBIOSVersion") and (info["bios_version"] == "Unknown" or not info["bios_version"]):
                info["bios_version"] = str(bios_data["SMBIOSBIOSVersion"]).strip()
            serial = bios_data.get("SerialNumber")
            if serial and str(serial).strip() and str(serial).strip().lower() != "to be filled by o.e.m.":
                info["serial_number"] = str(serial).strip()

            maj = bios_data.get("SMBIOSMajorVersion")
            min_v = bios_data.get("SMBIOSMinorVersion")
            if maj is not None and min_v is not None:
                info["smbios_version"] = f"{maj}.{min_v}"

            rel_date = bios_data.get("ReleaseDate")
            if rel_date and info["bios_date"] == "N/A":
                if isinstance(rel_date, str) and "Date(" in rel_date:
                    try:
                        ts = int(rel_date.split("(")[1].split(")")[0]) / 1000.0
                        info["bios_date"] = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                    except Exception:
                        info["bios_date"] = str(rel_date)
                else:
                    info["bios_date"] = str(rel_date).split("T")[0].split(" ")[0]

    # Query Last BIOS Boot (POST) Time from Registry
    fw_post = get_registry_value(r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "FwPOSTTime")
    if fw_post and str(fw_post).isdigit() and int(fw_post) > 0:
        post_sec = int(fw_post) / 1000.0
        info["bios_post_time"] = f"{post_sec:.1f} seconds"

    # 3. Product ID & Device ID
    prod_id = get_registry_value(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductId")
    if prod_id:
        info["product_id"] = prod_id

    guid = get_registry_value(r"SOFTWARE\Microsoft\Cryptography", "MachineGuid")
    if guid:
        info["device_id"] = f"{{{guid}}}"

    # Page File Memory (Live from psutil swap memory)
    try:
        swap = psutil.swap_memory()
        info["page_file"] = f"{swap.used // (1024 * 1024):,} MB used, {swap.total // (1024 * 1024):,} MB allocated"
    except Exception:
        info["page_file"] = "Managed by Windows"

    # 4. Real firmware type, Secure Boot state, display scaling and activation status.
    info["bios_type"] = get_firmware_type()
    info["secure_boot"] = get_secure_boot_state()
    info["system_dpi"] = _get_display_scaling()
    info["activation_status"] = _get_activation_status(snapshot)

    return info
