"""
MCP 连接池服务

管理所有 MCP server 连接, 定时心跳检测, 连接/断开/重连
通过 EventBus 发布 mcp.status 事件
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from event_bus import EventBus

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_S = 30
MAX_FAIL_COUNT = 3

# MCP 配置文件路径
MCP_CONFIG_PATH = Path(".mcp.json")


class MCPConnection:
    """单个 MCP 连接状态"""

    def __init__(self, name: str, config: dict[str, Any]):
        self.name = name
        self.config = config
        self.status: str = "disconnected"  # connected / disconnected / error
        self.last_ping: str | None = None
        self.fail_count: int = 0
        self.error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "last_ping": self.last_ping,
            "fail_count": self.fail_count,
            "error": self.error,
            "config": {k: v for k, v in self.config.items() if k != "env"},
        }


class MCPService:
    def __init__(self, event_bus: EventBus, config_path: str | Path | None = None):
        self._bus = event_bus
        self._config_path = Path(config_path) if config_path else MCP_CONFIG_PATH
        self._connections: dict[str, MCPConnection] = {}
        self._heartbeat_task: asyncio.Task | None = None
        self._load_config()

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def get_all_status(self) -> list[dict[str, Any]]:
        """获取所有 MCP 连接状态"""
        return [conn.to_dict() for conn in self._connections.values()]

    async def connect(self, server_name: str) -> dict[str, Any]:
        """连接指定 MCP server"""
        conn = self._connections.get(server_name)
        if not conn:
            raise ValueError(f"Unknown MCP server: {server_name}")

        try:
            # 模拟连接 (实际需要根据 MCP 协议实现)
            # 检查命令是否可用
            command = conn.config.get("command", "")
            if not command:
                raise ValueError("No command configured")

            conn.status = "connected"
            conn.fail_count = 0
            conn.error = None
            conn.last_ping = datetime.now(timezone.utc).isoformat()

            await self._bus.publish("mcp.status", {
                "server": server_name,
                "status": "connected",
            })

            logger.info("MCP [%s] connected", server_name)
            return conn.to_dict()

        except Exception as e:
            conn.status = "error"
            conn.error = str(e)
            await self._bus.publish("mcp.status", {
                "server": server_name,
                "status": "error",
                "error": str(e),
            })
            raise

    async def disconnect(self, server_name: str) -> None:
        """断开指定 MCP server"""
        conn = self._connections.get(server_name)
        if not conn:
            raise ValueError(f"Unknown MCP server: {server_name}")

        conn.status = "disconnected"
        conn.fail_count = 0
        conn.error = None

        await self._bus.publish("mcp.status", {
            "server": server_name,
            "status": "disconnected",
        })

        logger.info("MCP [%s] disconnected", server_name)

    async def reconnect_all(self) -> list[dict[str, Any]]:
        """重连所有 MCP server"""
        results: list[dict[str, Any]] = []
        for name in self._connections:
            try:
                result = await self.connect(name)
                results.append(result)
            except Exception as e:
                results.append({
                    "name": name,
                    "status": "error",
                    "error": str(e),
                })
        return results

    async def start_heartbeat(self) -> None:
        """启动后台心跳任务"""
        if self._heartbeat_task is not None:
            return
        self._heartbeat_task = asyncio.get_event_loop().create_task(self._heartbeat_loop())
        logger.info("MCP heartbeat started (interval=%ds)", HEARTBEAT_INTERVAL_S)

    async def stop_heartbeat(self) -> None:
        """停止心跳"""
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            self._heartbeat_task = None
            logger.info("MCP heartbeat stopped")

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _load_config(self) -> None:
        """从 .mcp.json 加载 MCP 配置"""
        if not self._config_path.exists():
            logger.warning("MCP config not found: %s", self._config_path)
            return

        try:
            with open(self._config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            servers = data.get("mcpServers", {})
            for name, config in servers.items():
                self._connections[name] = MCPConnection(name, config)

            logger.info("Loaded %d MCP servers from config", len(self._connections))
        except Exception:
            logger.exception("Failed to load MCP config")

    async def _heartbeat_loop(self) -> None:
        """心跳循环"""
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
            for name, conn in self._connections.items():
                if conn.status != "connected":
                    continue
                try:
                    # 模拟 ping (实际需要 MCP 协议 ping)
                    conn.last_ping = datetime.now(timezone.utc).isoformat()
                    conn.fail_count = 0
                except Exception as e:
                    conn.fail_count += 1
                    logger.warning("MCP [%s] heartbeat failed (%d/%d): %s",
                                   name, conn.fail_count, MAX_FAIL_COUNT, e)

                    if conn.fail_count >= MAX_FAIL_COUNT:
                        conn.status = "disconnected"
                        conn.error = f"Heartbeat failed {MAX_FAIL_COUNT} times"
                        await self._bus.publish("mcp.status", {
                            "server": name,
                            "status": "disconnected",
                            "error": conn.error,
                        })
