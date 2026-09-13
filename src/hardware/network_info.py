from typing import Any, Dict, List

import psutil

from .device_properties import is_device_connected
from .utils import run_powershell_text
from .wmi_snapshot import fragment

AF_INET = 2


def _as_list(data: Any) -> List[Dict[str, Any]]:
    if not data:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return []


def _parse_netsh_interfaces(output: str) -> Dict[str, str]:
    """Parse `netsh wlan show interfaces` into a key/value map."""
    parsed: Dict[str, str] = {}
    for line in output.splitlines():
        line = line.strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        parsed[key.strip().lower()] = value.strip()
    return parsed


def get_wifi_info(snapshot=None, netsh_output: str = None) -> Dict[str, Any]:
    """Retrieve the Wi-Fi adapter, its connection state and the active link details."""
    info: Dict[str, Any] = {
        "has_wifi": False,
        "adapter_name": "No Wi-Fi adapter detected",
        "interface_name": "Not reported",
        "mac_address": "Not reported",
        "state": "Not reported",
        "is_connected": False,
        "connected_ssid": "Not connected",
        "ip_address": "Not connected",
        "radio_type": "Not reported",
        "signal_percent": "Not reported",
        "channel": "Not reported",
        "receive_rate_mbps": "Not reported",
        "transmit_rate_mbps": "Not reported",
        "driver_status": "Not reported",
    }

    # 1. Adapter presence via the device layer. This works regardless of the Windows
    #    display language, unlike parsing localised netsh output.
    adapters = _as_list(fragment(snapshot, "net_adapters"))
    if adapters:
        adapter = adapters[0]
        info["has_wifi"] = True
        info["adapter_name"] = str(adapter.get("InterfaceDescription") or "Wi-Fi adapter").strip()
        info["interface_name"] = str(adapter.get("Name") or "Wi-Fi").strip()
        mac = str(adapter.get("MacAddress") or "").strip()
        if mac:
            info["mac_address"] = mac
        status = str(adapter.get("Status") or "").strip()
        if status:
            info["driver_status"] = status
            info["state"] = status

    # 2. Live connection details for the active link.
    output = netsh_output if netsh_output is not None else run_powershell_text("netsh wlan show interfaces")
    if output and "Description" in output:
        parsed = _parse_netsh_interfaces(output)
        info["has_wifi"] = True

        if parsed.get("description"):
            info["adapter_name"] = parsed["description"]
        if parsed.get("name"):
            info["interface_name"] = parsed["name"]
        if parsed.get("physical address"):
            info["mac_address"] = parsed["physical address"]

        state = parsed.get("state", "")
        if state:
            info["state"] = state.capitalize()
            info["is_connected"] = "connect" in state.lower() and "disconnect" not in state.lower()

        for source_key, target_key in (
            ("ssid", "connected_ssid"),
            ("radio type", "radio_type"),
            ("signal", "signal_percent"),
            ("channel", "channel"),
            ("receive rate (mbps)", "receive_rate_mbps"),
            ("transmit rate (mbps)", "transmit_rate_mbps"),
        ):
            value = parsed.get(source_key)
            if value:
                info[target_key] = value

    # 3. IPv4 address of the wireless interface.
    if info["is_connected"]:
        try:
            if_addrs = psutil.net_if_addrs()
            for name in (info["interface_name"], "Wi-Fi", "Wireless Network Connection"):
                for addr in if_addrs.get(name, []):
                    if addr.family == AF_INET and addr.address:
                        info["ip_address"] = addr.address
                        break
                if info["ip_address"] != "Not connected":
                    break
        except Exception:
            pass

    return info


def get_bluetooth_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve the Bluetooth radio and the peripherals currently connected to it."""
    info: Dict[str, Any] = {
        "has_bluetooth": False,
        "adapter_name": "No Bluetooth adapter detected",
        "status": "Not present",
        "connected_devices": [],
        "has_connected_devices": False,
    }

    devices = _as_list(fragment(snapshot, "pnp_bluetooth"))

    # The host radio sits on the USB or PCI bus; everything enumerated through BTHENUM
    # is a paired peripheral rather than the adapter itself.
    radio_keywords = ("intel", "qualcomm", "realtek", "broadcom", "mediatek",
                      "wireless bluetooth", "adapter")
    # Sub-function nodes of one peripheral (A2DP, AVRCP, hands-free) would otherwise be
    # listed as separate devices.
    service_words = ("enumerator", "virtual", "generic attribute", "service", "transport",
                     "rfcomm", "access profile", "information service", "avrcp", "a2dp",
                     "hands-free", "headset", "audio sink")

    connected: List[Dict[str, str]] = []
    seen = set()

    for device in devices:
        name = str(device.get("FriendlyName") or "").strip()
        if not name:
            continue
        instance_id = str(device.get("InstanceId") or "")
        status = str(device.get("Status") or "").strip()
        upper_id = instance_id.upper()

        is_radio = upper_id.startswith(("USB", "PCI")) or (
            any(word in name.lower() for word in radio_keywords) and not upper_id.startswith("BTHENUM")
        )
        if is_radio:
            if not info["has_bluetooth"]:
                info["has_bluetooth"] = True
                info["adapter_name"] = name
                info["status"] = "Active and ready" if status.upper() == "OK" else (status or "Present")
            continue

        if any(word in name.lower() for word in service_words):
            continue

        # Resolved through cfgmgr32 rather than Get-PnpDeviceProperty, which costs
        # roughly three seconds per device.
        if is_device_connected(instance_id) and name not in seen:
            seen.add(name)
            connected.append({"name": name, "status": "Connected"})

    info["connected_devices"] = connected
    info["has_connected_devices"] = bool(connected)
    return info
