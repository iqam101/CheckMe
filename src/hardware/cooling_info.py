from typing import Any, Dict, List, Optional

from .wmi_snapshot import fragment

# ACPI thermal zones frequently expose a chassis/ambient sensor rather than the CPU
# die. Anything reported below this threshold is treated as an ambient/board reading
# and is never presented to the user as a processor core temperature.
CPU_PLAUSIBLE_MIN_C = 30.0


def _kelvin_tenths_to_c(raw: Any) -> Optional[float]:
    """Convert an ACPI temperature (tenths of a Kelvin) to Celsius, or None if implausible."""
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    # Valid ACPI readings sit roughly between 0 C (2731) and 150 C (4231).
    if 2200 <= val <= 4500:
        return round((val / 10.0) - 273.15, 1)
    return None


def _kelvin_to_c(raw: Any) -> Optional[float]:
    """Convert an ACPI temperature expressed in whole Kelvin to Celsius."""
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    if 220 <= val <= 450:
        return round(float(val) - 273.15, 1)
    return None


def _read_thermal_zones(snapshot) -> List[Dict[str, Any]]:
    """Read every ACPI thermal zone the firmware exposes to Windows."""
    zones: List[Dict[str, Any]] = []

    ms_tz = fragment(snapshot, "acpi_zones")
    if ms_tz:
        items = [ms_tz] if isinstance(ms_tz, dict) else ms_tz
        for z in items:
            if not isinstance(z, dict):
                continue
            temp_c = _kelvin_tenths_to_c(z.get("CurrentTemperature"))
            if temp_c is not None:
                name = str(z.get("InstanceName") or "ACPI Thermal Zone").strip()
                zones.append({"name": name, "temp_c": temp_c})

    if zones:
        return zones

    # Fallback: the performance-counter view of the same ACPI zones.
    perf_tz = fragment(snapshot, "perf_zones")
    if perf_tz:
        items = [perf_tz] if isinstance(perf_tz, dict) else perf_tz
        for z in items:
            if not isinstance(z, dict):
                continue
            temp_c = _kelvin_tenths_to_c(z.get("HighPrecisionTemperature"))
            if temp_c is None:
                temp_c = _kelvin_to_c(z.get("Temperature"))
            if temp_c is not None:
                name = str(z.get("Name") or "ACPI Thermal Zone").strip()
                zones.append({"name": name, "temp_c": temp_c})

    return zones


def get_cooling_info(snapshot=None) -> Dict[str, Any]:
    """Inspect the cooling hardware the firmware actually reports.

    Windows only exposes what the OEM firmware chooses to publish through ACPI. Most
    consumer laptops publish neither fan RPM nor a CPU die temperature, so those values
    are reported as unavailable rather than estimated - an estimated temperature would
    be indistinguishable from a real fault reading.
    """
    info: Dict[str, Any] = {
        "has_fan": False,
        "fan_detected_by": "",
        "cooling_type": "Not reported by firmware",
        "fan_name": "Not reported by firmware",
        "fan_status": "Not reported by firmware",
        "fan_rpm": None,
        "cpu_temp_c": None,
        "cpu_temp_source": "",
        "ambient_temp_c": None,
        "thermal_zone": "Not reported by firmware",
        "thermal_zones": [],
        "verdict": "",
    }

    # 1. ACPI fan object (Win32_Fan). Present on a minority of machines.
    fan_data = fragment(snapshot, "fan")
    if fan_data:
        item = fan_data[0] if isinstance(fan_data, list) else fan_data
        if isinstance(item, dict):
            info["has_fan"] = True
            info["fan_detected_by"] = "ACPI fan object (Win32_Fan)"
            name = item.get("Name") or item.get("Description")
            info["fan_name"] = str(name).strip() if name else "ACPI Cooling Device"
            status = str(item.get("Status") or "").strip()
            info["fan_status"] = f"Reported healthy ({status})" if status else "Present"
            active = item.get("ActiveCooling")
            if active is True:
                info["cooling_type"] = "Active cooling (fan)"
            elif active is False:
                info["cooling_type"] = "Passive cooling (no active fan)"
            else:
                info["cooling_type"] = "Cooling device present"
            speed = item.get("DesiredSpeed")
            try:
                if speed and int(speed) > 0:
                    info["fan_rpm"] = int(speed)
            except (TypeError, ValueError):
                pass

    # 2. Fall back to the PnP cooling-device class so a fan on a machine whose ACPI
    #    fan object is hidden is still reported honestly.
    if not info["has_fan"]:
        pnp_fan = fragment(snapshot, "pnp_fan")
        if pnp_fan:
            item = pnp_fan[0] if isinstance(pnp_fan, list) else pnp_fan
            if isinstance(item, dict) and item.get("Name"):
                name = str(item["Name"]).strip()
                if "fan" in name.lower():
                    info["has_fan"] = True
                    info["fan_detected_by"] = "Windows device manager (PnP cooling device)"
                    info["fan_name"] = name
                    info["cooling_type"] = "Active cooling (fan)"
                    info["fan_status"] = str(item.get("Status") or "Present").strip()

    # 3. Thermal zones.
    zones = _read_thermal_zones(snapshot)
    info["thermal_zones"] = zones

    if zones:
        hottest = max(zones, key=lambda z: z["temp_c"])
        info["thermal_zone"] = hottest["name"]
        if hottest["temp_c"] >= CPU_PLAUSIBLE_MIN_C:
            info["cpu_temp_c"] = hottest["temp_c"]
            info["cpu_temp_source"] = f"ACPI thermal zone {hottest['name']}"
        else:
            # Ambient / chassis sensor - report it as exactly that.
            info["ambient_temp_c"] = hottest["temp_c"]
            info["cpu_temp_source"] = ""

    # 4. Plain-language verdict describing only what was measured.
    parts: List[str] = []
    if info["has_fan"]:
        parts.append(f"Cooling fan detected via {info['fan_detected_by']}.")
    else:
        parts.append(
            "No fan is exposed through ACPI on this machine. That is normal for many laptops "
            "and fanless designs - it does not mean a fan is missing."
        )

    if info["cpu_temp_c"] is not None:
        parts.append(f"Hottest reported thermal zone: {info['cpu_temp_c']} °C ({info['thermal_zone']}).")
    elif info["ambient_temp_c"] is not None:
        parts.append(
            f"The only sensor exposed reads {info['ambient_temp_c']} °C ({info['thermal_zone']}), which is a "
            "chassis/ambient zone rather than the processor die. CPU core temperature is not published by this firmware."
        )
    else:
        parts.append("This firmware does not publish any thermal sensor to Windows.")

    info["verdict"] = " ".join(parts)
    return info
