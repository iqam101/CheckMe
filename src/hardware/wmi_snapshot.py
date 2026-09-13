"""Single-pass firmware/WMI snapshot.

Every collector in this package needs data from CIM/WMI. Asking for it one query at a
time means starting powershell.exe once per query, and starting powershell.exe is
expensive: roughly a second of CPU-bound .NET startup each time. Running those startups
concurrently makes it worse rather than better - on a four-core laptop eight parallel
PowerShell processes thrash each other badly enough that individual queries time out and
return nothing, which is what made battery health and Windows activation intermittently
report "not reported" during a full scan.

So the whole scan issues ONE PowerShell invocation that runs every query and returns a
single JSON document. Module load costs (the Storage and PnpDevice modules especially)
are paid once instead of repeatedly.

Each collector still works standalone: passing `snapshot=None` makes it fetch just the
fragment it needs, which keeps the one-minute battery refresh and any direct use cheap.
"""

from typing import Any, Dict, Optional

from .utils import run_powershell_json

# key -> PowerShell expression producing that key's value. Each is wrapped in @(...) so
# a single result still arrives as a list rather than collapsing to an object.
QUERIES: Dict[str, str] = {
    # --- system identity -----------------------------------------------------
    "computer_system": (
        "Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue | "
        "Select-Object Manufacturer, Model, SystemType, SystemSKUNumber"
    ),
    "operating_system": (
        "Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue | "
        "Select-Object Caption, Version, BuildNumber, OSArchitecture, InstallDate"
    ),
    "bios": (
        "Get-CimInstance Win32_BIOS -ErrorAction SilentlyContinue | "
        "Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate, SerialNumber, "
        "SMBIOSMajorVersion, SMBIOSMinorVersion"
    ),
    "licensing": (
        'Get-CimInstance -Query "SELECT LicenseStatus, Description FROM SoftwareLicensingProduct '
        "WHERE ApplicationID = '55c92734-d682-4d71-983e-d6ec3f16059f' AND PartialProductKey IS NOT NULL\" "
        "-ErrorAction SilentlyContinue | Select-Object -First 1 LicenseStatus, Description"
    ),

    # --- processor -----------------------------------------------------------
    "processor": (
        "Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | "
        "Select-Object Name, Manufacturer, MaxClockSpeed, NumberOfCores, NumberOfLogicalProcessors, "
        "L2CacheSize, L3CacheSize, SocketDesignation, Architecture, VirtualizationFirmwareEnabled"
    ),
    "cache": (
        "Get-CimInstance Win32_CacheMemory -ErrorAction SilentlyContinue | "
        "Select-Object Purpose, Level, InstalledSize"
    ),

    # --- memory --------------------------------------------------------------
    "memory_array": (
        "Get-CimInstance Win32_PhysicalMemoryArray -ErrorAction SilentlyContinue | "
        "Select-Object MemoryDevices, MaxCapacity, MaxCapacityEx"
    ),
    "memory_modules": (
        "Get-CimInstance Win32_PhysicalMemory -ErrorAction SilentlyContinue | "
        "Select-Object DeviceLocator, BankLabel, Manufacturer, PartNumber, Capacity, Speed, "
        "ConfiguredClockSpeed, SMBIOSMemoryType, FormFactor, SerialNumber"
    ),

    # --- battery -------------------------------------------------------------
    "battery": (
        "Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | "
        "Select-Object Name, EstimatedChargeRemaining, BatteryStatus, DeviceID, DesignVoltage"
    ),
    "battery_status": (
        "Get-CimInstance -Namespace root/wmi -ClassName BatteryStatus -ErrorAction SilentlyContinue | "
        "Select-Object RemainingCapacity, Voltage, PowerOnline, Charging, Discharging, "
        "DischargeRate, ChargeRate"
    ),
    "battery_full_capacity": (
        "Get-CimInstance -Namespace root/wmi -ClassName BatteryFullChargedCapacity "
        "-ErrorAction SilentlyContinue | Select-Object FullChargedCapacity"
    ),

    # --- graphics ------------------------------------------------------------
    "video_controllers": (
        "Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | "
        "Select-Object Name, AdapterCompatibility, AdapterRAM, DriverVersion, DriverDate, "
        "VideoProcessor, VideoModeDescription, CurrentRefreshRate, CurrentBitsPerPixel, Status, PNPDeviceID"
    ),

    # --- storage -------------------------------------------------------------
    "physical_disks": (
        "Get-PhysicalDisk -ErrorAction SilentlyContinue | "
        "Select-Object DeviceId, FriendlyName, MediaType, BusType, SerialNumber, "
        "OperationalStatus, HealthStatus, Size"
    ),
    "disks": (
        "Get-Disk -ErrorAction SilentlyContinue | "
        "Where-Object { $_.OperationalStatus -eq 'Online' -and $_.Size -gt 0 } | "
        "Select-Object Number, FriendlyName, OperationalStatus, HealthStatus, BusType, Size, SerialNumber"
    ),
    "partitions": (
        "Get-Partition -ErrorAction SilentlyContinue | "
        "Where-Object { $_.DriveLetter } | Select-Object DiskNumber, DriveLetter"
    ),

    # --- mainboard -----------------------------------------------------------
    "baseboard": (
        "Get-CimInstance Win32_BaseBoard -ErrorAction SilentlyContinue | "
        "Select-Object Manufacturer, Product, SerialNumber, Version"
    ),
    "bridges": (
        "Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | "
        "Where-Object { $_.PNPClass -eq 'System' -and "
        "$_.Name -match 'Host Bridge|DRAM Registers|LPC Controller|PCH|PCI-to-PCI' } | "
        "Select-Object Name"
    ),
    "port_connectors": (
        "Get-CimInstance Win32_PortConnector -ErrorAction SilentlyContinue | "
        "Select-Object InternalReferenceDesignator, ExternalReferenceDesignator, PortType"
    ),
    "system_slots": (
        "Get-CimInstance Win32_SystemSlot -ErrorAction SilentlyContinue | "
        "Select-Object SlotDesignation, CurrentUsage, Description, MaxDataWidth"
    ),

    # --- cooling -------------------------------------------------------------
    "fan": (
        "Get-CimInstance Win32_Fan -ErrorAction SilentlyContinue | "
        "Select-Object Name, Description, Status, ActiveCooling, DesiredSpeed"
    ),
    "acpi_zones": (
        "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
        "-ErrorAction SilentlyContinue | Select-Object InstanceName, CurrentTemperature"
    ),
    "perf_zones": (
        "Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation "
        "-ErrorAction SilentlyContinue | Select-Object Name, Temperature, HighPrecisionTemperature"
    ),

    # --- security ------------------------------------------------------------
    "tpm": (
        "Get-CimInstance -Namespace root\\\\cimv2\\\\security\\\\microsofttpm -ClassName Win32_Tpm "
        "-ErrorAction SilentlyContinue | "
        "Select-Object SpecVersion, IsEnabled_InitialValue, IsActivated_InitialValue"
    ),
}

# Queries that share the (slow to load) PnpDevice module. They are collected from a
# single Get-PnpDevice call rather than one call each.
PNP_PREAMBLE = (
    "$pnp = @(Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.Present -eq $true }); "
)

PNP_QUERIES: Dict[str, str] = {
    "pnp_cameras": (
        "$pnp | Where-Object { $_.Class -in @('Camera','Image') -and $_.FriendlyName -notmatch 'Scanner' } | "
        "Select-Object FriendlyName, Status"
    ),
    "pnp_audio": (
        "$pnp | Where-Object { $_.Class -eq 'AudioEndpoint' -and $_.Status -eq 'OK' } | "
        "Select-Object FriendlyName"
    ),
    "pnp_usb": (
        "$pnp | Where-Object { $_.Class -eq 'USB' -and "
        "$_.FriendlyName -match 'Host Controller|Root Hub|Type-C|Thunderbolt' } | "
        "Select-Object FriendlyName"
    ),
    "pnp_fan": (
        "$pnp | Where-Object { $_.Name -match 'Fan|Thermal Zone|Cooling' } | "
        "Select-Object -First 1 Name, Status"
    ),
    # Only the device list is fetched here. Whether each one is currently connected
    # is resolved in Python via cfgmgr32 (see device_properties), because
    # Get-PnpDeviceProperty costs about three seconds per device.
    "pnp_bluetooth": (
        "$pnp | Where-Object { $_.Class -eq 'Bluetooth' } | "
        "Select-Object FriendlyName, Status, InstanceId"
    ),
    "net_adapters": (
        "Get-NetAdapter -Physical -ErrorAction SilentlyContinue | "
        "Where-Object { $_.MediaType -eq 'Native 802.11' -or $_.PhysicalMediaType -eq 'Native 802.11' } | "
        "Select-Object Name, InterfaceDescription, MacAddress, Status"
    ),
}

# A full snapshot runs ~25 queries, several of which load PowerShell modules.
SNAPSHOT_TIMEOUT_S = 120


def _build_script() -> str:
    parts = [f"  {key} = @({expr});" for key, expr in QUERIES.items()]
    parts += [f"  {key} = @({expr});" for key, expr in PNP_QUERIES.items()]
    return PNP_PREAMBLE + "@{\n" + "\n".join(parts) + "\n}"


def collect_snapshot() -> Dict[str, Any]:
    """Run every firmware query in one PowerShell process and return the results."""
    result = run_powershell_json(_build_script(), timeout=SNAPSHOT_TIMEOUT_S)
    return result if isinstance(result, dict) else {}


def fragment(snapshot: Optional[Dict[str, Any]], key: str) -> Any:
    """Read one query's result, falling back to a standalone query when needed.

    Collectors call this so they work both inside a full scan (cheap: read from the
    snapshot) and on their own (correct: run just that one query).
    """
    if snapshot is not None:
        return snapshot.get(key)

    expression = QUERIES.get(key)
    if expression:
        return run_powershell_json(expression)

    pnp_expression = PNP_QUERIES.get(key)
    if pnp_expression:
        if key == "net_adapters":
            return run_powershell_json(pnp_expression)
        return run_powershell_json(PNP_PREAMBLE + f"@({pnp_expression})")
    return None
