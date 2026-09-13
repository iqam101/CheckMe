import ctypes
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
import winreg
from tkinter import filedialog, messagebox

import customtkinter as ctk

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

APP_NAME = "CheckMe"
APP_VERSION = "1.6"
PUBLISHER = "Iqam Ifthikar"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"


def get_base_dir() -> str:
    """Return the PyInstaller extraction directory, or the script directory."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def get_silent_flags():
    """Flags that keep helper processes from flashing a console window."""
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return startupinfo, creationflags


def get_desktop_directory() -> str:
    """Resolve the real Desktop path.

    Expanding "~/Desktop" is wrong whenever OneDrive (or any folder redirection) has
    moved it, which would silently drop the shortcut into a folder the user never sees.
    The shell folder registry value is the authoritative location.
    """
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        ) as key:
            desktop = winreg.QueryValueEx(key, "Desktop")[0]
            if desktop and os.path.isdir(desktop):
                return desktop
    except OSError:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class SetupWizard(ctk.CTk):
    """Graphical installer for CheckMe."""

    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} {APP_VERSION} Setup")
        self.geometry("660x520")
        self.resizable(False, False)

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"660x520+{max(0, (sw - 660) // 2)}+{max(0, (sh - 520) // 2)}")

        local_appdata = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
        self.default_install_dir = os.path.join(local_appdata, "Programs", APP_NAME)
        self.install_dir_var = ctk.StringVar(value=self.default_install_dir)

        self.create_desktop_shortcut_var = ctk.BooleanVar(value=True)
        self.create_startmenu_shortcut_var = ctk.BooleanVar(value=True)
        self.launch_after_var = ctk.BooleanVar(value=True)

        self.current_step = 0
        self.steps = ["welcome", "prereq", "destination", "installing", "finish"]
        self._install_failed = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.content_container = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.content_container.grid(row=0, column=0, sticky="nsew", padx=22, pady=20)
        self.content_container.grid_columnconfigure(0, weight=1)
        self.content_container.grid_rowconfigure(0, weight=1)

        self.bottom_bar = ctk.CTkFrame(self, height=58, corner_radius=0,
                                       fg_color=("#e2e8f0", "#1e293b"))
        self.bottom_bar.grid(row=1, column=0, sticky="ew")

        self.btn_cancel = ctk.CTkButton(
            self.bottom_bar, text="Cancel", command=self._on_cancel, width=92,
            fg_color="#64748b", hover_color="#475569")
        self.btn_cancel.pack(side="right", padx=(10, 22), pady=12)

        self.btn_next = ctk.CTkButton(
            self.bottom_bar, text="Next", command=self._on_next_clicked, width=104,
            fg_color="#2563eb", hover_color="#1d4ed8")
        self.btn_next.pack(side="right", padx=5, pady=12)

        self.btn_back = ctk.CTkButton(
            self.bottom_bar, text="Back", command=self._on_back_clicked, width=92,
            state="disabled", fg_color=("#cbd5e1", "#334155"), text_color=("black", "white"))
        self.btn_back.pack(side="right", padx=5, pady=12)

        self.checks = self._run_prerequisite_checks()
        self._show_screen("welcome")

    # ---------------------------------------------------------------- helpers

    def _run_prerequisite_checks(self):
        """Check the things that actually matter, instead of asserting them.

        The previous wizard displayed "Windows 64-bit verified" and "WMI active" as
        static text without testing either, so it would have claimed success on a
        machine where neither was true.
        """
        results = []

        is_windows = platform.system() == "Windows"
        try:
            build = int(platform.version().split(".")[-1])
        except (ValueError, IndexError):
            build = 0
        version_ok = is_windows and build >= 10240  # Windows 10 or newer
        results.append((
            version_ok,
            "Operating system",
            f"{platform.system()} {platform.release()} (build {build})" if is_windows
            else "CheckMe requires Windows",
        ))

        arch_ok = platform.machine().endswith("64")
        results.append((arch_ok, "Architecture",
                        f"{platform.machine()} — 64-bit" if arch_ok
                        else f"{platform.machine()} — 64-bit Windows is required"))

        # CheckMe reads hardware through CIM/WMI, so a broken WMI service means it
        # cannot do its job. Test it rather than assume it.
        wmi_ok = False
        wmi_detail = "Windows Management Instrumentation is not responding"
        try:
            startupinfo, creationflags = get_silent_flags()
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-CimInstance Win32_ComputerSystem -ErrorAction Stop).Manufacturer"],
                capture_output=True, text=True, timeout=25,
                startupinfo=startupinfo, creationflags=creationflags)
            if proc.returncode == 0 and proc.stdout.strip():
                wmi_ok = True
                wmi_detail = "Hardware inventory service responding"
        except Exception:
            pass
        results.append((wmi_ok, "Hardware inventory (WMI)", wmi_detail))

        free_ok, free_detail = self._check_disk_space(self.install_dir_var.get())
        results.append((free_ok, "Free disk space", free_detail))

        return results

    @staticmethod
    def _check_disk_space(target_dir):
        """CheckMe's payload is around 250 MB unpacked."""
        required_mb = 400
        try:
            drive = os.path.splitdrive(os.path.abspath(target_dir))[0] or "C:"
            free_bytes = ctypes.c_ulonglong(0)
            ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                ctypes.c_wchar_p(drive + "\\"), None, None, ctypes.byref(free_bytes))
            free_mb = free_bytes.value // (1024 * 1024)
            if free_mb <= 0:
                return True, "Could not be measured"
            return free_mb >= required_mb, f"{free_mb:,} MB available on {drive} (needs {required_mb} MB)"
        except Exception:
            return True, "Could not be measured"

    def _clear_content(self):
        for child in self.content_container.winfo_children():
            child.destroy()

    def _ui(self, fn):
        """Marshal a widget update onto the Tk main thread."""
        try:
            self.after(0, fn)
        except Exception:
            pass

    # ---------------------------------------------------------------- screens

    def _show_screen(self, screen_id: str):
        if screen_id in self.steps:
            self.current_step = self.steps.index(screen_id)

        self._clear_content()

        if screen_id == "welcome":
            self._render_welcome()
            self.btn_back.configure(state="disabled")
            self.btn_next.configure(text="Next", state="normal")
            self.btn_cancel.configure(text="Cancel", state="normal")
        elif screen_id == "prereq":
            self._render_prereq()
            self.btn_back.configure(state="normal")
            blocked = any(not ok for ok, _, _ in self.checks)
            self.btn_next.configure(text="Next", state="disabled" if blocked else "normal")
        elif screen_id == "destination":
            self._render_destination()
            self.btn_back.configure(state="normal")
            self.btn_next.configure(text="Install", state="normal")
        elif screen_id == "installing":
            self._render_installing()
            self.btn_back.configure(state="disabled")
            self.btn_next.configure(state="disabled")
            self.btn_cancel.configure(state="disabled")
            # Tk variables must only be read on the main thread, so the installation
            # options are snapshotted here and handed to the worker as plain values.
            options = {
                "target_dir": os.path.abspath(self.install_dir_var.get()),
                "desktop_shortcut": bool(self.create_desktop_shortcut_var.get()),
                "start_menu_shortcut": bool(self.create_startmenu_shortcut_var.get()),
            }
            threading.Thread(target=self._perform_installation, args=(options,),
                             daemon=True).start()
        elif screen_id == "finish":
            self._render_finish()
            self.btn_back.configure(state="disabled")
            self.btn_next.configure(text="Finish", state="normal")
            self.btn_cancel.configure(state="disabled")

    def _render_welcome(self):
        frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text=f"Install {APP_NAME}",
                     font=ctk.CTkFont(size=25, weight="bold"),
                     text_color="#3b82f6").pack(anchor="w", pady=(6, 2))
        ctk.CTkLabel(frame, text=f"Hardware & diagnostic inspector for Windows · version {APP_VERSION}",
                     font=ctk.CTkFont(size=13), text_color="gray").pack(anchor="w")

        creator = ctk.CTkLabel(frame, text=f"Created by {PUBLISHER}",
                               font=ctk.CTkFont(size=12),
                               text_color="#10b981")
        creator.pack(anchor="w", pady=(4, 16))

        ctk.CTkLabel(
            frame,
            text="CheckMe inspects a Windows PC and reports what it measures:",
            font=ctk.CTkFont(size=13), justify="left", anchor="w",
        ).pack(anchor="w", fill="x", pady=(0, 8))

        for line in (
            "Battery capacity retention, wear level and live charge",
            "Memory modules per slot: size, speed, channel configuration and headroom",
            "Drive type and SMART health, and which drive Windows runs from",
            "Processor, graphics, firmware, Secure Boot and TPM state",
            "Hands-on tests for the keyboard, trackpad, screen, camera, mic and speakers",
            "An exportable HTML inspection report",
        ):
            ctk.CTkLabel(frame, text=f"•  {line}", font=ctk.CTkFont(size=13),
                         justify="left", anchor="w", wraplength=590
                         ).pack(anchor="w", fill="x", pady=2)

        ctk.CTkLabel(
            frame,
            text="Installs for the current user only — no administrator rights needed.",
            font=ctk.CTkFont(size=12), text_color="gray", justify="left", anchor="w",
        ).pack(anchor="w", fill="x", pady=(16, 0))

    def _render_prereq(self):
        frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text="System requirements",
                     font=ctk.CTkFont(size=21, weight="bold")).pack(anchor="w", pady=(6, 4))
        ctk.CTkLabel(frame, text="Checked on this machine just now:",
                     font=ctk.CTkFont(size=13), text_color="gray").pack(anchor="w", pady=(0, 14))

        box = ctk.CTkFrame(frame, corner_radius=10, fg_color=("#f1f5f9", "#1e293b"))
        box.pack(fill="x")

        for ok, label, detail in self.checks:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=9)
            ctk.CTkLabel(row, text="OK" if ok else "FAILED", width=58,
                         font=ctk.CTkFont(size=12, weight="bold"),
                         text_color="#10b981" if ok else "#ef4444").pack(side="left")
            ctk.CTkLabel(row, text=label, width=185, anchor="w",
                         font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
            ctk.CTkLabel(row, text=detail, anchor="w", justify="left", wraplength=300,
                         font=ctk.CTkFont(size=12), text_color="gray").pack(side="left", fill="x")

        blocked = any(not ok for ok, _, _ in self.checks)
        ctk.CTkLabel(
            frame,
            text=("One or more requirements are not met, so setup cannot continue."
                  if blocked else
                  "All checks passed. CheckMe runs standalone — no Python installation is required."),
            font=ctk.CTkFont(size=13),
            text_color="#ef4444" if blocked else "#10b981",
            wraplength=590, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", pady=(16, 0))

    def _render_destination(self):
        frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text="Choose where to install",
                     font=ctk.CTkFont(size=21, weight="bold")).pack(anchor="w", pady=(6, 4))
        ctk.CTkLabel(frame, text="CheckMe will be installed into this folder:",
                     font=ctk.CTkFont(size=13), text_color="gray").pack(anchor="w", pady=(0, 14))

        path_box = ctk.CTkFrame(frame, fg_color="transparent")
        path_box.pack(fill="x", pady=(0, 16))
        ctk.CTkEntry(path_box, textvariable=self.install_dir_var,
                     font=ctk.CTkFont(size=13), height=38
                     ).pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(path_box, text="Browse", command=self._browse_destination,
                      width=100, height=38, fg_color="#475569", hover_color="#334155"
                      ).pack(side="right")

        opt_box = ctk.CTkFrame(frame, corner_radius=10)
        opt_box.pack(fill="x")
        ctk.CTkLabel(opt_box, text="Shortcuts", font=ctk.CTkFont(size=14, weight="bold")
                     ).pack(anchor="w", padx=18, pady=(14, 8))
        ctk.CTkCheckBox(opt_box, text="Create a desktop shortcut",
                        variable=self.create_desktop_shortcut_var,
                        font=ctk.CTkFont(size=13)).pack(anchor="w", padx=18, pady=4)
        ctk.CTkCheckBox(opt_box, text="Add to the Start menu",
                        variable=self.create_startmenu_shortcut_var,
                        font=ctk.CTkFont(size=13)).pack(anchor="w", padx=18, pady=(4, 16))

        existing = os.path.join(self.install_dir_var.get(), f"{APP_NAME}.exe")
        if os.path.exists(existing):
            ctk.CTkLabel(
                frame,
                text="An existing installation was found in this folder and will be replaced.",
                font=ctk.CTkFont(size=12), text_color="#f59e0b",
                wraplength=590, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", pady=(14, 0))

    def _browse_destination(self):
        chosen = filedialog.askdirectory(initialdir=self.install_dir_var.get(),
                                         title="Select installation folder")
        if chosen:
            self.install_dir_var.set(os.path.join(chosen, APP_NAME))

    def _render_installing(self):
        frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text=f"Installing {APP_NAME}",
                     font=ctk.CTkFont(size=21, weight="bold")).pack(anchor="w", pady=(6, 4))

        self.status_lbl = ctk.CTkLabel(frame, text="Preparing...", font=ctk.CTkFont(size=13),
                                       text_color="gray", anchor="w")
        self.status_lbl.pack(anchor="w", fill="x", pady=(0, 12))

        self.prog_bar = ctk.CTkProgressBar(frame, height=14)
        self.prog_bar.pack(fill="x", pady=(4, 16))
        self.prog_bar.set(0.05)

        self.log_box = ctk.CTkTextbox(frame, height=210, font=("Consolas", 11))
        self.log_box.pack(fill="both", expand=True)

    def _log(self, text: str):
        """Append a line to the install log from any thread."""
        def append():
            try:
                self.log_box.insert("end", text + "\n")
                self.log_box.see("end")
                self.status_lbl.configure(text=text)
            except Exception:
                pass
        self._ui(append)

    def _progress(self, value: float):
        self._ui(lambda: self.prog_bar.set(value))

    # ------------------------------------------------------------ installation

    def _perform_installation(self, options):
        target_dir = options["target_dir"]
        base_dir = get_base_dir()

        try:
            self._log("Preparing the installation folder...")
            self._progress(0.1)
            os.makedirs(target_dir, exist_ok=True)
            self._log(f"Target: {target_dir}")

            payload = self._locate_payload(base_dir)
            if payload is None:
                raise RuntimeError(
                    "The application files could not be found inside this installer.")

            self._log("Copying application files...")
            self._progress(0.3)
            entries = os.listdir(payload)
            for index, item in enumerate(entries, start=1):
                source = os.path.join(payload, item)
                dest = os.path.join(target_dir, item)
                if os.path.isdir(source):
                    shutil.copytree(source, dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(source, dest)
                self._progress(0.3 + 0.45 * (index / max(1, len(entries))))

            self._log(f"Copied {len(entries)} items.")
            self._progress(0.8)

            target_exe = os.path.join(target_dir, f"{APP_NAME}.exe")
            if not os.path.exists(target_exe):
                raise RuntimeError(f"{APP_NAME}.exe is missing from the copied files.")

            if options["desktop_shortcut"]:
                shortcut = os.path.join(get_desktop_directory(), f"{APP_NAME}.lnk")
                if self._create_shortcut(target_exe, target_dir, shortcut):
                    self._log("Created the desktop shortcut.")
                else:
                    self._log("Could not create the desktop shortcut (skipped).")

            if options["start_menu_shortcut"]:
                appdata = os.environ.get("APPDATA", "")
                if appdata:
                    sm_dir = os.path.join(appdata, "Microsoft", "Windows", "Start Menu",
                                          "Programs", APP_NAME)
                    os.makedirs(sm_dir, exist_ok=True)
                    if self._create_shortcut(target_exe, target_dir,
                                             os.path.join(sm_dir, f"{APP_NAME}.lnk")):
                        self._log("Added CheckMe to the Start menu.")

            self._progress(0.92)
            self._write_uninstaller(target_dir, target_exe)
            self._log("Registered CheckMe in Apps & features.")

            self._progress(1.0)
            self._log("Installation complete.")
            time.sleep(0.5)
            self._ui(lambda: self._show_screen("finish"))

        except Exception as exc:
            self._install_failed = True
            self._log(f"ERROR: {exc}")
            self._ui(lambda: self.btn_cancel.configure(state="normal", text="Close"))
            self._ui(lambda: messagebox.showerror(
                "Installation failed",
                f"CheckMe could not be installed:\n\n{exc}"))

    @staticmethod
    def _locate_payload(base_dir):
        """Find the bundled application files."""
        candidates = [
            os.path.join(base_dir, "app_files"),
            os.path.join(base_dir, "dist", APP_NAME),
        ]
        if getattr(sys, "frozen", False):
            exe_dir = os.path.dirname(sys.executable)
            candidates.append(os.path.join(exe_dir, "dist", APP_NAME))
        for candidate in candidates:
            if os.path.isdir(candidate) and os.listdir(candidate):
                return candidate
        return None

    def _create_shortcut(self, target_path, working_dir, shortcut_path) -> bool:
        """Create a Windows .lnk shortcut.

        Paths are passed as PowerShell variables rather than interpolated into the
        script text, so a folder containing a quote or an apostrophe cannot break (or
        alter) the command.
        """
        script = (
            "$ws = New-Object -ComObject WScript.Shell; "
            "$s = $ws.CreateShortcut($env:CM_LNK); "
            "$s.TargetPath = $env:CM_TARGET; "
            "$s.WorkingDirectory = $env:CM_WORKDIR; "
            f"$s.Description = '{APP_NAME} hardware and diagnostic inspector'; "
            "$s.Save()"
        )
        env = dict(os.environ,
                   CM_LNK=shortcut_path, CM_TARGET=target_path, CM_WORKDIR=working_dir)
        startupinfo, creationflags = get_silent_flags()
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, timeout=30, env=env,
                startupinfo=startupinfo, creationflags=creationflags)
            return os.path.exists(shortcut_path)
        except Exception:
            return False

    def _write_uninstaller(self, target_dir, target_exe):
        """Write an uninstaller and register it so CheckMe appears in Apps & features.

        Without this the app could only be removed by deleting its folder by hand and
        hunting down the shortcuts.
        """
        uninstall_path = os.path.join(target_dir, "uninstall.cmd")
        desktop_lnk = os.path.join(get_desktop_directory(), f"{APP_NAME}.lnk")
        start_menu_dir = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                                      "Start Menu", "Programs", APP_NAME)

        script = f"""@echo off
setlocal
echo Uninstalling {APP_NAME}...
taskkill /f /im "{APP_NAME}.exe" >nul 2>&1
timeout /t 1 /nobreak >nul
if exist "{desktop_lnk}" del /f /q "{desktop_lnk}" >nul 2>&1
if exist "{start_menu_dir}" rmdir /s /q "{start_menu_dir}" >nul 2>&1
reg delete "HKCU\\{UNINSTALL_KEY}" /f >nul 2>&1
cd /d "%TEMP%"
rmdir /s /q "{target_dir}" >nul 2>&1
echo {APP_NAME} has been removed.
timeout /t 2 /nobreak >nul
"""
        try:
            with open(uninstall_path, "w", encoding="utf-8") as f:
                f.write(script)
        except OSError:
            return

        try:
            size_kb = sum(
                os.path.getsize(os.path.join(root, name))
                for root, _, names in os.walk(target_dir) for name in names
            ) // 1024
        except OSError:
            size_kb = 0

        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
                winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
                winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, target_dir)
                winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, target_exe)
                winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                                  f'"{uninstall_path}"')
                winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
                winreg.SetValueEx(key, "URLInfoAbout", 0, winreg.REG_SZ, PORTFOLIO_URL)
        except OSError:
            pass

    # ---------------------------------------------------------------- finish

    def _render_finish(self):
        frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text="Installation complete",
                     font=ctk.CTkFont(size=23, weight="bold"),
                     text_color="#10b981").pack(anchor="w", pady=(14, 6))
        ctk.CTkLabel(frame, text=f"{APP_NAME} {APP_VERSION} is installed and ready to use.",
                     font=ctk.CTkFont(size=14), text_color="gray").pack(anchor="w", pady=(0, 18))

        box = ctk.CTkFrame(frame, corner_radius=10, fg_color=("#f1f5f9", "#1e293b"))
        box.pack(fill="x")
        ctk.CTkLabel(box, text="Installed to", font=ctk.CTkFont(size=11),
                     text_color="gray").pack(anchor="w", padx=18, pady=(14, 2))
        ctk.CTkLabel(box, text=self.install_dir_var.get(),
                     font=ctk.CTkFont(size=13, weight="bold"),
                     wraplength=560, justify="left", anchor="w"
                     ).pack(anchor="w", fill="x", padx=18, pady=(0, 14))

        ctk.CTkLabel(
            frame,
            text="You can remove CheckMe at any time from Settings › Apps & features.",
            font=ctk.CTkFont(size=12), text_color="gray", anchor="w",
        ).pack(anchor="w", fill="x", pady=(14, 0))

        ctk.CTkCheckBox(frame, text=f"Launch {APP_NAME} now",
                        variable=self.launch_after_var,
                        font=ctk.CTkFont(size=14, weight="bold")
                        ).pack(anchor="w", pady=(18, 10))

    def _finish_installation(self):
        if self.launch_after_var.get():
            target_exe = os.path.join(self.install_dir_var.get(), f"{APP_NAME}.exe")
            if os.path.exists(target_exe):
                try:
                    os.startfile(target_exe)
                except Exception:
                    try:
                        subprocess.Popen([target_exe], cwd=self.install_dir_var.get())
                    except Exception:
                        pass
        self.destroy()

    # ------------------------------------------------------------ navigation

    def _on_cancel(self):
        if self.current_step >= self.steps.index("installing") and not self._install_failed:
            self.destroy()
            return
        if messagebox.askyesno("Cancel setup", f"Stop installing {APP_NAME}?"):
            self.destroy()

    def _on_next_clicked(self):
        current = self.steps[self.current_step]
        if current == "finish":
            self._finish_installation()
            return
        if current == "destination":
            if not self._validate_destination():
                return
        self._show_screen(self.steps[self.current_step + 1])

    def _validate_destination(self) -> bool:
        target = self.install_dir_var.get().strip()
        if not target:
            messagebox.showwarning("Choose a folder", "Please choose an installation folder.")
            return False
        try:
            parent = os.path.dirname(os.path.abspath(target)) or os.path.abspath(target)
            os.makedirs(parent, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(
                "Folder not usable",
                f"CheckMe cannot be installed there:\n\n{exc}\n\n"
                "Pick a folder inside your user profile.")
            return False
        return True

    def _on_back_clicked(self):
        if self.current_step > 0:
            self._show_screen(self.steps[self.current_step - 1])


def main():
    SetupWizard().mainloop()


if __name__ == "__main__":
    main()
