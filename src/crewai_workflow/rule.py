"""
Rule — 全局执行规则与数据契约
==============================
所有模块共享的常量、格式、校验逻辑的唯一真相源。
数据性配置从 config/rule.yaml 加载，逻辑性规则在此实现。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

CONFIG_DIR = Path(__file__).parent / "config"
_RULE_YAML = CONFIG_DIR / "rule.yaml"


# ═══════════════════════════════════════════════════════════════
# 执行配置（从 rule.yaml 加载）
# ═══════════════════════════════════════════════════════════════

@dataclass
class QAWeights:
    """QA 维度权重"""
    completeness: float = 0.40
    structural_compliance: float = 0.25
    code_quality: float = 0.20
    asset_integrity: float = 0.15

    def as_dict(self) -> dict[str, float]:
        return {
            "completeness": self.completeness,
            "structural_compliance": self.structural_compliance,
            "code_quality": self.code_quality,
            "asset_integrity": self.asset_integrity,
        }


@dataclass
class ExecutionConfig:
    """全局执行参数 — 其他模块通过此对象读取配置"""
    max_debug_loops: int = 3
    session_isolation: bool = True
    experience_enabled: bool = True
    experience_max_inject: int = 10
    default_model: str = "qwen-plus"
    plan_agent_model: str = "qwen-plus"
    qa_pass_threshold: float = 0.85
    qa_weights: QAWeights = field(default_factory=QAWeights)
    qa_weights_no_code: QAWeights = field(default_factory=lambda: QAWeights(
        completeness=0.50,
        structural_compliance=0.30,
        code_quality=0.0,
        asset_integrity=0.20,
    ))
    # 路径配置 — 指令文件的 options 可覆盖 project_paths.yaml
    unity_project_root: str = ""
    allowed_roots: list[str] = field(default_factory=list)


def load_execution_config(path: str | Path | None = None) -> ExecutionConfig:
    """从 rule.yaml 加载配置，缺失字段使用默认值"""
    yaml_path = Path(path) if path else _RULE_YAML
    if not yaml_path.exists():
        return ExecutionConfig()

    with open(yaml_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    exe = raw.get("execution", {})
    models = raw.get("models", {})
    qa = raw.get("qa", {})
    weights = qa.get("weights", {})
    weights_nc = qa.get("weights_no_code", {})

    return ExecutionConfig(
        max_debug_loops=exe.get("max_debug_loops", 3),
        session_isolation=exe.get("session_isolation", True),
        experience_enabled=exe.get("experience_enabled", True),
        experience_max_inject=exe.get("experience_max_inject", 10),
        default_model=models.get("default", "qwen-plus"),
        plan_agent_model=models.get("plan_agent", "qwen-plus"),
        qa_pass_threshold=qa.get("pass_threshold", 0.85),
        qa_weights=QAWeights(
            completeness=weights.get("completeness", 0.40),
            structural_compliance=weights.get("structural_compliance", 0.25),
            code_quality=weights.get("code_quality", 0.20),
            asset_integrity=weights.get("asset_integrity", 0.15),
        ),
        qa_weights_no_code=QAWeights(
            completeness=weights_nc.get("completeness", 0.50),
            structural_compliance=weights_nc.get("structural_compliance", 0.30),
            code_quality=0.0,
            asset_integrity=weights_nc.get("asset_integrity", 0.20),
        ),
    )


# ═══════════════════════════════════════════════════════════════
# 状态枚举
# ═══════════════════════════════════════════════════════════════

VALID_TASK_STATUSES = {"pending", "running", "passed", "failed", "skipped"}
VALID_VERDICTS = {"PASS", "FAIL"}


# ═══════════════════════════════════════════════════════════════
# 文件类型推断
# ═══════════════════════════════════════════════════════════════

_FILE_TYPE_MAP: dict[str, str] | None = None


def _load_file_type_map() -> dict[str, str]:
    global _FILE_TYPE_MAP
    if _FILE_TYPE_MAP is not None:
        return _FILE_TYPE_MAP

    if _RULE_YAML.exists():
        with open(_RULE_YAML, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
        _FILE_TYPE_MAP = raw.get("file_type_map", {})
    else:
        _FILE_TYPE_MAP = {
            ".cs": "csharp", ".py": "python", ".prefab": "prefab",
            ".unity": "scene", ".onnx": "model", ".png": "texture",
            ".fbx": "mesh", ".json": "config", ".yaml": "config",
        }
    return _FILE_TYPE_MAP


def infer_file_type(file_path: str) -> str:
    """根据文件扩展名推断类型"""
    ext = Path(file_path).suffix.lower()
    return _load_file_type_map().get(ext, "file")


def has_code_files(deliverables: list[dict]) -> bool:
    """判断交付物中是否包含代码文件"""
    code_types = {"csharp", "python"}
    return any(d.get("type", "") in code_types for d in deliverables)


# ═══════════════════════════════════════════════════════════════
# PRD Schema 校验
# ═══════════════════════════════════════════════════════════════

_DRAFT_REQUIRED = {"title", "description", "agent", "deliverables"}

_ENRICHED_REQUIRED = {
    "id", "title", "description", "agent", "crew",
    "dependencies", "priority", "status", "deliverables", "qa_criteria",
}


def validate_prd_draft(tasks: list[dict]) -> tuple[bool, list[str]]:
    """校验 LLM 草稿的 task list 是否包含必需字段"""
    errors: list[str] = []
    if not tasks:
        return False, ["tasks 列表为空"]

    for i, task in enumerate(tasks):
        missing = _DRAFT_REQUIRED - set(task.keys())
        if missing:
            errors.append(f"task[{i}] 缺少字段: {', '.join(sorted(missing))}")

        if "deliverables" in task:
            delivs = task["deliverables"]
            if not isinstance(delivs, list) or not delivs:
                errors.append(f"task[{i}].deliverables 必须是非空列表")

    return len(errors) == 0, errors


def validate_prd_enriched(prd: dict) -> tuple[bool, list[str]]:
    """校验程序化补全后的完整 PRD"""
    errors: list[str] = []

    if "version" not in prd:
        errors.append("缺少 version 字段")
    if "metadata" not in prd:
        errors.append("缺少 metadata 字段")
    else:
        meta = prd["metadata"]
        for f in ("project_name", "created_at", "source_instruction"):
            if f not in meta:
                errors.append(f"metadata 缺少 {f}")

    tasks = prd.get("tasks", [])
    if not tasks:
        errors.append("tasks 列表为空")

    seen_ids: set[str] = set()
    for i, task in enumerate(tasks):
        missing = _ENRICHED_REQUIRED - set(task.keys())
        if missing:
            errors.append(f"task[{i}] 缺少字段: {', '.join(sorted(missing))}")

        tid = task.get("id", "")
        if tid in seen_ids:
            errors.append(f"task[{i}] id 重复: {tid}")
        seen_ids.add(tid)

        if task.get("status", "") not in VALID_TASK_STATUSES:
            errors.append(f"task[{i}] status 无效: {task.get('status')}")

    # 校验依赖引用
    for task in tasks:
        for dep in task.get("dependencies", []):
            if dep not in seen_ids:
                errors.append(f"task {task.get('id')} 依赖不存在的 id: {dep}")

    if "qa_acceptance" not in prd:
        errors.append("缺少 qa_acceptance 字段")

    return len(errors) == 0, errors


# ═══════════════════════════════════════════════════════════════
# QA 代码检查规则加载
# ═══════════════════════════════════════════════════════════════

@dataclass
class CodeCheck:
    """单个代码检查项"""
    type: str       # "regex"
    pattern: str    # 正则表达式
    label: str      # 中文标签（用于报告）

    def matches(self, content: str) -> bool:
        if self.type == "regex":
            return bool(re.search(self.pattern, content, re.MULTILINE))
        return False


def load_code_checks(extension: str) -> list[CodeCheck]:
    """加载指定扩展名的代码检查规则"""
    if not _RULE_YAML.exists():
        return []

    with open(_RULE_YAML, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    checks_by_ext = (
        raw.get("qa_defaults", {})
        .get("code_quality", {})
        .get("checks_by_extension", {})
    )
    items = checks_by_ext.get(extension, [])
    return [
        CodeCheck(type=c["type"], pattern=c["pattern"], label=c["label"])
        for c in items
    ]


def get_default_min_file_size() -> int:
    """获取默认最小文件大小阈值"""
    if not _RULE_YAML.exists():
        return 100

    with open(_RULE_YAML, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    return (
        raw.get("qa_defaults", {})
        .get("asset_integrity", {})
        .get("min_file_size_bytes", 100)
    )


# ═══════════════════════════════════════════════════════════════
# 格式化器
# ═══════════════════════════════════════════════════════════════

def format_execution_log(
    task_id: str,
    agent_name: str,
    status: str,
    created_files: list[str],
    modified_files: list[str],
    read_files: list[str],
    output_summary: str,
    experience_note: str,
    started_at: str,
    finished_at: str,
    duration: str,
    instruction_summary: str = "",
) -> str:
    """生成标准化执行日志"""
    files_section = ""
    for f in created_files:
        files_section += f"  [CREATE] {f}\n"
    for f in modified_files:
        files_section += f"  [MODIFY] {f}\n"
    for f in read_files:
        files_section += f"  [READ]   {f}\n"

    return (
        f"═══ Task Execution Log ═══════════════════════════════\n"
        f"Task ID    : {task_id}\n"
        f"Agent      : {agent_name}\n"
        f"Started    : {started_at}\n"
        f"Finished   : {finished_at}\n"
        f"Duration   : {duration}\n"
        f"Status     : {status}\n"
        f"═════════════════════════════════════════════════════\n"
        f"\n[INSTRUCTION]\n{instruction_summary}\n"
        f"\n[EXECUTION OUTPUT]\n{output_summary}\n"
        f"\n[FILES AFFECTED]\n{files_section}"
        f"\n[EXPERIENCE]\n  {experience_note}\n"
        f"═════════════════════════════════════════════════════\n"
    )


def format_qa_report_yaml(
    task_id: str,
    agent_name: str,
    verdict: str,
    weighted_score: float,
    threshold: float,
    dimensions: list[dict],
    debug_instructions: list[dict] | None = None,
) -> str:
    """生成 QA 报告的 YAML 文本"""
    report = {
        "task_id": task_id,
        "agent_name": agent_name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "verdict": verdict,
        "weighted_score": round(weighted_score, 4),
        "threshold": threshold,
        "dimensions": dimensions,
    }
    if debug_instructions:
        report["debug_instructions"] = debug_instructions

    return yaml.dump(report, default_flow_style=False, allow_unicode=True, sort_keys=False)


def format_progress_line(state: str, message: str) -> str:
    """生成实时进度行"""
    ts = datetime.now().strftime("%H:%M:%S")
    return f"[{ts}] {state:<12} — {message}"


def format_experience_entry(
    date: str,
    project_name: str,
    task_id: str,
    task_title: str,
    tags: list[str],
    lessons: list[str],
) -> str:
    """生成标准化经验条目"""
    tags_str = ", ".join(tags)
    lessons_str = "\n".join(f"- {l}" for l in lessons)
    return (
        f"## [{date}] {project_name} / {task_id}: {task_title}\n"
        f"**Tags**: {tags_str}\n"
        f"{lessons_str}\n"
    )


# ═══════════════════════════════════════════════════════════════
# Agent 行为规则（注入到每个 Agent 的 Task description）
# ═══════════════════════════════════════════════════════════════

UNIVERSAL_AGENT_RULES = """\
全局纪律（所有 Agent 必须遵守）：
1. 严格聚焦当前 Task 的具体要求，不得自行扩展需求范围
2. 工具调用失败 2 次后停止重试，如实记录失败原因
3. 知识库文件不存在时标注"需要补充知识"并继续
4. 联网工具不可用时标注"需要联网查询"并继续
5. 执行完成后必须按返回格式输出报告
6. 每次执行后总结一条关键经验教训"""
