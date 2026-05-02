"""
配置 API

GET  /api/config/{category} — 读取配置
PUT  /api/config/{category} — 更新配置
"""
from __future__ import annotations

from fastapi import APIRouter
from models.schemas import ApiResponse, ConfigUpdateRequest

router = APIRouter(tags=["config"])

_config_svc = None


def init_config_api(config_svc):
    global _config_svc
    _config_svc = config_svc


@router.get("/config/{category}")
async def get_config(category: str) -> ApiResponse:
    if not _config_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        data = _config_svc.get(category)
        return ApiResponse.success(data)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.put("/config/{category}")
async def update_config(category: str, req: ConfigUpdateRequest) -> ApiResponse:
    if not _config_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        data = _config_svc.update(category, req.content)
        return ApiResponse.success(data)
    except ValueError as e:
        return ApiResponse.fail(str(e))
