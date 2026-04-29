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
    ):
        self._config = load_execution_config(config_path)
        self._instruction_path = instruction_path
        self._project_name = project_name or self._derive_project_name(instruction_path)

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
        self._factory = CrewFactory()

        # 状态
        self._state = ProjectState.INIT
        self._prd: dict = {}
        self._resolver: DependencyResolver | None = None
        self._task_results: dict[str, TaskResult] = {}
        self._interrupted = False
        self._created_at = datetime.now().isoformat(timespec="seconds")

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
        harness._interrupted = False
        harness._created_at = checkpoint.get("created_at", "")

        # 恢复 PRD 和任务状态
        harness._prd = harness._docs.load_prd()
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
        print("  [r] 修复后重试  [q] 中断保存")
        print("=" * 60)

        choice = input("\n请选择: ").strip().lower()
        if choice == "r":
            self._log("RESUME", "用户选择重试")
            return ProjectState.EXECUTING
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
        print("  [f] 手动修复后继续  [s] 跳过失败任务  [q] 中断保存")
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
                    experience_text=experience_text,
                )

                started = datetime.now()
                result = crew.kickoff()
                finished = datetime.now()

                raw_output = str(result)

            except Exception as e:
                cat = self._exception_handler.classify(e)
                if self._exception_handler.should_retry(cat):
                    self._log("ERROR", self._exception_handler.format_user_hint(cat, e))
                    return "ENV_ERROR"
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
            self._docs.write_task_log(task_node.task_id, task_node.agent, seq, log_content)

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

    def _write_experience(self) -> None:
        if not self._config.experience_enabled:
            return
        for tid, tr in self._task_results.items():
            if tr.status == "passed" and tr.output:
                prd_task = self._find_prd_task(tid)
                self._experience.append(
                    agent_key=tr.agent_name,
                    project_name=self._project_name,
                    task_id=tid,
                    task_title=prd_task.get("title", tid) if prd_task else tid,
                    lessons=[f"QA score: {tr.qa_score:.2f}, debug attempts: {tr.debug_attempts}"],
                    task_description=prd_task.get("description", "") if prd_task else "",
                )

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
