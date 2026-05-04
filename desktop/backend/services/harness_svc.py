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

        # 创建运行上下文 (必须在 _patch_harness 之前加入 _active_runs,
        # 否则 _patch_harness 中的 _get_loop 找不到 ctx, 导致事件无法发布)
        ctx = _RunContext(
            project_id=project_id,
            harness=harness,
            instruction_path=instruction_path,
            state="INIT",
        )
        self._active_runs[project_id] = ctx

        # 钩住 _log 和 _transition (需要 ctx 已在 _active_runs 中)
        self._patch_harness(harness, project_id)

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
            logger.info("[INPUT_PATCH] tid=%s, project_id=%s, prompt=%s",
                        tid, project_id, prompt[:80] if prompt else "")
            if project_id is None:
                logger.warning("[INPUT_PATCH] Not a harness thread, falling through to original input")
                return original(prompt)

            ctx = service._active_runs.get(project_id)
            if ctx is None:
                logger.warning("[INPUT_PATCH] ctx not found for %s", project_id)
                return original(prompt)

            # 通过 EventBus 通知前端需要用户输入
            loop = ctx.loop
            logger.info("[INPUT_PATCH] ctx.loop=%s", loop)
            if loop is None:
                logger.warning("[INPUT_PATCH] ctx.loop is None, falling through to original input")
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
            logger.warning("[_get_loop] No loop found for %s (ctx=%s, ctx.loop=%s)",
                           project_id, ctx is not None, getattr(ctx, 'loop', 'N/A') if ctx else 'no ctx')
            return None

        def patched_log(level: str, message: str, **kwargs: Any) -> None:
            # 调用原始 _log (打印到控制台)
            original_log(level, message, **kwargs)
            # 异步发布事件
            loop = _get_loop()
            if loop:
                try:
                    fut = asyncio.run_coroutine_threadsafe(
                        service._bus.publish("log.entry", {
                            "level": level,
                            "module": "harness",
                            "project_id": project_id,
                            "message": message,
                        }),
                        loop,
                    )
                    fut.result(timeout=3)
                except Exception as e:
                    logger.warning("[patched_log] Failed to publish log event: %s", e)

        def patched_transition(new_state: Any) -> None:
            original_transition(new_state)
            state_name = new_state.name if hasattr(new_state, "name") else str(new_state)
            logger.info("[TRANSITION] %s → %s", project_id, state_name)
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
                try:
                    asyncio.run_coroutine_threadsafe(
                        service._bus.publish("project.state", {
                            "project_id": project_id,
                            "state": state_name,
                        }),
                        loop,
                    ).result(timeout=5)
                    logger.info("[TRANSITION] Published project.state=%s for %s", state_name, project_id)
                except Exception as e:
                    logger.error("[TRANSITION] Failed to publish project.state: %s", e)

                # 当进入 REVIEW 状态时，推送 PRD 数据到前端
                if state_name == "REVIEW" and hasattr(harness, "_prd"):
                    prd = harness._prd
                    dag_layout = service._prd_to_dag_layout(prd)
                    try:
                        asyncio.run_coroutine_threadsafe(
                            service._bus.publish("project.prd_ready", {
                                "project_id": project_id,
                                "prd": prd,
                                "dag_layout": dag_layout,
                            }),
                            loop,
                        ).result(timeout=5)
                        logger.info("[TRANSITION] Published project.prd_ready for %s", project_id)
                    except Exception as e:
                        logger.error("[TRANSITION] Failed to publish prd_ready: %s", e)

                # 更新 DB
                try:
                    asyncio.run_coroutine_threadsafe(
                        service._update_db_state(project_id, state_name),
                        loop,
                    ).result(timeout=5)
                except Exception as e:
                    logger.warning("[TRANSITION] Failed to update DB: %s", e)

        harness._log = patched_log
        harness._transition = patched_transition

        # 保存 event loop 引用到 ctx (在 _run_in_thread 之前设置)
        ctx = self._active_runs.get(project_id)
        if ctx:
            try:
                ctx.loop = asyncio.get_running_loop()
                logger.info("[PATCH_HARNESS] Set ctx.loop=%s for %s", ctx.loop, project_id)
            except RuntimeError:
                logger.error("[PATCH_HARNESS] No running event loop for %s!", project_id)
        else:
            logger.error("[PATCH_HARNESS] ctx not found in _active_runs for %s!", project_id)

    async def get_prd(self, project_id: str) -> dict | None:
        """获取项目的 PRD 数据（用于前端重连时恢复）"""
        ctx = self._active_runs.get(project_id)
        if ctx and hasattr(ctx.harness, "_prd") and ctx.harness._prd:
            prd = ctx.harness._prd
            return {
                "prd": prd,
                "dag_layout": self._prd_to_dag_layout(prd),
            }
        return None

    async def cancel_project(self, project_id: str) -> None:
        """取消项目 — 通过 input 桥接发送 'q' 给 Harness"""
        ctx = self._active_runs.get(project_id)
        if not ctx:
            raise ValueError(f"Project not found: {project_id}")
        ctx.pending_input_response = "q"
        ctx.input_ready.set()

    async def planner_chat(self, project_id: str, message: str) -> dict:
        """与 Planner 对话 — 在 REVIEW 状态下发送反馈重新生成 PRD"""
        ctx = self._active_runs.get(project_id)
        if not ctx:
            raise ValueError(f"Project not found: {project_id}")
        if ctx.state != "REVIEW":
            return {"status": "error", "message": f"项目不在 REVIEW 状态 (当前: {ctx.state})"}

        # 发送 'r' + 换行 + feedback 给 input() 桥接
        # harness._handle_review 中: 非 c/q 的选择会触发 input("请输入修改意见: ")
        # 我们需要先回复第一个 input (选择), 然后回复第二个 input (反馈)
        # 但由于 input() 是串行的，我们用 respond_to_input 发送 'r'
        # 然后等待下一个 input 请求，再发送实际反馈
        # 简化方案：直接发送 'r' 然后快速跟上反馈
        ctx.pending_input_response = "r"
        ctx.input_ready.set()

        # 等待 harness 处理第一个 input 并发出第二个 input 请求
        await asyncio.sleep(0.5)

        # 发送实际反馈
        ctx.input_ready.clear()
        ctx.pending_input_response = message
        ctx.input_ready.set()

        return {"status": "ok", "message": "反馈已提交，Planner 正在重新生成..."}

    @staticmethod
    def _prd_to_dag_layout(prd: dict) -> dict:
        """将 PRD 转换为前端 DAGLayout 格式"""
        tasks = prd.get("tasks", [])
        nodes = []
        edges = []
        # 构建依赖图来计算层级
        dep_map: dict[str, list[str]] = {}
        for task in tasks:
            tid = task.get("id", "")
            deps = task.get("dependencies", [])
            dep_map[tid] = deps
            for dep in deps:
                edges.append({"from": dep, "to": tid})

        # 拓扑排序计算层级
        layers: dict[str, int] = {}
        def get_layer(tid: str, visited: set | None = None) -> int:
            if tid in layers:
                return layers[tid]
            if visited is None:
                visited = set()
            if tid in visited:
                return 0  # 循环依赖保护
            visited.add(tid)
            deps = dep_map.get(tid, [])
            if not deps:
                layers[tid] = 0
                return 0
            max_dep = max(get_layer(d, visited) for d in deps)
            layers[tid] = max_dep + 1
            return layers[tid]

        for task in tasks:
            get_layer(task.get("id", ""))

        for task in tasks:
            tid = task.get("id", "")
            nodes.append({
                "id": tid,
                "title": task.get("title", tid),
                "agent": task.get("agent", ""),
                "status": task.get("status", "pending"),
                "layer": layers.get(tid, 0),
                "description": task.get("description", ""),
                "deliverables": task.get("deliverables", []),
                "constraints": task.get("constraints", []),
            })

        # 按层级分组
        layer_groups: dict[int, list[str]] = {}
        for node in nodes:
            layer = node["layer"]
            if layer not in layer_groups:
                layer_groups[layer] = []
            layer_groups[layer].append(node["id"])

        groups = []
        for layer_idx in sorted(layer_groups.keys()):
            tids = layer_groups[layer_idx]
            groups.append({
                "layer": layer_idx,
                "task_ids": tids,
                "concurrent": len(tids) > 1,
            })

        return {
            "nodes": nodes,
            "edges": edges,
            "groups": groups,
        }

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
