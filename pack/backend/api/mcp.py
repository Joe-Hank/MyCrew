"""
MCP 管理 API

GET  /api/mcp/status           — 所有 MCP 连接状态
POST /api/mcp/{name}/connect   — 连接指定 MCP
POST /api/mcp/{name}/disconnect — 断开指定 MCP
POST /api/mcp/reconnect-all    — 全部重连
"""
from __future__ import annotations

from fastapi import APIRouter
from models.schemas import ApiResponse

router = APIRouter(tags=["mcp"])

_mcp_svc = None


def init_mcp_api(mcp_svc):
    global _mcp_svc
    _mcp_svc = mcp_svc


@router.get("/mcp/status")
async def mcp_status() -> ApiResponse:
    if not _mcp_svc:
        return ApiResponse.fail("Service not initialized")
    status = await _mcp_svc.get_all_status()
    return ApiResponse.success(status)


@router.post("/mcp/{name}/connect")
async def connect_mcp(name: str) -> ApiResponse:
    if not _mcp_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        result = await _mcp_svc.connect(name)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/disconnect")
async def disconnect_mcp(name: str) -> ApiResponse:
    if not _mcp_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        await _mcp_svc.disconnect(name)
        return ApiResponse.success(None)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/reconnect-all")
async def reconnect_all() -> ApiResponse:
    if not _mcp_svc:
        return ApiResponse.fail("Service not initialized")
    results = await _mcp_svc.reconnect_all()
    return ApiResponse.success(results)
