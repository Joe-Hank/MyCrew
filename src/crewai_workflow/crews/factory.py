"""
CrewFactory — PRD task → CrewAI Crew 实例映射桥梁
==================================================
新旧架构的关键衔接点。从 PRD 中的单个 task 定义
动态构建 CrewAI Crew 实例，复用 registry.py 的工厂方法。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from crewai import Agent, Crew, Process, Task

from crewai_workflow.llm_factory import make_llm
from crewai_workflow.mcp_config import get_agent_mcps
from crewai_workflow.path_config import get_unity_project_root
from crewai_workflow.rule import UNIVERSAL_AGENT_RULES
from crewai_workflow.tools.unity_file_tool import (
    UnityFileDeleteTool,
    UnityFileListTool,
    UnityFileReadTool,
    UnityFileWriteTool,
)

AGENTS_DIR = Path(__file__).parent.parent / "config" / "agents"
LEGACY_AGENTS_YAML = Path(__file__).parent.parent / "config" / "agents.yaml"


class CrewFactory:
    """
    从 PRD task 定义动态构建 Crew

    桥接关系：
      PRD task.agent → config/agents/{agent}.yaml → CrewAI Agent
      PRD task.description + constraints → CrewAI Task.description
      Agent YAML tools/mcps → 工具构建
    """

    def __init__(self, project_root: str = ""):
        self._project_root = project_root or get_unity_project_root()
        self._agent_configs: dict[str, dict] = {}

    def build_crew_from_prd_task(
        self,
        prd_task: dict,
        prd_ref: str = "",
        file_manifest_ref: str = "",
        authorized_paths: list[str] | None = None,
        experience_text: str = "",
    ) -> Crew:
        """
        从 PRD task 构建单 agent 单 task 的 Crew

        Session isolation: 每次调用创建全新的 Agent/Task/Crew，
        不携带前序任务的 CrewAI 内存。
        """
        agent_key = prd_task["agent"]
        agent_config = self._load_agent_config(agent_key)

        # 构建 Agent
        agent = self._build_agent(agent_key, agent_config)

        # 组装 Task description
        description = self._build_task_description(
            prd_task=prd_task,
            agent_config=agent_config,
            experience_text=experience_text,
            prd_ref=prd_ref,
            file_manifest_ref=file_manifest_ref,
        )

        expected_output = agent_config.get("prompt", {}).get("return_format", "执行报告")

        task = Task(
            description=description,
            expected_output=expected_output,
            agent=agent,
        )

        crew = Crew(
            agents=[agent],
            tasks=[task],
            process=Process.sequential,
            verbose=True,
        )

        return crew

    # ── Agent 配置加载 ──────────────────────────────────

    def _load_agent_config(self, agent_key: str) -> dict:
        """按需加载 agent 配置（优先从独立 YAML，回退到 agents.yaml）"""
        if agent_key in self._agent_configs:
            return self._agent_configs[agent_key]

        # 尝试独立 YAML
        agent_yaml = AGENTS_DIR / f"{agent_key}.yaml"
        if agent_yaml.exists():
            with open(agent_yaml, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}
            self._agent_configs[agent_key] = config
            return config

        # 回退到 legacy agents.yaml
        if LEGACY_AGENTS_YAML.exists():
            with open(LEGACY_AGENTS_YAML, "r", encoding="utf-8") as f:
                all_agents = yaml.safe_load(f) or {}
            if agent_key in all_agents:
                config = all_agents[agent_key]
                self._agent_configs[agent_key] = config
                return config

        # 生成友好的错误提示
        available_agents = sorted([f.stem for f in AGENTS_DIR.glob("*.yaml")])
        raise ValueError(
            f"Agent 配置不存在: '{agent_key}'\n"
            f"可用的 Agent 列表: {', '.join(available_agents)}\n"
            f"请检查 Planner 生成的 PRD 中 agent 字段是否正确。"
        )

    # ── Agent 构建 ──────────────────────────────────────

    def _build_agent(self, agent_key: str, config: dict) -> Agent:
        """从配置构建 CrewAI Agent"""
        # LLM
        model = config.get("model", "qwen-plus")
        llm = make_llm(model)

        # Tools
        preset = config.get("tools", {}).get("preset", "web")
        tools = self._build_tools(preset)

        # MCPs
        mcps_list = config.get("mcps", [])
        mcps = get_agent_mcps(agent_key, project_root=self._project_root) if mcps_list else None

        return Agent(
            role=config.get("role", agent_key),
            goal=config.get("goal", ""),
            backstory=config.get("backstory", ""),
            tools=tools,
            mcps=mcps if mcps else None,
            llm=llm,
            max_iter=config.get("max_iter", 3),
            verbose=True,
        )

    def _build_tools(self, preset: str) -> list:
        """根据 preset 构建工具列表"""
        root = self._project_root
        if preset == "read":
            return [
                UnityFileReadTool(project_root=root),
                UnityFileListTool(project_root=root),
            ]
        elif preset == "full_file":
            return [
                UnityFileReadTool(project_root=root),
                UnityFileWriteTool(project_root=root),
                UnityFileDeleteTool(project_root=root),
                UnityFileListTool(project_root=root),
            ]
        return []  # "web" preset

    @staticmethod
    def _get_tool_output_dirs_for_agent(agent_config: dict) -> dict[str, str]:
        """根据 agent 使用的 MCP 返回对应的工具输出目录"""
        from crewai_workflow.path_config import _load
        cfg = _load()
        all_dirs = cfg.get("tool_output_dirs", {})

        mcps = agent_config.get("mcps", [])
        result = {}
        for mcp_name in mcps:
            if mcp_name in all_dirs:
                result[mcp_name] = all_dirs[mcp_name]
        return result

    # ── Task Description 组装 ──────────────────────────

    def _build_task_description(
        self,
        prd_task: dict,
        agent_config: dict,
        experience_text: str,
        prd_ref: str,
        file_manifest_ref: str,
    ) -> str:
        """
        组装完整的 Task description：
        1. 任务描述（prd_task.description）
        2. 交付物清单（从 manifest 获取绝对路径，或 fallback 内联计算）
        3. Agent 专属约束（仅 agent YAML 中去重后的特有约束）
        4. 全局纪律（UNIVERSAL_AGENT_RULES）
        5. 经验记忆
        6. 参考文档（PRD 路径 + manifest 路径）
        """
        parts: list[str] = []
        task_id = prd_task.get("id", "")

        # 尝试从 manifest 读取路径信息
        manifest = self._load_manifest(file_manifest_ref) if file_manifest_ref else {}
        project_root = manifest.get("project_root", self._project_root)

        # 路径信息
        parts.append("## 路径信息")
        parts.append(f"项目根目录: {project_root}")

        # 工具输出目录（优先从 manifest 读取，fallback 内联计算）
        tool_output_dirs = manifest.get("tool_output_dirs", {})
        if not tool_output_dirs:
            tool_output_dirs = self._get_tool_output_dirs_for_agent(agent_config)
        if tool_output_dirs:
            parts.append("工具输出目录（生成的文件会出现在这里）:")
            for tool_name, tool_dir in tool_output_dirs.items():
                parts.append(f"  - {tool_name}: {tool_dir}")

        # 核心指令
        parts.append("\n## 任务描述")
        parts.append(prd_task.get("description", ""))

        # 交付物清单（从 manifest 获取，fallback 内联计算）
        manifest_deliverables = (
            manifest.get("tasks", {}).get(task_id, {}).get("deliverables", [])
        )
        deliverables = manifest_deliverables if manifest_deliverables else prd_task.get("deliverables", [])
        if deliverables:
            parts.append("\n## 交付物清单（必须将文件放置到以下绝对路径）")
            for d in deliverables:
                abs_path = d.get("absolute_path", "")
                if not abs_path:
                    rel_path = d.get("path", d.get("relative_path", ""))
                    abs_path = str(Path(project_root) / rel_path) if project_root and rel_path else ""
                ftype = d.get("type", "file")
                parts.append(f"  - {abs_path} ({ftype})")
            parts.append(
                "\n⚠️ 重要: 上述是绝对路径，文件系统工具的所有操作必须使用绝对路径。"
                "如果你的工具将文件生成在工具输出目录，"
                "你必须使用 move_file/copy 将文件从工具输出目录移动到上述交付路径。"
                "QA 只会检查上述路径是否存在文件。"
            )

        # 约束
        constraints = prd_task.get("constraints", [])
        agent_constraints = agent_config.get("constraints", [])
        all_constraints = constraints + agent_constraints
        if all_constraints:
            parts.append("\n## 约束（不要做的事）")
            for c in all_constraints:
                parts.append(f"  - {c}")

        # 全局纪律
        parts.append(f"\n## 全局纪律\n{UNIVERSAL_AGENT_RULES}")

        # 经验记忆
        if experience_text:
            parts.append(f"\n## 历史经验（参考）\n{experience_text}")

        # 文档引用
        if prd_ref:
            parts.append(f"\n## 参考文档（只读）\nPRD: {prd_ref}")
        if file_manifest_ref:
            parts.append(f"FILE MANIFEST: {file_manifest_ref}")

        return "\n".join(parts)

    @staticmethod
    def _load_manifest(file_manifest_ref: str) -> dict:
        """从 manifest 文件读取，失败则返回空 dict（触发 fallback）"""
        path = Path(file_manifest_ref)
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        return {}
