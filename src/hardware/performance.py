"""Live metrics, sampled on demand while the Live page is open."""

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Any, Dict, Tuple

import psutil

from . import native

_ntdll = ctypes.WinDLL("ntdll")
_SYSTEM_PROCESS_INFORMATION = 5
_STATUS_INFO_LENGTH_MISMATCH = -1073741820


def _process_totals() -> Tuple[int, int]:
    """(processes, threads) from one kernel call. Each record starts with
    NextEntryOffset then NumberOfThreads; opening every process instead takes seconds."""
    size = 1 << 20
    for _ in range(6):
        buffer, needed = ctypes.create_string_buffer(size), wintypes.ULONG(0)
        status = _ntdll.NtQuerySystemInformation(_SYSTEM_PROCESS_INFORMATION, buffer, size, ctypes.byref(needed))
        if status == 0:
            break
        if status != _STATUS_INFO_LENGTH_MISMATCH:
            return 0, 0
        size = max(needed.value + (1 << 16), size * 2)
    else:
        return 0, 0
    processes = threads = offset = 0
    while True:
        step = ctypes.c_ulong.from_buffer(buffer, offset).value
        threads += ctypes.c_ulong.from_buffer(buffer, offset + 4).value
        processes += 1
        if not step:
            return processes, threads
        offset += step


class LiveMonitor:
    """Rates are the change since the previous call, so nothing runs in the background."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cpu = native.CpuCounters()
        self._nominal_mhz = 0
        self._last = self._counters()
        psutil.cpu_percent(None)

    def set_nominal(self, mhz):
        self._nominal_mhz = mhz or 0

    @staticmethod
    def _counters():
        disk, net = psutil.disk_io_counters(), psutil.net_io_counters()
        return (time.monotonic(), disk.read_bytes if disk else 0, disk.write_bytes if disk else 0,
                net.bytes_recv, net.bytes_sent)

    def sample(self) -> Dict[str, Any]:
        with self._lock:
            now = self._counters()
            elapsed = max(now[0] - self._last[0], 0.05)
            rates = [max(0.0, (a - b) / elapsed) for a, b in zip(now[1:], self._last[1:])]
            self._last = now
            cpu = self._cpu.read()
            memory = psutil.virtual_memory()
            processes, threads = _process_totals()
            usage = cpu["utility"] if cpu["utility"] is not None else psutil.cpu_percent(None)
            ratio = cpu["performance"]
            return {
                "cpu": round(max(0.0, min(100.0, usage)), 1),
                "clock_ghz": round(self._nominal_mhz * ratio / 100_000, 2) if ratio and self._nominal_mhz else None,
                "memory": memory.percent,
                "memory_used_gb": round((memory.total - memory.available) / 1024 ** 3, 1),
                "memory_total_gb": round(memory.total / 1024 ** 3, 1),
                "disk_read": rates[0], "disk_write": rates[1], "net_down": rates[2], "net_up": rates[3],
                "processes": processes or None,
                "threads": threads or None,
                "uptime": int(time.time() - psutil.boot_time()),
                "battery": native.battery_state(),
            }
