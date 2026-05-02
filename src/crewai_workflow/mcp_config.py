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
from pathlib import Path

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
    """Blender MCP — 3D 建模、动画、渲染

    注意: blender-mcp 需要 Blender 运行中并安装了对应的 MCP addon。
    Blender 会监听端口 9876，blender-mcp 通过 socket 连接到它。

    前置条件:
      1. 打开 Blender (D:\\Steam\\steamapps\\common\\Blender\\blender.exe)
      2. 安装 blender-mcp addon:
         pip install blender-mcp (已在项目 .venv 中安装)
      3. 在 Blender 中启用 addon 或运行 MCP 服务端脚本
    """
    # 使用项目 .venv 中安装的 blender-mcp，而非 uvx 动态下载
    venv_scripts = Path(__file__).parent.parent.parent / ".venv" / "Scripts"
    blender_mcp_exe = str(venv_scripts / "blender-mcp.exe")
    if not Path(blender_mcp_exe).exists():
        # 回退到 uvx
        return MCPServerStdio(
            command=_find_uvx(),
            args=["blender-mcp"],
            cache_tools_list=True,
        )
    return MCPServerStdio(
        command=blender_mcp_exe,
        args=[],
        cache_tools_list=True,
    )


def unity_mcp() -> MCPServerHTTP:
    """Unity MCP — 场景编辑���Prefab、构建（本地 HTTP 服务）"""
    port = os.getenv("UNITY_MCP_PORT", "8090")
    # 用 localhost 而非 127.0.0.1，避免 CrewAI 生成以数字开头的工具名
    # (OpenAI API 要求 function name 以字母或下划线开头)
    return MCPServerHTTP(
        url=f"http://localhost:{port}/mcp",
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
    """ComfyUI MCP — AI 图像生成

    前置条件: ComfyUI 服务运行在 localhost:8188
    安装: npm install -g comfyui-mcp（已全局安装）
    """
    # 使用全局安装的 comfyui-mcp，而非 npx 动态下载
    # 全局安装更稳定（避免 npx 缓存/检查 hang 死），且启动快 8 倍
    return MCPServerStdio(
        command="comfyui-mcp",
        args=[],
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
    if allowed_dirs is None:
        from crewai_workflow.path_config import get_allowed_roots
        dirs = get_allowed_roots()
    else:
        dirs = list(allowed_dirs)
    knowledge_dir = str(Path(__file__).parent / "knowledge")
    if knowledge_dir not in dirs:
        dirs.append(knowledge_dir)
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

def _get_tool_output_dirs() -> dict[str, str]:
    """从 project_paths.yaml 读取工具输出目录配置"""
    from crewai_workflow.path_config import _load
    cfg = _load()
    return cfg.get("tool_output_dirs", {})


def _comfyui_filesystem_mcp() -> MCPServerStdio:
    """ComfyUI 专用 Filesystem MCP — 包含 ComfyUI output 目录以支持文件投递"""
    from crewai_workflow.path_config import get_allowed_roots
    dirs = get_allowed_roots()
    tool_dirs = _get_tool_output_dirs()
    comfyui_output = tool_dirs.get("comfyui", "")
    if comfyui_output and comfyui_output not in dirs:
        dirs.append(comfyui_output)
    return filesystem_mcp(allowed_dirs=dirs)


def _blender_filesystem_mcp() -> MCPServerStdio:
    """Blender 专用 Filesystem MCP — 包含 Blender 工作目录"""
    from crewai_workflow.path_config import get_allowed_roots
    dirs = get_allowed_roots()
    tool_dirs = _get_tool_output_dirs()
    blender_dir = tool_dirs.get("blender", "")
    if blender_dir and blender_dir not in dirs:
        dirs.append(blender_dir)
    return filesystem_mcp(allowed_dirs=dirs)


def get_agent_mcps(agent_key: str, project_root: str = "") -> list:
    """根据 Agent 角色返回其需要的 MCP 列表（跳过未安装/无 Key 的）

    Args:
        agent_key: agent 名称
        project_root: 当前项目的 Unity 根目录。若提供，则覆盖 project_paths.yaml
                      中的 allowed_roots，确保 filesystem MCP 能访问正确的项目。
    """
    # 如果指定了 project_root，构建运行时 allowed_roots
    runtime_roots: list[str] | None = None
    if project_root:
        runtime_roots = [project_root]
        # 保留 project_paths.yaml 中的其他目录（如 ComfyUI output）
        from crewai_workflow.path_config import get_allowed_roots as _get_default_roots
        for r in _get_default_roots():
            if r not in runtime_roots:
                runtime_roots.append(r)

    def _fs() -> MCPServerStdio:
        return filesystem_mcp(allowed_dirs=runtime_roots)

    def _comfyui_fs() -> MCPServerStdio:
        dirs = list(runtime_roots) if runtime_roots else []
        if not dirs:
            from crewai_workflow.path_config import get_allowed_roots
            dirs = get_allowed_roots()
        tool_dirs = _get_tool_output_dirs()
        comfyui_output = tool_dirs.get("comfyui", "")
        if comfyui_output and comfyui_output not in dirs:
            dirs.append(comfyui_output)
        return filesystem_mcp(allowed_dirs=dirs)

    def _blender_fs() -> MCPServerStdio:
        dirs = list(runtime_roots) if runtime_roots else []
        if not dirs:
            from crewai_workflow.path_config import get_allowed_roots
            dirs = get_allowed_roots()
        tool_dirs = _get_tool_output_dirs()
        blender_dir = tool_dirs.get("blender", "")
        if blender_dir and blender_dir not in dirs:
            dirs.append(blender_dir)
        return filesystem_mcp(allowed_dirs=dirs)

    # 选择 filesystem 工厂：有 project_root 时用运行时版本
    fs = _fs if runtime_roots else filesystem_mcp
    comfyui_fs = _comfyui_fs if runtime_roots else _comfyui_filesystem_mcp
    blender_fs = _blender_fs if runtime_roots else _blender_filesystem_mcp

    _mapping = {
        "project_manager":    [],
        "project_structure_manager": [unity_mcp, fs],

        "system_designer":    [fs],
        "level_designer":     [fs],
        "narrative_designer": [fs],

        "technical_artist":   [unity_mcp, fs, tavily_mcp],
        "unity_developer":    [unity_mcp, fs, tavily_mcp],
        "qa_engineer":        [unity_mcp, fs, tavily_mcp],

        "art_director":       [fs],
        "concept_artist":     [comfyui_mcp, comfyui_fs],
        "comfyui_agent":      [comfyui_mcp, comfyui_fs],
        "modeler_3d":         [blender_mcp, blender_fs],
        "animator":           [blender_mcp, blender_fs],
        "vfx_artist":         [unity_mcp, fs],
        "ui_ux_designer":     [unity_mcp, fs],

        "audio_designer":     [unity_mcp, fs],
    }

    factories = _mapping.get(agent_key, [])
    mcps = []
    for factory in factories:
        try:
            mcp = factory()
            if mcp is not None:
                mcps.append(mcp)
        except Exception as e:
            fname = getattr(factory, '__name__', str(factory))
            print(f"[MCP] 警告: {agent_key} 的 MCP 初始化失败: {fname} — {e}")
    return mcps


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  MCP 连接测试
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# 系统级 MCP 注册表 — 名称 → 工厂函数
ALL_MCPS: dict[str, callable] = {
    "blender": blender_mcp,
    "comfyui": comfyui_mcp,
    "filesystem": filesystem_mcp,
}


def test_mcp_connection(mcp_config) -> int:
    """测试单个 MCP 连接，返回可用工具数量，失败抛异常"""
    import asyncio
    from crewai.mcp.client import MCPClient
    from crewai.mcp.config import MCPServerStdio, MCPServerHTTP
    from crewai.mcp.transports.stdio import StdioTransport
    from crewai.mcp.transports.http import HTTPTransport

    async def _connect_and_list():
        if isinstance(mcp_config, MCPServerStdio):
            transport = StdioTransport(
                command=mcp_config.command,
                args=mcp_config.args or [],
                env=mcp_config.env,
            )
        elif isinstance(mcp_config, MCPServerHTTP):
            transport = HTTPTransport(
                url=mcp_config.url,
                headers=mcp_config.headers or {},
            )
        else:
            raise TypeError(f"不支持的 MCP 配置类型: {type(mcp_config)}")

        client = MCPClient(transport=transport)
        async with client:
            tools = await client.list_tools()
            return len(tools) if tools else 0

    try:
        asyncio.get_running_loop()
        import concurrent.futures
        import contextvars
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(
                contextvars.copy_context().run,
                asyncio.run, _connect_and_list()
            )
            return future.result(timeout=30)
    except RuntimeError:
        return asyncio.run(_connect_and_list())


def scan_all_mcps() -> dict[str, dict]:
    """
    全量扫描系统级 MCP 可用性。

    返回: {mcp_name: {"status": "ok"|"fail"|"skip", "tools": int, "error": str}}
    """
    results = {}
    for name, factory in ALL_MCPS.items():
        try:
            config = factory()
            if config is None:
                results[name] = {"status": "skip", "tools": 0, "error": "未配置 (缺少 API Key 等)"}
                continue
            tool_count = test_mcp_connection(config)
            results[name] = {"status": "ok", "tools": tool_count, "error": ""}
        except Exception as e:
            results[name] = {"status": "fail", "tools": 0, "error": f"{type(e).__name__}: {e}"}
    return results
