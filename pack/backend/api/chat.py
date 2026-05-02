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


@router.post("/chat/send")
async def chat_send(req: ChatSendRequest) -> ApiResponse:
    if not _ai_svc:
        return ApiResponse.fail("Service not initialized")
    response = await _ai_svc.send(
        model=req.model,
        session_id=req.session_id,
        message=req.message,
        reference_files=req.reference_files,
        thinking=req.thinking,
    )
    return ApiResponse.success({"response": response})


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
