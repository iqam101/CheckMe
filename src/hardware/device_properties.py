"""Fast device-property lookups via the Windows Configuration Manager API.

PowerShell's Get-PnpDeviceProperty takes roughly three seconds per device on a typical
laptop, so asking it whether each paired Bluetooth peripheral is connected added about
eight seconds to every scan - more than a third of the total. cfgmgr32 answers the same
question in well under a millisecond because it queries the device node directly instead
of going through CIM.
"""

import ctypes
from ctypes import wintypes
from typing import Optional

_cfgmgr32 = ctypes.WinDLL("cfgmgr32")

CR_SUCCESS = 0
CM_LOCATE_DEVNODE_NORMAL = 0
DEVPROP_TYPE_BOOLEAN = 0x00000011

# DEVPROPTRUE is 0xFF, not 1 - a plain truthiness test on the byte would be wrong for
# any other non-zero value the API might return.
DEVPROP_TRUE = 0xFF


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.ULONG)]


def _make_devpropkey(data1, data2, data3, data4, pid) -> DEVPROPKEY:
    key = DEVPROPKEY()
    key.fmtid.Data1 = data1
    key.fmtid.Data2 = data2
    key.fmtid.Data3 = data3
    key.fmtid.Data4 = (ctypes.c_ubyte * 8)(*data4)
    key.pid = pid
    return key


# DEVPKEY_Device_IsConnected: {83DA6326-97A6-4088-9453-A1923F573B29}, 15
DEVPKEY_DEVICE_IS_CONNECTED = _make_devpropkey(
    0x83DA6326, 0x97A6, 0x4088, (0x94, 0x53, 0xA1, 0x92, 0x3F, 0x57, 0x3B, 0x29), 15
)

_cfgmgr32.CM_Locate_DevNodeW.argtypes = [
    ctypes.POINTER(wintypes.DWORD), wintypes.LPCWSTR, wintypes.ULONG
]
_cfgmgr32.CM_Locate_DevNodeW.restype = wintypes.DWORD

_cfgmgr32.CM_Get_DevNode_PropertyW.argtypes = [
    wintypes.DWORD, ctypes.POINTER(DEVPROPKEY), ctypes.POINTER(wintypes.ULONG),
    ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), wintypes.ULONG,
]
_cfgmgr32.CM_Get_DevNode_PropertyW.restype = wintypes.DWORD


def is_device_connected(instance_id: str) -> Optional[bool]:
    """Return whether a device is currently connected, or None if it cannot be read.

    None means "could not determine" and must not be treated as False - a paired
    peripheral whose state is unreadable is not the same as a disconnected one.
    """
    if not instance_id:
        return None

    try:
        devinst = wintypes.DWORD(0)
        if _cfgmgr32.CM_Locate_DevNodeW(
            ctypes.byref(devinst), instance_id, CM_LOCATE_DEVNODE_NORMAL
        ) != CR_SUCCESS:
            return None

        prop_type = wintypes.ULONG(0)
        buffer = (ctypes.c_ubyte * 4)()
        size = wintypes.ULONG(ctypes.sizeof(buffer))

        if _cfgmgr32.CM_Get_DevNode_PropertyW(
            devinst, ctypes.byref(DEVPKEY_DEVICE_IS_CONNECTED), ctypes.byref(prop_type),
            ctypes.cast(buffer, ctypes.c_void_p), ctypes.byref(size), 0,
        ) != CR_SUCCESS:
            return None

        if prop_type.value != DEVPROP_TYPE_BOOLEAN or size.value < 1:
            return None
        return buffer[0] == DEVPROP_TRUE
    except Exception:
        return None
