"""
Scheduler — DAG 拓扑排序 + 串行调度 + 异常处理
================================================
从 PRD task list 构建 DAG，按拓扑序串行执行。
包含异常分类和重试策略。
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any


# ═══════════════════════════════════════════════════════════════
# DAG 节点
# ═══════════════════════════════════════════════════════════════

@dataclass
class TaskNode:
    """DAG 中的任务节点"""
    task_id: str
    title: str
    agent: str
    crew: str
    dependencies: list[str]
    priority: int
    status: str = "pending"

    @classmethod
    def from_prd_task(cls, task: dict) -> TaskNode:
        return cls(
            task_id=task["id"],
            title=task["title"],
            agent=task["agent"],
            crew=task.get("crew", ""),
            dependencies=task.get("dependencies", []),
            priority=task.get("priority", 999),
            status=task.get("status", "pending"),
        )


# ═══════════════════════════════════════════════════════════════
# DAG 解析器
# ═══════════════════════════════════════════════════════════════

class DependencyResolver:
    """
    DAG 解析器 — Kahn's Algorithm

    核心方法：
    - get_next_task():  返回下一个可执行的任务（入度=0，按 priority 排序）
    - mark_done():      标记任务完成，更新后继节点入度
    - mark_failed():    标记任务失败
    - is_complete():    所有任务是否完成
    """

    def __init__(self, tasks: list[dict]):
        self._nodes: dict[str, TaskNode] = {}
        self._adjacency: dict[str, list[str]] = defaultdict(list)
        self._in_degree: dict[str, int] = {}

        for task in tasks:
            node = TaskNode.from_prd_task(task)
            self._nodes[node.task_id] = node
            self._in_degree[node.task_id] = 0

        for node in self._nodes.values():
            valid_deps = [d for d in node.dependencies if d in self._nodes]
            node.dependencies = valid_deps
            for dep in valid_deps:
                self._adjacency[dep].append(node.task_id)
                self._in_degree[node.task_id] += 1

    def has_cycle(self) -> bool:
        """检测 DAG 中是否存在环"""
        in_deg = dict(self._in_degree)
        queue = deque(tid for tid, deg in in_deg.items() if deg == 0)
        visited = 0

        while queue:
            tid = queue.popleft()
            visited += 1
            for succ in self._adjacency[tid]:
                in_deg[succ] -= 1
                if in_deg[succ] == 0:
                    queue.append(succ)

        return visited < len(self._nodes)

    def get_next_task(self) -> TaskNode | None:
        """返回下一个可执行的任务（入度=0 且 status=pending），按 priority 排序"""
        candidates = [
            self._nodes[tid]
            for tid, deg in self._in_degree.items()
            if deg == 0
            and self._nodes[tid].status == "pending"
        ]
        if not candidates:
            return None

        candidates.sort(key=lambda n: n.priority)
        return candidates[0]

    def mark_done(self, task_id: str) -> None:
        """标记任务完成，更新后继节点入度"""
        if task_id not in self._nodes:
            return
        self._nodes[task_id].status = "passed"
        for succ in self._adjacency[task_id]:
            self._in_degree[succ] = max(0, self._in_degree[succ] - 1)

    def mark_failed(self, task_id: str) -> None:
        """标记任务失败"""
        if task_id in self._nodes:
            self._nodes[task_id].status = "failed"

    def mark_skipped(self, task_id: str) -> None:
        """标记任务跳过，同时释放后继依赖"""
        if task_id not in self._nodes:
            return
        self._nodes[task_id].status = "skipped"
        for succ in self._adjacency[task_id]:
            self._in_degree[succ] = max(0, self._in_degree[succ] - 1)

    def is_complete(self) -> bool:
        """所有任务是否都已完成/失败/跳过（无 pending）"""
        return all(
            n.status in ("passed", "failed", "skipped")
            for n in self._nodes.values()
        )

    def get_node(self, task_id: str) -> TaskNode | None:
        return self._nodes.get(task_id)

    def get_all_nodes(self) -> list[TaskNode]:
        return list(self._nodes.values())

    def get_execution_order(self) -> list[str]:
        """返回完整的拓扑排序执行顺序（用于预览）"""
        in_deg = dict(self._in_degree)
        order: list[str] = []
        heap: list[tuple[int, str]] = []

        for tid, deg in in_deg.items():
            if deg == 0:
                heap.append((self._nodes[tid].priority, tid))
        heap.sort()

        while heap:
            _, tid = heap.pop(0)
            order.append(tid)
            for succ in self._adjacency[tid]:
                in_deg[succ] -= 1
                if in_deg[succ] == 0:
                    heap.append((self._nodes[succ].priority, succ))
                    heap.sort()

        return order

    def get_completed_tasks(self) -> list[TaskNode]:
        return [n for n in self._nodes.values() if n.status == "passed"]

    def get_pending_tasks(self) -> list[TaskNode]:
        return [n for n in self._nodes.values() if n.status == "pending"]

    def get_failed_tasks(self) -> list[TaskNode]:
        return [n for n in self._nodes.values() if n.status == "failed"]

    def summary(self) -> dict[str, int]:
        """返回各状态的任务计数"""
        counts: dict[str, int] = defaultdict(int)
        for node in self._nodes.values():
            counts[node.status] += 1
        return dict(counts)


# ═══════════════════════════════════════════════════════════════
# 异常分类与处理
# ═══════════════════════════════════════════════════════════════

class ErrorCategory(Enum):
    """异常分类"""
    ENV_MCP_UNAVAILABLE = "mcp_unavailable"
    ENV_API_AUTH = "api_auth_failure"
    ENV_PATH_MISSING = "path_not_found"
    LOGIC_CREW_FAILURE = "crew_execution_error"
    LOGIC_LLM_BAD_REQUEST = "llm_bad_request"
    PERMISSION_DENIED = "permission_denied"
    UNKNOWN = "unknown"


# 用于异常消息匹配的关键词（顺序即优先级，靠前的先匹配）
_ERROR_PATTERNS: list[tuple[list[str], ErrorCategory]] = [
    (["function.arguments", "invalid_parameter", "must be in json format",
      "failed to parse tool arguments"],
     ErrorCategory.LOGIC_LLM_BAD_REQUEST),
    (["mcp", "connection", "timeout", "refused", "unavailable"],
     ErrorCategory.ENV_MCP_UNAVAILABLE),
    (["api_key", "apikey", "unauthorized", "401", "authentication", "auth"],
     ErrorCategory.ENV_API_AUTH),
    (["not found", "no such file", "path", "filenotfound", "does not exist"],
     ErrorCategory.ENV_PATH_MISSING),
    (["permission", "denied", "forbidden", "403", "access"],
     ErrorCategory.PERMISSION_DENIED),
]


class ExceptionHandler:
    """
    异常处理器

    分类策略：
    - ENV_* → PAUSED_ENV，提示用户修复后重试
    - LOGIC_* → 交给 debug 循环
    - PERMISSION_DENIED → PAUSED_MANUAL
    - UNKNOWN → PAUSED_ENV + 完整堆栈
    """

    def classify(self, exception: Exception) -> ErrorCategory:
        """根据 exception 类型和消息分类"""
        msg = str(exception).lower()
        exc_type = type(exception).__name__.lower()
        combined = f"{exc_type} {msg}"

        for keywords, category in _ERROR_PATTERNS:
            if any(kw in combined for kw in keywords):
                return category

        return ErrorCategory.UNKNOWN

    def should_retry(self, category: ErrorCategory) -> bool:
        """判断该类异常是否应该让用户决定重试"""
        return category in (
            ErrorCategory.ENV_MCP_UNAVAILABLE,
            ErrorCategory.ENV_API_AUTH,
            ErrorCategory.ENV_PATH_MISSING,
            ErrorCategory.UNKNOWN,
        )

    def format_user_hint(self, category: ErrorCategory, exception: Exception) -> str:
        """生成用户可读的修复提示"""
        hints = {
            ErrorCategory.ENV_MCP_UNAVAILABLE: (
                "MCP 服务不可用。请检查：\n"
                "  1. 相关 MCP 服务是否已启动\n"
                "  2. 端口是否被占用\n"
                "  3. .env 中 NO_PROXY 是否包含 localhost"
            ),
            ErrorCategory.ENV_API_AUTH: (
                "API 认证失败。请检查：\n"
                "  1. .env 中 OPENAI_API_KEY 是否正确\n"
                "  2. API 额度是否充足\n"
                "  3. OPENAI_API_BASE 端点是否可达"
            ),
            ErrorCategory.ENV_PATH_MISSING: (
                "文件路径不存在。请检查：\n"
                "  1. Unity 项目路径是否正确\n"
                "  2. 目标目录是否已创建\n"
                "  3. project_paths.yaml 配置是否匹配"
            ),
            ErrorCategory.PERMISSION_DENIED: (
                "权限不足。请检查：\n"
                "  1. 目标路径的文件系统权限\n"
                "  2. project_paths.yaml 中 allowed_roots 配置"
            ),
            ErrorCategory.LOGIC_CREW_FAILURE: (
                "Crew 内部执行错误，将交给 debug 循环处理。"
            ),
            ErrorCategory.LOGIC_LLM_BAD_REQUEST: (
                "LLM 生成了无效的工具调用参数（JSON 格式错误）。\n"
                "这通常是因为工具参数过于复杂（如完整 workflow JSON），当前模型处理不了。\n"
                "建议：升级该 Agent 的 model 配置（如 qwen-plus → qwen-max）"
            ),
            ErrorCategory.UNKNOWN: (
                "未知错误，请查看完整错误信息后决定是否重试。"
            ),
        }
        hint = hints.get(category, "未知错误类型。")
        return f"{hint}\n\n错误详情: {exception}"
