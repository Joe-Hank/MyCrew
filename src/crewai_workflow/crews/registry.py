"""
Crew Registry — 按开发管线构建各阶段 Crew
==========================================

每个 build_*_crew() 函数返回一个配置好的 Crew 实例。
所有 Crew 共享同一份 agents.yaml，各自加载对应阶段的 tasks YAML。

Agent 工具分两层：
  - tools:  自定义 BaseTool (文件操作、搜索 stub)
  - mcps:   MCP Server (Blender, Unity, Figma, ComfyUI, GitHub, Notion 等)
"""

from pathlib import Path

import yaml
from crewai import Agent, Crew, Process, Task

from crewai_workflow.mcp_config import get_agent_mcps
from crewai_workflow.tools.unity_file_tool import (
    UnityFileDeleteTool,
    UnityFileListTool,
    UnityFileReadTool,
    UnityFileWriteTool,
)
from crewai_workflow.tools.web_search_tool import WebSearchTool

CONFIG_DIR = Path(__file__).parent.parent / "config"
UNITY_PROJECT_ROOT = r"D:\UnityProjects\Not Guilty"


def _load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _agents_config() -> dict:
    return _load_yaml(CONFIG_DIR / "agents.yaml")


def _tasks_config(filename: str) -> dict:
    return _load_yaml(CONFIG_DIR / "tasks" / filename)


# ── 自定义 Tools 映射 ────────────────────────────────────────

_TOOL_PRESETS = {
    "web": lambda: [WebSearchTool()],
    "read": lambda: [
        UnityFileReadTool(project_root=UNITY_PROJECT_ROOT),
        UnityFileListTool(project_root=UNITY_PROJECT_ROOT),
        WebSearchTool(),
    ],
    "full_file": lambda: [
        UnityFileReadTool(project_root=UNITY_PROJECT_ROOT),
        UnityFileWriteTool(project_root=UNITY_PROJECT_ROOT),
        UnityFileDeleteTool(project_root=UNITY_PROJECT_ROOT),
        UnityFileListTool(project_root=UNITY_PROJECT_ROOT),
    ],
}

AGENT_TOOL_MAP: dict[str, str] = {
    "project_manager":    "web",
    "system_designer":    "web",
    "level_designer":     "web",
    "narrative_designer": "web",
    "technical_artist":   "read",
    "unity_developer":    "full_file",
    "qa_engineer":        "read",
    "art_director":       "web",
    "concept_artist":     "web",
    "modeler_3d":         "web",
    "animator":           "web",
    "vfx_artist":         "web",
    "ui_ux_designer":     "web",
    "audio_designer":     "web",
}


# ── Agent 工厂 ───────────────────────────────────────────────

def _make_agent(key: str, agents_cfg: dict) -> Agent:
    """创建 Agent，自动分配 tools + mcps"""
    cfg = agents_cfg[key]
    preset = AGENT_TOOL_MAP.get(key, "web")
    tools = _TOOL_PRESETS[preset]()
    mcps = get_agent_mcps(key)

    return Agent(
        role=cfg["role"],
        goal=cfg["goal"],
        backstory=cfg["backstory"],
        tools=tools,
        mcps=mcps if mcps else None,
        verbose=True,
    )


def _make_task(key: str, tasks_cfg: dict, agent: Agent) -> Task:
    cfg = tasks_cfg[key]
    return Task(
        description=cfg["description"],
        expected_output=cfg["expected_output"],
        agent=agent,
    )


def _build_crew_from_config(
    task_file: str,
    agent_keys: list[str],
    agents_cfg: dict | None = None,
    custom_tasks_yaml: str | None = None,
) -> Crew:
    """通用 Crew 构建：加载 agents + tasks，自动匹配"""
    if agents_cfg is None:
        agents_cfg = _agents_config()
    tasks_cfg = (
        _load_yaml(Path(custom_tasks_yaml))
        if custom_tasks_yaml
        else _tasks_config(task_file)
    )

    agents = {key: _make_agent(key, agents_cfg) for key in agent_keys}

    tasks = []
    for task_key, task_cfg in tasks_cfg.items():
        agent_key = task_cfg.get("agent")
        if agent_key and agent_key in agents:
            tasks.append(_make_task(task_key, tasks_cfg, agents[agent_key]))

    return Crew(
        agents=list(agents.values()),
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
    )


# ── Crew 构建函数 ────────────────────────────────────────────

def build_planning_crew(custom_tasks_yaml: str | None = None) -> Crew:
    """项目管理 Crew：PM 评估项目、制定计划"""
    return _build_crew_from_config(
        "planning.yaml",
        ["project_manager"],
        custom_tasks_yaml=custom_tasks_yaml,
    )


def build_design_crew() -> Crew:
    """策划设计 Crew：系统策划 + 关卡策划 + 文案策划"""
    return _build_crew_from_config(
        "design.yaml",
        ["system_designer", "level_designer", "narrative_designer"],
    )


def build_art_crew() -> Crew:
    """美术制作 Crew：美术总监 + 概念 + 建模 + 动画 + 特效 + UI"""
    return _build_crew_from_config(
        "art.yaml",
        ["art_director", "concept_artist", "modeler_3d", "animator", "vfx_artist", "ui_ux_designer"],
    )


def build_tech_crew() -> Crew:
    """技术开发 Crew：技术美术 + Unity 开发"""
    return _build_crew_from_config(
        "tech.yaml",
        ["technical_artist", "unity_developer"],
    )


def build_audio_crew() -> Crew:
    """音频制作 Crew：音频设计师"""
    return _build_crew_from_config(
        "audio.yaml",
        ["audio_designer"],
    )


def build_qa_crew() -> Crew:
    """质量保证 Crew：QA 工程师 + PM 最终审核"""
    return _build_crew_from_config(
        "qa.yaml",
        ["qa_engineer", "project_manager"],
    )
