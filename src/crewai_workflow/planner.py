"""
Planner — Plan Agent 封装
=========================
接收原始 YAML 指令，通过 Qwen Plus 生成 PRD 草稿，
然后程序化补全结构化字段（id、qa_criteria、type 推断）。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from crewai import Agent, Crew, LLM, Process, Task

from crewai_workflow.experience import ExperienceStore
from crewai_workflow.rule import (
    UNIVERSAL_AGENT_RULES,
    ExecutionConfig,
    infer_file_type,
    load_code_checks,
    validate_prd_draft,
    validate_prd_enriched,
)

CONFIG_DIR = Path(__file__).parent / "config"


@dataclass
class PRDGenerationResult:
    """Plan Agent 的输出"""
    prd: dict
    folders_to_create: list[str]
    warnings: list[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════
# Plan Agent Prompt 模板
# ═══════════════════════════════════════════════════════════════

_PLAN_AGENT_SYSTEM = """\
你是一个任务拆解专家。你的职责是：
1. 阅读原始 YAML 指令文件，理解任务意图
2. 将任务拆解为多个可独立执行的子任务
3. 为每个子任务指定负责的 agent
4. 定义子任务之间的依赖关系
5. 列出每个子任务的交付物（具体文件路径）

你只输出 YAML 格式的任务列表，不输出其他内容。

可用的 agent 角色（只能从中选择）：
  project_manager, project_structure_manager,
  system_designer, level_designer, narrative_designer,
  technical_artist, unity_developer, qa_engineer,
  art_director, concept_artist, modeler_3d, animator,
  vfx_artist, ui_ux_designer, audio_designer

{rules}
"""

_PLAN_TASK_TEMPLATE = """\
请阅读以下原始指令，将其拆解为具体的子任务列表。

## 原始指令
```yaml
{instruction}
```

{experience_section}

{feedback_section}

## 输出格式要求（严格遵循）

请直接输出 YAML 格式的 tasks 列表，每个 task 包含：
- title: 简短标题
- description: 详细描述（包含具体要求和约束）
- agent: 负责的 agent 名称（从可用列表中选择）
- dependencies: 依赖的其他 task 的 title 列表（首个任务为空列表 []）
- deliverables: 交付物文件路径列表（相对于 Unity 项目根目录）
- constraints: "不要做的事"列表

```yaml
tasks:
  - title: "..."
    description: "..."
    agent: "..."
    dependencies: []
    deliverables:
      - "Assets/..."
    constraints:
      - "不要..."
```

注意：
- 只输出 YAML 代码块，不要输出额外说明
- 每个 task 必须有明确的交付物路径
- dependencies 引用其他 task 的 title（不是 id）
- 最后一个 task 不需要是 QA 任务（QA 由系统自动处理）
"""


class Planner:
    """
    Plan Agent 封装

    两步 PRD 生成：
    Step 1: LLM 生成粗粒度草稿（task 列表）
    Step 2: _enrich_prd() 程序化补全结构化字段
    """

    def __init__(self, config: ExecutionConfig):
        self._config = config
        self._experience = ExperienceStore(
            max_entries_to_inject=config.experience_max_inject
        )

    def generate_prd(
        self,
        instruction_path: str,
        project_name: str,
        user_feedback: str = "",
        previous_draft: dict | None = None,
    ) -> PRDGenerationResult:
        """生成 PRD — 可携带历史反馈实现迭代改进"""

        # 读取原始指令
        inst_path = Path(instruction_path)
        if not inst_path.exists():
            raise FileNotFoundError(f"指令文件不存在: {instruction_path}")
        instruction_text = inst_path.read_text(encoding="utf-8")

        # 加载 Plan Agent 经验
        experience_text = ""
        if self._config.experience_enabled:
            experience_text = self._experience.read(
                "plan_maker",
                task_description=instruction_text,
            )

        # 构建 prompt
        experience_section = ""
        if experience_text:
            experience_section = (
                "## 历史经验（参考，不强制）\n"
                f"```\n{experience_text}\n```"
            )

        feedback_section = ""
        if user_feedback:
            feedback_section = (
                "## 用户反馈（必须根据此反馈修改之前的方案）\n"
                f"{user_feedback}"
            )
        if previous_draft:
            feedback_section += (
                "\n\n## 之前的方案（需要根据用户反馈修改）\n"
                f"```yaml\n{yaml.dump(previous_draft, allow_unicode=True)}\n```"
            )

        task_prompt = _PLAN_TASK_TEMPLATE.format(
            instruction=instruction_text,
            experience_section=experience_section,
            feedback_section=feedback_section,
        )

        # Step 1: LLM 生成草稿
        raw_output = self._call_plan_agent(task_prompt)
        draft_tasks = self._parse_yaml_output(raw_output)

        # 校验草稿
        valid, errors = validate_prd_draft(draft_tasks)
        warnings = []
        if not valid:
            warnings.extend(errors)

        # Step 2: 程序化补全
        prd = self._enrich_prd(
            draft_tasks=draft_tasks,
            project_name=project_name,
            instruction_path=instruction_path,
        )

        # 校验完整 PRD
        valid_full, errors_full = validate_prd_enriched(prd)
        if not valid_full:
            warnings.extend(errors_full)

        # 收集需要创建的目录
        folders = self._extract_folders(prd.get("tasks", []))

        return PRDGenerationResult(
            prd=prd,
            folders_to_create=folders,
            warnings=warnings,
        )

    def _call_plan_agent(self, task_prompt: str) -> str:
        """调用 Plan Agent (CrewAI) 生成草稿"""
        llm = LLM(
            model=f"dashscope/{self._config.plan_agent_model}",
            base_url=os.environ.get("OPENAI_API_BASE", ""),
            api_key=os.environ.get("OPENAI_API_KEY", ""),
        )

        agent = Agent(
            role="Plan Maker",
            goal="将原始指令拆解为结构化的任务列表",
            backstory=(
                "你是一个任务拆解专家，精通将复杂需求分解为可独立执行的子任务。"
                "你只输出 YAML 格式的任务列表。"
            ),
            llm=llm,
            verbose=False,
        )

        task = Task(
            description=task_prompt,
            expected_output="YAML 格式的 tasks 列表",
            agent=agent,
        )

        crew = Crew(
            agents=[agent],
            tasks=[task],
            process=Process.sequential,
            verbose=False,
        )

        result = crew.kickoff()
        return str(result)

    @staticmethod
    def _parse_yaml_output(raw_output: str) -> list[dict]:
        """从 LLM 输出中提取 YAML tasks 列表"""
        text = raw_output.strip()

        # 尝试提取 yaml 代码块
        if "```yaml" in text:
            start = text.index("```yaml") + 7
            end = text.index("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start)
            text = text[start:end].strip()

        try:
            parsed = yaml.safe_load(text)
        except yaml.YAMLError:
            return []

        if isinstance(parsed, dict) and "tasks" in parsed:
            return parsed["tasks"]
        if isinstance(parsed, list):
            return parsed
        return []

    def _enrich_prd(
        self,
        draft_tasks: list[dict],
        project_name: str,
        instruction_path: str,
    ) -> dict:
        """程序化补全 PRD 结构化字段"""
        now = datetime.now().isoformat(timespec="seconds")

        # 构建 title → id 映射（用于依赖解析）
        title_to_id: dict[str, str] = {}
        for i, task in enumerate(draft_tasks):
            tid = f"T{i + 1:03d}"
            title_to_id[task.get("title", f"task_{i}")] = tid

        enriched_tasks = []
        for i, task in enumerate(draft_tasks):
            tid = f"T{i + 1:03d}"

            # 转换 deliverables 为结构化格式
            raw_deliverables = task.get("deliverables", [])
            deliverables = []
            for d in raw_deliverables:
                if isinstance(d, str):
                    deliverables.append({
                        "path": d,
                        "type": infer_file_type(d),
                    })
                elif isinstance(d, dict):
                    if "type" not in d:
                        d["type"] = infer_file_type(d.get("path", ""))
                    deliverables.append(d)

            # 转换 dependencies: title → id
            raw_deps = task.get("dependencies", [])
            deps = []
            for dep in raw_deps:
                if dep in title_to_id:
                    deps.append(title_to_id[dep])
                elif dep.startswith("T") and dep[1:].isdigit():
                    deps.append(dep)

            # 自动生成 qa_criteria
            qa_criteria = self._build_qa_criteria(deliverables, task.get("agent", ""))

            enriched_tasks.append({
                "id": tid,
                "title": task.get("title", f"Task {i + 1}"),
                "description": task.get("description", ""),
                "agent": task.get("agent", ""),
                "crew": self._infer_crew(task.get("agent", "")),
                "dependencies": deps,
                "priority": i + 1,
                "status": "pending",
                "deliverables": deliverables,
                "qa_criteria": qa_criteria,
                "constraints": task.get("constraints", []),
            })

        # 组装完整 PRD
        prd = {
            "version": "1.0",
            "metadata": {
                "project_name": project_name,
                "created_at": now,
                "source_instruction": instruction_path,
                "plan_agent_model": self._config.plan_agent_model,
                "revision": 1,
                "changelog": [{
                    "revision": 1,
                    "timestamp": now,
                    "action": "initial_generation",
                    "note": "Plan Agent 首次生成 + 程序化补全",
                }],
            },
            "tasks": enriched_tasks,
            "qa_acceptance": {
                "pass_threshold": self._config.qa_pass_threshold,
                "weights": self._config.qa_weights.as_dict(),
                "weights_no_code": self._config.qa_weights_no_code.as_dict(),
            },
        }

        return prd

    @staticmethod
    def _build_qa_criteria(deliverables: list[dict], agent: str) -> dict:
        """根据交付物和 agent 类型自动生成 QA 验收标准"""
        criteria: dict[str, Any] = {}

        if deliverables:
            criteria["completeness"] = {
                "required_files": len(deliverables),
            }

            # 推断公共目录
            dirs = set()
            for d in deliverables:
                p = d.get("path", "")
                parent = str(Path(p).parent).replace("\\", "/")
                if parent and parent != ".":
                    dirs.add(parent + "/")
            if len(dirs) == 1:
                criteria["structural_compliance"] = {
                    "target_dir": dirs.pop(),
                }

            # 代码质量检查
            code_types = {"csharp", "python"}
            code_files = [d for d in deliverables if d.get("type") in code_types]
            if code_files:
                criteria["code_quality"] = {
                    "must_check_syntax": True,
                }

            # 资产完整性
            criteria["asset_integrity"] = {
                "min_file_size_bytes": 100,
            }

        return criteria

    @staticmethod
    def _infer_crew(agent: str) -> str:
        """根据 agent 名推断所属 crew"""
        crew_map = {
            "project_manager": "planning_crew",
            "project_structure_manager": "structure_crew",
            "system_designer": "design_crew",
            "level_designer": "design_crew",
            "narrative_designer": "design_crew",
            "technical_artist": "impl_crew",
            "unity_developer": "impl_crew",
            "qa_engineer": "qa_crew",
            "art_director": "art_crew",
            "concept_artist": "art_crew",
            "modeler_3d": "art_crew",
            "animator": "art_crew",
            "vfx_artist": "art_crew",
            "ui_ux_designer": "impl_crew",
            "audio_designer": "audio_crew",
        }
        return crew_map.get(agent, "impl_crew")

    @staticmethod
    def _extract_folders(tasks: list[dict]) -> list[str]:
        """从交付物路径中提取需要创建的目录"""
        folders = set()
        for task in tasks:
            for d in task.get("deliverables", []):
                p = d.get("path", "")
                parent = str(Path(p).parent).replace("\\", "/")
                if parent and parent != ".":
                    folders.add(parent)
        return sorted(folders)
