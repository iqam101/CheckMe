"""Readings taken straight from Windows APIs.

Used where the API is more accurate than WMI, needs no administrator rights, or does
not depend on the Windows display language. Every function returns None (or an empty
list) when Windows gives no answer; nothing here substitutes a default.
"""

import ctypes
from ctypes import wintypes
from typing import Any, Dict, List, Optional

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def firmware_type() -> Optional[str]:
    kind = wintypes.DWORD(0)
    if not _kernel32.GetFirmwareType(ctypes.byref(kind)):
        return None
    return {1: "Legacy BIOS", 2: "UEFI"}.get(kind.value)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------------------------------------------------------------------------- TPM

class _TpmInfo(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("struct_version", "tpm_version", "interface", "revision")]


def tpm_state() -> Optional[str]:
    """TPM version from TPM Base Services. Win32_Tpm is only readable by administrators,
    so using it reported 'no TPM' to every standard user."""
    TBS_E_TPM_NOT_FOUND = 0x8028400F
    TBS_E_SERVICE_NOT_RUNNING = 0x80284008
    TBS_E_SERVICE_DISABLED = 0x80284010
    try:
        info = _TpmInfo()
        code = ctypes.WinDLL("tbs").Tbsi_GetDeviceInfo(ctypes.sizeof(info), ctypes.byref(info)) & 0xFFFFFFFF
    except OSError:
        return None
    if code == 0:
        return {1: "TPM 1.2 present", 2: "TPM 2.0 present"}.get(info.tpm_version)
    if code == TBS_E_TPM_NOT_FOUND:
        return "None detected (absent or turned off in firmware)"
    if code in (TBS_E_SERVICE_NOT_RUNNING, TBS_E_SERVICE_DISABLED):
        return None
    return None


# ------------------------------------------------------------------------ battery

class _BatteryState(ctypes.Structure):
    _fields_ = [("ac_online", ctypes.c_ubyte), ("present", ctypes.c_ubyte), ("charging", ctypes.c_ubyte),
                ("discharging", ctypes.c_ubyte), ("spare", ctypes.c_ubyte * 3), ("tag", ctypes.c_ubyte),
                ("max_capacity", wintypes.DWORD), ("remaining", wintypes.DWORD), ("rate", ctypes.c_int32),
                ("estimated_time", wintypes.DWORD), ("alert1", wintypes.DWORD), ("alert2", wintypes.DWORD)]


def battery_state() -> Optional[Dict[str, Any]]:
    """Instant charge state from the power manager, cheap enough to poll."""
    SYSTEM_BATTERY_STATE = 5
    state = _BatteryState()
    if ctypes.WinDLL("powrprof").CallNtPowerInformation(
            SYSTEM_BATTERY_STATE, None, 0, ctypes.byref(state), ctypes.sizeof(state)) != 0:
        return None
    if not state.present or not state.max_capacity:
        return None
    unknown = 0xFFFFFFFF
    remaining = None if state.remaining == unknown else state.remaining
    rate = None if state.rate in (0, -(2 ** 31)) else abs(state.rate)
    return {
        "plugged_in": bool(state.ac_online),
        "charging": bool(state.charging),
        "discharging": bool(state.discharging),
        "remaining_mwh": remaining,
        "percent": min(100, round(remaining / state.max_capacity * 100)) if remaining is not None else None,
        "rate_w": round(rate / 1000, 1) if rate else None,
        "seconds_left": (state.estimated_time
                         if state.discharging and 0 < state.estimated_time < unknown else None),
    }


# --------------------------------------------------------------------------- DXGI

class _Guid(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]


class _AdapterDesc1(ctypes.Structure):
    _fields_ = [("description", wintypes.WCHAR * 128), ("vendor", wintypes.UINT), ("device", wintypes.UINT),
                ("subsys", wintypes.UINT), ("revision", wintypes.UINT),
                ("dedicated_video", ctypes.c_size_t), ("dedicated_system", ctypes.c_size_t),
                ("shared", ctypes.c_size_t), ("luid", ctypes.c_ubyte * 8), ("flags", wintypes.UINT)]


def _com_call(obj: ctypes.c_void_p, index: int, *argtypes):
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtable[index])


def graphics_memory() -> Dict[str, Dict[str, int]]:
    """Adapter name -> memory in bytes, as Direct3D sees it.

    Win32_VideoController.AdapterRAM is a 32-bit field that saturates at 4 GB, and the
    driver's registry figure counts shared memory as dedicated on integrated graphics.
    """
    iid = _Guid(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
    factory = ctypes.c_void_p()
    result: Dict[str, Dict[str, int]] = {}
    try:
        if ctypes.WinDLL("dxgi").CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0:
            return result
    except OSError:
        return result
    ENUM_ADAPTERS1, GET_DESC1, RELEASE, SOFTWARE = 12, 10, 2, 2
    index = 0
    while index < 32:
        adapter = ctypes.c_void_p()
        if _com_call(factory, ENUM_ADAPTERS1, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))(
                factory, index, ctypes.byref(adapter)) != 0:
            break
        desc = _AdapterDesc1()
        if _com_call(adapter, GET_DESC1, ctypes.POINTER(_AdapterDesc1))(adapter, ctypes.byref(desc)) == 0 \
                and not desc.flags & SOFTWARE:
            result.setdefault(desc.description.strip().lower(),
                              {"dedicated": desc.dedicated_video, "shared": desc.shared})
        _com_call(adapter, RELEASE)(adapter)
        index += 1
    _com_call(factory, RELEASE)(factory)
    return result


# -------------------------------------------------------------------------- Wi-Fi

class _InterfaceInfo(ctypes.Structure):
    _fields_ = [("guid", _Guid), ("description", wintypes.WCHAR * 256), ("state", wintypes.DWORD)]


class _InterfaceList(ctypes.Structure):
    _fields_ = [("count", wintypes.DWORD), ("index", wintypes.DWORD), ("items", _InterfaceInfo * 1)]


class _Connection(ctypes.Structure):
    _fields_ = [("state", wintypes.DWORD), ("mode", wintypes.DWORD), ("profile", wintypes.WCHAR * 256),
                ("ssid_len", wintypes.ULONG), ("ssid", ctypes.c_ubyte * 32), ("bss_type", wintypes.DWORD),
                ("bssid", ctypes.c_ubyte * 6), ("phy", wintypes.DWORD), ("phy_index", wintypes.ULONG),
                ("signal", wintypes.ULONG), ("rx_kbps", wintypes.ULONG), ("tx_kbps", wintypes.ULONG),
                ("security", wintypes.DWORD * 4)]


_PHY = {4: "802.11a", 5: "802.11b", 6: "802.11g", 7: "Wi-Fi 4 (802.11n)", 8: "Wi-Fi 5 (802.11ac)",
        10: "Wi-Fi 6 (802.11ax)", 11: "Wi-Fi 7 (802.11be)"}


def wifi_connection() -> Optional[Dict[str, Any]]:
    """The active Wi-Fi link. Replaces parsing netsh, whose labels change with the
    Windows language."""
    try:
        wlan = ctypes.WinDLL("wlanapi")
    except OSError:
        return None
    wlan.WlanFreeMemory.argtypes = [ctypes.c_void_p]
    handle, version = wintypes.HANDLE(), wintypes.DWORD()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)) != 0:
        return None
    CONNECTED, CURRENT_CONNECTION, CHANNEL = 1, 7, 8
    try:
        interfaces = ctypes.POINTER(_InterfaceList)()
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(interfaces)) != 0:
            return None
        try:
            items = ctypes.cast(ctypes.byref(interfaces.contents.items),
                                ctypes.POINTER(_InterfaceInfo * interfaces.contents.count)).contents
            for item in items:
                if item.state != CONNECTED:
                    continue
                guid = item.guid

                def query(opcode, kind):
                    size, data = wintypes.DWORD(), ctypes.c_void_p()
                    if wlan.WlanQueryInterface(handle, ctypes.byref(guid), opcode, None,
                                               ctypes.byref(size), ctypes.byref(data), None) != 0:
                        return None
                    copy = kind.from_buffer_copy(ctypes.string_at(data, ctypes.sizeof(kind)))
                    wlan.WlanFreeMemory(data)
                    return copy

                link = query(CURRENT_CONNECTION, _Connection)
                if link is None:
                    continue
                channel = query(CHANNEL, wintypes.ULONG)
                return {
                    "ssid": bytes(link.ssid[:link.ssid_len]).decode("utf-8", "replace") or None,
                    "standard": _PHY.get(link.phy),
                    "signal_percent": link.signal,
                    "receive_mbps": round(link.rx_kbps / 1000, 1),
                    "transmit_mbps": round(link.tx_kbps / 1000, 1),
                    "channel": channel.value if channel else None,
                }
        finally:
            wlan.WlanFreeMemory(interfaces)
    finally:
        wlan.WlanCloseHandle(handle, None)
    return None


# ------------------------------------------------------------- live CPU counters

class _CounterValue(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_double)]


class CpuCounters:
    """Task Manager's own counters.

    psutil's clock on Windows is a constant on many machines. '% Processor Performance'
    is the live ratio to the nominal clock, so it includes turbo and throttling.
    """

    _PATHS = {"performance": r"\Processor Information(_Total)\% Processor Performance",
              "utility": r"\Processor Information(_Total)\% Processor Utility"}

    def __init__(self):
        self._counters: Dict[str, wintypes.HANDLE] = {}
        self._query = wintypes.HANDLE()
        try:
            self._pdh = ctypes.WinDLL("pdh")
            if self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)) != 0:
                return
            for name, path in self._PATHS.items():
                handle = wintypes.HANDLE()
                if self._pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(handle)) == 0:
                    self._counters[name] = handle
            self._pdh.PdhCollectQueryData(self._query)
        except OSError:
            self._counters = {}

    def read(self) -> Dict[str, Optional[float]]:
        PDH_FMT_DOUBLE_NOCAP = 0x8200
        out: Dict[str, Optional[float]] = {name: None for name in self._PATHS}
        if not self._counters or self._pdh.PdhCollectQueryData(self._query) != 0:
            return out
        for name, handle in self._counters.items():
            value = _CounterValue()
            if self._pdh.PdhGetFormattedCounterValue(handle, PDH_FMT_DOUBLE_NOCAP, None, ctypes.byref(value)) == 0 \
                    and value.status in (0, 1):
                out[name] = value.value
        return out


def set_dark_titlebar(hwnd: int, dark: bool = True) -> bool:
    value = ctypes.c_int(int(dark))
    return any(ctypes.windll.dwmapi.DwmSetWindowAttribute(
        wintypes.HWND(hwnd), attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0 for attribute in (20, 19))


def pick(values: List[Any]) -> Any:
    """First value that is not empty."""
    return next((v for v in values if v not in (None, "")), None)
