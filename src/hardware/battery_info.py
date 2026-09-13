import os
import subprocess
import tempfile
import threading
import xml.etree.ElementTree as ET
from typing import Any, Dict

import psutil

from .utils import get_silent_subprocess_flags
from .wmi_snapshot import fragment

# Design capacity, cycle count and chemistry are factory constants. They are read once
# via powercfg (which takes several seconds) and cached for the life of the process so
# the one-minute live refresh does not re-run the battery report.
_CACHE_LOCK = threading.Lock()
_CACHED_BATTERY_DESIGN = 0
_CACHED_BATTERY_FULL = 0
_CACHED_BATTERY_META: Dict[str, Any] = {}


def load_battery_report() -> Dict[str, Any]:
    """Read design capacity, cycle count and chemistry from the Windows battery report.

    These are factory constants, so the (multi-second) powercfg call runs once per
    process and the result is cached. The auditor warms this cache in parallel with the
    WMI snapshot so it never sits on the critical path.
    """
    global _CACHED_BATTERY_DESIGN, _CACHED_BATTERY_FULL, _CACHED_BATTERY_META

    with _CACHE_LOCK:
        if _CACHED_BATTERY_DESIGN > 0:
            report = dict(_CACHED_BATTERY_META)
            report["design_capacity_mwh"] = _CACHED_BATTERY_DESIGN
            report["full_charge_capacity_mwh"] = _CACHED_BATTERY_FULL
            return report

    result: Dict[str, Any] = {}
    xml_temp = os.path.join(tempfile.gettempdir(), f"checkme_bat_{os.getpid()}.xml")
    startupinfo, creationflags = get_silent_subprocess_flags()
    try:
        subprocess.run(
            ["powercfg", "/batteryreport", "/output", xml_temp, "/xml"],
            capture_output=True,
            # powercfg routinely needs well over eight seconds on a busy machine.
            # Timing out here left design capacity at zero, which reported a healthy
            # battery's condition as unknown.
            timeout=40,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )
        if not os.path.exists(xml_temp):
            return result

        with open(xml_temp, "r", encoding="utf-8-sig", errors="replace") as f:
            tree = ET.parse(f)

        design = 0
        full_charge = 0
        historical_designs = []

        for elem in tree.getroot().iter():
            tag = elem.tag.split("}")[-1]
            if tag == "Battery":
                for child in elem:
                    child_tag = child.tag.split("}")[-1]
                    value = child.text.strip() if child.text else ""
                    if child_tag == "DesignCapacity" and value.isdigit() and int(value) > 0:
                        design = int(value)
                    elif child_tag == "FullChargeCapacity" and value.isdigit() and int(value) > 0:
                        full_charge = int(value)
                    elif child_tag == "CycleCount" and value.isdigit():
                        result["cycle_count"] = int(value)
                    elif child_tag == "Manufacturer" and value:
                        result["manufacturer"] = value
                    elif child_tag == "Chemistry" and value:
                        result["chemistry"] = value
                    elif child_tag == "Id" and value:
                        result["battery_name"] = value
            elif tag == "HistoryEntry":
                historical = elem.attrib.get("DesignCapacity")
                if historical and historical.isdigit() and int(historical) > 0:
                    historical_designs.append(int(historical))

        # Some firmware reports a reduced design capacity once the battery ages. The
        # highest value ever recorded is the true factory figure, so wear is measured
        # against that rather than against an already-degraded number.
        if historical_designs:
            design = max(design, max(historical_designs))

        result["design_capacity_mwh"] = design
        result["full_charge_capacity_mwh"] = full_charge

        if design > 0:
            with _CACHE_LOCK:
                _CACHED_BATTERY_DESIGN = design
                _CACHED_BATTERY_FULL = full_charge
                _CACHED_BATTERY_META = {
                    "battery_name": result.get("battery_name"),
                    "manufacturer": result.get("manufacturer"),
                    "chemistry": result.get("chemistry"),
                    "cycle_count": result.get("cycle_count", 0),
                }
    except Exception:
        pass
    finally:
        if os.path.exists(xml_temp):
            try:
                os.remove(xml_temp)
            except OSError:
                pass

    return result


def prefetch_battery_report() -> None:
    """Warm the battery-report cache ahead of the main collection pass."""
    load_battery_report()


def get_battery_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve detailed battery statistics, health %, wear level, design vs full charge, voltage, or detect Desktop PC."""
    info: Dict[str, Any] = {
        "is_laptop": False,
        "has_battery": False,
        "status": "No Battery (Desktop PC or AC Power)",
        "percent": 100,
        "power_plugged": True,
        "time_left_sec": None,
        "design_capacity_mwh": 0,
        "full_charge_capacity_mwh": 0,
        "remaining_capacity_mwh": 0,
        "health_percent": None,
        "wear_level_percent": None,
        "cycle_count": 0,
        "voltage_mv": 0,
        "voltage_v": "N/A",
        "battery_name": "N/A",
        "manufacturer": "N/A",
        "chemistry": "N/A",
        "health_grade": "N/A",
        "verdict": "Desktop PC detected (Running on continuous AC wall power).",
    }

    # 1. psutil quick sensor check
    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            info["has_battery"] = True
            info["is_laptop"] = True
            info["percent"] = round(battery.percent)
            info["power_plugged"] = battery.power_plugged
            info["time_left_sec"] = battery.secsleft if battery.secsleft > 0 else None
            if battery.power_plugged:
                info["status"] = "Charging" if battery.percent < 99 else "Fully Charged (Plugged In)"
            else:
                info["status"] = "Discharging (On Battery)"
    except Exception:
        pass

    # 2. Query Win32_Battery
    bat_wmi = fragment(snapshot, "battery")
    if isinstance(bat_wmi, list):
        bat_wmi = bat_wmi[0] if bat_wmi else None
    if bat_wmi:
        info["has_battery"] = True
        info["is_laptop"] = True
        name = bat_wmi.get("Name") or bat_wmi.get("DeviceID")
        if name:
            info["battery_name"] = str(name).strip()
        if bat_wmi.get("EstimatedChargeRemaining"):
            info["percent"] = bat_wmi.get("EstimatedChargeRemaining")
        if bat_wmi.get("DesignVoltage"):
            info["voltage_mv"] = bat_wmi.get("DesignVoltage")

    if not info["has_battery"]:
        return info

    # 3. Query root/wmi:BatteryStatus for real-time Remaining Capacity, Voltage, DischargeRate & ChargeRate
    bs_data = fragment(snapshot, "battery_status")
    discharge_mw = 0
    charge_mw = 0
    if isinstance(bs_data, list):
        bs_data = bs_data[0] if bs_data else None
    if bs_data:
        if bs_data.get("RemainingCapacity"):
            info["remaining_capacity_mwh"] = int(bs_data["RemainingCapacity"])
        if bs_data.get("Voltage"):
            info["voltage_mv"] = int(bs_data["Voltage"])
            info["voltage_v"] = f"{info['voltage_mv'] / 1000.0:.2f} V"
        if bs_data.get("DischargeRate"):
            discharge_mw = int(bs_data["DischargeRate"])
            info["discharge_rate_mw"] = discharge_mw
            info["discharge_rate_w"] = f"{discharge_mw / 1000.0:.1f} W"
        if bs_data.get("ChargeRate"):
            charge_mw = int(bs_data["ChargeRate"])
            info["charge_rate_mw"] = charge_mw
            info["charge_rate_w"] = f"{charge_mw / 1000.0:.1f} W"

        is_power_online = bool(bs_data.get("PowerOnline"))
        info["power_plugged"] = is_power_online
        is_charging = bool(bs_data.get("Charging"))
        is_discharging = bool(bs_data.get("Discharging"))

        if not is_power_online or is_discharging:
            info["status"] = "Discharging (On Battery)"
            info["power_plugged"] = False
            if discharge_mw > 0:
                info["rate_text"] = f"{discharge_mw / 1000.0:.1f} W Discharge"
                # Compute runtime from discharge rate
                if info["remaining_capacity_mwh"] > 0:
                    hours_left = info["remaining_capacity_mwh"] / float(discharge_mw)
                    info["time_left_sec"] = int(hours_left * 3600)
            else:
                info["rate_text"] = "Discharging"
        elif is_charging:
            info["status"] = "Charging"
            info["power_plugged"] = True
            info["rate_text"] = f"{charge_mw / 1000.0:.1f} W Charging" if charge_mw > 0 else "Charging"
        else:
            info["status"] = "Plugged In (AC Power)"
            info["power_plugged"] = True
            info["rate_text"] = "AC Line Powered"

    # 4. Factory design capacity, cycle count and chemistry come from the Windows
    #    battery report. It is read once and cached; see load_battery_report().
    report = load_battery_report()
    if report.get("design_capacity_mwh"):
        info["design_capacity_mwh"] = report["design_capacity_mwh"]
        info["factory_design_capacity_mwh"] = report["design_capacity_mwh"]
        if report.get("full_charge_capacity_mwh") and info["full_charge_capacity_mwh"] == 0:
            info["full_charge_capacity_mwh"] = report["full_charge_capacity_mwh"]
        for key in ("battery_name", "manufacturer", "chemistry", "cycle_count"):
            value = report.get(key)
            if value and (not info.get(key) or info[key] in ("N/A", 0)):
                info[key] = value

    # 5. Fallback for Full Charged Capacity if not extracted
    if info["full_charge_capacity_mwh"] == 0:
        wmi_full = fragment(snapshot, "battery_full_capacity")
        if isinstance(wmi_full, list):
            wmi_full = wmi_full[0] if wmi_full else None
        if wmi_full:
            val = wmi_full.get("FullChargedCapacity")
            if val and int(val) > 0:
                info["full_charge_capacity_mwh"] = int(val)

    # Deliberately NOT defaulting design capacity to the full-charge capacity: doing so
    # makes every battery read as exactly 100% healthy, which hides real wear.
    if "factory_design_capacity_mwh" not in info or info["factory_design_capacity_mwh"] == 0:
        info["factory_design_capacity_mwh"] = info["design_capacity_mwh"]

    # If remaining capacity was found, calculate accurate current charge %
    if info["remaining_capacity_mwh"] > 0 and info["full_charge_capacity_mwh"] > 0:
        calc_pct = round((info["remaining_capacity_mwh"] / info["full_charge_capacity_mwh"]) * 100.0)
        info["percent"] = min(100, max(1, calc_pct))

    # Compute Health % and Wear Level strictly adhering to formula:
    # Battery Health (%) = (Full Charge Capacity / Design Capacity) * 100
    # Wear Level (%) = ((Design Capacity - Full Charge Capacity) / Design Capacity) * 100
    effective_design = max(info["design_capacity_mwh"], info["factory_design_capacity_mwh"])
    if effective_design > 0 and info["full_charge_capacity_mwh"] > 0:
        health = (float(info["full_charge_capacity_mwh"]) / float(effective_design)) * 100.0
        health = min(health, 100.0)
        wear = ((float(effective_design) - float(info["full_charge_capacity_mwh"])) / float(effective_design)) * 100.0
        wear = max(wear, 0.0)

        info["health_percent"] = round(health, 1)
        info["wear_level_percent"] = round(wear, 1)

        # Mathematical Formula strings for UI display
        info["formula_health_math"] = f"({info['full_charge_capacity_mwh']:,} mWh ÷ {effective_design:,} mWh) × 100 = {info['health_percent']}%"
        info["formula_wear_math"] = f"(({effective_design:,} - {info['full_charge_capacity_mwh']:,}) ÷ {effective_design:,}) × 100 = {info['wear_level_percent']}%"

        if health >= 90:
            info["health_grade"] = "Excellent"
            info["verdict"] = f"Battery retains {info['health_percent']}% of original factory design ({info['wear_level_percent']}% wear)."
        elif health >= 80:
            info["health_grade"] = "Good"
            info["verdict"] = f"Battery retains {info['health_percent']}% of factory design ({info['wear_level_percent']}% wear)."
        elif health >= 70:
            info["health_grade"] = "Fair"
            info["verdict"] = f"Moderate battery wear ({info['wear_level_percent']}% degraded, {info['health_percent']}% health left)."
        elif health >= 50:
            info["health_grade"] = "Degraded"
            info["verdict"] = f"Significant battery wear ({info['wear_level_percent']}% degraded). Shorter runtimes expected."
        else:
            info["health_grade"] = "Replace soon"
            info["verdict"] = f"Critical wear ({info['wear_level_percent']}% degraded). Battery replacement recommended."
    else:
        info["health_percent"] = None
        info["wear_level_percent"] = None
        info["health_grade"] = "Could not be determined"
        info["verdict"] = (
            "A battery is present, but this firmware did not report its original design capacity, "
            "so wear cannot be calculated. Health is reported as unknown rather than estimated."
        )
        info["formula_health_math"] = "Not available"
        info["formula_wear_math"] = "Not available"

    return info

