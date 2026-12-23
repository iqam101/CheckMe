"""CheckMe: reads a Windows computer's hardware and tests it."""

import ctypes
import logging
import logging.handlers
import os
import sys
import threading
import webbrowser

from src.api import DATA_DIR, Api, load_theme
from src.hardware import native
from src.updater import clean_up
from src.version import APP_NAME

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/consumer/"
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _start_logging():
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(os.path.join(DATA_DIR, "checkme.log"), maxBytes=200_000,
                                                       backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger("checkme").setLevel(logging.INFO)


def _allow_media(window):
    """Camera and microphone are only opened by a button on our own page, so the extra
    browser prompt (which would name a random local address) is answered here."""
    def attach():
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionKind as Kind
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState as State

        def decide(_sender, args):
            local = str(args.Uri).startswith(("http://127.0.0.1:", "http://localhost:"))
            if local and args.PermissionKind in (Kind.Camera, Kind.Microphone, Kind.ClipboardRead):
                args.State = State.Allow
        window.native.browser.webview.CoreWebView2.PermissionRequested += decide

    from System import Action
    try:
        window.native.Invoke(Action(attach))
    except Exception:
        logging.getLogger("checkme").warning("media permissions fall back to prompts", exc_info=True)


def main():
    _start_logging()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("iqam101.CheckMe")
    import webview
    from webview.platforms.winforms import _is_chromium

    if not _is_chromium():
        answer = ctypes.windll.user32.MessageBoxW(
            None, f"{APP_NAME} needs the Microsoft Edge WebView2 Runtime, a free part of Windows that is missing "
                  "here.\n\nOpen Microsoft's download page?", APP_NAME, 0x4 | 0x30)
        if answer == 6:
            webbrowser.open(WEBVIEW2_URL)
        return

    api = Api()
    dark = load_theme() == "dark"
    window = webview.create_window(APP_NAME, os.path.join(BASE, "src", "web", "index.html"), js_api=api, width=1240,
                                   height=820, min_size=(760, 560), hidden=True,
                                   background_color="#0b0b0d" if dark else "#ececef")
    api._window = window
    window.events.loaded += lambda: _allow_media(window)
    # If the page never reports ready, a visible window is better than a silent process.
    fallback = threading.Timer(12, api.ready)
    fallback.daemon = True
    window.events.shown += fallback.cancel
    fallback.start()
    cleaner = threading.Timer(30, clean_up)
    cleaner.daemon = True
    cleaner.start()
    # An elevated and a normal process cannot share one browser profile.
    profile = os.path.join(DATA_DIR, "WebView admin" if native.is_admin() else "WebView")
    webview.start(gui="edgechromium", private_mode=False, storage_path=profile,
                  icon=os.path.join(BASE, "src", "brand", "assets", "checkme.ico"))


if __name__ == "__main__":
    main()
