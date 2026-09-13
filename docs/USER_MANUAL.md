# CheckMe v1.6 - Official User Manual & Operating Guide
**Software Version:** 1.6  
**Developer:** Iqam Ifthikar  
**Platform:** Windows 10 & Windows 11 (x64)

---

## 1. Introduction

**CheckMe v1.5** is a comprehensive, standalone diagnostic and hardware auditing suite built for computer technicians, refurbishing centers, IT departments, and individuals verifying laptops and desktop PCs prior to purchase or client hand-off.

Traditionally, verifying a pre-owned or newly purchased computer required downloading and running multiple disparate utilities:
- One tool for CPU and Motherboard details
- A separate tool for battery health and wear levels
- A third tool for drive health and SMART telemetry
- Multiple browser-based testers for keyboard, trackpad, webcam, audio, and dead pixels

**CheckMe** unifies complete deep-level hardware inspection and live interactive functional hardware testing into a single, high-performance desktop application with zero external runtime dependencies.

---

## 2. Installation & Getting Started

### 2.1 One-Click Setup
CheckMe comes packaged as an all-in-one wizard installer: Setup.exe.

1. **Locate Setup.exe**: Double-click Setup.exe on any Windows 10 or 11 system.
2. **Setup Wizard Steps**:
   - **Welcome Screen**: Introduces CheckMe v1.5 and requirements.
   - **Automated Runtime Verification**: Scans the operating system for core dependencies; self-contained components are verified automatically.
   - **Destination Selection**: Installs to C:\Program Files\CheckMe (or user-chosen directory).
   - **Desktop Shortcut Option**: Optionally places a high-resolution shortcut on your Windows desktop.
   - **Installation Progress**: Installs silently without terminal windows or console spam.
   - **Completion**: Click **Finish** to automatically launch CheckMe v1.5.

### 2.2 Portable / Standalone Execution
CheckMe can also be deployed directly from a USB flash drive without prior installation:
- Navigate to the CheckMe folder and execute CheckMe.exe.
- All background diagnostic telemetry queries run natively via Win32 API, DXDIAG, and WMI without triggering visible PowerShell console windows.

---

## 3. Navigating the Interface

The CheckMe interface is organized into 10 purpose-built diagnostic views accessible via the responsive left navigation sidebar:

| Tab Icon | View Name | Diagnostic Purpose |
| :--- | :--- | :--- |
| ?? | **System** | OS edition, build, BIOS POST time, UEFI mode, DirectX, Machine GUID, DPI |
| ? | **CPU** | Processor model, microarchitecture, cores, threads, clock speeds, L1/L2/L3 cache |
| ?? | **RAM** | Total RAM, module breakdowns, DDR generation, frequency, timings, slots |
| ?? | **GPU & Display** | GPU model, DXDIAG display memory (Dedicated/Shared), WDDM, Feature Levels, monitors |
| ?? | **Storage** | Physical drives, bus types (NVMe/SATA), partitions, wear/health, free space |
| ?? | **Battery** | Design capacity, current full charge, health percentage, wear, charge cycles |
| ?? | **Online Specs** | Automated online technical specification lookup for system model |
| ??? | **Hardware Tests** | Interactive keyboard matrix, trackpad, microphone, speakers, webcam, FPS benchmark |
| ??? | **Screen Test** | Fullscreen 5-color dead/stuck pixel and backlight bleed inspection |
| ?? | **Summary & Export** | Executive technical audit sheet and one-click JSON / HTML audit report generation |

---

## 4. Hardware Inspection Tabs (Detailed Guide)

### 4.1 System Overview
- **Device Identity**: Displays machine name, manufacturer (e.g., HP, Dell, Lenovo), product model number, and motherboard SKU.
- **Operating System**: Exact Windows edition (Home, Pro, Enterprise), build number (e.g., 22631), kernel architecture (64-bit), and installation date.
- **BIOS & Boot**: BIOS vendor, version string, release date, firmware boot mode (**UEFI** vs. Legacy BIOS), and **BIOS POST Time** (seconds taken from power button to Windows kernel).
- **Subsystem Metrics**: DirectX runtime version (DirectX 12), Machine GUID, System DPI scale factor (e.g., 100% / 96 DPI), PageFile allocation, and Miracast wireless display support.

### 4.2 CPU (Processor)
- **Processor Title**: Complete brand string (e.g., Intel(R) Core(TM) i5-1035G1 CPU @ 1.00GHz).
- **Core Topology**: Total physical cores and logical processors (hyperthreading threads).
- **Clock Speeds**: Base frequency and maximum rated turbo clock speed.
- **Cache Hierarchy**: Accurate extraction of L1 Data, L1 Instruction, L2 Cache, and shared L3 Smart Cache.
- **Architecture**: Instruction set support, virtualization status (VT-x / AMD-V), and processor socket identifier.

### 4.3 RAM (Memory)
- **Global Memory**: Total installed physical memory (e.g., 16.0 GB), currently used memory, and available memory with live percentage meters.
- **Physical Slots**: Used memory slots vs. maximum supported motherboard slots (e.g., Slot 1 of 2 Used).
- **Per-Module Details**: For each installed DIMM/SO-DIMM:
  - Manufacturer (Samsung, Micron, Kingston, SK Hynix, Crucial, etc.)
  - Capacity (e.g., 8192 MB / 8 GB)
  - Memory Type (DDR4, DDR5, LPDDR4x)
  - Speed / Clock Frequency (e.g., 3200 MHz, 2667 MHz)
  - Form Factor (SO-DIMM for laptops, DIMM for desktop motherboards)
  - Part Number and Serial Number for counterfeit verification

### 4.4 GPU & Display (Graphics)
- **GPU Adapters**: Lists both Integrated Graphics (iGPU) and Discrete Graphics (dGPU) if equipped.
- **DXDIAG Memory Telemetry**:
  - **Total Available Graphics Memory**: Aggregated usable memory space.
  - **Dedicated Video Memory (VRAM)**: On-chip hardware VRAM reserved exclusively for the GPU.
  - **Shared System Memory**: Dynamic system RAM accessible to the graphics subsystem.
- **Driver & Subsystem**: Driver version, driver date, WDDM version (e.g., WDDM 2.7), Driver Model DDI (DirectX 12), and Direct3D Feature Levels (e.g., 12_1, 12_0, 11_1, 11_0).
- **Connected Displays**: Detects every attached panel (built-in eDP laptop screen, external HDMI/DisplayPort monitors, or connected TVs) with active resolution, refresh rate (Hz), color depth (32-bit), and desktop coordinate layout.

### 4.5 Storage (Drives & Volumes)
- **Physical Disks**: Drive model string, interface bus type (**NVMe SSD**, **SATA SSD**, or **HDD**), and total raw disk capacity.
- **Health & SMART Status**: Windows drive status (OK / Degraded / Pred Fail) and SMART readiness.
- **Partition Map**: Volume letters (C:, D:, etc.), filesystem types (NTFS, FAT32, exFAT), used space, free space, and dynamic storage capacity bars.

### 4.6 Battery Health & Power Subsystem
*Critical for laptop verification before purchase or hand-off.*
- **Factory Design Capacity**: The exact milliwatt-hour (mWh) capacity the battery held when it left the factory floor (e.g., 68,005 mWh).
- **Current Full Charge Capacity**: The maximum energy the battery can chemically store today (e.g., 55,997 mWh).
- **True Battery Health Score**: Real-world chemical retention calculated as (Full Charge / Design Capacity) * 100 (e.g., **82.3% Health**).
- **Wear Level**: The percentage of factory capacity permanently lost due to chemical aging (e.g., **17.7% Wear**).
- **Operational Metrics**: Real-time charging status (Charging, Discharging, AC Connected), current charge percentage, power chemistry (Lithium-Ion / LiPo), and logged recharge cycle counts.

### 4.7 Online Model Specs
- When an active internet connection is detected, CheckMe queries the system manufacturer model database online to display official baseline specifications.
- **Discreet Reference**: Presented in a non-intrusive card layout for cross-referencing factory upgrades or swapped components.

---

## 5. Interactive Hardware Testing Suite

### 5.1 Keyboard Tester
- Displays a visual 84-key / 104-key virtual keyboard matrix.
- **Real-Time Actuation**: Press any key on the laptop or keyboard. As keys register, their virtual counterpart turns bright emerald green.
- **Sticky / Ghosting Check**: Rapidly identify dead keys, ghost keys, or unresponsive modifier keys (Fn, Ctrl, Alt, Windows, Shift).
- **Reset Button**: Clears the matrix to repeat testing after cleaning or repair.

### 5.2 Trackpad & Mouse Tester
- Interactive drawing canvas.
- Tests multi-touch dragging, continuous cursor tracking, left-click, right-click, and middle-click actuation.
- Detects erratic jitter, dead zones on the trackpad surface, or faulty click switches.

### 5.3 Audio & Microphone Loopback
- **Speaker Frequency Generator**: Plays balanced left/right acoustic sine tones to test stereo balance, volume output, and physical speaker cone distortion or crackling.
- **Microphone Peak VU Meter**: Real-time microphone capture meter. Speak into the microphone to verify input sensitivity, dynamic range, and ambient noise isolation.

### 5.4 Live Webcam Preview
- Direct camera feed initialization using Windows Media Subsystem.
- Displays live 30 FPS / 60 FPS video preview.
- Verifies camera sensor functionality, autofocus, exposure, and physical privacy shutter status.

### 5.5 Real-Time FPS Benchmark
- Renders an interactive, hardware-accelerated dynamic scene.
- Gauges rendering framerates (FPS), frame time consistency, and graphics pipeline stability under load.

---

## 6. Dead Pixel & Backlight Screen Test

Panel flaws and backlight bleeding are frequently missed during routine inspection:
1. Click **Screen Test** and select **Start Fullscreen Test**.
2. The display transitions into borderless fullscreen mode.
3. CheckMe cycles through five calibrated solid color test patterns:
   - **Solid White**: Detects dead sub-pixels, dark spots, dust under the polarizer, and uneven backlight distribution.
   - **Solid Black**: Detects stuck bright pixels, hot pixels, and edge backlight bleeding / IPS glow.
   - **Solid Red**: Detects dead red sub-pixels.
   - **Solid Green**: Detects dead green sub-pixels.
   - **Solid Blue**: Detects dead blue sub-pixels.
4. **Navigation**: Click anywhere on the screen or press the **Spacebar** to advance to the next color; press **Escape** (Esc) at any time to return to the dashboard.

---

## 7. Generating & Exporting Audit Reports

From the **Summary & Export** tab:
1. Review the aggregated high-level technical summary card.
2. Click **Export HTML Report** to generate a beautifully styled, print-ready inspection certificate complete with timestamps, machine serials, hardware specs, and test results.
3. Click **Export JSON Report** for raw structured data suitable for ERP systems, inventory databases, or automated ticketing workflows.
4. Reports include a verifiable digital audit trail and creator attribution: Created by Iqam Ifthikar V 1.5.

---

## 8. Technical Specifications & Requirements

- **Supported Operating Systems**: Windows 11 (21H2, 22H2, 23H2, 24H2) & Windows 10 (1809+) 64-bit.
- **Processor Architecture**: x86-64 / AMD64.
- **Display Compatibility**: Fully responsive across resolutions from standard 1366x768 laptop panels up to 4K / UHD monitors.
- **Runtime Footprint**: Zero third-party prerequisites; fully self-contained portable executable.
