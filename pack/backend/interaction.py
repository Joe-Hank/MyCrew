"""
InteractionProvider — 替代 input() 的核心接口

CLI 模式: 直接使用 input()
桌面模式: 发布 user_input_required 事件 → 等待前端回传

harness.py 中共 7 处 input() 需替换 (见 IMPLEMENTATION_GUIDE.md §7)

使用方式:
  在 HarnessService 中注入 WebInteraction 实例:
    interaction = WebInteraction(event_bus)
    choice = await interaction.prompt_choice("请选择", ["approve", "edit", "reject"])

改造 harness.py 的方式:
  不直接修改 harness.py, 而是在 HarnessService 中包装:
  - 拦截 Harness 状态机的 REVIEW/PAUSED 状态
  - 在进入这些状态时, 通过 InteractionProvider 获取用户输入
  - 将结果传回 Harness 继续执行
"""
import asyncio
from typing import Protocol
from event_bus import EventBus


class InteractionProvider(Protocol):
    async def prompt_choice(self, prompt: str, options: list[str]) -> str: ...
    async def prompt_text(self, prompt: str) -> str: ...
    async def prompt_confirm(self, prompt: str) -> bool: ...


class CLIInteraction:
    """CLI 模式: 使用 input() (仅用于调试)"""

    async def prompt_choice(self, prompt: str, options: list[str]) -> str:
        print(f"\n{prompt}")
        for i, opt in enumerate(options):
            print(f"  [{i+1}] {opt}")
        return await asyncio.to_thread(input, "  > ")

    async def prompt_text(self, prompt: str) -> str:
        return await asyncio.to_thread(input, f"\n{prompt}: ")

    async def prompt_confirm(self, prompt: str) -> bool:
        result = await asyncio.to_thread(input, f"\n{prompt} [y/N]: ")
        return result.strip().lower() in ("y", "yes")


class WebInteraction:
    """桌面模式: 通过 EventBus 发事件, 等待前端回传"""

    def __init__(self, event_bus: EventBus):
        self._bus = event_bus
        self._pending: dict[str, asyncio.Event] = {}
        self._results: dict[str, str] = {}

    async def prompt_choice(self, prompt: str, options: list[str],
                            project_id: str = "", task_id: str = "") -> str:
        return await self._prompt(
            prompt, project_id, task_id, "choice", options=options
        )

    async def prompt_text(self, prompt: str,
                          project_id: str = "", task_id: str = "") -> str:
        return await self._prompt(
            prompt, project_id, task_id, "text"
        )

    async def prompt_confirm(self, prompt: str,
                             project_id: str = "", task_id: str = "") -> bool:
        result = await self._prompt(
            prompt, project_id, task_id, "confirm"
        )
        return result.lower() in ("y", "yes", "true")

    async def _prompt(self, prompt: str, project_id: str, task_id: str,
                      input_type: str, options: list[str] | None = None) -> str:
        request_id = f"{project_id}:{task_id}:{id(prompt)}"
        event = asyncio.Event()
        self._pending[request_id] = event

        await self._bus.publish("task.user_input_required", {
            "request_id": request_id,
            "project_id": project_id,
            "task_id": task_id,
            "prompt": prompt,
            "options": options or [],
            "input_type": input_type,
        })

        await event.wait()
        result = self._results.pop(request_id)
        del self._pending[request_id]
        return result

    def resolve(self, request_id: str, response: str) -> None:
        """前端回传用户选择时调用"""
        self._results[request_id] = response
        if request_id in self._pending:
            self._pending[request_id].set()
