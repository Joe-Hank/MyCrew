"""
Agent/Crew CRUD API

GET  /api/agents         — 列出所有 Agent 配置
GET  /api/agents/{key}   — 获取单个 Agent
PUT  /api/agents/{key}   — 更新 Agent 配置
GET  /api/crews          — 列出所有 Crew 配置
GET  /api/agents/{key}/skills — 获取技能积累
"""
from __future__ import annotations

from fastapi import APIRouter
from models.schemas import ApiResponse

router = APIRouter(tags=["agent"])

_agent_svc = None


def init_agent_api(agent_svc):
    global _agent_svc
    _agent_svc = agent_svc


@router.get("/agents")
async def list_agents() -> ApiResponse:
    if not _agent_svc:
        return ApiResponse.fail("Service not initialized")
    agents = await _agent_svc.list_agents()
    return ApiResponse.success(agents)


@router.get("/agents/{key}")
async def get_agent(key: str) -> ApiResponse:
    if not _agent_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        agent = await _agent_svc.get_agent(key)
        return ApiResponse.success(agent)
    except FileNotFoundError as e:
        return ApiResponse.fail(str(e))


@router.put("/agents/{key}")
async def update_agent(key: str, data: dict) -> ApiResponse:
    if not _agent_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        agent = await _agent_svc.update_agent(key, data)
        return ApiResponse.success(agent)
    except (FileNotFoundError, ValueError) as e:
        return ApiResponse.fail(str(e))


@router.get("/crews")
async def list_crews() -> ApiResponse:
    if not _agent_svc:
        return ApiResponse.fail("Service not initialized")
    crews = await _agent_svc.list_crews()
    return ApiResponse.success(crews)


@router.get("/agents/{key}/skills")
async def get_skills(key: str) -> ApiResponse:
    if not _agent_svc:
        return ApiResponse.fail("Service not initialized")
    skills = await _agent_svc.get_skills(key)
    return ApiResponse.success(skills)
