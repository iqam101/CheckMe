import os
import sys
import time
import json
import ctypes
from ctypes import wintypes
from PIL import Image

sys.path.insert(0, r'E:\Checkme')

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

OUTPUT_DIR = r'E:\Checkme\screenshots'
os.makedirs(OUTPUT_DIR, exist_ok=True)

def capture_window(hwnd, filename):
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w = rect.right - rect.left
    h = rect.bottom - rect.top

    hdc = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc)
    hbm = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(hdc_mem, hbm)

    # PW_RENDERFULLCONTENT = 2
    res = user32.PrintWindow(hwnd, hdc_mem, 2)
    if not res:
        res = user32.PrintWindow(hwnd, hdc_mem, 0)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ('biSize', wintypes.DWORD),
            ('biWidth', wintypes.LONG),
            ('biHeight', wintypes.LONG),
            ('biPlanes', wintypes.WORD),
            ('biBitCount', wintypes.WORD),
            ('biCompression', wintypes.DWORD),
            ('biSizeImage', wintypes.DWORD),
            ('biXPelsPerMeter', wintypes.LONG),
            ('biYPelsPerMeter', wintypes.LONG),
            ('biClrUsed', wintypes.DWORD),
            ('biClrImportant', wintypes.DWORD),
        ]

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32

    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbm, 0, h, buf, ctypes.byref(bmi), 0)

    img = Image.frombuffer('RGBA', (w, h), buf, 'raw', 'BGRA', 0, 1)
    rgb = img.convert('RGB')

    out_path = os.path.join(OUTPUT_DIR, filename)
    rgb.save(out_path)

    print(f'Captured: {filename} ({w}x{h}) -> {out_path}', flush=True)

    gdi32.DeleteObject(hbm)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc)


# Step 1: Capture Setup Wizard
try:
    print("Launching Setup Wizard for capture...", flush=True)
    from setup_wizard import SetupWizard
    wiz = SetupWizard()
    wiz.update()
    time.sleep(0.5)
    wiz.update()
    hwnd_wiz = user32.FindWindowW(None, wiz.title())
    if hwnd_wiz:
        capture_window(hwnd_wiz, '01_setup_wizard.png')
    else:
        print("Could not find SetupWizard window handle", flush=True)
    wiz.destroy()
except Exception as e:
    print(f'Setup wizard capture note: {e}', flush=True)

# Step 2: Main Application
from src.ui.app import CheckMeApp

print("Launching CheckMe main app for capture...", flush=True)
app = CheckMeApp()

tabs = [
    ('overview', '02_system_overview.png'),
    ('online_specs', '03_online_specs.png'),
    ('cpu_ram', '04_cpu_and_ram.png'),
    ('battery', '05_battery_health.png'),
    ('storage', '06_storage_disks.png'),
    ('gpu_dsp', '07_graphics_and_display.png'),
    ('board_os', '08_motherboard_and_os.png'),
    ('conn_tech', '09_connectivity_tech_fan_ports.png'),
    ('perf', '10_performance_monitor.png'),
    ('tests', '11_hardware_interactive_tests.png'),
]

current_idx = 0
hwnd_app = None

def start_capture_sequence():
    global hwnd_app
    hwnd_app = user32.FindWindowW(None, app.title())
    print(f'Starting sequential tab capture with hwnd: {hwnd_app}', flush=True)
    capture_next_tab()

def capture_next_tab():
    global current_idx
    if current_idx >= len(tabs):
        print('All 10 tabs captured successfully! Closing app...', flush=True)
        app.after(500, app.destroy)
        return

    tab_id, filename = tabs[current_idx]
    print(f'Switching to [{tab_id}] -> {filename}...', flush=True)
    app.select_tab(tab_id)
    app.update_idletasks()
    app.update()

    def do_grab():
        global current_idx
        app.update_idletasks()
        app.update()
        capture_window(hwnd_app, filename)
        current_idx += 1
        app.after(500, capture_next_tab)

    app.after(800, do_grab)

def wait_for_data():
    if not app.views or len(app.views) < 10:
        print('Waiting for hardware scan...', flush=True)
        app.after(1000, wait_for_data)
        return
    
    app.after(1000, start_capture_sequence)

app.after(1500, wait_for_data)
app.mainloop()
print('Finished all screenshot captures!')
