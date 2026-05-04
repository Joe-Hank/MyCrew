"""
AI 对话 API

POST /api/chat/send              — 发送消息 (流式通过 WS 推送)
GET  /api/chat/sessions          — 会话列表
GET  /api/chat/sessions/{id}     — 会话历史
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from models.schemas import ApiResponse

router = APIRouter(tags=["chat"])

_ai_svc = None


def init_chat_api(ai_svc):
    global _ai_svc
    _ai_svc = ai_svc


class ChatSendRequest(BaseModel):
    model: str = "claude"
    session_id: str = ""
    message: str
    reference_files: list[str] | None = None
    thinking: bool = False
    sub_model: str | None = None  # 子模型名 (如 qwen-max, gpt-4o-mini)


@router.post("/chat/send")
async def chat_send(req: ChatSendRequest) -> ApiResponse:
    import logging
    log = logging.getLogger("api.chat")
    log.info("POST /chat/send model=%s session=%s msg_len=%d", req.model, req.session_id[:8] if req.session_id else "new", len(req.message))
    if not _ai_svc:
        log.error("AI service not initialized")
        return ApiResponse.fail("Service not initialized")
    try:
        response = await _ai_svc.send(
            model=req.model,
            session_id=req.session_id,
            message=req.message,
            reference_files=req.reference_files,
            thinking=req.thinking,
            sub_model=req.sub_model,
        )
        log.info("Chat response OK, len=%d", len(response))
        return ApiResponse.success({"response": response})
    except Exception as e:
        log.exception("Chat send failed")
        return ApiResponse.fail(str(e))


@router.get("/chat/sessions")
async def chat_sessions(model: str | None = None) -> ApiResponse:
    if not _ai_svc:
        return ApiResponse.fail("Service not initialized")
    sessions = await _ai_svc.get_sessions(model)
    return ApiResponse.success(sessions)


@router.get("/chat/sessions/{session_id}")
async def chat_history(session_id: str) -> ApiResponse:
    if not _ai_svc:
        return ApiResponse.fail("Service not initialized")
    history = await _ai_svc.get_history(session_id)
    return ApiResponse.success(history)
