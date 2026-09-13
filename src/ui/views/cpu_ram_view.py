from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    FONT_BODY,
    FONT_CARD_TITLE,
    FONT_LABEL,
    SURFACE_SUNKEN,
    card,
    card_heading,
    field_grid,
    page_body,
    page_header,
    section_label,
)


class CpuRamView(ctk.CTkFrame):
    """Processor architecture and the physically installed memory modules."""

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
            "Processor & memory",
            "Core counts, clocks, cache hierarchy and per-slot memory modules",
        )
        body = page_body(self)

        cpu = self.data.get("cpu", {})
        memory = self.data.get("memory", {})

        # --- Processor ----------------------------------------------------------
        section_label(body, "Processor", row=0, pady=(0, 8))

        cpu_card = card(body, row=1, pady=(0, 8))
        card_heading(
            cpu_card,
            cpu.get("full_specification", cpu.get("name", "Not reported")),
            cpu.get("architecture", ""),
            ACCENT_BLUE,
        )

        field_grid(cpu_card, [
            ("Vendor", cpu.get("vendor", "Not reported")),
            ("Cores / threads",
             f"{cpu.get('cores_physical', 0)} cores, {cpu.get('threads_logical', 0)} threads"),
            ("Base clock",
             f"{cpu.get('base_clock_mhz')} MHz" if cpu.get("base_clock_mhz") else "Not reported"),
            ("Current clock",
             f"{cpu.get('current_clock_mhz')} MHz" if cpu.get("current_clock_mhz") else "Not reported"),
            ("Family / model",
             f"Family {cpu.get('family', '?')}, model {cpu.get('model', '?')}"),
            ("Stepping", cpu.get("stepping", "Not reported")),
            ("Socket", cpu.get("socket") or "Soldered / not reported"),
            ("Hardware virtualisation", cpu.get("virtualization", "Not reported")),
        ], columns=4, wraplength=170)

        # Instruction sets.
        inst_box = ctk.CTkFrame(cpu_card, corner_radius=8, fg_color=SURFACE_SUNKEN)
        inst_box.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(
            inst_box, text="Instruction set extensions confirmed by the CPU",
            font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
        ).pack(anchor="w", padx=14, pady=(9, 2))
        ctk.CTkLabel(
            inst_box, text=cpu.get("instructions", "Not reported"),
            font=ctk.CTkFont(size=FONT_BODY, weight="bold"), text_color=ACCENT_GREEN,
            wraplength=700, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=14, pady=(0, 10))

        # Cache hierarchy.
        cache_box = ctk.CTkFrame(cpu_card, corner_radius=8, fg_color=SURFACE_SUNKEN)
        cache_box.pack(fill="x", padx=18, pady=(0, 16))
        ctk.CTkLabel(
            cache_box, text="Cache hierarchy (totalled across all cores)",
            font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
        ).pack(anchor="w", padx=14, pady=(9, 4))

        cache_row = ctk.CTkFrame(cache_box, fg_color="transparent")
        cache_row.pack(fill="x", padx=14, pady=(0, 10))
        for label, value in (
            ("L1", cpu.get("l1_cache_str") or "Not reported"),
            ("L2", cpu.get("l2_cache_str") or "Not reported"),
            ("L3", cpu.get("l3_cache_str") or "Not reported"),
        ):
            item = ctk.CTkFrame(cache_row, fg_color="transparent")
            item.pack(side="left", expand=True, fill="x")
            ctk.CTkLabel(item, text=label, font=ctk.CTkFont(size=FONT_LABEL),
                         text_color="gray").pack(anchor="w")
            ctk.CTkLabel(item, text=value,
                         font=ctk.CTkFont(size=FONT_BODY, weight="bold")).pack(anchor="w")

        # --- Memory summary -----------------------------------------------------
        section_label(body, "Memory", row=2)

        mem_card = card(body, row=3, pady=(0, 8))
        installed = memory.get("installed_gb", memory.get("total_gb", 0))
        card_heading(
            mem_card,
            f"{installed} GB {memory.get('primary_type', '')} · {memory.get('channel_mode', '')}".strip(),
            f"Running at {memory.get('primary_speed', 'unknown speed')}",
            ACCENT_GREEN,
        )

        max_supported = memory.get("max_capacity_gb")
        field_grid(mem_card, [
            ("Installed capacity", f"{installed} GB"),
            ("Available to Windows", f"{memory.get('total_gb', 0)} GB"),
            ("In use now",
             f"{memory.get('used_gb', 0)} GB ({memory.get('percent_used', 0)}%)"),
            ("Free right now", f"{memory.get('available_gb', 0)} GB"),
            ("Slots used",
             f"{memory.get('used_slots', 0)} of {memory.get('total_slots', 0)}"),
            ("Board maximum",
             f"{max_supported} GB" if max_supported else "Not reported"),
        ], columns=3, wraplength=200)

        advice = memory.get("upgrade_advice")
        if advice:
            advice_box = ctk.CTkFrame(mem_card, corner_radius=8, fg_color=SURFACE_SUNKEN)
            advice_box.pack(fill="x", padx=18, pady=(0, 16))
            ctk.CTkLabel(
                advice_box, text="Expansion", font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
            ).pack(anchor="w", padx=14, pady=(9, 2))
            ctk.CTkLabel(
                advice_box, text=advice, font=ctk.CTkFont(size=FONT_BODY),
                wraplength=700, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=14, pady=(0, 10))

        # --- Installed modules --------------------------------------------------
        section_label(body, "Installed memory modules", row=4)

        slots = memory.get("slots", [])
        if not slots:
            empty = card(body, row=5, fg_color=SURFACE_SUNKEN)
            ctk.CTkLabel(
                empty,
                text="This machine's firmware does not report individual memory modules. "
                     "That is common where memory is soldered to the mainboard.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
                wraplength=700, justify="left",
            ).pack(anchor="w", padx=18, pady=18)
            return

        for idx, slot in enumerate(slots):
            slot_card = card(body, row=5 + idx, fg_color=SURFACE_SUNKEN, pady=(0, 8))

            rated = slot.get("speed_mhz", 0)
            running = slot.get("configured_speed_mhz", rated)
            if rated and running and rated != running:
                speed_text = f"Rated {rated} MT/s, running at {running} MT/s"
                speed_color = "#f59e0b"
            elif running:
                speed_text = f"{running} MT/s"
                speed_color = ACCENT_BLUE
            else:
                speed_text = "Speed not reported"
                speed_color = "gray"

            card_heading(
                slot_card,
                f"{slot.get('slot_name')} — {slot.get('capacity_gb')} GB {slot.get('type')}",
                speed_text,
                speed_color,
            )

            field_grid(slot_card, [
                ("Manufacturer", slot.get("manufacturer", "Not reported")),
                ("Part number", slot.get("part_number", "Not reported")),
                ("Serial number", slot.get("serial_number", "Not reported")),
                ("Form factor", slot.get("form_factor", "Not reported")),
                ("Memory channel", slot.get("channel", "Not reported")),
                ("Bank label", slot.get("bank_label", "Not reported")),
            ], columns=3, wraplength=200)
