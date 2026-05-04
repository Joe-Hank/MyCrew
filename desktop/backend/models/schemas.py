"""
Pydantic DTO — REST API 请求/响应模型

所有 API 响应统一包装为 ApiResponse:
  {"ok": true, "data": {...}}
  {"ok": false, "error": "..."}
"""
from pydantic import BaseModel
from typing import Any


class ApiResponse(BaseModel):
    ok: bool
    data: Any | None = None
    error: str | None = None

    @classmethod
    def success(cls, data: Any = None) -> "ApiResponse":
        return cls(ok=True, data=data)

    @classmethod
    def fail(cls, error: str) -> "ApiResponse":
        return cls(ok=False, error=error)


# --- 项目 ---

class StartProjectRequest(BaseModel):
    instruction_yaml: str

class ConfirmProjectRequest(BaseModel):
    pass

class ProjectSummary(BaseModel):
    id: str
    name: str
    instruction_file: str
    state: str
    task_completed: int
    task_total: int
    started_at: str
    finished_at: str | None = None
    output_dir: str | None = None


# --- 任务 ---

class TaskRespondRequest(BaseModel):
    project_id: str
    response: str

class TaskChatRequest(BaseModel):
    message: str

class TaskProgress(BaseModel):
    task_id: str
    status: str
    completed: int
    total: int
    output_preview: str | None = None


# --- AI 对话 ---

class AISendRequest(BaseModel):
    model: str
    session_id: str
    message: str
    reference_files: list[str] = []
    thinking_enabled: bool = False


# --- 配置 ---

class ConfigUpdateRequest(BaseModel):
    content: str


# --- MCP ---

class MCPStatusResponse(BaseModel):
    name: str
    status: str
    latency_ms: int | None = None
    tool_count: int | None = None
    keep_alive: bool = False


# --- 硬件 ---

class HardwareStats(BaseModel):
    cpu: float
    ram_used: float
    ram_total: float
    gpu_usage: float | None = None
    gpu_model: str | None = None
    vram_used: float | None = None
    vram_total: float | None = None
    disk_io: str = "normal"
