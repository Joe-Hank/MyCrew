"""
Harness 服务 — 核心调度引擎

职责:
  - 管理项目运行生命周期 (start → plan → confirm → execute → done)
  - 包装 crewai_workflow.harness.Harness, 在后台线程中运行
  - 猴子补丁 builtins.input → WebInteraction 桥接
  - 猴子补丁 Harness._log / _transition → EventBus 事件发布
  - 通过 EventBus 发布: project.state, task.progress, task.stalled 事件

策略:
  Harness.run() 是同步阻塞的, 内部直接调用 input().
  我们不修改 crewai_workflow 源码, 而是:
    1. 在 asyncio.to_thread() 中运行 Harness.run()
    2. 用 threading-local 的 input() 替换桥接到 WebInteraction
    3. 钩住 Harness 实例的 _log / _transition 方法发布事件
"""
from __future__ import annotations

import asyncio
import builtins
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from db import Database
    from event_bus import EventBus
    from interaction import WebInteraction
    from services.task_svc import TaskService
    from services.log_svc import LogService

logger = logging.getLogger(__name__)


class HarnessService:
    def __init__(
        self,
        event_bus: EventBus,
        interaction: WebInteraction,
        db: Database,
        task_svc: TaskService,
        log_svc: LogService,
    ):
        self._bus = event_bus
        self._interaction = interaction
        self._db = db
        self._task_svc = task_svc
        self._log_svc = log_svc

        # project_id → run context
        self._active_runs: dict[str, _RunContext] = {}
        # 用于 input() 桥接的线程标识
        self._harness_threads: dict[int, str] = {}  # thread_id → project_id
        # 保存原始 input
        self._original_input = builtins.input
        # 安装全局 input 补丁
        self._install_input_patch()

    # ── 公开接口 ──────────────────────────────────────

    async def start_project(self, instruction_path: str) -> str:
        """启动新项目, 返回 project_id"""
        # 延迟导入 (通过 sys.path 引用)
        from crewai_workflow.harness import Harness

        # 生成 project_id
        inst_name = Path(instruction_path).stem
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        project_id = f"{inst_name}_{timestamp}"

        # 创建 Harness 实例
        harness = Harness(
            instruction_path=instruction_path,
            project_name=inst_name,
        )

        # 钩住 _log 和 _transition
        self._patch_harness(harness, project_id)

        # 创建运行上下文
        ctx = _RunContext(
            project_id=project_id,
            harness=harness,
            instruction_path=instruction_path,
            state="INIT",
        )
        self._active_runs[project_id] = ctx

        # 持久化到 DB
        await self._db.conn.execute(
            """INSERT INTO project_runs (id, instruction_file, project_name, state)
               VALUES (?, ?, ?, ?)""",
            (project_id, instruction_path, inst_name, "INIT"),
        )
        await self._db.conn.commit()

        # 发布事件
        await self._bus.publish("project.state", {
            "project_id": project_id,
            "state": "INIT",
            "instruction_file": instruction_path,
        })

        # 在后台线程中运行 Harness.run()
        ctx.task = asyncio.create_task(self._run_in_thread(ctx))

        logger.info("Project started: %s", project_id)
        return project_id

    async def confirm_plan(self, project_id: str) -> None:
        """确认 PRD — 通过 input 桥接发送 'c' 给 Harness"""
        ctx = self._active_runs.get(project_id)
        if not ctx:
            raise ValueError(f"Project not found: {project_id}")
        # Harness 在 REVIEW 状态等待 input(), 我们通过 pending_input 回复
        ctx.pending_input_response = "c"
        ctx.input_ready.set()

    async def pause_project(self, project_id: str) -> None:
        """暂停项目 — 设置 interrupted 标志"""
        ctx = self._active_runs.get(project_id)
        if not ctx:
            raise ValueError(f"Project not found: {project_id}")
        ctx.harness._interrupted = True
        await self._bus.publish("project.state", {
            "project_id": project_id,
            "state": "SHUTTING",
        })

    async def get_project_state(self, project_id: str) -> dict:
        """获取项目当前状态"""
        ctx = self._active_runs.get(project_id)
        if ctx:
            return {
                "project_id": project_id,
                "state": ctx.state,
                "instruction_file": ctx.instruction_path,
            }
        # 从 DB 查询历史项目
        cursor = await self._db.conn.execute(
            "SELECT id, instruction_file, project_name, state, task_total, task_completed, "
            "started_at, finished_at, output_dir FROM project_runs WHERE id = ?",
            (project_id,),
        )
        row = await cursor.fetchone()
        if row:
            return {
                "project_id": row[0],
                "instruction_file": row[1],
                "name": row[2],
                "state": row[3],
                "task_total": row[4],
                "task_completed": row[5],
                "started_at": row[6],
                "finished_at": row[7],
                "output_dir": row[8],
            }
        raise ValueError(f"Project not found: {project_id}")

    async def list_projects(self) -> list[dict]:
        """列出所有项目 (活跃 + 历史)"""
        cursor = await self._db.conn.execute(
            "SELECT id, instruction_file, project_name, state, task_total, task_completed, "
            "started_at, finished_at, output_dir FROM project_runs ORDER BY started_at DESC"
        )
        rows = await cursor.fetchall()
        return [
            {
                "id": r[0],
                "instruction_file": r[1],
                "name": r[2],
                "state": r[3],
                "task_total": r[4],
                "task_completed": r[5],
                "started_at": r[6],
                "finished_at": r[7],
                "output_dir": r[8],
            }
            for r in rows
        ]

    async def respond_to_input(self, project_id: str, response: str) -> None:
        """前端回传用户输入 (用于 REVIEW/PAUSED 状态的 input() 桥接)"""
        ctx = self._active_runs.get(project_id)
        if not ctx:
            raise ValueError(f"Project not found: {project_id}")
        ctx.pending_input_response = response
        ctx.input_ready.set()

    # ── 内部实现 ──────────────────────────────────────

    async def _run_in_thread(self, ctx: _RunContext) -> None:
        """在后台线程中运行 Harness.run(), 完成后更新 DB"""
        loop = asyncio.get_running_loop()
        thread_id_holder: list[int] = []

        def _run():
            # 记录线程 ID, 用于 input() 桥接
            tid = threading.current_thread().ident or 0
            thread_id_holder.append(tid)
            self._harness_threads[tid] = ctx.project_id
            try:
                return ctx.harness.run()
            finally:
                self._harness_threads.pop(tid, None)

        try:
            result = await asyncio.to_thread(_run)
            ctx.state = result.get("state", "COMPLETE")
            ctx.result = result

            # 更新 DB
            await self._db.conn.execute(
                """UPDATE project_runs SET state = ?, finished_at = ?,
                   output_dir = ? WHERE id = ?""",
                (ctx.state, datetime.now().isoformat(), result.get("project_dir"), ctx.project_id),
            )
            await self._db.conn.commit()

            await self._bus.publish("project.state", {
                "project_id": ctx.project_id,
                "state": ctx.state,
                "result": result,
            })
            logger.info("Project finished: %s → %s", ctx.project_id, ctx.state)

        except Exception as e:
            ctx.state = "ERROR"
            logger.exception("Harness run failed for %s", ctx.project_id)
            await self._db.conn.execute(
                "UPDATE project_runs SET state = 'ERROR', finished_at = ? WHERE id = ?",
                (datetime.now().isoformat(), ctx.project_id),
            )
            await self._db.conn.commit()
            await self._bus.publish("project.state", {
                "project_id": ctx.project_id,
                "state": "ERROR",
                "error": str(e),
            })

    def _install_input_patch(self) -> None:
        """全局替换 builtins.input — 仅在 Harness 线程中拦截"""
        original = self._original_input
        service = self

        def _patched_input(prompt: str = "") -> str:
            tid = threading.current_thread().ident or 0
            project_id = service._harness_threads.get(tid)
            if project_id is None:
                # 非 Harness 线程, 使用原始 input
                return original(prompt)

            ctx = service._active_runs.get(project_id)
            if ctx is None:
                return original(prompt)

            # 通过 EventBus 通知前端需要用户输入
            loop = ctx.loop
            if loop is None:
                return original(prompt)

            # 发布 user_input_required 事件
            request_id = f"{project_id}:input:{uuid.uuid4().hex[:8]}"
            asyncio.run_coroutine_threadsafe(
                service._bus.publish("task.user_input_required", {
                    "request_id": request_id,
                    "project_id": project_id,
                    "prompt": prompt,
                    "input_type": "text",
                    "options": [],
                }),
                loop,
            ).result(timeout=5)

            # 等待前端回传
            ctx.input_ready.clear()
            ctx.input_ready.wait(timeout=600)  # 最多等 10 分钟
            response = ctx.pending_input_response or ""
            ctx.pending_input_response = None
            return response

        builtins.input = _patched_input

    def _patch_harness(self, harness: Any, project_id: str) -> None:
        """钩住 Harness 实例的 _log 和 _transition 方法"""
        original_log = harness._log
        original_transition = harness._transition
        service = self
        loop_holder: list[asyncio.AbstractEventLoop] = []

        def _get_loop() -> asyncio.AbstractEventLoop | None:
            if loop_holder:
                return loop_holder[0]
            ctx = service._active_runs.get(project_id)
            if ctx and ctx.loop:
                loop_holder.append(ctx.loop)
                return ctx.loop
            return None

        def patched_log(level: str, message: str, **kwargs: Any) -> None:
            # 调用原始 _log (打印到控制台)
            original_log(level, message, **kwargs)
            # 异步发布事件
            loop = _get_loop()
            if loop:
                asyncio.run_coroutine_threadsafe(
                    service._bus.publish("log.entry", {
                        "level": level,
                        "module": "harness",
                        "project_id": project_id,
                        "message": message,
                    }),
                    loop,
                )

        def patched_transition(new_state: Any) -> None:
            original_transition(new_state)
            state_name = new_state.name if hasattr(new_state, "name") else str(new_state)
            ctx = service._active_runs.get(project_id)
            if ctx:
                ctx.state = state_name

            # 注册 PRD 任务到 TaskService (REVIEW → EXECUTING 时)
            if state_name == "EXECUTING" and hasattr(harness, "_prd"):
                prd_tasks = harness._prd.get("tasks", [])
                if prd_tasks:
                    service._task_svc.register_project_tasks(project_id, prd_tasks)

            loop = _get_loop()
            if loop:
                asyncio.run_coroutine_threadsafe(
                    service._bus.publish("project.state", {
                        "project_id": project_id,
                        "state": state_name,
                    }),
                    loop,
                )
                # 更新 DB
                asyncio.run_coroutine_threadsafe(
                    service._update_db_state(project_id, state_name),
                    loop,
                )

        harness._log = patched_log
        harness._transition = patched_transition

        # 保存 event loop 引用到 ctx (在 _run_in_thread 之前设置)
        ctx = self._active_runs.get(project_id)
        if ctx:
            try:
                ctx.loop = asyncio.get_running_loop()
            except RuntimeError:
                pass

    async def _update_db_state(self, project_id: str, state: str) -> None:
        """更新 DB 中的项目状态"""
        try:
            await self._db.conn.execute(
                "UPDATE project_runs SET state = ? WHERE id = ?",
                (state, project_id),
            )
            await self._db.conn.commit()
        except Exception:
            logger.exception("Failed to update DB state for %s", project_id)


class _RunContext:
    """单个项目运行的上下文"""

    def __init__(
        self,
        project_id: str,
        harness: Any,
        instruction_path: str,
        state: str = "INIT",
    ):
        self.project_id = project_id
        self.harness = harness
        self.instruction_path = instruction_path
        self.state = state
        self.result: dict | None = None
        self.task: asyncio.Task | None = None
        self.loop: asyncio.AbstractEventLoop | None = None

        # input() 桥接
        self.input_ready = threading.Event()
        self.pending_input_response: str | None = None
