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
from collections import defaultdict
from typing import Any, Callable, Awaitable

Listener = Callable[[str, dict[str, Any]], Awaitable[None]]


class EventBus:
    def __init__(self):
        self._listeners: dict[str, list[Listener]] = defaultdict(list)
        self._global_listeners: list[Listener] = []

    def subscribe(self, pattern: str, listener: Listener) -> None:
        """订阅事件, 支持通配符 (如 "task.*")"""
        if pattern == "*":
            self._global_listeners.append(listener)
        else:
            self._listeners[pattern].append(listener)

    def unsubscribe(self, pattern: str, listener: Listener) -> None:
        if pattern == "*":
            self._global_listeners.remove(listener)
        else:
            self._listeners[pattern].remove(listener)

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """发布事件, 通知所有匹配的监听器"""
        tasks: list[asyncio.Task] = []

        # 全局监听器
        for listener in self._global_listeners:
            tasks.append(asyncio.create_task(listener(event_type, data)))

        # 模式匹配监听器
        for pattern, listeners in self._listeners.items():
            if fnmatch.fnmatch(event_type, pattern):
                for listener in listeners:
                    tasks.append(asyncio.create_task(listener(event_type, data)))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
