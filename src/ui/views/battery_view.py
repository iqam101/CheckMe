from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    FONT_BODY,
    FONT_CARD_TITLE,
    FONT_LABEL,
    SURFACE_RAISED,
    SURFACE_SUNKEN,
    card,
    field_grid,
    health_color,
    page_body,
    page_header,
    section_label,
)

CHEMISTRY_NAMES = {
    "LION": "Lithium-ion",
    "LI-I": "Lithium-ion",
    "LIP": "Lithium-polymer",
    "NIMH": "Nickel-metal hydride",
    "NICD": "Nickel-cadmium",
    "PBAC": "Lead-acid",
}


def _readable_chemistry(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text or text.upper() in ("N/A", "UNKNOWN"):
        return "Not reported"
    return CHEMISTRY_NAMES.get(text.upper(), text)


class BatteryView(ctk.CTkFrame):
    """Battery health, wear, live charge state and the figures behind the calculation."""

    def __init__(self, master, data: Dict[str, Any], **kwargs):
        super().__init__(master, **kwargs)
        self.data = data
        self._live_widgets = {}
        self._build_ui()

    def update_data(self, data: Dict[str, Any]):
        """Refresh the live values in place - no rebuild, so scroll position is kept."""
        self.data = data
        battery = data.get("battery", {})
        if not battery.get("is_laptop") or not self._live_widgets:
            return

        try:
            charge = battery.get("percent", 0)
            plugged = battery.get("power_plugged")
            charge_color = ACCENT_BLUE if plugged else ACCENT_GREEN

            self._live_widgets["charge_value"].configure(text=f"{charge}%", text_color=charge_color)
            self._live_widgets["charge_bar"].set(min(1.0, max(0.0, charge / 100.0)))
            self._live_widgets["charge_status"].configure(
                text=battery.get("status", ""), text_color=charge_color
            )
            self._live_widgets["charge_detail"].configure(text=self._charge_detail(battery))
            self._live_widgets["remaining"].configure(
                text=f"{battery.get('remaining_capacity_mwh', 0):,} mWh"
            )

            health = battery.get("health_percent")
            if health is not None:
                self._live_widgets["health_value"].configure(
                    text=f"{health}%", text_color=health_color(health)
                )
                self._live_widgets["health_bar"].set(min(1.0, max(0.0, health / 100.0)))
        except Exception:
            pass

    @staticmethod
    def _charge_detail(battery: Dict[str, Any]) -> str:
        parts = [battery.get("rate_text", "")]
        voltage = battery.get("voltage_v")
        if voltage and voltage != "N/A":
            parts.append(f"Terminal voltage {voltage}")
        seconds = battery.get("time_left_sec")
        if seconds and not battery.get("power_plugged"):
            hours, minutes = divmod(int(seconds) // 60, 60)
            parts.append(f"About {hours}h {minutes:02d}m remaining at the current draw")
        return "    ·    ".join(p for p in parts if p)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        page_header(
            self,
            "Battery & power",
            "Capacity retention, wear and live charge state, refreshed every minute",
        )
        body = page_body(self)

        battery = self.data.get("battery", {})

        if not battery.get("is_laptop"):
            desktop_card = card(body, row=0)
            ctk.CTkLabel(
                desktop_card, text="Desktop system",
                font=ctk.CTkFont(size=20, weight="bold"),
            ).pack(anchor="w", padx=22, pady=(22, 6))
            ctk.CTkLabel(
                desktop_card,
                text="No battery is fitted to this machine. It runs on continuous AC power, "
                     "so there is no battery wear to assess.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
                wraplength=680, justify="left",
            ).pack(anchor="w", padx=22, pady=(0, 22))
            return

        health = battery.get("health_percent")
        charge = battery.get("percent", 0)
        plugged = battery.get("power_plugged")
        charge_color = ACCENT_BLUE if plugged else ACCENT_GREEN

        banners = ctk.CTkFrame(body, fg_color="transparent")
        banners.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        banners.grid_columnconfigure((0, 1), weight=1, uniform="battery")

        # --- Health -------------------------------------------------------------
        health_card = ctk.CTkFrame(banners, corner_radius=12, fg_color=SURFACE_RAISED)
        health_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))

        h_top = ctk.CTkFrame(health_card, fg_color="transparent")
        h_top.pack(fill="x", padx=18, pady=(18, 2))
        ctk.CTkLabel(h_top, text="Capacity retained",
                     font=ctk.CTkFont(size=FONT_LABEL), text_color="gray").pack(anchor="w")

        h_value_row = ctk.CTkFrame(health_card, fg_color="transparent")
        h_value_row.pack(fill="x", padx=18)
        self._live_widgets["health_value"] = ctk.CTkLabel(
            h_value_row,
            text=f"{health}%" if health is not None else "Not reported",
            font=ctk.CTkFont(size=30, weight="bold"),
            text_color=health_color(health),
        )
        self._live_widgets["health_value"].pack(side="left")
        ctk.CTkLabel(
            h_value_row, text=f"  {battery.get('health_grade', '')}  ",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=health_color(health), text_color="white", corner_radius=6, height=26,
        ).pack(side="right", pady=(8, 0))

        self._live_widgets["health_bar"] = ctk.CTkProgressBar(health_card, height=10)
        self._live_widgets["health_bar"].pack(fill="x", padx=18, pady=(10, 6))
        self._live_widgets["health_bar"].set((health or 0) / 100.0)

        ctk.CTkLabel(
            health_card, text=battery.get("verdict", ""),
            font=ctk.CTkFont(size=12), text_color="gray",
            wraplength=350, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=18, pady=(2, 18))

        # --- Live charge --------------------------------------------------------
        charge_card = ctk.CTkFrame(banners, corner_radius=12, fg_color=SURFACE_RAISED)
        charge_card.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        c_top = ctk.CTkFrame(charge_card, fg_color="transparent")
        c_top.pack(fill="x", padx=18, pady=(18, 2))
        ctk.CTkLabel(c_top, text="Charge right now",
                     font=ctk.CTkFont(size=FONT_LABEL), text_color="gray").pack(anchor="w")

        c_value_row = ctk.CTkFrame(charge_card, fg_color="transparent")
        c_value_row.pack(fill="x", padx=18)
        self._live_widgets["charge_value"] = ctk.CTkLabel(
            c_value_row, text=f"{charge}%",
            font=ctk.CTkFont(size=30, weight="bold"), text_color=charge_color,
        )
        self._live_widgets["charge_value"].pack(side="left")
        self._live_widgets["charge_status"] = ctk.CTkLabel(
            c_value_row, text=battery.get("status", ""),
            font=ctk.CTkFont(size=12, weight="bold"), text_color=charge_color,
        )
        self._live_widgets["charge_status"].pack(side="right", pady=(10, 0))

        self._live_widgets["charge_bar"] = ctk.CTkProgressBar(charge_card, height=10)
        self._live_widgets["charge_bar"].pack(fill="x", padx=18, pady=(10, 6))
        self._live_widgets["charge_bar"].set(min(1.0, max(0.0, charge / 100.0)))

        self._live_widgets["charge_detail"] = ctk.CTkLabel(
            charge_card, text=self._charge_detail(battery),
            font=ctk.CTkFont(size=12), text_color="gray",
            wraplength=350, justify="left", anchor="w",
        )
        self._live_widgets["charge_detail"].pack(anchor="w", fill="x", padx=18, pady=(2, 18))

        # --- Measured figures ---------------------------------------------------
        section_label(body, "Measured capacity figures", row=1)

        metrics_card = card(body, row=2, pady=(0, 8))
        grid = ctk.CTkFrame(metrics_card, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=14)
        grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="metrics")

        metrics = [
            ("Factory design capacity", f"{battery.get('design_capacity_mwh', 0):,} mWh",
             "What the battery held when new"),
            ("Full charge capacity", f"{battery.get('full_charge_capacity_mwh', 0):,} mWh",
             "The most it can hold today"),
            ("Stored right now", f"{battery.get('remaining_capacity_mwh', 0):,} mWh",
             "Live energy in the cells"),
            ("Wear level",
             f"{battery.get('wear_level_percent')}%" if battery.get("wear_level_percent") is not None
             else "Not reported",
             "Permanent capacity lost to age"),
            ("Charge cycles", f"{battery.get('cycle_count', 0):,}",
             "Full charge/discharge cycles logged"),
            ("Terminal voltage", battery.get("voltage_v", "Not reported"),
             f"{battery.get('voltage_mv', 0):,} mV at the terminals"),
        ]

        for idx, (label, value, caption) in enumerate(metrics):
            tile = ctk.CTkFrame(grid, corner_radius=8, fg_color=SURFACE_SUNKEN)
            tile.grid(row=idx // 3, column=idx % 3, padx=4, pady=4, sticky="nsew")
            ctk.CTkLabel(tile, text=label, font=ctk.CTkFont(size=FONT_LABEL),
                         text_color="gray").pack(anchor="w", padx=14, pady=(10, 2))
            value_lbl = ctk.CTkLabel(tile, text=value,
                                     font=ctk.CTkFont(size=17, weight="bold"))
            value_lbl.pack(anchor="w", padx=14)
            ctk.CTkLabel(tile, text=caption, font=ctk.CTkFont(size=FONT_LABEL),
                         text_color="gray", wraplength=190, justify="left",
                         anchor="w").pack(anchor="w", fill="x", padx=14, pady=(3, 12))
            if label == "Stored right now":
                self._live_widgets["remaining"] = value_lbl

        # --- How the numbers are derived ---------------------------------------
        formula_health = battery.get("formula_health_math", "Not available")
        if formula_health and formula_health != "Not available":
            section_label(body, "How these figures are calculated", row=3)
            formula_card = card(body, row=4, fg_color=SURFACE_SUNKEN, pady=(0, 8))
            for title, formula in (
                ("Health = full charge capacity ÷ design capacity × 100", formula_health),
                ("Wear = (design − full charge) ÷ design × 100",
                 battery.get("formula_wear_math", "Not available")),
            ):
                ctk.CTkLabel(formula_card, text=title, font=ctk.CTkFont(size=FONT_LABEL),
                             text_color="gray").pack(anchor="w", padx=18, pady=(12, 2))
                ctk.CTkLabel(formula_card, text=formula,
                             font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
                             wraplength=700, justify="left",
                             anchor="w").pack(anchor="w", fill="x", padx=18, pady=(0, 6))
            ctk.CTkFrame(formula_card, fg_color="transparent", height=8).pack()

        # --- Identifiers --------------------------------------------------------
        section_label(body, "Battery hardware", row=5)
        id_card = card(body, row=6)
        field_grid(id_card, [
            ("Model", battery.get("battery_name", "Not reported")),
            ("Cell manufacturer", battery.get("manufacturer", "Not reported")),
            ("Chemistry", _readable_chemistry(battery.get("chemistry"))),
        ], columns=3, wraplength=200)
