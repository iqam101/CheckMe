"""Shared UI building blocks.

Every view builds its cards from these helpers so type sizes, padding and colours stay
consistent across tabs instead of being re-specified (and drifting) in each file.
"""

from typing import Any, Iterable, Optional, Sequence, Tuple

import customtkinter as ctk

# One type scale for the whole app.
FONT_PAGE_TITLE = 22
FONT_SECTION = 16
FONT_CARD_TITLE = 15
FONT_VALUE = 14
FONT_BODY = 13
FONT_LABEL = 11
FONT_CAPTION = 11

# Shared surface colours as (light, dark) pairs.
SURFACE_SUNKEN = ("#f8fafc", "#1e293b")
SURFACE_RAISED = ("#f1f5f9", "#1e293b")
ACCENT_BLUE = "#3b82f6"
ACCENT_GREEN = "#10b981"
ACCENT_AMBER = "#f59e0b"
ACCENT_RED = "#ef4444"

PAGE_PAD_X = 24

# Values the hardware layer uses when something genuinely was not reported. They are
# rendered in a muted colour so "unknown" never looks like a measurement.
UNKNOWN_VALUES = {
    "", "none", "n/a", "unknown", "not reported", "not available",
    "could not be determined", "not connected",
}


def is_unknown(value: Any) -> bool:
    return str(value).strip().lower() in UNKNOWN_VALUES


def page_header(parent, title: str, subtitle: str) -> ctk.CTkFrame:
    """Standard page heading used at the top of every tab."""
    header = ctk.CTkFrame(parent, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=PAGE_PAD_X, pady=(18, 10))
    ctk.CTkLabel(
        header, text=title, font=ctk.CTkFont(size=FONT_PAGE_TITLE, weight="bold")
    ).pack(anchor="w")
    ctk.CTkLabel(
        header, text=subtitle, font=ctk.CTkFont(size=FONT_BODY), text_color="gray"
    ).pack(anchor="w", pady=(2, 0))
    return header


def page_body(parent) -> ctk.CTkScrollableFrame:
    """Scrollable body region for a tab."""
    body = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    body.grid(row=1, column=0, sticky="nsew", padx=PAGE_PAD_X, pady=(0, 20))
    body.grid_columnconfigure(0, weight=1)
    return body


def section_label(parent, text: str, row: int, columnspan: int = 1, pady: Tuple[int, int] = (14, 8)):
    label = ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=FONT_SECTION, weight="bold"))
    label.grid(row=row, column=0, columnspan=columnspan, sticky="w", pady=pady)
    return label


def card(parent, row: int, column: int = 0, columnspan: int = 1, padx=0, pady=(0, 10),
         fg_color: Any = None) -> ctk.CTkFrame:
    frame = ctk.CTkFrame(parent, corner_radius=12, fg_color=fg_color) if fg_color \
        else ctk.CTkFrame(parent, corner_radius=12)
    frame.grid(row=row, column=column, columnspan=columnspan, sticky="nsew", padx=padx, pady=pady)
    return frame


def field_tile(parent, label: str, value: Any, row: int, column: int,
               value_color: Optional[str] = None, wraplength: int = 320) -> ctk.CTkFrame:
    """A single labelled read-only value.

    `wraplength` is set explicitly because long strings (driver names, board serials)
    otherwise force the grid wider than the window and introduce a horizontal scrollbar.
    """
    tile = ctk.CTkFrame(parent, corner_radius=8, fg_color=SURFACE_SUNKEN)
    tile.grid(row=row, column=column, padx=4, pady=4, sticky="nsew")

    ctk.CTkLabel(
        tile, text=label, font=ctk.CTkFont(size=FONT_LABEL), text_color="gray"
    ).pack(anchor="w", padx=12, pady=(8, 1))

    text = str(value)
    colour = value_color or ("gray" if is_unknown(text) else None)
    ctk.CTkLabel(
        tile,
        text=text,
        font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
        text_color=colour,
        wraplength=wraplength,
        justify="left",
        anchor="w",
    ).pack(anchor="w", fill="x", padx=12, pady=(0, 9))
    return tile


def field_grid(parent, items: Sequence[Tuple[str, Any]], columns: int = 2,
               wraplength: int = 320) -> ctk.CTkFrame:
    """Lay a list of label/value pairs into an evenly-weighted grid."""
    grid = ctk.CTkFrame(parent, fg_color="transparent")
    grid.pack(fill="x", padx=14, pady=(4, 14))
    grid.grid_columnconfigure(tuple(range(columns)), weight=1, uniform="fields")

    for idx, (label, value) in enumerate(items):
        field_tile(grid, label, value, idx // columns, idx % columns, wraplength=wraplength)
    return grid


def card_heading(parent, text: str, trailing: Optional[str] = None,
                 trailing_color: Optional[str] = None) -> ctk.CTkFrame:
    """Card title row with an optional right-aligned status value."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", padx=18, pady=(14, 4))
    ctk.CTkLabel(
        row, text=text, font=ctk.CTkFont(size=FONT_CARD_TITLE, weight="bold"),
        anchor="w", justify="left", wraplength=440,
    ).pack(side="left")
    if trailing:
        ctk.CTkLabel(
            row, text=trailing, font=ctk.CTkFont(size=FONT_BODY, weight="bold"),
            text_color=trailing_color,
        ).pack(side="right", padx=(12, 0))
    return row


def pill(parent, text: str, bg: str, fg: str = "white") -> ctk.CTkLabel:
    label = ctk.CTkLabel(
        parent, text=f"  {text}  ", font=ctk.CTkFont(size=12, weight="bold"),
        fg_color=bg, text_color=fg, corner_radius=6, height=26,
    )
    return label


def bullet_list(parent, items: Iterable[str], empty_text: str = "Nothing to report.",
                wraplength: int = 720):
    rendered = False
    for item in items:
        rendered = True
        ctk.CTkLabel(
            parent, text=f"•  {item}", font=ctk.CTkFont(size=FONT_BODY),
            wraplength=wraplength, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=18, pady=2)
    if not rendered:
        ctk.CTkLabel(
            parent, text=empty_text, font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            wraplength=wraplength, justify="left", anchor="w",
        ).pack(anchor="w", fill="x", padx=18, pady=2)


def health_color(percent: Optional[float]) -> str:
    """Shared green/amber/red thresholds for any 0-100 health value."""
    if percent is None:
        return "gray"
    if percent >= 85:
        return "#22c55e"
    if percent >= 70:
        return ACCENT_AMBER
    return ACCENT_RED
