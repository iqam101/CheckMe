"""Network adapters, Bluetooth, camera, audio, USB and thermal sensors."""

import socket
from typing import Any, Dict, List, Optional

import psutil

from . import native
from .device_properties import is_device_connected
from .utils import clean, to_int
from .wmi_snapshot import first, fragment

NDIS_WIFI, NDIS_ETHERNET, NDIS_MOBILE = 9, 14, 8


def _addresses(name: str) -> Optional[str]:
    for address in psutil.net_if_addrs().get(name, []):
        if address.family == socket.AF_INET and not address.address.startswith("169.254."):
            return address.address
    return None


def _mac(raw: Any) -> Optional[str]:
    text = "".join(c for c in str(raw or "") if c.isalnum()).upper()
    return ":".join(text[i:i + 2] for i in range(0, 12, 2)) if len(text) == 12 and set(text) != {"0"} else None


def _network(snapshot) -> List[Dict[str, Any]]:
    adapters = []
    stats = psutil.net_if_stats()
    for item in fragment(snapshot, "net_adapters"):
        kind = {NDIS_WIFI: "Wi-Fi", NDIS_ETHERNET: "Ethernet", NDIS_MOBILE: "Mobile broadband",
                0: "Ethernet"}.get(to_int(item.get("NdisPhysicalMedium")))
        name = str(item.get("Name") or "")
        if not kind:
            continue
        connected = to_int(item.get("MediaConnectState")) == 1
        speed = stats[name].speed if connected and name in stats else 0
        adapters.append({
            "kind": kind,
            "name": clean(item.get("InterfaceDescription")) or kind,
            "connected": connected,
            "ip": _addresses(name) if connected else None,
            "mac": _mac(item.get("PermanentAddress")),
            "speed_mbps": speed or None,
            "wifi": native.wifi_connection() if kind == "Wi-Fi" and connected else None,
        })
    adapters.sort(key=lambda a: (not a["connected"], a["kind"]))
    return adapters


def get_devices_info(snapshot=None) -> Dict[str, Any]:
    pnp = fragment(snapshot, "pnp")

    def of(*classes: str) -> List[Dict[str, Any]]:
        return [d for d in pnp if d.get("PNPClass") in classes and clean(d.get("Name"))]

    # Bluetooth: the radio hangs off a hardware bus; paired devices are BTHENUM\DEV_ (classic)
    # or BTHLE\DEV_ (low energy). Everything else is a protocol node of one of those.
    radio, paired = None, []
    for device in of("Bluetooth"):
        ident = str(device.get("PNPDeviceID") or "").upper()
        if ident.startswith(("USB\\", "PCI\\", "ACPI\\", "SDIO\\")):
            radio = radio or {"name": clean(device["Name"]), "working": device.get("Status") == "OK"}
        elif ident.startswith(("BTHENUM\\DEV_", "BTHLE\\DEV_")) and is_device_connected(ident):
            name = clean(device["Name"])
            if name not in paired:
                paired.append(name)

    cameras = []
    for device in of("Camera", "Image"):
        ident = str(device.get("PNPDeviceID") or "").upper()
        if device.get("PNPClass") == "Image" and not ident.startswith("USB\\"):
            continue
        code = to_int(device.get("ConfigManagerErrorCode"))
        cameras.append({
            "name": clean(device["Name"]),
            "virtual": ident.startswith(("ROOT\\", "SWD\\")),
            "state": "Working" if code == 0 else ("Turned off" if code == 22 else f"Problem (code {code})"),
            "working": code == 0,
        })
    cameras.sort(key=lambda c: (c["virtual"], not c["working"]))

    # Endpoint ids state their direction: {0.0.0 is playback, {0.0.1 is capture.
    speakers, microphones = [], []
    for device in of("AudioEndpoint"):
        ident = str(device.get("PNPDeviceID") or "")
        if device.get("Status") == "OK":
            (microphones if "{0.0.1." in ident else speakers).append(clean(device["Name"]))

    controllers = sorted({clean(d["Name"]) for d in of("USB") if "Host Controller" in d["Name"]
                          or "Thunderbolt" in d["Name"] or "USB4" in d["Name"]})

    zones = []
    for zone in fragment(snapshot, "thermal_zones"):
        tenths, whole = to_int(zone.get("HighPrecisionTemperature")), to_int(zone.get("Temperature"))
        kelvin = tenths / 10 if tenths else whole
        if kelvin and 253 < kelvin < 400:
            zones.append({"name": str(zone.get("Name") or "").lstrip("\\"), "celsius": round(kelvin - 273.15)})

    fan = first(snapshot, "fan")
    rpm = to_int(fan.get("DesiredSpeed"))
    return {
        "network": _network(snapshot),
        "bluetooth": {"radio": radio, "connected": paired},
        "cameras": cameras,
        "speakers": speakers,
        "microphones": microphones,
        "usb": controllers,
        "thermal_zones": zones,
        "fan_reported": bool(fan),
        "fan_rpm": rpm or None,
    }
