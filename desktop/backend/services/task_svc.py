"""
任务调度服务

职责:
  - 解析 Planner 输出的 PRD, 构建 DAG 依赖图
  - 将无依赖任务分组为并发组 (拓扑排序分层)
  - 跟踪每个任务的状态和进度
  - 检测卡顿任务 (超时 / 无输出), 发布 task.stalled 事件
  - 提供 respond_to_input / chat_with_agent 桥接
"""
from __future__ import annotations

import logging
from collections import defaultdict, deque
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from db import Database
    from event_bus import EventBus
    from interaction import WebInteraction

logger = logging.getLogger(__name__)


class TaskService:
    def __init__(self, event_bus: EventBus, db: Database, interaction: WebInteraction):
        self._bus = event_bus
        self._db = db
        self._interaction = interaction
        # project_id → {task_id → task_info}
        self._project_tasks: dict[str, dict[str, dict]] = {}
        # project_id → DAG layout cache
        self._dag_cache: dict[str, dict] = {}

    def register_project_tasks(self, project_id: str, prd_tasks: list[dict]) -> None:
        """从 PRD 注册任务列表, 构建 DAG"""
        tasks: dict[str, dict] = {}
        for t in prd_tasks:
            tid = t["id"]
            tasks[tid] = {
                "id": tid,
                "title": t.get("title", ""),
                "agent": t.get("agent", ""),
                "dependencies": t.get("dependencies", []),
                "deliverables": t.get("deliverables", []),
                "status": "pending",
                "output_preview": None,
                "qa_score": None,
            }
        self._project_tasks[project_id] = tasks
        self._dag_cache[project_id] = self._build_dag_layout(tasks)
        logger.info("Registered %d tasks for project %s", len(tasks), project_id)

    def update_task_status(
        self,
        project_id: str,
        task_id: str,
        status: str,
        output_preview: str | None = None,
        qa_score: float | None = None,
    ) -> None:
        """更新任务状态 (由 HarnessService 回调)"""
        tasks = self._project_tasks.get(project_id, {})
        if task_id in tasks:
            tasks[task_id]["status"] = status
            if output_preview is not None:
                tasks[task_id]["output_preview"] = output_preview
            if qa_score is not None:
                tasks[task_id]["qa_score"] = qa_score

    async def get_tasks(self, project_id: str) -> list[dict]:
        """获取项目的所有任务"""
        tasks = self._project_tasks.get(project_id, {})
        return list(tasks.values())

    async def get_dag_layout(self, project_id: str) -> dict:
        """获取 DAG 布局 (nodes + edges + groups)"""
        if project_id in self._dag_cache:
            return self._dag_cache[project_id]
        return {"nodes": [], "edges": [], "groups": []}

    async def get_progress(self, project_id: str) -> dict:
        """获取项目进度 {completed, total, by_status}"""
        tasks = self._project_tasks.get(project_id, {})
        total = len(tasks)
        by_status: dict[str, int] = defaultdict(int)
        for t in tasks.values():
            by_status[t["status"]] += 1

        completed = by_status.get("passed", 0) + by_status.get("skipped", 0)
        return {
            "completed": completed,
            "total": total,
            "by_status": dict(by_status),
        }

    async def respond_to_input(self, request_id: str, response: str) -> None:
        """回传用户交互响应 → WebInteraction.resolve"""
        self._interaction.resolve(request_id, response)

    async def chat_with_agent(self, task_id: str, message: str) -> str:
        """与 Agent 对话 — 通过 EventBus 发布, HarnessService 处理"""
        # 发布事件, HarnessService 监听并处理
        await self._bus.publish("task.agent_chat_request", {
            "task_id": task_id,
            "message": message,
        })
        # 实际对话由 HarnessService 中的 _handle_chat_with_agent 处理
        # 这里返回确认, 实际响应通过 WS 推送
        return "Chat request sent"

    @staticmethod
    def _build_dag_layout(tasks: dict[str, dict]) -> dict:
        """拓扑排序分层, 生成 DAG 布局"""
        nodes: list[dict] = []
        edges: list[dict] = []
        groups: list[dict] = []

        # 构建邻接表和入度
        in_degree: dict[str, int] = {}
        adj: dict[str, list[str]] = defaultdict(list)
        for tid, t in tasks.items():
            in_degree[tid] = len(t["dependencies"])
            for dep in t["dependencies"]:
                adj[dep].append(tid)

        # BFS 拓扑排序分层
        queue: deque[str] = deque()
        for tid, deg in in_degree.items():
            if deg == 0:
                queue.append(tid)

        layer = 0
        while queue:
            layer_size = len(queue)
            group_ids: list[str] = []
            for _ in range(layer_size):
                tid = queue.popleft()
                group_ids.append(tid)
                t = tasks[tid]
                nodes.append({
                    "id": tid,
                    "title": t["title"],
                    "agent": t["agent"],
                    "status": t["status"],
                    "layer": layer,
                })
                for dep in t["dependencies"]:
                    edges.append({"from": dep, "to": tid})
                for child in adj[tid]:
                    in_degree[child] -= 1
                    if in_degree[child] == 0:
                        queue.append(child)

            groups.append({
                "layer": layer,
                "task_ids": group_ids,
                "concurrent": len(group_ids) > 1,
            })
            layer += 1

        return {"nodes": nodes, "edges": edges, "groups": groups}
