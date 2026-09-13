import ctypes
import json
import subprocess
import winreg
from typing import Any, Dict, List, Optional


def get_silent_subprocess_flags():
    """Returns startupinfo and creationflags to completely hide PowerShell console windows."""
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0  # SW_HIDE
    creationflags = subprocess.CREATE_NO_WINDOW
    return startupinfo, creationflags


def run_powershell_json(script: str, timeout: int = 15) -> Any:
    """Execute a PowerShell script silently with NO console window flash, and parse JSON output."""
    full_cmd = f"$OutputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {script} | ConvertTo-Json -Depth 5 -Compress"
    startupinfo, creationflags = get_silent_subprocess_flags()
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", full_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )
        out = proc.stdout.strip()
        if not out:
            return None
        return json.loads(out)
    except Exception:
        return None


def run_powershell_text(script: str, timeout: int = 15) -> str:
    """Execute a PowerShell script silently with NO console window flash and return plain text."""
    startupinfo, creationflags = get_silent_subprocess_flags()
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )
        return proc.stdout.strip()
    except Exception:
        return ""


def get_registry_value(key_path: str, value_name: str, hive=winreg.HKEY_LOCAL_MACHINE) -> Optional[str]:
    """Retrieve a value from the Windows Registry safely."""
    try:
        with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return str(val).strip()
    except Exception:
        return None


def format_bytes(bytes_value: Optional[int]) -> str:
    """Convert bytes into human-readable GB/TB format."""
    if bytes_value is None or bytes_value < 0:
        return "Unknown"
    gb = bytes_value / (1024 ** 3)
    if gb >= 1000:
        tb = gb / 1024
        return f"{tb:.2f} TB"
    return f"{gb:.1f} GB"


def format_mhz(speed: Optional[int]) -> str:
    """Format clock speed in MHz / MT/s."""
    if not speed or speed <= 0:
        return "Unknown"
    return f"{speed} MHz"


def get_firmware_type() -> str:
    """Detect whether the machine booted via UEFI or legacy BIOS.

    GetFirmwareEnvironmentVariableW is the documented probe: on a legacy BIOS it fails
    with ERROR_INVALID_FUNCTION, while on UEFI it reaches the firmware and fails with a
    privilege/parameter error instead. This works without administrator rights.
    """
    ERROR_INVALID_FUNCTION = 1
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetFirmwareEnvironmentVariableW.restype = ctypes.c_uint32
        kernel32.GetFirmwareEnvironmentVariableW(
            ctypes.c_wchar_p(""),
            ctypes.c_wchar_p("{00000000-0000-0000-0000-000000000000}"),
            ctypes.c_void_p(None),
            ctypes.c_uint32(0),
        )
        if ctypes.get_last_error() == ERROR_INVALID_FUNCTION:
            return "Legacy BIOS"
        return "UEFI"
    except Exception:
        return "Unknown"


def get_secure_boot_state() -> str:
    """Read the real UEFI Secure Boot state.

    The registry value is readable without elevation, unlike Confirm-SecureBootUEFI
    which fails with 'access denied' for a standard user - a failure that must not be
    misreported as 'Secure Boot unsupported'.
    """
    raw = get_registry_value(r"SYSTEM\CurrentControlSet\Control\SecureBoot\State", "UEFISecureBootEnabled")
    if raw is not None:
        if str(raw).strip() == "1":
            return "Enabled (UEFI Secure Boot active)"
        return "Disabled (system boots without Secure Boot)"

    if get_firmware_type() == "Legacy BIOS":
        return "Not available (machine booted in legacy BIOS/CSM mode)"
    return "Could not be determined"
