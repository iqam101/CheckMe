"""Machine identity, Windows, firmware and mainboard."""

import re
import urllib.parse
import winreg
from typing import Any, Dict, List, Optional

from . import native
from .utils import cim_date, clean, registry, to_int
from .wmi_snapshot import first, fragment

_BIOS_KEY = r"HARDWARE\DESCRIPTION\System\BIOS"
_NT_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"

LICENSE_STATUS = {0: "Not activated", 1: "Activated", 2: "Grace period", 3: "Grace period",
                  4: "Non-genuine grace period", 5: "Not activated (notification mode)", 6: "Extended grace period"}

_SUFFIX = re.compile(r",?\s+(Inc|Corporation|Corp|Co|Ltd|LLC)\.?(,?\s*Ltd\.?)?$", re.I)


def _activation(snapshot) -> Dict[str, Any]:
    records = fragment(snapshot, "licensing")
    if not records:
        return {"activation": None, "is_activated": None}
    # Several keys can be installed; Windows is activated if any one of them is licensed.
    best = next((r for r in records if to_int(r.get("LicenseStatus")) == 1), records[0])
    status = to_int(best.get("LicenseStatus"))
    channel = re.search(r"(OEM|RETAIL|VOLUME)", str(best.get("Description") or "").upper())
    label = LICENSE_STATUS.get(status)
    if status == 1 and channel:
        label += f" ({channel.group(1).title() if channel.group(1) != 'OEM' else 'OEM'} licence)"
    return {"activation": label, "is_activated": status == 1}


def _secure_boot() -> Optional[str]:
    state = registry(r"SYSTEM\CurrentControlSet\Control\SecureBoot\State", "UEFISecureBootEnabled")
    if state is not None:
        return "On" if to_int(state) == 1 else "Off"
    return "Not available (legacy BIOS boot)" if native.firmware_type() == "Legacy BIOS" else None


def _support_url(brand: Optional[str], model: Optional[str], serial: Optional[str]) -> Optional[str]:
    """The manufacturer's own support page for this machine."""
    name, query = (brand or "").lower(), urllib.parse.quote_plus(model or "")
    if "dell" in name:
        tag = re.sub(r"[^A-Za-z0-9]", "", serial or "")
        return f"https://www.dell.com/support/home/en-us/product-support/servicetag/{tag}/overview" if tag \
            else "https://www.dell.com/support/home/"
    if "lenovo" in name:
        return f"https://pcsupport.lenovo.com/search?query={query}"
    if name.startswith("hp") or "hewlett" in name:
        return "https://support.hp.com/us-en/drivers"
    for key, url in (("asus", "https://www.asus.com/support/"), ("acer", "https://www.acer.com/support"),
                     ("micro-star", "https://www.msi.com/support"), ("msi", "https://www.msi.com/support"),
                     ("microsoft", "https://support.microsoft.com/surface"),
                     ("samsung", "https://www.samsung.com/support/"),
                     ("gigabyte", "https://www.gigabyte.com/Support"),
                     ("toshiba", "https://support.dynabook.com/"), ("dynabook", "https://support.dynabook.com/")):
        if key in name:
            return url
    return None


def get_system_info(snapshot=None) -> Dict[str, Any]:
    machine, os_, bios = (first(snapshot, k) for k in ("computer_system", "operating_system", "bios"))
    brand = clean(registry(_BIOS_KEY, "SystemManufacturer")) or clean(machine.get("Manufacturer"))
    model = clean(registry(_BIOS_KEY, "SystemProductName")) or clean(machine.get("Model"))
    # Lenovo puts a machine-type code in ProductName and the retail name in SystemFamily.
    family = clean(registry(_BIOS_KEY, "SystemFamily"))
    if brand and "lenovo" in brand.lower() and family and model and family != model:
        model = f"{family} ({model})"
    serial = clean(bios.get("SerialNumber"))
    # PCSystemType: 1 desktop, 2 mobile, 3 workstation, 4+ servers and appliances.
    kind = to_int(machine.get("PCSystemType"))
    dpi = to_int(registry(r"Control Panel\Desktop\WindowMetrics", "AppliedDPI", winreg.HKEY_CURRENT_USER))
    post_ms = to_int(registry(r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "FwPOSTTime"))
    build = clean(os_.get("BuildNumber"))
    revision = registry(_NT_KEY, "UBR")
    major, minor = bios.get("SMBIOSMajorVersion"), bios.get("SMBIOSMinorVersion")

    return {
        "brand": brand,
        "model": model,
        "name": " ".join(p for p in (_SUFFIX.sub("", brand or ""), model) if p) or None,
        "serial": serial,
        "sku": clean(registry(_BIOS_KEY, "SystemSKU")) or clean(machine.get("SystemSKUNumber")),
        "is_laptop": None if kind is None else kind == 2,
        "os_name": clean(str(os_.get("Caption") or "").replace("Microsoft ", "")),
        "os_release": clean(registry(_NT_KEY, "DisplayVersion")),
        "os_build": f"{build}.{revision}" if build and revision is not None else build,
        "os_arch": clean(os_.get("OSArchitecture")),
        "os_installed": cim_date(os_.get("InstallDate"), local=True),
        "product_id": clean(registry(_NT_KEY, "ProductId")),
        **_activation(snapshot),
        "scaling": f"{round(dpi / 96 * 100)}%" if dpi else None,
        "firmware_mode": native.firmware_type(),
        "secure_boot": _secure_boot(),
        "tpm": native.tpm_state(),
        "bios_vendor": clean(registry(_BIOS_KEY, "BIOSVendor")) or clean(bios.get("Manufacturer")),
        "bios_version": clean(registry(_BIOS_KEY, "BIOSVersion")) or clean(bios.get("SMBIOSBIOSVersion")),
        "bios_date": cim_date(bios.get("ReleaseDate")),
        "smbios": f"{major}.{minor}" if major is not None and minor is not None else None,
        "post_time": f"{post_ms / 1000:.1f} seconds" if post_ms else None,
        "support_url": _support_url(brand, model, serial),
    }


def get_board_info(snapshot=None) -> Dict[str, Any]:
    board = first(snapshot, "baseboard")
    system_devices = [str(d.get("Name") or "") for d in fragment(snapshot, "pnp") if d.get("PNPClass") == "System"]

    def device(*needles: str) -> Optional[str]:
        return next((n for n in system_devices if any(x in n for x in needles)), None)

    microcode = None
    raw = registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "Update Revision")
    if isinstance(raw, bytes) and len(raw) >= 8:
        # The revision sits in the high 32 bits of this 8-byte value.
        value = int.from_bytes(raw[4:8], "little") or int.from_bytes(raw[:4], "little")
        microcode = f"0x{value:X}" if value else None

    ports: List[str] = []
    for port in fragment(snapshot, "port_connectors"):
        external = clean(port.get("ExternalReferenceDesignator"))
        if external and external not in ports:
            ports.append(external)

    slots = []
    for slot in fragment(snapshot, "system_slots"):
        name = clean(slot.get("SlotDesignation"))
        # Laptops publish rows of anonymous "Slot1..Slot12" for internal PCIe lanes. They are
        # not sockets anyone can use, so only slots the firmware actually names are listed.
        if not name or re.fullmatch(r"slot\s*\d*", name, re.I):
            continue
        slots.append({"name": name, "state": {3: "Free", 4: "In use"}.get(to_int(slot.get("CurrentUsage")))})

    return {
        "manufacturer": clean(registry(_BIOS_KEY, "BaseBoardManufacturer")) or clean(board.get("Manufacturer")),
        "model": clean(registry(_BIOS_KEY, "BaseBoardProduct")) or clean(board.get("Product")),
        "revision": clean(registry(_BIOS_KEY, "BaseBoardVersion")) or clean(board.get("Version")),
        "serial": clean(board.get("SerialNumber")),
        "host_bridge": device("Host Bridge", "DRAM Registers") or device("Root Complex"),
        "io_controller": device("LPC Controller", "LPC/eSPI", "eSPI Controller"),
        "microcode": microcode,
        "ports": ports,
        "slots": slots,
    }
