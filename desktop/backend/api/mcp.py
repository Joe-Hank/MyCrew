"""
MCP 管理 API

GET  /api/mcp/status                — 所有 MCP 连接状态
POST /api/mcp/{name}/start          — 启动 MCP 服务进程
POST /api/mcp/{name}/stop           — 停止 MCP 服务进程
POST /api/mcp/{name}/test           — 双端检测 (服务端 + 程序端)
POST /api/mcp/{name}/start-exe      — 启动关联 exe
POST /api/mcp/{name}/stop-exe       — 停止关联 exe
PUT  /api/mcp/{name}/config         — 更新 MCP 配置 (如 associated_exe)
POST /api/mcp/reconnect-all         — 全部重连
POST /api/mcp/test-all              — 全部测试
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from models.schemas import ApiResponse

router = APIRouter(tags=["mcp"])

_mcp_svc = None


def init_mcp_api(mcp_svc):
    global _mcp_svc
    _mcp_svc = mcp_svc


class MCPConfigUpdate(BaseModel):
    associated_exe: str | None = None
    associated_exe_args: list[str] | None = None
    test_endpoint: str | None = None


def _check_svc():
    if not _mcp_svc:
        return ApiResponse.fail("Service not initialized")
    return None


@router.get("/mcp/status")
async def mcp_status() -> ApiResponse:
    if err := _check_svc():
        return err
    status = await _mcp_svc.get_all_status()
    return ApiResponse.success(status)


@router.post("/mcp/{name}/start")
async def start_mcp(name: str) -> ApiResponse:
    """启动 MCP 服务进程"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.start_service(name)
        return ApiResponse.success(result)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/stop")
async def stop_mcp(name: str) -> ApiResponse:
    """停止 MCP 服务进程"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.stop_service(name)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/test")
async def test_mcp(name: str) -> ApiResponse:
    """双端检测: 服务端进程存活 + 程序端协议握手"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.test_connection(name)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/start-exe")
async def start_associated_exe(name: str) -> ApiResponse:
    """启动关联 exe 程序"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.start_associated_exe(name)
        return ApiResponse.success(result)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/stop-exe")
async def stop_associated_exe(name: str) -> ApiResponse:
    """停止关联 exe 程序"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.stop_associated_exe(name)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.put("/mcp/{name}/config")
async def update_mcp_config(name: str, body: MCPConfigUpdate) -> ApiResponse:
    """更新 MCP 配置 (如关联 exe 路径)"""
    if err := _check_svc():
        return err
    try:
        updates = body.model_dump(exclude_none=True)
        result = await _mcp_svc.update_config(name, updates)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/reconnect-all")
async def reconnect_all() -> ApiResponse:
    """全部重连 (启动 + 测试)"""
    if err := _check_svc():
        return err
    results = await _mcp_svc.reconnect_all()
    return ApiResponse.success(results)


@router.post("/mcp/test-all")
async def test_all() -> ApiResponse:
    """全部测试连接"""
    if err := _check_svc():
        return err
    results = await _mcp_svc.test_all_connections()
    return ApiResponse.success(results)


# ── 兼容旧接口 (前端可能还在用) ──────────────────────────────

@router.post("/mcp/{name}/connect")
async def connect_mcp_compat(name: str) -> ApiResponse:
    """兼容旧接口: connect = start + test"""
    if err := _check_svc():
        return err
    try:
        await _mcp_svc.start_service(name)
        import asyncio
        await asyncio.sleep(2)
        result = await _mcp_svc.test_connection(name)
        return ApiResponse.success(result)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        return ApiResponse.fail(str(e))


@router.post("/mcp/{name}/disconnect")
async def disconnect_mcp_compat(name: str) -> ApiResponse:
    """兼容旧接口: disconnect = stop"""
    if err := _check_svc():
        return err
    try:
        result = await _mcp_svc.stop_service(name)
        return ApiResponse.success(result)
    except ValueError as e:
        return ApiResponse.fail(str(e))
