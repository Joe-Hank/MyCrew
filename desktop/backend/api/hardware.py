"""
硬件监控 API

GET /api/hardware/stats — CPU/RAM/GPU/VRAM/磁盘 IO
"""
from __future__ import annotations

from fastapi import APIRouter
from models.schemas import ApiResponse

router = APIRouter(tags=["hardware"])

_hardware_svc = None


def init_hardware_api(hardware_svc):
    global _hardware_svc
    _hardware_svc = hardware_svc


@router.get("/hardware/stats")
async def hardware_stats() -> ApiResponse:
    if not _hardware_svc:
        return ApiResponse.fail("Service not initialized")
    stats = await _hardware_svc.get_stats()
    return ApiResponse.success(stats)
