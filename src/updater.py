"""In-app updates from GitHub Releases.

An update is only installed when the download matches the SHA-256 GitHub publishes for
the release asset. The installer then swaps the files once this process has exited.
"""

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import winreg
from typing import Any, Callable, Dict, Optional, Tuple

from .version import APP_NAME, INSTALLER_ASSET, REPO, VERSION

API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"


class UpdateError(Exception):
    """A failure with a message meant for the user."""


def parse_version(text: str) -> Tuple[int, ...]:
    match = re.match(r"v?(\d+(?:\.\d+)*)", text.strip())
    if not match:
        raise ValueError(f"not a version: {text!r}")
    parts = [int(p) for p in match.group(1).split(".")]
    return tuple((parts + [0, 0, 0])[:max(3, len(parts))])


def _open(url: str, timeout: int):
    request = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{VERSION}",
                                                   "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())


def install_dir() -> Optional[str]:
    """Where the running copy was installed, or None for a portable or source copy."""
    if not getattr(sys, "frozen", False):
        return None
    here = os.path.dirname(os.path.abspath(sys.executable))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            location = winreg.QueryValueEx(key, "InstallLocation")[0]
    except OSError:
        return None
    return here if os.path.normcase(os.path.abspath(location)) == os.path.normcase(here) else None


def check() -> Dict[str, Any]:
    try:
        with _open(API_URL, 12) as response:
            release = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise UpdateError("GitHub is limiting requests from this network. Try again in an hour.") from error
        raise UpdateError(f"GitHub answered with error {error.code}. Try again later.") from error
    except (OSError, ValueError) as error:
        raise UpdateError("Could not reach GitHub. Check your internet connection and try again.") from error

    asset = next((a for a in release.get("assets", []) if a.get("name") == INSTALLER_ASSET), None)
    latest = str(release.get("tag_name", ""))
    try:
        newer = parse_version(latest) > parse_version(VERSION)
    except ValueError as error:
        raise UpdateError("The latest release has no readable version number.") from error
    digest = str((asset or {}).get("digest") or "")
    return {
        "current": VERSION,
        "latest": latest.lstrip("v"),
        "newer": newer,
        "notes": release.get("body") or "",
        "page": f"https://github.com/{REPO}/releases/latest",
        "url": (asset or {}).get("browser_download_url"),
        "size": (asset or {}).get("size"),
        "sha256": digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
        "can_install": bool(asset and digest.startswith("sha256:") and install_dir()),
    }


def download(release: Dict[str, Any], progress: Callable[[int], None]) -> str:
    """Download and verify the installer. Returns its path."""
    url, expected, size = release.get("url"), release.get("sha256"), release.get("size")
    if not url or not url.startswith(DOWNLOAD_PREFIX) or not expected or not size:
        raise UpdateError("This release cannot be installed automatically. Download it from the release page.")
    folder = tempfile.mkdtemp(prefix="checkme-update-")
    path = os.path.join(folder, INSTALLER_ASSET)
    digest, received, shown = hashlib.sha256(), 0, -1
    try:
        with _open(url, 30) as response, open(path, "wb") as target:
            while chunk := response.read(1 << 18):
                target.write(chunk)
                digest.update(chunk)
                received += len(chunk)
                percent = min(100, received * 100 // size)
                if percent != shown:
                    shown = percent
                    progress(percent)
    except OSError as error:
        _discard(path)
        raise UpdateError("The download was interrupted. Check your connection and try again.") from error
    if received != size or digest.hexdigest() != expected.lower():
        _discard(path)
        raise UpdateError("The downloaded file did not match the published release, so it was deleted.")
    return path


def _discard(path: str):
    try:
        os.remove(path)
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass


def launch(installer: str):
    """Start the installer in update mode. The caller must exit straight away."""
    target = install_dir()
    if not target:
        raise UpdateError("This copy was not installed with the CheckMe installer.")
    # A one-file build passes its unpack folder to child processes through these; the
    # installer is a different build and must unpack itself.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([installer, "--update", target, "--pid", str(os.getpid())], env=env, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


def clean_up():
    """Delete installers left by earlier updates. The one that just ran may need a moment to exit."""
    temp = tempfile.gettempdir()
    for name in os.listdir(temp):
        folder = os.path.join(temp, name)
        if name.startswith("checkme-update-") and time.time() - os.path.getmtime(folder) > 20:
            shutil.rmtree(folder, ignore_errors=True)
