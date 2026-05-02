"""
DocManager — PRD 和项目文档 CRUD
===================================
管理 PRD 状态更新、检查点保存/加载、日志归档。
所有文件操作集中在此模块，其他模块通过 DocManager 读写。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml


class DocManager:
    """
    文档管理器

    管理三类文档：
    1. PRD (prd.yaml) — 任务状态标记
    2. Project State (project_state.yaml) — 断点续传检查点
    3. Logs — 执行日志、QA 报告、完成/中断摘要
    """

    def __init__(self, project_dir: Path):
        self._project_dir = project_dir
        self._project_dir.mkdir(parents=True, exist_ok=True)

    @property
    def project_dir(self) -> Path:
        return self._project_dir

    # ── PRD 操作 ────────────────────────────────────────

    def save_prd(self, prd: dict) -> Path:
        """保存 PRD 到项目目录"""
        path = self._project_dir / "prd.yaml"
        self._write_yaml(path, prd)
        return path

    def load_prd(self) -> dict:
        """加载 PRD"""
        path = self._project_dir / "prd.yaml"
        if not path.exists():
            raise FileNotFoundError(f"PRD 不存在: {path}")
        return self._read_yaml(path)

    def update_task_status(
        self,
        prd: dict,
        task_id: str,
        status: str,
        qa_score: float | None = None,
        log_note: str = "",
    ) -> dict:
        """更新 PRD 中指定任务的状态，追加 changelog"""
        for task in prd.get("tasks", []):
            if task.get("id") == task_id:
                task["status"] = status
                if qa_score is not None:
                    task["qa_score"] = round(qa_score, 4)
                break

        changelog = prd.setdefault("metadata", {}).setdefault("changelog", [])
        changelog.append({
            "revision": len(changelog) + 1,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "action": f"task_{status}",
            "note": f"{task_id}: {log_note}" if log_note else task_id,
        })

        self.save_prd(prd)
        return prd

    # ── file_manifest.yaml 操作 ─────────────────────────

    def save_manifest(self, manifest: dict) -> Path:
        """保存 file_manifest.yaml 到项目目录"""
        path = self._project_dir / "file_manifest.yaml"
        self._write_yaml(path, manifest)
        return path

    def load_manifest(self) -> dict:
        """加载 file_manifest.yaml"""
        path = self._project_dir / "file_manifest.yaml"
        if not path.exists():
            return {}
        return self._read_yaml(path)

    def update_manifest_task_status(self, task_id: str, status: str) -> None:
        """更新 manifest 中指定任务的 status"""
        manifest = self.load_manifest()
        if not manifest:
            return
        for tid, task_info in manifest.get("tasks", {}).items():
            if tid == task_id:
                task_info["status"] = status
                break
        self.save_manifest(manifest)

    # ── 检查点操作 ──────────────────────────────────────

    def save_checkpoint(
        self,
        project_name: str,
        current_state: str,
        instruction_path: str,
        task_results: dict[str, dict],
        execution_config: dict,
        created_at: str | None = None,
    ) -> Path:
        """保存项目状态检查点"""
        path = self._project_dir / "project_state.yaml"
        checkpoint = {
            "harness_version": "1.0",
            "project_name": project_name,
            "created_at": created_at or datetime.now().isoformat(timespec="seconds"),
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "current_state": current_state,
            "instruction_path": instruction_path,
            "prd_path": str(self._project_dir / "prd.yaml"),
            "task_results": task_results,
            "execution_config": execution_config,
        }
        self._write_yaml(path, checkpoint)
        return path

    def load_checkpoint(self) -> dict:
        """加载项目状态检查点"""
        path = self._project_dir / "project_state.yaml"
        if not path.exists():
            raise FileNotFoundError(f"检查点不存在: {path}")
        return self._read_yaml(path)

    # ── 日志操作 ────────────────────────────────────────

    def write_task_log(
        self,
        task_id: str,
        agent_name: str,
        seq: int,
        content: str,
        raw_output: str = "",
    ) -> Path:
        """写入任务执行日志，同时保存原始输出到 _raw 文件"""
        filename = f"{task_id}_{agent_name}_{seq}.log"
        path = self._project_dir / filename
        path.write_text(content, encoding="utf-8")

        if raw_output:
            raw_path = self._project_dir / f"{task_id}_{agent_name}_{seq}_raw.log"
            raw_path.write_text(raw_output, encoding="utf-8")

        return path

    def write_qa_log(
        self,
        task_id: str,
        seq: int,
        content: str,
    ) -> Path:
        """写入 QA 报告日志"""
        filename = f"qa_{task_id}_{seq}.log"
        path = self._project_dir / filename
        path.write_text(content, encoding="utf-8")
        return path

    def write_finish_log(self, summary: str) -> Path:
        """写入完成总结日志"""
        path = self._project_dir / "finish.log"
        header = (
            f"═══ Project Finish Log ═══════════════════════════════\n"
            f"Completed : {datetime.now().isoformat(timespec='seconds')}\n"
            f"═════════════════════════════════════════════════════\n\n"
        )
        path.write_text(header + summary, encoding="utf-8")
        return path

    def write_shutting_log(
        self,
        completed_tasks: list[dict],
        pending_tasks: list[dict],
        reason: str = "",
        resume_hint: str = "",
    ) -> Path:
        """写入中断摘要日志"""
        path = self._project_dir / "shutting.log"

        lines = [
            "═══ Project Shutting Log ═════════════════════════════",
            f"Interrupted : {datetime.now().isoformat(timespec='seconds')}",
            f"Reason      : {reason}",
            "═════════════════════════════════════════════════════",
            "",
            "[COMPLETED TASKS]",
        ]
        for t in completed_tasks:
            lines.append(f"  ✓ {t.get('id', '?')} — {t.get('title', '?')}")

        lines.append("")
        lines.append("[PENDING TASKS]")
        for t in pending_tasks:
            lines.append(f"  ○ {t.get('id', '?')} — {t.get('title', '?')}")

        if resume_hint:
            lines.extend(["", "[RESUME]", f"  {resume_hint}"])

        lines.append("")
        lines.append("═════════════════════════════════════════════════════")

        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def get_task_log_seq(self, task_id: str, agent_name: str) -> int:
        """获取下一个可用的日志序号"""
        seq = 1
        while (self._project_dir / f"{task_id}_{agent_name}_{seq}.log").exists():
            seq += 1
        return seq

    def get_qa_log_seq(self, task_id: str) -> int:
        """获取下一个可用的 QA 日志序号"""
        seq = 1
        while (self._project_dir / f"qa_{task_id}_{seq}.log").exists():
            seq += 1
        return seq

    # ── 指令归档 ────────────────────────────────────────

    def archive_instruction(
        self,
        instruction_path: str,
        project_name: str,
        timestamp: str,
    ) -> Path:
        """归档原始指令到 config/tasks/{timestamp}_{project_name}/"""
        config_tasks = Path(__file__).parent.parent / "config" / "tasks"
        archive_dir = config_tasks / f"{timestamp}_{project_name}"
        archive_dir.mkdir(parents=True, exist_ok=True)

        src = Path(instruction_path)
        if src.exists():
            dst = archive_dir / "instruction.yaml"
            dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

        return archive_dir

    # ── 内部方法 ────────────────────────────────────────

    @staticmethod
    def _write_yaml(path: Path, data: dict) -> None:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(
                data,
                f,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )

    @staticmethod
    def _read_yaml(path: Path) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
