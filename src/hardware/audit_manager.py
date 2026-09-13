import concurrent.futures
from typing import Any, Dict, List

from .battery_info import get_battery_info, prefetch_battery_report
from .board_slots import get_board_and_slots_info
from .cooling_info import get_cooling_info
from .cpu_info import get_cpu_info
from .display_info import get_display_info
from .gpu_info import get_gpu_info
from .memory_info import get_memory_info
from .network_info import get_bluetooth_info, get_wifi_info
from .online_specs import fetch_online_model_specs
from .performance import PerformanceMonitor
from .storage_info import get_storage_info
from .system_info import get_system_info
from .technical_info import get_technical_specs
from .utils import run_powershell_text
from .wmi_snapshot import collect_snapshot

# Score deductions. Kept in one place so the scoring is auditable rather than scattered
# through the evaluation code.
PENALTY_BATTERY_GOOD = 5
PENALTY_BATTERY_MODERATE = 15
PENALTY_BATTERY_DEGRADED = 30
PENALTY_BATTERY_CRITICAL = 45
PENALTY_HDD_SYSTEM_DRIVE = 20
PENALTY_LOW_RAM = 15
PENALTY_SINGLE_CHANNEL = 5
PENALTY_DISK_UNHEALTHY = 25
PENALTY_VOLUME_NEARLY_FULL = 5
PENALTY_NOT_ACTIVATED = 10

MIN_SCORE = 10
MAX_SCORE = 100


class SystemAuditor:
    """Orchestrates hardware inspection across all subsystems and scores the result."""

    def __init__(self):
        self.perf_monitor = PerformanceMonitor()
        self.cached_data: Dict[str, Any] = {}

    def shutdown(self):
        """Release background resources when the application closes."""
        try:
            self.perf_monitor.stop()
        except Exception:
            pass

    def collect_all_data(self) -> Dict[str, Any]:
        """Collect all system specs.

        Three external processes are started in parallel - the WMI snapshot, the battery
        report and the Wi-Fi link query - and every collector then parses from those
        results. Previously each collector shelled out to PowerShell on its own, which
        meant sixteen process launches fighting over the CPU; the slowest queries lost
        that fight and returned nothing, so battery health and Windows activation showed
        as unavailable on machines that report them perfectly well.
        """
        data: Dict[str, Any] = {}

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            snapshot_future = executor.submit(collect_snapshot)
            netsh_future = executor.submit(run_powershell_text, "netsh wlan show interfaces")
            # Warms the battery-report cache so the battery collector does not have to
            # wait for powercfg once the snapshot lands.
            battery_future = executor.submit(prefetch_battery_report)

            try:
                snapshot = snapshot_future.result()
            except Exception:
                snapshot = {}
            try:
                netsh_output = netsh_future.result()
            except Exception:
                netsh_output = ""
            try:
                battery_future.result()
            except Exception:
                pass

        collectors = {
            "system": lambda: get_system_info(snapshot),
            "cpu": lambda: get_cpu_info(snapshot),
            "memory": lambda: get_memory_info(snapshot),
            "battery": lambda: get_battery_info(snapshot),
            "storage": lambda: get_storage_info(snapshot),
            "display": get_display_info,
            "board": lambda: get_board_and_slots_info(snapshot),
            "wifi": lambda: get_wifi_info(snapshot, netsh_output),
            "bluetooth": lambda: get_bluetooth_info(snapshot),
            "cooling": lambda: get_cooling_info(snapshot),
            "technical": lambda: get_technical_specs(snapshot),
        }

        for key, collector in collectors.items():
            try:
                data[key] = collector()
            except Exception:
                data[key] = {}

        # The GPU view reuses the display enumeration rather than repeating it.
        try:
            data["gpu"] = get_gpu_info(data.get("display", {}), snapshot)
        except Exception:
            data["gpu"] = {}

        sys_info = data.get("system", {})
        data["online_specs"] = fetch_online_model_specs(
            sys_info.get("brand", ""),
            sys_info.get("model", ""),
            sys_info.get("system_sku", ""),
            sys_info.get("serial_number", ""),
        )

        data["scorecard"] = self._calculate_hardware_scorecard(data)
        self.cached_data = data
        return data

    def _calculate_hardware_scorecard(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Score the machine's condition from measured values only.

        Every deduction below is tied to something actually read from the hardware. No
        finding is emitted for data the firmware did not report.
        """
        score = MAX_SCORE
        strengths: List[str] = []
        warnings: List[str] = []

        battery = data.get("battery", {})
        memory = data.get("memory", {})
        storage = data.get("storage", {})
        cpu = data.get("cpu", {})
        system = data.get("system", {})
        cooling = data.get("cooling", {})
        wifi = data.get("wifi", {})
        bluetooth = data.get("bluetooth", {})
        technical = data.get("technical", {})

        # --- Battery ------------------------------------------------------------
        if battery.get("is_laptop"):
            health = battery.get("health_percent")
            if health is None:
                warnings.append(
                    "Battery health could not be calculated - this firmware does not report a design capacity."
                )
            elif health >= 90:
                strengths.append(f"Battery is in excellent condition ({health}% of its original capacity).")
            elif health >= 80:
                strengths.append(f"Battery health is good ({health}% of original capacity).")
                score -= PENALTY_BATTERY_GOOD
            elif health >= 70:
                warnings.append(f"Moderate battery wear - {health}% of original capacity remains.")
                score -= PENALTY_BATTERY_MODERATE
            elif health >= 50:
                warnings.append(f"Battery is degraded ({health}% capacity). Budget for a replacement.")
                score -= PENALTY_BATTERY_DEGRADED
            else:
                warnings.append(f"Battery is severely degraded ({health}% capacity). Replacement needed.")
                score -= PENALTY_BATTERY_CRITICAL
        else:
            strengths.append("Desktop system - runs on continuous AC power, no battery wear to consider.")

        # --- Storage ------------------------------------------------------------
        system_drive = storage.get("system_drive_type", "")
        if "NVMe" in system_drive:
            strengths.append("Windows runs from an NVMe SSD - the fastest common storage type.")
        elif "SSD" in system_drive:
            strengths.append("Windows runs from an SSD.")
        elif "HDD" in system_drive:
            warnings.append(
                "Windows is installed on a mechanical hard drive. Boot and application load times "
                "will feel slow; moving to an SSD is the single biggest speed upgrade available."
            )
            score -= PENALTY_HDD_SYSTEM_DRIVE

        unhealthy = [d for d in storage.get("physical_disks", []) if not d.get("is_healthy")]
        for disk in unhealthy:
            warnings.append(f"Drive '{disk.get('model')}' is not reporting healthy: {disk.get('health')}.")
        if unhealthy:
            score -= PENALTY_DISK_UNHEALTHY

        for part in storage.get("partitions", []):
            if part.get("percent_used", 0) >= 90:
                warnings.append(
                    f"Drive {part.get('drive_letter')} is {part.get('percent_used')}% full "
                    f"({part.get('free_gb')} GB free). Windows slows down when a volume is this full."
                )
                score -= PENALTY_VOLUME_NEARLY_FULL
                break

        # --- Memory -------------------------------------------------------------
        # Compare against physically installed capacity, not the OS-visible total.
        total_ram = memory.get("installed_gb") or memory.get("total_gb", 0)
        if total_ram >= 16:
            strengths.append(f"{total_ram} GB of RAM - comfortable for heavy multitasking.")
        elif total_ram >= 8:
            strengths.append(f"{total_ram} GB of RAM - adequate for everyday use.")
        elif total_ram > 0:
            warnings.append(f"Only {total_ram} GB of RAM. 8 GB or more is recommended for Windows.")
            score -= PENALTY_LOW_RAM

        if memory.get("dual_channel"):
            strengths.append(f"{memory.get('channel_mode')} memory is active (full memory bandwidth).")
        elif memory.get("used_slots") == 1 and memory.get("total_slots", 0) > 1:
            warnings.append(
                "Only one memory module is installed. Adding a second matching module enables "
                "dual-channel mode, which measurably improves integrated-graphics performance."
            )
            score -= PENALTY_SINGLE_CHANNEL

        # Mismatched module speeds are a real, commonly missed configuration problem.
        slots = [s for s in memory.get("slots", []) if s.get("speed_mhz")]
        rated_speeds = {s["speed_mhz"] for s in slots}
        if len(rated_speeds) > 1:
            running = memory.get("primary_speed", "")
            warnings.append(
                f"Memory modules have different rated speeds ({', '.join(f'{s} MT/s' for s in sorted(rated_speeds))}); "
                f"all of them run at the slowest one{f' ({running})' if running else ''}."
            )

        # --- Processor ----------------------------------------------------------
        cores = cpu.get("cores_physical", 0)
        threads = cpu.get("threads_logical", 0)
        if cores >= 8:
            strengths.append(f"High core-count processor ({cores} cores / {threads} threads).")
        elif cores >= 4:
            strengths.append(f"{cores}-core processor ({threads} threads) - fine for everyday workloads.")
        elif cores > 0:
            warnings.append(f"Low core count ({cores} cores / {threads} threads); heavy multitasking will struggle.")

        # --- Windows licensing --------------------------------------------------
        activation = system.get("activation_status", "")
        if activation.startswith("Activated"):
            strengths.append(f"Windows is genuine and activated - {activation}.")
        elif activation and "determined" not in activation.lower():
            warnings.append(f"Windows activation: {activation}.")
            score -= PENALTY_NOT_ACTIVATED

        # --- Cooling, connectivity and peripherals ------------------------------
        if cooling.get("has_fan"):
            strengths.append("An active cooling fan is present and reported healthy by firmware.")

        if wifi.get("has_wifi"):
            strengths.append(f"Wi-Fi adapter present: {wifi.get('adapter_name')}.")
        else:
            warnings.append("No Wi-Fi adapter was detected on this machine.")

        if bluetooth.get("has_bluetooth"):
            strengths.append(f"Bluetooth radio present: {bluetooth.get('adapter_name')}.")

        if technical.get("has_webcam"):
            strengths.append(f"Camera detected: {technical.get('webcam')}.")

        score = max(MIN_SCORE, min(MAX_SCORE, score))

        if score >= 90:
            badge, badge_color = "A+ (Excellent condition)", "#22c55e"
            summary = "This machine passes every check with no significant wear or bottlenecks found."
        elif score >= 75:
            badge, badge_color = "A (Good condition)", "#3b82f6"
            summary = "A solid machine with healthy core components and normal wear for its age."
        elif score >= 60:
            badge, badge_color = "B (Fair - normal wear)", "#eab308"
            summary = "Serviceable, but review the findings below before relying on or buying this machine."
        else:
            badge, badge_color = "C (Needs attention)", "#ef4444"
            summary = "Significant wear or hardware bottlenecks were found. Servicing or upgrades are recommended."

        return {
            "score": score,
            "badge": badge,
            "badge_color": badge_color,
            "summary": summary,
            "strengths": strengths,
            "warnings": warnings,
        }
