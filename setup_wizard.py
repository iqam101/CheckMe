"""The CheckMe installer window.

    CheckMe-Setup.exe                         install, one page
    CheckMe-Setup.exe --update DIR --pid N    replace the copy in DIR once process N has closed
"""

import argparse
import ctypes
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog

from src import installer
from src.version import APP_NAME, VERSION

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PAYLOAD = os.path.join(BASE, "app_files")
ASSETS = os.path.join(BASE, "src", "brand", "assets")
BG, FIELD, LINE, TEXT, SOFT, ORANGE = "#101012", "#1d1d21", "#37373d", "#f4f4f6", "#b9b9c2", "#ff7a1a"


class Wizard(tk.Tk):
    def __init__(self, update_dir=None, pid=None):
        super().__init__()
        self.withdraw()
        self.scale = self.winfo_fpixels("1i") / 96
        self.update_dir, self.pid, self.target = update_dir, pid, None
        self.title(f"{APP_NAME} {VERSION}")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.iconbitmap(os.path.join(ASSETS, "checkme.ico"))
        width, height = self.px(560), self.px(250 if update_dir else 420)
        self.geometry(f"{width}x{height}+{(self.winfo_screenwidth() - width) // 2}"
                      f"+{(self.winfo_screenheight() - height) // 3}")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.busy = False

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=self.px(32), pady=(self.px(28), self.px(16)))
        self.logo = tk.PhotoImage(file=os.path.join(ASSETS, "logo_64.png" if self.scale < 1.4 else "logo_96.png"))
        tk.Label(head, image=self.logo, bg=BG).pack(side="left", padx=(0, self.px(16)))
        words = tk.Frame(head, bg=BG)
        words.pack(side="left")
        self.heading = tk.Label(words, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 19), anchor="w")
        self.heading.pack(fill="x")
        self.sub = tk.Label(words, bg=BG, fg=SOFT, font=("Segoe UI", 11), anchor="w")
        self.sub.pack(fill="x")
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=self.px(32), pady=(0, self.px(26)))

        self.folder = tk.StringVar(value=installer.default_dir())
        self.desktop, self.start_menu = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        problem = installer.unsupported()
        if problem:
            self.show_message("CheckMe cannot run here", problem)
        elif update_dir:
            self.begin()
        else:
            self.show_options()
        self.deiconify()

    def px(self, value):
        return round(value * self.scale)

    def clear(self, heading, sub):
        self.heading.config(text=heading)
        self.sub.config(text=sub)
        for child in self.body.winfo_children():
            child.destroy()

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, font=("Segoe UI Semibold", 11), relief="flat", bd=0,
                         bg=ORANGE if primary else "#2b2b30", fg="#1a0b00" if primary else TEXT,
                         activebackground="#ff9447" if primary else "#3a3a40",
                         activeforeground="#1a0b00" if primary else TEXT, padx=self.px(20), pady=self.px(7),
                         cursor="hand2", highlightthickness=2, highlightbackground=BG, highlightcolor=TEXT)

    def show_options(self):
        self.clear(f"Install {APP_NAME}", f"Version {VERSION}. No administrator rights needed.")
        tk.Label(self.body, text="Install in", bg=BG, fg=SOFT, font=("Segoe UI", 11), anchor="w").pack(fill="x")
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(self.px(6), self.px(16)))
        self.button(row, "Browse", self.browse).pack(side="right", padx=(self.px(8), 0))
        tk.Entry(row, textvariable=self.folder, font=("Segoe UI", 11), bg=FIELD, fg=TEXT, insertbackground=TEXT,
                 relief="flat", highlightthickness=1, highlightbackground=LINE, highlightcolor=ORANGE
                 ).pack(side="left", fill="x", expand=True, ipady=self.px(8))
        for text, variable in (("Add a desktop shortcut", self.desktop), ("Add to the Start menu", self.start_menu)):
            tk.Checkbutton(self.body, text=text, variable=variable, bg=BG, fg=TEXT, selectcolor=FIELD,
                           activebackground=BG, activeforeground=TEXT, font=("Segoe UI", 11), anchor="w", bd=0,
                           highlightthickness=1, highlightbackground=BG, highlightcolor=ORANGE).pack(fill="x", pady=self.px(2))
        self.actions(("Install", self.begin, True), ("Cancel", self.close, False))

    def actions(self, *buttons):
        row = tk.Frame(self.body, bg=BG)
        row.pack(side="bottom", fill="x")
        for index, (text, command, primary) in enumerate(buttons):
            button = self.button(row, text, command, primary)
            button.pack(side="right", padx=(self.px(8), 0))
            if index == 0:
                button.focus_set()

    def browse(self):
        chosen = filedialog.askdirectory(parent=self, title="Choose where to install CheckMe")
        if chosen:
            self.folder.set(installer.resolve_target(chosen))

    def begin(self):
        self.busy = True
        self.target = self.update_dir or installer.resolve_target(self.folder.get() or installer.default_dir())
        self.clear("Updating CheckMe" if self.update_dir else "Installing CheckMe", self.target)
        self.bar = tk.Canvas(self.body, height=self.px(10), bg="#2b2b30", highlightthickness=0)
        self.bar.pack(fill="x", pady=(self.px(14), self.px(10)))
        self.fill = self.bar.create_rectangle(0, 0, 0, self.px(10), fill=ORANGE, width=0)
        self.step = tk.Label(self.body, text="Copying files", bg=BG, fg=SOFT, font=("Segoe UI", 11), anchor="w")
        self.step.pack(fill="x")
        # Tk is not thread-safe: the worker leaves its state here and the window polls it.
        self.state_ = {"percent": 0, "step": "Copying files", "done": None}
        options = (self.desktop.get(), self.start_menu.get())
        threading.Thread(target=self.work, args=options, daemon=True).start()
        self.poll()

    def work(self, desktop, start_menu):
        state = self.state_
        try:
            if self.pid:
                state["step"] = "Waiting for CheckMe to close"
                if not installer.wait_for_exit(self.pid):
                    raise installer.InstallError("CheckMe is still open. Close it, then try again.")
                state["step"] = "Copying files"
            installer.deploy(PAYLOAD, self.target, lambda percent: state.update(percent=percent))
            installer.register(self.target)
            if not self.update_dir:
                state["step"] = "Adding shortcuts"
                if desktop:
                    installer.create_shortcut(self.target, "Desktop")
                if start_menu:
                    installer.create_shortcut(self.target, "Programs")
            missing = False
            if not installer.has_webview2():
                state["step"] = "Installing Microsoft WebView2, which CheckMe needs"
                missing = not installer.install_webview2()
            state.update(percent=100, done="webview" if missing else "ok")
        except installer.InstallError as error:
            state.update(done="error", message=str(error))
        except Exception as error:
            state.update(done="error", message=f"Something unexpected went wrong: {error}")

    def poll(self):
        state = self.state_
        self.bar.coords(self.fill, 0, 0, self.bar.winfo_width() * state["percent"] / 100, self.px(10))
        self.step.config(text=state["step"])
        if not state["done"]:
            self.after(60, self.poll)
            return
        self.busy = False
        if state["done"] == "error":
            self.show_message("CheckMe was not updated" if self.update_dir else "CheckMe was not installed",
                              state["message"], retry=True)
        elif state["done"] == "webview":
            self.show_message("One more step", "CheckMe is installed, but Microsoft WebView2 could not be downloaded. "
                              "Open CheckMe when you are online and it will take you to the download.")
        elif self.update_dir:
            self.open_app()
        else:
            self.clear("CheckMe is installed", self.target)
            self.actions(("Open CheckMe", self.open_app, True), ("Close", self.close, False))

    def show_message(self, heading, text, retry=False):
        self.clear(heading, f"Version {VERSION}")
        tk.Label(self.body, text=text, bg=BG, fg=TEXT, font=("Segoe UI", 11), justify="left", anchor="nw",
                 wraplength=self.px(490)).pack(fill="both", expand=True)
        buttons = [("Close", self.close, not retry)]
        if retry:
            buttons.insert(0, ("Try again", self.begin if self.update_dir else self.show_options, True))
        self.actions(*buttons)

    def open_app(self):
        installer.launch(self.target)
        self.close()

    def close(self):
        if not self.busy:
            self.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--update", metavar="DIR")
    parser.add_argument("--pid", type=int)
    options, _ = parser.parse_known_args()
    folder = os.path.abspath(options.update) if options.update else None
    if folder and not os.path.isfile(os.path.join(folder, installer.EXE)):
        folder = None
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    Wizard(folder, options.pid if folder else None).mainloop()


if __name__ == "__main__":
    main()
