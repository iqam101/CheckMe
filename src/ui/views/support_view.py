import webbrowser
from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_GREEN,
    FONT_BODY,
    FONT_LABEL,
    SURFACE_RAISED,
    SURFACE_SUNKEN,
    card,
    field_grid,
    page_body,
    page_header,
    section_label,
)


class SupportView(ctk.CTkFrame):
    """Machine identity and a direct link to the manufacturer's own support pages.

    This replaces the previous "Online Specs" tab, which shipped a five-model lookup
    table and, for every other machine, displayed an invented "factory baseline" spec
    sheet. Manufacturer specifications cannot be verified from the running machine, so
    the app now points at the vendor's own page rather than restating it.
    """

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
            "Support & drivers",
            "This machine's identity, and where to get its drivers and manuals",
        )
        body = page_body(self)

        system = self.data.get("system", {})
        support = self.data.get("online_specs", {})

        brand = support.get("brand") or system.get("brand", "Unknown")
        model = support.get("model") or system.get("model", "Unknown")

        # --- Identity -----------------------------------------------------------
        id_card = card(body, row=0, fg_color=SURFACE_RAISED, pady=(0, 14))

        head = ctk.CTkFrame(id_card, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(18, 4))
        ctk.CTkLabel(
            head, text=f"{brand} {model}".strip(),
            font=ctk.CTkFont(size=20, weight="bold"),
            wraplength=460, justify="left", anchor="w",
        ).pack(side="left")

        online = support.get("is_online", False)
        ctk.CTkLabel(
            head,
            text="  Online  " if online else "  Offline  ",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=("#dcfce7", "#064e3b") if online else ("#e2e8f0", "#334155"),
            text_color=("#15803d", "#34d399") if online else "gray",
            corner_radius=6, height=26,
        ).pack(side="right")

        ctk.CTkLabel(
            id_card,
            text="These identifiers come from this machine's own firmware and are what the "
                 "manufacturer needs to match it to the right drivers.",
            font=ctk.CTkFont(size=12), text_color="gray",
            wraplength=720, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=20, pady=(0, 4))

        field_grid(id_card, [
            ("Manufacturer", system.get("brand", "Not reported")),
            ("Model", system.get("model", "Not reported")),
            ("Serial number / service tag", system.get("serial_number", "Not reported")),
            ("System SKU", system.get("system_sku", "Not reported")),
            ("BIOS version", system.get("bios_version", "Not reported")),
            ("Mainboard", self.data.get("board", {}).get("board_product", "Not reported")),
        ], columns=3, wraplength=210)

        # --- Support link -------------------------------------------------------
        section_label(body, "Manufacturer support", row=1)

        link_card = card(body, row=2, pady=(0, 14))
        support_url = support.get("official_support_url", "")

        ctk.CTkLabel(
            link_card,
            text="Drivers, BIOS updates, manuals and warranty status",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(18, 4))

        ctk.CTkLabel(
            link_card,
            text=support.get(
                "note",
                "Specifications published by the manufacturer live on their own support site.",
            ),
            font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            wraplength=700, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=20, pady=(0, 12))

        if support_url:
            ctk.CTkButton(
                link_card,
                text=f"Open {brand} support page",
                font=ctk.CTkFont(size=13, weight="bold"),
                fg_color="#2563eb", hover_color="#1d4ed8",
                height=38, width=260,
                command=lambda: webbrowser.open_new_tab(support_url),
            ).pack(anchor="w", padx=20, pady=(0, 8))

            ctk.CTkLabel(
                link_card, text=support_url,
                font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
                wraplength=700, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=20, pady=(0, 18))

            if not online:
                ctk.CTkLabel(
                    link_card,
                    text="This machine currently has no internet connection - the link will "
                         "open once it is back online.",
                    font=ctk.CTkFont(size=12), text_color="#f59e0b",
                    wraplength=700, justify="left", anchor="w",
                ).pack(anchor="w", fill="x", padx=20, pady=(0, 18))

        # --- Scope note ---------------------------------------------------------
        section_label(body, "What CheckMe reports", row=3)

        note_card = card(body, row=4, fg_color=SURFACE_SUNKEN)
        for line in (
            "Every value in the other tabs is read from this machine's firmware, registry "
            "and drivers at scan time.",
            "Where Windows does not expose a value, CheckMe says \"Not reported\" rather than "
            "showing an estimate - an estimated reading is indistinguishable from a real fault.",
            "Processor die temperature and fan RPM are not available to ordinary applications "
            "on Windows, so they are only shown when the firmware genuinely publishes them.",
        ):
            ctk.CTkLabel(
                note_card, text=f"•  {line}", font=ctk.CTkFont(size=FONT_BODY),
                text_color="gray", wraplength=720, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=20, pady=4)
        ctk.CTkFrame(note_card, fg_color="transparent", height=10).pack()
