from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_GREEN,
    ACCENT_RED,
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

# Volume fill levels at which Windows performance starts to suffer.
FILL_WARNING = 90
FILL_CAUTION = 75


class StorageView(ctk.CTkFrame):
    """Physical drives, their media type and SMART health, plus mounted volumes."""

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
            "Storage & drives",
            "Drive type, capacity and SMART health, plus how full each volume is",
        )
        body = page_body(self)

        storage = self.data.get("storage", {})
        disks = storage.get("physical_disks", [])
        partitions = storage.get("partitions", [])

        # --- Summary ------------------------------------------------------------
        banner = card(body, row=0, fg_color=SURFACE_RAISED, pady=(0, 14))
        banner_row = ctk.CTkFrame(banner, fg_color="transparent")
        banner_row.pack(fill="x", padx=20, pady=16)

        left = ctk.CTkFrame(banner_row, fg_color="transparent")
        left.pack(side="left")
        ctk.CTkLabel(left, text="Total installed capacity",
                     font=ctk.CTkFont(size=FONT_LABEL), text_color="gray").pack(anchor="w")
        ctk.CTkLabel(
            left, text=storage.get("total_storage_str", "Not reported"),
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(anchor="w")

        right = ctk.CTkFrame(banner_row, fg_color="transparent")
        right.pack(side="right")
        ctk.CTkLabel(right, text="Windows is installed on",
                     font=ctk.CTkFont(size=FONT_LABEL), text_color="gray").pack(anchor="e")
        ctk.CTkLabel(
            right, text=storage.get("system_drive_type", "Not reported"),
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=ACCENT_GREEN if storage.get("has_nvme") else None,
        ).pack(anchor="e")

        # --- Physical drives ----------------------------------------------------
        section_label(body, "Physical drives", row=1, pady=(0, 8))

        row_index = 2
        if not disks:
            empty = card(body, row=row_index, fg_color=SURFACE_SUNKEN)
            ctk.CTkLabel(
                empty, text="No online physical drives were reported by Windows.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=18)
            row_index += 1
        else:
            for disk in disks:
                disk_card = card(body, row=row_index, pady=(0, 8))
                row_index += 1

                healthy = disk.get("is_healthy")

                # The model, the "system drive" marker and the health verdict share one
                # row so the value tiles below stay wide enough not to clip.
                head = ctk.CTkFrame(disk_card, fg_color="transparent")
                head.pack(fill="x", padx=18, pady=(14, 4))
                ctk.CTkLabel(
                    head, text=disk.get("model", "Drive"),
                    font=ctk.CTkFont(size=15, weight="bold"),
                    wraplength=380, justify="left", anchor="w",
                ).pack(side="left")
                if disk.get("is_system_disk"):
                    ctk.CTkLabel(
                        head, text="  Windows drive  ",
                        font=ctk.CTkFont(size=FONT_LABEL, weight="bold"),
                        fg_color=("#dbeafe", "#1e3a8a"), text_color=("#1d4ed8", "#bfdbfe"),
                        corner_radius=5, height=22,
                    ).pack(side="left", padx=10)
                ctk.CTkLabel(
                    head, text=disk.get("health", "Health not reported"),
                    font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
                    text_color=ACCENT_GREEN if healthy else ACCENT_RED,
                ).pack(side="right")

                # Both capacity figures are shown because a "256 GB" drive formats to
                # 238.5 GiB, and seeing only the smaller number reads like a fault.
                size_text = disk.get("size_str", "Not reported")
                marketing = disk.get("size_marketing")
                if marketing:
                    size_text = f"{size_text} — sold as {marketing}"

                field_grid(disk_card, [
                    ("Media type", disk.get("media_type", "Not reported")),
                    ("Capacity", size_text),
                    ("Interface", disk.get("bus_type", "Not reported")),
                    ("Serial number", disk.get("serial_number", "Not reported")),
                ], columns=4, wraplength=165)

        # --- Volumes ------------------------------------------------------------
        section_label(body, "Volumes", row=row_index)
        row_index += 1

        if not partitions:
            empty = card(body, row=row_index, fg_color=SURFACE_SUNKEN)
            ctk.CTkLabel(
                empty, text="No mounted volumes were found.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=18)
            return

        for part in partitions:
            used_pct = part.get("percent_used", 0)
            if used_pct >= FILL_WARNING:
                bar_color = ACCENT_RED
            elif used_pct >= FILL_CAUTION:
                bar_color = "#f59e0b"
            else:
                bar_color = ACCENT_GREEN

            vol_card = card(body, row=row_index, fg_color=SURFACE_SUNKEN, pady=(0, 8))
            row_index += 1

            top = ctk.CTkFrame(vol_card, fg_color="transparent")
            top.pack(fill="x", padx=18, pady=(14, 4))

            title = f"Drive {part.get('drive_letter')}"
            if part.get("is_system_volume"):
                title += "  (Windows)"
            ctk.CTkLabel(
                top, text=title, font=ctk.CTkFont(size=FONT_BODY, weight="bold")
            ).pack(side="left")
            ctk.CTkLabel(
                top,
                text=f"{part.get('free_gb')} GB free of {part.get('total_gb')} GB",
                font=ctk.CTkFont(size=FONT_BODY, weight="bold"), text_color=bar_color,
            ).pack(side="right")

            bar = ctk.CTkProgressBar(vol_card, height=9, progress_color=bar_color)
            bar.pack(fill="x", padx=18, pady=(2, 6))
            bar.set(min(1.0, max(0.0, used_pct / 100.0)))

            detail = f"{part.get('file_system')}    ·    {used_pct}% used"
            if part.get("disk_number") is not None:
                detail += f"    ·    on physical disk {part.get('disk_number')}"
            ctk.CTkLabel(
                vol_card, text=detail, font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
            ).pack(anchor="w", padx=18, pady=(0, 14))
