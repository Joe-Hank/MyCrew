"""
MCP Server 配置中心
===================

集中定义所有 MCP Server 的连接配置。
各 Crew/Agent 按需引用，避免重复配置。

当前已验证可用的 MCP:
  - Blender (stdio, uvx blender-mcp)
  - Unity   (stdio, npx mcp-unity)
  - Figma   (http, mcp.figma.com)
  - Notion  (http, mcp.notion.com)
  - Coze    (http, api.coze.cn)

需要安装/配置后启用的 MCP:
  - ComfyUI (需安装 comfyui-mcp 或 mcp-server-comfyui)
  - GitHub  (需设置 GITHUB_TOKEN)
  - Tavily Search (需设置 TAVILY_API_KEY)
  - Filesystem (内置)
"""

import os
import shutil

from crewai.mcp.config import MCPServerStdio, MCPServerHTTP

# ── 路径工具 ─────────────────────────────────────────────────

def _find_uvx() -> str:
    return shutil.which("uvx") or "uvx"


def _find_npx() -> str:
    return shutil.which("npx") or "npx"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  MCP Server 定义
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# ── 3D & Game Engine ─────────────────────────────────────────

def blender_mcp() -> MCPServerStdio:
    """Blender MCP — 3D 建模、动画、渲染"""
    return MCPServerStdio(
        command=_find_uvx(),
        args=["blender-mcp"],
        cache_tools_list=True,
    )


def unity_mcp() -> MCPServerHTTP:
    """Unity MCP — 场景编辑、Prefab、构建（本地 HTTP 服务）"""
    port = os.getenv("UNITY_MCP_PORT", "8090")
    return MCPServerHTTP(
        url=f"http://127.0.0.1:{port}/mcp",
        cache_tools_list=True,
    )


# ── 设计工具 ─────────────────────────────────────────────────

def figma_mcp() -> MCPServerHTTP:
    """Figma MCP — UI/UX 设计、原型"""
    return MCPServerHTTP(
        url="https://mcp.figma.com/mcp",
        cache_tools_list=True,
    )


def comfyui_mcp() -> MCPServerStdio:
    """ComfyUI MCP — AI 图像生成 (npx comfyui-mcp)"""
    return MCPServerStdio(
        command=_find_npx(),
        args=["-y", "comfyui-mcp"],
        cache_tools_list=True,
    )


# ── 协作 & 文档 ──────────────────────────────────────────────

def notion_mcp() -> MCPServerStdio | None:
    """Notion MCP — 文档、看板、知识库（需要 NOTION_API_TOKEN）"""
    token = os.getenv("NOTION_API_TOKEN")
    if not token:
        return None
    return MCPServerStdio(
        command=_find_npx(),
        args=["-y", "@notionhq/notion-mcp-server"],
        env={"OPENAPI_MCP_HEADERS": f'{{"Authorization":"Bearer {token}","Notion-Version":"2022-06-28"}}'},
        cache_tools_list=True,
    )


def github_mcp() -> MCPServerStdio | None:
    """GitHub MCP — 代码仓库、Issue、PR"""
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return None
    return MCPServerStdio(
        command=_find_npx(),
        args=["-y", "@modelcontextprotocol/server-github"],
        env={"GITHUB_TOKEN": token},
        cache_tools_list=True,
    )


# ── 搜索 ─────────────────────────────────────────────────────

def tavily_mcp() -> MCPServerStdio | None:
    """Tavily Search MCP — AI 优化的网页搜索"""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return None
    return MCPServerStdio(
        command=_find_npx(),
        args=["-y", "tavily-mcp@latest"],
        env={"TAVILY_API_KEY": api_key},
        cache_tools_list=True,
    )


# ── 文件系统 ─────────────────────────────────────────────────

def filesystem_mcp(allowed_dirs: list[str] | None = None) -> MCPServerStdio:
    """Filesystem MCP — 文件读写访问"""
    dirs = allowed_dirs or [r"D:\UnityProjects\Not Guilty"]
    return MCPServerStdio(
        command=_find_npx(),
        args=["-y", "@modelcontextprotocol/server-filesystem"] + dirs,
        cache_tools_list=True,
    )


# ── AI 工具 ──────────────────────────────────────────────────

def coze_mcp() -> MCPServerHTTP | None:
    """Coze MCP — AI 工作流平台"""
    token = os.getenv("COZE_API_TOKEN")
    if not token:
        return None
    return MCPServerHTTP(
        url="https://api.coze.cn/mcp",
        headers={"Authorization": f"Bearer {token}"},
        cache_tools_list=True,
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Agent → MCP 映射表
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def get_agent_mcps(agent_key: str) -> list:
    """根据 Agent 角色返回其需要的 MCP 列表（跳过未安装/无 Key 的）"""

    _mapping = {
        # 项目管理
        "project_manager":    [notion_mcp, github_mcp, tavily_mcp],

        # 策划团队
        "system_designer":    [notion_mcp, tavily_mcp],
        "level_designer":     [unity_mcp, notion_mcp, tavily_mcp],
        "narrative_designer": [notion_mcp, tavily_mcp],

        # 技术团队
        "technical_artist":   [unity_mcp, blender_mcp, filesystem_mcp],
        "unity_developer":    [unity_mcp, github_mcp, filesystem_mcp],
        "qa_engineer":        [unity_mcp, github_mcp, filesystem_mcp],

        # 美术团队
        "art_director":       [notion_mcp, figma_mcp, tavily_mcp],
        "concept_artist":     [comfyui_mcp, figma_mcp, tavily_mcp],
        "modeler_3d":         [blender_mcp, unity_mcp],
        "animator":           [blender_mcp, unity_mcp],
        "vfx_artist":         [unity_mcp, blender_mcp],
        "ui_ux_designer":     [figma_mcp, unity_mcp],

        # 音频团队
        "audio_designer":     [unity_mcp, filesystem_mcp, tavily_mcp],
    }

    factories = _mapping.get(agent_key, [])
    mcps = []
    for factory in factories:
        try:
            mcp = factory()
            if mcp is not None:
                mcps.append(mcp)
        except Exception:
            pass
    return mcps
