"""
配置 API

GET  /api/config/{category}      — 读取配置
PUT  /api/config/{category}      — 更新配置
GET  /api/config/llm-providers   — 读取 LLM 服务商列表
PUT  /api/config/llm-providers   — 更新 LLM 服务商列表
"""
from __future__ import annotations

import logging
from pathlib import Path

import yaml
from fastapi import APIRouter
from models.schemas import ApiResponse, ConfigUpdateRequest
from paths import CONFIG_DIR

logger = logging.getLogger(__name__)

router = APIRouter(tags=["config"])

_config_svc = None

LLM_PROVIDERS_PATH = CONFIG_DIR / "llm_providers.yaml"


def init_config_api(config_svc):
    global _config_svc
    _config_svc = config_svc


@router.get("/config/llm-providers")
async def get_llm_providers() -> ApiResponse:
    """读取 LLM 服务商与模型列表"""
    try:
        if not LLM_PROVIDERS_PATH.exists():
            return ApiResponse.success({"providers": []})
        data = yaml.safe_load(LLM_PROVIDERS_PATH.read_text(encoding="utf-8"))
        return ApiResponse.success(data or {"providers": []})
    except Exception as e:
        logger.exception("Failed to read llm_providers.yaml")
        return ApiResponse.fail(str(e))


@router.put("/config/llm-providers")
async def update_llm_providers(req: dict) -> ApiResponse:
    """更新 LLM 服务商与模型列表"""
    try:
        providers = req.get("providers")
        if providers is None:
            return ApiResponse.fail("Missing 'providers' field")
        LLM_PROVIDERS_PATH.parent.mkdir(parents=True, exist_ok=True)
        LLM_PROVIDERS_PATH.write_text(
            yaml.dump({"providers": providers}, allow_unicode=True, default_flow_style=False),
            encoding="utf-8",
        )
        logger.info("LLM providers config updated")
        return ApiResponse.success({"providers": providers})
    except Exception as e:
        logger.exception("Failed to update llm_providers.yaml")
        return ApiResponse.fail(str(e))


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
