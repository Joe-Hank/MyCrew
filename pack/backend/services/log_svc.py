"""
结构化日志服务

职责:
  - 收集来自所有服务的日志 (通过 EventBus 订阅 log.* 事件)
  - 结构化存储到 SQLite logs 表
  - 实时转发到前端 (通过 EventBus → WS Hub)
  - 支持日志分级过滤: DEBUG / INFO / WARN / ERROR
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from db import Database
    from event_bus import EventBus

logger = logging.getLogger(__name__)

VALID_LEVELS = {"DEBUG", "INFO", "WARN", "ERROR"}


class LogService:
    def __init__(self, event_bus: EventBus, db: Database):
        self._bus = event_bus
        self._db = db

    async def log(
        self,
        level: str,
        source: str,
        message: str,
        data: dict | None = None,
        project_id: str | None = None,
        task_id: str | None = None,
    ) -> None:
        """写入一条结构化日志, 同时发布事件到前端"""
        level = level.upper()
        if level not in VALID_LEVELS:
            level = "INFO"

        now = datetime.now().isoformat(timespec="milliseconds")

        # 持久化到 SQLite
        try:
            await self._db.conn.execute(
                """INSERT INTO logs (timestamp, level, module, project_id, task_id, message)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (now, level, source, project_id, task_id, message),
            )
            await self._db.conn.commit()
        except Exception:
            logger.exception("Failed to persist log entry")

        # 发布事件 → WS Hub → 前端
        await self._bus.publish("log.entry", {
            "timestamp": now,
            "level": level,
            "module": source,
            "project_id": project_id,
            "task_id": task_id,
            "message": message,
            "data": data,
        })

    async def get_recent(
        self,
        limit: int = 100,
        level: str | None = None,
        project_id: str | None = None,
    ) -> list[dict]:
        """查询最近的日志条目"""
        if level and level.upper() in VALID_LEVELS:
            sql = """SELECT id, timestamp, level, module, project_id, task_id, message
                     FROM logs WHERE level = ? ORDER BY id DESC LIMIT ?"""
            cursor = await self._db.conn.execute(sql, (level.upper(), limit))
        elif project_id:
            sql = """SELECT id, timestamp, level, module, project_id, task_id, message
                     FROM logs WHERE project_id = ? ORDER BY id DESC LIMIT ?"""
            cursor = await self._db.conn.execute(sql, (project_id, limit))
        else:
            sql = """SELECT id, timestamp, level, module, project_id, task_id, message
                     FROM logs ORDER BY id DESC LIMIT ?"""
            cursor = await self._db.conn.execute(sql, (limit,))

        rows = await cursor.fetchall()
        return [
            {
                "id": r[0],
                "timestamp": r[1],
                "level": r[2],
                "module": r[3],
                "project_id": r[4],
                "task_id": r[5],
                "message": r[6],
            }
            for r in rows
        ]

    async def start_collection(self) -> None:
        """订阅 EventBus 的 log.* 事件 (由其他服务发布)"""
        self._bus.subscribe("log.write", self._on_log_write)
        logger.info("LogService: started event collection")

    async def _on_log_write(self, event_type: str, data: dict) -> None:
        """处理来自其他服务的日志写入请求"""
        await self.log(
            level=data.get("level", "INFO"),
            source=data.get("source", "unknown"),
            message=data.get("message", ""),
            data=data.get("data"),
            project_id=data.get("project_id"),
            task_id=data.get("task_id"),
        )
