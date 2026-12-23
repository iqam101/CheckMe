# How CheckMe works

The window is a local HTML page in Microsoft WebView2, hosted by Python with pywebview.

```
main.py              window and start-up
src/api.py           functions the page can call
src/presenter.py     scan data to labelled sections, shared by the page and the report
src/report.py        exported HTML report
src/updater.py       GitHub release check, download, verification
src/installer.py     install, update and uninstall; setup_wizard.py is its window
src/hardware/        collectors; audit_manager.py runs them and scores the result
src/web/             the interface
```

A scan runs three PowerShell processes in parallel for CIM data; everything else is a direct Windows call. An unknown value is `None` from collector to screen. Collectors must not substitute a default.

## Where values come from

| Value | Source |
| --- | --- |
| Battery health | `FullChargedCapacity ÷ DesignedCapacity × 100`, both as the battery reports them now |
| Installed memory | Sum of the modules in `Win32_PhysicalMemory` |
| Memory maker | JEDEC manufacturer code; codes not in the list are shown as they are |
| Live clock | Rated clock × the `% Processor Performance` counter |
| Processor use | `% Processor Utility`, the figure Task Manager uses |
| Virtualisation | Hypervisor present, or the firmware flag when none is running |
| Drive type and health | `Get-PhysicalDisk` |
| Drive wear, temperature, hours | `Get-StorageReliabilityCounter` (administrator only) |
| Graphics memory | DXGI adapter description |
| Screen size and native resolution | The screen's EDID, matched by its exact device path |
| Wi-Fi link | Native Wifi API |
| Bluetooth connected | `DEVPKEY_Device_IsConnected` |
| Boot mode | `GetFirmwareType` |
| TPM | TPM Base Services |
| Activation | `SoftwareLicensingProduct` |

Not shown, because Windows does not provide it reliably to ordinary apps: processor temperature and most fan speeds. Mainboard thermal zones are listed under their own names.

## Updates

1. The app reads `releases/latest` from the GitHub API and compares version numbers.
2. It downloads `CheckMe-Setup.exe` from this repository only, and requires the size and SHA-256 to match the release.
3. It starts the installer with `--update DIR --pid N` and closes.
4. The installer waits, copies the new files beside the old ones and swaps them. If any step fails, the old version is put back.
