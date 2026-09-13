from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_AMBER,
    ACCENT_GREEN,
    FONT_BODY,
    FONT_LABEL,
    SURFACE_SUNKEN,
    card,
    field_grid,
    page_body,
    page_header,
    section_label,
)


class BoardOsView(ctk.CTkFrame):
    """Windows identity and licensing, motherboard, firmware and board connectors."""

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
            "Windows & motherboard",
            "Licensing, firmware security, mainboard identity and physical connectors",
        )
        body = page_body(self)

        system = self.data.get("system", {})
        board = self.data.get("board", {})

        # --- Windows ------------------------------------------------------------
        section_label(body, "Operating system & licence", row=0, pady=(0, 8))

        os_card = card(body, row=1, pady=(0, 8))
        activation = system.get("activation_status", "Not reported")
        activation_color = ACCENT_GREEN if activation.startswith("Activated") else ACCENT_AMBER

        head = ctk.CTkFrame(os_card, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            head,
            text=f"{system.get('os_name', 'Windows')}  ·  build {system.get('os_build', '?')}",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            head, text=activation, font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
            text_color=activation_color, wraplength=340, justify="right",
        ).pack(side="right")

        field_grid(os_card, [
            ("Version", system.get("os_version", "Not reported")),
            ("Architecture",
             f"{system.get('os_arch', '')} · {system.get('system_type', '')}".strip(" ·")),
            ("Windows product ID", system.get("product_id", "Not reported")),
            ("Device ID", system.get("device_id", "Not reported")),
            ("Installed on", system.get("install_date", "Not reported")),
            ("Display scaling", system.get("system_dpi", "Not reported")),
            ("Page file", system.get("page_file", "Not reported")),
            ("Machine serial / service tag", system.get("serial_number", "Not reported")),
        ], columns=2, wraplength=340)

        # --- Firmware -----------------------------------------------------------
        section_label(body, "Firmware & security", row=2)

        fw_card = card(body, row=3, pady=(0, 8))
        technical = self.data.get("technical", {})
        secure_boot = system.get("secure_boot", technical.get("secure_boot", "Not reported"))

        field_grid(fw_card, [
            ("BIOS vendor", system.get("bios_vendor", "Not reported")),
            ("BIOS version", system.get("bios_version", "Not reported")),
            ("BIOS release date", system.get("bios_date", "Not reported")),
            ("Firmware mode", system.get("bios_type", "Not reported")),
            ("Secure Boot", secure_boot),
            ("TPM", technical.get("tpm_status", "Not reported")),
            ("SMBIOS version", system.get("smbios_version", "Not reported")),
            ("Last firmware POST time", system.get("bios_post_time", "Not reported")),
        ], columns=2, wraplength=340)

        # --- Mainboard ----------------------------------------------------------
        section_label(body, "Mainboard", row=4)

        board_card = card(body, row=5, pady=(0, 8))
        field_grid(board_card, [
            ("Manufacturer", board.get("board_manufacturer", "Not reported")),
            ("Model", board.get("board_product", "Not reported")),
            ("Board revision", board.get("board_version", "Not reported")),
            ("Board serial", board.get("board_serial", "Not reported")),
            ("Chipset / host bridge", board.get("chipset", "Not reported")),
            ("I/O controller", board.get("southbridge", "Not reported")),
            ("CPU microcode revision", board.get("cpu_microcode", "Not reported")),
            ("System SKU", system.get("system_sku", "Not reported")),
        ], columns=2, wraplength=340)

        # --- Connectors ---------------------------------------------------------
        ports = board.get("external_ports", [])
        slots = board.get("expansion_slots", [])

        section_label(body, f"External ports ({len(ports)} reported by firmware)", row=6)
        ports_card = card(body, row=7, fg_color=SURFACE_SUNKEN, pady=(0, 8))
        if ports:
            wrap = ctk.CTkFrame(ports_card, fg_color="transparent")
            wrap.pack(fill="x", padx=14, pady=12)
            wrap.grid_columnconfigure((0, 1, 2), weight=1, uniform="ports")
            for idx, port in enumerate(ports):
                tile = ctk.CTkFrame(wrap, corner_radius=6, fg_color=("#ffffff", "#0f172a"))
                tile.grid(row=idx // 3, column=idx % 3, padx=4, pady=4, sticky="nsew")
                ctk.CTkLabel(tile, text=port.get("designation", ""),
                             font=ctk.CTkFont(size=FONT_BODY, weight="bold")
                             ).pack(anchor="w", padx=12, pady=(8, 1))
                ctk.CTkLabel(tile, text=port.get("description", ""),
                             font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
                             wraplength=190, justify="left", anchor="w"
                             ).pack(anchor="w", fill="x", padx=12, pady=(0, 8))
        else:
            ctk.CTkLabel(
                ports_card,
                text="This firmware does not publish a port list.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=16)

        section_label(body, f"Internal connectors & expansion slots ({len(slots)})", row=8)
        slots_card = card(body, row=9, fg_color=SURFACE_SUNKEN)
        if slots:
            for slot in slots:
                row = ctk.CTkFrame(slots_card, fg_color="transparent")
                row.pack(fill="x", padx=18, pady=5)
                ctk.CTkLabel(
                    row,
                    text=f"{slot.get('designation')}  —  {slot.get('description')}",
                    font=ctk.CTkFont(size=FONT_BODY),
                    wraplength=520, justify="left", anchor="w",
                ).pack(side="left")
                available = slot.get("is_available")
                ctk.CTkLabel(
                    row, text=f"  {slot.get('status')}  ",
                    font=ctk.CTkFont(size=FONT_LABEL, weight="bold"),
                    fg_color=("#dcfce7", "#14532d") if available else ("#e2e8f0", "#334155"),
                    text_color=("#15803d", "#4ade80") if available else ("#475569", "#cbd5e1"),
                    corner_radius=4, height=24,
                ).pack(side="right")
            ctk.CTkFrame(slots_card, fg_color="transparent", height=8).pack()
        else:
            ctk.CTkLabel(
                slots_card,
                text="This firmware does not publish internal connector details.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=16)
