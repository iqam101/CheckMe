# CheckMe

![Version](https://img.shields.io/github/v/release/iqam101/CheckMe?color=ff6a00&label=version)
![Platform](https://img.shields.io/badge/Windows-10%20%7C%2011%20(64--bit)-333)
![License](https://img.shields.io/badge/license-MIT-333)

CheckMe reads a Windows computer's hardware, tests it by hand, and writes a report you can print or send. Use it before buying a used laptop, or to find out what is wrong with one.

![Overview](screenshots/overview.png)

## Install

1. Download **CheckMe-Setup.exe** from the [latest release](https://github.com/iqam101/CheckMe/releases/latest).
2. Run it. It installs for your account only and needs no administrator rights.

The installer is not code-signed, so Windows SmartScreen may ask you to confirm. Each release page lists the file's SHA-256.

**Updating:** use **Check for updates** in the app. It downloads the new version, checks it against the SHA-256 GitHub publishes, installs it and reopens. Version 1.6.0 has no update button, so install 2.0.0 over it once.

## What it shows

| Page | Contents |
| --- | --- |
| Overview | A score out of 100, with the cost of every finding |
| Processor & memory | Cores, cache, virtualisation, and each memory module's size, rated speed, actual speed and maker |
| Battery | Health from the battery's own full and design capacities, cycles, voltage |
| Storage | Drives, health, space; wear, temperature and hours when scanned as administrator |
| Graphics & screens | Graphics adapters and memory, each screen's size, native and current resolution |
| Network & devices | Wi-Fi link, wired network, Bluetooth, cameras, audio, cooling |
| System | Windows version and activation, BIOS, Secure Boot, TPM, mainboard |
| Live | Processor, memory, disk, network and battery, once a second |
| Hardware tests | Keyboard, trackpad, screen, camera, microphone and speakers |

| Battery | Hardware tests |
| --- | --- |
| ![Battery](screenshots/battery.png) | ![Hardware tests](screenshots/tests.png) |

| Live | Light mode |
| --- | --- |
| ![Live](screenshots/live.png) | ![Light mode](screenshots/light.png) |

## Accuracy

CheckMe never fills a gap with a guess. If Windows does not report a value, the app says **Not reported** and leaves it out of the score. It does not show a processor temperature, because Windows does not give ordinary apps that sensor. [How each value is read](docs/SYSTEM_DOCUMENTATION.md).

CheckMe goes online only to check for updates and, during installation, to fetch Microsoft WebView2 if it is missing. Scan results stay on the computer.

## Run from source

Needs Python 3.12.

```powershell
git clone https://github.com/iqam101/CheckMe.git
cd CheckMe
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

`build.bat` builds the app into `dist\CheckMe` and the installer into `dist\CheckMe-Setup.exe`.

To release: change `VERSION` in `src/version.py`, build, then publish a GitHub release tagged `vX.Y.Z` with `CheckMe-Setup.exe` attached. Installed copies find it by themselves.

## Author

[Iqam Ifthikar](https://iqam-ifthikar-portfolio.vercel.app/). Issues and pull requests are welcome.
