"""
路径配置加载器
=============

从 config/project_paths.yaml 读取环境级配置（tool_output_dirs 等）。
项目路径（unity_project_root、allowed_roots）必须由指令文件 options 提供，
此模块不提供默认值，避免静默使用错误路径。
"""

from pathlib import Path

import yaml

_CONFIG_PATH = Path(__file__).parent / "config" / "project_paths.yaml"

_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                _cache = yaml.safe_load(f) or {}
        else:
            _cache = {}
    return _cache


def get_defaults() -> dict:
    return _load().get("defaults", {})


def get_allowed_roots() -> list[str]:
    roots = get_defaults().get("allowed_roots", [])
    return [r for r in roots if r]


def get_unity_project_root() -> str:
    return get_defaults().get("unity_project_root", "")
