"""
Crew Registry — 按开发管线构建各阶段 Crew
==========================================

每个 build_*_crew() 函数返回一个配置好的 Crew 实例。
所有 Crew 共享同一份 agents.yaml，各自加载对应阶段的 tasks YAML。

Agent 工具分两层：
  - tools:  自定义 BaseTool (文件操作、搜索 stub)
  - mcps:   MCP Server (Blender, Unity, Figma, ComfyUI, GitHub, Notion 等)
"""

import os
from pathlib import Path

import yaml
from crewai import Agent, Crew, LLM, Process, Task
from crewai.memory.unified_memory import Memory

from crewai_workflow.mcp_config import get_agent_mcps
from crewai_workflow.path_config import get_unity_project_root
from crewai_workflow.tools.unity_file_tool import (
    UnityFileDeleteTool,
    UnityFileListTool,
    UnityFileReadTool,
    UnityFileWriteTool,
)

CONFIG_DIR = Path(__file__).parent.parent / "config"

EMBEDDER_CONFIG = {
    "provider": "custom",
    "config": {
        "embedding_callable": __import__(
            "crewai_workflow.embeddings", fromlist=["DashscopeEmbeddingFunction"]
        ).DashscopeEmbeddingFunction,
    },
}

MEMORY_LLM_MODEL = "dashscope/qwen-plus"


def _load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _agents_config() -> dict:
    return _load_yaml(CONFIG_DIR / "agents.yaml")


def _tasks_config(filename: str) -> dict:
    return _load_yaml(CONFIG_DIR / "tasks" / filename)


# ── 自定义 Tools 映射 ────────────────────────────────────────

def _build_tool_presets(project_root: str) -> dict:
    return {
        "web": lambda: [],
        "read": lambda: [
            UnityFileReadTool(project_root=project_root),
            UnityFileListTool(project_root=project_root),
        ],
        "full_file": lambda: [
            UnityFileReadTool(project_root=project_root),
            UnityFileWriteTool(project_root=project_root),
            UnityFileDeleteTool(project_root=project_root),
            UnityFileListTool(project_root=project_root),
        ],
    }

AGENT_TOOL_MAP: dict[str, str] = {
    "project_manager":    "web",
    "project_structure_manager": "read",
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


# ── Agent LLM 映射 ──────────────────────────────────────────

AGENT_LLM_MAP: dict[str, str] = {
    # 管理 — 结构化拆解、协调、审核
    "project_manager":    "qwen-plus",
    "project_structure_manager": "qwen-plus",
    # 策划 — 系统推理、空间设计、创意写作
    "system_designer":    "qwen-plus",
    "level_designer":     "qwen-plus",
    "narrative_designer": "qwen-plus",
    # 技术 — 代码生成、脚本分析、管线配置
    "technical_artist":   "qwen-coder-plus",
    "unity_developer":    "qwen-coder-plus",
    "qa_engineer":        "qwen-coder-plus",
    # 美术 — 方向定义用 plus，执行层用 turbo
    "art_director":       "qwen-plus",
    "concept_artist":     "qwen-turbo",
    "modeler_3d":         "qwen-turbo",
    "animator":           "qwen-turbo",
    "vfx_artist":         "qwen-turbo",
    "ui_ux_designer":     "qwen-plus",
    # 音频
    "audio_designer":     "qwen-turbo",
}


def _make_llm(model_name: str) -> LLM:
    """按模型名创建 LLM 实例（dashscope OpenAI 兼容端点）"""
    return LLM(
        model=f"dashscope/{model_name}",
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    )


# ── Agent 工厂 ───────────────────────────────────────────────

def _make_agent(key: str, agents_cfg: dict, project_root: str = "") -> Agent:
    """创建 Agent，自动分配 tools + mcps + llm"""
    cfg = agents_cfg[key]
    preset = AGENT_TOOL_MAP.get(key, "web")
    root = project_root or get_unity_project_root()
    tool_presets = _build_tool_presets(root)
    tools = tool_presets[preset]()
    mcps = get_agent_mcps(key)
    model_name = AGENT_LLM_MAP.get(key, "qwen-plus")
    llm = _make_llm(model_name)

    return Agent(
        role=cfg["role"],
        goal=cfg["goal"],
        backstory=cfg["backstory"],
        tools=tools,
        mcps=mcps if mcps else None,
        llm=llm,
        max_iter=3,
        verbose=True,
    )


def _make_task(key: str, tasks_cfg: dict, agent: Agent) -> Task:
    cfg = tasks_cfg[key]
    return Task(
        description=cfg["description"],
        expected_output=cfg["expected_output"],
        agent=agent,
        human_input=cfg.get("human_input", False),
    )


def _build_crew_from_config(
    task_file: str,
    agent_keys: list[str],
    agents_cfg: dict | None = None,
    custom_tasks_yaml: str | None = None,
    project_root: str = "",
) -> Crew:
    """通用 Crew 构建：加载 agents + tasks，自动匹配"""
    if agents_cfg is None:
        agents_cfg = _agents_config()
    tasks_cfg = (
        _load_yaml(Path(custom_tasks_yaml))
        if custom_tasks_yaml
        else _tasks_config(task_file)
    )

    agents = {key: _make_agent(key, agents_cfg, project_root) for key in agent_keys}

    tasks = []
    for task_key, task_cfg in tasks_cfg.items():
        agent_key = task_cfg.get("agent")
        if agent_key and agent_key in agents:
            tasks.append(_make_task(task_key, tasks_cfg, agents[agent_key]))

    memory_llm = _make_llm(MEMORY_LLM_MODEL.split("/", 1)[1])
    from crewai.rag.embeddings.factory import build_embedder
    embedder = build_embedder(EMBEDDER_CONFIG)

    return Crew(
        agents=list(agents.values()),
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
        memory=Memory(llm=memory_llm, embedder=embedder),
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


def build_qa_functional_crew() -> Crew:
    """功能测试 Crew：仅测试功能实现，不测试美术/音频资产"""
    return _build_crew_from_config(
        "qa_functional.yaml",
        ["qa_engineer", "project_manager"],
    )


def build_debug_fix_crew() -> Crew:
    """Debug 修复 Crew：技术团队根据 QA 反馈修复问题"""
    return _build_crew_from_config(
        "debug_fix.yaml",
        ["technical_artist", "unity_developer"],
    )


# ── NPC Dialogue + Phi-4 Mini 专用精简 Crew ─────────────────

def build_npc_dialogue_structure_crew() -> Crew:
    """NPC 对话项目 — 文件结构规划：读取项目目录，产出 FILE MANIFEST"""
    return _build_crew_from_config(
        "npc_dialogue_structure.yaml",
        ["project_structure_manager"],
    )


def build_npc_dialogue_planning_crew() -> Crew:
    """NPC 对话项目 — PM 规划：解析 PRD、拆解 crew 级指令"""
    return _build_crew_from_config(
        "npc_dialogue_planning.yaml",
        ["project_manager"],
    )


def build_npc_dialogue_impl_crew() -> Crew:
    """NPC 对话项目 — 实现：TA(ONNX) → UDev(Sentis+NPC) → UI(对话窗口) → UDev(集成)"""
    return _build_crew_from_config(
        "npc_dialogue_impl.yaml",
        ["technical_artist", "unity_developer", "ui_ux_designer"],
    )


def build_npc_dialogue_qa_crew() -> Crew:
    """NPC 对话项目 — QA：功能测试(QA) → 调控审核(PM)"""
    return _build_crew_from_config(
        "npc_dialogue_qa.yaml",
        ["qa_engineer", "project_manager"],
    )


def build_npc_dialogue_debug_crew() -> Crew:
    """NPC 对话项目 — Debug：TA 修复 → UDev 修复并汇总"""
    return _build_crew_from_config(
        "npc_dialogue_debug.yaml",
        ["technical_artist", "unity_developer"],
    )
