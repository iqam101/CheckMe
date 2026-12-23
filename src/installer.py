"""Install, update and uninstall logic, kept apart from the wizard so it can be tested."""

import ctypes
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import winreg
from typing import Callable, List, Optional

from .version import APP_NAME, AUTHOR, AUTHOR_URL, VERSION

UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
EXE = f"{APP_NAME}.exe"
UNINSTALLER = "uninstall.cmd"
STAGING, BACKUP = ".checkme-new", ".checkme-old"
WEBVIEW2_CLIENT = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_SETUP = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
NO_WINDOW = subprocess.CREATE_NO_WINDOW


class InstallError(Exception):
    """A failure with a message meant for the user."""


def default_dir() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", APP_NAME)


def unsupported() -> Optional[str]:
    if platform.system() != "Windows" or int(platform.version().split(".")[-1]) < 17763:
        return "CheckMe needs Windows 10 version 1809 or later."
    if not platform.machine().endswith("64"):
        return "CheckMe needs a 64-bit version of Windows."
    return None


def resolve_target(chosen: str) -> str:
    """CheckMe always gets a folder of its own, never one that holds other files."""
    target = os.path.abspath(os.path.expandvars(chosen.strip().strip('"')))
    if os.path.isfile(os.path.join(target, EXE)):
        return target
    if os.path.dirname(target) == target or (os.path.isdir(target) and os.listdir(target)):
        return os.path.join(target, APP_NAME)
    return target


def _size(folder: str) -> int:
    return sum(os.path.getsize(os.path.join(root, name)) for root, _, names in os.walk(folder) for name in names)


def _remove(path: str):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def deploy(payload: str, target: str, progress: Callable[[int], None] = lambda percent: None):
    """Copy the new files next to the old ones, then swap. A failure puts the old version back."""
    entries = os.listdir(payload)
    if EXE not in entries:
        raise InstallError("This installer is incomplete. Download it again.")
    total = _size(payload)
    staging, backup = os.path.join(target, STAGING), os.path.join(target, BACKUP)
    copied = 0

    def copy(source: str, destination: str):
        nonlocal copied
        shutil.copy2(source, destination)
        copied += os.path.getsize(source)
        progress(min(95, copied * 95 // max(total, 1)))

    moved: List[str] = []
    placed: List[str] = []
    try:
        os.makedirs(target, exist_ok=True)
        if shutil.disk_usage(target).free < total + 50 * 1024 ** 2:
            raise InstallError(f"There is not enough free space on {os.path.splitdrive(target)[0]}. "
                               f"CheckMe needs {total // 1024 ** 2 + 50} MB.")
        if os.path.isdir(backup) and not os.path.isfile(os.path.join(target, EXE)):
            for entry in os.listdir(backup):  # an earlier swap was cut off by a power loss
                os.replace(os.path.join(backup, entry), os.path.join(target, entry))
        _remove(staging)
        _remove(backup)
        shutil.copytree(payload, staging, copy_function=copy)
        os.makedirs(backup)
        for entry in entries:
            if os.path.lexists(os.path.join(target, entry)):
                os.rename(os.path.join(target, entry), os.path.join(backup, entry))
                moved.append(entry)
            os.rename(os.path.join(staging, entry), os.path.join(target, entry))
            placed.append(entry)
    except (OSError, shutil.Error) as error:
        for entry in placed:
            _remove(os.path.join(target, entry))
        for entry in moved:
            os.rename(os.path.join(backup, entry), os.path.join(target, entry))
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(error, PermissionError):
            raise InstallError("Windows would not let the files be replaced. Close CheckMe if it is open, "
                               "or choose another folder, then try again.") from error
        raise InstallError(f"The files could not be copied: {error}") from error
    shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    progress(97)


def _powershell(script: str, timeout: int = 60, **variables: str) -> subprocess.CompletedProcess:
    """Values travel as environment variables, so no path can be read as code."""
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          text=True, timeout=timeout, creationflags=NO_WINDOW, env={**os.environ, **variables})


def create_shortcut(target: str, folder: str):
    """`folder` is a .NET special folder name, which follows OneDrive redirection."""
    _powershell("$d=[Environment]::GetFolderPath($env:CM_FOLDER);"
                "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d $env:CM_LINK));"
                "$s.TargetPath=$env:CM_EXE;$s.WorkingDirectory=$env:CM_DIR;$s.Save()",
                CM_FOLDER=folder, CM_LINK=f"{APP_NAME}.lnk", CM_EXE=os.path.join(target, EXE), CM_DIR=target)


def uninstaller_script(key: str = UNINSTALL_KEY) -> str:
    """Removes the files CheckMe installed, by name. The folder itself goes only if that empties it."""
    return "\r\n".join([
        "@echo off", "setlocal", 'cd /d "%~dp0"',
        f'del /q "{EXE}" >nul 2>&1',
        f'if exist "{EXE}" (',
        "  powershell -NoProfile -Command \"Add-Type -AssemblyName System.Windows.Forms;"
        "[void][Windows.Forms.MessageBox]::Show('Close CheckMe, then uninstall it again.','CheckMe')\"",
        "  exit /b 1", ")",
        'rmdir /s /q "_internal" >nul 2>&1',
        "powershell -NoProfile -Command \"foreach($f in 'Desktop','Programs'){"
        f"$l=Join-Path ([Environment]::GetFolderPath($f)) '{APP_NAME}.lnk';"
        "if((Test-Path -LiteralPath $l) -and (New-Object -ComObject WScript.Shell).CreateShortcut($l).TargetPath "
        f"-eq (Join-Path (Get-Location) '{EXE}')){{Remove-Item -LiteralPath $l}}}}\"",
        f'reg delete "HKCU\\{key}" /f >nul 2>&1',
        'rmdir /s /q "%LOCALAPPDATA%\\CheckMe Data" >nul 2>&1',
        'cd /d "%TEMP%"',
        '(goto) 2>nul & del "%~f0" & rmdir "%~dp0." 2>nul', ""])


def register(target: str, key: str = UNINSTALL_KEY):
    with open(os.path.join(target, UNINSTALLER), "w", encoding="ascii", newline="") as handle:
        handle.write(uninstaller_script(key))
    for old in ("uninstall.bat", "Uninstall.bat"):  # the 1.x script deleted its whole folder
        try:
            os.remove(os.path.join(target, old))
        except OSError:
            pass
    # 1.x kept its shortcuts in a Start menu folder of their own.
    menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", APP_NAME)
    if key == UNINSTALL_KEY and os.path.isdir(menu):
        for link in (f"{APP_NAME}.lnk", f"Uninstall {APP_NAME}.lnk"):
            if os.path.isfile(os.path.join(menu, link)):
                os.remove(os.path.join(menu, link))
        if not os.listdir(menu):
            os.rmdir(menu)
    values = {
        "DisplayName": APP_NAME, "DisplayVersion": VERSION, "Publisher": AUTHOR, "URLInfoAbout": AUTHOR_URL,
        "InstallLocation": target, "DisplayIcon": os.path.join(target, EXE),
        "UninstallString": f'"{os.path.join(target, UNINSTALLER)}"',
        "NoModify": 1, "NoRepair": 1, "EstimatedSize": _size(target) // 1024,
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        for name, value in values.items():
            winreg.SetValueEx(handle, name, 0, winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ, value)


def has_webview2() -> bool:
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(hive, rf"{path}\{WEBVIEW2_CLIENT}") as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def install_webview2() -> bool:
    """Fetch Microsoft's own small installer, check its signature and run it."""
    folder = tempfile.mkdtemp(prefix="checkme-webview2-")
    path = os.path.join(folder, "MicrosoftEdgeWebview2Setup.exe")
    try:
        with urllib.request.urlopen(WEBVIEW2_SETUP, timeout=60) as response, open(path, "wb") as target:
            shutil.copyfileobj(response, target)
        signed = _powershell("$s=Get-AuthenticodeSignature -LiteralPath $env:CM_FILE;"
                             "\"$($s.Status)|$($s.SignerCertificate.Subject)\"", CM_FILE=path).stdout
        if not signed.startswith("Valid|") or "O=Microsoft Corporation" not in signed:
            return False
        subprocess.run([path, "/silent", "/install"], timeout=600, creationflags=NO_WINDOW)
        return has_webview2()
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def wait_for_exit(pid: int, seconds: int = 60) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return True
    try:
        return kernel32.WaitForSingleObject(ctypes.c_void_p(handle), seconds * 1000) == 0
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def launch(target: str):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI", "TCL_", "TK_"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([os.path.join(target, EXE)], cwd=target, env=env, close_fds=True)
