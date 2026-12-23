"""Battery health from the Windows battery report, and the live charge state."""

import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from . import native
from .utils import clean, to_int
from .wmi_snapshot import first

_CHEMISTRY = {"LION": "Lithium-ion", "LI-I": "Lithium-ion", "LIP": "Lithium-polymer", "LIPO": "Lithium-polymer",
              "NIMH": "Nickel-metal hydride", "NICD": "Nickel-cadmium", "PBAC": "Lead-acid"}


def _report() -> Dict[str, Any]:
    path = os.path.join(tempfile.gettempdir(), f"checkme_battery_{os.getpid()}.xml")
    try:
        subprocess.run(["powercfg", "/batteryreport", "/output", path, "/xml"], capture_output=True,
                       timeout=40, creationflags=subprocess.CREATE_NO_WINDOW)
        root = ET.parse(path).getroot()
    except (OSError, subprocess.SubprocessError, ET.ParseError):
        return {"batteries": [], "logged_designs": []}
    finally:
        if os.path.exists(path):
            os.remove(path)

    batteries: List[Dict[str, str]] = []
    logged = set()
    for element in root.iter():
        tag = element.tag.split("}")[-1]
        if tag == "Battery" and len(element):
            batteries.append({child.tag.split("}")[-1]: (child.text or "").strip() for child in element})
        elif tag == "HistoryEntry":
            logged.add(to_int(element.attrib.get("DesignCapacity")))
    return {"batteries": batteries, "logged_designs": sorted(v for v in logged if v)}


def assess(design: Any, full: Any) -> Dict[str, Any]:
    """Health = full charge / design. Unknown unless both figures are reported."""
    if not design or not full:
        return {"health": None, "wear": None, "grade": None}
    health = round(min(100.0, full / design * 100), 1)
    grade = next(label for limit, label in ((90, "Excellent"), (80, "Good"), (70, "Fair"), (50, "Worn"), (0, "Replace"))
                 if health >= limit)
    return {"health": health, "wear": round(100 - health, 1), "grade": grade}


def get_battery_info(snapshot=None) -> Dict[str, Any]:
    state = native.battery_state()
    report = _report()
    batteries = report["batteries"]
    if not state and not batteries:
        return {"present": False}

    # Health is measured against the design capacity the battery reports now. The history
    # holds other values - from a previous battery, or from firmware that revises its own
    # figure - and measuring against the largest of them invents wear.
    design = sum(to_int(b.get("DesignCapacity")) or 0 for b in batteries) or None
    full = sum(to_int(b.get("FullChargeCapacity")) or 0 for b in batteries) or None
    cycles = [to_int(b.get("CycleCount")) or 0 for b in batteries]
    main = batteries[0] if batteries else {}
    chemistry = clean(main.get("Chemistry"))
    volts = to_int(first(snapshot, "battery_status").get("Voltage"))
    others = [v for v in report["logged_designs"] if v != design]
    # RelativeCapacity marks figures that are not in mWh; ratios still hold, units do not.
    relative = main.get("RelativeCapacity") == "1"

    return {
        "present": True,
        "count": max(1, len(batteries)),
        "name": clean(main.get("Id")),
        "maker": clean(main.get("Manufacturer")),
        "chemistry": _CHEMISTRY.get(re.sub(r"\W+$", "", chemistry).upper(), chemistry) if chemistry else None,
        "design_mwh": None if relative else design,
        "full_mwh": None if relative else full,
        # Firmware that does not count cycles reports 0, which is not a measurement.
        "cycles": max(cycles, default=0) or None,
        "voltage": round(volts / 1000, 2) if volts else None,
        "other_designs": others,
        **assess(design, full),
        "live": state,
    }
