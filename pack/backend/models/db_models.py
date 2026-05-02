"""
数据库表结构定义

对应 db.py 中的 CREATE TABLE 语句, 此处用 dataclass 定义 Python 侧的行映射。
不使用 ORM — 直接用 aiosqlite 的 Row 对象, dataclass 仅用于类型提示和文档。

5 张表:
  chat_sessions  — AI 对话会话
  chat_messages  — AI 对话消息
  skill_pool     — 技能积累 (上下文压缩产出)
  logs           — 结构化日志
  project_runs   — 项目运行记录
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class ChatSessionRow:
    id: str                 # UUID
    model: str              # "claude-sonnet" | "gpt-4o" | ...
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass
class ChatMessageRow:
    id: int                 # AUTOINCREMENT
    session_id: str         # FK → chat_sessions.id
    role: str               # "user" | "assistant" | "system"
    content: str
    token_count: int | None
    created_at: datetime


@dataclass
class SkillPoolRow:
    id: int
    agent_key: str          # e.g. "modeler_3d"
    tag: str                # 技能标签, e.g. "blender_uv_unwrap"
    content: str            # 压缩后的技能描述
    source_project: str | None
    created_at: datetime


@dataclass
class LogRow:
    id: int
    level: str              # "DEBUG" | "INFO" | "WARN" | "ERROR"
    source: str             # 来源模块, e.g. "harness_svc"
    message: str
    data_json: str | None   # JSON 序列化的附加数据
    created_at: datetime


@dataclass
class ProjectRunRow:
    id: str                 # project_id, e.g. "not_guilty_20260501_0923"
    instruction_path: str
    state: str              # ProjectState 枚举值
    plan_snapshot: str | None   # JSON: PRD 快照
    started_at: datetime
    finished_at: datetime | None
