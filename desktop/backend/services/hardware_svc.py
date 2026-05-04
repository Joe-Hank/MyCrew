"""
硬件监控服务

使用 psutil 采集 CPU/RAM/GPU/VRAM/磁盘 IO
定时通过 EventBus 推送 hardware.stats 事件
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore[assignment]

try:
    import pynvml

    _NVML_AVAILABLE = True
except ImportError:
    pynvml = None  # type: ignore[assignment]
    _NVML_AVAILABLE = False

if TYPE_CHECKING:
    from event_bus import EventBus

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 5


class HardwareService:
    def __init__(self, event_bus: EventBus):
        self._bus = event_bus
        self._task: asyncio.Task | None = None
        self._gpu_initialized = False

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def get_stats(self) -> dict[str, Any]:
        """一次性采集当前硬件状态"""
        return self._collect()

    async def start_polling(self) -> None:
        """启动后台定时推送"""
        if self._task is not None:
            return
        self._task = asyncio.get_event_loop().create_task(self._poll_loop())
        logger.info("Hardware polling started (interval=%ds)", POLL_INTERVAL_S)

    async def stop_polling(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None
            logger.info("Hardware polling stopped")

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    async def _poll_loop(self) -> None:
        while True:
            try:
                stats = self._collect()
                await self._bus.publish("hardware.stats", stats)
            except Exception:
                logger.exception("Hardware poll error")
            await asyncio.sleep(POLL_INTERVAL_S)

    def _collect(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "cpu": 0.0,
            "ram": {"used": 0, "total": 0},
            "disk_io": "normal",
        }

        if psutil is None:
            return result

        # CPU
        result["cpu"] = psutil.cpu_percent(interval=0)

        # RAM
        mem = psutil.virtual_memory()
        result["ram"] = {
            "used": round(mem.used / (1024**3), 2),
            "total": round(mem.total / (1024**3), 2),
        }

        # Disk IO
        try:
            counters = psutil.disk_io_counters()
            if counters:
                busy = getattr(counters, "busy_time", 0)
                if busy > 80:
                    result["disk_io"] = "critical"
                elif busy > 50:
                    result["disk_io"] = "high"
                else:
                    result["disk_io"] = "normal"
        except Exception:
            result["disk_io"] = "normal"

        # GPU (NVIDIA via pynvml)
        gpu_info = self._collect_gpu()
        if gpu_info:
            result["gpu"] = gpu_info["gpu"]
            result["vram"] = gpu_info["vram"]

        return result

    def _collect_gpu(self) -> dict[str, Any] | None:
        if not _NVML_AVAILABLE or pynvml is None:
            return None

        try:
            if not self._gpu_initialized:
                pynvml.nvmlInit()
                self._gpu_initialized = True

            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode("utf-8")

            return {
                "gpu": {
                    "usage": util.gpu,
                    "model": name,
                },
                "vram": {
                    "used": round(mem.used / (1024**3), 2),
                    "total": round(mem.total / (1024**3), 2),
                },
            }
        except Exception:
            logger.debug("GPU info unavailable", exc_info=True)
            return None
