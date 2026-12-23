"""Functions the page can call. pywebview walks public attributes, so state is underscored."""

import ctypes
import json
import logging
import os
import re
import sys
import threading
import webbrowser
from typing import Any, Dict, List, Optional

import webview

from . import report, updater
from .hardware import native
from .hardware.audit_manager import run_audit
from .hardware.performance import LiveMonitor
from .presenter import overview, present
from .version import APP_NAME, REPO, VERSION

log = logging.getLogger("checkme")
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "CheckMe Data")
SETTINGS = os.path.join(DATA_DIR, "settings.json")


def load_theme() -> str:
    try:
        with open(SETTINGS, encoding="utf-8") as handle:
            return "light" if json.load(handle).get("theme") == "light" else "dark"
    except (OSError, ValueError, AttributeError):
        return "dark"


class Api:
    def __init__(self):
        self._window: Optional[webview.Window] = None
        self._data: Optional[Dict[str, Any]] = None
        self._pages: List[Dict[str, Any]] = []
        self._live: Optional[LiveMonitor] = None
        self._release: Optional[Dict[str, Any]] = None
        self._busy = threading.Lock()
        self._fullscreen = False

    def _js(self, code: str):
        try:
            self._window.run_js(code)
        except Exception:
            log.debug("page is not listening", exc_info=True)

    def _hwnd(self) -> int:
        return self._window.native.Handle.ToInt64()

    def info(self):
        return {"version": VERSION, "theme": load_theme()}

    def ready(self):
        """The page is painted in its final theme, so the window can appear without a flash."""
        self._window.show()

    def set_theme(self, theme: str):
        native.set_dark_titlebar(self._hwnd(), theme == "dark")
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(SETTINGS, "w", encoding="utf-8") as handle:
                json.dump({"theme": theme}, handle)
        except OSError:
            log.warning("could not save the theme", exc_info=True)

    def scan(self):
        with self._busy:
            data = run_audit(lambda percent: self._js(f"setProgress({int(percent)})"))
            self._data, self._pages = data, present(data)
            if self._live:
                self._live.set_nominal(data["cpu"].get("nominal_mhz"))
            return {"pages": self._pages, "cards": overview(data), "score": data["score"],
                    "name": data["system"].get("name"), "scanned_at": data["scanned_at"],
                    "incomplete": data["incomplete"], "admin": native.is_admin()}

    def live(self):
        if self._live is None:
            self._live = LiveMonitor()
            self._live.set_nominal((self._data or {}).get("cpu", {}).get("nominal_mhz"))
        return self._live.sample()

    def set_fullscreen(self, on: bool):
        if self._fullscreen != bool(on):
            self._fullscreen = bool(on)
            self._window.toggle_fullscreen()

    def export_report(self, verdicts):
        if not self._data:
            return {"ok": False, "message": "Scan this computer first."}
        name = re.sub(r"[^\w\- ]+", "", self._data["system"].get("name") or "Computer").strip() or "Computer"
        chosen = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=f"{APP_NAME} {name}.html",
                                                 file_types=("Web page (*.html)",))
        if not chosen:
            return {"ok": False, "message": None}
        path = chosen if isinstance(chosen, str) else chosen[0]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(report.build(self._data, self._pages, verdicts or []))
        except OSError as error:
            return {"ok": False, "message": f"Could not save the report: {error.strerror}. Choose another folder."}
        os.startfile(path)
        return {"ok": True}

    def restart_as_admin(self):
        frozen = getattr(sys, "frozen", False)
        arguments = "" if frozen else f'"{os.path.abspath(sys.argv[0])}"'
        # Returns above 32 on success; Windows shows its own permission prompt.
        if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, arguments, None, 1) <= 32:
            return {"ok": False, "message": "Administrator permission was not given."}
        self._window.destroy()
        return {"ok": True}

    def check_update(self):
        try:
            self._release = updater.check()
        except updater.UpdateError as error:
            return {"ok": False, "message": str(error)}
        return {"ok": True, **{k: self._release[k] for k in ("current", "latest", "newer", "notes", "size", "can_install")}}

    def install_update(self):
        try:
            path = updater.download(self._release or {}, lambda p: self._js(f"setUpdateProgress({int(p)})"))
            updater.launch(path)
        except updater.UpdateError as error:
            return {"ok": False, "message": str(error)}
        except OSError as error:
            return {"ok": False, "message": f"Windows could not start the installer: {error.strerror}."}
        self._window.destroy()
        return {"ok": True}

    def open_link(self, which: str):
        if which == "release":
            webbrowser.open(f"https://github.com/{REPO}/releases/latest")
