# CheckMe 💻🔍
### Native Windows Hardware Telemetry, Diagnostic & Pre-Purchase Inspection Suite

![Version](https://img.shields.io/badge/version-1.6.0-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011%20(x64)-0078D6.svg)
![Python](https://img.shields.io/badge/python-3.12-3776AB.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

**CheckMe** is an all-in-one, standalone Windows hardware auditing and diagnostic application designed for computer buyers, technicians, IT refurbishers, and power users. It evaluates system integrity, component authenticity, battery wear, and physical hardware functionality in seconds — without requiring an internet connection or installing third-party bloatware.

---

## ⚡ The Problem It Solves

Evaluating a laptop or desktop PC traditionally required downloading and running half a dozen separate utilities:
- ❌ **One tool** for CPU, motherboard, and cache details
- ❌ **Another tool** for battery health, design capacity, and cycle count
- ❌ **A third tool** for drive health, media types, and SMART attributes
- ❌ Opening **DxDiag** to verify dedicated VRAM vs. dynamic shared system memory
- ❌ Searching for **multiple web browser pages** to test the keyboard, trackpad, webcam, microphone, speakers, and screen pixels

**CheckMe unifies deep-level hardware telemetry, interactive component diagnostics, and automated audit reporting into a single, high-performance application.**

---

## 📸 Interface Preview

| System Overview & Condition Score | Processor & Per-Slot RAM Breakdown |
| :---: | :---: |
| ![System Overview](screenshots/02_system_overview.png) | ![CPU and RAM](screenshots/04_cpu_and_ram.png) |

| True Battery Wear & Health Telemetry | Active Wi-Fi & Live Bluetooth Detection |
| :---: | :---: |
| ![Battery Health](screenshots/05_battery_health.png) | ![Wireless & Devices](screenshots/09_connectivity_tech_fan_ports.png) |

| Interactive Hardware Testing Suite | Setup Wizard (One-Click Installer) |
| :---: | :---: |
| ![Hardware Tests](screenshots/11_hardware_interactive_tests.png) | ![Setup Wizard](screenshots/01_setup_wizard.png) |

---

## 🌟 Key Features

### 🔍 1. Deep Hardware Telemetry
- **System & Firmware**: BIOS POST boot time (measured in seconds), UEFI boot mode, Machine GUID, and display DPI scaling.
- **Processor Microarchitecture**: Real-time clock frequencies, core/thread topology, live package temperature, and complete L1/L2/L3 cache hierarchy.
- **Memory (RAM) Analysis**: Per-slot module breakdown detailing manufacturer (Samsung, Micron, SK Hynix, etc.), DDR generation, operating frequency in MHz, serial numbers, and channel configuration.
- **Graphics & Display**: Explicit distinction between physical dedicated VRAM and shared system memory allocations, WDDM driver version, Direct3D feature levels, and connected display attributes.
- **Active Physical Storage**: Strictly queries currently attached, online drives (NVMe SSD, SATA SSD, Mechanical HDD), partition utilization, and SMART health.
- **Motherboard & Expansion**: Chipset detection, BIOS release date, expansion headers (M.2, PCIe, SATA), Windows genuine license verification, and Secure Boot state.

### 🔋 2. Authentic Battery Wear Analytics
- Compares the battery's factory **design capacity (mWh)** against its current **full-charge retention capacity**.
- Computes genuine chemical wear percentage and battery health score — eliminating false 100% readings.
- Live telemetry for charge rate, terminal voltage (mV), power source (AC vs. Battery), and cycle count.

### 📶 3. Active Network & Connected Peripherals
- **Wi-Fi**: Prominently highlights the **active network you are currently working on** (SSID, local IPv4 address, signal quality %, channel, radio standard, and link speeds).
- **Bluetooth**: Interrogates Windows PnP `DEVPKEY_Device_IsConnected` to display only actively connected devices while filtering out historical/offline paired peripherals.

### 🧪 4. Interactive Hardware Testing Suite
- ⌨️ **Real-Time Keyboard Matrix**: Visual on-screen keyboard illuminates keys as you press them, validating modifier keys and spotting dead or sticky switches.
- 🖱️ **Trackpad & Gesture Canvas**: Multi-touch drawing area to test edge-to-edge tracking, dead zones, and click actuation (left, right, middle, double-click, 2-finger scroll).
- 📷 **Webcam Stream**: Direct low-latency sensor preview to test image clarity and verify physical privacy shutter status.
- 🔊 **Stereo Audio & Mic VU Meter**: Independent left-channel and right-channel tone generator, plus a real-time peak input microphone meter with 3-second recording playback.
- 🎮 **Real-Time FPS Checker**: Viewport frame-rate test providing instant framerate consistency analysis.
- 🖥️ **Full-Screen 5-Color Pixel Diagnostics**: True borderless fullscreen White, Black, Red, Green, and Blue patterns to inspect display panels for dead pixels, stuck sub-pixels, and backlight bleed.

### 📄 5. Professional Audit Export
- One-click export generates a self-contained, responsive **HTML Inspection Certificate** and raw **JSON audit file**.
- Includes machine serial numbers, comprehensive hardware tables, test timestamps, and condition scorecard — formatted for printing or client records.

---

## 🚀 Downloading & Running CheckMe

### Option 1: One-Click Installer (Recommended for Users)
1. Download **`CheckMe Setup.exe`** from the [Releases](https://github.com/iqam101/CheckMe/releases) tab.
2. Run the installer (installs for current user without administrator prompts).
3. CheckMe will create desktop and Start Menu shortcuts and launch immediately upon completion.

### Option 2: Portable Standalone (No Installation)
1. Download the portable zip or copy `dist/CheckMe/` to a USB flash drive.
2. Launch `CheckMe.exe` directly on any machine. Zero setup required.

### Option 3: Run from Source
```bash
# Clone the repository
git clone https://github.com/iqam101/CheckMe.git
cd CheckMe

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run CheckMe
run.bat
```

---

## 🛠️ Building the Binaries

CheckMe utilizes an automated two-stage build pipeline:

```cmd
build.bat
```

This compiles:
1. **`dist\CheckMe\CheckMe.exe`** — The portable standalone package.
2. **`CheckMe Setup.exe`** — The single-file installer that packages the application payload with an uninstaller and desktop shortcut creator.

---

## 🔄 Version History & Future Updates

When new features are added, updates are tagged and released directly to GitHub.

- **v1.6.0 (Current Release)**
  - ✨ Modernized sidebar navigation with streamlined button styling.
  - 🌡️ Added live CPU package temperature monitoring with dynamic thermal color alerts.
  - 📶 Enhanced Wi-Fi module to highlight active connected network and local IP.
  - 🔵 Refined Bluetooth scanner to show only actively connected peripherals.
  - 🔋 Streamlined battery telemetry (background calculation without intrusive formula cards).
  - 🖥️ Fixed full-screen pixel diagnostics scaling on Windows 10/11 high-DPI displays.
  - ⚡ Eliminated page reload stutter with seamless in-place background metric updates.
  - ⚡ Optimized system audit speed from ~18s down to 5.0s.

- **v1.5.0**
  - Added online specification cross-referencing.
  - Introduced trackpad drawing canvas and FPS checker.
  - Added HTML and JSON report export engine.

---

## 📋 System Requirements

- **Operating System**: Windows 10 or Windows 11 (64-bit)
- **Architecture**: x86_64 / AMD64
- **Dependencies**: None (self-contained executable includes all required libraries and assets)
- **Disk Space**: ~150 MB

---

## 👤 Author

**Created by Iqam Ifthikar**

Contributions, issue reports, and feature requests are welcome! Feel free to open an issue or submit a pull request.
