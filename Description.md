# MyCrew Desktop — 新手导读

> 本文档帮助你快速理解 `pack/` 目录下每个文件的职责，以及它们之间的协作关系。

---

## 一、项目是什么

MyCrew Desktop 是一个桌面应用，把原本在命令行运行的 CrewAI 工作流（`src/crewai_workflow/`）包装成了带 GUI 的桌面程序。

技术栈三层架构：

```
┌─────────────────────────────────────────────┐
│  Tauri 壳层 (Rust)                           │  ← 负责窗口、打包、启动后端进程
│  ┌─────────────────────────────────────────┐ │
│  │  前端 (React + TypeScript + Vite)       │ │  ← 用户看到的界面
│  │  ┌─────────────────────────────────────┐│ │
│  │  │  后端 (Python FastAPI)              ││ │  ← 业务逻辑、数据库、AI 调用
│  │  └─────────────────────────────────────┘│ │
│  └─────────────────────────────────────────┘ │
└─────────────────────────────────────────────┘
```

前端跑在 `localhost:5173`（开发时），后端跑在 `localhost:18321`。两者通过 HTTP REST API + WebSocket 通信。

---

## 二、顶层文件速览

| 文件 | 干什么的 |
|---|---|
| `CLAUDE.md` | 给 AI Agent 看的编码规范和踩坑记录，也适合人类阅读 |
| `BUILD.md` | 怎么启动开发环境、怎么打包发布 |
| `IMPLEMENTATION_GUIDE.md` | 完整的实施蓝图：目录结构、接口约定、数据库 Schema、实施顺序 |
| `_log/` | 前端浏览器控制台日志的导出文件，用于调试 |
| `memory/` | 分阶段的开发记录（phase1~4），记录每个阶段做了什么 |
| `data/` | 运行时数据：SQLite 数据库、配置文件、日志、缓存 |

---

## 三、三层架构详解

### 3.1 Tauri 壳层 — `src-tauri/`

Tauri 是一个用 Rust 写的桌面应用框架（类似 Electron 但更轻量）。这一层代码很少，只做三件事：

| 文件 | 职责 |
|---|---|
| `src/main.rs` | 启动 Python 后端进程（sidecar）→ 等健康检查通过 → 显示窗口 → 退出时杀掉后端 |
| `tauri.conf.json` | 窗口大小、标题、sidecar 路径、权限等配置 |
| `Cargo.toml` | Rust 依赖声明 |
| `build.rs` | Tauri 构建脚本（自动生成） |
| `icons/` | 应用图标 |

**你需要改这里吗？** 几乎不需要。除非要改窗口行为或打包配置。

---

### 3.2 前端 — `frontend/`

React 19 + TypeScript + Vite + Tailwind CSS。

#### 入口文件

| 文件 | 职责 |
|---|---|
| `index.html` | HTML 入口，Vite 从这里开始 |
| `src/main.tsx` | React 入口，挂载 `<App />` 到 DOM，开启 StrictMode |
| `src/App.tsx` | 根组件，定义路由（首页、任务、员工、文档、设置等） |

#### 页面 — `src/pages/`

每个页面对应左侧导航栏的一个入口：

| 文件 | 对应页面 | 说明 |
|---|---|---|
| `HomePage.tsx` | 首页/仪表盘 | 任务概览、状态监控、快速操作 |
| `TaskPage.tsx` | 任务管理 | 核心页面：创建任务、查看 DAG、执行监控 |
| `EmployeePage.tsx` | 员工管理 | Agent 和 Crew 的配置管理 |
| `DocumentPage.tsx` | 文档中心 | 浏览项目输出文件和配置文件 |
| `SettingsPage.tsx` | 系统设置 | MCP 连接管理、LLM/路径/应用配置 |
| `VersionPage.tsx` | 版本信息 | 显示版本号等 |
| `UserPage.tsx` | 用户中心 | 预留，暂未实现 |

#### 组件 — `src/components/`

按功能域分目录，每个目录服务于对应的页面或布局区域：

| 目录 | 服务于 | 包含 |
|---|---|---|
| `layout/` | 全局 | `AppShell`（四区域主布局）、`Sidebar`（左侧导航）、`LogBar`（底部日志）、`AISidebarShell`（右侧 AI 栏） |
| `dashboard/` | HomePage | 任务概览卡片、状态监控、快速操作、最近完成列表 |
| `task/` | TaskPage | 指令选择、DAG 可视化、任务执行视图、Agent 输出流 |
| `employee/` | EmployeePage | Agent/Crew 卡片、配置编辑器、技能池 |
| `document/` | DocumentPage | 文件浏览器、文件预览 |
| `settings/` | SettingsPage | MCP 面板、配置编辑器 |
| `ai-sidebar/` | 右侧 AI 栏 | Logo 栏、对话面板、参考文档、Thinking 开关 |
| `log-bar/` | 底部日志条 | 收起/展开状态、日志条目渲染 |
| `common/` | 通用 | Modal、Toast、进度条、状态圆点 |

#### 状态管理 — `src/stores/`

用 Zustand（轻量级状态管理库），每个 store 管理一个领域的数据：

| Store | 管理什么 |
|---|---|
| `useProjectStore` | 项目列表和状态 |
| `useTaskStore` | 任务列表、进度、输出 |
| `useMCPStore` | MCP 连接状态 |
| `useAIStore` | AI 对话消息、流式 token |
| `useAgentStore` | Agent 配置和技能 |
| `useDocStore` | 文档树和内容 |
| `useConfigStore` | 应用配置 |
| `useLogStore` | 实时日志 |
| `useUIStore` | UI 状态（侧栏展开/收起等） |
| `useHardwareStore` | 硬件监控数据（CPU/内存） |

#### Hooks — `src/hooks/`

| Hook | 职责 |
|---|---|
| `useWebSocket.ts` | 全局 WebSocket 连接，接收后端推送的事件，分发到各 Store |
| `useApi.ts` | REST API 请求封装 |

#### 类型定义 — `src/types/`

TypeScript 类型定义，和后端的数据结构一一对应：

| 文件 | 定义 |
|---|---|
| `events.ts` | WebSocket 事件类型枚举（`task.progress`、`mcp.connected` 等） |
| `project.ts` | 项目相关类型 |
| `task.ts` | 任务相关类型 |
| `mcp.ts` | MCP 连接相关类型 |
| `agent.ts` | Agent/Crew 相关类型 |
| `chat.ts` | 对话消息相关类型 |

---

### 3.3 后端 — `backend/`

Python FastAPI，端口 18321。

#### 入口和基础设施

| 文件 | 职责 |
|---|---|
| `main.py` | FastAPI 应用入口。注册所有路由、初始化所有服务、管理生命周期 |
| `event_bus.py` | 进程内事件总线。后端服务发布事件 → WebSocket Hub 订阅 → 推送到前端 |
| `db.py` | SQLite 数据库管理（aiosqlite 异步），定义表结构，提供连接 |
| `interaction.py` | `WebInteraction` 类，替代原来 CLI 的 `input()`，通过事件总线和前端交互 |
| `requirements.txt` | Python 依赖列表 |

#### API 路由 — `api/`

每个文件对应一组 REST 端点，通过 `prefix="/api"` 挂载：

| 文件 | 路由前缀 | 功能 |
|---|---|---|
| `project.py` | `/api/project/` | 项目启动、确认、暂停 |
| `task.py` | `/api/tasks` | 任务列表、任务对话 |
| `mcp.py` | `/api/mcp/` | MCP 连接状态查询、连接/断开/重连 |
| `chat.py` | `/api/ai/` | AI 侧栏对话 |
| `config.py` | `/api/config/` | 配置读写（LLM、路径、应用） |
| `agent.py` | `/api/agents` | Agent/Crew 的 CRUD |
| `document.py` | `/api/docs/` | 文档树浏览、文件内容获取 |
| `hardware.py` | `/api/hardware/` | 硬件监控数据 |
| `ws.py` | `/ws` | WebSocket Hub，转发事件总线的事件到前端 |

#### 服务层 — `services/`

业务逻辑都在这里，API 层只做参数校验和调用转发：

| 文件 | 职责 |
|---|---|
| `harness_svc.py` | **核心服务**。管理 CrewAI Harness 的生命周期（启动/暂停/恢复） |
| `task_svc.py` | 任务调度和并发管理 |
| `mcp_svc.py` | MCP 连接池管理、心跳检测 |
| `ai_svc.py` | AI 对话服务，直连 LLM |
| `agent_svc.py` | Agent/Crew 的 YAML 配置读写 |
| `config_svc.py` | 应用配置读写和热重载 |
| `log_svc.py` | 结构化日志收集和实时流 |
| `hardware_svc.py` | 硬件监控（用 psutil 采集 CPU/内存） |
| `compression_svc.py` | 上下文压缩和技能池管理 |
| `doc_svc.py` | 文档浏览和搜索 |

#### 数据模型 — `models/`

| 文件 | 职责 |
|---|---|
| `schemas.py` | Pydantic DTO（请求/响应的数据结构），包括统一的 `ApiResponse` 包装 |
| `db_models.py` | 数据库表结构定义 |

#### 核心代码引用 — `core/`

这个目录是空的（只有 README）。后端不复制 CrewAI 源码，而是通过 `sys.path` 引用 `src/crewai_workflow/` 下的现有代码。

---

## 四、数据流：前后端怎么协作

### 4.1 实时推送（WebSocket）

```
后端服务 → EventBus.publish() → WebSocket Hub → 前端 useWebSocket hook → 分发到各 Store → 组件自动更新
```

例如任务进度更新：
1. `harness_svc` 执行任务，调用 `event_bus.publish("task.progress", {...})`
2. `ws.py` 的 WebSocket Hub 订阅了所有事件，把消息推送给所有连接的前端
3. 前端 `useWebSocket.ts` 收到消息，根据 `type` 前缀分发到 `useTaskStore`
4. `TaskPage` 组件订阅了 `useTaskStore`，自动重新渲染

### 4.2 主动请求（REST API）

```
前端组件 → fetch("http://localhost:18321/api/xxx") → 后端 API 路由 → 调用 Service → 返回 JSON
```

所有响应统一格式：`{"ok": true, "data": ...}` 或 `{"ok": false, "error": "..."}`

### 4.3 全量同步（WebSocket 重连后）

前端 WebSocket 连接成功后，会请求 `GET /api/state/snapshot` 获取全量状态快照，写入各 Store，确保断线重连后数据一致。

---

## 五、运行时数据 — `data/`

| 路径 | 内容 |
|---|---|
| `data/db/mycrew_desktop.db` | SQLite 数据库（对话历史、技能池、日志、项目记录） |
| `data/config/app_config.yaml` | 应用配置文件 |
| `data/logs/` | 日志文件 |
| `data/cache/mcp_health/` | MCP 心跳检测缓存 |

---

## 六、开发记录 — `memory/`

按开发阶段记录的笔记，了解项目是怎么一步步搭建的：

| 文件 | 阶段 |
|---|---|
| `phase1_backend_core.md` | 后端核心：事件总线、数据库、Harness 服务 |
| `phase2_frontend_layout.md` | 前端布局和核心页面 |
| `phase3_tauri_shell.md` | Tauri 壳层集成 |
| `phase4_extended_features.md` | 扩展功能：MCP、AI 对话、文档中心等 |

---

## 七、快速上手

### 启动开发环境

```bash
# 终端 1: 启动后端
cd pack/backend
python main.py
# → http://localhost:18321

# 终端 2: 启动前端
cd pack/frontend
pnpm dev
# → http://localhost:5173
```

打开浏览器访问 `http://localhost:5173` 即可看到界面。

### 我想改 XX，应该改哪个文件？

| 我想... | 改这里 |
|---|---|
| 改页面布局 | `frontend/src/components/layout/` |
| 加一个新页面 | `frontend/src/pages/` 新建 + `App.tsx` 加路由 |
| 改某个页面的内容 | `frontend/src/pages/XxxPage.tsx` 和对应的 `components/xxx/` |
| 加一个新的后端 API | `backend/api/` 新建路由 + `backend/services/` 新建服务 + `main.py` 注册 |
| 改数据库表结构 | `backend/db.py` 的 `SCHEMA_SQL` |
| 改 WebSocket 事件处理 | 后端发布：对应 service 里的 `event_bus.publish()`；前端接收：`hooks/useWebSocket.ts` 的 `dispatch()` |
| 改应用窗口配置 | `src-tauri/tauri.conf.json` |

---

## 八、关键约定

1. **API 响应格式**：所有接口返回 `{"ok": true/false, "data": ..., "error": "..."}`
2. **WebSocket 消息格式**：`{"type": "domain.action", "data": {...}}`，domain 有 project/task/mcp/ai/agent/log/hardware
3. **不复制核心代码**：`backend/core/` 是空的，通过 `sys.path` 引用 `src/crewai_workflow/`
4. **不用 `input()`**：所有用户交互通过 `InteractionProvider` 接口，桌面端用 `WebInteraction` 实现
5. **状态管理**：每个领域一个 Zustand store，WebSocket 事件自动更新 store，组件订阅 store 自动渲染
