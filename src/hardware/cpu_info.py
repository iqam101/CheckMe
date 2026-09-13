import ctypes
import re
import platform
import psutil
from typing import Any, Dict
from .utils import get_registry_value
from .wmi_snapshot import fragment


def _format_cache_kb(size_kb: int) -> str:
    """Render a cache size in KB, adding an MB equivalent once it is large enough."""
    if size_kb >= 1024:
        return f"{size_kb:,} KB ({round(size_kb / 1024, 1)} MB)"
    return f"{size_kb} KB"


# IsProcessorFeaturePresent PF_* constants, in the order they should be displayed.
# These codes are exact: PF_XSAVE_ENABLED is 17 (not AVX), PF_AVX_INSTRUCTIONS_AVAILABLE
# is 39, PF_AVX512F_INSTRUCTIONS_AVAILABLE is 41, and code 43 is an ARM dot-product
# feature - mixing them up reports instruction sets the processor does not have.
PROCESSOR_FEATURES = [
    (3, "MMX"),
    (6, "SSE"),
    (10, "SSE2"),
    (13, "SSE3"),
    (36, "SSSE3"),
    (37, "SSE4.1"),
    (38, "SSE4.2"),
    (39, "AVX"),
    (40, "AVX2"),
    (41, "AVX-512F"),
    (28, "RDRAND"),
    (32, "RDTSCP"),
    (29, "ARMv8"),
    (30, "ARMv8 Crypto"),
    (31, "ARMv8 CRC32"),
]


def get_processor_features() -> str:
    """Detect supported CPU instruction extensions via the Windows kernel."""
    k32 = ctypes.windll.kernel32

    detected = []
    for code, name in PROCESSOR_FEATURES:
        try:
            if k32.IsProcessorFeaturePresent(code):
                detected.append(name)
        except Exception:
            pass

    if not detected:
        return "x86-64 baseline" if "64" in platform.machine() else "Not reported"
    return ", ".join(detected)


def get_cpu_info(snapshot=None) -> Dict[str, Any]:
    """Retrieve processor architecture and hardware specifications directly from the system.
    Only returns properties that can be legitimately retrieved from Windows.
    """
    # 1. Physical and Logical Core counts
    cores_phys = psutil.cpu_count(logical=False)
    threads_log = psutil.cpu_count(logical=True)

    # 2. Clock frequencies.
    #    Windows reports two distinct numbers: the nominal/base clock (registry ~MHz,
    #    also Win32_Processor.MaxClockSpeed) and the instantaneous clock. Turbo peaks
    #    are not exposed to userspace, so no "boost" figure is claimed here.
    max_clock_mhz = 0
    current_clock_mhz = 0
    try:
        freq = psutil.cpu_freq()
        if freq:
            if freq.current and freq.current > 0:
                current_clock_mhz = round(freq.current)
            if freq.max and freq.max > 0:
                max_clock_mhz = round(freq.max)
    except Exception:
        pass

    # 3. Registry Queries for CentralProcessor\0
    pname = get_registry_value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    ident = get_registry_value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "Identifier")
    vendor_reg = get_registry_value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "VendorIdentifier")
    mhz_reg = get_registry_value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "~MHz")

    base_clock_mhz = 0
    if mhz_reg:
        try:
            base_clock_mhz = int(mhz_reg)
        except (TypeError, ValueError):
            base_clock_mhz = 0
    if not base_clock_mhz:
        base_clock_mhz = max_clock_mhz

    clean_name = pname.strip() if pname else "Processor name not reported"
    # Strip the marketing decoration and the trailing "@ 1.60GHz" so the short name is
    # just the model, e.g. "i5-8250U".
    clean_short_name = (
        clean_name.replace("Intel(R) Core(TM) ", "")
        .replace("Intel(R) ", "")
        .replace("AMD Ryzen(TM) ", "Ryzen ")
        .replace("(R)", "")
        .replace("(TM)", "")
        .replace(" CPU", "")
        .strip()
    )
    clean_short_name = re.sub(r"\s*@\s*[\d.]+\s*[GM]Hz\s*$", "", clean_short_name, flags=re.IGNORECASE).strip()
    clean_short_name = re.sub(r"\s{2,}", " ", clean_short_name) or clean_name

    # Parse Family, Model, Stepping from Identifier string
    family_str = "N/A"
    model_str = "N/A"
    stepping_str = "N/A"
    if ident:
        m = re.search(r"Family\s+(\d+)\s+Model\s+(\d+)\s+Stepping\s+(\d+)", ident)
        if m:
            family_str = m.group(1)
            model_int = int(m.group(2))
            model_str = f"{model_int} (0x{model_int:02X})"
            stepping_str = m.group(3)

    # 4. Instruction Set Extensions
    instructions_str = get_processor_features()

    # 5. Architecture mapping
    arch_raw = platform.machine()
    arch_str = f"{arch_raw} (64-bit)" if "64" in arch_raw else f"{arch_raw} (32-bit)"

    info: Dict[str, Any] = {
        "name": clean_short_name,
        "full_specification": clean_name,
        "vendor": vendor_reg or "Unknown Vendor",
        "architecture": arch_str,
        "cores_physical": cores_phys or 1,
        "threads_logical": threads_log or 1,
        "base_clock_mhz": base_clock_mhz,
        "max_clock_mhz": max_clock_mhz or base_clock_mhz,
        "current_clock_mhz": current_clock_mhz or base_clock_mhz,
        "family": family_str,
        "model": model_str,
        "stepping": stepping_str,
        "socket": "",
        "virtualization": "Unknown",
        "instructions": instructions_str,
        "l1_cache_str": "",
        "l2_cache_str": "",
        "l3_cache_str": "",
        "l2_cache_kb": 0,
        "l3_cache_kb": 0,
    }

    # 6. Query Win32_Processor for additional genuine hardware metrics
    cpu_data = fragment(snapshot, "processor")
    if cpu_data:
        if isinstance(cpu_data, list):
            item = cpu_data[0]
        else:
            item = cpu_data

        if item.get("Manufacturer") and not vendor_reg:
            info["vendor"] = str(item["Manufacturer"]).strip()

        if item.get("NumberOfCores") and not cores_phys:
            info["cores_physical"] = item["NumberOfCores"]
        if item.get("NumberOfLogicalProcessors") and not threads_log:
            info["threads_logical"] = item["NumberOfLogicalProcessors"]

        if item.get("MaxClockSpeed"):
            try:
                wmi_max = int(item["MaxClockSpeed"])
            except (TypeError, ValueError):
                wmi_max = 0
            if wmi_max > 0:
                if not info["max_clock_mhz"]:
                    info["max_clock_mhz"] = wmi_max
                if not info["base_clock_mhz"]:
                    info["base_clock_mhz"] = wmi_max

        # Socket designation
        sock = item.get("SocketDesignation")
        if sock and str(sock).strip().lower() not in ["", "none", "other"]:
            info["socket"] = str(sock).strip()

        # Virtualization firmware support
        v_enabled = item.get("VirtualizationFirmwareEnabled")
        if v_enabled is not None:
            info["virtualization"] = "Enabled in BIOS" if v_enabled else "Disabled in BIOS"

        # L2 & L3 Caches
        for key, field in (("L2CacheSize", "l2"), ("L3CacheSize", "l3")):
            try:
                size_kb = int(item.get(key) or 0)
            except (TypeError, ValueError):
                size_kb = 0
            if size_kb > 0:
                info[f"{field}_cache_kb"] = size_kb
                info[f"{field}_cache_str"] = _format_cache_kb(size_kb)

    # 7. Query Win32_CacheMemory for the cache hierarchy.
    #    A CPU reports several cache entries per level (separate data and instruction
    #    caches, and one entry per core group), so the sizes at each level are totalled
    #    rather than taking whichever entry happened to come back first.
    cache_data = fragment(snapshot, "cache")
    if cache_data:
        if isinstance(cache_data, dict):
            cache_data = [cache_data]

        # Win32_CacheMemory.Level uses CIM codes: 3 = Primary (L1), 4 = Secondary (L2),
        # 5 = Tertiary (L3).
        level_totals = {1: 0, 2: 0, 3: 0}
        for c in cache_data:
            if not isinstance(c, dict):
                continue
            try:
                size = int(c.get("InstalledSize") or 0)
            except (TypeError, ValueError):
                continue
            if size <= 0:
                continue

            purpose = str(c.get("Purpose") or "").lower()
            try:
                level_code = int(c.get("Level") or 0)
            except (TypeError, ValueError):
                level_code = 0

            if "l1" in purpose or level_code == 3:
                level_totals[1] += size
            elif "l2" in purpose or level_code == 4:
                level_totals[2] += size
            elif "l3" in purpose or level_code == 5:
                level_totals[3] += size

        if level_totals[1] > 0:
            info["l1_cache_str"] = _format_cache_kb(level_totals[1])
        if level_totals[2] > 0 and not info["l2_cache_str"]:
            info["l2_cache_kb"] = level_totals[2]
            info["l2_cache_str"] = _format_cache_kb(level_totals[2])
        if level_totals[3] > 0 and not info["l3_cache_str"]:
            info["l3_cache_kb"] = level_totals[3]
            info["l3_cache_str"] = _format_cache_kb(level_totals[3])

    return info
