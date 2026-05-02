"""
Preflight — 运行前检查
=====================

在 flow 启动前执行快速检查：
  1. LLM API Key
  2. 路径存在性
  3. 工具链可用性（npx/uvx）
  4. MCP 连通性（轻量探测）

全部通过返回 True，有失败项打印结果并询问用户是否继续。
"""

import asyncio
import json
import os
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from crewai_workflow.path_config import get_allowed_roots, get_defaults

# 默认需要检查的 MCP 列表
_DEFAULT_MCPS: list[str] = ["Unity"]


def _check_mark(ok: bool) -> str:
    return "+" if ok else "x"


def _check_api_key() -> tuple[bool, str]:
    if os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_BASE"):
        base = os.getenv("OPENAI_API_BASE", "openai")
        provider = "dashscope" if "dashscope" in base else "openai"
        return True, f"API Key ({provider})"
    if os.getenv("ANTHROPIC_API_KEY"):
        return True, "API Key (anthropic)"
    return False, "API Key — not set (need OPENAI_API_KEY or OPENAI_API_BASE)"


def _check_paths() -> list[tuple[bool, str]]:
    results = []
    roots = get_allowed_roots()
    for root in roots:
        exists = Path(root).exists()
        results.append((exists, f"Path: {root}"))
    return results


def _check_tools() -> list[tuple[bool, str]]:
    results = []
    for cmd in ("npx", "uvx"):
        found = shutil.which(cmd) is not None
        label = f"Tool: {cmd}" if found else f"Tool: {cmd} — not found in PATH"
        results.append((found, label))
    return results


def _probe_http_local(url: str, timeout: float = 10.0) -> tuple[bool, str]:
    """快速探测本地 HTTP MCP（发送 initialize 握手）"""
    try:
        proxy_handler = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_handler)

        payload = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "preflight", "version": "1.0"},
            },
        }).encode()

        req = urllib.request.Request(
            url, data=payload, method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        resp = opener.open(req, timeout=timeout)
        body = resp.read().decode()
        if "result" in body:
            return True, "connected"
        return False, f"unexpected response: {body[:100]}"
    except urllib.error.URLError as e:
        return False, f"connection failed: {e.reason}"
    except Exception as e:
        return False, str(e)


def _check_mcp_env(name: str) -> tuple[bool, str]:
    """检查 MCP 需要的环境变量"""
    env_map = {
        "Tavily": "TAVILY_API_KEY",
        "GitHub": "GITHUB_TOKEN",
        "Notion": "NOTION_API_TOKEN",
    }
    if name in env_map:
        key = env_map[name]
        if os.getenv(key):
            return True, f"MCP: {name} ({key} set)"
        return False, f"MCP: {name} — {key} not set"
    return True, f"MCP: {name}"


def _check_mcps() -> list[tuple[bool, str]]:
    results = []
    needed = _DEFAULT_MCPS

    for mcp_name in needed:
        if mcp_name == "Unity":
            port = os.getenv("UNITY_MCP_PORT", "8090")
            url = f"http://127.0.0.1:{port}/mcp"
            ok, detail = _probe_http_local(url)
            label = f"MCP: Unity (localhost:{port})"
            if ok:
                results.append((True, label))
            else:
                results.append((False, f"{label} — {detail}"))

        elif mcp_name == "Filesystem":
            npx = shutil.which("npx")
            if npx:
                results.append((True, "MCP: Filesystem (npx available)"))
            else:
                results.append((False, "MCP: Filesystem — npx not found"))

        elif mcp_name == "Blender":
            uvx = shutil.which("uvx")
            if uvx:
                results.append((True, "MCP: Blender (uvx available)"))
            else:
                results.append((False, "MCP: Blender — uvx not found"))

        else:
            ok, label = _check_mcp_env(mcp_name)
            results.append((ok, label))

    # Tavily 单独检查（非 fatal）
    tavily_key = os.getenv("TAVILY_API_KEY")
    if tavily_key:
        results.append((True, "MCP: Tavily Search (API key set)"))
    else:
        results.append((False, "MCP: Tavily Search — TAVILY_API_KEY not set (optional)"))

    return results


def scan_instruction_deliverables(yaml_path: str | Path, project_root: str = "") -> str:
    """
    扫描指令文件中声明的交付物路径，检查哪些已存在。

    返回可直接注入 Planner prompt 的上下文文本。
    """
    import yaml as _yaml

    yaml_path = Path(yaml_path)
    if not yaml_path.exists():
        return ""

    with open(yaml_path, "r", encoding="utf-8") as f:
        instruction = _yaml.safe_load(f) or {}

    # 确定项目根目录
    root_str = project_root
    if not root_str:
        root_str = instruction.get("options", {}).get("unity_project_root", "")
    if not root_str:
        root_str = get_defaults().get("unity_project_root", "")
    if not root_str:
        return ""

    root = Path(root_str)
    deliverables = instruction.get("deliverables", [])
    if not deliverables:
        return ""

    lines = [f"项目根目录: {root}"]
    existing = []
    missing = []

    for d in deliverables:
        rel_path = d.get("path", "") if isinstance(d, dict) else str(d)
        desc = d.get("description", "") if isinstance(d, dict) else ""
        if not rel_path:
            continue

        abs_path = root / rel_path
        if abs_path.exists():
            size = abs_path.stat().st_size
            existing.append(f"  ✓ {rel_path} (已存在, {size} bytes) — {desc}")
        else:
            parent_exists = abs_path.parent.exists()
            if parent_exists:
                missing.append(f"  □ {rel_path} (不存在, 父目录已有) — {desc}")
            else:
                missing.append(f"  □ {rel_path} (不存在, 父目录也缺失) — {desc}")

    if existing:
        lines.append("已存在的文件:")
        lines.extend(existing)
    if missing:
        lines.append("不存在的文件:")
        lines.extend(missing)

    return "\n".join(lines)


def run_preflight() -> bool:
    """执行运行前检查，返回是否可以继续"""
    print("\n[Preflight]")
    print("-" * 50)

    all_checks: list[tuple[bool, str]] = []
    is_fatal: list[bool] = []

    # 1. API Key (fatal)
    ok, label = _check_api_key()
    all_checks.append((ok, label))
    is_fatal.append(True)

    # 2. Paths (fatal)
    for ok, label in _check_paths():
        all_checks.append((ok, label))
        is_fatal.append(True)

    # 3. Tools (fatal)
    for ok, label in _check_tools():
        all_checks.append((ok, label))
        is_fatal.append(True)

    # 4. MCPs (Unity is fatal, others are warnings)
    for ok, label in _check_mcps():
        all_checks.append((ok, label))
        fatal = "Unity" in label and "optional" not in label.lower()
        is_fatal.append(fatal)

    # Print results
    errors = 0
    warnings = 0
    for (ok, label), fatal in zip(all_checks, is_fatal):
        mark = _check_mark(ok)
        prefix = "  "
        if not ok and not fatal:
            warnings += 1
        elif not ok:
            errors += 1
        print(f"{prefix} [{mark}] {label}")

    print("-" * 50)

    if errors > 0:
        print(f"\n  {errors} error(s), {warnings} warning(s).")
        print("  Fix errors before continuing.\n")
        while True:
            try:
                choice = input("  Retry (r) / Continue anyway (c) / Quit (q): ").strip().lower()
                if choice in ("r", "retry"):
                    return run_preflight()
                if choice in ("c", "continue"):
                    return True
                if choice in ("q", "quit"):
                    return False
            except (EOFError, KeyboardInterrupt):
                return False
    elif warnings > 0:
        print(f"\n  {warnings} warning(s), no errors. Continuing.\n")
    else:
        print("\n  All checks passed.\n")

    return True
