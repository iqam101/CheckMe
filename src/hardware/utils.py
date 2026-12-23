"""PowerShell, registry and formatting helpers shared by the collectors.

Convention: a value Windows does not report is None. The interface renders None as
"Not reported"; no collector may substitute a plausible default.
"""

import datetime
import json
import re
import subprocess
import winreg
from typing import Any, Optional

# Text OEMs leave in SMBIOS fields they never filled in.
_PLACEHOLDERS = {"", "none", "n/a", "na", "unknown", "default string", "to be filled by o.e.m.",
                 "system serial number", "system product name", "system manufacturer", "not specified",
                 "not applicable", "not available", "0", "00000000", "o.e.m.", "oem", "invalid", "undefined"}


def clean(value: Any) -> Optional[str]:
    """Trimmed text, or None when it is empty or an OEM placeholder."""
    text = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
    return None if text.lower() in _PLACEHOLDERS else text


def to_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def run_powershell_json(script: str, timeout: int = 15) -> Any:
    """Run a script with no console window and parse its JSON output."""
    command = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
               f"& {{ {script} }} | ConvertTo-Json -Depth 5 -Compress")
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
        return json.loads(done.stdout) if done.stdout.strip() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def registry(path: str, name: str, hive=winreg.HKEY_LOCAL_MACHINE) -> Any:
    try:
        with winreg.OpenKey(hive, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def format_bytes(size: Optional[int]) -> Optional[str]:
    """Binary units labelled the way Windows labels them, so figures match Explorer."""
    if not size or size < 0:
        return None
    for limit, unit in ((1024 ** 4, "TB"), (1024 ** 3, "GB")):
        if size >= limit:
            return f"{size / limit:.2f} {unit}" if unit == "TB" else f"{size / limit:.1f} {unit}"
    return f"{size / 1024 ** 2:.0f} MB"


def cim_date(value: Any, local: bool = False) -> Optional[str]:
    """Dates arrive as '/Date(ms)/' from ConvertTo-Json. Release dates are midnight UTC, so
    converting them to local time would move them a day; only real moments use `local`."""
    match = re.search(r"Date\((-?\d+)", str(value or ""))
    if not match:
        return None
    moment = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) \
        + datetime.timedelta(milliseconds=int(match.group(1)))
    return (moment.astimezone() if local else moment).strftime("%d %b %Y")
