"""
项目管理 API

POST /api/project/start         — 启动新项目
POST /api/project/{id}/confirm  — 确认 PRD, 开始执行
POST /api/project/{id}/pause    — 暂停项目
POST /api/project/{id}/respond  — 回传用户输入
GET  /api/project/{id}          — 获取项目状态
GET  /api/projects              — 列出所有项目
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from fastapi import APIRouter
from models.schemas import ApiResponse, StartProjectRequest

if TYPE_CHECKING:
    from services.harness_svc import HarnessService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["project"])

# 运行时注入 (由 main.py 设置)
_harness_svc: HarnessService | None = None


def init_project_api(harness_svc: HarnessService) -> None:
    global _harness_svc
    _harness_svc = harness_svc


@router.post("/project/start")
async def start_project(req: StartProjectRequest) -> ApiResponse:
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        project_id = await _harness_svc.start_project(req.instruction_yaml)
        return ApiResponse.success({"project_id": project_id})
    except Exception as e:
        logger.exception("Failed to start project")
        return ApiResponse.fail(str(e))


@router.post("/project/{project_id}/confirm")
async def confirm_project(project_id: str) -> ApiResponse:
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        await _harness_svc.confirm_plan(project_id)
        return ApiResponse.success()
    except ValueError as e:
        return ApiResponse.fail(str(e))
    except Exception as e:
        logger.exception("Failed to confirm project")
        return ApiResponse.fail(str(e))


@router.post("/project/{project_id}/pause")
async def pause_project(project_id: str) -> ApiResponse:
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        await _harness_svc.pause_project(project_id)
        return ApiResponse.success()
    except ValueError as e:
        return ApiResponse.fail(str(e))
    except Exception as e:
        logger.exception("Failed to pause project")
        return ApiResponse.fail(str(e))


@router.post("/project/{project_id}/respond")
async def respond_to_project(project_id: str, req: dict) -> ApiResponse:
    """前端回传用户输入 (REVIEW/PAUSED 状态)"""
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        response = req.get("response", "")
        await _harness_svc.respond_to_input(project_id, response)
        return ApiResponse.success()
    except ValueError as e:
        return ApiResponse.fail(str(e))
    except Exception as e:
        logger.exception("Failed to respond")
        return ApiResponse.fail(str(e))


@router.get("/project/{project_id}")
async def get_project(project_id: str) -> ApiResponse:
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        state = await _harness_svc.get_project_state(project_id)
        return ApiResponse.success(state)
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.get("/projects")
async def list_projects() -> ApiResponse:
    if not _harness_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        projects = await _harness_svc.list_projects()
        return ApiResponse.success(projects)
    except Exception as e:
        logger.exception("Failed to list projects")
        return ApiResponse.fail(str(e))
