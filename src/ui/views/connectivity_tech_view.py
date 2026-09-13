from typing import Any, Dict

import customtkinter as ctk

from ..widgets import (
    ACCENT_GREEN,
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


class ConnectivityTechView(ctk.CTkFrame):
    """Wireless radios, connected devices, cooling sensors and on-board peripherals."""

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
            "Wireless & devices",
            "Wi-Fi, Bluetooth, cooling sensors, camera, audio and USB controllers",
        )
        body = page_body(self)

        wifi = self.data.get("wifi", {})
        bluetooth = self.data.get("bluetooth", {})
        cooling = self.data.get("cooling", {})
        technical = self.data.get("technical", {})

        # --- Wi-Fi --------------------------------------------------------------
        section_label(body, "Wi-Fi", row=0, pady=(0, 8))

        wifi_card = card(body, row=1, pady=(0, 8))
        connected = wifi.get("is_connected", False)
        card_heading(
            wifi_card,
            wifi.get("adapter_name", "No Wi-Fi adapter detected"),
            f"Connected to {wifi.get('connected_ssid')}" if connected else wifi.get("state", "Not connected"),
            ACCENT_GREEN if connected else "gray",
        )

        if wifi.get("has_wifi"):
            field_grid(wifi_card, [
                ("Network (SSID)", wifi.get("connected_ssid", "Not connected")),
                ("IP address", wifi.get("ip_address", "Not connected")),
                ("Signal strength", wifi.get("signal_percent", "Not reported")),
                ("Radio standard", wifi.get("radio_type", "Not reported")),
                ("Channel", wifi.get("channel", "Not reported")),
                ("Receive rate", self._rate(wifi.get("receive_rate_mbps"))),
                ("Transmit rate", self._rate(wifi.get("transmit_rate_mbps"))),
                ("Adapter MAC address", wifi.get("mac_address", "Not reported")),
            ], columns=4, wraplength=165)
        else:
            ctk.CTkLabel(
                wifi_card,
                text="No wireless adapter was found on this machine.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=(0, 16))

        # --- Bluetooth ----------------------------------------------------------
        section_label(body, "Bluetooth", row=2)

        bt_card = card(body, row=3, pady=(0, 8))
        card_heading(
            bt_card,
            bluetooth.get("adapter_name", "No Bluetooth adapter detected"),
            bluetooth.get("status", "Not present"),
            ACCENT_GREEN if bluetooth.get("has_bluetooth") else "gray",
        )

        devices = bluetooth.get("connected_devices", [])
        list_frame = ctk.CTkFrame(bt_card, fg_color="transparent")
        list_frame.pack(fill="x", padx=18, pady=(0, 16))

        if devices:
            ctk.CTkLabel(
                list_frame,
                text=f"Connected now ({len(devices)})",
                font=ctk.CTkFont(size=FONT_LABEL), text_color="gray",
            ).pack(anchor="w", pady=(0, 4))
            for device in devices:
                ctk.CTkLabel(
                    list_frame, text=f"•  {device.get('name')}",
                    font=ctk.CTkFont(size=FONT_BODY, weight="bold"), text_color="#38bdf8",
                ).pack(anchor="w", pady=1)
        else:
            ctk.CTkLabel(
                list_frame,
                text="No Bluetooth devices are connected right now. "
                     "Previously paired devices that are switched off are not listed.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
                wraplength=700, justify="left", anchor="w",
            ).pack(anchor="w", fill="x")

        # --- Cooling ------------------------------------------------------------
        section_label(body, "Cooling & thermal sensors", row=4)

        cool_card = card(body, row=5, pady=(0, 8))
        card_heading(
            cool_card,
            cooling.get("fan_name", "Not reported"),
            cooling.get("cooling_type", "Not reported"),
            ACCENT_GREEN if cooling.get("has_fan") else "gray",
        )

        cpu_temp = cooling.get("cpu_temp_c")
        ambient = cooling.get("ambient_temp_c")
        if cpu_temp is not None:
            temp_value = f"{cpu_temp} °C"
            temp_label = "Hottest reported zone"
        elif ambient is not None:
            temp_value = f"{ambient} °C"
            temp_label = "Chassis / ambient sensor"
        else:
            temp_value = "Not reported"
            temp_label = "Thermal sensor"

        field_grid(cool_card, [
            (temp_label, temp_value),
            ("Thermal zone", cooling.get("thermal_zone", "Not reported")),
            ("Fan status", cooling.get("fan_status", "Not reported")),
            ("Fan speed",
             f"{cooling.get('fan_rpm')} RPM" if cooling.get("fan_rpm") else "Not reported by firmware"),
        ], columns=4, wraplength=165)

        verdict = cooling.get("verdict")
        if verdict:
            note = ctk.CTkFrame(cool_card, corner_radius=8, fg_color=SURFACE_SUNKEN)
            note.pack(fill="x", padx=18, pady=(0, 16))
            ctk.CTkLabel(
                note, text=verdict, font=ctk.CTkFont(size=12), text_color="gray",
                wraplength=700, justify="left", anchor="w",
            ).pack(anchor="w", fill="x", padx=14, pady=10)

        # --- On-board devices ---------------------------------------------------
        section_label(body, "Camera, audio & security", row=6)

        dev_card = card(body, row=7, pady=(0, 8))
        field_grid(dev_card, [
            ("Camera", technical.get("webcam", "Not reported")),
            ("Microphone", technical.get("microphone", "Not reported")),
            ("Audio output", technical.get("audio_codec", "Not reported")),
            ("TPM security chip", technical.get("tpm_status", "Not reported")),
        ], columns=2, wraplength=340)

        cameras = technical.get("cameras", [])
        if len(cameras) > 1:
            extra = ctk.CTkFrame(dev_card, fg_color="transparent")
            extra.pack(fill="x", padx=18, pady=(0, 14))
            ctk.CTkLabel(
                extra, text="All camera devices present", font=ctk.CTkFont(size=FONT_LABEL),
                text_color="gray",
            ).pack(anchor="w", pady=(0, 3))
            for cam in cameras:
                ctk.CTkLabel(
                    extra, text=f"•  {cam.get('name')} — {cam.get('status')}",
                    font=ctk.CTkFont(size=12),
                    text_color=None if cam.get("is_ok") else "#f59e0b",
                ).pack(anchor="w")

        # --- USB controllers ----------------------------------------------------
        controllers = technical.get("usb_controllers", [])
        section_label(body, "USB host controllers", row=8)
        usb_card = card(body, row=9, fg_color=SURFACE_SUNKEN)
        if controllers:
            for controller in controllers:
                ctk.CTkLabel(
                    usb_card, text=f"•  {controller}", font=ctk.CTkFont(size=FONT_BODY),
                    wraplength=700, justify="left", anchor="w",
                ).pack(anchor="w", fill="x", padx=18, pady=3)
            ctk.CTkFrame(usb_card, fg_color="transparent", height=10).pack()
        else:
            ctk.CTkLabel(
                usb_card, text="No USB host controllers were reported.",
                font=ctk.CTkFont(size=FONT_BODY), text_color="gray",
            ).pack(anchor="w", padx=18, pady=16)

    @staticmethod
    def _rate(value: Any) -> str:
        text = str(value or "").strip()
        if not text or text.lower() in ("not reported", "unknown"):
            return "Not reported"
        return f"{text} Mbps"
