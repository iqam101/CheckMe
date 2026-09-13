from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_GREEN,
    FONT_BODY,
    FONT_CARD_TITLE,
    FONT_LABEL,
    SURFACE_RAISED,
    bullet_list,
    card,
    page_body,
    page_header,
    section_label,
)


class OverviewView(ctk.CTkFrame):
    """Dashboard: overall condition score, findings, and the headline specifications."""

    def __init__(self, master, data: Dict[str, Any], **kwargs):
        super().__init__(master, **kwargs)
        self.data = data
        self._build_ui()

    def update_data(self, data: Dict[str, Any]):
        self.data = data

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        page_header(
            self,
            "System overview",
            "Overall condition, diagnostic findings and headline specifications",
        )
        body = page_body(self)
        body.grid_columnconfigure((0, 1), weight=1, uniform="overview")

        scorecard = self.data.get("scorecard", {})
        system = self.data.get("system", {})
        battery = self.data.get("battery", {})
        memory = self.data.get("memory", {})
        cpu = self.data.get("cpu", {})
        storage = self.data.get("storage", {})
        gpu = self.data.get("gpu", {})
        display = self.data.get("display", {})
        board = self.data.get("board", {})

        # --- Score banner -------------------------------------------------------
        hero = card(body, row=0, columnspan=2, fg_color=SURFACE_RAISED, pady=(0, 14))

        hero_top = ctk.CTkFrame(hero, fg_color="transparent")
        hero_top.pack(fill="x", padx=22, pady=(18, 4))

        ctk.CTkLabel(
            hero_top,
            text=f"{scorecard.get('score', 0)}",
            font=ctk.CTkFont(size=40, weight="bold"),
            text_color=scorecard.get("badge_color", ACCENT_GREEN),
        ).pack(side="left")
        ctk.CTkLabel(
            hero_top,
            text=" / 100",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="gray",
        ).pack(side="left", pady=(12, 0))
        ctk.CTkLabel(
            hero_top,
            text=f"  {scorecard.get('badge', 'Not scored')}  ",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=scorecard.get("badge_color", ACCENT_GREEN),
            text_color="white",
            corner_radius=8,
            height=30,
        ).pack(side="left", padx=18)

        ctk.CTkLabel(
            hero,
            text=scorecard.get("summary", ""),
            font=ctk.CTkFont(size=FONT_BODY),
            wraplength=760,
            justify="left",
            anchor="w",
        ).pack(anchor="w", fill="x", padx=22, pady=(4, 18))

        # --- Findings -----------------------------------------------------------
        findings = ctk.CTkFrame(body, fg_color="transparent")
        findings.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        findings.grid_columnconfigure((0, 1), weight=1, uniform="findings")

        strengths_box = ctk.CTkFrame(findings, corner_radius=12, fg_color=("#ecfdf5", "#064e3b"))
        strengths_box.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        ctk.CTkLabel(
            strengths_box,
            text="What checked out",
            font=ctk.CTkFont(size=FONT_CARD_TITLE, weight="bold"),
            text_color=("#047857", "#34d399"),
        ).pack(anchor="w", padx=18, pady=(14, 8))
        bullet_list(strengths_box, scorecard.get("strengths", []),
                    "No positive findings recorded.", wraplength=340)
        ctk.CTkFrame(strengths_box, fg_color="transparent", height=10).pack()

        warnings_box = ctk.CTkFrame(findings, corner_radius=12, fg_color=("#fffbeb", "#78350f"))
        warnings_box.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        ctk.CTkLabel(
            warnings_box,
            text="Points to check",
            font=ctk.CTkFont(size=FONT_CARD_TITLE, weight="bold"),
            text_color=("#b45309", "#fcd34d"),
        ).pack(anchor="w", padx=18, pady=(14, 8))
        bullet_list(warnings_box, scorecard.get("warnings", []),
                    "No problems were found on this machine.", wraplength=340)
        ctk.CTkFrame(warnings_box, fg_color="transparent", height=10).pack()

        # --- Headline specifications -------------------------------------------
        section_label(body, "At a glance", row=2, columnspan=2)

        disk_summary = self._disk_summary(storage)
        display_summary = self._display_summary(display)
        battery_main, battery_sub = self._battery_summary(battery)

        cards = [
            ("Machine",
             f"{system.get('brand', '')} {system.get('model', '')}".strip() or "Not reported",
             f"Serial: {system.get('serial_number', 'Not reported')}    ·    "
             f"SKU: {system.get('system_sku', 'Not reported')}"),

            ("Processor",
             cpu.get("name", "Not reported"),
             f"{cpu.get('cores_physical', 0)} cores / {cpu.get('threads_logical', 0)} threads"
             + (f"    ·    Base {cpu.get('base_clock_mhz')} MHz" if cpu.get("base_clock_mhz") else "")),

            ("Memory",
             f"{memory.get('installed_gb', memory.get('total_gb', 0))} GB {memory.get('primary_type', '')}"
             f" @ {memory.get('primary_speed', 'unknown speed')}",
             f"{memory.get('used_slots', 0)} of {memory.get('total_slots', 0)} slots used"
             f"    ·    {memory.get('channel_mode', 'Not reported')}"),

            ("Battery", battery_main, battery_sub),

            ("Storage",
             f"{storage.get('total_storage_str', 'Not reported')} total",
             disk_summary),

            ("Graphics",
             gpu.get("primary_gpu", "Not reported"),
             display_summary),

            ("Motherboard & BIOS",
             f"{board.get('board_manufacturer', '')} {board.get('board_product', '')}".strip()
             or "Not reported",
             f"BIOS {system.get('bios_version', 'unknown')}"
             f"    ·    {system.get('bios_type', 'Unknown')} firmware"),

            ("Windows",
             f"{system.get('os_name', 'Windows')} (build {system.get('os_build', '?')})",
             system.get("activation_status", "Not reported")),
        ]

        for idx, (title, main_value, sub_value) in enumerate(cards):
            tile = card(body, row=3 + (idx // 2), column=idx % 2,
                        padx=(0, 7) if idx % 2 == 0 else (7, 0), pady=(0, 12))

            ctk.CTkLabel(
                tile, text=title.upper(), font=ctk.CTkFont(size=FONT_LABEL, weight="bold"),
                text_color="gray",
            ).pack(anchor="w", padx=18, pady=(14, 4))

            ctk.CTkLabel(
                tile, text=main_value, font=ctk.CTkFont(size=FONT_CARD_TITLE, weight="bold"),
                wraplength=330, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=18)

            ctk.CTkLabel(
                tile, text=sub_value, font=ctk.CTkFont(size=12), text_color="gray",
                wraplength=330, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=18, pady=(6, 16))

    @staticmethod
    def _disk_summary(storage: Dict[str, Any]) -> str:
        disks = storage.get("physical_disks", [])
        if not disks:
            return "No drives reported"
        kinds = []
        for disk in disks:
            kind = disk.get("media_type", "Drive")
            if kind not in kinds:
                kinds.append(kind)
        count = f"{len(disks)} drive" + ("s" if len(disks) != 1 else "")
        return f"{count}    ·    Windows on {storage.get('system_drive_type', 'unknown media')}"

    @staticmethod
    def _display_summary(display: Dict[str, Any]) -> str:
        count = display.get("display_count", 0)
        if not count:
            return "No display reported"
        primary = f"{display.get('primary_resolution')} @ {display.get('primary_refresh_rate')}"
        if count > 1:
            return f"{primary}    ·    {count} displays connected"
        return primary

    @staticmethod
    def _battery_summary(battery: Dict[str, Any]):
        if not battery.get("is_laptop"):
            return "Desktop (AC power)", "No battery fitted"

        health = battery.get("health_percent")
        if health is None:
            main = "Health not reported"
        else:
            main = f"{health}% health ({battery.get('wear_level_percent')}% wear)"
        sub = f"Charge now: {battery.get('percent', 0)}%    ·    {battery.get('status', '')}"
        return main, sub
