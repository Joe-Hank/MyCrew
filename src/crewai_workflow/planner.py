"""
Planner — Plan Agent 封装
=========================
接收原始 YAML 指令，通过 Qwen Plus 生成 PRD 草稿，
然后程序化补全结构化字段（id、qa_criteria、type 推断）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from crewai import Agent, Crew, Process, Task

from crewai_workflow.agent_matcher import (
    normalize_agent_name,
    ALIAS_MAP,
    STANDARD_AGENTS,
)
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
PLAN_AGENT_YAML = CONFIG_DIR / "agents" / "plan_maker.yaml"


def _load_plan_agent_config() -> dict:
    """加载 Plan Agent 配置（从独立 YAML）"""
    if PLAN_AGENT_YAML.exists():
        with open(PLAN_AGENT_YAML, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    # 回退默认值
    return {
        "role": "Plan Maker",
        "goal": "将原始指令拆解为结构化的任务列表",
        "backstory": "你是一个任务拆解专家，精通将复杂需求分解为可独立执行的子任务。",
        "model": "qwen-plus",
    }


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
3. 为每个子任务指定负责的 agent（根据 agent 能力匹配）
4. 定义子任务之间的依赖关系
5. 列出每个子任务的交付物（具体文件路径）

你只输出 YAML 格式的任务列表，不输出其他内容。

## 可用 Agent 及其能力（只能从中选择，必须严格匹配名称）

{agent_table}

## 关键分配规则（必须遵守）

1. 生成图像（PNG/JPG/贴图）→ 必须使用 comfyui_agent（唯一拥有 ComfyUI MCP 的 agent）
2. 创建 3D 模型（FBX/OBJ/BLEND）→ 必须使用 modeler_3d（唯一拥有 Blender MCP 的 agent）
3. project_manager 不拥有任何创作工具，禁止分配给它创建文件/生成资产的任务
4. agent 名称必须完全匹配（如下划线、拼写必须一致）

{rules}
"""

_PLAN_TASK_TEMPLATE = """\
请阅读以下原始指令，将其拆解为具体的子任务列表。

## 原始指令
```yaml
{instruction}
```

{preflight_section}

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
        preflight_context: str = "",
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

        preflight_section = ""
        if preflight_context:
            preflight_section = (
                "## 文件系统现状（预检结果，必须参考）\n"
                "以下是交付物路径的实际状态。已存在的文件不需要重新生成，"
                "请跳过或调整对应任务。\n"
                f"```\n{preflight_context}\n```"
            )

        task_prompt = _PLAN_TASK_TEMPLATE.format(
            instruction=instruction_text,
            preflight_section=preflight_section,
            experience_section=experience_section,
            feedback_section=feedback_section,
        )

        # Step 1: LLM 生成草稿
        system_prompt = _PLAN_AGENT_SYSTEM.format(
            agent_table=self._build_agent_capability_table(),
            rules=UNIVERSAL_AGENT_RULES,
        )
        raw_output = self._call_plan_agent(task_prompt, system_prompt)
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

        # 验证所有 agent 名称是否有效
        invalid_agents = []
        for task in prd.get("tasks", []):
            agent = task.get("agent", "")
            if agent not in STANDARD_AGENTS:
                invalid_agents.append(f"{task.get('id', '?')}: '{agent}'")

        if invalid_agents:
            warnings.append(
                f"发现无效的 Agent 名称: {', '.join(invalid_agents)}\n"
                f"可用的 Agent: {', '.join(sorted(STANDARD_AGENTS))}"
            )

        # 收集需要创建的目录
        folders = self._extract_folders(prd.get("tasks", []))

        return PRDGenerationResult(
            prd=prd,
            folders_to_create=folders,
            warnings=warnings,
        )

    @staticmethod
    def _build_agent_capability_table() -> str:
        """从 config/agents/*.yaml 自动生成 Agent 能力表"""
        agents_dir = Path(__file__).parent / "config" / "agents"
        if not agents_dir.exists():
            return "| agent 名称 | 能力说明 | 拥有的工具/MCP |\n|---|---|---|"

        rows = []
        for yaml_file in sorted(agents_dir.glob("*.yaml")):
            if yaml_file.name == "plan_maker.yaml":
                continue
            try:
                with open(yaml_file, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
            except Exception:
                continue

            agent_key = yaml_file.stem
            display_name = cfg.get("display_name", cfg.get("name", agent_key))
            desc = cfg.get("description", "") or cfg.get("role", "") or ""
            # 截取第一句作为简短描述
            if isinstance(desc, str):
                desc = desc.split("\n")[0].strip()[:60]
            if not desc:
                desc = cfg.get("goal", "")[:60]

            # MCP 列表
            mcps = cfg.get("mcps", [])
            mcp_text = ", ".join(f"{m} MCP" for m in mcps) if mcps else "无"

            # 工具 preset
            preset = cfg.get("tools", {}).get("preset", "")
            if preset == "web":
                tools_text = f"{mcp_text}, 联网工具" if mcps else "联网工具"
            elif preset == "read":
                tools_text = f"{mcp_text}, 文件读取" if mcps else "文件读取"
            elif preset == "full_file":
                tools_text = f"{mcp_text}, 文件读写" if mcps else "文件读写"
            else:
                tools_text = mcp_text

            rows.append(f"| {agent_key} | {desc} | {tools_text} |")

        header = "| agent 名称 | 能力说明 | 拥有的工具/MCP |\n|---|---|---|"
        return header + "\n" + "\n".join(rows)

    def _call_plan_agent(self, task_prompt: str, system_prompt: str) -> str:
        """调用 Plan Agent (CrewAI) 生成草稿"""
        cfg = _load_plan_agent_config()
        model = cfg.get("model", self._config.plan_agent_model)

        from crewai_workflow.llm_factory import make_llm
        llm = make_llm(model)

        agent = Agent(
            role=cfg.get("role", "Plan Maker"),
            goal=cfg.get("goal", "将原始指令拆解为结构化的任务列表"),
            backstory=system_prompt,
            llm=llm,
            ##这里可设置为false以减少token消耗
            verbose=True,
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
            ##这里可设置为false以减少token消耗
            verbose=True,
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

            # 标准化 agent 名称（使用 agent_matcher 模块）
            raw_agent = task.get("agent", "")
            agent = normalize_agent_name(raw_agent)

            # 基于交付物类型纠正明显的 agent 误分配
            agent = self._correct_agent_by_deliverables(
                agent, task.get("deliverables", []), task.get("description", "")
            )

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
            qa_criteria = self._build_qa_criteria(deliverables, agent)

            enriched_tasks.append({
                "id": tid,
                "title": task.get("title", f"Task {i + 1}"),
                "description": task.get("description", ""),
                "agent": agent,
                "crew": self._infer_crew(agent),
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
    def _correct_agent_by_deliverables(agent: str, deliverables: list, description: str) -> str:
        """
        基于交付物类型和任务描述纠正 agent 误分配。

        规则：
        - 交付物含 .png/.jpg/.jpeg 且描述含生成/创建图像关键词 → comfyui_agent
        - 交付物含 .fbx/.obj/.blend 且描述含 3D/建模关键词 → modeler_3d
        - 仅当分配给无创作能力的 agent 时才纠正
        """
        NON_CREATIVE_AGENTS = frozenset([
            "project_manager", "project_structure_manager",
            "system_designer", "level_designer", "narrative_designer",
            "qa_engineer", "art_director",
        ])

        if agent not in NON_CREATIVE_AGENTS:
            return agent

        paths = []
        for d in deliverables:
            if isinstance(d, str):
                paths.append(d.lower())
            elif isinstance(d, dict):
                paths.append(d.get("path", "").lower())

        desc_lower = description.lower()

        IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".tga")
        MODEL_EXTS = (".fbx", ".obj", ".blend", ".glb", ".gltf")

        has_image = any(p.endswith(IMAGE_EXTS) for p in paths)
        has_model = any(p.endswith(MODEL_EXTS) for p in paths)

        IMAGE_KEYWORDS = ("生成图", "生成贴图", "comfyui", "图像生成", "generate image", "texture generation", "广告")
        MODEL_KEYWORDS = ("3d", "建模", "模型", "blender", "mesh", "fbx")

        desc_suggests_image = any(k in desc_lower for k in IMAGE_KEYWORDS)
        desc_suggests_model = any(k in desc_lower for k in MODEL_KEYWORDS)

        if has_model and desc_suggests_model:
            return "modeler_3d"
        if has_image and desc_suggests_image:
            return "comfyui_agent"
        if has_model:
            return "modeler_3d"
        if has_image and not desc_suggests_model:
            return "comfyui_agent"

        return agent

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
            "comfyui_agent": "art_crew",
            "modeler_3d": "art_crew",
            "animator": "art_crew",
            "vfx_artist": "art_crew",
            "ui_ux_designer": "impl_crew",
            "audio_designer": "audio_crew",
        }
        # 如果 agent 不在映射中，默认到 impl_crew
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
