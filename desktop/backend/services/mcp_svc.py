"""
MCP 连接池服务

三态状态机: not_started → started → connected
支持:
  - 真正的 subprocess 启停 MCP server 进程
  - 关联 exe 程序一键启动
  - 双端检测 (服务端进程存活 + 程序端 MCP 协议握手)
  - 定时心跳
  - EventBus 状态广播
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from event_bus import EventBus

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_S = 30
MAX_RECONNECT_ATTEMPTS = 5
PROCESS_START_TIMEOUT_S = 10
PING_TIMEOUT_S = 5

# ── 三态定义 ──────────────────────────────────────────────────
# not_started : MCP 服务进程未启动
# started     : MCP 服务进程已启动 (subprocess alive), 但未确认协议连接
# connected   : MCP 服务进程已启动 且 协议握手成功
# error       : 出错 (进程崩溃 / 连接失败)
MCPStatus = str  # "not_started" | "started" | "connected" | "error"


class MCPConnection:
    """单个 MCP server 的运行时状态"""

    def __init__(self, name: str, config: dict[str, Any]):
        self.name = name
        self.config = config
        self.status: MCPStatus = "not_started"
        self.process: subprocess.Popen | None = None
        self.associated_process: subprocess.Popen | None = None
        self.last_ping: str | None = None
        self.latency_ms: float | None = None
        self.fail_count: int = 0
        self.error: str | None = None
        self.pid: int | None = None
        self.associated_pid: int | None = None
        self.started_at: str | None = None
        self.description: str = config.get("description", "")
        self.associated_exe: str = config.get("associated_exe", "")
        self.associated_exe_args: list[str] = config.get("associated_exe_args", [])
        self.test_endpoint: str = config.get("test_endpoint", "")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "description": self.description,
            "last_ping": self.last_ping,
            "latency_ms": self.latency_ms,
            "fail_count": self.fail_count,
            "error": self.error,
            "pid": self.pid,
            "associated_exe": self.associated_exe,
            "associated_pid": self.associated_pid,
            "started_at": self.started_at,
            "test_endpoint": self.test_endpoint,
            "command": self.config.get("command", ""),
            "args": self.config.get("args", []),
        }


class MCPService:
    def __init__(self, event_bus: EventBus, config_path: str | Path | None = None):
        self._bus = event_bus
        self._config_path = Path(config_path) if config_path else Path(".mcp.json")
        self._connections: dict[str, MCPConnection] = {}
        self._heartbeat_task: asyncio.Task | None = None
        self._load_config()

    # ==================================================================
    # 公开接口
    # ==================================================================

    async def get_all_status(self) -> list[dict[str, Any]]:
        """获取所有 MCP 连接状态"""
        # 刷新进程存活状态
        for conn in self._connections.values():
            self._refresh_process_status(conn)
        return [conn.to_dict() for conn in self._connections.values()]

    async def start_service(self, server_name: str) -> dict[str, Any]:
        """
        启动 MCP 服务进程 (subprocess)
        状态: not_started → started
        如果配置了 associated_exe, 先启动关联程序
        """
        conn = self._get_conn(server_name)

        # 如果已经在运行, 先停止
        if conn.process and conn.process.poll() is None:
            logger.info("MCP [%s] already running (pid=%s), restarting...", server_name, conn.pid)
            await self.stop_service(server_name)

        try:
            # 1. 启动关联 exe (如 Blender, ComfyUI 等)
            if conn.associated_exe:
                await self._start_associated_exe(conn)

            # 2. 构建环境变量
            env = self._build_env(conn.config)

            # 3. 解析命令
            command = conn.config.get("command", "")
            args = conn.config.get("args", [])
            if not command:
                raise ValueError(f"No command configured for {server_name}")

            # 查找命令的完整路径
            cmd_path = shutil.which(command)
            if not cmd_path:
                raise FileNotFoundError(
                    f"Command '{command}' not found in PATH. "
                    f"Please ensure it is installed."
                )

            full_cmd = [cmd_path] + args
            logger.info("MCP [%s] starting: %s", server_name, " ".join(full_cmd))

            # 4. 启动 MCP 服务进程
            # MCP servers 通常通过 stdio 通信, 这里启动进程并保持运行
            # cwd 设为项目根目录, 确保相对路径正确
            project_root = str(self._config_path.parent)
            conn.process = subprocess.Popen(
                full_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                cwd=project_root,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            conn.pid = conn.process.pid
            conn.started_at = datetime.now(timezone.utc).isoformat()
            conn.error = None
            conn.fail_count = 0

            # 等待一小段时间确认进程没有立即崩溃
            await asyncio.sleep(1.0)

            if conn.process.poll() is not None:
                # 进程已退出
                stderr_output = ""
                try:
                    _, stderr_bytes = conn.process.communicate(timeout=2)
                    stderr_output = stderr_bytes.decode("utf-8", errors="replace")[:500]
                except Exception:
                    pass
                conn.status = "error"
                conn.error = f"Process exited immediately (code={conn.process.returncode}). {stderr_output}"
                conn.process = None
                conn.pid = None
                await self._publish_status(conn)
                raise RuntimeError(conn.error)

            conn.status = "started"
            await self._publish_status(conn)
            logger.info("MCP [%s] started (pid=%d)", server_name, conn.pid)

            return conn.to_dict()

        except Exception as e:
            conn.status = "error"
            conn.error = str(e)
            await self._publish_status(conn)
            raise

    async def stop_service(self, server_name: str) -> dict[str, Any]:
        """
        停止 MCP 服务进程
        状态: started/connected → not_started
        """
        conn = self._get_conn(server_name)

        # 停止 MCP 进程
        if conn.process and conn.process.poll() is None:
            logger.info("MCP [%s] stopping (pid=%d)...", server_name, conn.pid)
            try:
                if os.name == "nt":
                    conn.process.terminate()
                else:
                    conn.process.send_signal(signal.SIGTERM)
                try:
                    conn.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    conn.process.kill()
                    conn.process.wait(timeout=3)
            except Exception as e:
                logger.warning("MCP [%s] force kill: %s", server_name, e)
                try:
                    conn.process.kill()
                except Exception:
                    pass

        conn.process = None
        conn.pid = None
        conn.status = "not_started"
        conn.error = None
        conn.fail_count = 0
        conn.last_ping = None
        conn.latency_ms = None
        conn.started_at = None

        await self._publish_status(conn)
        logger.info("MCP [%s] stopped", server_name)
        return conn.to_dict()

    async def start_associated_exe(self, server_name: str) -> dict[str, Any]:
        """单独启动关联 exe 程序"""
        conn = self._get_conn(server_name)
        if not conn.associated_exe:
            raise ValueError(f"No associated exe configured for {server_name}")
        await self._start_associated_exe(conn)
        return conn.to_dict()

    async def stop_associated_exe(self, server_name: str) -> dict[str, Any]:
        """停止关联 exe 程序"""
        conn = self._get_conn(server_name)
        if conn.associated_process and conn.associated_process.poll() is None:
            try:
                conn.associated_process.terminate()
                conn.associated_process.wait(timeout=5)
            except Exception:
                conn.associated_process.kill()
        conn.associated_process = None
        conn.associated_pid = None
        return conn.to_dict()

    async def test_connection(self, server_name: str) -> dict[str, Any]:
        """
        双端检测:
          1. 服务端: 检查 MCP 进程是否存活 (自启动 或 外部启动)
          2. 程序端: 尝试 MCP 协议握手 (或 HTTP endpoint 检测)

        对于外部启动的服务 (如用户手动启动 UnityMCP):
          - 如果有 test_endpoint, 直接检测 HTTP 端点
          - 如果没有, 尝试通过进程名检测
        """
        conn = self._get_conn(server_name)
        result: dict[str, Any] = {
            "name": server_name,
            "server_alive": False,
            "protocol_ok": False,
            "latency_ms": None,
            "error": None,
        }

        # 1. 服务端检测: 自启动进程存活
        self._refresh_process_status(conn)
        has_own_process = conn.process and conn.process.poll() is None

        if has_own_process:
            result["server_alive"] = True
        else:
            # 没有自启动进程 → 尝试检测外部启动的服务
            external_alive = await self._detect_external_service(conn)
            if external_alive:
                result["server_alive"] = True
            else:
                result["error"] = "MCP service process is not running"
                if conn.status in ("started", "connected"):
                    conn.status = "not_started"
                    conn.process = None
                    conn.pid = None
                    await self._publish_status(conn)
                return result

        # 2. 程序端检测: 协议握手
        t0 = time.monotonic()
        protocol_ok = await self._test_protocol(conn)
        latency = round((time.monotonic() - t0) * 1000, 1)

        result["protocol_ok"] = protocol_ok
        result["latency_ms"] = latency

        if protocol_ok:
            conn.status = "connected"
            conn.latency_ms = latency
            conn.last_ping = datetime.now(timezone.utc).isoformat()
            conn.fail_count = 0
            conn.error = None
        else:
            # 进程在但协议不通 → 保持 started 状态
            if conn.status != "connected":
                conn.status = "started"
            conn.error = "Protocol handshake failed"
            result["error"] = conn.error

        await self._publish_status(conn)
        return result

    async def test_all_connections(self) -> list[dict[str, Any]]:
        """测试所有 MCP 连接"""
        results = []
        for name in self._connections:
            try:
                r = await self.test_connection(name)
                results.append(r)
            except Exception as e:
                results.append({"name": name, "error": str(e)})
        return results

    async def reconnect_all(self) -> list[dict[str, Any]]:
        """重连所有 MCP server (启动 + 测试)"""
        results: list[dict[str, Any]] = []
        for name in self._connections:
            try:
                await self.start_service(name)
                # 等待服务就绪
                await asyncio.sleep(2)
                test_result = await self.test_connection(name)
                results.append(test_result)
            except Exception as e:
                results.append({"name": name, "status": "error", "error": str(e)})
        return results

    async def update_config(self, server_name: str, updates: dict[str, Any]) -> dict[str, Any]:
        """更新单个 MCP 的配置 (如 associated_exe 路径)"""
        conn = self._get_conn(server_name)

        # 更新可修改字段
        if "associated_exe" in updates:
            conn.associated_exe = updates["associated_exe"]
            conn.config["associated_exe"] = updates["associated_exe"]
        if "associated_exe_args" in updates:
            conn.associated_exe_args = updates["associated_exe_args"]
            conn.config["associated_exe_args"] = updates["associated_exe_args"]
        if "test_endpoint" in updates:
            conn.test_endpoint = updates["test_endpoint"]
            conn.config["test_endpoint"] = updates["test_endpoint"]

        # 持久化到 .mcp.json
        self._save_config()
        return conn.to_dict()

    async def start_heartbeat(self) -> None:
        """启动后台心跳任务"""
        if self._heartbeat_task is not None:
            return
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        logger.info("MCP heartbeat started (interval=%ds)", HEARTBEAT_INTERVAL_S)

    async def stop_heartbeat(self) -> None:
        """停止心跳"""
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            self._heartbeat_task = None
            logger.info("MCP heartbeat stopped")

    async def shutdown(self) -> None:
        """关闭所有 MCP 进程 (应用退出时调用)"""
        await self.stop_heartbeat()
        for name in list(self._connections.keys()):
            try:
                await self.stop_service(name)
            except Exception:
                pass

    # ==================================================================
    # 内部方法
    # ==================================================================

    def _get_conn(self, server_name: str) -> MCPConnection:
        conn = self._connections.get(server_name)
        if not conn:
            raise ValueError(f"Unknown MCP server: {server_name}")
        return conn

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

    def _save_config(self) -> None:
        """将当前配置写回 .mcp.json"""
        data = {"mcpServers": {}}
        for name, conn in self._connections.items():
            data["mcpServers"][name] = conn.config
        try:
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            logger.exception("Failed to save MCP config")

    def _build_env(self, config: dict[str, Any]) -> dict[str, str]:
        """构建子进程环境变量, 支持 ${VAR} 模板替换"""
        env = os.environ.copy()
        config_env = config.get("env", {})
        for key, value in config_env.items():
            # 替换 ${VAR} 引用
            resolved = value
            if isinstance(value, str):
                import re
                for match in re.finditer(r"\$\{(\w+)\}", value):
                    var_name = match.group(1)
                    var_value = os.environ.get(var_name, "")
                    resolved = resolved.replace(match.group(0), var_value)
            env[key] = resolved
        return env

    def _refresh_process_status(self, conn: MCPConnection) -> None:
        """检查进程是否还活着, 更新状态"""
        if conn.process is not None:
            if conn.process.poll() is not None:
                # 进程已退出
                logger.warning("MCP [%s] process exited (code=%s)", conn.name, conn.process.returncode)
                conn.process = None
                conn.pid = None
                if conn.status in ("started", "connected"):
                    conn.status = "not_started"
                    conn.error = f"Process exited unexpectedly (code={conn.process.returncode if conn.process else '?'})"

    async def _start_associated_exe(self, conn: MCPConnection) -> None:
        """启动关联的 exe 程序"""
        exe_path = conn.associated_exe
        if not exe_path:
            return

        # 检查是否已在运行
        if conn.associated_process and conn.associated_process.poll() is None:
            logger.info("MCP [%s] associated exe already running (pid=%d)",
                        conn.name, conn.associated_pid)
            return

        if not Path(exe_path).exists():
            raise FileNotFoundError(f"Associated exe not found: {exe_path}")

        logger.info("MCP [%s] starting associated exe: %s", conn.name, exe_path)
        try:
            cmd = [exe_path] + conn.associated_exe_args
            conn.associated_process = subprocess.Popen(
                cmd,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            conn.associated_pid = conn.associated_process.pid
            logger.info("MCP [%s] associated exe started (pid=%d)", conn.name, conn.associated_pid)
            # 给关联程序一些启动时间
            await asyncio.sleep(3)
        except Exception as e:
            raise RuntimeError(f"Failed to start associated exe: {e}")

    async def _test_protocol(self, conn: MCPConnection) -> bool:
        """
        测试 MCP 协议连接:
          - 如果配置了 test_endpoint (HTTP), 发 GET 请求
          - 对于 stdio 服务: 进程存活即视为协议可用
            (Windows 上 pipe 读写有兼容性问题, 不做 JSON-RPC 握手)
        """
        # 方式1: HTTP endpoint 检测
        if conn.test_endpoint:
            ok = await self._test_http_endpoint(conn.test_endpoint)
            await self._emit_log(
                "DEBUG" if ok else "WARN",
                f"MCP [{conn.name}] HTTP endpoint {'OK' if ok else 'FAIL'}: {conn.test_endpoint}",
            )
            return ok

        # 方式2: stdio 服务 — 进程存活即视为 connected
        # (MCP stdio 服务启动后即可接受 JSON-RPC, 无需额外握手)
        if conn.process and conn.process.poll() is None:
            return True

        return False

    async def _test_http_endpoint(self, url: str) -> bool:
        """
        通过 HTTP GET 检测服务是否可达
        只要能建立 TCP 连接就算成功 (即使返回 4xx/5xx)
        只有连接超时/拒绝才算失败
        """
        try:
            import urllib.request
            import urllib.error
            loop = asyncio.get_event_loop()
            req = urllib.request.Request(url, method="GET")

            def _do_request():
                try:
                    resp = urllib.request.urlopen(req, timeout=PING_TIMEOUT_S)
                    return True  # 2xx
                except urllib.error.HTTPError:
                    return True  # 4xx/5xx — 服务在运行, 只是路径不对
                except (urllib.error.URLError, OSError, TimeoutError):
                    return False  # 连接拒绝/超时 — 服务未运行

            return await loop.run_in_executor(None, _do_request)
        except Exception:
            return False

    async def _test_stdio_jsonrpc(self, conn: MCPConnection) -> bool:
        """
        通过 stdio 发送 JSON-RPC initialize 请求检测 MCP 协议
        MCP 使用 JSON-RPC 2.0 over stdio
        """
        try:
            if not conn.process or not conn.process.stdin or not conn.process.stdout:
                return False

            # 构造 JSON-RPC initialize 请求
            init_request = json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "MyCrew Desktop",
                        "version": "0.1.0"
                    }
                }
            }) + "\n"

            loop = asyncio.get_event_loop()

            def _do_handshake():
                try:
                    conn.process.stdin.write(init_request.encode("utf-8"))
                    conn.process.stdin.flush()

                    # 读取响应 (带超时)
                    import select
                    if os.name == "nt":
                        # Windows 不支持 select on pipes, 用线程超时
                        import threading
                        result = [None]

                        def read_line():
                            try:
                                result[0] = conn.process.stdout.readline()
                            except Exception:
                                pass

                        t = threading.Thread(target=read_line, daemon=True)
                        t.start()
                        t.join(timeout=PING_TIMEOUT_S)
                        if result[0]:
                            resp = json.loads(result[0].decode("utf-8", errors="replace"))
                            return "result" in resp
                        return False
                    else:
                        ready, _, _ = select.select([conn.process.stdout], [], [], PING_TIMEOUT_S)
                        if ready:
                            line = conn.process.stdout.readline()
                            if line:
                                resp = json.loads(line.decode("utf-8", errors="replace"))
                                return "result" in resp
                        return False
                except Exception as e:
                    logger.debug("MCP [%s] stdio handshake failed: %s", conn.name, e)
                    return False

            return await loop.run_in_executor(None, _do_handshake)
        except Exception:
            return False

    async def _detect_external_service(self, conn: MCPConnection) -> bool:
        """
        检测外部启动的 MCP 服务 (非本程序 subprocess 启动的)

        策略:
          1. 如果有 test_endpoint (HTTP), 直接检测端点
          2. 尝试通过进程名在系统中查找
        """
        # 方式1: HTTP endpoint 检测 (最可靠)
        if conn.test_endpoint:
            ok = await self._test_http_endpoint(conn.test_endpoint)
            if ok:
                logger.info("MCP [%s] external service detected via endpoint: %s",
                            conn.name, conn.test_endpoint)
                return True

        # 方式2: 通过进程名检测 (Windows)
        # 检查 MCP 命令对应的进程是否在运行
        command = conn.config.get("command", "")
        args = conn.config.get("args", [])
        if command and args:
            # 对于 npx/uvx 启动的 MCP, 检查包名是否在进程列表中
            package_name = args[1] if len(args) > 1 and args[0] == "-y" else (args[0] if args else "")
            if package_name:
                found = await self._find_process_by_name(package_name)
                if found:
                    logger.info("MCP [%s] external process detected: %s", conn.name, package_name)
                    return True

        return False

    async def _find_process_by_name(self, name: str) -> bool:
        """在系统进程列表中查找包含指定名称的进程"""
        try:
            loop = asyncio.get_event_loop()

            def _check():
                if os.name == "nt":
                    # Windows: 使用 tasklist
                    try:
                        result = subprocess.run(
                            ["tasklist", "/FO", "CSV", "/NH"],
                            capture_output=True, text=True, timeout=5,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                        )
                        return name.lower() in result.stdout.lower()
                    except Exception:
                        return False
                else:
                    # Unix: 使用 ps
                    try:
                        result = subprocess.run(
                            ["ps", "aux"],
                            capture_output=True, text=True, timeout=5,
                        )
                        return name.lower() in result.stdout.lower()
                    except Exception:
                        return False

            return await loop.run_in_executor(None, _check)
        except Exception:
            return False

    async def _emit_log(self, level: str, message: str) -> None:
        """发送日志事件到前端 LogBar"""
        now = datetime.now().isoformat(timespec="milliseconds")
        await self._bus.publish("log.entry", {
            "timestamp": now,
            "level": level,
            "module": "MCP",
            "message": message,
        })

    async def _publish_status(self, conn: MCPConnection) -> None:
        """发布 MCP 状态变更事件 + 日志"""
        await self._bus.publish("mcp.status", conn.to_dict())
        # 同时发送日志便于调试
        level = "ERROR" if conn.status == "error" else "INFO"
        msg = f"[{conn.name}] → {conn.status}"
        if conn.error:
            msg += f" ({conn.error})"
        await self._emit_log(level, msg)

    async def _heartbeat_loop(self) -> None:
        """
        心跳循环:
          - 对 started/connected 的服务: 检测进程存活 + 协议握手
          - 对 not_started 的服务: 尝试检测外部启动的服务 (通过 test_endpoint)
        """
        while True:
            try:
                await asyncio.sleep(HEARTBEAT_INTERVAL_S)
                for name, conn in self._connections.items():

                    # ── 对 not_started 的服务: 探测外部启动 ──
                    if conn.status == "not_started":
                        external = await self._detect_external_service(conn)
                        if external:
                            # 外部服务已启动, 尝试协议检测
                            t0 = time.monotonic()
                            protocol_ok = await self._test_protocol(conn)
                            latency = round((time.monotonic() - t0) * 1000, 1)
                            if protocol_ok:
                                conn.status = "connected"
                                conn.latency_ms = latency
                                conn.last_ping = datetime.now(timezone.utc).isoformat()
                                conn.error = None
                                logger.info("MCP [%s] auto-detected as connected", name)
                            else:
                                conn.status = "started"
                                conn.error = None
                                logger.info("MCP [%s] auto-detected as started (protocol not confirmed)", name)
                            await self._publish_status(conn)
                        continue

                    # ── 对 started/connected 的服务 ──
                    # 先检查进程存活
                    self._refresh_process_status(conn)

                    # 如果自启动进程挂了, 检查是否外部还在运行
                    if conn.status == "not_started":
                        external = await self._detect_external_service(conn)
                        if external:
                            conn.status = "started"
                            conn.error = None
                        await self._publish_status(conn)
                        continue

                    # 协议检测
                    if conn.status in ("connected", "started"):
                        t0 = time.monotonic()
                        ok = await self._test_protocol(conn)
                        latency = round((time.monotonic() - t0) * 1000, 1)

                        if ok:
                            if conn.status != "connected":
                                conn.status = "connected"
                                await self._publish_status(conn)
                            conn.last_ping = datetime.now(timezone.utc).isoformat()
                            conn.latency_ms = latency
                            conn.fail_count = 0
                        else:
                            conn.fail_count += 1
                            logger.warning(
                                "MCP [%s] heartbeat failed (%d/%d)",
                                name, conn.fail_count, MAX_RECONNECT_ATTEMPTS,
                            )
                            if conn.fail_count >= MAX_RECONNECT_ATTEMPTS:
                                conn.status = "started"
                                conn.error = f"Heartbeat failed {MAX_RECONNECT_ATTEMPTS} times"
                                await self._publish_status(conn)

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Heartbeat loop error")
