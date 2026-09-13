import re
import winreg
from typing import Any, Dict, List
from .utils import get_registry_value
from .wmi_snapshot import fragment


def get_board_and_slots_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve Motherboard, Chipset, Southbridge, Bus specs, and Expansion slots dynamically.
    No hardcoded defaults or guesswork.
    """
    info: Dict[str, Any] = {
        "board_manufacturer": "Not reported",
        "board_product": "Not reported",
        "board_serial": "Not reported",
        "board_version": "Not reported",
        "chipset": "Not reported",
        "southbridge": "Not reported",
        "cpu_microcode": "Not reported",
        "external_ports": [],
        "expansion_slots": [],
        "total_ports": 0,
        "total_slots": 0,
        "available_slots": 0,
    }

    # 1. Dual-source Motherboard from Registry HKLM\HARDWARE\DESCRIPTION\System\BIOS
    reg_mfg = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BaseBoardManufacturer")
    reg_prod = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BaseBoardProduct")
    reg_ver = get_registry_value(r"HARDWARE\DESCRIPTION\System\BIOS", "BaseBoardVersion")

    if reg_mfg and reg_mfg.strip():
        info["board_manufacturer"] = reg_mfg.strip()
    if reg_prod and reg_prod.strip():
        info["board_product"] = reg_prod.strip()
    if reg_ver and reg_ver.strip():
        info["board_version"] = reg_ver.strip()

    # 2. Mainboard identity from the shared firmware snapshot.
    bb_data = fragment(snapshot, "baseboard")
    if bb_data:
        if isinstance(bb_data, list):
            bb_data = bb_data[0] if bb_data else {}
    if isinstance(bb_data, dict) and bb_data:
        mfg = bb_data.get("Manufacturer")
        if mfg and str(mfg).strip() and info["board_manufacturer"] == "Not reported":
            info["board_manufacturer"] = str(mfg).strip()
        prod = bb_data.get("Product")
        if prod and str(prod).strip() and info["board_product"] == "Not reported":
            info["board_product"] = str(prod).strip()
        ser = bb_data.get("SerialNumber")
        if ser and str(ser).strip() and str(ser).strip().lower() != "none":
            info["board_serial"] = str(ser).strip()
        ver = bb_data.get("Version")
        if ver and str(ver).strip() and info["board_version"] == "Not reported":
            info["board_version"] = str(ver).strip()

    # 3. Dynamic Chipset & Southbridge PnP Detection
    pnp_bridges = fragment(snapshot, "bridges")
    if pnp_bridges:
        if isinstance(pnp_bridges, dict):
            pnp_bridges = [pnp_bridges]
        for b in pnp_bridges:
            b_name = (b.get("Name") or "").strip()
            if "Host Bridge" in b_name or "DRAM Registers" in b_name:
                info["chipset"] = b_name
            elif "LPC Controller" in b_name or "PCH" in b_name:
                info["southbridge"] = b_name

    # 4. CPU microcode patch revision.
    #    "Update Revision" is an 8-byte REG_BINARY whose revision lives in the high
    #    32 bits, little-endian. Scanning for "the last non-zero byte" (the previous
    #    approach) silently truncates any revision wider than one byte.
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            val, _ = winreg.QueryValueEx(k, "Update Revision")
            if isinstance(val, (bytes, bytearray)) and len(val) >= 8:
                revision = int.from_bytes(val[4:8], "little")
                if revision == 0:
                    revision = int.from_bytes(val[0:4], "little")
                if revision:
                    info["cpu_microcode"] = f"0x{revision:X}"
            elif isinstance(val, int) and val:
                info["cpu_microcode"] = f"0x{val:X}"
    except Exception:
        pass

    # 5. Physical connectors (SMBIOS type 8) and expansion slots (SMBIOS type 9).
    #    These are two different things and are reported separately: an HDMI socket is
    #    an external port, not a free slot you can install a card into.
    external_ports: List[Dict[str, Any]] = []
    expansion_slots: List[Dict[str, Any]] = []

    ports_data = fragment(snapshot, "port_connectors")
    if ports_data:
        if isinstance(ports_data, dict):
            ports_data = [ports_data]

        internal_descriptions = [
            (("WLAN", "WIGIG"), "M.2 WLAN / Bluetooth slot"),
            (("LTE", "WWAN"), "M.2 WWAN slot"),
            (("SSD", "HDD", "NVME"), "M.2 / storage connector"),
            (("SATA",), "SATA storage port"),
            (("FAN",), "Cooling fan header"),
            (("EDP",), "Embedded DisplayPort (internal panel)"),
        ]

        for port in ports_data:
            if not isinstance(port, dict):
                continue
            internal = (port.get("InternalReferenceDesignator") or "").strip()
            external = (port.get("ExternalReferenceDesignator") or "").strip()

            if external and external.lower() not in ("none", ""):
                external_ports.append({
                    "designation": external,
                    "description": f"External connector ({internal})" if internal else "External connector",
                })
                continue

            upper = internal.upper()
            if not any(k in upper for k in ("NGFF", "M.2", "SATA", "EDP", "FAN", "PCIE")):
                continue

            description = "Internal motherboard header"
            for keywords, label in internal_descriptions:
                if any(k in upper for k in keywords):
                    description = label
                    break

            expansion_slots.append({
                "designation": internal,
                "status": "Connected",
                "description": description,
                "is_available": False,
            })

    # SMBIOS type 9 system slots report their own occupancy state.
    sys_slots = fragment(snapshot, "system_slots")
    if sys_slots:
        if isinstance(sys_slots, dict):
            sys_slots = [sys_slots]

        for slot in sys_slots:
            if not isinstance(slot, dict):
                continue
            name = (slot.get("SlotDesignation") or "Slot").strip()
            try:
                usage = int(slot.get("CurrentUsage") or 0)
            except (TypeError, ValueError):
                usage = 0

            # Firmware commonly publishes a row of anonymous "Slot1..Slot12" entries for
            # internal PCIe root ports. Listing those as free expansion slots tells a
            # buyer a laptop has ten empty card slots, which is false, so anonymous
            # entries are only kept when the firmware says something is plugged in.
            is_anonymous = re.fullmatch(r"(slot|j\d+[a-z]?\d*)\s*\d*", name, flags=re.IGNORECASE) is not None
            if is_anonymous and usage != 4:
                continue

            # Win32_SystemSlot.CurrentUsage: 3 = Available, 4 = In use.
            if usage == 4:
                status, is_available = "In use (occupied)", False
            elif usage == 3:
                status, is_available = "Available (free)", True
            else:
                status, is_available = "State not reported", False

            description = (slot.get("Description") or "System expansion slot").strip()
            expansion_slots.append({
                "designation": name,
                "status": status,
                "description": description,
                "is_available": is_available,
            })

    info["external_ports"] = external_ports
    info["expansion_slots"] = expansion_slots
    info["total_ports"] = len(external_ports)
    info["total_slots"] = len(expansion_slots)
    info["available_slots"] = sum(1 for s in expansion_slots if s["is_available"])

    return info
