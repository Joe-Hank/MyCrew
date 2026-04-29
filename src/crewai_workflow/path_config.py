"""
路径配置加载器
=============

从 config/project_paths.yaml 读取流程路径配置，
消除代码中的硬编码路径。
"""

from pathlib import Path

import yaml

_CONFIG_PATH = Path(__file__).parent / "config" / "project_paths.yaml"

_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            _cache = yaml.safe_load(f) or {}
    return _cache


def get_flow_paths(flow_name: str) -> dict:
    """���回指定 flow 的路径配置，缺失时回退到 defaults"""
    cfg = _load()
    defaults = cfg.get("defaults", {})
    flow_cfg = cfg.get("flows", {}).get(flow_name, {})
    merged = {**defaults, **flow_cfg}
    return merged


def get_allowed_roots(flow_name: str) -> list[str]:
    """返回指定 flow 的 allowed_roots 列表"""
    paths = get_flow_paths(flow_name)
    return paths.get("allowed_roots", [paths.get("unity_project_root", "")])


def get_unity_project_root(flow_name: str = "") -> str:
    """返回 Unity 项目根路径"""
    if flow_name:
        return get_flow_paths(flow_name).get("unity_project_root", "")
    return _load().get("defaults", {}).get("unity_project_root", "")


def get_all_flow_names() -> list[str]:
    """返回所有已配置的 flow 名称"""
    return list(_load().get("flows", {}).keys())
