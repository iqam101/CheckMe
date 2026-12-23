"""Turns a scan into labelled sections.

The app and the exported report both render this, so they can never disagree.
A None value is shown as "Not reported".
"""

from typing import Any, Dict, List, Optional


def _join(*parts: Any, sep: str = " · ") -> Optional[str]:
    return sep.join(str(p) for p in parts if p) or None


def _unit(value: Any, unit: str) -> Optional[str]:
    if value is None:
        return None
    number = f"{value:,g}" if isinstance(value, float) else f"{value:,}"
    return f"{number}{unit}" if unit == "%" else f"{number} {unit}".strip()


def section(title: str, fields: List[tuple] = (), badge: Optional[str] = None, tone: str = "ok",
            note: Optional[str] = None, bar: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"title": title, "fields": [[k, v] for k, v in fields], "badge": badge, "tone": tone,
            "note": note, "bar": bar}


def _processor(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    c, m = d["cpu"], d["memory"]
    out = [section(c.get("name") or "Processor", [
        ("Cores", c.get("cores")), ("Threads", c.get("threads")),
        ("Rated base speed", f"{c['base_ghz']:g} GHz" if c.get("base_ghz") else None),
        ("Architecture", c.get("architecture")),
        ("L1 cache", c.get("l1")), ("L2 cache", c.get("l2")), ("L3 cache", c.get("l3")),
        ("Virtualisation", c.get("virtualization")),
        ("Socket", c.get("socket")), ("Identifier", c.get("identifier")),
        ("Instruction sets", ", ".join(c.get("features") or []) or None),
    ], note="The live speed, including turbo, is on the Live page.")]
    out.append(section("Memory", [
        ("Installed", _unit(m.get("installed_gb"), "GB")), ("Usable by Windows", _unit(m.get("visible_gb"), "GB")),
        ("Type", m.get("type")), ("Running at", _unit(m.get("speed"), "MT/s")), ("Layout", m.get("layout")),
        ("Slots used", f"{m['slots_used']} of {m['slots_total']}" if m.get("slots_used") else None),
        ("Most this board supports", _unit(m.get("max_gb"), "GB")),
    ]))
    for module in m.get("modules", []):
        slower = module["rated"] and module["running"] and module["running"] < module["rated"]
        out.append(section(module["slot"], [
            ("Size", _unit(module["size_gb"], "GB")), ("Type", _join(module["type"], module["form"])),
            ("Rated speed", _unit(module["rated"], "MT/s")), ("Running at", _unit(module["running"], "MT/s")),
            ("Maker", module["maker"]), ("Part number", module["part"]), ("Serial number", module["serial"]),
        ], badge="Below rated speed" if slower else None, tone="warn"))
    return out


def _battery(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    b = d["battery"]
    if not b.get("present"):
        laptop = d["system"].get("is_laptop")
        return [section("No battery", note="Windows does not detect a battery in this laptop." if laptop
                        else "This computer runs on mains power.", tone="warn")]
    note = None
    if b.get("other_designs"):
        logged = b["other_designs"]
        note = (f"Health uses the design capacity the battery reports now. Windows has also logged "
                f"{' / '.join(f'{v:,}' for v in logged)} mWh in the past, from an earlier battery or firmware revision.")
    if b["health"] is None:
        note = "This battery does not report both capacities, so its health cannot be calculated."
    tone = "ok" if (b["health"] or 0) >= 80 else "warn" if (b["health"] or 0) >= 50 else "bad"
    return [
        section("Health", [
            ("Health", _unit(b["health"], "%")), ("Wear", _unit(b["wear"], "%")),
            ("Holds when full", _unit(b["full_mwh"], "mWh")), ("Designed to hold", _unit(b["design_mwh"], "mWh")),
            ("Charge cycles", _unit(b["cycles"], "")), ("Voltage", _unit(b["voltage"], "V")),
        ], badge=b["grade"], tone=tone, note=note,
            bar={"percent": b["health"], "tone": tone} if b["health"] is not None else None),
        section("Battery", [("Model", b["name"]), ("Cell maker", b["maker"]), ("Chemistry", b["chemistry"]),
                            ("Batteries fitted", b["count"])]),
    ]


def _storage(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    s, out = d["storage"], []
    for drive in s.get("drives", []):
        fields = [("Type", drive["kind"]),
                  ("Capacity", _join(drive["size_text"], drive["sold_as"] and f"sold as {drive['sold_as']}")),
                  ("Connection", drive["bus"]), ("Health", drive["health"])]
        if s.get("has_smart"):
            fields += [("Rated life left", _unit(drive["life_left"], "%")),
                       ("Temperature", _unit(drive["temperature"], "°C")),
                       ("Powered on", _unit(drive["hours"], "hours")), ("Uncorrected errors", drive["errors"])]
        fields += [("Firmware", drive["firmware"]), ("Serial number", drive["serial"])]
        out.append(section(drive["model"], fields, badge="Windows drive" if drive["is_system"] else None,
                           tone="ok" if drive["health"] in ("Healthy", None) else "bad"))
    if out and not s.get("has_smart"):
        out[0]["note"] = "Wear, temperature and hours need administrator rights. Use “Scan as administrator” to include them."
    for volume in s.get("volumes", []):
        tone = "bad" if volume["percent"] >= 95 else "warn" if volume["percent"] >= 85 else "ok"
        out.append(section(f"{volume['letter']}{' Windows' if volume['is_system'] else ''}", [
            ("Free", volume["free"]), ("Used", volume["used"]), ("Size", volume["total"]),
            ("Format", volume["file_system"])], badge=f"{volume['percent']:.0f}% full", tone=tone,
            bar={"percent": volume["percent"], "tone": tone}))
    return out


def _graphics(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    kinds = {"dedicated": "Dedicated", "integrated": "Integrated", "virtual": "Software adapter"}
    out = [section(a["name"], [
        ("Memory", a["memory"]), ("Status", a["status"]), ("Driver", a["driver"]),
        ("Driver date", a["driver_date"]), ("Vendor", a["vendor"])],
        badge=kinds[a["kind"]], tone="ok" if a["kind"] != "virtual" else "muted",
        note="Created by software, not physical hardware." if a["kind"] == "virtual" else None)
        for a in d["gpu"].get("adapters", [])]
    for screen in d["display"].get("displays", []):
        low = screen["is_native"] is False
        out.append(section(screen["name"], [
            *([] if screen["virtual"] else [("Size", screen["size"])]), ("Resolution", screen["mode"]), ("Native resolution", screen["native"]),
            ("Refresh rate", screen["refresh"]), ("Connection", screen["link"]),
            *([] if screen["virtual"] else [("Year made", screen["year"])]),
            ("Panel ID", screen["panel_id"])],
            badge="Not at native resolution" if low else "Main screen" if screen["is_primary"] else None,
            tone="warn" if low else "muted" if screen["virtual"] else "ok"))
    return out


def _devices(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    v, out = d["devices"], []
    for n in v.get("network", []):
        w = n["wifi"] or {}
        fields = [("Adapter", n["name"]), ("IP address", n["ip"])] if n["connected"] else [("Adapter", n["name"])]
        if w:
            fields += [("Network", w["ssid"]), ("Signal", _unit(w["signal_percent"], "%")), ("Standard", w["standard"]),
                       ("Channel", w["channel"]), ("Receive", _unit(w["receive_mbps"], "Mbps")),
                       ("Send", _unit(w["transmit_mbps"], "Mbps"))]
        elif n["connected"]:
            fields.append(("Link speed", _unit(n["speed_mbps"], "Mbps")))
        out.append(section(n["kind"], fields + [("MAC address", n["mac"])],
                           badge="Connected" if n["connected"] else "Not connected",
                           tone="ok" if n["connected"] else "muted"))
    bt = v.get("bluetooth", {})
    if bt.get("radio"):
        out.append(section("Bluetooth", [
            ("Adapter", bt["radio"]["name"]),
            ("Connected now", ", ".join(bt["connected"]) or "Nothing connected")],
            badge="Working" if bt["radio"]["working"] else "Problem", tone="ok" if bt["radio"]["working"] else "bad"))
    if v.get("cameras"):
        out.append(section("Cameras", [(c["name"] + (" (software)" if c["virtual"] else ""), c["state"])
                                       for c in v["cameras"]]))
    out.append(section("Audio", [("Playback", ", ".join(v.get("speakers", [])) or "No active device"),
                                 ("Microphones", ", ".join(v.get("microphones", [])) or "No active device")]))
    if v.get("usb"):
        out.append(section("USB controllers", [(f"Controller {i}", n) for i, n in enumerate(v["usb"], 1)]))
    zones = v.get("thermal_zones", [])
    out.append(section("Cooling", [
        ("Fan", _unit(v["fan_rpm"], "RPM") if v.get("fan_rpm") else "Present, speed not reported"
         if v.get("fan_reported") else None),
        *[(f"Sensor {z['name']}", f"{z['celsius']} °C") for z in zones]],
        note="These are the mainboard's own zones, not the processor temperature. Windows does not give "
             "ordinary apps the processor's sensor."))
    return out


def _system(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    s, b = d["system"], d["board"]
    out = [
        section("This computer", [("Maker", s.get("brand")), ("Model", s.get("model")),
                                  ("Serial number", s.get("serial")), ("SKU", s.get("sku")),
                                  ("Kind", None if s.get("is_laptop") is None else
                                  "Laptop" if s["is_laptop"] else "Desktop")]),
        section("Windows", [("Edition", s.get("os_name")), ("Version", s.get("os_release")),
                            ("Build", s.get("os_build")), ("Architecture", s.get("os_arch")),
                            ("Installed", s.get("os_installed")), ("Product ID", s.get("product_id")),
                            ("Display scaling", s.get("scaling"))],
                badge=s.get("activation"), tone="ok" if s.get("is_activated") else "warn"),
        section("Firmware and security", [("Boot mode", s.get("firmware_mode")), ("Secure Boot", s.get("secure_boot")),
                                          ("TPM", s.get("tpm")), ("BIOS maker", s.get("bios_vendor")),
                                          ("BIOS version", s.get("bios_version")), ("BIOS date", s.get("bios_date")),
                                          ("SMBIOS", s.get("smbios")), ("Last firmware start-up", s.get("post_time"))]),
        section("Mainboard", [("Maker", b.get("manufacturer")), ("Model", b.get("model")),
                              ("Revision", b.get("revision")), ("Serial number", b.get("serial")),
                              ("Host bridge", b.get("host_bridge")), ("I/O controller", b.get("io_controller")),
                              ("Processor microcode", b.get("microcode")),
                              ("Ports listed by firmware", ", ".join(b.get("ports", [])) or None)]),
    ]
    if b.get("slots"):
        out.append(section("Expansion slots", [(x["name"], x["state"]) for x in b["slots"]]))
    return out


PAGES = [("processor", "Processor & memory", _processor), ("battery", "Battery", _battery),
         ("storage", "Storage", _storage), ("graphics", "Graphics & screens", _graphics),
         ("devices", "Network & devices", _devices), ("system", "System", _system)]


def present(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pages = []
    for key, title, build in PAGES:
        try:
            sections = build(data)
        except (KeyError, TypeError, AttributeError):
            sections = [section("Could not be read", tone="warn", note="Windows did not return this data. Try scanning again.")]
        pages.append({"id": key, "title": title, "sections": sections})
    return pages


def overview(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The six headline cards."""
    c, m, b = data.get("cpu", {}), data.get("memory", {}), data["battery"]
    s, g, y = data.get("storage", {}), data.get("gpu", {}), data.get("system", {})
    screens = data.get("display", {}).get("displays", [])
    main = screens[0] if screens else {}
    return [
        {"page": "processor", "label": "Processor", "value": c.get("name"),
         "detail": _join(c.get("cores") and f"{c['cores']} cores", c.get("threads") and f"{c['threads']} threads",
                         c.get("base_ghz") and f"{c['base_ghz']:g} GHz base")},
        {"page": "processor", "label": "Memory", "value": _join(_unit(m.get("installed_gb"), "GB"), m.get("type"), sep=" "),
         "detail": _join(m.get("layout"), m.get("speed") and f"{m['speed']} MT/s",
                         m.get("slots_used") and f"{m['slots_used']} of {m['slots_total']} slots")},
        {"page": "battery", "label": "Battery",
         "value": "No battery" if not b.get("present") else f"{b['health']:g}% health" if b["health"] is not None else None,
         "detail": _join(b.get("grade"), b.get("full_mwh") and b.get("design_mwh")
                         and f"{b['full_mwh'] / 1000:.1f} of {b['design_mwh'] / 1000:.1f} Wh")},
        {"page": "storage", "label": "Storage", "value": s.get("total_text"),
         "detail": _join(f"{len(s.get('drives', []))} drive{'s' if len(s.get('drives', [])) != 1 else ''}",
                         s.get("system_kind") and f"Windows on {s['system_kind']}")},
        {"page": "graphics", "label": "Graphics", "value": g.get("primary"),
         "detail": _join(main.get("mode"), main.get("refresh"), main.get("size"))},
        {"page": "system", "label": "Windows", "value": y.get("os_name"),
         "detail": _join(y.get("os_release"), y.get("activation"))},
    ]
