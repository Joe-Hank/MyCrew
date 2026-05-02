"""
上下文压缩 + 技能积累服务

职责:
  - 监控当前会话 token 用量
  - 当 token_count / model_max_context >= 0.75 时触发自动压缩
  - 压缩策略: 保留最近 N 轮 + 摘要历史 + 关键决策
  - 被压缩内容打标签, 存入 skill_pool 表供后续检索
  - 通过 EventBus 发布 ai.compression 和 agent.skill 事件

依赖:
  - EventBus
  - Database — skill_pool 表
  - utils.token_counter — Token 计数

关键接口:
  compression_svc.check_and_compress(session_context: dict) -> CompressionResult | None
  compression_svc.add_skill(agent_key: str, tag: str, content: str) -> None
  compression_svc.search_skills(query: str, agent_key: str | None) -> list[SkillRecord]

压缩阈值配置:
  model_max_context:
    claude-sonnet:  200000
    gpt-4o:         128000
    qwen-max:       128000
    glm-4:          128000
    deepseek-v3:    64000
  trigger_ratio: 0.75    # 触发压缩的比例
  keep_recent: 5         # 保留最近 N 轮不压缩
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from db import Database
    from event_bus import EventBus


class CompressionService:
    def __init__(self, event_bus: EventBus, db: Database):
        self._bus = event_bus
        self._db = db

    async def check_and_compress(self, session_context: dict) -> dict | None:
        raise NotImplementedError

    async def add_skill(self, agent_key: str, tag: str, content: str) -> None:
        raise NotImplementedError

    async def search_skills(self, query: str, agent_key: str | None = None) -> list[dict]:
        raise NotImplementedError
