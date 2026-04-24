#!/usr/bin/env python
"""
MCP Server 连通性测试
=====================

逐个测试所有配置的 MCP Server 是否能正常启动和响应。
测试方式：通过 MCP 协议连接并请求 tools/list。

用法：
  python test_mcps.py           # 测试所有 MCP
  python test_mcps.py blender   # 只测试指定的 MCP
"""

import asyncio
import os
import shutil
import sys
import time
import json
from dataclasses import dataclass

from dotenv import load_dotenv
load_dotenv()

# ── 测试配置 ─────────────────────────────────────────────────

@dataclass
class MCPTestCase:
    name: str
    transport: str          # "stdio" or "http"
    command: str = ""       # stdio: 启动命令
    args: list = None       # stdio: 命令参数
    env: dict = None        # stdio: 环境变量
    url: str = ""           # http: 服务地址
    headers: dict = None    # http: 请求头
    requires: str = ""      # 前置依赖说明
    skip_reason: str = ""   # 如果非空则跳过

    def __post_init__(self):
        if self.args is None:
            self.args = []
        if self.env is None:
            self.env = {}
        if self.headers is None:
            self.headers = {}


def _find(cmd: str) -> str:
    return shutil.which(cmd) or cmd


def build_test_cases() -> list[MCPTestCase]:
    """构建所有 MCP 测试用例"""
    npx = _find("npx")
    uvx = _find("uvx")

    cases = []

    # 1. Filesystem MCP — 最基础，无外部依赖
    cases.append(MCPTestCase(
        name="Filesystem",
        transport="stdio",
        command=npx,
        args=["-y", "@modelcontextprotocol/server-filesystem", "."],
        requires="npx (Node.js)",
    ))

    # 2. Blender MCP
    cases.append(MCPTestCase(
        name="Blender",
        transport="stdio",
        command=uvx,
        args=["blender-mcp"],
        requires="Blender running + blender-mcp addon",
    ))

    # 3. Unity MCP (local HTTP server, use 127.0.0.1 to bypass proxy)
    unity_port = os.getenv("UNITY_MCP_PORT", "8090")
    cases.append(MCPTestCase(
        name="Unity",
        transport="http_local",
        url=f"http://127.0.0.1:{unity_port}/mcp",
        requires=f"Unity MCP server running on port {unity_port}",
    ))

    # 4. ComfyUI MCP
    cases.append(MCPTestCase(
        name="ComfyUI",
        transport="stdio",
        command=npx,
        args=["-y", "comfyui-mcp"],
        requires="ComfyUI server running (localhost:8188)",
    ))

    # 5. Figma MCP (HTTP)
    cases.append(MCPTestCase(
        name="Figma",
        transport="http",
        url="https://mcp.figma.com/mcp",
        requires="Figma account (browser auth)",
    ))

    # 6. Notion MCP (stdio with API token)
    notion_token = os.getenv("NOTION_API_TOKEN")
    cases.append(MCPTestCase(
        name="Notion",
        transport="stdio",
        command=npx,
        args=["-y", "@notionhq/notion-mcp-server"],
        env={"OPENAPI_MCP_HEADERS": f'{{"Authorization":"Bearer {notion_token}","Notion-Version":"2022-06-28"}}' if notion_token else ""},
        requires="NOTION_API_TOKEN env var",
        skip_reason="" if notion_token else "NOTION_API_TOKEN not set",
    ))

    # 7. GitHub MCP
    github_token = os.getenv("GITHUB_TOKEN")
    cases.append(MCPTestCase(
        name="GitHub",
        transport="stdio",
        command=npx,
        args=["-y", "@modelcontextprotocol/server-github"],
        env={"GITHUB_TOKEN": github_token or ""},
        requires="GITHUB_TOKEN env var",
        skip_reason="" if github_token else "GITHUB_TOKEN not set",
    ))

    # 8. Tavily Search MCP
    tavily_key = os.getenv("TAVILY_API_KEY")
    cases.append(MCPTestCase(
        name="Tavily Search",
        transport="stdio",
        command=npx,
        args=["-y", "tavily-mcp@latest"],
        env={"TAVILY_API_KEY": tavily_key or ""},
        requires="TAVILY_API_KEY env var",
        skip_reason="" if tavily_key else "TAVILY_API_KEY not set",
    ))

    return cases


# ── Stdio 测试 ───────────────────────────────────────────────

async def test_stdio_mcp(case: MCPTestCase, timeout: float = 30.0) -> dict:
    """通过 stdio 连接 MCP server，发送 initialize + tools/list"""
    result = {"name": case.name, "status": "UNKNOWN", "tools": [], "error": "", "time": 0}
    start = time.time()

    env = {**os.environ, **case.env}

    try:
        proc = await asyncio.create_subprocess_exec(
            case.command, *case.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
    except FileNotFoundError as e:
        result["status"] = "FAIL"
        result["error"] = f"Command not found: {case.command} ({e})"
        result["time"] = time.time() - start
        return result
    except Exception as e:
        result["status"] = "FAIL"
        result["error"] = str(e)
        result["time"] = time.time() - start
        return result

    try:
        # MCP JSON-RPC: initialize
        init_msg = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "mcp-test", "version": "1.0.0"},
            },
        }
        proc.stdin.write((json.dumps(init_msg) + "\n").encode())
        await proc.stdin.drain()

        # Read initialize response (some servers return very large payloads)
        proc.stdout._limit = 1024 * 1024  # 1MB line limit
        init_response = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
        if not init_response:
            result["status"] = "FAIL"
            result["error"] = "No response from server (empty stdout)"
            return result

        init_data = json.loads(init_response.decode())
        if "error" in init_data:
            result["status"] = "FAIL"
            result["error"] = f"Initialize error: {init_data['error']}"
            return result

        # Send initialized notification
        notif = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        proc.stdin.write((json.dumps(notif) + "\n").encode())
        await proc.stdin.drain()

        # tools/list
        tools_msg = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {},
        }
        proc.stdin.write((json.dumps(tools_msg) + "\n").encode())
        await proc.stdin.drain()

        tools_response = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
        tools_data = json.loads(tools_response.decode())

        if "result" in tools_data and "tools" in tools_data["result"]:
            tool_names = [t["name"] for t in tools_data["result"]["tools"]]
            result["tools"] = tool_names
            result["status"] = "OK"
        elif "error" in tools_data:
            result["status"] = "FAIL"
            result["error"] = f"tools/list error: {tools_data['error']}"
        else:
            result["status"] = "WARN"
            result["error"] = "Unexpected response format"
            result["tools"] = []

    except asyncio.TimeoutError:
        result["status"] = "TIMEOUT"
        result["error"] = f"No response within {timeout}s (server may need its backend running)"
    except json.JSONDecodeError as e:
        result["status"] = "FAIL"
        result["error"] = f"Invalid JSON response: {e}"
    except Exception as e:
        result["status"] = "FAIL"
        result["error"] = str(e)
    finally:
        result["time"] = time.time() - start
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), timeout=5)
        except Exception:
            proc.kill()

    return result


# ── HTTP 测试 ────────────────────────────────────────────────

async def test_http_mcp(case: MCPTestCase, timeout: float = 15.0) -> dict:
    """通过 HTTP 测试 MCP server 是否可达"""
    result = {"name": case.name, "status": "UNKNOWN", "tools": [], "error": "", "time": 0}
    start = time.time()

    try:
        import urllib.request
        import urllib.error

        req = urllib.request.Request(case.url, method="GET")
        for k, v in case.headers.items():
            req.add_header(k, v)

        resp = urllib.request.urlopen(req, timeout=timeout)
        status = resp.getcode()
        result["time"] = time.time() - start

        if 200 <= status < 400:
            result["status"] = "OK"
            result["tools"] = ["(HTTP endpoint reachable, auth may be needed)"]
        else:
            result["status"] = "WARN"
            result["error"] = f"HTTP {status}"

    except urllib.error.HTTPError as e:
        result["time"] = time.time() - start
        if e.code in (401, 403):
            result["status"] = "AUTH"
            result["error"] = f"HTTP {e.code} — endpoint exists, needs authentication"
        elif e.code == 405:
            result["status"] = "OK"
            result["error"] = "HTTP 405 — endpoint exists (MCP uses POST, GET rejected as expected)"
        else:
            result["status"] = "FAIL"
            result["error"] = f"HTTP {e.code}: {e.reason}"
    except urllib.error.URLError as e:
        result["time"] = time.time() - start
        result["status"] = "FAIL"
        result["error"] = f"Connection failed: {e.reason}"
    except Exception as e:
        result["time"] = time.time() - start
        result["status"] = "FAIL"
        result["error"] = str(e)

    return result


# ── 本地 HTTP MCP 测试（绕过代理，使用 MCP 协议） ─────────────

async def test_http_local_mcp(case: MCPTestCase, timeout: float = 15.0) -> dict:
    """通过 HTTP POST 直连本地 MCP server（绕过系统代理）"""
    result = {"name": case.name, "status": "UNKNOWN", "tools": [], "error": "", "time": 0}
    start = time.time()

    try:
        import urllib.request
        import urllib.error

        # Bypass proxy for local connections
        proxy_handler = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_handler)

        # Step 1: initialize
        init_payload = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "mcp-test", "version": "1.0.0"},
            },
        }).encode()

        req = urllib.request.Request(
            case.url, data=init_payload, method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        resp = opener.open(req, timeout=timeout)
        body = resp.read().decode()

        # Parse SSE response
        init_data = None
        for line in body.splitlines():
            if line.startswith("data: "):
                init_data = json.loads(line[6:])
                break

        if not init_data or "result" not in init_data:
            result["status"] = "FAIL"
            result["error"] = f"Unexpected init response: {body[:200]}"
            result["time"] = time.time() - start
            return result

        server_info = init_data["result"].get("serverInfo", {})
        server_name = server_info.get("name", "unknown")
        server_ver = server_info.get("version", "?")

        # Extract session ID from response headers
        session_id = resp.headers.get("Mcp-Session-Id", "")

        # Step 2: tools/list (with session ID)
        tools_payload = json.dumps({
            "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {},
        }).encode()

        tools_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if session_id:
            tools_headers["Mcp-Session-Id"] = session_id

        req2 = urllib.request.Request(
            case.url, data=tools_payload, method="POST",
            headers=tools_headers,
        )
        resp2 = opener.open(req2, timeout=timeout)
        body2 = resp2.read().decode()

        tools_data = None
        for line in body2.splitlines():
            if line.startswith("data: "):
                tools_data = json.loads(line[6:])
                break

        if tools_data and "result" in tools_data and "tools" in tools_data["result"]:
            tool_names = [t["name"] for t in tools_data["result"]["tools"]]
            result["tools"] = tool_names
            result["status"] = "OK"
            result["error"] = f"{server_name} v{server_ver}"
        else:
            result["status"] = "WARN"
            result["error"] = f"Connected to {server_name} v{server_ver}, but tools/list returned unexpected data"

    except urllib.error.HTTPError as e:
        result["status"] = "FAIL"
        result["error"] = f"HTTP {e.code}: {e.reason}"
    except urllib.error.URLError as e:
        result["status"] = "FAIL"
        result["error"] = f"Connection failed: {e.reason}"
    except Exception as e:
        result["status"] = "FAIL"
        result["error"] = str(e)
    finally:
        result["time"] = time.time() - start

    return result


# ── 主测试函数 ────────────────────────────────────────────────

async def run_tests(filter_name: str = ""):
    cases = build_test_cases()

    if filter_name:
        cases = [c for c in cases if filter_name.lower() in c.name.lower()]

    if not cases:
        print(f"No MCP matching '{filter_name}' found.")
        return

    print("=" * 70)
    print("  MCP Server Connectivity Test")
    print("=" * 70)
    print()

    results = []
    for case in cases:
        print(f"  Testing {case.name:15s} ...", end="", flush=True)

        if case.skip_reason:
            r = {"name": case.name, "status": "SKIP", "tools": [],
                 "error": case.skip_reason, "time": 0}
        elif case.transport == "stdio":
            r = await test_stdio_mcp(case, timeout=20.0)
        elif case.transport == "http":
            r = await test_http_mcp(case, timeout=10.0)
        elif case.transport == "http_local":
            r = await test_http_local_mcp(case, timeout=15.0)
        else:
            r = {"name": case.name, "status": "FAIL", "tools": [],
                 "error": f"Unknown transport: {case.transport}", "time": 0}

        results.append(r)

        # Status icon
        icons = {"OK": "[PASS]", "FAIL": "[FAIL]", "TIMEOUT": "[TIME]",
                 "SKIP": "[SKIP]", "AUTH": "[AUTH]", "WARN": "[WARN]"}
        icon = icons.get(r["status"], "[????]")
        print(f" {icon}  ({r['time']:.1f}s)")

        if r["error"]:
            print(f"           {r['error']}")
        if r["tools"]:
            n = len(r["tools"])
            preview = ", ".join(r["tools"][:5])
            suffix = f" ... +{n - 5} more" if n > 5 else ""
            print(f"           Tools ({n}): {preview}{suffix}")

    # Summary
    print()
    print("-" * 70)
    ok = sum(1 for r in results if r["status"] in ("OK", "AUTH"))
    fail = sum(1 for r in results if r["status"] in ("FAIL", "TIMEOUT"))
    skip = sum(1 for r in results if r["status"] == "SKIP")
    print(f"  Results: {ok} passed, {fail} failed, {skip} skipped")
    print()

    # Dependency hints for failures
    hints = {
        "Blender": "Start Blender, ensure blender-mcp addon is installed and enabled",
        "Unity": "Open Unity Editor, install MCP Unity package from Package Manager",
        "ComfyUI": "Start ComfyUI server: python main.py (default port 8188)",
        "GitHub": "Set GITHUB_TOKEN in .env: export GITHUB_TOKEN=ghp_...",
        "Tavily Search": "Set TAVILY_API_KEY in .env: export TAVILY_API_KEY=tvly-...",
        "Figma": "Visit mcp.figma.com in browser to authorize",
        "Notion": "Visit mcp.notion.com in browser to authorize",
    }

    failed = [r for r in results if r["status"] in ("FAIL", "TIMEOUT", "SKIP")]
    if failed:
        print("  How to fix:")
        for r in failed:
            hint = hints.get(r["name"], "Check configuration")
            print(f"    {r['name']:15s} -> {hint}")
        print()


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore", category=ResourceWarning)
    warnings.filterwarnings("ignore", message="unclosed transport")

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    name_filter = sys.argv[1] if len(sys.argv) > 1 else ""
    asyncio.run(run_tests(name_filter))
