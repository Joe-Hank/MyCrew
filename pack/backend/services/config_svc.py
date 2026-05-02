"""
配置读写服务

支持分类: mcp / llm / paths / app
配置文件: data/config/app_config.yaml
热重载: 写入后自动通知相关服务
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "config" / "app_config.yaml"

# 默认配置模板
DEFAULT_CONFIG: dict[str, Any] = {
    "mcp": {
        "heartbeat_interval_s": 30,
        "max_retry": 3,
        "servers": {},
    },
    "llm": {
        "default_model": "anthropic/claude-sonnet-4-20250514",
        "models": {
            "claude": {"provider": "anthropic", "model": "claude-sonnet-4-20250514"},
            "gpt4": {"provider": "openai", "model": "gpt-4o"},
            "deepseek": {"provider": "deepseek", "model": "deepseek-chat"},
        },
        "thinking_enabled": False,
    },
    "paths": {
        "output_dir": "output",
        "instructions_dir": "instructions",
        "config_dir": "config",
    },
    "app": {
        "backend_port": 18321,
        "log_level": "INFO",
        "log_max_entries": 5000,
        "auto_archive_days": 7,
    },
}

VALID_CATEGORIES = {"mcp", "llm", "paths", "app"}


class ConfigService:
    def __init__(self, config_path: str | Path | None = None):
        self._path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self._config: dict[str, Any] = {}
        self._load()

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def get(self, category: str) -> dict[str, Any]:
        """读取指定分类配置"""
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}. Must be one of {VALID_CATEGORIES}")
        return self._config.get(category, DEFAULT_CONFIG.get(category, {}))

    def get_all(self) -> dict[str, Any]:
        """读取全部配置"""
        return dict(self._config)

    def update(self, category: str, data: dict[str, Any]) -> dict[str, Any]:
        """更新指定分类配置并持久化"""
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}")

        current = self._config.get(category, {})
        if isinstance(current, dict):
            current.update(data)
            self._config[category] = current
        else:
            self._config[category] = data

        self._save()
        logger.info("Config [%s] updated", category)
        return self._config[category]

    def reset(self, category: str) -> dict[str, Any]:
        """重置指定分类为默认值"""
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}")
        self._config[category] = DEFAULT_CONFIG.get(category, {})
        self._save()
        return self._config[category]

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if self._path.exists():
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    loaded = yaml.safe_load(f) or {}
                # 合并默认值 (确保新增字段有默认值)
                for key in DEFAULT_CONFIG:
                    if key not in loaded:
                        loaded[key] = DEFAULT_CONFIG[key]
                self._config = loaded
                logger.info("Config loaded from %s", self._path)
                return
            except Exception:
                logger.exception("Failed to load config, using defaults")

        self._config = dict(DEFAULT_CONFIG)
        self._save()
        logger.info("Config initialized with defaults at %s", self._path)

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            yaml.dump(self._config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
