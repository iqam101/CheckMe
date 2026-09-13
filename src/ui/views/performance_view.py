import customtkinter as ctk

from ...hardware.performance import PerformanceMonitor

POLL_INTERVAL_MS = 1000


class PerformanceView(ctk.CTkFrame):
    """Live resource meters: CPU, memory, disk and network throughput, uptime."""

    def __init__(self, master, perf_monitor: PerformanceMonitor, **kwargs):
        super().__init__(master, **kwargs)
        self.perf = perf_monitor
        self._is_active = False
        self._timer_id = None
        self._build_ui()
        self._poll_metrics()

    def set_active(self, active: bool):
        self._is_active = active

    def shutdown(self):
        """Cancel the polling timer so it cannot fire against a destroyed widget."""
        if self._timer_id is not None:
            try:
                self.after_cancel(self._timer_id)
            except Exception:
                pass
            self._timer_id = None

    def destroy(self):
        self.shutdown()
        super().destroy()

    def _metric_tile(self, parent, label, initial, column, accent=None):
        tile = ctk.CTkFrame(parent, corner_radius=8, fg_color=("#f8fafc", "#1e293b"))
        tile.grid(row=0, column=column, padx=4, sticky="nsew")
        ctk.CTkLabel(
            tile, text=label, font=ctk.CTkFont(size=11), text_color="gray"
        ).pack(anchor="w", padx=12, pady=(10, 2))
        value = ctk.CTkLabel(
            tile, text=initial, font=ctk.CTkFont(size=17, weight="bold"), text_color=accent
        )
        value.pack(anchor="w", padx=12, pady=(0, 10))
        return value

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        ctk.CTkLabel(
            header, text="Live performance", font=ctk.CTkFont(size=22, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Resource meters sampled once per second while this tab is open",
            font=ctk.CTkFont(size=13),
            text_color="gray",
        ).pack(anchor="w", pady=(2, 0))

        container = ctk.CTkScrollableFrame(self, fg_color="transparent")
        container.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 20))
        container.grid_columnconfigure((0, 1), weight=1, uniform="perf")

        # --- CPU ---------------------------------------------------------------
        cpu_card = ctk.CTkFrame(container, corner_radius=12)
        cpu_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 12))

        cpu_top = ctk.CTkFrame(cpu_card, fg_color="transparent")
        cpu_top.pack(fill="x", padx=18, pady=(14, 2))
        ctk.CTkLabel(cpu_top, text="Processor", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        self.cpu_freq_lbl = ctk.CTkLabel(
            cpu_top,
            text="-- MHz",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="gray",
        )
        self.cpu_freq_lbl.pack(side="right")

        self.cpu_val_lbl = ctk.CTkLabel(
            cpu_card, text="0%", font=ctk.CTkFont(size=34, weight="bold"), text_color="#3b82f6"
        )
        self.cpu_val_lbl.pack(anchor="w", padx=18)

        self.cpu_bar = ctk.CTkProgressBar(cpu_card, height=12)
        self.cpu_bar.pack(fill="x", padx=18, pady=(6, 18))
        self.cpu_bar.set(0)

        # --- Memory ------------------------------------------------------------
        ram_card = ctk.CTkFrame(container, corner_radius=12)
        ram_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 12))

        ram_top = ctk.CTkFrame(ram_card, fg_color="transparent")
        ram_top.pack(fill="x", padx=18, pady=(14, 2))
        ctk.CTkLabel(ram_top, text="Memory", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        self.ram_detail_lbl = ctk.CTkLabel(
            ram_top, text="-- / -- GB", font=ctk.CTkFont(size=12, weight="bold"), text_color="gray"
        )
        self.ram_detail_lbl.pack(side="right")

        self.ram_val_lbl = ctk.CTkLabel(
            ram_card, text="0%", font=ctk.CTkFont(size=34, weight="bold"), text_color="#10b981"
        )
        self.ram_val_lbl.pack(anchor="w", padx=18)

        self.ram_bar = ctk.CTkProgressBar(ram_card, height=12)
        self.ram_bar.pack(fill="x", padx=18, pady=(6, 18))
        self.ram_bar.set(0)

        # --- Throughput --------------------------------------------------------
        io_card = ctk.CTkFrame(container, corner_radius=12)
        io_card.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(
            io_card, text="Disk and network throughput", font=ctk.CTkFont(size=15, weight="bold")
        ).pack(anchor="w", padx=18, pady=(14, 8))

        io_grid = ctk.CTkFrame(io_card, fg_color="transparent")
        io_grid.pack(fill="x", padx=14, pady=(0, 16))
        io_grid.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="io")

        self.disk_r_lbl = self._metric_tile(io_grid, "Disk read", "0.0 MB/s", 0)
        self.disk_w_lbl = self._metric_tile(io_grid, "Disk write", "0.0 MB/s", 1)
        self.net_rx_lbl = self._metric_tile(io_grid, "Network download", "0.0 KB/s", 2)
        self.net_tx_lbl = self._metric_tile(io_grid, "Network upload", "0.0 KB/s", 3)

        # --- System ------------------------------------------------------------
        sys_card = ctk.CTkFrame(container, corner_radius=12)
        sys_card.grid(row=2, column=0, columnspan=2, sticky="ew")
        ctk.CTkLabel(
            sys_card, text="System activity", font=ctk.CTkFont(size=15, weight="bold")
        ).pack(anchor="w", padx=18, pady=(14, 8))

        sys_grid = ctk.CTkFrame(sys_card, fg_color="transparent")
        sys_grid.pack(fill="x", padx=14, pady=(0, 16))
        sys_grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="sys")

        self.uptime_lbl = self._metric_tile(sys_grid, "Uptime since last boot", "--", 0, "#f59e0b")
        self.proc_lbl = self._metric_tile(sys_grid, "Running processes", "--", 1)
        self.thread_lbl = self._metric_tile(sys_grid, "Active threads", "--", 2)

        ctk.CTkLabel(
            container,
            text="Note: Windows does not expose processor die temperature to applications "
                 "without a kernel driver, so CheckMe does not display a CPU temperature here.",
            font=ctk.CTkFont(size=11),
            text_color="gray",
            wraplength=760,
            justify="left",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def _poll_metrics(self):
        """Timer callback refreshing the meters while this tab is visible."""
        if self._is_active:
            try:
                m = self.perf.sample()

                cpu = m.get("cpu_percent", 0.0)
                self.cpu_val_lbl.configure(text=f"{cpu:.0f}%")
                self.cpu_bar.set(min(1.0, max(0.0, cpu / 100.0)))
                freq = m.get("cpu_freq_mhz", 0)
                self.cpu_freq_lbl.configure(text=f"{freq:,} MHz" if freq else "Clock not reported")

                ram = m.get("ram_percent", 0.0)
                self.ram_val_lbl.configure(text=f"{ram:.0f}%")
                self.ram_bar.set(min(1.0, max(0.0, ram / 100.0)))
                self.ram_detail_lbl.configure(
                    text=f"{m.get('ram_used_gb', 0)} / {m.get('ram_total_gb', 0)} GB"
                )

                self.disk_r_lbl.configure(text=f"{m.get('disk_read_mb_s', 0)} MB/s")
                self.disk_w_lbl.configure(text=f"{m.get('disk_write_mb_s', 0)} MB/s")
                self.net_rx_lbl.configure(text=f"{m.get('net_rx_kb_s', 0)} KB/s")
                self.net_tx_lbl.configure(text=f"{m.get('net_tx_kb_s', 0)} KB/s")

                self.uptime_lbl.configure(text=m.get("uptime_str", "--"))
                self.proc_lbl.configure(text=f"{m.get('process_count', 0):,}")
                threads = m.get("thread_count", 0)
                self.thread_lbl.configure(text=f"{threads:,}" if threads else "Not reported")
            except Exception:
                pass

        try:
            self._timer_id = self.after(POLL_INTERVAL_MS, self._poll_metrics)
        except Exception:
            self._timer_id = None
