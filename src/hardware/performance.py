import ctypes
import threading
import time
from ctypes import wintypes
from typing import Any, Dict, Tuple

import psutil

SAMPLE_INTERVAL_S = 1.0

_ntdll = ctypes.WinDLL("ntdll")
_SYSTEM_PROCESS_INFORMATION = 5
_STATUS_INFO_LENGTH_MISMATCH = -1073741820


def _query_process_and_thread_totals() -> Tuple[int, int]:
    """Return (process count, thread count) from one native system snapshot.

    Walking psutil's per-process API to total threads takes several seconds because it
    opens every process; NtQuerySystemInformation returns the same figures from a
    single buffer in a couple of milliseconds, which is what a 1-second sampler needs.
    Each entry begins with NextEntryOffset (ULONG) followed by NumberOfThreads (ULONG).
    """
    size = 1 << 20
    buf = None
    for _ in range(8):
        buf = ctypes.create_string_buffer(size)
        returned = wintypes.ULONG(0)
        status = _ntdll.NtQuerySystemInformation(
            _SYSTEM_PROCESS_INFORMATION, buf, wintypes.ULONG(size), ctypes.byref(returned)
        )
        if status == 0:
            break
        if status == _STATUS_INFO_LENGTH_MISMATCH:
            size = max(int(returned.value * 1.25), size * 2)
            continue
        return 0, 0
    else:
        return 0, 0

    processes = 0
    threads = 0
    offset = 0
    while True:
        next_offset = ctypes.c_ulong.from_buffer(buf, offset).value
        threads += ctypes.c_ulong.from_buffer(buf, offset + 4).value
        processes += 1
        if next_offset == 0:
            break
        offset += next_offset
    return processes, threads


class PerformanceMonitor:
    """Samples real-time system performance metrics on a background thread.

    Only values Windows actually reports are published. There is no synthesized CPU
    temperature here - consumer firmware does not expose the CPU die sensor to
    userspace, and an estimate would be indistinguishable from a genuine reading.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._is_running = True
        self._last_time = time.monotonic()
        self._last_disk = None
        self._last_net = None

        try:
            self._last_disk = psutil.disk_io_counters()
        except Exception:
            pass
        try:
            self._last_net = psutil.net_io_counters()
        except Exception:
            pass

        # Prime cpu_percent so the first real sample is not 0.0.
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

        self._cached: Dict[str, Any] = {
            "cpu_percent": 0.0,
            "cpu_freq_mhz": 0,
            "ram_percent": 0.0,
            "ram_used_gb": 0.0,
            "ram_total_gb": 0.0,
            "disk_read_mb_s": 0.0,
            "disk_write_mb_s": 0.0,
            "net_rx_kb_s": 0.0,
            "net_tx_kb_s": 0.0,
            "process_count": 0,
            "thread_count": 0,
            "uptime_str": "0d 00h 00m 00s",
            "uptime_seconds": 0,
        }

        self._worker_thread = threading.Thread(target=self._background_sampler, daemon=True)
        self._worker_thread.start()

    def stop(self):
        """Stop the sampling thread. Called when the application shuts down."""
        self._is_running = False

    def _background_sampler(self):
        while self._is_running:
            try:
                now = time.monotonic()
                dt = max(now - self._last_time, 0.001)
                self._last_time = now

                cpu_pct = psutil.cpu_percent(interval=None)

                cpu_freq_mhz = 0
                try:
                    cfreq = psutil.cpu_freq()
                    if cfreq and cfreq.current > 0:
                        cpu_freq_mhz = round(cfreq.current)
                except Exception:
                    pass

                vm = psutil.virtual_memory()

                disk_read_mb_s = 0.0
                disk_write_mb_s = 0.0
                try:
                    curr_disk = psutil.disk_io_counters()
                    if curr_disk and self._last_disk:
                        read_delta = curr_disk.read_bytes - self._last_disk.read_bytes
                        write_delta = curr_disk.write_bytes - self._last_disk.write_bytes
                        # Counters are monotonic; a negative delta means they wrapped.
                        if read_delta >= 0:
                            disk_read_mb_s = round((read_delta / dt) / (1024 * 1024), 1)
                        if write_delta >= 0:
                            disk_write_mb_s = round((write_delta / dt) / (1024 * 1024), 1)
                    self._last_disk = curr_disk
                except Exception:
                    pass

                net_rx_kb_s = 0.0
                net_tx_kb_s = 0.0
                try:
                    curr_net = psutil.net_io_counters()
                    if curr_net and self._last_net:
                        rx_delta = curr_net.bytes_recv - self._last_net.bytes_recv
                        tx_delta = curr_net.bytes_sent - self._last_net.bytes_sent
                        if rx_delta >= 0:
                            net_rx_kb_s = round((rx_delta / dt) / 1024, 1)
                        if tx_delta >= 0:
                            net_tx_kb_s = round((tx_delta / dt) / 1024, 1)
                    self._last_net = curr_net
                except Exception:
                    pass

                try:
                    proc_count, thread_count = _query_process_and_thread_totals()
                except Exception:
                    proc_count, thread_count = len(psutil.pids()), 0
                if not proc_count:
                    proc_count = len(psutil.pids())

                uptime_sec = max(0, int(time.time() - psutil.boot_time()))
                days, rem = divmod(uptime_sec, 86400)
                hours, rem = divmod(rem, 3600)
                minutes, seconds = divmod(rem, 60)

                snapshot = {
                    "cpu_percent": cpu_pct,
                    "cpu_freq_mhz": cpu_freq_mhz,
                    "ram_percent": vm.percent,
                    "ram_used_gb": round(vm.used / (1024 ** 3), 1),
                    "ram_total_gb": round(vm.total / (1024 ** 3), 1),
                    "disk_read_mb_s": max(0.0, disk_read_mb_s),
                    "disk_write_mb_s": max(0.0, disk_write_mb_s),
                    "net_rx_kb_s": max(0.0, net_rx_kb_s),
                    "net_tx_kb_s": max(0.0, net_tx_kb_s),
                    "process_count": proc_count,
                    "thread_count": thread_count,
                    "uptime_str": f"{days}d {hours:02d}h {minutes:02d}m {seconds:02d}s",
                    "uptime_seconds": uptime_sec,
                }

                with self._lock:
                    self._cached = snapshot
            except Exception:
                pass

            time.sleep(SAMPLE_INTERVAL_S)

    def sample(self) -> Dict[str, Any]:
        """Instantaneous read of the most recent background sample."""
        with self._lock:
            return dict(self._cached)
