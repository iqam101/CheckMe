# CheckMe v1.6 — Technical System Documentation

**Created by - Iqam Ifthikar**  

---

## 1. Executive Summary & Problem Statement

### The Problem
When evaluating, purchasing, refurbishing, or diagnosing a Windows laptop or desktop PC, technicians, repair shops, and computer buyers traditionally faced a frustrating ordeal: **tool fragmentation**. To obtain a complete picture of a machine's hardware and health, one had to download, install, or carry half a dozen separate utilities:
1. **CPU-Z** for CPU clock speeds, multiplier, cache levels, and RAM timings.
2. **HWMonitor / AIDA64** for thermals, voltages, and cooling fans.
3. **CrystalDiskInfo** for NVMe SSD vs. SATA drive SMART health and transfer speeds.
4. **BatteryInfoView / powercfg** for battery wear and design capacity.
5. **DxDiag** for DirectX versions, display memory allocations, and multi-monitor output.
6. **Online Web Testers** for keyboard key matrix, webcam live stream, and microphone checks.

This fragmented workflow was cumbersome, time-consuming, prone to adware bundled in free utilities, and frequently left users confused by conflicting metrics.

### The Solution: CheckMe v1.5
**CheckMe v1.5** is an all-in-one, portable, standalone hardware auditing and diagnostic suite engineered specifically for Windows systems. It brings together low-level hardware inspection, real-time telemetry, interactive physical component tests, and dynamic online factory specification lookup into a unified, dark-themed user interface.

With **zero mandatory prerequisites**, **zero PowerShell console flashes**, and the ability to run directly from a USB flash drive or via a single double-clickable installer (Setup.exe), CheckMe provides an instant, definitive audit of any Windows computer in under 3 seconds.

---

## 2. System Architecture & Engineering Design

`
+-------------------------------------------------------------------------+
|                              CheckMe v1.5                               |
|                  CustomTkinter Modern Reactive GUI                      |
+------------------------------------+------------------------------------+
|            Navigation              |            Views Container         |
|  - System Overview & Scorecard     |  - OverviewView                    |
|  - Online Model Specs              |  - OnlineSpecsView                 |
|  - Processor & Memory (SPD)        |  - CpuRamView                      |
|  - Battery Health & Power          |  - BatteryView                     |
|  - Storage Drives & NVMe           |  - StorageView                     |
|  - Graphics (GPU) & Displays       |  - GpuDisplayView                  |
|  - Wireless, Fan & Ports           |  - ConnectivityTechView            |
|  - Windows & Motherboard BIOS      |  - BoardOsView                     |
|  - Real-Time Performance           |  - PerformanceView                 |
|  - Hardware Diagnostics & Tests    |  - TestsView                       |
+------------------------------------+------------------------------------+
                                      |
         +----------------------------+----------------------------+
         |                                                         |
+--------v----------------------+             +--------------------v------+
| Hardware Audit Engine         |             | Real-Time Background      |
| (Multi-Threaded Concurrent)   |             | Telemetry Sampler         |
+-------------------------------+             +---------------------------+
| - SystemAuditor               |             | - PerformanceMonitor      |
| - WMI / CIM Query Engine      |             | - Non-blocking daemon     |
| - ACPI Firmware Parser        |             | - O(1) CPU/RAM/Disk cache |
| - Native Windows Registry     |             +---------------------------+
| - Silent Subprocess Pipeline  |
| - Web Knowledge Search        |
+-------------------------------+
`

### Core Architecture Highlights:
1. **Concurrent Multi-Threaded Audit (SystemAuditor)**:
   - Hardware discovery executes across a ThreadPoolExecutor with 9 parallel worker threads. Subsystems (CPU, RAM, Disks, GPU, Battery, BIOS, Wi-Fi, Audio) are audited simultaneously, reducing total system scan time from ~14 seconds down to under 2.5 seconds.
2. **100% Silent Subprocess Execution (get_silent_subprocess_flags)**:
   - Every PowerShell, WMI, CIM, and powercfg invocation is configured with STARTUPINFO(wShowWindow=SW_HIDE) and CREATE_NO_WINDOW (0x08000000). This completely prevents disruptive black command prompt flashes.
3. **Non-Blocking Telemetry Daemon (PerformanceMonitor)**:
   - Real-time CPU, RAM, Disk I/O, and Network throughput sampling runs on a dedicated background daemon thread. The main Tkinter GUI loop reads an in-memory cache in 0.0001 ms, ensuring perfectly smooth window dragging and zero UI stutter.
4. **Adaptive Responsive Geometry**:
   - Automatically detects screen resolution. On standard 1366x768 or 1280x800 laptop screens, the window dimensions adjust to 1060 x 630 px with >= 45 px taskbar clearance, preventing any sinking behind the Windows taskbar.
5. **Standalone Portability**:
   - Bundled with its own isolated Python runtime, CustomTkinter, OpenCV video pipeline, and Windows libraries via PyInstaller. Can be executed directly from a USB stick without installation.

---

## 3. Module-by-Module Functional Deep Dive

### Module 1: System Overview & Health Scorecard (OverviewView)
- **Purpose**: Gives an instant high-level verdict on system health, key hardware components, and positive vs. warning points.
- **Key Capabilities**:
  - **Automated 100-Point Hardware Scorecard**: Evaluates CPU tier, RAM capacity, NVMe vs. SATA drive types, battery capacity retention, active cooling presence, and Windows genuine activation.
  - **Color-Coded Status Badge**:
    - 90 - 100: **A+ (EXCELLENT CONDITION)** — Emerald Green
    - 75 - 89: **A (GOOD CONDITION)** — Blue
    - 60 - 74: **B (FAIR / NORMAL WEAR)** — Amber
    - < 60: **C (ATTENTION NEEDED)** — Red
  - **Two-Column Analysis**: Displays 'Positive Highlights' alongside 'Diagnostic Findings / Notes'.
  - **8 Quick Metric Summary Cards**: Machine Identity, CPU, RAM, Battery Health, Storage, GPU, Motherboard/BIOS, and Windows OS.

---

### Module 2: Online Model Specifications (OnlineSpecsView)
- **Purpose**: Bridges local hardware detection with cloud intelligence to cross-reference factory specifications.
- **Key Capabilities**:
  - **Automatic Connectivity Detection**: Instantly checks Internet accessibility via lightweight socket pinging.
  - **Dynamic Manufacturer Spec Lookup**: Queries online knowledge indexes using the laptop exact OEM brand, model, and SKU (e.g. *Dell Inc. Latitude 3490*).
  - **Technical Limit Indicators**:
    - Maximum Supported Memory (e.g. *Up to 32 GB DDR4-2400 via 2 SODIMM slots*).
    - Storage Form Factors (e.g. *M.2 2280 PCIe NVMe Gen3x4 + 2.5-inch SATA III Bay*).
    - Factory Display Panels (e.g. *14.0-inch HD 1366x768 Anti-Glare or FHD IPS 1920x1080*).
    - Standard I/O Port Layout (e.g. *USB Type-C with DisplayPort, HDMI 1.4, VGA, RJ-45 Gigabit*).
    - Factory Battery Options (*42 Wh 3-cell or 56 Wh 4-cell*).
  - **Subtle Disclaimer**: Clean, non-intrusive notification reminding technicians that online specs describe factory baselines and regional configurations.
  - **Direct Manufacturer Support Link**: One-click button to open the official OEM driver and manual portal.

---

### Module 3: Processor (CPU) & Memory (RAM) (CpuRamView)
- **Purpose**: Comprehensive architectural specifications for the processor and dual-channel memory subsystem.
- **Key Capabilities**:
  - **CPU Specifications**:
    - Processor Name, Marketing Specification, Family, Model, Stepping, and Revision.
    - Architectural Code Name (e.g. *Kaby Lake-R*), Process Technology (*14 nm*), Socket Type (*Socket 1356 FCBGA*).
    - Thermal Design Power (*Max TDP: 15.0 W*).
    - Core Voltage (VID), Multiplier (*x23.0*), and Bus Speed (*99.8 MHz*).
    - Supported Instruction Extensions banner: MMX, SSE 1-4.2, SSSE3, EM64T, AES, AVX, AVX2, FMA3.
    - Cache Hierarchy breakdown: L1 Data Cache (4 x 32 KB 8-way), L1 Instruction Cache (4 x 32 KB 8-way), L2 Cache (4 x 256 KB 4-way), and L3 Shared Cache (6 MB 12-way).
  - **Memory (RAM) General & Timings**:
    - Total Capacity, Memory Type (e.g. *DDR4*), and Channel Mode (*Dual-Channel 128-bit*).
    - DRAM Frequency (*1197.4 MHz*) and FSB:DRAM Ratio (*3:36*).
    - Complete Latency Timings Grid: CAS# Latency (CL 17.0), RAS# to CAS# Delay (tRCD 17), RAS# Precharge (tRP 17), Cycle Time (tRAS 39), Row Refresh Cycle Time (tRFC 420), and Command Rate (CR 2T).
  - **Per-Slot Serial Presence Detect (SPD) Modules**:
    - Individual physical slot details: Module Manufacturer (*SK Hynix*), Part Number (*HMA81GS6AFR8N-UH*), Serial Number, Rank (*Single Rank*), Module Voltage (*1.20 V*), and Manufacturing Date (*Week 30 / 2018*).

---

### Module 4: Battery Health & Power Analytics (BatteryView)
- **Purpose**: In-depth degradation analysis, true wear calculation, and state of charge.
- **Key Capabilities**:
  - **Desktop PC Auto-Detection**: If running on a desktop, displays an informative AC power card and bypasses battery wear calculations.
  - **Accurate Capacity Retention vs. Wear Level**:
    - Fixes the common Windows ACPI reporting flaw by parsing powercfg /batteryreport XML without namespace constraints.
    - Inspects historical design data: Retrieves initial factory capacity (*68,005 mWh*) and compares it to current maximum charge (*55,997 mWh*).
    - Accurately calculates: **82.3% Battery Health Retention** and **17.7% Physical Wear**.
  - **Dual Primary Meters**:
    - **Meter 1**: Permanent Physical Health Retention % with wear grade.
    - **Meter 2**: Live State of Charge (e.g. *98% Plugged In / AC Power*).
  - **6 Key Metrics Technical Grid**:
    - Factory Rated Design Capacity (68,005 mWh).
    - Full Charge Capacity (55,997 mWh).
    - Real-Time Remaining Stored Energy (55,434 mWh).
    - Permanent Wear Level % (17.7%).
    - Battery Cycle Count.
    - ACPI Bus Terminal Voltage (17.00 V).
  - **Technical Guidance Banner**: Clearly distinguishes temporary charge percentage from irreversible chemical battery degradation.

---

### Module 5: Storage Drives & SMART Analytics (StorageView)
- **Purpose**: Audits internal and external physical storage drives, partition allocations, and SMART health status.
- **Key Capabilities**:
  - **Drive Classification**: Differentiates between ultra-fast NVMe M.2 PCIe SSDs, standard 2.5-inch SATA SSDs, mechanical HDDs, and removable USB drives.
  - **Disk Health & Lifetime Telemetry**:
    - SMART Health Status (*Good / Healthy / Caution*).
    - Media Form Factor and Interface Type (NVMe vs. SATA III).
    - Read/Write throughput benchmark telemetry.
  - **Partition Mapping**:
    - Detailed breakdown of all drive letters (C:, D:, E:), file systems (NTFS / FAT32), used capacity, and free space with progress bars.

---

### Module 6: Graphics (GPU), DirectX & Display Screens (GpuDisplayView)
- **Purpose**: Complete graphics hardware, VRAM breakdown, driver models, and connected monitor capabilities.
- **Key Capabilities**:
  - **GPU Hardware Cards**:
    - Identifies integrated graphics (e.g. *Intel UHD Graphics 620*) vs. dedicated GPUs (*NVIDIA GeForce / RTX, AMD Radeon*).
    - VRAM Allocation: Dedicated Video Memory (128 MB), Shared System RAM (8,139 MB), and Total Display Memory (8,267 MB).
    - Driver Details: Driver Version (*27.20.100.9664*), Driver Date (*06/01/2021*), and Driver Model (*WDDM 2.7*).
    - Direct3D DDI Version: *DDI 12 (DirectX 12)*.
    - Hardware-Accelerated GPU Scheduling (HWSch) status.
  - **Direct3D Feature Levels Card (from DXDIAG)**:
    - Lists supported DirectX feature levels: 12_1, 12_0, 11_1, 11_0, 10_1, 10_0, 9_3, 9_2, 9_1.
    - DirectDraw, Direct3D Acceleration, and AGP status.
  - **Multi-Monitor Display Detection**:
    - **Display #1 (Primary)**: *Generic PnP Monitor (CMN14C3)* — 1366 x 768 @ 60.003 Hz, Internal eDP Laptop Panel, 270 nits.
    - **Display #2 (External)**: *SONY TV (SNY2A01)* — 1360 x 768 @ 60.015 Hz, External DisplayPort / HDMI, Extend mode.

---

### Module 7: Wireless, Cooling Fan & Expansion Ports (ConnectivityTechView)
- **Purpose**: Audits networking interfaces, active cooling mechanisms, and physical I/O ports.
- **Key Capabilities**:
  - **Wi-Fi & Bluetooth Radios**:
    - Wi-Fi Adapter Model (*Qualcomm QCA61x4A 802.11ac Wireless Adapter*), MAC address, and connection link speed.
    - Bluetooth Radio version and transceiver status.
  - **Active Cooling Fan & Thermal Zones**:
    - Detects whether the machine features an active internal cooling fan.
    - Real-time thermal zone temperature readings (in deg C).
  - **Ethernet & LAN**:
    - Realtek Gigabit Ethernet controller link status and duplex mode.
  - **Technical I/O & Hardware Inventory**:
    - Integrated webcam hardware ID, microphone array audio codec (*Realtek ALC256*), and USB 3.0 controller details.

---

### Module 8: Windows OS & Motherboard BIOS (BoardOsView)
- **Purpose**: Validates genuine Windows licensing, operating system build metadata, motherboard architecture, and BIOS startup time.
- **Key Capabilities**:
  - **Windows OS & Licensing**:
    - Windows Edition (e.g. *Windows 10 Pro 64-bit*), Version, and Build (*Build 19045, Lab 19041.vb_release*).
    - Official License Activation Status (*Permanently Activated Genuine Digital Entitlement*).
    - Unique Windows Product ID and Machine GUID ({1E43547A-92C1-4615-A9D0-02F87561B179}).
    - Windows Page File Allocation (17.0 GB allocated, 281 MB in use).
    - System DPI Scaling (*96 DPI, 100%*), Miracast support (*Available, with HDCP*), and Windows Directory (C:\Windows).
  - **Motherboard & BIOS Firmware**:
    - Board Manufacturer (*Dell Inc.*), Model (*0YYJ8V*), Chipset (*Intel Kaby Lake Rev 08*), Southbridge (*Intel Coffee Lake-U/Y PCH*), and Bus Specs (*PCI-Express 3.0*).
    - **Last BIOS Boot Time (POST Time)**: Dynamically queried from Windows kernel registry (FwPOSTTime) -> **8.7 seconds**.
    - BIOS Version (*1.26.0*), BIOS Type (*UEFI*), SMBIOS Version (*3.1.0*), and Release Date (*06/13/2023*).
    - Motherboard Expansion Slots list.

---

### Module 9: Real-Time Performance & Resource Monitor (PerformanceView)
- **Purpose**: Live Task-Manager-style resource consumption monitoring with zero UI lag.
- **Key Capabilities**:
  - **Live CPU Utilization**: Real-time overall processor usage % gauge.
  - **Live RAM Consumption**: Used GB vs. Total GB and current percentage.
  - **Real-Time Disk Throughput**: Live disk read and write speeds in MB/s.
  - **Real-Time Network Activity**: Live upload and download speeds in KB/s.
  - **System Process & Thread Count**: Rapid O(1) process counter.
  - **System Uptime**: Days, hours, minutes, and seconds elapsed since last boot.

---

### Module 10: Interactive Hardware Diagnostics Suite (TestsView)
- **Purpose**: Hands-on interactive physical testing tools to verify that input, output, audio, and visual components work flawlessly.
- **Tools Included**:
  1. **Trackpad & Gesture Drawing Area**:
     - Interactive high-resolution tracking canvas with live coordinate readout (X, Y).
     - Visual illuminate buttons for Left Click, Right Click, Middle Click, Double Click, Scroll Up, and Scroll Down.
  2. **Physical Keyboard Key Matrix Tester**:
     - Full virtual 84-key keyboard rendering with persistent key illumination on keydown.
     - Tested keys counter and one-click Reset button to check for dead or ghosting keys.
  3. **Integrated Webcam Live Preview**:
     - Live video stream with thread-safe canvas updating (no memory leaks or flicker).
     - DirectShow (CAP_DSHOW), Media Foundation (CAP_MSMF), and default OpenCV backend fallbacks.
     - Camera switcher toggle button for dual-camera systems.
  4. **Microphone Voice Record & Playback**:
     - Records a 3-second live audio voice sample from the microphone array.
     - Immediate acoustic playback through speakers to verify both the microphone and audio DAC.
  5. **Stereo Speaker Acoustic Chime**:
     - Independent left speaker tone (600 Hz), right speaker tone (1000 Hz), and 4-note ascending stereo chime to detect blown or rattling speaker cones.
  6. **Real-Time GPU FPS & Gaming Stress Benchmark (FpsBenchmarkModal)**:
     - Real-time 3D particle swarm combined with a rotating perspective-projected 3D wireframe cube.
     - Live FPS counter, Frame Latency in milliseconds, Min FPS, Avg FPS, and Max FPS.
     - Interactive Workload Stress Slider (100 to 1,500 3D objects).
     - Hardware performance rating: *Ultra Gaming (120+ FPS)*, *Smooth 60 FPS*, *Playable (30-60 FPS)*, or *Integrated Baseline*.
  7. **Pure White Screen Pixel Test (PureWhiteScreenWindow)**:
     - Fullscreen 100% white (#FFFFFF) display with cursor hidden.
     - Auto-fading instruction banner (fades after 3.5s for an unobstructed view).
     - Purpose: Instantly reveals dead black sub-pixels, stuck color sub-pixels, trapped dust, and yellow backlight pressure hotspots. Press ESC or click to exit.
  8. **Multi-Color Screen Diagnostic Suite (DeadPixelWindow)**:
     - Fullscreen cycle through Pure White, Pure Black (for IPS corner backlight bleed), Pure Red, Green, Blue, Grayscale 256-step gradient, and micro-text font sharpness clarity.

---

## 4. Report Generation Engine (
eport_exporter.py)

CheckMe includes an automated HTML diagnostic report generation engine:
- **One-Click Export**: Generates a self-contained, responsive HTML inspection report.
- **Print & PDF Ready**: Styled with clean CSS media queries (@media print) so technicians can print or save to PDF for customers.
- **Includes**: Overall hardware scorecard, positive highlights, diagnostic findings, detailed component tables, and timestamped machine signatures.

---

## 5. Deployment Options

1. **Standalone Portable Folder (dist\CheckMe\CheckMe.exe)**:
   - Total package size: ~154 MB.
   - Can be copied to any USB flash drive and executed directly on any Windows 10/11 computer without installing Python or dependencies.
2. **Single-File Setup Installer (Setup.exe)**:
   - Size: **107.5 MB**.
   - Interactive setup wizard that extracts CheckMe to %LOCALAPPDATA%\Programs\CheckMe, silently creates Desktop and Start Menu shortcuts, and launches the application upon clicking 'Finish'.
