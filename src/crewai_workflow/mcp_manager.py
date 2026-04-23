"""
MCP 动态管理模块
================

支持在 CrewAI 运行时动态注册、调用和卸载 MCP Server。
提供安全管控：新增 MCP 需要审批，调用有审计日志。
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger("crewai_mcp")


@dataclass
class MCPServerConfig:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    description: str = ""
    auto_approve: bool = False
    registered_at: float = field(default_factory=time.time)


class MCPManager:
    """
    MCP 服务管理器。

    功能：
      - 注册/卸载 MCP Server
      - 新增 MCP 时可要求用户确认
      - 调用日志记录
      - 列出当前已注册的 MCP
    """

    _instance: Optional["MCPManager"] = None

    def __init__(self, require_approval: bool = True):
        self.servers: dict[str, MCPServerConfig] = {}
        self.require_approval = require_approval
        self.call_log: list[dict[str, Any]] = []
        self._setup_logging()

    @classmethod
    def init(cls, require_approval: bool = True) -> "MCPManager":
        cls._instance = cls(require_approval=require_approval)
        logger.info("MCPManager initialized (approval_required=%s)", require_approval)
        return cls._instance

    @classmethod
    def get(cls) -> "MCPManager":
        if cls._instance is None:
            raise RuntimeError("MCPManager not initialized. Call MCPManager.init() first.")
        return cls._instance

    def _setup_logging(self):
        log_dir = __import__("pathlib").Path("output/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / "mcp_audit.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(fh)
        logger.setLevel(logging.INFO)

    def register(self, config: MCPServerConfig) -> bool:
        if config.name in self.servers:
            logger.warning("MCP '%s' already registered, skipping", config.name)
            return False

        if self.require_approval and not config.auto_approve:
            if not self._request_approval(config):
                logger.info("MCP '%s' registration denied by user", config.name)
                return False

        self.servers[config.name] = config
        logger.info("MCP '%s' registered: %s %s", config.name, config.command, config.args)
        return True

    def unregister(self, name: str) -> bool:
        if name not in self.servers:
            return False
        del self.servers[name]
        logger.info("MCP '%s' unregistered", name)
        return True

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "command": s.command,
                "description": s.description,
                "registered_at": s.registered_at,
            }
            for s in self.servers.values()
        ]

    def log_call(self, server_name: str, tool_name: str, args: dict, result: str = ""):
        entry = {
            "timestamp": time.time(),
            "server": server_name,
            "tool": tool_name,
            "args": args,
            "result_preview": result[:200] if result else "",
        }
        self.call_log.append(entry)
        logger.info("MCP call: %s.%s(%s)", server_name, tool_name, args)

    def get_config(self, name: str) -> Optional[MCPServerConfig]:
        return self.servers.get(name)

    def _request_approval(self, config: MCPServerConfig) -> bool:
        print(f"\n{'='*60}")
        print(f"  🔌 New MCP Server Registration — Approval Required")
        print(f"{'='*60}")
        print(f"  Name    : {config.name}")
        print(f"  Command : {config.command} {' '.join(config.args)}")
        print(f"  Desc    : {config.description or 'N/A'}")
        print(f"{'='*60}")
        try:
            answer = input("  Approve? [y/N]: ").strip().lower()
            return answer in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False
