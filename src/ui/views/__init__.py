# Views package
from .battery_view import BatteryView
from .board_os_view import BoardOsView
from .connectivity_tech_view import ConnectivityTechView
from .cpu_ram_view import CpuRamView
from .gpu_display_view import GpuDisplayView
from .overview_view import OverviewView
from .performance_view import PerformanceView
from .storage_view import StorageView
from .support_view import SupportView
from .tests_view import TestsView

__all__ = [
    "BatteryView",
    "BoardOsView",
    "ConnectivityTechView",
    "CpuRamView",
    "GpuDisplayView",
    "OverviewView",
    "PerformanceView",
    "StorageView",
    "SupportView",
    "TestsView",
]
