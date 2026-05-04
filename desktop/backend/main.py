"""
MyCrew Desktop — FastAPI 后端入口

启动方式:
  python main.py
  uvicorn main:app --host 0.0.0.0 --port 18321

职责:
  - 注册所有 API 路由
  - 启动 WebSocket Hub
  - 初始化服务层 (EventBus → DB → Services → API 注入)
  - 管理 Python sidecar 生命周期
"""
import asyncio
import logging
import sys
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# 将 backend 目录加入 path (让 event_bus, db 等模块可直接 import)
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

# 加载项目根目录的 .env 文件 (API Key 等环境变量)
PROJECT_ENV = BACKEND_DIR.parent.parent / ".env"
try:
    from dotenv import load_dotenv
    if PROJECT_ENV.exists():
        load_dotenv(PROJECT_ENV, override=False)
        logging.getLogger(__name__).info("Loaded .env from %s", PROJECT_ENV)
    else:
        logging.getLogger(__name__).warning(".env not found at %s", PROJECT_ENV)
except ImportError:
    logging.getLogger(__name__).warning("python-dotenv not installed, .env not loaded")

# 集中路径管理
from paths import PROJECT_ROOT, SRC_DIR, OUTPUT_DIR, DOCS_DIR, CREWAI_CONFIG_DIR, MCP_CONFIG_PATH

# 将现有 crewai_workflow 加入 Python path
sys.path.insert(0, str(SRC_DIR))

from event_bus import EventBus
from db import Database
from interaction import WebInteraction

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# 全局单例
event_bus = EventBus()
database = Database()
interaction = WebInteraction(event_bus)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动/关闭生命周期"""
    # ── 启动 ──
    await database.init()
    logger.info("Database initialized")

    # 初始化服务
    from services.log_svc import LogService
    from services.task_svc import TaskService
    from services.harness_svc import HarnessService
    from services.hardware_svc import HardwareService
    from services.config_svc import ConfigService
    from services.doc_svc import DocumentService
    from services.agent_svc import AgentService
    from services.mcp_svc import MCPService
    from services.ai_svc import AIService

    log_svc = LogService(event_bus, database)
    await log_svc.start_collection()

    task_svc = TaskService(event_bus, database, interaction)
    harness_svc = HarnessService(event_bus, interaction, database, task_svc, log_svc)

    hardware_svc = HardwareService(event_bus)
    await hardware_svc.start_polling()

    config_svc = ConfigService()

    doc_svc = DocumentService(
        base_paths=[
            str(OUTPUT_DIR),
            str(DOCS_DIR),
            str(CREWAI_CONFIG_DIR),
        ],
        default_root=str(PROJECT_ROOT),
    )

    agent_svc = AgentService(database, project_root=PROJECT_ROOT)
    mcp_svc = MCPService(event_bus, config_path=MCP_CONFIG_PATH)
    await mcp_svc.start_heartbeat()

    ai_svc = AIService(event_bus, database)

    # 注入依赖到 API 模块
    from api.project import init_project_api
    from api.task import init_task_api
    from api.ws import init_ws_hub
    from api.hardware import init_hardware_api
    from api.config import init_config_api
    from api.document import init_document_api
    from api.agent import init_agent_api
    from api.mcp import init_mcp_api
    from api.chat import init_chat_api

    init_project_api(harness_svc)
    init_task_api(task_svc, log_svc)
    init_ws_hub(event_bus, interaction)
    init_hardware_api(hardware_svc)
    init_config_api(config_svc)
    init_document_api(doc_svc)
    init_agent_api(agent_svc)
    init_mcp_api(mcp_svc)
    init_chat_api(ai_svc)

    # 保存到 app.state 供其他地方访问
    app.state.event_bus = event_bus
    app.state.database = database
    app.state.harness_svc = harness_svc
    app.state.task_svc = task_svc
    app.state.log_svc = log_svc
    app.state.hardware_svc = hardware_svc
    app.state.config_svc = config_svc
    app.state.doc_svc = doc_svc
    app.state.agent_svc = agent_svc
    app.state.mcp_svc = mcp_svc
    app.state.ai_svc = ai_svc

    logger.info("All services initialized")

    yield

    # ── 关闭 ──
    mcp_svc = app.state.mcp_svc
    if mcp_svc:
        await mcp_svc.shutdown()
        logger.info("MCP services shut down")

    await database.close()
    logger.info("Database closed")


app = FastAPI(
    title="MyCrew Desktop Backend",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
from api.project import router as project_router
from api.task import router as task_router
from api.ws import router as ws_router
from api.hardware import router as hardware_router
from api.config import router as config_router
from api.document import router as document_router
from api.agent import router as agent_router
from api.mcp import router as mcp_router
from api.chat import router as chat_router

app.include_router(project_router, prefix="/api")
app.include_router(task_router, prefix="/api")
app.include_router(ws_router)  # /ws 不需要 /api 前缀
app.include_router(hardware_router, prefix="/api")
app.include_router(config_router, prefix="/api")
app.include_router(document_router, prefix="/api")
app.include_router(agent_router, prefix="/api")
app.include_router(mcp_router, prefix="/api")
app.include_router(chat_router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"ok": True, "version": "0.1.0"}


@app.get("/api/state/snapshot")
async def state_snapshot():
    """全量状态快照 — WebSocket 重连后调用"""
    harness_svc = app.state.harness_svc
    task_svc = app.state.task_svc

    # 收集活跃项目状态
    active_projects = []
    for pid, ctx in harness_svc._active_runs.items():
        progress = await task_svc.get_progress(pid)
        active_projects.append({
            "project_id": pid,
            "state": ctx.state,
            "progress": progress,
        })

    return {
        "ok": True,
        "data": {
            "active_projects": active_projects,
        },
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=18321,
        reload=True,
        reload_dirs=[str(BACKEND_DIR)],
    )
