"""
任务 API

GET  /api/project/{id}/tasks    — 获取项目的所有任务
GET  /api/project/{id}/dag      — 获取 DAG 布局
GET  /api/project/{id}/progress — 获取项目进度
POST /api/task/{id}/respond     — 回传用户交互响应
POST /api/task/{id}/chat        — 与 Agent 对话
GET  /api/logs                  — 获取最近日志
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from fastapi import APIRouter, Query
from models.schemas import ApiResponse, TaskRespondRequest, TaskChatRequest

if TYPE_CHECKING:
    from services.task_svc import TaskService
    from services.log_svc import LogService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["task"])

# 运行时注入 (由 main.py 设置)
_task_svc: TaskService | None = None
_log_svc: LogService | None = None


def init_task_api(task_svc: TaskService, log_svc: LogService) -> None:
    global _task_svc, _log_svc
    _task_svc = task_svc
    _log_svc = log_svc


@router.get("/project/{project_id}/tasks")
async def get_tasks(project_id: str) -> ApiResponse:
    if not _task_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        tasks = await _task_svc.get_tasks(project_id)
        return ApiResponse.success(tasks)
    except Exception as e:
        logger.exception("Failed to get tasks")
        return ApiResponse.fail(str(e))


@router.get("/project/{project_id}/dag")
async def get_dag(project_id: str) -> ApiResponse:
    if not _task_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        dag = await _task_svc.get_dag_layout(project_id)
        return ApiResponse.success(dag)
    except Exception as e:
        logger.exception("Failed to get DAG")
        return ApiResponse.fail(str(e))


@router.get("/project/{project_id}/progress")
async def get_progress(project_id: str) -> ApiResponse:
    if not _task_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        progress = await _task_svc.get_progress(project_id)
        return ApiResponse.success(progress)
    except Exception as e:
        logger.exception("Failed to get progress")
        return ApiResponse.fail(str(e))


@router.post("/task/{task_id}/respond")
async def respond_to_input(task_id: str, req: TaskRespondRequest) -> ApiResponse:
    if not _task_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        # request_id 格式: project_id:input:xxxx, 前端需传完整 request_id
        await _task_svc.respond_to_input(req.project_id, req.response)
        return ApiResponse.success()
    except Exception as e:
        logger.exception("Failed to respond to input")
        return ApiResponse.fail(str(e))


@router.post("/task/{task_id}/chat")
async def chat_with_agent(task_id: str, req: TaskChatRequest) -> ApiResponse:
    if not _task_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        result = await _task_svc.chat_with_agent(task_id, req.message)
        return ApiResponse.success({"message": result})
    except Exception as e:
        logger.exception("Failed to chat with agent")
        return ApiResponse.fail(str(e))


@router.get("/logs")
async def get_logs(
    limit: int = Query(100, ge=1, le=1000),
    level: str | None = Query(None),
    project_id: str | None = Query(None),
) -> ApiResponse:
    if not _log_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        logs = await _log_svc.get_recent(limit=limit, level=level, project_id=project_id)
        return ApiResponse.success(logs)
    except Exception as e:
        logger.exception("Failed to get logs")
        return ApiResponse.fail(str(e))
