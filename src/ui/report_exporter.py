import datetime
import html
from typing import Any, Dict, Iterable, List, Optional, Sequence

# Values the hardware layer emits when something was genuinely not reported.
UNKNOWN_TEXT = {"", "none", "n/a", "unknown", "not reported", "not available",
                "could not be determined"}


def esc(value: Any) -> str:
    """HTML-escape a value for safe inclusion in the report.

    Hardware strings come from firmware and device names, which can legitimately
    contain characters like < > &; without escaping they would corrupt the document.
    """
    if value is None:
        return "Not reported"
    text = str(value).strip()
    return html.escape(text) if text else "Not reported"


def muted(value: Any) -> str:
    """Escape a value and grey it out when it represents 'not reported'."""
    text = esc(value)
    if text.lower() in UNKNOWN_TEXT:
        return f'<span class="muted">{text}</span>'
    return text


def stat_card(label: str, value: Any, sub: Any = "", value_color: Optional[str] = None) -> str:
    style = f' style="color:{value_color};"' if value_color else ""
    sub_html = f'<div class="stat-sub">{muted(sub)}</div>' if sub else ""
    return (
        '<div class="stat-card">'
        f'<div class="stat-label">{esc(label)}</div>'
        f'<div class="stat-value"{style}>{muted(value)}</div>'
        f"{sub_html}"
        "</div>"
    )


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]], empty_text: str) -> str:
    body_rows = [
        "<tr>" + "".join(f"<td>{muted(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    ]
    if not body_rows:
        return f'<p class="muted">{esc(empty_text)}</p>'
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    return (
        f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )


def generate_html_report(data: Dict[str, Any], output_path: str) -> str:
    """Generate a printable HTML inspection report from a completed scan."""
    system = data.get("system", {})
    cpu = data.get("cpu", {})
    memory = data.get("memory", {})
    battery = data.get("battery", {})
    gpu = data.get("gpu", {})
    storage = data.get("storage", {})
    display = data.get("display", {})
    board = data.get("board", {})
    wifi = data.get("wifi", {})
    bluetooth = data.get("bluetooth", {})
    cooling = data.get("cooling", {})
    technical = data.get("technical", {})
    support = data.get("online_specs", {})
    scorecard = data.get("scorecard", {})

    generated_at = datetime.datetime.now().strftime("%d %B %Y at %H:%M")
    machine_name = f"{system.get('brand', '')} {system.get('model', '')}".strip() or "Unknown system"

    # --- Findings -----------------------------------------------------------
    strengths = "".join(f"<li>{esc(s)}</li>" for s in scorecard.get("strengths", []))
    warnings = "".join(f"<li>{esc(w)}</li>" for w in scorecard.get("warnings", []))
    if not strengths:
        strengths = '<li class="muted">No positive findings recorded.</li>'
    if not warnings:
        warnings = '<li class="muted">No problems were found on this machine.</li>'

    # --- Battery ------------------------------------------------------------
    if battery.get("is_laptop"):
        health = battery.get("health_percent")
        health_text = f"{health}%" if health is not None else "Not reported"
        health_color = "#16a34a" if (health or 0) >= 80 else ("#d97706" if (health or 0) >= 60 else "#dc2626")
        wear = battery.get("wear_level_percent")

        battery_html = (
            '<div class="stat-grid">'
            + stat_card("Capacity retained", health_text, battery.get("health_grade"), health_color)
            + stat_card("Wear level", f"{wear}%" if wear is not None else "Not reported",
                        "Permanent capacity lost to age")
            + stat_card("Full charge capacity",
                        f"{battery.get('full_charge_capacity_mwh', 0):,} mWh",
                        f"Design capacity: {battery.get('design_capacity_mwh', 0):,} mWh")
            + stat_card("Charge cycles", f"{battery.get('cycle_count', 0):,}",
                        "Cycles logged by the battery controller")
            + "</div>"
            + f'<p class="note"><strong>Assessment:</strong> {esc(battery.get("verdict"))}</p>'
            + f'<p class="note"><strong>Battery:</strong> {muted(battery.get("battery_name"))} '
              f'by {muted(battery.get("manufacturer"))} &middot; '
              f'chemistry {muted(battery.get("chemistry"))} &middot; '
              f'state at scan time: {muted(battery.get("status"))}</p>'
        )
        if battery.get("formula_health_math") not in (None, "Not available"):
            battery_html += (
                '<p class="note"><strong>How this was calculated:</strong><br>'
                f'Health = full charge &divide; design &times; 100 &nbsp;&rarr;&nbsp; '
                f'{esc(battery.get("formula_health_math"))}<br>'
                f'Wear = (design &minus; full charge) &divide; design &times; 100 &nbsp;&rarr;&nbsp; '
                f'{esc(battery.get("formula_wear_math"))}</p>'
            )
    else:
        battery_html = (
            '<div class="stat-grid">'
            + stat_card("Power source", "Desktop system (AC power)", "No battery fitted")
            + "</div>"
        )

    # --- Cooling ------------------------------------------------------------
    cpu_temp = cooling.get("cpu_temp_c")
    ambient = cooling.get("ambient_temp_c")
    if cpu_temp is not None:
        temp_card = stat_card("Hottest thermal zone", f"{cpu_temp} °C",
                              cooling.get("thermal_zone"))
    elif ambient is not None:
        temp_card = stat_card("Chassis / ambient sensor", f"{ambient} °C",
                              "Processor die temperature is not published by this firmware")
    else:
        temp_card = stat_card("Thermal sensors", "Not reported",
                              "This firmware publishes no thermal sensor to Windows")

    # --- Rows ---------------------------------------------------------------
    ram_rows = []
    for s in memory.get("slots", []):
        rated = s.get("speed_mhz")
        running = s.get("configured_speed_mhz")
        ram_rows.append((
            s.get("slot_name"), f"{s.get('capacity_gb')} GB", s.get("type"),
            f"{rated} MT/s" if rated else "Not reported",
            f"{running} MT/s" if running else "Not reported",
            s.get("manufacturer"), s.get("part_number"), s.get("form_factor"),
        ))

    disk_rows = []
    for d in storage.get("physical_disks", []):
        capacity = d.get("size_str", "")
        if d.get("size_marketing"):
            capacity = f"{capacity} (sold as {d['size_marketing']})"
        role = "Windows system drive" if d.get("is_system_disk") else "Secondary"
        disk_rows.append((d.get("model"), d.get("media_type"), capacity,
                          d.get("bus_type"), role, d.get("health"), d.get("serial_number")))

    part_rows = [
        (p.get("drive_letter") + (" (Windows)" if p.get("is_system_volume") else ""),
         p.get("file_system"), f"{p.get('total_gb')} GB",
         f"{p.get('used_gb')} GB ({p.get('percent_used')}%)", f"{p.get('free_gb')} GB")
        for p in storage.get("partitions", [])
    ]

    gpu_rows = [
        (g.get("name"), g.get("type"), g.get("vram"), g.get("driver_version"),
         g.get("driver_date"), g.get("resolution"))
        for g in gpu.get("gpus", [])
    ]

    display_rows = [
        (d.get("name") + (" (primary)" if d.get("is_primary") else ""),
         d.get("resolution"), d.get("refresh_rate"), d.get("color_depth"), d.get("hardware_id"))
        for d in display.get("displays", [])
    ]

    port_rows = [(p.get("designation"), p.get("description"))
                 for p in board.get("external_ports", [])]
    slot_rows = [(s.get("designation"), s.get("description"), s.get("status"))
                 for s in board.get("expansion_slots", [])]

    badge_color = scorecard.get("badge_color", "#2563eb")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Hardware inspection report - {esc(machine_name)}</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: #f1f5f9; color: #0f172a; margin: 0; padding: 28px 16px; line-height: 1.55;
  }}
  .container {{
    max-width: 1040px; margin: 0 auto; background: #fff; border-radius: 14px;
    box-shadow: 0 4px 24px rgba(15,23,42,.07); padding: 40px; border: 1px solid #e2e8f0;
  }}
  .header {{ border-bottom: 2px solid #e2e8f0; padding-bottom: 22px; margin-bottom: 26px; }}
  .header h1 {{ margin: 0 0 6px; font-size: 25px; }}
  .header p {{ margin: 0; color: #64748b; font-size: 14px; }}
  .score-box {{
    background: #f8fafc; border-left: 6px solid {badge_color}; padding: 18px 22px;
    border-radius: 10px; margin-bottom: 28px;
  }}
  .score-number {{ font-size: 34px; font-weight: 700; color: {badge_color}; }}
  .score-badge {{
    display: inline-block; background: {badge_color}; color: #fff; padding: 4px 14px;
    font-size: 13px; font-weight: 700; border-radius: 20px; margin-left: 12px; vertical-align: 6px;
  }}
  .section-title {{
    font-size: 17px; font-weight: 700; margin: 34px 0 14px; padding-bottom: 8px;
    border-bottom: 1px solid #e2e8f0;
  }}
  .stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 12px; }}
  .stat-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; }}
  .stat-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: .4px; color: #64748b; font-weight: 600; }}
  .stat-value {{ font-size: 16px; font-weight: 700; margin-top: 4px; word-break: break-word; }}
  .stat-sub {{ font-size: 12px; color: #64748b; margin-top: 4px; }}
  .findings {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .findings > div {{ border-radius: 10px; padding: 16px 18px; }}
  .findings h4 {{ margin: 0 0 8px; font-size: 14px; }}
  .findings ul {{ margin: 0; padding-left: 20px; }}
  .findings li {{ margin-bottom: 6px; font-size: 13px; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 6px; }}
  th, td {{ text-align: left; padding: 9px 12px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
  th {{ background: #f8fafc; font-size: 11px; text-transform: uppercase; letter-spacing: .4px; color: #475569; }}
  .note {{ font-size: 13px; color: #475569; margin-top: 12px; }}
  .muted {{ color: #94a3b8; }}
  .footer {{ margin-top: 40px; padding-top: 18px; border-top: 1px solid #e2e8f0; text-align: center; color: #64748b; font-size: 12px; }}
  @media (max-width: 720px) {{ .container {{ padding: 24px 18px; }} .findings {{ grid-template-columns: 1fr; }} }}
  @media print {{ body {{ background: #fff; padding: 0; }} .container {{ box-shadow: none; border: 0; }} }}
</style>
</head>
<body>
<div class="container">

  <div class="header">
    <h1>Hardware inspection report</h1>
    <p>{esc(machine_name)} &nbsp;&middot;&nbsp; serial {esc(system.get('serial_number'))}
       &nbsp;&middot;&nbsp; generated {esc(generated_at)}</p>
  </div>

  <div class="score-box">
    <span class="score-number">{esc(scorecard.get('score', 0))} / 100</span>
    <span class="score-badge">{esc(scorecard.get('badge', 'Not scored'))}</span>
    <p class="note">{esc(scorecard.get('summary'))}</p>
  </div>

  <div class="findings">
    <div style="background:#f0fdf4; border:1px solid #dcfce7;">
      <h4 style="color:#15803d;">What checked out</h4>
      <ul>{strengths}</ul>
    </div>
    <div style="background:#fffbeb; border:1px solid #fef3c7;">
      <h4 style="color:#b45309;">Points to check</h4>
      <ul>{warnings}</ul>
    </div>
  </div>

  <div class="section-title">System identity &amp; Windows</div>
  <div class="stat-grid">
    {stat_card("Manufacturer", system.get("brand"), system.get("system_type"))}
    {stat_card("Model", system.get("model"), f"SKU: {system.get('system_sku')}")}
    {stat_card("Windows", system.get("os_name"), f"Build {system.get('os_build')} ({system.get('os_arch')})")}
    {stat_card("Licence", system.get("activation_status"), f"Product ID: {system.get('product_id')}")}
  </div>
  <p class="note">
    <strong>Device ID:</strong> {muted(system.get('device_id'))} &nbsp;&middot;&nbsp;
    <strong>Installed:</strong> {muted(system.get('install_date'))} &nbsp;&middot;&nbsp;
    <strong>Display scaling:</strong> {muted(system.get('system_dpi'))}
  </p>

  <div class="section-title">Processor</div>
  <div class="stat-grid">
    {stat_card("Processor", cpu.get("full_specification") or cpu.get("name"), cpu.get("vendor"))}
    {stat_card("Cores and threads",
               f"{cpu.get('cores_physical')} cores / {cpu.get('threads_logical')} threads",
               cpu.get("architecture"))}
    {stat_card("Clock speeds",
               f"{cpu.get('base_clock_mhz')} MHz base",
               f"Reading {cpu.get('current_clock_mhz')} MHz at scan time")}
    {stat_card("Cache", f"L3: {cpu.get('l3_cache_str')}",
               f"L2: {cpu.get('l2_cache_str')}  ·  L1: {cpu.get('l1_cache_str')}")}
  </div>
  <p class="note"><strong>Instruction sets:</strong> {muted(cpu.get('instructions'))}
     &nbsp;&middot;&nbsp; <strong>Virtualisation:</strong> {muted(cpu.get('virtualization'))}
     &nbsp;&middot;&nbsp; <strong>Socket:</strong> {muted(cpu.get('socket'))}</p>

  <div class="section-title">Battery &amp; power</div>
  {battery_html}

  <div class="section-title">Memory</div>
  <p class="note">
    <strong>Installed:</strong> {esc(memory.get('installed_gb', memory.get('total_gb')))} GB
    {esc(memory.get('primary_type'))} at {esc(memory.get('primary_speed'))} &nbsp;&middot;&nbsp;
    <strong>Configuration:</strong> {esc(memory.get('channel_mode'))} &nbsp;&middot;&nbsp;
    <strong>Slots:</strong> {esc(memory.get('used_slots'))} of {esc(memory.get('total_slots'))} used
    &nbsp;&middot;&nbsp; {esc(memory.get('upgrade_advice'))}
  </p>
  {table(["Slot", "Size", "Type", "Rated speed", "Running at", "Manufacturer", "Part number", "Form factor"],
         ram_rows, "This firmware does not report individual memory modules.")}

  <div class="section-title">Storage</div>
  <p class="note">
    <strong>Total capacity:</strong> {esc(storage.get('total_storage_str'))} &nbsp;&middot;&nbsp;
    <strong>Windows runs from:</strong> {esc(storage.get('system_drive_type'))}
  </p>
  {table(["Drive", "Media type", "Capacity", "Interface", "Role", "Health", "Serial number"],
         disk_rows, "No online drives were reported.")}
  <h4 style="margin:22px 0 6px; font-size:14px;">Volumes</h4>
  {table(["Volume", "File system", "Capacity", "Used", "Free"], part_rows,
         "No mounted volumes were found.")}

  <div class="section-title">Graphics &amp; displays</div>
  {table(["Adapter", "Category", "Video memory", "Driver", "Driver date", "Current mode"],
         gpu_rows, "No graphics adapter was reported.")}
  <h4 style="margin:22px 0 6px; font-size:14px;">Connected displays</h4>
  {table(["Display", "Resolution", "Refresh rate", "Colour depth", "Panel ID"],
         display_rows, "No attached display was reported.")}

  <div class="section-title">Cooling</div>
  <div class="stat-grid">
    {stat_card("Cooling device", cooling.get("fan_name"), cooling.get("cooling_type"))}
    {temp_card}
    {stat_card("Fan speed",
               f"{cooling.get('fan_rpm')} RPM" if cooling.get("fan_rpm") else "Not reported",
               "Most consumer firmware does not publish fan RPM")}
  </div>
  <p class="note">{esc(cooling.get('verdict'))}</p>

  <div class="section-title">Wireless &amp; peripherals</div>
  <div class="stat-grid">
    {stat_card("Wi-Fi adapter", wifi.get("adapter_name"),
               f"{wifi.get('radio_type')}  ·  link {wifi.get('receive_rate_mbps')} Mbps")}
    {stat_card("Wi-Fi state", wifi.get("state"),
               f"Network: {wifi.get('connected_ssid')} ({wifi.get('signal_percent')} signal)")}
    {stat_card("Bluetooth", bluetooth.get("adapter_name"), bluetooth.get("status"))}
    {stat_card("Camera", technical.get("webcam"), "Integrated imaging device")}
    {stat_card("Microphone", technical.get("microphone"), "Default capture device")}
    {stat_card("Audio output", technical.get("audio_codec"), "Default playback device")}
  </div>

  <div class="section-title">Mainboard &amp; firmware</div>
  <div class="stat-grid">
    {stat_card("Mainboard",
               f"{board.get('board_manufacturer')} {board.get('board_product')}",
               f"Revision {board.get('board_version')}  ·  serial {board.get('board_serial')}")}
    {stat_card("BIOS", f"{system.get('bios_vendor')} {system.get('bios_version')}",
               f"Released {system.get('bios_date')}  ·  SMBIOS {system.get('smbios_version')}")}
    {stat_card("Firmware mode", system.get("bios_type"),
               f"Secure Boot: {system.get('secure_boot', technical.get('secure_boot'))}")}
    {stat_card("TPM", technical.get("tpm_status"), "Firmware security module")}
    {stat_card("Chipset", board.get("chipset"), board.get("southbridge"))}
    {stat_card("CPU microcode", board.get("cpu_microcode"), "Revision loaded at boot")}
  </div>

  <h4 style="margin:22px 0 6px; font-size:14px;">External ports reported by firmware</h4>
  {table(["Port", "Description"], port_rows, "This firmware does not publish a port list.")}
  <h4 style="margin:22px 0 6px; font-size:14px;">Internal connectors &amp; expansion slots</h4>
  {table(["Connector", "Description", "Status"], slot_rows,
         "This firmware does not publish internal connector details.")}

  <div class="section-title">Manufacturer support</div>
  <p class="note">
    Drivers, BIOS updates and manuals for this exact machine:
    <a href="{esc(support.get('official_support_url', '#'))}" target="_blank" rel="noopener">
      {esc(support.get('official_support_url', 'Not available'))}</a>
  </p>
  <p class="note muted">
    Every value in this report was read from this machine at scan time. Where Windows
    did not report a value it is shown as &ldquo;Not reported&rdquo; rather than estimated.
  </p>

  <div class="footer">
    <p>Generated by <strong>CheckMe</strong> &mdash; hardware &amp; diagnostic inspector for Windows PCs.</p>
    <p style="color:#64748b;">Created by Iqam Ifthikar</p>
  </div>
</div>
</body>
</html>
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_doc)
    return output_path
