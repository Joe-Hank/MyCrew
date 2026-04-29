"""
QA Engine — 程序化评分系统
============================
纯文件系统检查，零 token 消耗。
四个维度：completeness / structural_compliance / code_quality / asset_integrity
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from crewai_workflow.rule import (
    ExecutionConfig,
    QAWeights,
    format_qa_report_yaml,
    has_code_files,
    load_code_checks,
    get_default_min_file_size,
)


@dataclass
class DimensionScore:
    """单维度评分结果"""
    dimension: str
    score: float         # 0.0 ~ 1.0
    weight: float
    details: list[str]   # 逐条检查明细（✓ / ✗）
    issues: list[str]    # 发现的问题


@dataclass
class QAReport:
    """完整 QA 报告"""
    task_id: str
    agent_name: str
    dimensions: list[DimensionScore]
    weighted_score: float
    verdict: str         # "PASS" | "FAIL"
    threshold: float
    debug_instructions: list[dict] = field(default_factory=list)

    def to_yaml(self) -> str:
        dims = []
        for d in self.dimensions:
            dims.append({
                "dimension": d.dimension,
                "score": round(d.score, 4),
                "weight": d.weight,
                "details": d.details,
                "issues": d.issues,
            })
        return format_qa_report_yaml(
            task_id=self.task_id,
            agent_name=self.agent_name,
            verdict=self.verdict,
            weighted_score=self.weighted_score,
            threshold=self.threshold,
            dimensions=dims,
            debug_instructions=self.debug_instructions or None,
        )

    def summary_line(self) -> str:
        """单行摘要，用于进度输出"""
        parts = []
        for d in self.dimensions:
            short = {
                "completeness": "complete",
                "structural_compliance": "struct",
                "code_quality": "code",
                "asset_integrity": "asset",
            }.get(d.dimension, d.dimension[:6])
            parts.append(f"{short}={d.score:.2f}")
        return (
            f"{' '.join(parts)} → {self.verdict} ({self.weighted_score:.2f})"
        )


class QAEngine:
    """
    程序化 QA 评分引擎

    所有检查基于文件系统操作，不调用 LLM。
    code_quality 维度仅对代码文件（.cs/.py）启用，
    纯资产任务使用 weights_no_code 权重分配。
    """

    def __init__(self, config: ExecutionConfig):
        self._config = config

    def evaluate(
        self,
        task_id: str,
        agent_name: str,
        qa_criteria: dict,
        deliverables: list[dict],
        project_root: str,
    ) -> QAReport:
        """执行完整评估"""
        use_code = has_code_files(deliverables)
        weights = self._config.qa_weights if use_code else self._config.qa_weights_no_code

        dimensions: list[DimensionScore] = []

        dimensions.append(self._score_completeness(
            deliverables, project_root, weights.completeness,
        ))
        dimensions.append(self._score_structural_compliance(
            qa_criteria, deliverables, project_root, weights.structural_compliance,
        ))

        if use_code:
            dimensions.append(self._score_code_quality(
                qa_criteria, deliverables, project_root, weights.code_quality,
            ))

        dimensions.append(self._score_asset_integrity(
            qa_criteria, deliverables, project_root, weights.asset_integrity,
        ))

        weighted = sum(d.score * d.weight for d in dimensions)
        threshold = self._config.qa_pass_threshold
        verdict = "PASS" if weighted >= threshold else "FAIL"

        debug_instr = []
        if verdict == "FAIL":
            debug_instr = self._generate_debug_instructions(dimensions)

        return QAReport(
            task_id=task_id,
            agent_name=agent_name,
            dimensions=dimensions,
            weighted_score=round(weighted, 4),
            verdict=verdict,
            threshold=threshold,
            debug_instructions=debug_instr,
        )

    # ── 各维度评分器 ──────────────────────────────────

    def _score_completeness(
        self,
        deliverables: list[dict],
        project_root: str,
        weight: float,
    ) -> DimensionScore:
        """检查交付物文件是否全部存在"""
        if not deliverables:
            return DimensionScore("completeness", 1.0, weight, ["无交付物要求"], [])

        total = len(deliverables)
        found = 0
        details: list[str] = []
        issues: list[str] = []

        for d in deliverables:
            rel_path = d.get("path", "")
            abs_path = Path(project_root) / rel_path
            if abs_path.exists():
                found += 1
                details.append(f"{rel_path} ✓")
            else:
                details.append(f"{rel_path} ✗")
                issues.append(f"文件不存在: {rel_path}")

        score = found / total if total > 0 else 1.0
        return DimensionScore("completeness", score, weight, details, issues)

    def _score_structural_compliance(
        self,
        qa_criteria: dict,
        deliverables: list[dict],
        project_root: str,
        weight: float,
    ) -> DimensionScore:
        """检查文件是否在正确目录下"""
        target_dir = qa_criteria.get("structural_compliance", {}).get("target_dir", "")
        if not target_dir:
            return DimensionScore("structural_compliance", 1.0, weight, ["未指定目标目录"], [])

        target_dir = target_dir.replace("\\", "/").rstrip("/") + "/"
        total = len(deliverables)
        compliant = 0
        details: list[str] = []
        issues: list[str] = []

        for d in deliverables:
            rel_path = d.get("path", "").replace("\\", "/")
            if rel_path.startswith(target_dir) or f"/{target_dir}" in f"/{rel_path}":
                compliant += 1
                details.append(f"{rel_path} → 路径合规 ✓")
            else:
                details.append(f"{rel_path} → 不在 {target_dir} 下 ✗")
                issues.append(f"路径不合规: {rel_path} 应在 {target_dir}")

        score = compliant / total if total > 0 else 1.0
        return DimensionScore("structural_compliance", score, weight, details, issues)

    def _score_code_quality(
        self,
        qa_criteria: dict,
        deliverables: list[dict],
        project_root: str,
        weight: float,
    ) -> DimensionScore:
        """代码静态检查（正则匹配 class/method/import 声明）"""
        code_deliverables = [
            d for d in deliverables
            if d.get("type", "") in ("csharp", "python")
        ]
        if not code_deliverables:
            return DimensionScore("code_quality", 1.0, weight, ["无代码文件"], [])

        total_checks = 0
        passed_checks = 0
        details: list[str] = []
        issues: list[str] = []

        crit_cq = qa_criteria.get("code_quality", {})
        required_methods = crit_cq.get("required_methods", [])
        required_namespaces = crit_cq.get("required_namespaces", [])

        for d in code_deliverables:
            rel_path = d.get("path", "")
            abs_path = Path(project_root) / rel_path
            ext = abs_path.suffix.lower()

            if not abs_path.exists():
                continue

            try:
                content = abs_path.read_text(encoding="utf-8")
            except Exception:
                issues.append(f"无法读取文件: {rel_path}")
                continue

            # 从 rule.yaml 加载的通用检查
            checks = load_code_checks(ext)
            for check in checks:
                total_checks += 1
                if check.matches(content):
                    passed_checks += 1
                    details.append(f"{rel_path}: {check.label} ✓")
                else:
                    details.append(f"{rel_path}: {check.label} ✗")
                    issues.append(f"{rel_path} 缺少 {check.label}")

            # PRD 中指定的 required_methods
            for method in required_methods:
                total_checks += 1
                if method in content:
                    passed_checks += 1
                    details.append(f"{rel_path}: {method} 方法 ✓")
                else:
                    details.append(f"{rel_path}: {method} 方法 ✗")
                    issues.append(f"{rel_path} 缺少方法: {method}")

            # PRD 中指定的 required_namespaces
            for ns in required_namespaces:
                total_checks += 1
                if ns in content:
                    passed_checks += 1
                    details.append(f"{rel_path}: {ns} 命名空间 ✓")
                else:
                    details.append(f"{rel_path}: {ns} 命名空间 ✗")
                    issues.append(f"{rel_path} 缺少命名空间: {ns}")

        score = passed_checks / total_checks if total_checks > 0 else 1.0
        return DimensionScore("code_quality", score, weight, details, issues)

    def _score_asset_integrity(
        self,
        qa_criteria: dict,
        deliverables: list[dict],
        project_root: str,
        weight: float,
    ) -> DimensionScore:
        """检查文件大小是否大于阈值（非空、非截断）"""
        min_size = (
            qa_criteria.get("asset_integrity", {})
            .get("min_file_size_bytes", get_default_min_file_size())
        )

        if not deliverables:
            return DimensionScore("asset_integrity", 1.0, weight, ["无交付物"], [])

        total = 0
        intact = 0
        details: list[str] = []
        issues: list[str] = []

        for d in deliverables:
            rel_path = d.get("path", "")
            abs_path = Path(project_root) / rel_path
            if not abs_path.exists():
                continue

            total += 1
            try:
                size = abs_path.stat().st_size
            except OSError:
                issues.append(f"无法读取文件大小: {rel_path}")
                continue

            if size >= min_size:
                intact += 1
                details.append(f"{rel_path}: {size} bytes ✓")
            else:
                details.append(f"{rel_path}: {size} bytes < {min_size} ✗")
                issues.append(f"文件过小: {rel_path} ({size} bytes)")

        score = intact / total if total > 0 else 1.0
        return DimensionScore("asset_integrity", score, weight, details, issues)

    # ── Debug 指令生成 ──────────────────────────────────

    @staticmethod
    def _generate_debug_instructions(
        dimensions: list[DimensionScore],
    ) -> list[dict]:
        """从失败维度中提取 debug 修复指令"""
        instructions = []
        for dim in dimensions:
            for issue in dim.issues:
                instructions.append({
                    "dimension": dim.dimension,
                    "issue": issue,
                    "fix_requirement": f"修复: {issue}",
                })
        return instructions
