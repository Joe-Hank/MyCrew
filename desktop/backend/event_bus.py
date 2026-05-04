"""
进程内事件总线

所有后端服务通过 EventBus 发布事件, WebSocket Hub 订阅并转发到前端。

事件格式:
  {"type": "task.progress", "data": {...}}

使用方式:
  bus = EventBus()
  bus.subscribe("task.*", callback)
  await bus.publish("task.progress", {"task_id": "T003", ...})
"""
import asyncio
import fnmatch
import logging
from collections import defaultdict
from typing import Any, Callable, Awaitable

Listener = Callable[[str, dict[str, Any]], Awaitable[None]]
logger = logging.getLogger(__name__)


class EventBus:
    def __init__(self):
        self._listeners: dict[str, list[Listener]] = defaultdict(list)
        self._global_listeners: list[Listener] = []
        logger.info("[EventBus] Created instance id=%s", id(self))

    def subscribe(self, pattern: str, listener: Listener) -> None:
        """订阅事件, 支持通配符 (如 "task.*")"""
        if pattern == "*":
            self._global_listeners.append(listener)
            logger.info("[EventBus] id=%s subscribe('*') → global_listeners=%d",
                        id(self), len(self._global_listeners))
        else:
            self._listeners[pattern].append(listener)

    def unsubscribe(self, pattern: str, listener: Listener) -> None:
        if pattern == "*":
            self._global_listeners.remove(listener)
        else:
            self._listeners[pattern].remove(listener)

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """发布事件, 通知所有匹配的监听器"""
        is_project = event_type.startswith("project.") or event_type.startswith("task.")
        if is_project:
            logger.info("[EventBus] id=%s publish(%s) global_listeners=%d pattern_listeners=%d",
                        id(self), event_type, len(self._global_listeners),
                        sum(len(v) for v in self._listeners.values()))

        # 直接调用监听器（不使用 create_task，避免跨线程调度问题）
        all_listeners: list[Listener] = []

        # 全局监听器
        all_listeners.extend(self._global_listeners)

        # 模式匹配监听器
        for pattern, listeners in self._listeners.items():
            if fnmatch.fnmatch(event_type, pattern):
                all_listeners.extend(listeners)

        for listener in all_listeners:
            try:
                await listener(event_type, data)
            except Exception as e:
                logger.error("[EventBus] Listener %s failed for %s: %s",
                             listener.__name__ if hasattr(listener, '__name__') else listener,
                             event_type, e, exc_info=True)
