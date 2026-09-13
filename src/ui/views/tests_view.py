import ctypes
import math
import os
import random
import struct
import subprocess
import tempfile
import threading
import time
import tkinter as tk
import wave
from tkinter import messagebox

import customtkinter as ctk
import winsound
from PIL import Image, ImageTk

RECORD_SECONDS = 3

try:
    import cv2
    OPENCV_AVAILABLE = True
except ImportError:
    OPENCV_AVAILABLE = False


class PureWhiteScreenWindow(tk.Toplevel):
    """Full-screen 100% pure white test window for identifying dead pixels, stuck subpixels, and screen hotspots."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Pure White Screen Pixel Test - Click or Press ESC to Exit")

        # Explicitly configure full-screen geometry covering entire monitor
        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+0+0")
        self.overrideredirect(True)
        try:
            self.attributes("-fullscreen", True)
        except Exception:
            pass
        self.attributes("-topmost", True)
        self.config(bg="#FFFFFF", cursor="none")
        self.lift()
        self.focus_force()

        canvas = tk.Canvas(self, bg="#FFFFFF", highlightthickness=0)
        canvas.pack(fill="both", expand=True)

        hint_id = canvas.create_text(
            w // 2, h - 35,
            text="⬜ Pure White Screen (Inspecting Dead Pixels, Stuck Sub-pixels & Backlight Hotspots) — Click anywhere or press ESC to exit",
            fill="#94a3b8",
            font=("Segoe UI", 11, "bold")
        )

        # Fade hint out after 3.5 seconds so user has 100% pure unobstructed white screen
        self.after(3500, lambda: canvas.delete(hint_id))

        self.bind("<Button-1>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Key>", lambda e: self.destroy() if e.keysym == "Escape" else None)
        canvas.bind("<Button-1>", lambda e: self.destroy())


class DeadPixelWindow(tk.Toplevel):
    """Full-screen test window for screen issues: dead pixels, backlight bleed, and color banding."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Screen Diagnostic Suite - Press ESC to Exit")

        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+0+0")
        self.overrideredirect(True)
        try:
            self.attributes("-fullscreen", True)
        except Exception:
            pass
        self.attributes("-topmost", True)
        self.config(cursor="none")
        self.lift()
        self.focus_force()

        self.modes = [
            ("color", "#FFFFFF", "Pure White (Check for dead pixels, trapped dust, dirty screen spots)"),
            ("color", "#000000", "Pure Black (Check for bright stuck pixels and IPS backlight bleeding at screen corners)"),
            ("color", "#FF0000", "Pure Red (Sub-pixel test)"),
            ("color", "#00FF00", "Pure Green (Sub-pixel test)"),
            ("color", "#0000FF", "Pure Blue (Sub-pixel test)"),
            ("color", "#FFFF00", "Yellow (Color balance test)"),
            ("color", "#00FFFF", "Cyan (Uniformity test)"),
            ("color", "#FF00FF", "Magenta (Uniformity test)"),
            ("gradient", "grayscale", "256-Step Grayscale Gradient (Check for color banding / panel bit-depth)"),
            ("text", "sharpness", "Sub-pixel Font & Micro-Text Sharpness (Check display clarity & DPI scaling)"),
        ]
        self.current_idx = 0

        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.bind("<Button-1>", self.next_mode)
        self.bind("<space>", self.next_mode)
        self.bind("<Button-3>", self.prev_mode)
        self.bind("<BackSpace>", self.prev_mode)
        self.bind("<Escape>", lambda e: self.destroy())

        self.render_mode()

    def render_mode(self):
        self.canvas.delete("all")
        mode_type, val, desc = self.modes[self.current_idx]
        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()

        if mode_type == "color":
            self.canvas.config(bg=val)
            text_color = "#000000" if val in ["#FFFFFF", "#FFFF00", "#00FFFF"] else "#FFFFFF"
            self.canvas.create_text(
                w // 2, h - 40,
                text=f"[{self.current_idx+1}/{len(self.modes)}] {desc}  |  Click / Space for next, ESC to exit",
                fill=text_color,
                font=("Segoe UI", 12, "bold")
            )
        elif mode_type == "gradient":
            self.canvas.config(bg="#000000")
            # Draw horizontal grayscale gradient
            steps = min(w, 256)
            step_w = w / steps
            for i in range(steps):
                level = int((i / steps) * 255)
                hex_c = f"#{level:02x}{level:02x}{level:02x}"
                self.canvas.create_rectangle(i * step_w, 0, (i + 1) * step_w, h - 80, fill=hex_c, outline="")
            self.canvas.create_text(
                w // 2, h - 40,
                text=f"[{self.current_idx+1}/{len(self.modes)}] {desc}  |  Click / Space for next, ESC to exit",
                fill="#FFFFFF",
                font=("Segoe UI", 12, "bold")
            )
        elif mode_type == "text":
            self.canvas.config(bg="#FFFFFF")
            sample_texts = [
                ("Segoe UI", 24, "Sharp Text & Clarity Test — The quick brown fox jumps over the lazy dog 1234567890"),
                ("Segoe UI", 16, "High-density font clarity: Check if letters have chromatic fringing or blurriness."),
                ("Consolas", 14, "Code font alignment: if (screen.isDefective) { system.reportDefect(); }"),
                ("Times New Roman", 12, "Serif fine-print rendering: 8pt - 10pt readability across native panel resolution."),
            ]
            y = 120
            for font_family, sz, txt in sample_texts:
                self.canvas.create_text(w // 2, y, text=txt, font=(font_family, sz), fill="#000000")
                y += 80
            self.canvas.create_text(
                w // 2, h - 40,
                text=f"[{self.current_idx+1}/{len(self.modes)}] {desc}  |  Click / Space for next, ESC to exit",
                fill="#000000",
                font=("Segoe UI", 12, "bold")
            )

    def next_mode(self, event=None):
        self.current_idx = (self.current_idx + 1) % len(self.modes)
        self.render_mode()

    def prev_mode(self, event=None):
        self.current_idx = (self.current_idx - 1) % len(self.modes)
        self.render_mode()


class FpsBenchmarkModal(tk.Toplevel):
    """Animated rendering-smoothness test reporting frame rate and frame time."""

    # Sentinel for "no minimum measured yet" - displayed as "--" rather than as 999 FPS.
    MIN_FPS_SENTINEL = 9999.0

    def __init__(self, parent):
        super().__init__(parent)
        self.title("CheckMe - Display & rendering smoothness test")
        self.geometry("740x560")
        self.resizable(False, False)

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - 740) // 2)
        y = max(0, (sh - 560) // 2)
        self.geometry(f"740x560+{x}+{y}")

        self.is_running = True
        self.frame_count = 0
        self.fps = 0.0
        self.min_fps = self.MIN_FPS_SENTINEL
        self.max_fps = 0.0
        self.avg_fps = 0.0
        self.total_frames = 0
        self.start_time = time.time()
        self.last_frame_time = time.time()
        self.fps_calc_time = time.time()
        self.fps_frames = 0

        # Particle simulation
        self.particle_count = 350
        self.particles = []
        self.angle_x = 0.0
        self.angle_y = 0.0
        self._init_particles()

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._render_loop()

    def _init_particles(self):
        self.particles = []
        colors = ["#38bdf8", "#818cf8", "#c084fc", "#f472b6", "#34d399", "#facc15"]
        for _ in range(self.particle_count):
            self.particles.append({
                "x": random.uniform(-180, 180),
                "y": random.uniform(-180, 180),
                "z": random.uniform(-180, 180),
                "vx": random.uniform(-1.5, 1.5),
                "vy": random.uniform(-1.5, 1.5),
                "vz": random.uniform(-1.5, 1.5),
                "color": random.choice(colors),
                "size": random.randint(2, 4),
            })

    def _build_ui(self):
        self.config(bg="#0f172a")

        # Top Banner
        top = ctk.CTkFrame(self, fg_color=("#1e293b", "#0f172a"))
        top.pack(fill="x", padx=16, pady=(12, 6))

        # Metrics Bar (Two responsive rows preventing clipping)
        m_row1 = ctk.CTkFrame(top, fg_color="transparent")
        m_row1.pack(fill="x", padx=12, pady=(6, 2))

        self.fps_lbl = ctk.CTkLabel(
            m_row1,
            text="-- FPS",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color="#10b981"
        )
        self.fps_lbl.pack(side="left")

        self.latency_lbl = ctk.CTkLabel(
            m_row1,
            text="Frame time: -- ms",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="gray"
        )
        self.latency_lbl.pack(side="left", padx=12)

        self.verdict_lbl = ctk.CTkLabel(
            m_row1,
            text="Benchmarking...",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#1e293b",
            text_color="#38bdf8",
            corner_radius=6,
            height=26,
            padx=10
        )
        self.verdict_lbl.pack(side="right")

        m_row2 = ctk.CTkFrame(top, fg_color="transparent")
        m_row2.pack(fill="x", padx=12, pady=(0, 6))

        self.stats_lbl = ctk.CTkLabel(
            m_row2,
            text="Min: --  |  Avg: 0.0  |  Max: --",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8"
        )
        self.stats_lbl.pack(side="left")

        # Simulation Canvas
        self.canvas = tk.Canvas(self, width=708, height=390, bg="#020617", highlightthickness=1, highlightbackground="#1e293b")
        self.canvas.pack(padx=16, pady=4)

        # Bottom Controls
        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(fill="x", padx=16, pady=(8, 10))

        ctk.CTkLabel(bot, text="Stress Load:", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(0, 6))

        self.slider_load = ctk.CTkSlider(
            bot,
            from_=100,
            to=1500,
            number_of_steps=14,
            command=self._on_slider_change,
            width=200
        )
        self.slider_load.set(self.particle_count)
        self.slider_load.pack(side="left", padx=6)

        self.load_lbl = ctk.CTkLabel(bot, text=f"{self.particle_count} Objects", font=ctk.CTkFont(size=12))
        self.load_lbl.pack(side="left", padx=6)

        ctk.CTkButton(
            bot,
            text="Reset Stats",
            command=self._reset_benchmark,
            fg_color="#475569",
            hover_color="#334155",
            width=100
        ).pack(side="right", padx=4)

        ctk.CTkButton(
            bot,
            text="Close",
            command=self._on_close,
            fg_color="#ef4444",
            hover_color="#dc2626",
            width=80
        ).pack(side="right", padx=4)

    def _on_slider_change(self, val):
        self.particle_count = int(val)
        self.load_lbl.configure(text=f"{self.particle_count} Objects")
        self._init_particles()

    def _reset_benchmark(self):
        self.min_fps = self.MIN_FPS_SENTINEL
        self.max_fps = 0.0
        self.avg_fps = 0.0
        self.total_frames = 0
        self.start_time = time.time()

    def _render_loop(self):
        if not self.is_running:
            return

        now = time.time()
        dt = max(now - self.last_frame_time, 0.001)
        self.last_frame_time = now

        self.frame_count += 1
        self.fps_frames += 1
        self.total_frames += 1

        if now - self.fps_calc_time >= 0.25:
            elapsed = now - self.fps_calc_time
            self.fps = self.fps_frames / elapsed
            self.fps_frames = 0
            self.fps_calc_time = now

            if self.total_frames > 20:
                self.min_fps = min(self.min_fps, self.fps)
                self.max_fps = max(self.max_fps, self.fps)
                total_elapsed = max(now - self.start_time, 0.001)
                self.avg_fps = self.total_frames / total_elapsed

            if self.fps >= 55:
                color = "#10b981"
                verdict = "Smooth - no stutter detected"
            elif self.fps >= 30:
                color = "#eab308"
                verdict = "Acceptable - some frame drops"
            else:
                color = "#ef4444"
                verdict = "Stuttering - rendering is struggling"

            self.fps_lbl.configure(text=f"{self.fps:.1f} FPS", text_color=color)
            self.latency_lbl.configure(text=f"Frame time: {dt * 1000:.1f} ms")
            min_text = f"{self.min_fps:.1f}" if self.min_fps < self.MIN_FPS_SENTINEL else "--"
            max_text = f"{self.max_fps:.1f}" if self.max_fps > 0 else "--"
            self.stats_lbl.configure(
                text=f"Min: {min_text}  |  Avg: {self.avg_fps:.1f}  |  Max: {max_text}"
            )
            self.verdict_lbl.configure(text=verdict)

        self.canvas.delete("all")
        cx, cy = 354, 195

        # Render rotating 3D wireframe cube
        self.angle_x += 0.02
        self.angle_y += 0.03
        cos_x, sin_x = math.cos(self.angle_x), math.sin(self.angle_x)
        cos_y, sin_y = math.cos(self.angle_y), math.sin(self.angle_y)

        cube_vertices = [
            (-70, -70, -70), (70, -70, -70), (70, 70, -70), (-70, 70, -70),
            (-70, -70, 70), (70, -70, 70), (70, 70, 70), (-70, 70, 70)
        ]
        projected = []
        for x, y, z in cube_vertices:
            rx = x * cos_y + z * sin_y
            rz = -x * sin_y + z * cos_y
            ry = y * cos_x - rz * sin_x
            rz = y * sin_x + rz * cos_x

            factor = 320 / (280 + rz)
            px = cx + rx * factor
            py = cy + ry * factor
            projected.append((px, py))

        edges = [
            (0, 1), (1, 2), (2, 3), (3, 0),
            (4, 5), (5, 6), (6, 7), (7, 4),
            (0, 4), (1, 5), (2, 6), (3, 7)
        ]
        for p1, p2 in edges:
            self.canvas.create_line(projected[p1][0], projected[p1][1], projected[p2][0], projected[p2][1], fill="#38bdf8", width=2)

        # Render floating particles
        for p in self.particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["z"] += p["vz"]
            if abs(p["x"]) > 180: p["vx"] *= -1
            if abs(p["y"]) > 180: p["vy"] *= -1
            if abs(p["z"]) > 180: p["vz"] *= -1

            rx = p["x"] * cos_y + p["z"] * sin_y
            rz = -p["x"] * sin_y + p["z"] * cos_y
            ry = p["y"] * cos_x - rz * sin_x
            rz = p["y"] * sin_x + rz * cos_x

            factor = 320 / (280 + rz)
            px = cx + rx * factor
            py = cy + ry * factor
            r = p["size"] * factor
            self.canvas.create_oval(px - r, py - r, px + r, py + r, fill=p["color"], outline="")

        self.after(16, self._render_loop)

    def _on_close(self):
        self.is_running = False
        self.destroy()


class CameraPreviewWindow(tk.Toplevel):
    """Live webcam stream preview window with flicker-free frame rendering and camera switching."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("CheckMe - Webcam live view")
        self.geometry("680x560")
        self.resizable(False, False)

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - 680) // 2)
        y = max(0, (sh - 560) // 2)
        self.geometry(f"680x560+{x}+{y}")

        self.cap = None
        self.is_running = True
        self.cam_index = 0
        self.img_tk = None
        self.canvas_img_id = None
        self._frame_lock = threading.Lock()
        self._latest_rgb = None

        # Header
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(15, 8))

        ctk.CTkLabel(
            top,
            text="📷 Webcam Live Hardware Test",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(side="left")

        self.status_lbl = ctk.CTkLabel(
            top,
            text="Initializing camera sensor...",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#f59e0b"
        )
        self.status_lbl.pack(side="right")

        # Video Canvas
        self.canvas = tk.Canvas(self, width=640, height=420, bg="#0f172a", highlightthickness=1, highlightbackground="#334155")
        self.canvas.pack(padx=20, pady=5)
        # Create single image placeholder once on canvas to prevent overlapping object leaks/glitches
        self.canvas_img_id = self.canvas.create_image(0, 0, anchor="nw")

        # Controls
        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(fill="x", padx=20, pady=10)

        ctk.CTkButton(
            bot,
            text="📸 Capture Snapshot",
            command=self._take_snapshot,
            fg_color="#10b981",
            hover_color="#059669",
            width=140
        ).pack(side="left")

        ctk.CTkButton(
            bot,
            text="🔄 Switch Camera (0 / 1)",
            command=self._switch_camera,
            fg_color="#6366f1",
            hover_color="#4f46e5",
            width=160
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            bot,
            text="Open Windows Camera",
            command=lambda: subprocess.Popen(["cmd.exe", "/c", "start", "microsoft.windows.camera:"], shell=True),
            fg_color="#3b82f6",
            hover_color="#2563eb",
            width=160
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            bot,
            text="Close",
            command=self._on_close,
            fg_color="#475569",
            hover_color="#334155",
            width=90
        ).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Start camera capture thread
        self._cam_thread = threading.Thread(target=self._camera_worker, daemon=True)
        self._cam_thread.start()

        # UI update timer (runs safely on Tkinter main thread)
        self._update_ui_frame()

    def _camera_worker(self):
        """Worker thread that safely reads camera frames into shared buffer."""
        if not OPENCV_AVAILABLE:
            self.after(0, lambda: self.status_lbl.configure(text="OpenCV not installed", text_color="#ef4444"))
            return

        # Attempt opening with DirectShow, then MSMF, then default
        self.cap = cv2.VideoCapture(self.cam_index, cv2.CAP_DSHOW)
        if not self.cap or not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.cam_index, cv2.CAP_MSMF)
        if not self.cap or not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.cam_index)

        if not self.cap or not self.cap.isOpened():
            self.after(0, lambda: self.status_lbl.configure(text=f"Camera {self.cam_index} In Use / Not Found", text_color="#ef4444"))
            return

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap.set(cv2.CAP_PROP_FPS, 30)

        w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
        h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
        self.after(0, lambda: self.status_lbl.configure(text=f"Live Camera {self.cam_index} ({w}x{h}) — Verified Working! ✅", text_color="#10b981"))

        while self.is_running and self.cap and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret and frame is not None:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                rgb = cv2.resize(rgb, (640, 420))
                with self._frame_lock:
                    self._latest_rgb = rgb
            time.sleep(0.033)

    def _update_ui_frame(self):
        """Update canvas image cleanly on main Tkinter UI thread."""
        if not self.is_running:
            return

        with self._frame_lock:
            rgb = self._latest_rgb

        if rgb is not None:
            try:
                img = Image.fromarray(rgb)
                self.img_tk = ImageTk.PhotoImage(image=img)
                self.canvas.itemconfig(self.canvas_img_id, image=self.img_tk)
            except Exception:
                pass

        self.after(33, self._update_ui_frame)

    def _switch_camera(self):
        """Switch between Camera 0 and Camera 1."""
        self.cam_index = 1 if self.cam_index == 0 else 0
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
        self.status_lbl.configure(text=f"Switching to Camera {self.cam_index}...", text_color="#f59e0b")
        threading.Thread(target=self._camera_worker, daemon=True).start()

    def _take_snapshot(self):
        with self._frame_lock:
            rgb = self._latest_rgb

        if rgb is not None:
            try:
                snap_path = os.path.join(tempfile.gettempdir(), f"checkme_camera_{int(time.time())}.jpg")
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                cv2.imwrite(snap_path, bgr)
                messagebox.showinfo("Snapshot Captured", f"Camera is functioning perfectly!\nSnapshot saved to:\n{snap_path}")
            except Exception as e:
                messagebox.showerror("Snapshot Error", f"Failed to save snapshot: {e}")

    def _on_close(self):
        self.is_running = False
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
        self.destroy()


class TestsView(ctk.CTkFrame):
    """Hands-on diagnostics: trackpad, camera, microphone, speakers, screen and keyboard."""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.tested_keys = set()
        self.key_labels = {}
        self.last_pos = None
        self.is_tracking = False
        self.is_recording = False
        self._is_alive = True
        self._key_binding_id = None
        self._flash_timers = {}
        self.mic_wav_file = os.path.join(tempfile.gettempdir(), "checkme_mic_test.wav")
        self._build_ui()

    def _ui_call(self, fn):
        """Run a widget update on the Tk main thread.

        Worker threads must never touch widgets directly; doing so is what produced
        intermittent freezes and stray Tcl errors during the microphone test.
        """
        if not self._is_alive:
            return
        try:
            self.after(0, fn)
        except Exception:
            pass

    def set_active(self, active: bool):
        """Called by the shell when this tab is shown or hidden."""

    def shutdown(self):
        """Release the global key binding and cancel pending timers."""
        self._is_alive = False
        if self._key_binding_id is not None:
            try:
                self.winfo_toplevel().unbind("<KeyPress>", self._key_binding_id)
            except Exception:
                pass
            self._key_binding_id = None
        for timer_id in list(self._flash_timers.values()):
            try:
                self.after_cancel(timer_id)
            except Exception:
                pass
        self._flash_timers.clear()

    def destroy(self):
        self.shutdown()
        super().destroy()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header - stacked title/subtitle, matching every other tab.
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        ctk.CTkLabel(
            header,
            text="Hardware tests",
            font=ctk.CTkFont(size=22, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Check the keyboard, trackpad, screen, camera, microphone and speakers by hand",
            font=ctk.CTkFont(size=13),
            text_color="gray"
        ).pack(anchor="w", pady=(2, 0))

        # Main scrollable container
        container = ctk.CTkScrollableFrame(self, fg_color="transparent")
        container.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 20))
        container.grid_columnconfigure(0, weight=1)

        # --- 1. TRACKPAD / TOUCHPAD TESTER ---
        pad_card = ctk.CTkFrame(container, corner_radius=10)
        pad_card.pack(fill="x", pady=8, padx=5)

        p_top = ctk.CTkFrame(pad_card, fg_color="transparent")
        p_top.pack(fill="x", padx=16, pady=(10, 4))

        ctk.CTkLabel(
            p_top,
            text="Trackpad & Gesture Drawing Area",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        p_btns = ctk.CTkFrame(p_top, fg_color="transparent")
        p_btns.pack(side="right")

        ctk.CTkButton(
            p_btns,
            text="Clear Canvas",
            command=self._clear_trackpad_canvas,
            fg_color="#475569",
            hover_color="#334155",
            width=95
        ).pack(side="left", padx=(0, 6))

        self.btn_toggle_trackpad = ctk.CTkButton(
            p_btns,
            text="Start Trackpad Test",
            command=self._toggle_trackpad,
            fg_color="#10b981",
            hover_color="#059669",
            width=150
        )
        self.btn_toggle_trackpad.pack(side="left")

        # Dedicated sub-row for status to prevent any overlap
        p_sub = ctk.CTkFrame(pad_card, fg_color="transparent")
        p_sub.pack(fill="x", padx=16, pady=(0, 6))

        self.pad_coord_lbl = ctk.CTkLabel(
            p_sub,
            text="Touchpad: Idle (Click Start)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#64748b"
        )
        self.pad_coord_lbl.pack(side="left")

        # Trackpad interactive indicator buttons
        btn_indicator_row = ctk.CTkFrame(pad_card, fg_color="transparent")
        btn_indicator_row.pack(fill="x", padx=16, pady=(0, 6))

        self.btn_left_click = ctk.CTkLabel(btn_indicator_row, text="Left Click", width=95, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_left_click.pack(side="left", padx=3)

        self.btn_right_click = ctk.CTkLabel(btn_indicator_row, text="Right Click", width=95, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_right_click.pack(side="left", padx=3)

        self.btn_mid_click = ctk.CTkLabel(btn_indicator_row, text="Middle Click", width=95, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_mid_click.pack(side="left", padx=3)

        self.btn_double_click = ctk.CTkLabel(btn_indicator_row, text="Double Click", width=95, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_double_click.pack(side="left", padx=3)

        self.btn_scroll_up = ctk.CTkLabel(btn_indicator_row, text="Scroll Up", width=90, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_scroll_up.pack(side="left", padx=3)

        self.btn_scroll_down = ctk.CTkLabel(btn_indicator_row, text="Scroll Down", width=90, height=28, corner_radius=6, fg_color=("#e2e8f0", "#1e293b"))
        self.btn_scroll_down.pack(side="left", padx=3)

        # Drawing Canvas for touchpad tracking
        self.pad_canvas = tk.Canvas(pad_card, height=130, bg="#0f172a", highlightthickness=1, highlightbackground="#334155")
        self.pad_canvas.pack(fill="x", padx=16, pady=(4, 10))

        # Canvas event bindings
        self.pad_canvas.bind("<Motion>", self._on_pad_motion)
        self.pad_canvas.bind("<Button-1>", self._on_pad_left_click)
        self.pad_canvas.bind("<Button-2>", self._on_pad_mid_click)
        self.pad_canvas.bind("<Button-3>", self._on_pad_right_click)
        self.pad_canvas.bind("<Double-Button-1>", self._on_pad_double_click)
        self.pad_canvas.bind("<MouseWheel>", self._on_pad_scroll)
        self._show_pad_idle_hint()

        ctk.CTkLabel(
            pad_card,
            text="Move your finger across the entire trackpad into all 4 corners to verify smooth tracking without jumps or dead zones. "
                 "Perform left-click, right-click, double-click, and 2-finger scroll to illuminate the buttons above.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left"
        ).pack(fill="x", padx=16, pady=(0, 10))

        # --- 2. WEBCAM & CAMERA TEST ---
        cam_card = ctk.CTkFrame(container, corner_radius=10)
        cam_card.pack(fill="x", pady=8, padx=5)

        c_top = ctk.CTkFrame(cam_card, fg_color="transparent")
        c_top.pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            c_top,
            text="Integrated Camera / Webcam Test",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        btn_cam_box = ctk.CTkFrame(c_top, fg_color="transparent")
        btn_cam_box.pack(side="right")

        ctk.CTkButton(
            btn_cam_box,
            text="Launch Live Camera Preview",
            command=self._launch_camera_test,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            width=200
        ).pack(side="left", padx=5)

        ctk.CTkLabel(
            cam_card,
            text="Opens a real-time live video stream from the laptop's built-in webcam. "
                 "Verifies the camera sensor, resolution, color fidelity, and confirms the physical shutter or privacy slider is open.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left"
        ).pack(fill="x", padx=16, pady=(0, 10))

        # --- 3. MICROPHONE & AUDIO LIVE TEST ---
        mic_card = ctk.CTkFrame(container, corner_radius=10)
        mic_card.pack(fill="x", pady=8, padx=5)

        m_top = ctk.CTkFrame(mic_card, fg_color="transparent")
        m_top.pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            m_top,
            text="Microphone Audio Record & Playback",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        self.mic_status_lbl = ctk.CTkLabel(
            m_top,
            text="Mic Ready",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#10b981"
        )
        self.mic_status_lbl.pack(side="left", padx=20)

        m_btns = ctk.CTkFrame(m_top, fg_color="transparent")
        m_btns.pack(side="right")

        self.btn_rec_mic = ctk.CTkButton(
            m_btns,
            text="Record Voice (3 Sec)",
            command=self._record_mic_sample,
            fg_color="#ef4444",
            hover_color="#dc2626",
            width=160
        )
        self.btn_rec_mic.pack(side="left", padx=5)

        self.btn_play_mic = ctk.CTkButton(
            m_btns,
            text="Play Back Recording",
            command=self._play_mic_sample,
            fg_color="#10b981",
            hover_color="#059669",
            width=160
        )
        self.btn_play_mic.pack(side="left", padx=5)

        ctk.CTkLabel(
            mic_card,
            text="Click 'Record Voice' and speak: 'Testing 1 2 3' near the laptop. Then click 'Play Back Recording'. "
                 "Hearing your own voice clearly through the laptop speakers proves that both the microphone array and sound card are fully working.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left"
        ).pack(fill="x", padx=16, pady=(0, 10))

        # --- 4. SPEAKER SOUND TEST ---
        spk_card = ctk.CTkFrame(container, corner_radius=10)
        spk_card.pack(fill="x", pady=8, padx=5)

        s_top = ctk.CTkFrame(spk_card, fg_color="transparent")
        s_top.pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            s_top,
            text="Stereo Speaker Sound Test",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        spk_btns = ctk.CTkFrame(s_top, fg_color="transparent")
        spk_btns.pack(side="right")

        ctk.CTkButton(
            spk_btns,
            text="Left speaker",
            command=lambda: self._play_channel("left"),
            fg_color="#0284c7",
            hover_color="#0369a1",
            width=120
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            spk_btns,
            text="Right speaker",
            command=lambda: self._play_channel("right"),
            fg_color="#0d9488",
            hover_color="#0f766e",
            width=120
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            spk_btns,
            text="Both",
            command=lambda: self._play_channel("both"),
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            width=100
        ).pack(side="left", padx=4)

        self.speaker_status_lbl = ctk.CTkLabel(
            spk_card,
            text="Each button plays a 660 Hz tone through only that channel, so a dead or "
                 "distorted speaker is obvious on its own.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left",
            anchor="w"
        )
        self.speaker_status_lbl.pack(fill="x", padx=16, pady=(0, 10))

        # --- 5. REAL-TIME GPU FPS & GAMING BENCHMARK ---
        fps_card = ctk.CTkFrame(container, corner_radius=10)
        fps_card.pack(fill="x", pady=6, padx=5)

        fps_top = ctk.CTkFrame(fps_card, fg_color="transparent")
        fps_top.pack(fill="x", padx=16, pady=8)

        ctk.CTkLabel(
            fps_top,
            text="Display & rendering smoothness test",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        ctk.CTkButton(
            fps_top,
            text="Run smoothness test",
            command=self._launch_fps_benchmark,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            width=190
        ).pack(side="right")

        ctk.CTkLabel(
            fps_card,
            text="Animates a rotating wireframe and a particle field, reporting frame rate and "
                 "frame time. This measures whether the system draws and presents frames smoothly - "
                 "useful for spotting stutter, a struggling display pipeline or thermal throttling. "
                 "It is not a 3D game benchmark and does not measure GPU throughput; the frame rate "
                 "is capped at the display's refresh rate.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left"
        ).pack(fill="x", padx=16, pady=(0, 8))

        # --- 6. SCREEN ISSUES & WHITE SCREEN PIXEL UNIFORMITY ---
        scr_card = ctk.CTkFrame(container, corner_radius=10)
        scr_card.pack(fill="x", pady=6, padx=5)

        scr_top = ctk.CTkFrame(scr_card, fg_color="transparent")
        scr_top.pack(fill="x", padx=16, pady=8)

        ctk.CTkLabel(
            scr_top,
            text="Display Screen & Pixel Diagnostics",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        scr_btns = ctk.CTkFrame(scr_top, fg_color="transparent")
        scr_btns.pack(side="right")

        ctk.CTkButton(
            scr_btns,
            text="Pure White Screen Test",
            command=self._launch_white_screen_test,
            fg_color="#0284c7",
            hover_color="#0369a1",
            width=180
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            scr_btns,
            text="Full Screen Color Suite",
            command=self._launch_dead_pixel_test,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            width=170
        ).pack(side="left", padx=4)

        ctk.CTkLabel(
            scr_card,
            text="• Pure White Screen: Sets display to 100% white (#FFFFFF) to easily spot dead pixels, stuck subpixels, dust, and yellow backlight pressure marks.\n"
                 "• Full Color Suite: Multi-color cycle (Black for IPS backlight bleed, Red, Green, Blue, Grayscale gradient, and font sharpness).",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            wraplength=700,
            justify="left"
        ).pack(fill="x", padx=16, pady=(0, 8))

        # --- 6. KEYBOARD KEY TESTER ---
        card_kb = ctk.CTkFrame(container, corner_radius=10)
        card_kb.pack(fill="both", expand=True, pady=8, padx=5)

        c_kb_top = ctk.CTkFrame(card_kb, fg_color="transparent")
        c_kb_top.pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            c_kb_top,
            text="Physical Keyboard Key Matrix Tester",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        self.key_counter_label = ctk.CTkLabel(
            c_kb_top,
            text="Keys Tested: 0",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#10b981"
        )
        self.key_counter_label.pack(side="left", padx=20)

        ctk.CTkButton(
            c_kb_top,
            text="Reset Keyboard",
            command=self._reset_keyboard,
            fg_color="#475569",
            hover_color="#334155",
            width=120
        ).pack(side="right")

        self.kb_container = ctk.CTkFrame(card_kb, fg_color="transparent")
        self.kb_container.pack(fill="x", padx=16, pady=(0, 14))
        self._build_virtual_keyboard()

        # Bind key events on the root window, keeping the binding id so it can be
        # removed on teardown. Without that, each rescan stacked another handler
        # pointing at destroyed widgets.
        self._key_binding_id = self.winfo_toplevel().bind("<KeyPress>", self._on_key_press, add="+")

    # --- TRACKPAD METHODS ---
    def _show_pad_idle_hint(self):
        self.pad_canvas.delete("all")
        self.pad_canvas.create_text(
            350, 65,
            text="Touchpad Test Idle. Click 'Start Trackpad Test' above to begin tracking.",
            fill="#64748b",
            font=("Segoe UI", 12, "bold"),
            tags="idle_msg"
        )

    def _toggle_trackpad(self):
        self.is_tracking = not self.is_tracking
        if self.is_tracking:
            self.btn_toggle_trackpad.configure(
                text="Stop / Reset Trackpad",
                fg_color="#ef4444",
                hover_color="#dc2626"
            )
            self.pad_canvas.delete("idle_msg")
            self.pad_coord_lbl.configure(text="Tracking Active - Move finger", text_color="#10b981")
        else:
            self.btn_toggle_trackpad.configure(
                text="Start Trackpad Test",
                fg_color="#10b981",
                hover_color="#059669"
            )
            self._clear_trackpad_canvas()
            self._show_pad_idle_hint()
            self.pad_coord_lbl.configure(text="Touchpad: Idle (Click Start)", text_color="#64748b")

    def _on_pad_motion(self, event):
        if not self.is_tracking:
            return
        self.pad_coord_lbl.configure(text=f"X: {event.x}, Y: {event.y}", text_color="#38bdf8")
        if self.last_pos:
            x0, y0 = self.last_pos
            self.pad_canvas.create_line(x0, y0, event.x, event.y, fill="#38bdf8", width=2, capstyle="round")
        self.last_pos = (event.x, event.y)

    def _on_pad_left_click(self, event):
        if not self.is_tracking:
            return
        self._flash_button(self.btn_left_click)

    def _on_pad_right_click(self, event):
        if not self.is_tracking:
            return
        self._flash_button(self.btn_right_click)

    def _on_pad_mid_click(self, event):
        if not self.is_tracking:
            return
        self._flash_button(self.btn_mid_click)

    def _on_pad_double_click(self, event):
        if not self.is_tracking:
            return
        self._flash_button(self.btn_double_click)

    def _on_pad_scroll(self, event):
        if not self.is_tracking:
            return
        if event.delta > 0:
            self._flash_button(self.btn_scroll_up)
        else:
            self._flash_button(self.btn_scroll_down)

    def _flash_button(self, widget):
        """Light an indicator, then return it to its resting colour."""
        widget.configure(fg_color="#10b981", text_color="white")

        existing = self._flash_timers.pop(id(widget), None)
        if existing is not None:
            try:
                self.after_cancel(existing)
            except Exception:
                pass

        def reset():
            self._flash_timers.pop(id(widget), None)
            try:
                widget.configure(fg_color=("#e2e8f0", "#1e293b"), text_color=("black", "white"))
            except Exception:
                pass

        self._flash_timers[id(widget)] = self.after(450, reset)

    def _clear_trackpad_canvas(self):
        self.pad_canvas.delete("all")
        self.last_pos = None
        self.pad_coord_lbl.configure(text="X: 0, Y: 0", text_color="#3b82f6")
        for w in [self.btn_left_click, self.btn_right_click, self.btn_mid_click, self.btn_double_click, self.btn_scroll_up, self.btn_scroll_down]:
            w.configure(fg_color=("#e2e8f0", "#1e293b"), text_color=("black", "white"))
        if not self.is_tracking:
            self._show_pad_idle_hint()


    # --- SCREEN & CAMERA METHODS ---
    def _launch_white_screen_test(self):
        PureWhiteScreenWindow(self.winfo_toplevel())

    def _launch_dead_pixel_test(self):
        DeadPixelWindow(self.winfo_toplevel())

    def _launch_fps_benchmark(self):
        FpsBenchmarkModal(self.winfo_toplevel())

    def _launch_camera_test(self):
        CameraPreviewWindow(self.winfo_toplevel())

    # --- MIC METHODS ---
    def _set_mic_status(self, text: str, color: str):
        self._ui_call(lambda: self.mic_status_lbl.configure(text=text, text_color=color))

    def _record_mic_sample(self):
        if self.is_recording:
            return
        self.is_recording = True
        self.btn_rec_mic.configure(state="disabled")

        def worker():
            try:
                winmm = ctypes.windll.winmm
                winmm.mciSendStringW("close recsound", None, 0, 0)

                if winmm.mciSendStringW("open new type waveaudio alias recsound", None, 0, 0) != 0:
                    self._set_mic_status(
                        "No recording device is available. Check that a microphone is connected "
                        "and that Windows lets apps use it.",
                        "#ef4444",
                    )
                    return

                if winmm.mciSendStringW("record recsound", None, 0, 0) != 0:
                    self._set_mic_status("Windows refused to start recording.", "#ef4444")
                    winmm.mciSendStringW("close recsound", None, 0, 0)
                    return

                for remaining in range(RECORD_SECONDS, 0, -1):
                    self._set_mic_status(f"Recording - speak now ({remaining}s)", "#ef4444")
                    time.sleep(1.0)

                winmm.mciSendStringW("stop recsound", None, 0, 0)
                winmm.mciSendStringW(f'save recsound "{self.mic_wav_file}"', None, 0, 0)
                winmm.mciSendStringW("close recsound", None, 0, 0)

                if os.path.exists(self.mic_wav_file):
                    self._set_mic_status("Recording saved. Press 'Play back' to hear it.", "#10b981")
                else:
                    self._set_mic_status("The recording could not be saved.", "#ef4444")
            except Exception as exc:
                self._set_mic_status(f"Recording failed: {exc}", "#ef4444")
            finally:
                self.is_recording = False
                self._ui_call(lambda: self.btn_rec_mic.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _play_mic_sample(self):
        if not os.path.exists(self.mic_wav_file):
            messagebox.showwarning(
                "Nothing recorded yet",
                "Press 'Record voice' first to capture a short sample.",
            )
            return

        def worker():
            try:
                winsound.PlaySound(self.mic_wav_file, winsound.SND_FILENAME)
                self._set_mic_status(
                    "Playback finished. Hearing your own voice confirms both the microphone "
                    "and the speakers work.",
                    "#10b981",
                )
            except Exception as exc:
                self._set_mic_status(f"Playback failed: {exc}", "#ef4444")

        self._set_mic_status("Playing back...", "#3b82f6")
        threading.Thread(target=worker, daemon=True).start()

    # --- AUDIO SPEAKER METHODS ---
    def _write_tone_wav(self, path: str, freq: int, duration_s: float,
                        left: bool, right: bool) -> str:
        """Write a stereo WAV with the tone in the chosen channel(s).

        winsound.Beep plays a mono system beep through both speakers, so it cannot tell
        a working left speaker from a working right one. Writing a real stereo file with
        one channel silenced is what actually tests each speaker independently.
        """
        framerate = 44100
        amplitude = 16000
        frames = int(framerate * duration_s)
        # Short fades avoid the click a hard start/stop produces.
        fade = max(1, int(framerate * 0.01))

        samples = bytearray()
        for i in range(frames):
            if i < fade:
                envelope = i / fade
            elif i > frames - fade:
                envelope = max(0.0, (frames - i) / fade)
            else:
                envelope = 1.0

            value = int(amplitude * envelope * math.sin(2.0 * math.pi * freq * (i / framerate)))
            samples += struct.pack("<hh", value if left else 0, value if right else 0)

        with wave.open(path, "wb") as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(framerate)
            wav.writeframes(bytes(samples))
        return path

    def _set_speaker_status(self, text: str, color: str):
        self._ui_call(lambda: self.speaker_status_lbl.configure(text=text, text_color=color))

    def _play_channel(self, channel: str):
        """Play a test tone through the left speaker, the right speaker, or both."""
        labels = {"left": "left", "right": "right", "both": "both"}

        def worker():
            try:
                path = os.path.join(tempfile.gettempdir(), f"checkme_tone_{channel}.wav")
                self._write_tone_wav(
                    path, freq=660, duration_s=1.2,
                    left=channel in ("left", "both"),
                    right=channel in ("right", "both"),
                )
                winsound.PlaySound(path, winsound.SND_FILENAME)
                self._set_speaker_status(
                    f"Finished playing the {labels[channel]} channel. If you heard nothing, "
                    "that speaker is faulty, muted, or audio is routed to another device.",
                    "#10b981",
                )
            except Exception as exc:
                self._set_speaker_status(f"Could not play the test tone: {exc}", "#ef4444")

        self._set_speaker_status(f"Playing the {labels[channel]} channel...", "#3b82f6")
        threading.Thread(target=worker, daemon=True).start()

    # --- KEYBOARD METHODS ---
    def _build_virtual_keyboard(self):
        rows = [
            ["ESC", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "DEL"],
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER"],
            ["SHIFT_L", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "SHIFT_R", "UP"],
            ["CTRL", "WIN", "ALT", "SPACE", "ALT_GR", "FN", "LEFT", "DOWN", "RIGHT"]
        ]

        for r_idx, row in enumerate(rows):
            row_frame = ctk.CTkFrame(self.kb_container, fg_color="transparent")
            row_frame.pack(fill="x", pady=2)
            for k in row:
                width = 38
                if k in ["BACKSPACE", "ENTER", "CAPS"]:
                    width = 70
                elif k in ["SHIFT_L", "SHIFT_R"]:
                    width = 80
                elif k == "SPACE":
                    width = 220
                elif k in ["TAB", "\\", "DEL"]:
                    width = 50

                lbl = ctk.CTkLabel(
                    row_frame,
                    text=k.replace("_L", "").replace("_R", "").replace("BACKSPACE", "BKSP"),
                    width=width,
                    height=32,
                    corner_radius=6,
                    fg_color=("#e2e8f0", "#1e293b"),
                    text_color=("black", "white"),
                    font=ctk.CTkFont(size=11, weight="bold")
                )
                lbl.pack(side="left", padx=2)
                self.key_labels[k] = lbl

        # Special & Multimedia Keys Section
        special_header = ctk.CTkFrame(self.kb_container, fg_color="transparent")
        special_header.pack(fill="x", pady=(10, 4))
        ctk.CTkLabel(
            special_header,
            text="Special & Fn-Combination Multimedia Keys:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#38bdf8"
        ).pack(side="left")

        special_rows = [
            [("MUTE", 85), ("VOL-", 80), ("VOL+", 80), ("PLAY/PAUSE", 100), ("PREV", 80), ("NEXT", 80)],
            [("BRIGHT-", 85), ("BRIGHT+", 85), ("PRTSCN", 85), ("INSERT", 80), ("SCR_LOCK", 85), ("PAUSE", 80), ("NUM_LOCK", 85), ("MENU", 75)],
        ]

        for s_row in special_rows:
            s_frame = ctk.CTkFrame(self.kb_container, fg_color="transparent")
            s_frame.pack(fill="x", pady=2)
            for k, w in s_row:
                lbl = ctk.CTkLabel(
                    s_frame,
                    text=k,
                    width=w,
                    height=28,
                    corner_radius=6,
                    fg_color=("#e2e8f0", "#1e293b"),
                    text_color=("black", "white"),
                    font=ctk.CTkFont(size=10, weight="bold")
                )
                lbl.pack(side="left", padx=2)
                self.key_labels[k] = lbl

        # Fn Hardware Architecture Guidance Note
        fn_note = ctk.CTkFrame(self.kb_container, corner_radius=8, fg_color=("#f8fafc", "#0f172a"))
        fn_note.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(
            fn_note,
            text="💡 Note on Laptop 'Fn' Key: On PC laptops, the physical Fn key is hardwired directly to the Embedded Controller (EC) chip. "
                 "The OS detects Fn when pressed in combination with F1-F12 or media keys (Volume, Mute, Brightness, Play/Pause). "
                 "Pressing any Fn media action or combination above illuminates the key and confirms the Fn circuit.",
            font=ctk.CTkFont(size=11),
            text_color="gray",
            wraplength=760,
            justify="left"
        ).pack(anchor="w", padx=10, pady=6)

    def _on_key_press(self, event):
        key_sym = event.keysym.upper()
        key_code = getattr(event, "keycode", 0)

        # Map Windows Virtual Keycodes
        vk_map = {
            173: "MUTE", 174: "VOL-", 175: "VOL+", 179: "PLAY/PAUSE",
            177: "PREV", 176: "NEXT", 44: "PRTSCN", 45: "INSERT",
            145: "SCR_LOCK", 19: "PAUSE", 144: "NUM_LOCK", 93: "MENU",
        }

        # Map KeySym Strings
        mapping = {
            "ESCAPE": "ESC", "RETURN": "ENTER", "DELETE": "DEL", "BACKSPACE": "BACKSPACE",
            "TAB": "TAB", "CAPS_LOCK": "CAPS", "SPACE": "SPACE", "SHIFT_L": "SHIFT_L",
            "SHIFT_R": "SHIFT_R", "CONTROL_L": "CTRL", "CONTROL_R": "CTRL", "ALT_L": "ALT",
            "ALT_R": "ALT_GR", "WIN_L": "WIN", "WIN_R": "WIN", "MINUS": "-", "EQUAL": "=",
            "BRACKETLEFT": "[", "BRACKETRIGHT": "]", "BACKSLASH": "\\", "SEMICOLON": ";",
            "APOSTROPHE": "'", "COMMA": ",", "PERIOD": ".", "SLASH": "/", "GRAVE": "`",
            "XF86AUDIOMUTE": "MUTE", "XF86AUDIOLOWERVOLUME": "VOL-", "XF86AUDIORAISEVOLUME": "VOL+",
            "XF86AUDIOPLAY": "PLAY/PAUSE", "XF86AUDIOPREV": "PREV", "XF86AUDIONEXT": "NEXT",
            "XF86MONBRIGHTNESSDOWN": "BRIGHT-", "XF86MONBRIGHTNESSUP": "BRIGHT+",
            "PRINT": "PRTSCN", "SYS_REQ": "PRTSCN", "INSERT": "INSERT",
            "SCROLL_LOCK": "SCR_LOCK", "PAUSE": "PAUSE", "NUM_LOCK": "NUM_LOCK",
            "MENU": "MENU", "APP": "MENU",
        }

        target_key = vk_map.get(key_code) or mapping.get(key_sym, key_sym)

        if target_key in self.key_labels:
            lbl = self.key_labels[target_key]
            lbl.configure(fg_color="#10b981", text_color="white")
            self.tested_keys.add(target_key)

            # If user pressed a multimedia or special Fn key, illuminate the FN key as confirmed
            if target_key in ["MUTE", "VOL-", "VOL+", "PLAY/PAUSE", "PREV", "NEXT", "BRIGHT-", "BRIGHT+"]:
                if "FN" in self.key_labels:
                    self.key_labels["FN"].configure(fg_color="#10b981", text_color="white")
                    self.tested_keys.add("FN")

            self.key_counter_label.configure(text=f"Keys Tested: {len(self.tested_keys)}")

    def _reset_keyboard(self):
        self.tested_keys.clear()
        self.key_counter_label.configure(text="Keys Tested: 0")
        for lbl in self.key_labels.values():
            lbl.configure(fg_color=("#e2e8f0", "#1e293b"), text_color=("black", "white"))

