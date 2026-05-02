# MyCrew Desktop - Implementation Guide

> 本文档是实施蓝图，供后续 Agent 按图施工。架构设计详见 `../docs/desktop_architecture.md`。

## 1. 项目概述

将现有 `crewai_workflow` CLI 工具迁移为 Tauri 2.0 + React + FastAPI 桌面应用。

**核心原则**：不重写 CrewAI 核心逻辑，将 `harness.py`、`factory.py`、`planner.py` 等作为服务层直接复用。

## 2. 环境准备

```bash
# 1. 安装 Rust (Tauri 依赖)
winget install Rustlang.Rustup
rustup default stable

# 2. 安装 pnpm
npm install -g pnpm

# 3. 安装 Tauri CLI
cargo install tauri-cli --version "^2"

# 4. 安装前端依赖
cd pack/frontend && pnpm install

# 5. 安装后端依赖
cd pack/backend && uv pip install -r requirements.txt
```

## 3. 技术栈

| 层 | 技术 | 版本 |
|---|---|---|
| 桌面壳层 | Tauri | 2.x |
| 前端 | React 19 + TypeScript + Vite | 6.x |
| UI 组件 | Shadcn/ui + Tailwind CSS 4 | latest |
| 状态管理 | Zustand | 5.x |
| 实时通信 | WebSocket (原生) | - |
| 后端 | FastAPI + Uvicorn | 0.115+ |
| 数据库 | SQLite (aiosqlite) | - |
| Python 打包 | PyInstaller | 6.x |

## 4. 目录结构与文件清单

```
pack/
├── src-tauri/                  # Tauri 壳层 (Rust)
│   ├── Cargo.toml              # Rust 依赖
│   ├── tauri.conf.json         # Tauri 配置 (窗口/sidecar/权限)
│   ├── build.rs                # Tauri 构建脚本
│   ├── src/
│   │   └── main.rs             # 窗口管理 + sidecar 生命周期
│   └── icons/                  # 应用图标
│
├── frontend/                   # React 前端
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.tsx            # React 入口
│       ├── App.tsx             # 根组件 + 路由
│       ├── components/
│       │   ├── layout/
│       │   │   ├── AppShell.tsx        # 四区域主布局壳
│       │   │   ├── Sidebar.tsx         # 左侧导航栏
│       │   │   ├── LogBar.tsx          # 底部日志条 (收起/展开)
│       │   │   └── AISidebarShell.tsx  # 右侧 Logo 栏 + 对话窗口容器
│       │   ├── dashboard/
│       │   │   ├── TaskOverview.tsx     # 任务概览卡片 (分数进度)
│       │   │   ├── StatusMonitor.tsx    # MCP/API/硬件状态
│       │   │   ├── QuickActions.tsx     # 快速操作按钮组
│       │   │   └── RecentList.tsx       # 最近完成列表
│       │   ├── task/
│       │   │   ├── InstructionPicker.tsx    # 步骤①: 指令文件选择
│       │   │   ├── PlannerDAG.tsx          # 步骤②: Planner 子窗口 DAG
│       │   │   ├── TaskWindow.tsx          # 单个任务子窗口 (可编辑)
│       │   │   ├── ExecutionView.tsx       # 步骤④: 执行视图
│       │   │   ├── TaskDAGList.tsx         # 左栏 DAG 节点列表
│       │   │   ├── TaskDetail.tsx          # 右栏任务详情
│       │   │   ├── AgentOutput.tsx         # Agent 输出流 (含 Thinking 开关)
│       │   │   ├── DeliverableList.tsx     # 交付物清单
│       │   │   └── AgentChatPanel.tsx      # 卡顿/暂停时与 Agent 对话
│       │   ├── employee/
│       │   │   ├── AgentCard.tsx        # Agent 卡片
│       │   │   ├── CrewCard.tsx         # Crew 卡片
│       │   │   ├── AgentEditor.tsx      # Agent 配置编辑 (YAML + 表单)
│       │   │   └── SkillPoolView.tsx    # 技能积累标签展示
│       │   ├── document/
│       │   │   ├── FileBrowser.tsx      # 左栏文件浏览器
│       │   │   └── FilePreview.tsx      # 右栏文件预览
│       │   ├── settings/
│       │   │   ├── MCPPanel.tsx         # MCP 连接管理
│       │   │   ├── MCPCard.tsx          # 单个 MCP 卡片
│       │   │   ├── ConfigEditor.tsx     # YAML 配置编辑器 (Monaco)
│       │   │   └── SettingsTabs.tsx     # 标签页切换
│       │   ├── ai-sidebar/
│       │   │   ├── LogoBar.tsx          # AI Logo 纵列
│       │   │   ├── ChatPanel.tsx        # 对话面板
│       │   │   ├── ReferenceFiles.tsx   # 参考文档标签
│       │   │   └── ThinkingToggle.tsx   # Thinking 开关
│       │   ├── log-bar/
│       │   │   ├── CollapsedBar.tsx     # 收起状态单行
│       │   │   ├── ExpandedPanel.tsx    # 展开状态日志面板
│       │   │   └── LogEntry.tsx         # 单条日志渲染
│       │   └── common/
│       │       ├── Modal.tsx            # 通用模态框
│       │       ├── Toast.tsx            # Toast 通知
│       │       ├── ProgressFraction.tsx # 分数进度 (3/7)
│       │       └── StatusDot.tsx        # 状态圆点 (●/○/◐)
│       ├── pages/
│       │   ├── HomePage.tsx        # 首页(仪表盘)
│       │   ├── TaskPage.tsx        # 任务管理
│       │   ├── EmployeePage.tsx    # 员工管理
│       │   ├── DocumentPage.tsx    # 文档中心
│       │   ├── SettingsPage.tsx    # 系统设置
│       │   ├── VersionPage.tsx     # 版本信息
│       │   └── UserPage.tsx        # 用户中心 (预留)
│       ├── stores/
│       │   ├── useProjectStore.ts
│       │   ├── useTaskStore.ts
│       │   ├── useMCPStore.ts
│       │   ├── useAIStore.ts
│       │   ├── useAgentStore.ts
│       │   ├── useDocStore.ts
│       │   ├── useConfigStore.ts
│       │   ├── useLogStore.ts
│       │   ├── useUIStore.ts
│       │   └── useHardwareStore.ts
│       ├── hooks/
│       │   ├── useWebSocket.ts     # 全局 WS + 事件分发
│       │   └── useApi.ts           # REST API 封装
│       ├── types/
│       │   ├── project.ts
│       │   ├── task.ts
│       │   ├── mcp.ts
│       │   ├── agent.ts
│       │   ├── chat.ts
│       │   └── events.ts           # WebSocket 事件类型
│       └── styles/
│           └── globals.css
│
├── backend/                    # Python 后端 (FastAPI)
│   ├── main.py                 # FastAPI app + Uvicorn 启动
│   ├── event_bus.py            # 进程内事件总线
│   ├── db.py                   # SQLite 管理 (aiosqlite)
│   ├── interaction.py          # InteractionProvider (替代 input())
│   ├── requirements.txt
│   ├── api/
│   │   ├── __init__.py
│   │   ├── project.py          # POST /api/project/start, /confirm, /pause
│   │   ├── task.py             # GET /api/tasks, POST /api/task/chat
│   │   ├── mcp.py              # GET /api/mcp/status, POST /api/mcp/connect
│   │   ├── chat.py             # POST /api/ai/send (AI 侧栏)
│   │   ├── config.py           # GET/PUT /api/config/{category}
│   │   ├── agent.py            # CRUD /api/agents, /api/crews
│   │   ├── document.py         # GET /api/docs/tree, /api/docs/content
│   │   ├── hardware.py         # GET /api/hardware/stats
│   │   └── ws.py               # WebSocket Hub (/ws)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── harness_svc.py      # Harness 生命周期管理
│   │   ├── task_svc.py         # 任务调度 + 并发管理
│   │   ├── mcp_svc.py          # MCP 连接池 + 心跳
│   │   ├── ai_svc.py           # AI 对话 (直连 LLM)
│   │   ├── agent_svc.py        # Agent/Crew YAML CRUD
│   │   ├── config_svc.py       # 配置读写 + 热重载
│   │   ├── log_svc.py          # 结构化日志 + 实时流
│   │   ├── hardware_svc.py     # 硬件监控 (psutil)
│   │   ├── compression_svc.py  # 上下文压缩 + 技能池
│   │   └── doc_svc.py          # 文档浏览 + 搜索
│   ├── core/                   # → 软链接或 sys.path 指向现有 crewai_workflow
│   │   └── README.md           # 说明: 不复制代码, 通过 sys.path 引用
│   ├── models/
│   │   ├── __init__.py
│   │   ├── schemas.py          # Pydantic DTO (请求/响应)
│   │   └── db_models.py        # SQLite 表结构
│   └── utils/
│       ├── __init__.py
│       └── token_counter.py    # Token 计数工具
│
├── data/                       # 运行时数据
│   ├── config/
│   │   └── app_config.yaml     # 应用配置
│   ├── db/                     # SQLite 数据库
│   ├── logs/                   # 日志文件
│   │   └── archive/            # 归档日志
│   └── cache/
│       └── mcp_health/         # MCP 心跳缓存
│
├── IMPLEMENTATION_GUIDE.md     # 本文件
├── BUILD.md                    # 构建和打包指南
└── CLAUDE.md                   # Agent 实施规范
```

## 5. 实施顺序

### Phase 0: 脚手架 (当前已完成)
- [x] 目录结构
- [x] 配置文件 (package.json, Cargo.toml, tauri.conf.json, requirements.txt 等)
- [x] 占位文件和接口定义

### Phase 1: 后端核心 (P0)
优先级最高，前端依赖后端 API。

```
顺序:
1. backend/event_bus.py          — 事件总线 (其他服务都依赖)
2. backend/interaction.py        — InteractionProvider (替代 input())
3. backend/db.py                 — SQLite 初始化
4. backend/models/schemas.py     — Pydantic DTO 定义
5. backend/models/db_models.py   — 数据库表结构
6. backend/api/ws.py             — WebSocket Hub
7. backend/main.py               — FastAPI app 组装
8. backend/services/harness_svc.py — Harness 服务 (核心!)
9. backend/services/task_svc.py    — 任务调度
10. backend/services/log_svc.py    — 日志服务
11. backend/api/project.py         — 项目 API
12. backend/api/task.py            — 任务 API
```

### Phase 2: 前端布局 + 核心页面 (P0)
```
顺序:
1. frontend/src/main.tsx + App.tsx       — React 入口 + 路由
2. components/layout/*                   — 四区域布局壳
3. stores/useUIStore.ts                  — UI 全局状态
4. hooks/useWebSocket.ts                 — WS 连接 + 事件分发
5. pages/HomePage.tsx + dashboard/*      — 仪表盘
6. pages/TaskPage.tsx + task/*           — 任务管理 (最核心)
7. pages/SettingsPage.tsx + settings/*   — 设置
```

### Phase 3: Tauri 壳层 (P0)
```
1. src-tauri/src/main.rs         — sidecar 启动 + 窗口管理
2. src-tauri/tauri.conf.json     — 已配置, 验证 sidecar 路径
```

### Phase 4: 扩展功能 (P1)
```
- backend/services/mcp_svc.py         — MCP 连接池
- backend/services/ai_svc.py          — AI 对话
- backend/services/compression_svc.py — 上下文压缩
- components/ai-sidebar/*             — AI 侧栏
- components/employee/*               — 员工管理
- components/document/*               — 文档中心
```

### Phase 5: 打包发布 (P2)
```
- PyInstaller 打包后端
- Tauri build 生成 .msi
- 测试安装包
```

## 6. 关键接口约定

### 6.1 WebSocket 事件格式

所有 WS 消息统一为 JSON：
```json
{
  "type": "task.progress",
  "data": {
    "project_id": "not_guilty_20260501",
    "task_id": "T003",
    "status": "executing",
    "completed": 3,
    "total": 7,
    "output_preview": "正在分析 workflow..."
  }
}
```

### 6.2 REST API 约定

- 基础路径: `http://localhost:18321/api/`
- 所有响应统一包装: `{"ok": true, "data": {...}}` 或 `{"ok": false, "error": "..."}`
- 分页: `?page=1&size=20`

### 6.3 InteractionProvider 接口

替代所有 `input()` 调用的核心接口：

```python
class InteractionProvider(Protocol):
    async def prompt_choice(self, prompt: str, options: list[str]) -> str: ...
    async def prompt_text(self, prompt: str) -> str: ...
    async def prompt_confirm(self, prompt: str) -> bool: ...

class CLIInteraction(InteractionProvider):
    """CLI 模式: 直接使用 input()"""

class WebInteraction(InteractionProvider):
    """桌面模式: 发布事件 → 等待前端回传"""
```

### 6.4 核心代码引用方式

```python
# backend/core/ 不复制源码, 通过 sys.path 引用
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from crewai_workflow.harness import Harness, ProjectState
from crewai_workflow.planner import Planner
from crewai_workflow.crews.factory import CrewFactory
from crewai_workflow.llm_factory import make_llm
from crewai_workflow.mcp_config import get_agent_mcps
```

## 7. input() 替换清单

共 14 处 `input()` 调用需替换：

| 文件 | 行号 | 场景 | InteractionProvider 方法 |
|---|---|---|---|
| harness.py | 330 | REVIEW 选择 (a/e/r) | `prompt_choice("请选择", ["approve","edit","reject"])` |
| harness.py | 343 | 修改意见输入 | `prompt_text("请输入修改意见")` |
| harness.py | 451 | PAUSED_ENV 选择 (r/s/c) | `prompt_choice("请选择", ["retry","skip","chat"])` |
| harness.py | 486 | PAUSED_MANUAL 选择 | `prompt_choice(...)` |
| harness.py | 488 | 手动修复确认 | `prompt_confirm("修复完成?")` |
| harness.py | 515 | 选择任务编号 | `prompt_text("编号")` |
| harness.py | 958 | Agent 对话指导 | `prompt_text("指导")` |
| main.py | 140 | 主菜单选择 | 桌面端不使用, 由 UI 路由替代 |
| main.py | 222 | 指令选择 | UI 文件选择器替代 |
| main.py | 237 | 检查点路径 | UI 文件选择器替代 |
| main.py | 249 | 指令文件路径 | UI 文件选择器替代 |
| main.py | 317 | 子菜单选择 | UI 路由替代 |
| main.py | 470 | 按 Enter 继续 | 自动跳过 |
| permissions.py | 189 | 权限审批 | `prompt_confirm("Approve?")` |

## 8. 数据库 Schema

```sql
-- 对话历史
CREATE TABLE chat_sessions (
    id TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    source TEXT NOT NULL,          -- 'ai_sidebar' | 'agent_chat'
    title TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES chat_sessions(id),
    role TEXT NOT NULL,             -- 'user' | 'assistant' | 'system'
    content TEXT NOT NULL,
    token_count INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 技能积累池
CREATE TABLE skill_pool (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL,
    task_id TEXT,
    tags TEXT NOT NULL,             -- JSON array
    summary TEXT NOT NULL,
    token_before INTEGER,
    token_after INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 结构化日志 (热存储)
CREATE TABLE logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    level TEXT NOT NULL,
    module TEXT NOT NULL,
    project_id TEXT,
    task_id TEXT,
    message TEXT NOT NULL
);

-- 项目执行历史
CREATE TABLE project_runs (
    id TEXT PRIMARY KEY,
    instruction_file TEXT NOT NULL,
    project_name TEXT NOT NULL,
    state TEXT NOT NULL,
    task_total INTEGER DEFAULT 0,
    task_completed INTEGER DEFAULT 0,
    started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at DATETIME,
    output_dir TEXT
);
```
