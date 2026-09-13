import os
import threading
import webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk

from ..hardware.audit_manager import SystemAuditor
from ..hardware.battery_info import get_battery_info
from .report_exporter import generate_html_report
from .views import (
    BatteryView,
    BoardOsView,
    ConnectivityTechView,
    CpuRamView,
    GpuDisplayView,
    OverviewView,
    PerformanceView,
    StorageView,
    SupportView,
    TestsView,
)

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

APP_VERSION = "1.6"

# Live battery metrics are re-read on this interval. Only the battery view's labels are
# updated in place - nothing is rebuilt, so the window never flickers or loses scroll.
BATTERY_REFRESH_SECONDS = 60

NAV_ITEMS = [
    ("overview", "System Overview"),
    ("cpu_ram", "CPU & Memory"),
    ("battery", "Battery & Power"),
    ("storage", "Storage & Drives"),
    ("gpu_dsp", "Graphics & Displays"),
    ("conn_tech", "Wireless & Devices"),
    ("board_os", "Windows & Board"),
    ("perf", "Live Performance"),
    ("tests", "Hardware Tests"),
    ("support", "Support & Drivers"),
]


class CheckMeApp(ctk.CTk):
    """Main application window for the CheckMe hardware inspector."""

    def __init__(self):
        super().__init__()

        self.title(f"CheckMe {APP_VERSION} - System Hardware & Diagnostic Inspector")

        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()

        if screen_h <= 800:
            win_w = min(1080, max(880, screen_w - 50))
            win_h = min(640, max(520, screen_h - 95))
        else:
            win_w = min(1180, max(950, screen_w - 80))
            win_h = min(740, max(620, screen_h - 120))

        self.minsize(880, 560)
        x = max(10, (screen_w - win_w) // 2)
        y = max(10, (screen_h - win_h - 45) // 2)
        self.geometry(f"{win_w}x{win_h}+{x}+{y}")

        self.auditor = SystemAuditor()
        self.data = {}
        self.current_tab = "overview"
        self.views = {}

        self._is_closing = False
        self._scan_in_progress = False
        self._battery_timer_id = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()

        self.content_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.content_frame.grid(row=0, column=1, sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(0, weight=1)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._show_loading()
        self._start_scan()

    # ------------------------------------------------------------------ sidebar

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=232, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        # The spacer row below the nav buttons absorbs extra height so the action
        # buttons stay pinned to the bottom at any window size.
        self.sidebar.grid_rowconfigure(len(NAV_ITEMS) + 2, weight=1)

        logo_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo_frame.grid(row=0, column=0, padx=18, pady=(18, 6), sticky="ew")

        ctk.CTkLabel(
            logo_frame,
            text="CheckMe",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#3b82f6",
        ).pack(anchor="w")

        ctk.CTkLabel(
            logo_frame,
            text=f"Hardware & system auditor · v{APP_VERSION}",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        ).pack(anchor="w")

        self.machine_badge = ctk.CTkLabel(
            self.sidebar,
            text="Scanning system...",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#e2e8f0", "#1e293b"),
            corner_radius=6,
            height=30,
            wraplength=196,
        )
        self.machine_badge.grid(row=1, column=0, padx=16, pady=(10, 14), sticky="ew")

        self.nav_buttons = {}
        for idx, (tab_id, label) in enumerate(NAV_ITEMS):
            btn = ctk.CTkButton(
                self.sidebar,
                text=label,
                anchor="w",
                font=ctk.CTkFont(size=13),
                height=34,
                corner_radius=8,
                fg_color="transparent",
                text_color=("gray15", "gray85"),
                hover_color=("#cbd5e1", "#334155"),
                command=lambda t=tab_id: self.select_tab(t),
            )
            btn.grid(row=2 + idx, column=0, padx=12, pady=2, sticky="ew")
            self.nav_buttons[tab_id] = btn

        bottom_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_frame.grid(row=len(NAV_ITEMS) + 3, column=0, padx=14, pady=(10, 16), sticky="ew")

        self.btn_export = ctk.CTkButton(
            bottom_frame,
            text="Export report",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            height=36,
            command=self._export_report,
        )
        self.btn_export.pack(fill="x", pady=(0, 6))

        self.btn_rescan = ctk.CTkButton(
            bottom_frame,
            text="Re-scan hardware",
            font=ctk.CTkFont(size=12),
            fg_color=("#e2e8f0", "#1e293b"),
            text_color=("black", "white"),
            hover_color=("#cbd5e1", "#334155"),
            height=32,
            command=self._rescan_hardware,
        )
        self.btn_rescan.pack(fill="x")

        self.theme_switch = ctk.CTkSwitch(
            bottom_frame,
            text="Dark mode",
            command=self._toggle_theme,
            font=ctk.CTkFont(size=12),
        )
        self.theme_switch.select()
        self.theme_switch.pack(anchor="w", padx=4, pady=(12, 0))

        creator = ctk.CTkLabel(
            bottom_frame,
            text="Created by Iqam Ifthikar",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        creator.pack(anchor="w", padx=4, pady=(10, 0))

    # ------------------------------------------------------------------ scanning

    def _show_loading(self):
        self._destroy_views()
        for child in self.content_frame.winfo_children():
            child.destroy()

        self.loading_box = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.loading_box.place(relx=0.5, rely=0.5, anchor="center")

        self.loading_bar = ctk.CTkProgressBar(self.loading_box, mode="indeterminate", width=320)
        self.loading_bar.pack(pady=(0, 18))
        self.loading_bar.start()

        ctk.CTkLabel(
            self.loading_box,
            text="Inspecting this machine...",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack()

        ctk.CTkLabel(
            self.loading_box,
            text="Reading BIOS, processor, memory slots, battery health,\n"
                 "drives, graphics, wireless and firmware security.",
            font=ctk.CTkFont(size=13),
            text_color="gray",
            justify="center",
        ).pack(pady=(8, 0))

    def _start_scan(self):
        if self._scan_in_progress:
            return
        self._scan_in_progress = True
        self.btn_rescan.configure(state="disabled")
        self.btn_export.configure(state="disabled")
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        try:
            data = self.auditor.collect_all_data()
        except Exception as exc:  # noqa: BLE001 - surfaced to the user below
            data = {"__error__": str(exc)}
        if not self._is_closing:
            self.after(0, lambda: self._on_scan_completed(data))

    def _destroy_views(self):
        """Tear down existing views so their timers and bindings do not survive a rescan.

        Without this, a rescan left the previous PerformanceView's one-second timer and
        the TestsView's global key binding alive, each attached to a destroyed widget -
        which is what produced repeated flicker and stray errors after re-scanning.
        """
        for view in self.views.values():
            try:
                if hasattr(view, "shutdown"):
                    view.shutdown()
                view.destroy()
            except Exception:
                pass
        self.views = {}

    def _on_scan_completed(self, data):
        self._scan_in_progress = False
        self.btn_rescan.configure(state="normal")

        if "__error__" in data:
            self.machine_badge.configure(text="Scan failed")
            messagebox.showerror(
                "Scan failed",
                f"The hardware scan could not be completed:\n\n{data['__error__']}",
            )
            return

        self.data = data
        self.btn_export.configure(state="normal")

        system = data.get("system", {})
        name = f"{system.get('brand', '')} {system.get('model', '')}".strip() or "Unknown system"
        self.machine_badge.configure(text=name)

        for child in self.content_frame.winfo_children():
            child.destroy()

        self.views = {
            "overview": OverviewView(self.content_frame, self.data),
            "cpu_ram": CpuRamView(self.content_frame, self.data),
            "battery": BatteryView(self.content_frame, self.data),
            "storage": StorageView(self.content_frame, self.data),
            "gpu_dsp": GpuDisplayView(self.content_frame, self.data),
            "conn_tech": ConnectivityTechView(self.content_frame, self.data),
            "board_os": BoardOsView(self.content_frame, self.data),
            "perf": PerformanceView(self.content_frame, self.auditor.perf_monitor),
            "tests": TestsView(self.content_frame),
            "support": SupportView(self.content_frame, self.data),
        }

        self.select_tab(self.current_tab if self.current_tab in self.views else "overview")
        self._schedule_battery_refresh()

    def _rescan_hardware(self):
        if self._scan_in_progress:
            return
        self._cancel_battery_refresh()
        self._show_loading()
        self._start_scan()

    # ------------------------------------------------------- live battery refresh

    def _schedule_battery_refresh(self):
        """Queue the next battery refresh on the Tk event loop.

        Using `after` rather than a sleeping thread means the timer is cancellable and
        cannot outlive the window, and it never stacks up duplicates across rescans.
        """
        self._cancel_battery_refresh()
        if self._is_closing:
            return
        self._battery_timer_id = self.after(BATTERY_REFRESH_SECONDS * 1000, self._refresh_battery)

    def _cancel_battery_refresh(self):
        if self._battery_timer_id is not None:
            try:
                self.after_cancel(self._battery_timer_id)
            except Exception:
                pass
            self._battery_timer_id = None

    def _refresh_battery(self):
        self._battery_timer_id = None
        if self._is_closing or not self.data:
            return

        def worker():
            try:
                fresh = get_battery_info()
            except Exception:
                fresh = None
            if fresh and not self._is_closing:
                self.after(0, lambda: self._apply_battery_refresh(fresh))
            elif not self._is_closing:
                self.after(0, self._schedule_battery_refresh)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_battery_refresh(self, battery):
        if self._is_closing:
            return
        self.data["battery"] = battery
        view = self.views.get("battery")
        if view is not None and hasattr(view, "update_data"):
            try:
                view.update_data(self.data)
            except Exception:
                pass
        self._schedule_battery_refresh()

    # ------------------------------------------------------------------ navigation

    def select_tab(self, tab_id: str):
        if not self.views or tab_id not in self.views:
            return

        self.current_tab = tab_id

        for tid, btn in self.nav_buttons.items():
            if tid == tab_id:
                btn.configure(fg_color=("#3b82f6", "#2563eb"), text_color="white",
                              font=ctk.CTkFont(size=13, weight="bold"))
            else:
                btn.configure(fg_color="transparent", text_color=("gray15", "gray85"),
                              font=ctk.CTkFont(size=13))

        for tid, view in self.views.items():
            if tid == tab_id:
                view.grid(row=0, column=0, sticky="nsew")
                # Deferred: the scrollable frame has no scroll region until Tk has
                # laid it out, so resetting immediately does nothing and the tab
                # opens wherever it was left.
                self.after_idle(lambda v=view: self._reset_view_scroll(v))
            else:
                view.grid_remove()

            # Only the visible performance view polls; the others idle.
            if hasattr(view, "set_active"):
                view.set_active(tid == tab_id)

    def _reset_view_scroll(self, view):
        """Return a view to the top when it is opened."""
        for child in [view] + list(view.winfo_children()):
            canvas = getattr(child, "_parent_canvas", None)
            if canvas is not None:
                try:
                    canvas.yview_moveto(0.0)
                except Exception:
                    pass

    def _toggle_theme(self):
        mode = "Dark" if self.theme_switch.get() == 1 else "Light"
        ctk.set_appearance_mode(mode)

    # ------------------------------------------------------------------ reporting

    def _export_report(self):
        if not self.data:
            messagebox.showwarning("Scan in progress", "Please wait for the hardware scan to finish.")
            return

        system = self.data.get("system", {})
        safe_model = "".join(c if c.isalnum() else "_" for c in str(system.get("model", "System")))
        default_name = f"CheckMe_Report_{safe_model}.html"

        file_path = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("HTML report", "*.html"), ("All files", "*.*")],
            initialfile=default_name,
            title="Save inspection report",
        )
        if not file_path:
            return

        try:
            generate_html_report(self.data, file_path)
        except Exception as exc:  # noqa: BLE001 - reported to the user
            messagebox.showerror("Export failed", f"The report could not be saved:\n\n{exc}")
            return

        if messagebox.askyesno(
            "Report saved",
            f"The report was saved to:\n{file_path}\n\nOpen it in your browser now?",
        ):
            try:
                webbrowser.open(f"file:///{os.path.abspath(file_path).replace(os.sep, '/')}")
            except Exception:
                pass

    # ------------------------------------------------------------------ shutdown

    def _on_close(self):
        """Stop background work before tearing the window down."""
        self._is_closing = True
        self._cancel_battery_refresh()
        self._destroy_views()
        try:
            self.auditor.shutdown()
        except Exception:
            pass
        self.destroy()
