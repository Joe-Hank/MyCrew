# MyCrew Desktop — 项目结构导读

> 本文档帮助你快速理解项目目录结构、每个文件的职责，以及它们之间的协作关系。

---

## 一、项目是什么

MyCrew Desktop 是一个桌面应用，把原本在命令行运行的 CrewAI 工作流（`src/crewai_workflow/`）包装成了带 GUI 的桌面程序。

技术栈三层架构：

```
┌─────────────────────────────────────────────┐
│  Tauri 壳层 (Rust)                          │ ← 负责窗口、打包、启动后端进程
│  ┌─────────────────────────────────────────┐│
│  │  前端 (React + TypeScript + Vite)       ││ ← 用户看到的界面
│  │  ┌─────────────────────────────────────┐││
│  │  │  后端 (Python FastAPI)              │││ ← 业务逻辑、数据库、AI 调用
│  │  └─────────────────────────────────────┘││
│  └─────────────────────────────────────────┘│
└─────────────────────────────────────────────┘
```

前端跑在 `localhost:5173`（开发时），后端跑在 `localhost:18321`。两者通过 HTTP REST API + WebSocket 通信。

---

## 二、顶层目录结构

```
MyCrew/
├── src/                    # Python 核心库 (CrewAI 工作流引擎)
│   └── crewai_workflow/
├── desktop/                # 桌面应用 (三层架构)
│   ├── backend/            #   Python FastAPI 后端
│   ├── frontend/           #   React + Vite 前端
│   └── src-tauri/          #   Tauri Rust 壳层
├── data/                   # 运行时数据 (不入版本控制)
│   ├── config/             #   app_config.yaml
│   ├── db/                 #   SQLite 数据库
│   ├── cache/              #   MCP 心跳缓存等
│   └── logs/               #   日志文件
├── docs/                   # 所有文档集中管理
│   ├── dev-notes/          #   分阶段开发记录
│   ├── BUILD.md            #   构建和启动指南
│   ├── CLAUDE.md           #   AI Agent 编码规范
│   └── IMPLEMENTATION_GUIDE.md
├── tests/                  # 所有测试集中管理
├── output/                 # 项目运行输出
├── assets/                 # 静态资源
├── pyproject.toml          # Python 项目配置
├── .env                    # 环境变量 (不入版本控制)
└── .mcp.json               # MCP 服务器配置
```

### 设计原则

- **关注点分离**：代码 (`src/`, `desktop/`)、数据 (`data/`)、文档 (`docs/`)、测试 (`tests/`) 各自独立
- **运行时数据外置**：`data/` 在根级别，不混在应用代码里，方便备份和 .gitignore
- **集中路径管理**：`desktop/backend/paths.py` 统一定义所有路径常量，避免硬编码分散
- **扩展友好**：新增模块只需在对应目录下添加，不影响其他层

---

## 三、三层架构详解

### 3.1 Tauri 壳层 — `desktop/src-tauri/`

| 文件 | 职责 |
|---|---|
| `src/main.rs` | 启动 Python 后端进程（sidecar）→ 等健康检查通过 → 显示窗口 → 退出时杀掉后端 |
| `tauri.conf.json` | 窗口大小、标题、sidecar 路径、权限等配置 |
| `Cargo.toml` | Rust 依赖声明 |

---

### 3.2 前端 — `desktop/frontend/`

React 19 + TypeScript + Vite + Tailwind CSS。

#### 目录结构

| 目录 | 职责 |
|---|---|
| `src/pages/` | 页面组件（首页、任务、员工、文档、设置等） |
| `src/components/` | 按功能域分目录的 UI 组件 |
| `src/stores/` | Zustand 状态管理（每个领域一个 store） |
| `src/hooks/` | 自定义 Hooks（WebSocket、API 请求） |
| `src/types/` | TypeScript 类型定义 |
| `src/styles/` | 全局样式 |

---

### 3.3 后端 — `desktop/backend/`

Python FastAPI，端口 18321。

| 文件/目录 | 职责 |
|---|---|
| `main.py` | FastAPI 入口，注册路由、初始化服务、管理生命周期 |
| `paths.py` | **集中路径管理**，所有路径常量在此定义 |
| `event_bus.py` | 进程内事件总线 |
| `db.py` | SQLite 数据库管理（aiosqlite 异步） |
| `interaction.py` | Web 交互层，替代 CLI 的 `input()` |
| `api/` | REST API 路由层 |
| `services/` | 业务逻辑服务层 |
| `models/` | Pydantic DTO + 数据库模型 |
| `utils/` | 工具函数 |

---

## 四、数据流

### 实时推送（WebSocket）

```
后端服务 → EventBus.publish() → WebSocket Hub → 前端 useWebSocket → 分发到各 Store → 组件自动更新
```

### 主动请求（REST API）

```
前端组件 → fetch("/api/xxx") → 后端 API 路由 → 调用 Service → 返回 JSON
```

所有响应统一格式：`{"ok": true, "data": ...}` 或 `{"ok": false, "error": "..."}`

---

## 五、快速上手

```bash
# 终端 1: 启动后端
cd desktop/backend
python main.py
# → http://localhost:18321

# 终端 2: 启动前端
cd desktop/frontend
pnpm dev
# → http://localhost:5173
```

### 我想改 XX，应该改哪个文件？

| 我想... | 改这里 |
|---|---|
| 改页面布局 | `desktop/frontend/src/components/layout/` |
| 加一个新页面 | `desktop/frontend/src/pages/` + `App.tsx` 加路由 |
| 加一个新的后端 API | `desktop/backend/api/` + `desktop/backend/services/` + `main.py` 注册 |
| 改数据库表结构 | `desktop/backend/db.py` 的 `SCHEMA_SQL` |
| 改路径配置 | `desktop/backend/paths.py` |
| 改应用窗口配置 | `desktop/src-tauri/tauri.conf.json` |

---

## 六、关键约定

1. **API 响应格式**：所有接口返回 `{"ok": true/false, "data": ..., "error": "..."}`
2. **WebSocket 消息格式**：`{"type": "domain.action", "data": {...}}`
3. **不复制核心代码**：后端通过 `sys.path` 引用 `src/crewai_workflow/`
4. **集中路径管理**：所有路径常量在 `desktop/backend/paths.py` 定义
5. **状态管理**：每个领域一个 Zustand store，WebSocket 事件自动更新
