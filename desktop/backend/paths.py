"""
集中路径管理

所有路径常量在此定义，其他模块统一从这里导入。
避免路径硬编码分散在各处，方便迁移和打包。

目录结构:
  PROJECT_ROOT/           # MyCrew 项目根目录
  ├── src/                # Python 核心库
  ├── desktop/            # 桌面应用
  │   ├── backend/        # ← 当前模块所在
  │   ├── frontend/
  │   └── src-tauri/
  ├── data/               # 运行时数据
  │   ├── config/
  │   ├── db/
  │   ├── cache/
  │   └── logs/
  ├── docs/
  ├── tests/
  ├── output/
  └── assets/
"""
from pathlib import Path

# 后端目录: desktop/backend/
BACKEND_DIR = Path(__file__).resolve().parent

# 桌面应用目录: desktop/
DESKTOP_DIR = BACKEND_DIR.parent

# 项目根目录: MyCrew/
PROJECT_ROOT = DESKTOP_DIR.parent

# ── 核心库 ──
SRC_DIR = PROJECT_ROOT / "src"
CREWAI_WORKFLOW_DIR = SRC_DIR / "crewai_workflow"
CREWAI_CONFIG_DIR = CREWAI_WORKFLOW_DIR / "config"

# ── 运行时数据 (根级别) ──
DATA_DIR = PROJECT_ROOT / "data"
DB_DIR = DATA_DIR / "db"
DB_PATH = DB_DIR / "mycrew_desktop.db"
CONFIG_DIR = DATA_DIR / "config"
APP_CONFIG_PATH = CONFIG_DIR / "app_config.yaml"
CACHE_DIR = DATA_DIR / "cache"
LOGS_DIR = DATA_DIR / "logs"

# ── 输出和资源 ──
OUTPUT_DIR = PROJECT_ROOT / "output"
ASSETS_DIR = PROJECT_ROOT / "assets"
DOCS_DIR = PROJECT_ROOT / "docs"

# ── 外部配置 ──
MCP_CONFIG_PATH = PROJECT_ROOT / ".mcp.json"
ENV_PATH = PROJECT_ROOT / ".env"
