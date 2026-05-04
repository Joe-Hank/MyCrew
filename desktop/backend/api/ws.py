"""
WebSocket Hub — /ws 端点

职责:
  - 接受前端 WebSocket 连接
  - 订阅 EventBus 的所有事件
  - 将事件序列化为 JSON 广播给所有连接的客户端
  - 接收前端回传的用户交互响应 (user_response → interaction.resolve)

消息格式:
  服务端 → 客户端: {"type": "task.progress", "data": {...}}
  客户端 → 服务端: {"type": "user_response", "data": {"request_id": "...", "response": "..."}}
"""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

if TYPE_CHECKING:
    from event_bus import EventBus
    from interaction import WebInteraction

logger = logging.getLogger(__name__)

router = APIRouter()

# 活跃的 WebSocket 连接
_connections: set[WebSocket] = set()

# 运行时注入的依赖 (由 main.py 设置)
_event_bus: EventBus | None = None
_interaction: WebInteraction | None = None


def init_ws_hub(event_bus: EventBus, interaction: WebInteraction) -> None:
    """由 main.py 在启动时调用, 注入依赖并订阅 EventBus"""
    global _event_bus, _interaction
    _event_bus = event_bus
    _interaction = interaction

    # 订阅所有事件, 广播到前端
    event_bus.subscribe("*", _on_event)


async def _on_event(event_type: str, data: dict) -> None:
    """EventBus 全局监听器 — 将事件广播到所有 WS 客户端"""
    await broadcast(event_type, data)


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _connections.add(ws)
    logger.info("WebSocket client connected (total: %d)", len(_connections))
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON from WS client: %s", raw[:200])
                continue

            msg_type = msg.get("type", "")
            msg_data = msg.get("data", {})

            if msg_type == "user_response":
                # 前端回传用户交互响应
                request_id = msg_data.get("request_id", "")
                response = msg_data.get("response", "")
                if _interaction and request_id:
                    _interaction.resolve(request_id, response)
                    logger.info("Resolved user input: %s", request_id)
                else:
                    logger.warning("Cannot resolve: interaction=%s, request_id=%s",
                                   _interaction is not None, request_id)
            elif msg_type == "ping":
                await ws.send_text(json.dumps({"type": "pong", "data": {}}))
            else:
                logger.debug("Unknown WS message type: %s", msg_type)

    except WebSocketDisconnect:
        _connections.discard(ws)
        logger.info("WebSocket client disconnected (remaining: %d)", len(_connections))
    except Exception:
        _connections.discard(ws)
        logger.exception("WebSocket error")


async def broadcast(event_type: str, data: dict) -> None:
    """广播事件到所有连接的客户端"""
    global _connections
    if not _connections:
        logger.warning("[broadcast] No WS connections, dropping event: %s", event_type)
        return
    message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False, default=str)
    logger.info("[broadcast] Sending %s to %d clients (len=%d)",
                event_type, len(_connections), len(message))
    closed: set[WebSocket] = set()
    for ws in _connections:
        try:
            await ws.send_text(message)
        except Exception as e:
            logger.warning("[broadcast] Failed to send to client: %s", e)
            closed.add(ws)
    _connections -= closed
