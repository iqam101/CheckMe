"""Runs a full scan and scores the result."""

import datetime
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List

from .battery_info import get_battery_info
from .cpu_info import get_cpu_info
from .devices_info import get_devices_info
from .display_info import get_display_info
from .gpu_info import get_gpu_info
from .memory_info import get_memory_info
from .storage_info import get_storage_info
from .system_info import get_board_info, get_system_info
from .wmi_snapshot import GROUPS, _run

log = logging.getLogger("checkme")

COLLECTORS: Dict[str, Callable] = {
    "system": get_system_info, "board": get_board_info, "cpu": get_cpu_info, "memory": get_memory_info,
    "storage": get_storage_info, "gpu": get_gpu_info, "display": get_display_info, "devices": get_devices_info,
}


def run_audit(progress: Callable[[int], None] = lambda percent: None) -> Dict[str, Any]:
    """Scan the machine. `progress` receives 0-100 as each source finishes."""
    snapshot: Dict[str, Any] = {}
    done = 0
    steps = len(GROUPS) + 2
    progress(5)
    with ThreadPoolExecutor(max_workers=steps) as pool:
        battery = pool.submit(get_battery_info, {})
        futures = [pool.submit(_run, group) for group in GROUPS]
        for future in futures:
            snapshot.update(future.result())
            done += 1
            progress(round(done / steps * 100))
        data: Dict[str, Any] = {"battery": battery.result()}
        progress(round((done + 1) / steps * 100))

    volts = (snapshot.get("battery_status") or [{}])[0].get("Voltage")
    if data["battery"].get("present") and volts:
        data["battery"]["voltage"] = round(volts / 1000, 2)

    failed: List[str] = []
    for name, collect in COLLECTORS.items():
        try:
            data[name] = collect(snapshot)
        except Exception:
            # One unusual machine must not lose the whole report; the page says what is missing.
            log.exception("collector %s failed", name)
            data[name] = {}
            failed.append(name)
    missing = [key for group in GROUPS for key in group if key not in snapshot]
    data["incomplete"] = sorted(set(failed + missing))
    data["scanned_at"] = datetime.datetime.now().strftime("%d %b %Y, %H:%M")
    data["score"] = score(data)
    progress(100)
    return data


def score(data: Dict[str, Any]) -> Dict[str, Any]:
    """100 minus a stated deduction per measured problem.

    Unknown values are never scored: a machine is not marked down, or praised, for
    something Windows did not report.
    """
    good: List[str] = []
    issues: List[Dict[str, Any]] = []

    def issue(points: int, title: str, detail: str):
        issues.append({"points": points, "title": title, "detail": detail})

    battery, memory, storage = data["battery"], data.get("memory", {}), data.get("storage", {})
    system, devices = data.get("system", {}), data.get("devices", {})

    health = battery.get("health")
    if health is not None:
        if health >= 80:
            good.append(f"Battery holds {health}% of its design capacity")
        else:
            points = 10 if health >= 70 else 25 if health >= 50 else 40
            issue(points, f"Battery is down to {health}% of its design capacity",
                  "Expect shorter run time." if health >= 50 else "Plan on replacing it.")
    elif system.get("is_laptop") and not battery.get("present"):
        issue(20, "No battery detected in this laptop", "It is missing, disconnected or has failed.")

    for drive in storage.get("drives", []):
        if drive["health"] in ("Warning", "Unhealthy"):
            issue(40, f"{drive['model']} reports: {drive['health'].lower()}", "Back up its data now.")
        if drive["errors"]:
            issue(25, f"{drive['model']} has {drive['errors']} uncorrected errors", "Back up its data now.")
        if drive["life_left"] is not None and drive["life_left"] <= 20:
            issue(15, f"{drive['model']} has {drive['life_left']}% of its rated life left", "Plan a replacement.")
    drives = storage.get("drives", [])
    if drives and all(d["health"] == "Healthy" for d in drives):
        good.append(f"{'All ' + str(len(drives)) + ' drives report' if len(drives) > 1 else 'The drive reports'} healthy")
    kind = storage.get("system_kind") or ""
    if "HDD" in kind:
        issue(15, "Windows runs from a hard disk", "Moving it to an SSD is the biggest speed upgrade available.")
    elif "SSD" in kind:
        good.append(f"Windows runs from an {kind}" if kind.startswith("N") else f"Windows runs from a {kind}")
    for volume in storage.get("volumes", []):
        if volume["is_system"] and volume["percent"] >= 90:
            issue(5, f"{volume['letter']} is {volume['percent']:.0f}% full", f"{volume['free']} left for Windows to work in.")

    installed = memory.get("installed_gb")
    if installed:
        if installed < 8:
            issue(15, f"Only {installed:g} GB of memory", "8 GB is a practical minimum for current Windows.")
        else:
            good.append(f"{installed:g} GB of memory" + (f", {memory['layout'].lower()}" if memory.get("layout") else ""))
    rated = sorted({m["rated"] for m in memory.get("modules", []) if m["rated"]})
    if len(rated) > 1:
        issue(0, "Memory modules have different speed ratings",
              f"Rated {' and '.join(f'{r} MT/s' for r in rated)}; all run at {memory.get('speed')} MT/s.")

    if system.get("is_activated"):
        good.append("Windows is activated")
    elif system.get("is_activated") is False:
        issue(5, "Windows is not activated", system.get("activation") or "")
    if str(system.get("tpm") or "").startswith("TPM 2"):
        good.append("TPM 2.0 is present")
    if system.get("secure_boot") == "Off":
        issue(0, "Secure Boot is off", "It can be turned on in the firmware settings.")
    for camera in devices.get("cameras", []):
        if not camera["virtual"] and not camera["working"]:
            issue(5, f"{camera['name']}: {camera['state'].lower()}", "Check it in Device Manager.")
    for adapter in data.get("gpu", {}).get("adapters", []):
        if adapter["kind"] != "virtual" and adapter["status"] and adapter["status"] != "Working":
            issue(20, f"{adapter['name']} is {adapter['status'].lower()}", "Reinstall its driver.")

    issues.sort(key=lambda i: -i["points"])
    value = max(0, 100 - sum(i["points"] for i in issues))
    grade = next(label for limit, label in ((90, "Excellent"), (75, "Good"), (55, "Fair"), (0, "Needs attention"))
                 if value >= limit)
    return {"value": value, "grade": grade, "good": good, "issues": issues}
