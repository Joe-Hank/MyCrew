"""
Harness — 顶层执行编排器
========================
驱动整个项目的状态机，协调 Planner、PM、QA 三大子系统。
不包含业务逻辑，只做状态转移和生命周期管理。
"""

from __future__ import annotations

import signal
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any

import yaml

from crewai_workflow.crews.factory import CrewFactory
from crewai_workflow.experience import ExperienceStore
from crewai_workflow.planner import Planner, PRDGenerationResult
from crewai_workflow.pm.doc_manager import DocManager
from crewai_workflow.pm.scheduler import (
    DependencyResolver,
    ErrorCategory,
    ExceptionHandler,
    TaskNode,
)
from crewai_workflow.qa import QAEngine, QAReport
from crewai_workflow.rule import (
    ExecutionConfig,
    format_execution_log,
    format_progress_line,
    load_execution_config,
)


# ═══════════════════════════════════════════════════════════════
# 状态定义
# ═══════════════════════════════════════════════════════════════

class ProjectState(Enum):
    INIT = auto()
    PLANNING = auto()
    REVIEW = auto()
    EXECUTING = auto()
    QA_RUNNING = auto()
    DEBUGGING = auto()
    FINAL_QA = auto()
    PAUSED_ENV = auto()
    PAUSED_MANUAL = auto()
    SHUTTING = auto()
    COMPLETE = auto()


@dataclass
class TaskResult:
    """单个任务的执行结果"""
    task_id: str
    agent_name: str
    status: str = "pending"
    output: str = ""
    qa_score: float = 0.0
    qa_report_path: str = ""
    debug_attempts: int = 0
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "qa_score": self.qa_score,
            "debug_attempts": self.debug_attempts,
        }


# ═══════════════════════════════════════════════════════════════
# Harness 核心
# ═══════════════════════════════════════════════════════════════

class Harness:
    """
    核心编排器 — 状态机驱动

    职责：
    - 管理项目生命周期
    - 按状态转移调用子模块（Planner, Scheduler, QA, DocManager）
    - 处理中断和恢复
    - 实时进度输出
    """

    def __init__(
        self,
        instruction_path: str,
        project_name: str = "",
        config_path: str | None = None,
        preflight_context: str = "",
    ):
        self._instruction_path = instruction_path
        self._project_name = project_name or self._derive_project_name(instruction_path)
        self._preflight_context = preflight_context

        # 从指令文件加载配置（优先于 rule.yaml）
        self._config = self._load_instruction_config(instruction_path, config_path)

        # 创建项目输出目录
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        self._project_dir = (
            Path(__file__).parent.parent.parent / "output"
            / f"{timestamp}_{self._project_name}"
        )

        # 子系统初始化
        self._docs = DocManager(self._project_dir)
        self._planner = Planner(self._config)
        self._qa = QAEngine(self._config)
        self._experience = ExperienceStore(self._config.experience_max_inject)
        self._exception_handler = ExceptionHandler()
        # CrewFactory 使用指令文件的 unity_project_root 覆盖值（若有）
        project_root = self._config.unity_project_root or ""
        self._factory = CrewFactory(project_root=project_root)

        # 项目级 MCP 注册表 — 任务执行前统一初始化
        self._mcp_registry: dict[str, Any] = {}

        # file_manifest 路径 — 路径信息的单一数据源
        self._manifest_path: str = ""

        # 状态
        self._state = ProjectState.INIT
        self._prd: dict = {}
        self._resolver: DependencyResolver | None = None
        self._task_results: dict[str, TaskResult] = {}
        self._interrupted = False
        self._created_at = datetime.now().isoformat(timespec="seconds")

    def _load_instruction_config(self, instruction_path: str, config_path: str | None = None) -> ExecutionConfig:
        """从指令 YAML 文件的 options 部分加载配置，回退到 rule.yaml"""
        # 尝试从指令文件读取 options
        inst_path = Path(instruction_path)
        if inst_path.exists():
            with open(inst_path, "r", encoding="utf-8") as f:
                instruction = yaml.safe_load(f) or {}
            options = instruction.get("options", {})
            if options:
                # 合并指令选项到默认配置
                base = load_execution_config(config_path)
                return self._merge_options(base, options)

        # 回退到 rule.yaml
        return load_execution_config(config_path)

    @staticmethod
    def _merge_options(base: ExecutionConfig, options: dict) -> ExecutionConfig:
        """将指令文件的 options 合并到基础配置"""
        return ExecutionConfig(
            max_debug_loops=options.get("max_debug_loops", base.max_debug_loops),
            session_isolation=options.get("session_isolation", base.session_isolation),
            experience_enabled=options.get("experience_enabled", base.experience_enabled),
            experience_max_inject=options.get("experience_max_inject", base.experience_max_inject),
            default_model=base.default_model,
            plan_agent_model=options.get("plan_agent_model", base.plan_agent_model),
            qa_pass_threshold=options.get("qa_pass_threshold", base.qa_pass_threshold),
            qa_weights=base.qa_weights,
            qa_weights_no_code=base.qa_weights_no_code,
            unity_project_root=options.get("unity_project_root", base.unity_project_root),
            allowed_roots=options.get("allowed_roots", base.allowed_roots) or base.allowed_roots,
        )

    def run(self) -> dict:
        """主执行入口 — 驱动状态机直到终态"""
        self._setup_signal_handler()

        handlers = {
            ProjectState.INIT: self._handle_init,
            ProjectState.PLANNING: self._handle_planning,
            ProjectState.REVIEW: self._handle_review,
            ProjectState.EXECUTING: self._handle_executing,
            ProjectState.FINAL_QA: self._handle_final_qa,
            ProjectState.PAUSED_ENV: self._handle_paused_env,
            ProjectState.PAUSED_MANUAL: self._handle_paused_manual,
            ProjectState.SHUTTING: self._handle_shutting,
        }

        while self._state not in (ProjectState.COMPLETE, ProjectState.SHUTTING):
            if self._interrupted:
                self._state = ProjectState.SHUTTING

            handler = handlers.get(self._state)
            if handler is None:
                self._log("ERROR", f"未知状态: {self._state}")
                break

            try:
                next_state = handler()
                self._transition(next_state)
            except KeyboardInterrupt:
                self._interrupted = True
            except Exception as e:
                self._handle_unexpected_error(e)

        if self._state == ProjectState.SHUTTING:
            self._handle_shutting()

        return {
            "state": self._state.name,
            "project_dir": str(self._project_dir),
            "task_results": {
                k: v.to_dict() for k, v in self._task_results.items()
            },
        }

    @classmethod
    def resume(cls, checkpoint_path: str) -> dict:
        """从检查点恢复执行"""
        cp_path = Path(checkpoint_path)
        if not cp_path.exists():
            raise FileNotFoundError(f"检查点不存在: {checkpoint_path}")

        with open(cp_path, "r", encoding="utf-8") as f:
            checkpoint = yaml.safe_load(f)

        project_dir = cp_path.parent
        instruction_path = checkpoint.get("instruction_path", "")
        project_name = checkpoint.get("project_name", "")

        harness = cls.__new__(cls)
        harness._config = load_execution_config()
        harness._instruction_path = instruction_path
        harness._project_name = project_name
        harness._project_dir = project_dir
        harness._docs = DocManager(project_dir)
        harness._planner = Planner(harness._config)
        harness._qa = QAEngine(harness._config)
        harness._experience = ExperienceStore(harness._config.experience_max_inject)
        harness._exception_handler = ExceptionHandler()
        harness._factory = CrewFactory()
        harness._mcp_registry = {}  # 项目级 MCP 注册表
        harness._manifest_path = ""  # file_manifest 路径（从项目目录恢复）
        harness._interrupted = False
        harness._created_at = checkpoint.get("created_at", "")

        # 恢复 PRD 和任务状态
        harness._prd = harness._docs.load_prd()
        # 恢复 manifest（若存在）
        manifest_path = project_dir / "file_manifest.yaml"
        if manifest_path.exists():
            harness._manifest_path = str(manifest_path)
        harness._task_results = {}
        for tid, result in checkpoint.get("task_results", {}).items():
            harness._task_results[tid] = TaskResult(
                task_id=tid,
                agent_name="",
                status=result.get("status", "pending"),
                qa_score=result.get("qa_score", 0.0),
                debug_attempts=result.get("debug_attempts", 0),
            )

        # 重建 resolver 并恢复已完成任务的状态
        harness._resolver = DependencyResolver(harness._prd.get("tasks", []))
        for tid, tr in harness._task_results.items():
            if tr.status == "passed":
                harness._resolver.mark_done(tid)
            elif tr.status == "skipped":
                harness._resolver.mark_skipped(tid)

        harness._state = ProjectState.EXECUTING
        harness._log("RESUME", f"从检查点恢复: {checkpoint_path}")

        return harness.run()

    # ── 状态处理器 ──────────────────────────────────────

    def _handle_init(self) -> ProjectState:
        self._log("INIT", f"项目: {self._project_name}")
        self._log("INIT", f"输出目录: {self._project_dir}")
        return ProjectState.PLANNING

    def _handle_planning(self) -> ProjectState:
        self._log("PLANNING", "Plan Agent 解析原始指令...")

        try:
            result = self._planner.generate_prd(
                instruction_path=self._instruction_path,
                project_name=self._project_name,
                preflight_context=self._preflight_context,
            )
        except Exception as e:
            cat = self._exception_handler.classify(e)
            if self._exception_handler.should_retry(cat):
                self._log("ERROR", self._exception_handler.format_user_hint(cat, e))
                return ProjectState.PAUSED_ENV
            raise

        self._prd = result.prd
        self._docs.save_prd(self._prd)

        if result.warnings:
            for w in result.warnings:
                self._log("WARNING", w)

        task_count = len(self._prd.get("tasks", []))
        self._log("PLANNING", f"PRD v1 已生成 ({task_count} tasks)")

        return ProjectState.REVIEW

    def _handle_review(self) -> ProjectState:
        tasks = self._prd.get("tasks", [])
        print("\n" + "=" * 60)
        print("  PRD 任务预览")
        print("=" * 60)

        for task in tasks:
            deps = ", ".join(task.get("dependencies", [])) or "无"
            print(f"  {task['id']} | {task['title']}")
            print(f"       Agent: {task['agent']}  依赖: {deps}")
            delivs = task.get("deliverables", [])
            for d in delivs[:3]:
                print(f"       → {d.get('path', '?')}")
            if len(delivs) > 3:
                print(f"       ... 及其他 {len(delivs) - 3} 个文件")
            print()

        print("=" * 60)
        print("  [c] 确认执行  [r] 修改  [q] 中断")
        print("=" * 60)

        choice = input("\n请选择: ").strip().lower()

        if choice == "c" or choice == "":
            self._log("REVIEW", "用户确认 PRD")
            # 生成 file_manifest.yaml（路径信息单一数据源）
            self._generate_manifest()
            # 创建项目目录结构
            self._create_project_folders()
            self._preflight_check_paths()
            return ProjectState.EXECUTING
        elif choice == "q":
            return ProjectState.SHUTTING
        else:
            feedback = input("请输入修改意见: ").strip()
            if feedback:
                self._log("REVIEW", f"用户反馈: {feedback[:100]}...")
                try:
                    result = self._planner.generate_prd(
                        instruction_path=self._instruction_path,
                        project_name=self._project_name,
                        user_feedback=feedback,
                        previous_draft=self._prd,
                    )
                    self._prd = result.prd
                    self._docs.save_prd(self._prd)
                    revision = self._prd.get("metadata", {}).get("revision", 1) + 1
                    self._prd["metadata"]["revision"] = revision
                    self._docs.save_prd(self._prd)
                    self._log("REVIEW", f"PRD v{revision} 已更新")
                except Exception as e:
                    self._log("ERROR", f"重新生成失败: {e}")
            return ProjectState.REVIEW

    def _handle_executing(self) -> ProjectState:
        if self._resolver is None:
            self._resolver = DependencyResolver(self._prd.get("tasks", []))

            if self._resolver.has_cycle():
                self._log("ERROR", "PRD 任务存在循环依赖!")
                return ProjectState.SHUTTING

            # 确保项目目录已创建（覆盖 resume 路径）
            self._create_project_folders()

            # 项目级 MCP 预检（覆盖 resume 路径 — review 已跳过）
            if not self._mcp_registry:
                ok = self._preflight_check_mcps()
                if not ok:
                    self._log("ERROR", "MCP 预检未通过，暂停执行")
                    return ProjectState.PAUSED_ENV

            order = self._resolver.get_execution_order()
            total = len(order)
            self._log("EXECUTE", f"执行计划: {' → '.join(order)} (共 {total} tasks)")

        while True:
            if self._interrupted:
                return ProjectState.SHUTTING

            task_node = self._resolver.get_next_task()
            if task_node is None:
                if self._resolver.is_complete():
                    return ProjectState.FINAL_QA
                failed = self._resolver.get_failed_tasks()
                if failed:
                    self._log("ERROR", f"有 {len(failed)} 个任务失败，无法继续")
                    return ProjectState.PAUSED_MANUAL
                return ProjectState.FINAL_QA

            # 执行单个任务
            result = self._execute_task(task_node)

            if result == "PASS":
                self._resolver.mark_done(task_node.task_id)
                self._update_docs_after_pass(task_node.task_id)
            elif result == "FAIL_EXHAUSTED":
                self._resolver.mark_failed(task_node.task_id)
                return ProjectState.PAUSED_MANUAL
            elif result == "ENV_ERROR":
                return ProjectState.PAUSED_ENV

    def _handle_final_qa(self) -> ProjectState:
        self._log("FINAL_QA", "全量终验...")
        tasks = self._prd.get("tasks", [])
        all_pass = True

        for task in tasks:
            if task.get("status") == "skipped":
                continue

            report = self._qa.evaluate(
                task_id=task["id"],
                agent_name=task["agent"],
                qa_criteria=task.get("qa_criteria", {}),
                deliverables=task.get("deliverables", []),
                project_root=self._factory._project_root,
            )

            if report.verdict != "PASS":
                all_pass = False
                self._log("FINAL_QA", f"{task['id']}: {report.summary_line()}")

        if all_pass:
            summary = self._resolver.summary() if self._resolver else {}
            self._log("FINAL_QA", f"全量检查通过 — {summary}")
            self._write_experience()
            self._docs.write_finish_log(self._generate_finish_summary())
            self._transition(ProjectState.COMPLETE)
            self._log("COMPLETE", f"报告: {self._project_dir / 'finish.log'}")
            return ProjectState.COMPLETE

        self._log("FINAL_QA", "终验未通过，部分任务需要修复")
        return ProjectState.PAUSED_MANUAL

    def _handle_paused_env(self) -> ProjectState:
        self._save_checkpoint()
        print("\n" + "=" * 60)
        print("  项目暂停 — 环境异常")
        print("  [r] 修复后重试  [c] 与 Agent 对话  [q] 中断保存")
        print("=" * 60)

        choice = input("\n请选择: ").strip().lower()
        if choice == "r":
            self._log("RESUME", "用户选择重试")
            return ProjectState.EXECUTING
        elif choice == "c":
            task_node = self._get_current_failed_task()
            if task_node:
                prd_task = self._find_prd_task(task_node.task_id)
                if prd_task:
                    result = self._handle_chat_with_agent(task_node, prd_task)
                    if result == "PASS":
                        self._resolver.mark_done(task_node.task_id)
                        self._update_docs_after_pass(task_node.task_id)
                        return ProjectState.EXECUTING
            return ProjectState.PAUSED_MANUAL
        return ProjectState.SHUTTING

    def _handle_paused_manual(self) -> ProjectState:
        self._save_checkpoint()

        failed = []
        if self._resolver:
            failed = self._resolver.get_failed_tasks()

        print("\n" + "=" * 60)
        print("  项目暂停 — 需要人工介入")
        if failed:
            for t in failed:
                tr = self._task_results.get(t.task_id)
                attempts = tr.debug_attempts if tr else 0
                print(f"  ✗ {t.task_id}: {t.title} (debug {attempts}/{self._config.max_debug_loops})")
        print()
        print("  [f] 手动修复后继续  [s] 跳过失败任务  [c] 与 Agent 对话  [q] 中断保存")
        print("=" * 60)

        choice = input("\n请选择: ").strip().lower()
        if choice == "f":
            input("请完成手动修复后按 Enter 继续...")
            self._log("RESUME", "用户手动修复完成，重新 QA")
            for t in failed:
                self._resolver.mark_failed(t.task_id)
                node = self._resolver.get_node(t.task_id)
                if node:
                    node.status = "pending"
                    self._resolver._in_degree[t.task_id] = 0
            return ProjectState.EXECUTING
        elif choice == "s":
            for t in failed:
                self._resolver.mark_skipped(t.task_id)
                self._log("SKIP", f"{t.task_id}: {t.title}")
            return ProjectState.EXECUTING
        elif choice == "c":
            if not failed:
                self._log("CHAT", "无失败任务，无法对话")
                print("  当前无失败任务，无法与 Agent 对话。")
                return ProjectState.PAUSED_MANUAL
            # 多个失败任务时让用户选择编号
            if len(failed) > 1:
                print(f"\n  选择要对话的 Agent 编号 (1-{len(failed)}):")
                for i, t in enumerate(failed, 1):
                    tr = self._task_results.get(t.task_id)
                    attempts = tr.debug_attempts if tr else 0
                    print(f"    {i}. {t.task_id}: {t.title} (debug {attempts})")
                try:
                    idx = int(input("  编号: ").strip())
                    if 1 <= idx <= len(failed):
                        selected = failed[idx - 1]
                    else:
                        return ProjectState.PAUSED_MANUAL
                except (ValueError, EOFError, KeyboardInterrupt):
                    return ProjectState.PAUSED_MANUAL
            else:
                selected = failed[0]

            prd_task = self._find_prd_task(selected.task_id)
            if prd_task:
                result = self._handle_chat_with_agent(selected, prd_task)
                if result == "PASS":
                    self._resolver.mark_done(selected.task_id)
                    self._update_docs_after_pass(selected.task_id)
                    return ProjectState.EXECUTING
            return ProjectState.PAUSED_MANUAL
        return ProjectState.SHUTTING

    def _handle_shutting(self) -> ProjectState:
        self._log("SHUTTING", "生成中断摘要...")

        completed = []
        pending = []
        for task in self._prd.get("tasks", []):
            tr = self._task_results.get(task["id"])
            status = tr.status if tr else task.get("status", "pending")
            entry = {"id": task["id"], "title": task["title"], "status": status}
            if status in ("passed", "skipped"):
                completed.append(entry)
            else:
                pending.append(entry)

        checkpoint_path = self._save_checkpoint()
        resume_cmd = f"python -m crewai_workflow.main --resume {checkpoint_path}"

        self._docs.write_shutting_log(
            completed_tasks=completed,
            pending_tasks=pending,
            reason="用户中断" if self._interrupted else "异常暂停",
            resume_hint=resume_cmd,
        )

        self._write_experience()
        self._log("SHUTTING", f"摘要: {self._project_dir / 'shutting.log'}")
        self._log("SHUTTING", f"恢复命令: {resume_cmd}")

        return ProjectState.SHUTTING

    # ── 任务执行 ────────────────────────────────────────

    def _execute_task(self, task_node: TaskNode) -> str:
        """执行单个任务 + QA + Debug 循环，返回 PASS/FAIL_EXHAUSTED/ENV_ERROR"""
        prd_task = self._find_prd_task(task_node.task_id)
        if not prd_task:
            return "PASS"

        total = len(self._prd.get("tasks", []))
        done = len([t for t in self._task_results.values() if t.status == "passed"])

        for attempt in range(self._config.max_debug_loops + 1):
            label = "执行" if attempt == 0 else f"Debug 修复 {attempt}/{self._config.max_debug_loops}"
            self._log("EXECUTE", f"{task_node.task_id}/{task_node.agent}: {label} ({done + 1}/{total})")

            # 构建并运行 Crew
            try:
                experience_text = ""
                if self._config.experience_enabled:
                    experience_text = self._experience.read(
                        task_node.agent,
                        task_description=prd_task.get("description", ""),
                    )

                crew = self._factory.build_crew_from_prd_task(
                    prd_task=prd_task,
                    prd_ref=str(self._project_dir / "prd.yaml"),
                    file_manifest_ref=self._manifest_path,
                    experience_text=experience_text,
                )

                started = datetime.now()
                result = crew.kickoff()
                finished = datetime.now()

                raw_output = str(result)

            except Exception as e:
                cat = self._exception_handler.classify(e)
                if cat == ErrorCategory.LOGIC_LLM_BAD_REQUEST:
                    hint = self._exception_handler.format_user_hint(cat, e)
                    self._log("ERROR", f"LLM 参数错误 — {task_node.agent}: {hint}")
                    raw_output = f"LLM 工具调用参数格式错误: {e}\n{traceback.format_exc()}"
                    started = datetime.now()
                    finished = datetime.now()
                elif self._exception_handler.should_retry(cat):
                    error_context = self._build_mcp_error_context(task_node, e)
                    self._log("ERROR", error_context)
                    return "ENV_ERROR"
                else:
                    raw_output = f"Crew 执行失败: {e}\n{traceback.format_exc()}"
                    started = datetime.now()
                    finished = datetime.now()

            # 保存执行日志
            tr = self._task_results.setdefault(
                task_node.task_id,
                TaskResult(task_id=task_node.task_id, agent_name=task_node.agent),
            )
            tr.output = raw_output
            tr.started_at = started.isoformat(timespec="seconds")
            tr.finished_at = finished.isoformat(timespec="seconds")
            tr.debug_attempts = attempt

            seq = self._docs.get_task_log_seq(task_node.task_id, task_node.agent)
            duration = str(finished - started).split(".")[0]
            log_content = format_execution_log(
                task_id=task_node.task_id,
                agent_name=task_node.agent,
                status="completed",
                created_files=[],
                modified_files=[],
                read_files=[],
                output_summary=raw_output[:3000],
                experience_note="",
                started_at=tr.started_at,
                finished_at=tr.finished_at,
                duration=duration,
            )
            self._docs.write_task_log(task_node.task_id, task_node.agent, seq, log_content, raw_output=raw_output)

            # QA 评估
            report = self._qa.evaluate(
                task_id=task_node.task_id,
                agent_name=task_node.agent,
                qa_criteria=prd_task.get("qa_criteria", {}),
                deliverables=prd_task.get("deliverables", []),
                project_root=self._factory._project_root,
            )

            qa_seq = self._docs.get_qa_log_seq(task_node.task_id)
            qa_path = self._docs.write_qa_log(task_node.task_id, qa_seq, report.to_yaml())
            tr.qa_score = report.weighted_score
            tr.qa_report_path = str(qa_path)

            self._log("QA_CHECK", f"{task_node.task_id}: {report.summary_line()}")

            if report.verdict == "PASS":
                tr.status = "passed"
                return "PASS"

            if attempt < self._config.max_debug_loops:
                self._log("DEBUG", f"{task_node.task_id}: 修复轮次 {attempt + 1}/{self._config.max_debug_loops}")
                # 将 debug 指令注入到下一轮 task description
                debug_notes = "\n".join(
                    f"- {d['issue']}: {d.get('fix_requirement', '')}"
                    for d in report.debug_instructions
                )
                prd_task = dict(prd_task)
                prd_task["description"] = (
                    f"{prd_task['description']}\n\n"
                    f"## Debug 修复指令（上一轮 QA 未通过）\n{debug_notes}"
                )

        tr.status = "failed"
        self._log("ESCALATE", f"{task_node.task_id}: Debug {self._config.max_debug_loops} 次未通过")
        return "FAIL_EXHAUSTED"

    # ── 辅助方法 ────────────────────────────────────────

    def _build_mcp_error_context(self, task_node: TaskNode, exception: Exception) -> str:
        """构建包含 MCP 详细信息的错误上下文"""
        from crewai_workflow.mcp_config import get_agent_mcps

        agent_key = task_node.agent
        mcps = get_agent_mcps(agent_key, project_root=self._factory._project_root)

        # 构建 MCP 列表的可读描述
        if mcps:
            mcp_details = []
            for mcp in mcps:
                mcp_type = type(mcp).__name__
                mcp_desc = str(mcp) if hasattr(mcp, '__str__') else repr(mcp)
                mcp_details.append(f"    - {mcp_type}: {mcp_desc}")
            mcp_list_text = "\n".join(mcp_details)
        else:
            mcp_list_text = "  (无 MCP 配置)"

        # 提取原始错误的关键信息
        error_msg = str(exception)
        error_type = type(exception).__name__

        # 尝试从错误中提取具体的 MCP 信息
        specific_mcp_hint = ""
        error_lower = error_msg.lower()

        # 根据关键词推断哪个 MCP 可能出问题
        if "blender" in error_lower or "uvx" in error_lower:
            specific_mcp_hint = "\n  [推断] Blender MCP 可能未正确启动或连接失败"
        elif "comfyui" in error_lower or "npx" in error_lower:
            specific_mcp_hint = "\n  [推断] ComfyUI MCP 可能未正确启动或连接失败"
        elif "unity" in error_lower or "8090" in error_lower:
            specific_mcp_hint = "\n  [推断] Unity MCP 可能未正确启动或连接失败（检查端口 8090）"
        elif "figma" in error_lower:
            specific_mcp_hint = "\n  [推断] Figma MCP 连接失败"
        elif "notion" in error_lower:
            specific_mcp_hint = "\n  [推断] Notion MCP 连接失败（检查 NOTION_API_TOKEN）"
        elif "filesystem" in error_lower:
            specific_mcp_hint = "\n  [推断] Filesystem MCP 路径访问失败"
        elif "tavily" in error_lower:
            specific_mcp_hint = "\n  [推断] Tavily Search MCP 连接失败（检查 TAVILY_API_KEY）"

        lines = [
            f"MCP 服务不可用 — Agent: {agent_key}",
            f"  错误类型: {error_type}",
            f"  错误详情: {error_msg}",
            f"  该 Agent 配置的 MCP 服务:",
            mcp_list_text,
            specific_mcp_hint,
            "",
            "请检查：",
            "  1. 上述 MCP 服务是否已启动并正常运行",
            "  2. 相关端口是否被占用（如 Unity MCP 的 8090 端口）",
            "  3. .env 中 NO_PROXY 是否包含 localhost/127.0.0.1",
            "  4. 相关 API Token 是否正确配置（如适用）",
        ]

        return "\n".join(lines)

    def _generate_manifest(self) -> str:
        """
        从 PRD 生成 file_manifest.yaml — 路径信息的单一数据源

        包含 project_root、tool_output_dirs、各任务的交付物绝对路径。
        保存到项目输出目录，返回路径字符串。
        """
        project_root = self._factory._project_root

        from crewai_workflow.path_config import _load as _load_path_config
        path_cfg = _load_path_config()
        tool_output_dirs = path_cfg.get("tool_output_dirs", {})

        manifest: dict[str, Any] = {
            "project_root": project_root,
            "tool_output_dirs": tool_output_dirs,
            "tasks": {},
        }

        for task in self._prd.get("tasks", []):
            task_id = task.get("id", "")
            deliverables = []
            for d in task.get("deliverables", []):
                rel = d.get("path", "")
                abs_path = str(Path(project_root) / rel) if project_root and rel else ""
                ftype = d.get("type", self._infer_file_type(rel))
                deliverables.append({
                    "relative_path": rel,
                    "absolute_path": abs_path,
                    "type": ftype,
                    "status": "pending",
                })
            manifest["tasks"][task_id] = {
                "agent": task.get("agent", ""),
                "deliverables": deliverables,
                "status": "pending",
            }

        path = self._docs.save_manifest(manifest)
        self._manifest_path = str(path)
        self._log("MANIFEST", f"已生成 {path} ({len(manifest['tasks'])} tasks)")
        return self._manifest_path

    @staticmethod
    def _infer_file_type(rel_path: str) -> str:
        """从文件扩展名推断类型"""
        ext = Path(rel_path).suffix.lower()
        return {
            ".cs": "csharp", ".py": "python", ".prefab": "prefab",
            ".unity": "scene", ".png": "texture", ".jpg": "texture",
            ".jpeg": "texture", ".tga": "texture", ".fbx": "mesh",
            ".obj": "mesh", ".glb": "mesh", ".gltf": "mesh",
            ".mat": "material", ".shader": "shader",
            ".json": "config", ".yaml": "config", ".yml": "config",
        }.get(ext, "file")

    def _create_project_folders(self) -> None:
        """
        根据 PRD 交付物路径，创建所有需要的父目录。
        这是 project_structure_manager 的核心职责，在 planner 之后、任务执行前自动完成。
        """
        project_root = self._factory._project_root
        if not project_root:
            self._log("STRUCT", "项目根目录未配置，跳过目录创建")
            return

        root = Path(project_root)
        folders = set()
        for task in self._prd.get("tasks", []):
            for d in task.get("deliverables", []):
                rel = d.get("path", "")
                if not rel:
                    continue
                parent = Path(rel).parent
                if parent != Path("."):
                    folders.add(str(parent))

        if not folders:
            self._log("STRUCT", "无需创建额外目录")
            return

        created = []
        skipped = []
        for folder in sorted(folders):
            abs_path = root / folder
            if abs_path.exists():
                skipped.append(folder)
            else:
                try:
                    abs_path.mkdir(parents=True, exist_ok=True)
                    created.append(folder)
                except OSError as e:
                    self._log("STRUCT", f"创建失败 {folder}: {e}")

        if created:
            self._log("STRUCT", f"已创建 {len(created)} 个目录:")
            for f in created:
                self._log("STRUCT", f"  ✓ {f}")
        if skipped:
            self._log("STRUCT", f"{len(skipped)} 个目录已存在，跳过")

    def _preflight_check_paths(self) -> bool:
        """
        路径预检 — 分析 PRD 中提到的所有文件路径

        对每个交付物路径和依赖上下文路径进行分析，标记：
        - 已存在
        - 需新建（父目录已存在）
        - 需新建（父目录也不存在）

        展示给用户确认，返回 False 则回到 REVIEW 状态。
        """
        project_root = self._factory._project_root
        if not project_root:
            self._log("PATH", "项目根目录未配置，跳过路径预检")
            return True

        root = Path(project_root)

        # 收集所有提到的路径 — 按任务分组
        path_entries: list[dict] = []  # {task_id, rel_path, abs_path, status, parent_status}

        for task in self._prd.get("tasks", []):
            task_id = task.get("id", "?")
            for d in task.get("deliverables", []):
                rel_path = d.get("path", "")
                if not rel_path:
                    continue
                abs_path = root / rel_path
                exists = abs_path.exists()
                parent_exists = abs_path.parent.exists()
                path_entries.append({
                    "task_id": task_id,
                    "title": task.get("title", ""),
                    "rel_path": rel_path,
                    "abs_path": str(abs_path),
                    "exists": exists,
                    "parent_exists": parent_exists,
                    "type": d.get("type", ""),
                })

        if not path_entries:
            self._log("PATH", "PRD 未提到任何文件路径，跳过路径预检")
            return True

        # 打印项目根目录
        print(f"\n{'=' * 60}")
        print(f"  路径预检 — 项目根目录: {root}")
        print(f"{'=' * 60}")

        # 按状态分组
        existing = [p for p in path_entries if p["exists"]]
        need_create = [p for p in path_entries if not p["exists"]]
        parent_missing = [p for p in need_create if not p["parent_exists"]]
        parent_ok = [p for p in need_create if p["parent_exists"]]

        if existing:
            print(f"\n  ✓ 已存在 ({len(existing)} 个):")
            for p in existing:
                size = Path(p["abs_path"]).stat().st_size if p["exists"] else 0
                print(f"    {p['rel_path']}  ({size} bytes, 来自 {p['task_id']})")

        if parent_ok:
            print(f"\n  □ 需新建 ({len(parent_ok)} 个) — 父目录已存在:")
            for p in parent_ok:
                print(f"    {p['rel_path']}  (来自 {p['task_id']})")

        if parent_missing:
            print(f"\n  ⚠ 需新建 ({len(parent_missing)} 个) — 父目录也不存在:")
            for p in parent_missing:
                print(f"    {p['rel_path']}")
                print(f"      ↑ 需先创建父目录: {Path(p['abs_path']).parent}")

        print(f"\n{'=' * 60}")
        print(f"  统计: {len(existing)} 已存在 / {len(need_create)} 需新建")
        if parent_missing:
            print(f"  ⚠ {len(parent_missing)} 个文件需要先创建父目录")
        print(f"\n  注: 缺失的文件/目录将由 PM Agent 在执行过程中自动创建")
        print(f"{'=' * 60}")

        self._log("PATH", f"路径预检完成: {len(existing)} 已存在, {len(need_create)} 需新建")
        # 路径预检仅为信息展示，不阻塞执行
        return True

    # ── 暂停时与 Agent 对话（Task 4） ────────────────────

    def _get_current_failed_task(self) -> TaskNode | None:
        """获取当前第一个失败的任务节点"""
        if not self._resolver:
            return None
        failed = self._resolver.get_failed_tasks()
        if failed:
            return failed[0]
        return None

    def _handle_chat_with_agent(self, task_node: TaskNode, prd_task: dict) -> str:
        """
        展示任务上下文 + QA 问题 → 接收用户文本 → 注入 ## 用户指导 → 重新执行
        """
        tr = self._task_results.get(task_node.task_id)
        qa_report_path = tr.qa_report_path if tr else ""

        print(f"\n{'=' * 60}")
        print(f"  与 Agent 对话 — {task_node.task_id}: {prd_task.get('title', '?')}")
        print(f"  Agent: {task_node.agent}")
        if tr:
            print(f"  已尝试: {tr.debug_attempts + 1} 次")
            print(f"  QA 得分: {tr.qa_score:.2f}")
        print(f"{'=' * 60}")
        print("  请输入你对 Agent 的指导（如：修改方向、具体要求等）")
        print("  [空行] 取消  [q] 退出对话")
        print(f"{'=' * 60}")

        try:
            guidance = input("\n指导: ").strip()
        except (EOFError, KeyboardInterrupt):
            return ""

        if guidance == "q" or not guidance:
            return ""

        # 注入用户指导到 task description
        guided_task = dict(prd_task)
        guided_task["description"] = (
            f"{prd_task['description']}\n\n"
            f"## 用户指导\n{guidance}"
        )

        # 重新执行一次
        self._log("CHAT", f"{task_node.task_id}: 用户指导: {guidance[:100]}")
        return self._execute_single_attempt(task_node, guided_task)

    def _execute_single_attempt(self, task_node: TaskNode, prd_task: dict) -> str:
        """
        从 _execute_task 提取的单次执行逻辑
        构建 crew → kickoff → 日志 → QA → 返回 PASS/FAIL
        """
        experience_text = ""
        if self._config.experience_enabled:
            experience_text = self._experience.read(
                task_node.agent,
                task_description=prd_task.get("description", ""),
            )

        crew = self._factory.build_crew_from_prd_task(
            prd_task=prd_task,
            prd_ref=str(self._project_dir / "prd.yaml"),
            file_manifest_ref=self._manifest_path,
            experience_text=experience_text,
        )

        started = datetime.now()
        result = crew.kickoff()
        finished = datetime.now()

        raw_output = str(result)

        # 更新 task result
        tr = self._task_results.setdefault(
            task_node.task_id,
            TaskResult(task_id=task_node.task_id, agent_name=task_node.agent),
        )
        tr.output = raw_output
        tr.started_at = started.isoformat(timespec="seconds")
        tr.finished_at = finished.isoformat(timespec="seconds")
        tr.debug_attempts += 1

        # QA
        report = self._qa.evaluate(
            task_id=task_node.task_id,
            agent_name=task_node.agent,
            qa_criteria=prd_task.get("qa_criteria", {}),
            deliverables=prd_task.get("deliverables", []),
            project_root=self._factory._project_root,
        )
        tr.qa_score = report.weighted_score

        qa_seq = self._docs.get_qa_log_seq(task_node.task_id)
        self._docs.write_qa_log(task_node.task_id, qa_seq, report.to_yaml())

        self._log("QA_CHECK", f"{task_node.task_id}: {report.summary_line()}")

        if report.verdict == "PASS":
            tr.status = "passed"
            return "PASS"
        return "FAIL"

    def _handle_unexpected_error(self, error: Exception) -> None:
        """处理未预期的运行时异常"""
        import traceback
        tb = traceback.format_exc()
        self._log("ERROR", f"未预期的错误: {type(error).__name__}: {error}")
        self._log("ERROR", f"堆栈跟踪:\n{tb}")
        self._state = ProjectState.PAUSED_ENV

    def _preflight_check_mcps(self) -> bool:
        """
        项目级 MCP 预检 — 在执行前统一测试所有需要用到的 MCP 连接

        收集 PRD 中所有 agent 需要的 MCP 服务，实际建立连接并验证可用性。
        任何 MCP 连接失败都会返回 False 并展示详细错误信息。
        """
        from crewai_workflow.mcp_config import get_agent_mcps

        # 收集所有唯一的 MCP 工厂
        agent_keys = set()
        for task in self._prd.get("tasks", []):
            agent_keys.add(task["agent"])

        if not agent_keys:
            return True  # 无任务，无需预检

        # 收集所有 MCP（按 agent 聚合）
        mcp_by_config: dict = {}  # id(config) -> {"config": mcp, "agents": [agent_key, ...]}
        for agent_key in sorted(agent_keys):
            mcps = get_agent_mcps(agent_key, project_root=self._factory._project_root)
            for mcp in mcps:
                config_id = id(mcp)
                if config_id not in mcp_by_config:
                    mcp_by_config[config_id] = {"config": mcp, "agents": []}
                mcp_by_config[config_id]["agents"].append(agent_key)

        if not mcp_by_config:
            self._log("MCP", "项目不使用 MCP 服务，跳过预检")
            return True

        self._log("MCP", f"开始预检 — 共 {len(agent_keys)} 个 Agent, {len(mcp_by_config)} 个 MCP 服务")

        all_ok = True
        failed_details = []

        for entry in mcp_by_config.values():
            mcp_config = entry["config"]
            agents = entry["agents"]
            mcp_type = type(mcp_config).__name__
            agent_list = ", ".join(agents)

            try:
                self._log("MCP", f"  测试 {mcp_type} (用于: {agent_list})...")
                # 实际测试连接 — 创建客户端 → 连接 → 请求工具列表 → 断开
                result = self._test_mcp_connection(mcp_config)
                if result:
                    self._log("MCP", f"  ✓ {mcp_type} 连接成功 (可用工具数: {result})")
                    self._mcp_registry[id(mcp_config)] = {
                        "config": mcp_config,
                        "agents": agents,
                        "status": "ready",
                    }
                else:
                    raise RuntimeError("MCP 连接成功但工具列表为空")
            except Exception as e:
                all_ok = False
                error_detail = f"  ✗ {mcp_type} (用于 {agent_list}) 失败: {type(e).__name__}: {e}"
                self._log("MCP", error_detail)
                failed_details.append(error_detail)
                self._mcp_registry[id(mcp_config)] = {
                    "config": mcp_config,
                    "agents": agents,
                    "status": "failed",
                    "error": f"{type(e).__name__}: {e}",
                }

        if not all_ok:
            print(f"\n{'=' * 60}")
            print("  MCP 预检失败 — 以下服务不可用：")
            for detail in failed_details:
                print(f"  {detail}")
            print(f"\n  请检查：")
            print(f"    1. 对应软件是否运行中（Blender/Unity/ComfyUI 等）")
            print(f"    2. uvx/npx 工具是否已安装")
            print(f"    3. 端口是否被占用")
            print(f"    4. .env 中 API Key 是否正确配置")
            print(f"{'=' * 60}\n")
            self._log("MCP", "预检未通过")

        return all_ok

    @staticmethod
    def _test_mcp_connection(mcp_config) -> int | None:
        """
        实际测试 MCP 连接。返回可用工具数量，连接失败则抛出异常。
        """
        import asyncio
        from crewai.mcp.client import MCPClient
        from crewai.mcp.config import MCPServerStdio, MCPServerHTTP
        from crewai.mcp.transports.stdio import StdioTransport
        from crewai.mcp.transports.http import HTTPTransport

        async def _connect_and_list():
            # 根据配置类型创建对应的 transport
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

        # 检查是否有运行中的事件循环
        try:
            asyncio.get_running_loop()
            # 已有运行中的循环，用线程池执行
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

    def _transition(self, new_state: ProjectState) -> None:
        self._state = new_state
        self._save_checkpoint()

    def _save_checkpoint(self) -> Path:
        return self._docs.save_checkpoint(
            project_name=self._project_name,
            current_state=self._state.name,
            instruction_path=self._instruction_path,
            task_results={k: v.to_dict() for k, v in self._task_results.items()},
            execution_config={
                "max_debug_loops": self._config.max_debug_loops,
                "pass_threshold": self._config.qa_pass_threshold,
            },
            created_at=self._created_at,
        )

    def _find_prd_task(self, task_id: str) -> dict | None:
        for task in self._prd.get("tasks", []):
            if task["id"] == task_id:
                return task
        return None

    def _update_docs_after_pass(self, task_id: str) -> None:
        tr = self._task_results.get(task_id)
        self._prd = self._docs.update_task_status(
            self._prd,
            task_id,
            "passed",
            qa_score=tr.qa_score if tr else None,
            log_note=f"QA score: {tr.qa_score:.2f}" if tr else "",
        )
        # 同步更新 manifest
        self._docs.update_manifest_task_status(task_id, "passed")

    def _write_experience(self) -> None:
        if not self._config.experience_enabled:
            return
        for tid, tr in self._task_results.items():
            if tr.output:
                prd_task = self._find_prd_task(tid)
                # 从 agent 输出中提取经验总结
                lessons = self._extract_lessons_from_output(tr.output)
                if not lessons:
                    lessons = [f"Status: {tr.status}, QA score: {tr.qa_score:.2f}, debug attempts: {tr.debug_attempts}"]
                self._experience.append(
                    agent_key=tr.agent_name,
                    project_name=self._project_name,
                    task_id=tid,
                    task_title=prd_task.get("title", tid) if prd_task else tid,
                    lessons=lessons,
                    task_description=prd_task.get("description", "") if prd_task else "",
                )

    @staticmethod
    def _extract_lessons_from_output(output: str) -> list[str]:
        """从 agent 输出中提取 ### 经验总结 部分"""
        import re
        patterns = [
            r"###\s*经验总结\s*\n([\s\S]*?)(?:\n###|\Z)",
            r"###\s*经验\s*总结\s*\n([\s\S]*?)(?:\n###|\Z)",
            r"###\s*[Ll]essons?\s*[Ll]earned?\s*\n([\s\S]*?)(?:\n###|\Z)",
        ]
        for pat in patterns:
            m = re.search(pat, output, re.IGNORECASE)
            if m:
                text = m.group(1).strip()
                lines = [l.strip().lstrip("-*•").strip() for l in text.splitlines() if l.strip() and l.strip() not in ("---", "***")]
                return [l for l in lines if l]
        return []

    def _generate_finish_summary(self) -> str:
        lines = [f"Project: {self._project_name}", ""]
        for task in self._prd.get("tasks", []):
            tr = self._task_results.get(task["id"])
            status = tr.status if tr else "?"
            score = f"{tr.qa_score:.2f}" if tr else "N/A"
            lines.append(f"  {task['id']} | {status:8s} | QA {score} | {task['title']}")
        return "\n".join(lines)

    def _setup_signal_handler(self) -> None:
        def handler(signum, frame):
            self._interrupted = True
        try:
            signal.signal(signal.SIGINT, handler)
        except (OSError, ValueError):
            pass

    @staticmethod
    def _derive_project_name(path: str) -> str:
        name = Path(path).stem
        for suffix in ("_instruction", "_task", "_指令"):
            name = name.replace(suffix, "")
        return name

    @staticmethod
    def _log(state: str, message: str) -> None:
        print(format_progress_line(state, message))
