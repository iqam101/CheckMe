from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_AMBER,
    FONT_BODY,
    FONT_LABEL,
    SURFACE_SUNKEN,
    card,
    card_heading,
    field_grid,
    page_body,
    page_header,
    section_label,
)


class GpuDisplayView(ctk.CTkFrame):
    """Graphics adapters with their real VRAM and drivers, plus attached displays."""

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
            "Graphics & displays",
            "Graphics adapters, video memory, driver versions and connected screens",
        )
        body = page_body(self)

        gpu_info = self.data.get("gpu", {})
        display_info = self.data.get("display", {})
        gpus = gpu_info.get("gpus", [])
        displays = display_info.get("displays", [])

        section_label(body, "Graphics adapters", row=0, pady=(0, 8))
        row_index = 1

        if not gpus:
            empty = card(body, row=row_index, fg_color=SURFACE_SUNKEN)
            ctk.CTkLabel(
                empty, text="No graphics adapter was reported by Windows.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=18)
            row_index += 1

        for gpu in gpus:
            gpu_card = card(body, row=row_index, pady=(0, 8))
            row_index += 1

            if gpu.get("is_dedicated"):
                badge_color = ACCENT_AMBER
            elif gpu.get("is_virtual"):
                badge_color = "#64748b"
            else:
                badge_color = "#475569"

            head = ctk.CTkFrame(gpu_card, fg_color="transparent")
            head.pack(fill="x", padx=18, pady=(14, 4))
            ctk.CTkLabel(
                head, text=gpu.get("name", "Graphics adapter"),
                font=ctk.CTkFont(size=15, weight="bold"),
                wraplength=460, justify="left", anchor="w",
            ).pack(side="left")
            ctk.CTkLabel(
                head, text=f"  {gpu.get('type', '')}  ",
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color=badge_color, text_color="white", corner_radius=6, height=26,
            ).pack(side="right")

            field_grid(gpu_card, [
                ("Vendor", gpu.get("board_manuf", "Not reported")),
                ("Video memory", gpu.get("vram", "Not reported")),
                ("Driver version", gpu.get("driver_version", "Not reported")),
                ("Driver date", gpu.get("driver_date", "Not reported")),
                ("Video processor", gpu.get("video_processor", "Not reported")),
                ("Current mode", gpu.get("resolution", "Not reported")),
                ("Hardware revision", gpu.get("revision", "Not reported")),
                ("Device status", gpu.get("status", "Not reported")),
            ], columns=4, wraplength=165)

            if gpu.get("is_virtual"):
                ctk.CTkLabel(
                    gpu_card,
                    text="This is a virtual display adapter created by software "
                         "(screen sharing, a virtual monitor tool or remote desktop), not physical hardware.",
                    font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
                    wraplength=700, justify="left", anchor="w",
                ).pack(anchor="w", fill="x", padx=18, pady=(0, 12))

        # --- Displays -----------------------------------------------------------
        section_label(body, "Connected displays", row=row_index)
        row_index += 1

        if not displays:
            empty = card(body, row=row_index, fg_color=SURFACE_SUNKEN)
            ctk.CTkLabel(
                empty, text="Windows did not report an attached display.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=18)
            return

        for idx, monitor in enumerate(displays):
            disp_card = card(body, row=row_index, fg_color=SURFACE_SUNKEN, pady=(0, 8))
            row_index += 1

            is_primary = monitor.get("is_primary", idx == 0)
            head = ctk.CTkFrame(disp_card, fg_color="transparent")
            head.pack(fill="x", padx=18, pady=(14, 4))
            ctk.CTkLabel(
                head, text=monitor.get("name", f"Display {idx + 1}"),
                font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
                wraplength=460, justify="left", anchor="w",
            ).pack(side="left")
            ctk.CTkLabel(
                head, text="  Primary  " if is_primary else "  Secondary  ",
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#10b981" if is_primary else "#3b82f6",
                text_color="white", corner_radius=6, height=26,
            ).pack(side="right")

            field_grid(disp_card, [
                ("Resolution", monitor.get("resolution", "Not reported")),
                ("Refresh rate", monitor.get("refresh_rate", "Not reported")),
                ("Colour depth", monitor.get("color_depth", "Not reported")),
                ("Panel ID", monitor.get("hardware_id", "Not reported")),
            ], columns=4, wraplength=165)
