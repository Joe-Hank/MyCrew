"""
LLM 工厂 — 根据模型名自动路由到对应 API 提供商
================================================

支持的提供商：
  - dashscope (阿里云): qwen-plus, qwen-max, qwen-turbo, qwen-coder-plus
  - deepseek (DeepSeek 官方): deepseek-v4-pro, deepseek-v4-flash 等
  - zhipuai  (智谱AI): glm-4-plus, glm-4-flash, glm-5.1 等
"""

import os

from crewai import LLM

_PROVIDER_REGISTRY: dict[str, dict] = {
    "dashscope": {
        "prefix": "dashscope",
        "api_key_env": "OPENAI_API_KEY",
        "base_url_env": "OPENAI_API_BASE",
        "base_url_default": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "deepseek": {
        # DeepSeek 官方 API (api.deepseek.com)
        "prefix": "deepseek",
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_API_BASE",
        "base_url_default": "https://api.deepseek.com",
    },
    "zhipuai": {
        "prefix": "hosted_vllm",
        "api_key_env": "ZHIPUAI_API_KEY",
        "base_url_env": "ZHIPUAI_API_BASE",
        "base_url_default": "https://open.bigmodel.cn/api/paas/v4/",
    },
}

_MODEL_PREFIX_MAP: dict[str, str] = {
    "qwen-": "dashscope",
    "deepseek-": "deepseek",
    "glm-": "zhipuai",
}


def _detect_provider(model: str) -> str:
    for prefix, provider in _MODEL_PREFIX_MAP.items():
        if model.startswith(prefix):
            return provider
    return "dashscope"


def make_llm(model: str) -> LLM:
    provider = _detect_provider(model)
    reg = _PROVIDER_REGISTRY[provider]

    return LLM(
        model=f"{reg['prefix']}/{model}",
        api_key=os.getenv(reg["api_key_env"], ""),
        base_url=os.getenv(reg["base_url_env"], reg["base_url_default"]),
    )
