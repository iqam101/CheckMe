"""One firmware/WMI snapshot per scan.

Starting powershell.exe is CPU-bound and costs about a second, so launching one per
query is slow and, run together, starves the queries into timing out. The scan uses
exactly three processes instead, split so that the slow providers (storage, licensing)
do not hold up the quick ones.

CIM classes are queried directly rather than through Get-PhysicalDisk, Get-NetAdapter
or Get-PnpDevice: those cmdlets load script modules that take seconds, and they return
display strings where the classes return the documented numeric codes.

`fragment()` lets a collector work from the snapshot or, given None, on its own.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from .utils import run_powershell_json

_STORAGE = "-Namespace root/Microsoft/Windows/Storage"


def _cim(cls: str, props: str, extra: str = "") -> str:
    return f"Get-CimInstance {extra} {cls} | Select-Object {props}"


GROUPS: List[Dict[str, str]] = [
    {
        "computer_system": _cim("Win32_ComputerSystem",
                                "Manufacturer, Model, SystemType, SystemSKUNumber, HypervisorPresent, PCSystemType"),
        "operating_system": _cim("Win32_OperatingSystem",
                                 "Caption, Version, BuildNumber, OSArchitecture, InstallDate"),
        "bios": _cim("Win32_BIOS", "Manufacturer, SMBIOSBIOSVersion, ReleaseDate, SerialNumber, "
                                   "SMBIOSMajorVersion, SMBIOSMinorVersion"),
        "memory_array": _cim("Win32_PhysicalMemoryArray", "MemoryDevices, MaxCapacity, MaxCapacityEx"),
        "memory_modules": _cim("Win32_PhysicalMemory",
                               "DeviceLocator, BankLabel, Manufacturer, PartNumber, Capacity, Speed, "
                               "ConfiguredClockSpeed, SMBIOSMemoryType, FormFactor, SerialNumber"),
        "battery": _cim("Win32_Battery", "Name, EstimatedChargeRemaining, DeviceID"),
        "battery_status": _cim("BatteryStatus", "RemainingCapacity, Voltage, PowerOnline, Charging, "
                                                "Discharging, DischargeRate, ChargeRate", "-Namespace root/wmi"),
        "battery_full_capacity": _cim("BatteryFullChargedCapacity", "FullChargedCapacity", "-Namespace root/wmi"),
        "video_controllers": _cim("Win32_VideoController",
                                  "Name, AdapterCompatibility, AdapterRAM, DriverVersion, DriverDate, VideoProcessor, "
                                  "CurrentHorizontalResolution, CurrentVerticalResolution, CurrentRefreshRate, "
                                  "CurrentBitsPerPixel, Status, PNPDeviceID"),
        "baseboard": _cim("Win32_BaseBoard", "Manufacturer, Product, SerialNumber, Version"),
        "port_connectors": _cim("Win32_PortConnector", "InternalReferenceDesignator, ExternalReferenceDesignator"),
        "system_slots": _cim("Win32_SystemSlot", "SlotDesignation, CurrentUsage, Description"),
        "fan": _cim("Win32_Fan", "Name, Description, ActiveCooling, DesiredSpeed"),
        "monitor_links": _cim("WmiMonitorConnectionParams", "InstanceName, VideoOutputTechnology", "-Namespace root/wmi"),
        "monitor_sizes": _cim("WmiMonitorBasicDisplayParams",
                              "InstanceName, MaxHorizontalImageSize, MaxVerticalImageSize", "-Namespace root/wmi"),
    },
    {
        "physical_disks": _cim("MSFT_PhysicalDisk", "DeviceId, FriendlyName, MediaType, BusType, SerialNumber, "
                                                    "HealthStatus, Size, FirmwareVersion", _STORAGE),
        "disks": _cim("MSFT_Disk", "Number, FriendlyName, HealthStatus, IsOffline, BusType, Size, SerialNumber",
                      _STORAGE),
        "partitions": _cim("MSFT_Partition", "DiskNumber, DriveLetter", _STORAGE)
                      + " | Where-Object { [int]$_.DriveLetter -ne 0 }",
        # Wear, temperature and hours are only readable by an administrator.
        "reliability": ("if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent())"
                        ".IsInRole('Administrators')) { Get-CimInstance " + _STORAGE + " MSFT_PhysicalDisk | "
                        "ForEach-Object { $d = $_; Get-CimAssociatedInstance -InputObject $d "
                        "-ResultClassName MSFT_StorageReliabilityCounter | "
                        "Select-Object @{n='DeviceId';e={$d.DeviceId}}, Temperature, Wear, PowerOnHours, "
                        "ReadErrorsUncorrected, WriteErrorsUncorrected } }"),
        "net_adapters": _cim("MSFT_NetAdapter", "Name, InterfaceDescription, NdisPhysicalMedium, MediaConnectState, "
                                                "PermanentAddress, HardwareInterface, State",
                             "-Namespace root/StandardCimv2") + " | Where-Object { $_.HardwareInterface }",
        "processor": _cim("Win32_Processor", "Name, Manufacturer, MaxClockSpeed, NumberOfCores, "
                                             "NumberOfLogicalProcessors, L2CacheSize, L3CacheSize, SocketDesignation, "
                                             "VirtualizationFirmwareEnabled"),
        "cache": _cim("Win32_CacheMemory", "Purpose, Level, InstalledSize"),
        "thermal_zones": _cim("Win32_PerfFormattedData_Counters_ThermalZoneInformation",
                              "Name, Temperature, HighPrecisionTemperature"),
    },
    {
        "licensing": ('Get-CimInstance -Query "SELECT LicenseStatus, Description FROM SoftwareLicensingProduct '
                      "WHERE ApplicationID = '55c92734-d682-4d71-983e-d6ec3f16059f' "
                      'AND PartialProductKey IS NOT NULL" | Select-Object LicenseStatus, Description'),
        "pnp": ('Get-CimInstance -Query "SELECT Name, PNPClass, Status, PNPDeviceID, Present, ConfigManagerErrorCode '
                "FROM Win32_PnPEntity WHERE PNPClass='Camera' OR PNPClass='Image' OR PNPClass='AudioEndpoint' "
                "OR PNPClass='Bluetooth' OR PNPClass='USB' OR PNPClass='System'\" "
                "| Where-Object { $_.Present } "
                "| Select-Object Name, PNPClass, Status, PNPDeviceID, ConfigManagerErrorCode"),
    },
]

GROUP_TIMEOUT_S = 60


def _run(queries: Dict[str, str]) -> Dict[str, Any]:
    """Run queries in one process. A failing query yields nothing without sinking the rest."""
    body = "; ".join(f"$r['{key}'] = @(try {{ {expr} }} catch {{ }})" for key, expr in queries.items())
    script = f"$ErrorActionPreference = 'SilentlyContinue'; $r = @{{}}; {body}; $r"
    result = run_powershell_json(script, timeout=GROUP_TIMEOUT_S)
    return result if isinstance(result, dict) else {}


def collect_snapshot() -> Dict[str, Any]:
    with ThreadPoolExecutor(max_workers=len(GROUPS)) as pool:
        merged: Dict[str, Any] = {}
        for part in pool.map(_run, GROUPS):
            merged.update(part)
    return merged


def fragment(snapshot: Optional[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    """Records for one query, always as a list of dicts."""
    if snapshot is None:
        group = next((g for g in GROUPS if key in g), None)
        snapshot = _run({key: group[key]}) if group else {}
    data = snapshot.get(key) or []
    if isinstance(data, dict):
        data = [data]
    return [d for d in data if isinstance(d, dict)]


def first(snapshot: Optional[Dict[str, Any]], key: str) -> Dict[str, Any]:
    records = fragment(snapshot, key)
    return records[0] if records else {}
