# CrewAI Desktop 架构设计文档

## 1. 执行摘要

将现有 CrewAI CLI 工作流（`crewai_workflow`）迁移至独立桌面应用。核心诉求：

| CLI 痛点 | 桌面方案 |
|---|---|
| `input()` 阻塞式交互，无法并行 | WebSocket 驱动的异步 UI |
| MCP 断连只能看日志 | 实时心跳面板 + 自动重连 |
| 无法在流程外与 LLM 对话 | 独立对话窗口，直连 LLM API |
| 单任务串行执行 | 优先级队列 + 并发调度 |
| 日志散落在文件中 | 结构化日志实时流 |

**设计原则**：不重写 CrewAI 核心逻辑，将现有 `harness.py`、`factory.py`、`mcp_config.py` 等模块作为服务层直接复用，上层加网关 + UI。

---

## 2. 技术栈选型

### 2.1 选型矩阵

| 维度 | 方案 A: Tauri + React | 方案 B: Electron + React | 方案 C: PyQt6 |
|---|---|---|---|
| 打包体积 | ~8 MB | ~150 MB+ | ~50 MB |
| UI 迭代速度 | 快（HMR） | 快（HMR） | 慢（需编译） |
| Python 集成 | Sidecar 进程 | Sidecar 进程 | 原生 |
| 桌面能力 | 系统托盘/通知/自动更新 | 全功能 | 基础 |
| 额外工具链 | Rust（仅壳层） | Node.js | 无 |
| 社区生态 | 快速增长 | 成熟 | 稳定但 UI 库少 |

### 2.2 最终方案：Tauri 2.0 + React + FastAPI

**理由**：

1. **频繁迭代** → React + Vite HMR，UI 改动秒级生效，远优于 PyQt 的编译-重启循环。
2. **打包体积** → Tauri 使用系统 WebView（Windows 上是 WebView2，Win10+ 预装），壳层 ~5 MB，加上 Python sidecar 后总体积远小于 Electron。
3. **Python 原生** → FastAPI 作为后端进程，CrewAI 逻辑零改动复用。Tauri 2.0 原生支持 sidecar 进程管理，启动/关闭生命周期由壳层托管。
4. **桌面能力** → Tauri 2.0 支持系统托盘、原生通知、自动更新、多窗口，满足所有桌面需求。
5. **Rust 成本可控** → 只用 Tauri 脚手架代码（~100 行），不写业务逻辑，所有业务在 Python 层。

### 2.3 技术栈清单

```
桌面壳层:  Tauri 2.0 (Rust, 仅脚手架)
前端:      React 19 + TypeScript + Vite
UI 组件:   Shadcn/ui + Tailwind CSS
状态管理:  Zustand
实时通信:  WebSocket (原生)
后端:      FastAPI + Uvicorn (async)
任务队列:  asyncio.PriorityQueue (进程内)
数据存储:  SQLite (aiosqlite)
配置:      YAML (现有格式兼容)
打包:      Tauri CLI + PyInstaller (Python sidecar)
```

---

## 3. 系统架构

### 3.1 架构总览

```mermaid
graph TB
    subgraph Desktop["Tauri 桌面壳层"]
        subgraph UI["UI 层 (React)"]
            Dashboard[仪表盘]
            MCPPanel[MCP 监控面板]
            TaskManager[任务管理器]
            ChatWindow[独立对话窗口]
            ConfigEditor[配置编辑器]
            LogViewer[日志查看器]
        end
    end

    subgraph Backend["Python 后端进程 (FastAPI)"]
        subgraph Gateway["网关层"]
            REST[REST API]
            WS[WebSocket Hub]
        end

        subgraph Service["服务层"]
            HarnessSvc[Harness 服务]
            MCPSvc[MCP 管理服务]
            TaskSvc[任务调度服务]
            ChatSvc[对话服务]
            ConfigSvc[配置服务]
            LogSvc[日志服务]
        end

        subgraph Core["核心层 (现有代码)"]
            Harness[harness.py]
            Factory[factory.py]
            Planner[planner.py]
            QA[qa.py]
            MCPConfig[mcp_config.py]
            LLMFactory[llm_factory.py]
        end

        subgraph Data["数据层"]
            SQLite[(SQLite)]
            YAMLConfig[YAML 配置]
            FileStore[文件系统]
        end
    end

    UI <-->|WebSocket + REST| Gateway
    Gateway --> Service
    Service --> Core
    Service --> Data
    Core --> MCPServers["MCP Servers\n(Blender/ComfyUI/Filesystem)"]
    Core --> LLMAPIs["LLM APIs\n(Dashscope/ZhipuAI)"]
```

### 3.2 各层职责

| 层级 | 职责 | 技术 | 边界规则 |
|---|---|---|---|
| **UI 层** | 渲染、用户交互、本地状态 | React + Zustand | 不含业务逻辑，所有数据从后端获取 |
| **网关层** | 路由分发、协议转换、事件广播 | FastAPI Router + WebSocket | 无状态，不持有业务对象 |
| **服务层** | 业务编排、生命周期管理 | Python async 类 | 封装核心层，对上暴露 DTO |
| **核心层** | CrewAI 执行逻辑（现有代码） | harness/factory/planner/qa | 不改动，仅替换 input() 为事件回调 |
| **数据层** | 持久化、配置读写 | SQLite + YAML + 文件系统 | 统一通过 Repository 访问 |

### 3.3 进程模型

```mermaid
graph LR
    Tauri["Tauri 主进程\n(Rust, 窗口管理)"]
    WebView["WebView 渲染进程\n(React UI)"]
    Python["Python Sidecar\n(FastAPI + CrewAI)"]
    MCP1["MCP: Blender"]
    MCP2["MCP: ComfyUI"]
    MCP3["MCP: Filesystem"]

    Tauri --> WebView
    Tauri -->|"sidecar 生命周期管理"| Python
    WebView <-->|"localhost WebSocket/REST"| Python
    Python -->|"stdio"| MCP1
    Python -->|"stdio"| MCP2
    Python -->|"stdio"| MCP3
```

Tauri 主进程负责：启动/关闭 Python sidecar、窗口管理、系统托盘、原生通知。Python sidecar 是独立进程，通过 localhost 端口与 WebView 通信。

---

## 4. 模块详细设计

### 4.1 MCP 监控模块

**现状**：`mcp_config.py` 的 `scan_all_mcps()` 是一次性扫描，无持续监控。MCP 连接在 CrewAI Agent 执行时按需建立，执行后销毁。

**设计目标**：连接保活、心跳检测、自动重连、状态实时推送。

```mermaid
stateDiagram-v2
    [*] --> Disconnected
    Disconnected --> Connecting: connect()
    Connecting --> Connected: 握手成功
    Connecting --> Disconnected: 超时/失败
    Connected --> Heartbeat: 心跳定时器
    Heartbeat --> Connected: pong 正常
    Heartbeat --> Reconnecting: pong 超时
    Reconnecting --> Connected: 重连成功
    Reconnecting --> Disconnected: 超过最大重试
    Connected --> Disconnected: 主动断开
```

**核心设计**：

- **MCPConnectionPool**：管理所有 MCP Server 的连接实例，每个 MCP 一个连接槽位
- **心跳机制**：每 30 秒对已连接的 MCP 发送轻量级 `tools/list` 请求作为心跳探测
- **自动重连**：指数退避（2s → 4s → 8s → 16s），最大重试 5 次
- **状态广播**：连接状态变化时通过 WebSocket 推送到前端，UI 实时更新面板颜色（绿/黄/红）
- **按需保活策略**：仅保活用户在配置中标记为 `keep_alive: true` 的 MCP（如 Filesystem），其余仍按需连接
- **与现有代码的关系**：不改动 `mcp_config.py` 的工厂函数，MCPConnectionPool 在其上层包装，CrewAI Agent 执行时从 Pool 获取已有连接而非每次新建

### 4.2 并发任务管理模块

**现状**：`harness.py` 的 `DependencyResolver` 支持 DAG 拓扑排序，但 `_execute_tasks()` 串行执行每个任务。

**设计目标**：支持多项目并行、单项目内 DAG 并发、资源冲突检测。

```mermaid
graph TB
    subgraph TaskScheduler["任务调度器"]
        PQ["优先级队列\n(asyncio.PriorityQueue)"]
        RL["资源锁管理器\n(ResourceLockManager)"]
        WP["Worker 池\n(asyncio.Semaphore)"]
    end

    subgraph Projects["项目实例"]
        P1["Project A\n(Harness 实例 1)"]
        P2["Project B\n(Harness 实例 2)"]
    end

    PQ -->|"出队"| WP
    WP -->|"分配 worker"| P1
    WP -->|"分配 worker"| P2
    P1 -->|"申请锁"| RL
    P2 -->|"申请锁"| RL
```

**核心设计**：

- **优先级定义**：`CRITICAL(0) > HIGH(1) > NORMAL(2) > LOW(3)`，同优先级按入队时间 FIFO
- **Worker 池**：`asyncio.Semaphore(max_concurrent)`，默认 `max_concurrent=2`（受限于 LLM API 并发和本机 MCP 进程数）
- **资源锁管理器（ResourceLockManager）**：
  - 锁粒度：`project_root` 路径级别。同一 Unity 项目目录不允许两个任务同时写入
  - MCP 进程锁：Blender/ComfyUI 同一时间只允许一个任务使用（单实例进程）
  - 锁类型：读共享 / 写排他
- **资源索引**：每个任务声明所需资源（`required_resources: [filesystem:write, comfyui:exclusive]`），调度器在出队前检查资源可用性，不可用则跳过等待下一个
- **与现有代码的关系**：每个 `Harness` 实例仍然是独立的状态机，TaskScheduler 在其上层管理多个 Harness 实例的生命周期。单个 Harness 内部的 DAG 串行逻辑不改动（CrewAI 的 Agent 执行本身不支持真正的进程内并发）

### 4.3 独立对话窗口

**现状**：所有 LLM 调用都通过 CrewAI 的 Agent → Task → Crew 链路，无法脱离流程直接与 LLM 对话。

**设计目标**：提供独立于 CrewAI 流程的 Direct LLM API 调用窗口。

```mermaid
sequenceDiagram
    participant User
    participant ChatUI as 对话窗口 (React)
    participant ChatSvc as ChatService (FastAPI)
    participant LLM as LLM API (Dashscope/ZhipuAI)

    User->>ChatUI: 输入消息
    ChatUI->>ChatSvc: POST /api/chat/send
    ChatSvc->>LLM: streaming chat completion
    LLM-->>ChatSvc: SSE token stream
    ChatSvc-->>ChatUI: WebSocket 逐 token 推送
    ChatUI-->>User: 实时显示
```

**核心设计**：

- **不经过 CrewAI**：直接调用 `llm_factory.make_llm(model)` 获取 LLM 实例，使用其底层 OpenAI-compatible client 发送请求，绕过 CrewAI 的 Agent/Task 封装
- **多会话管理**：支持同时打开多个对话标签页，每个标签页独立的 `messages[]` 上下文
- **模型切换**：下拉菜单选择 `qwen-plus / qwen-max / glm-5.1` 等，实时切换
- **上下文注入**：可选将当前项目的 PRD、任务进度、Agent 输出注入为 system prompt，辅助用户在对话中分析项目状态
- **流式输出**：后端 SSE/WebSocket 逐 token 推送，前端逐字渲染
- **对话持久化**：SQLite 存储历史对话记录，支持搜索和回顾

### 4.4 日志与监控模块

**现状**：`_TeeWriter` 将 stdout 同时写入文件，结构化程度低。

**核心设计**：

- **结构化日志**：所有模块使用 Python `logging` + JSON Formatter，每条日志包含 `timestamp / level / module / project_id / task_id / message`
- **实时流推送**：`LogService` 维护一个 `asyncio.Queue`，日志 Handler 将记录写入队列，WebSocket Hub 将队列内容广播到前端
- **过滤与搜索**：前端支持按 level / module / project 过滤，按关键词搜索
- **日志分级存储**：
  - 热日志（7 天）：SQLite `logs` 表，支持实时查询
  - 冷日志（归档）：压缩为 `.log.gz` 文件，按日期-项目归档

---

## 5. 前端界面交互设计

### 5.1 整体布局

四区域 + 底部日志条布局。打包后 API/MCP 连接状态由后端服务持续维护，不再需要启动时的 preflight 检测。

```
┌──────────────────────────────────────────────────────────────────────────┐
│  ◉ MyCrew Desktop                                        ─  □  ✕      │
├──────┬────────────────────────────────────────┬───────────┬──────┤
│      │                                        │           │      │
│  ⌂   │                                        │           │ [CC] │
│ 首页 │                                        │           │      │
│      │                                        │           │[GPT] │
│  ☐   │                                        │  AI 对话   │      │
│ 任务 │          主 内 容 区 域                  │   窗口     │[Qwen]│
│      │       (仪表盘 / 路由页面)               │  (可折叠)  │      │
│  ⊞   │                                        │           │[GLM] │
│ 员工 │  ┌──────────┐ ┌────────┐ ┌─────────┐  │ · 流式对话 │      │
│      │  │ 任务进度  │ │MCP/API │ │硬件参数  │  │ · 多文件   │ [DS] │
│  ≡   │  │ 3/7 完成  │ │ ● ● ○ │ │CPU 12%  │  │   索引参考 │      │
│ 文档 │  └──────────┘ └────────┘ └─────────┘  │ · 可切换   │ ··· │
│      │                                        │   Thinking │      │
│  ⚙   │                                        │           │      │
│ 设置 │                                        │           │      │
│ ──── │                                        │           │      │
│  i   │                                        │           │      │
│ 版本 │                                        │           │      │
│  ☺   │                                        │           │      │
│ 用户 │                                        │           │      │
├──────┴────────────────────────────────────────┴───────────┴──────┤
│ ▸ [14:23:05] comfyui_agent 正在生成角色立绘...           ▲ 展开  │
└──────────────────────────────────────────────────────────────────────────┘
```

**布局规则**：

- **左侧导航栏**（固定宽度 64px 图标模式 / 200px 展开模式）：
  - **首页**：仪表盘总览，应用启动默认页
  - **任务**：任务选择列表 + 任务详情视图（含 Planner 子窗口编排、执行监控）
  - **员工**：卡片式管理 Agents 与 Crews
  - **文档**：统一管理所有 Log、Markdown 输出、QA 报告等文档
  - **设置**：系统级配置（MCP 连接管理、LLM 提供商、路径配置、应用参数）
  - 分隔线下方为低频入口：
  - **版本**：版本号、更新日志，根据后台更新配置展示可用更新通知
  - **用户**：用户中心入口（用户级偏好配置，暂做入口预留）
  - 当前页面高亮，未读通知以角标显示，鼠标悬停或点击锁定展开

- **主内容区域**：占据中央空间，各页面通过路由切换。仪表盘为默认视图，展示多任务进度（分数形式）、新建任务按钮、MCP/API 连接状态、CPU/GPU/关键硬件参数

- **右侧 AI Logo 栏**（固定宽度 48px）：纵向排列 AI 提供商图标——ClaudeCode、GPT、Qwen、GLM、Deepseek 等。点击 Logo 后紧贴 Logo 栏向左展开 AI 对话窗口。当前选中 Logo 高亮

- **AI 对话窗口**（宽度 360px，默认折叠隐藏）：与选中 AI 模型直接对话（不经过 CrewAI Agent 链路）。支持多文件索引作为参考文档注入上下文、流式逐 token 输出。Thinking 过程默认关闭以减少 token 消耗，可手动开启。点击不同 Logo 切换模型，每个模型的对话上下文独立

- **底部日志条**（默认单行 32px）：常驻显示最新一条日志摘要（时间戳 + 模块 + 消息）。点击 `▲ 展开` 或快捷键 `Ctrl+`` 向上拉起完整日志面板，可拖拽调整高度（最大占屏幕 60%），支持实时滚动、按级别/模块/项目过滤、关键词搜索

**关键设计变更**（相对原 CLI）：
- 不再进行启动时的 preflight MCP/API 检测——打包为桌面应用后，连接状态由后端服务持续维护并通过仪表盘实时展示
- 移除 `input()` 阻塞交互——所有用户决策改为 WebSocket 事件驱动的异步 UI 交互

### 5.2 首页（仪表盘）

仪表盘是应用启动默认页面，提供全局状态概览和快速操作入口。

```
┌─────────────────────────────────────────────────────────────────┐
│  首页                                           [+ 新建任务]     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌───── 任务概览 ──────────────────────────────────────────┐    │
│  │                                                         │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │    │
│  │  │  执行中  2   │  │  已暂停  1   │  │  已完成  12  │     │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘     │    │
│  │                                                         │    │
│  │  ▶ Not Guilty 美术资产       3/7 完成   ██░░ 43%       │    │
│  │    T003 comfyui_agent 运行中 (02:31)   [详情] [对话]   │    │
│  │                                                         │    │
│  │  ▶ Mercy 场景搭建             1/4 完成   █░░░ 25%       │    │
│  │    T002 level_designer 运行中  [详情]                   │    │
│  │                                                         │    │
│  │  ⏸ Project_C 角色设计         5/5 完成   待确认         │    │
│  │    等待用户确认 QA 报告        [继续] [对话]             │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                 │
│  ┌── 状态监控 ─────────────────────────────────────────────┐    │
│  │                                                         │    │
│  │  MCP 连接:                                              │    │
│  │  ● Filesystem 正常 (12ms)    ● ComfyUI 正常 (45ms)     │    │
│  │  ○ Blender 未连接            ● Tavily 正常 (210ms)      │    │
│  │                                                         │    │
│  │  API 状态:                                              │    │
│  │  ● Dashscope 正常            ● ZhipuAI 正常             │    │
│  │                                                         │    │
│  │  硬件:                                                   │    │
│  │  CPU 12%  |  RAM 4.2G/16G  |  GPU 35% (RTX 3060)       │    │
│  │  VRAM 2.1G/12G             |  磁盘 IO 正常               │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                 │
│  ┌─ 快速操作 ─────┐  ┌─ 最近完成 ────────────────────┐         │
│  │                │  │                               │         │
│  │  [+ 新建任务]   │  │  ✓ MCP_test     05-01 05:00  │         │
│  │  [⟳ 恢复检查点] │  │  ✓ Mercy_LLM    04-30 21:13  │         │
│  │  [📋 任务模板]  │  │  ✗ Not Guilty   04-30 18:44  │         │
│  └────────────────┘  └───────────────────────────────┘         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**交互行为**：

- **任务概览卡片**：
  - 统计卡片点击可过滤任务列表（如点击"已暂停"仅显示暂停任务）
  - 每个活跃任务显示分数进度 `(已完成子任务/总子任务数)` + 进度条
  - 点击项目名 → 跳转到任务详情页
  - 暂停项目直接显示 `[继续]` `[对话]` 按钮，无需跳转
  - 进度实时更新（WebSocket `task.progress` 事件驱动）
- **状态监控区域**：
  - MCP 连接状态：彩色圆点（● 绿色已连接 / ○ 灰色未连接 / ● 红色连接失败），显示延迟
  - API 状态：各 LLM 提供商的连接可用性
  - 硬件参数：CPU/RAM/GPU/VRAM/磁盘 IO 实时数据，异常时变红警告
  - 打包后不再做 preflight 检测，状态由后端持续心跳维护
- **新建任务按钮** → 弹出指令文件选择器（替代 CLI 的 `_browse_and_select()`）
- **恢复检查点** → 弹出文件选择器选择 checkpoint YAML
- **最近完成列表**：点击项目名 → 打开输出目录或查看执行报告

### 5.3 任务管理

任务管理页面涵盖任务创建（Planner 子窗口编排）和任务执行监控两个核心视图。

#### 5.3.1 新建任务 — Planner 子窗口编排

用户以 YAML 文档输入指令需求，Planner 进行指令补全后，以**连接好依赖关系的子窗口集**展示任务编排，支持用户逐窗口编辑确认。

```mermaid
graph LR
    S1["① 选择指令文件\n(文件浏览器)"]
    S2["② Planner 编排\n(子窗口 DAG)"]
    S3["③ 执行确认\n(参数微调)"]
    S4["④ 执行中\n(跳转执行视图)"]

    S1 -->|"选中 YAML"| S2
    S2 -->|"approve"| S3
    S2 -->|"编辑 / 重新生成"| S2
    S3 -->|"开始执行"| S4
```

**注意**：相比原 CLI 流程，移除了"预检报告"步骤（MCP/API 状态已由后端持续监控，无需启动时检测）。

**① 选择指令文件**：
- 左侧树形文件浏览器，展示 `config/instructions/` 目录结构（支持子目录折叠）
- 右侧 YAML 预览面板，选中文件时实时渲染内容（语法高亮）
- 支持拖拽外部 YAML 文件到窗口快速导入
- 顶部搜索框按文件名过滤

**② Planner 子窗口编排**（核心新设计）：

Planner 生成 PRD 后，以 DAG 子窗口视图展示任务编排：

```
┌─ Planner 任务编排 ───────────────────────────────────────────────────┐
│                                                                       │
│  ┌─ T001 ────────┐      ┌─ T003 ────────┐                           │
│  │ 场景概念设计    │─────→│ 角色立绘生成    │──┐                        │
│  │ concept_artist │      │ comfyui_agent │  │                        │
│  │ [编辑]         │      │ [编辑]         │  │   ┌─ T005 ────────┐   │
│  └────────────────┘      └────────────────┘  ├──→│ 场景搭建       │   │
│                                              │   │ level_designer │   │
│  ┌─ T002 ────────┐      ┌─ T004 ────────┐  │   │ [编辑]         │   │
│  │ UI 界面设计    │─────→│ UI 图标制作    │──┘   └────────────────┘   │
│  │ ui_ux_designer │      │ concept_artist │                           │
│  │ [编辑]         │      │ [编辑]         │                           │
│  └────────────────┘      └────────────────┘                           │
│                                                                       │
│  ── 并发组 A ──           ── 并发组 B ──         ── 汇合 ──           │
│                                                                       │
│  [批准执行]  [重新生成]  [整体编辑]                                     │
└───────────────────────────────────────────────────────────────────────┘
```

- **子窗口**：每个任务一个窗口，显示 任务 ID / 描述 / 分配 Agent
- **连接线**：箭头表示依赖关系（B 依赖 A → A 完成后 B 才执行）
- **并发组**：无依赖关系的任务自动归入同一并发组，Planner 自主将其拆解为可并发执行的窗口
- **`[编辑]` 按钮**：点击单个窗口的编辑按钮，弹出内联文本编辑器，修改任务描述、调整 Agent 分配、增删交付物
- **`[批准执行]`**：确认当前编排，进入步骤③
- **`[重新生成]`**：弹出修改意见输入框，Planner 重新生成
- **`[整体编辑]`**：切换到原始 YAML 编辑模式，支持手动调整全部任务

**③ 执行确认**：
- 最终总览：项目名、总任务数、并发组数、预估耗时、模型成本估算
- `[开始执行]` 按钮，确认后跳转到执行视图并自动聚焦到该项目

#### 5.3.2 任务执行视图

执行期间用户停留时间最长的视图，实时展示 DAG 执行进度和任务详情。

```
┌───────────────────────────────────────────────────────────────────┐
│  任务执行    Not Guilty     进度: 3/7 完成     [⏸ 全部暂停]       │
├───────────┬───────────────────────────────────────────────────────┤
│           │                                                       │
│  DAG 视图  │  任务详情                                              │
│           │                                                       │
│  ✓ T001   │  ┌─ T003: 生成角色立绘 ────────────────────────┐      │
│  ✓ T002   │  │                                             │      │
│  ═══════  │  │  Agent:  comfyui_agent                      │      │
│  ▶ T003 ←─│  │  状态:   ▶ 执行中 (02:31)                    │      │
│  ▶ T004   │  │  模型:   qwen-max                           │      │
│  ═══════  │  │  MCP:    comfyui ● filesystem ●              │      │
│  ○ T005   │  │                                             │      │
│  ○ T006   │  │  ┌─ Agent 输出 ──────────────────────────┐  │      │
│  ○ T007   │  │  │ > 正在分析 workflow 配置...            │  │      │
│           │  │  │ > 调用 comfyui.create_workflow         │  │      │
│  ─────    │  │  │ > 等待图像生成...                      │  │      │
│  进度 3/7  │  │  │ █                                     │  │      │
│  并发: 2   │  │  └──────────────────────────────────────┘  │      │
│           │  │  [Thinking: 关闭 ▾]                         │      │
│           │  │                                             │      │
│           │  │  ┌─ 交付物 ──────────────────────────────┐  │      │
│           │  │  │  ○ Assets/images/ad.png   (生成中)    │  │      │
│           │  │  │  ○ Assets/images/bg.png   (待生成)    │  │      │
│           │  │  └──────────────────────────────────────┘  │      │
│           │  │                                             │      │
│           │  │  [⏸ 暂停] [⏹ 终止] [💬 与 Agent 对话]      │      │
│           │  └─────────────────────────────────────────────┘      │
└───────────┴───────────────────────────────────────────────────────┘
```

**交互行为**：

**DAG 任务列表（左栏）**：
- 纵向排列所有任务节点，图标反映状态：✓ 完成（绿）/ ▶ 运行中（蓝，脉动动画）/ ⏸ 暂停（黄）/ ✗ 失败（红）/ ○ 等待（灰）
- `═══` 双线分隔符表示并发组边界——同一组内的任务并行执行
- 底部统计：`进度 3/7`（已完成子任务/总子任务数）+ 当前并发数
- 点击任务 → 右侧展示对应详情
- 右键菜单：查看 QA 报告、重新执行、跳过

**任务详情（右栏）**：
- **Agent 输出区域**：实时流式渲染 Agent 的工具调用日志（类似终端），自动滚动到底部
- **Thinking 开关**：默认关闭以减少 token 消耗。下拉菜单可选 `关闭 / 显示摘要 / 完整显示`。关闭时 Agent 的推理过程不传输到前端，仅传输工具调用和结果
- **交付物清单**：每个文件一行，状态实时更新（pending → generating → done）
- **操作按钮**：
  - `[⏸ 暂停]`：当前任务完成后暂停流水线
  - `[⏹ 终止]`：弹出二次确认对话框，确认后终止当前 Crew
  - `[💬 与 Agent 对话]`：**任务卡顿时可用**——打开与当前执行 AI 的对话窗口（见 5.3.3），沟通处理方案。不限于 PAUSED 状态，执行中任务如果长时间无进展也可主动发起

**并发执行机制**：
- Planner 拆解的无依赖任务自动并行执行（受 `max_concurrent` 配置限制）
- DAG 视图中，同一并发组的任务并排排列，用双线分隔不同并发层级
- 某并发组中一个任务失败不阻塞其他并发任务，仅阻塞依赖它的下游任务

**状态转换时的 UI 响应**：

| 后端事件 | 前端响应 |
|---|---|
| `task.progress` (started) | 节点变蓝脉动，详情区展示 Agent 输出流 |
| `task.progress` (tool_call) | 输出区追加工具调用记录 |
| `task.progress` (completed) | 节点变绿 ✓，交付物刷新，自动选中下一任务 |
| `task.progress` (failed) | 节点变红 ✗，弹出 Toast 通知 |
| `task.progress` (stalled) | 节点变黄闪烁，`[💬 与 Agent 对话]` 按钮高亮 |
| `task.user_input_required` | 弹出模态对话框（见 5.3.3） |
| `project.state_changed` → COMPLETE | 完成通知，操作栏变为 `[查看报告] [打开目录]` |

#### 5.3.3 暂停交互与 Agent 对话

当 Harness 进入 PAUSED 状态或任务卡顿时，用户可与当前执行 AI 直接对话沟通处理方案。

**PAUSED_ENV（环境问题，如 MCP 不可用）**：

```
┌────────────────────────────────────────────┐
│  ⚠ 流水线已暂停                     [✕]   │
│                                            │
│  原因: ComfyUI MCP 连接失败               │
│  任务: T003 生成角色立绘                   │
│  时间: 2026-05-01 14:23:05                │
│                                            │
│  MCP 状态:                                 │
│    ● Filesystem  正常                      │
│    ✗ ComfyUI     ECONNREFUSED             │
│    ● Blender     正常                      │
│                                            │
│  [重试]  [跳过]  [与 AI 对话]              │
│                                            │
│  自动重试: 30 秒后 (可取消)                 │
└────────────────────────────────────────────┘
```

- 模态对话框弹出，`[重试]` / `[跳过]` / `[与 AI 对话]`
- 自动重试倒计时 30 秒，用户可取消

**PAUSED_MANUAL（QA 失败或达到最大重试）**：
- 失败任务以表格列出，用户逐一选择操作
- 可选：全部重试 / 选择性跳过 / 与 Agent 对话 / 展开 QA 报告

**任务卡顿对话**（核心新功能）：

当任务长时间无进展（Agent 陷入循环推理、工具调用反复失败），用户可主动打开与当前执行 AI 的对话窗口：

```
┌─ 与 comfyui_agent 对话 (T003) ──────────────┐
│                                              │
│  上下文已注入:                                │
│  - 当前任务描述 + 已执行步骤                   │
│  - 最近 Agent 输出 (截取)                     │
│  - QA 报告 (如有)                             │
│                                              │
│  ┌─ User ──────────────────────────────┐     │
│  │ 图像尺寸应该是 1024x1024，检查       │     │
│  │ workflow 中 KSampler 的配置          │     │
│  └─────────────────────────────────────┘     │
│                                              │
│  ┌─ Agent ─────────────────────────────┐     │
│  │ 已重新检查 workflow，发现问题在于     │     │
│  │ empty_latent_image 设为 512。        │     │
│  │ 已修正为 1024 并重新提交。█          │     │
│  └─────────────────────────────────────┘     │
│                                              │
│  [Thinking: 关闭 ▾]                          │
│                                              │
│  ┌─────────────────────────────┐ [发送指导]  │
│  │ 输入对 Agent 的指导...       │             │
│  └─────────────────────────────┘ [完成对话]  │
└──────────────────────────────────────────────┘
```

- 用户输入作为 `## 用户指导` 注入 Task description，Agent 带着指导重新执行
- `[完成对话]`：结束对话，将 Agent 最新输出提交 QA 复检
- Thinking 默认关闭，可手动开启
- 对话历史保存到 SQLite，可在任务详情中回顾

### 5.4 员工管理

卡片式管理所有 Agents 和 Crews，可视化编辑团队配置。

```
┌───────────────────────────────────────────────────────────────┐
│  员工管理          [Agents] [Crews]          [+ 新建]          │
├───────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─ comfyui_agent ──┐  ┌─ concept_artist ─┐  ┌─ modeler_3d ─┐│
│  │  🎨              │  │  🖌              │  │  🧊          ││
│  │  ComfyUI 工匠     │  │  概念美术师       │  │  3D 建模师   ││
│  │                  │  │                  │  │              ││
│  │  模型: qwen-max  │  │  模型: qwen-plus │  │  模型: glm-5 ││
│  │  MCP: comfyui    │  │  MCP: -          │  │  MCP: blender││
│  │  工具: 12        │  │  工具: 3         │  │  工具: 8     ││
│  │                  │  │                  │  │              ││
│  │  ● 可用          │  │  ● 可用          │  │  ○ MCP未连接 ││
│  │  [编辑] [详情]   │  │  [编辑] [详情]   │  │  [编辑] [详情]││
│  └──────────────────┘  └──────────────────┘  └──────────────┘│
│                                                               │
│  ┌─ animator ───────┐  ┌─ level_designer ─┐  ···             │
│  │  ...             │  │  ...             │                   │
│  └──────────────────┘  └──────────────────┘                   │
│                                                               │
└───────────────────────────────────────────────────────────────┘
```

**交互行为**：

- **Agents 标签页**：
  - 网格布局展示所有 Agent 卡片，每张卡片显示：图标 / 名称 / 模型 / MCP 依赖 / 工具数量 / 可用状态
  - 可用状态与 MCP 连接状态联动：Agent 依赖的 MCP 未连接时显示 `○ MCP未连接`
  - `[编辑]`：弹出 Agent 配置面板（YAML 编辑 + 可视化表单双模式），字段：name / role / goal / backstory / model / tools / mcps / constraints
  - `[详情]`：展开右侧面板，显示完整 Agent 配置、最近执行历史、技能积累标签（见 5.9）
  - `[+ 新建]`：基于模板创建新 Agent
- **Crews 标签页**：
  - 类似卡片布局，每个 Crew 显示：名称 / 包含的 Agents 列表 / 流程类型 / 任务数
  - 编辑 Crew 时支持从 Agent 列表拖拽添加成员
  - Crew 配置与 `factory.py` 的 `CrewRegistry` 联动

### 5.5 文档中心

统一管理所有产出的 Log 文件、Markdown 文档、QA 报告、Agent 输出等。

```
┌──────────────────────────────────────────────────────────────────┐
│  文档中心     [全部] [日志] [QA报告] [PRD] [Agent输出]    [🔍   ] │
├───────────────┬──────────────────────────────────────────────────┤
│               │                                                  │
│  文件浏览器    │  预览                                             │
│               │                                                  │
│  ▸ output/    │  ┌─ T003_qa_report.md ─────────────────────────┐ │
│    ▸ 20260501 │  │                                             │ │
│      ▸ Not_G  │  │  ## QA Report - T003                        │ │
│        report │  │                                             │ │
│        T003_  │  │  **Status**: FAIL                           │ │
│        T004_  │  │  **Reason**: Image size mismatch            │ │
│    ▸ 20260430 │  │  - Expected: 1024x1024                      │ │
│  ▸ logs/      │  │  - Actual: 512x512                          │ │
│    app.log    │  │                                             │ │
│    archive/   │  │  **Agent**: comfyui_agent                   │ │
│  ▸ config/    │  │  **Duration**: 02:31                        │ │
│               │  │                                             │ │
│               │  └─────────────────────────────────────────────┘ │
│               │                                                  │
│               │  [在编辑器中打开] [导出] [删除]                    │
└───────────────┴──────────────────────────────────────────────────┘
```

**交互行为**：

- **左侧文件浏览器**：按目录结构展示，支持折叠/展开。顶部分类标签过滤：全部 / 日志 / QA 报告 / PRD / Agent 输出
- **右侧预览面板**：Markdown 渲染、日志语法高亮、图片预览
- **搜索**：全文搜索跨所有文档类型，搜索结果高亮匹配行
- **批量操作**：多选文件可批量导出、归档、删除
- **日志归档**：热日志（7 天）保留在 SQLite，冷日志自动压缩为 `.log.gz` 按日期归档

### 5.6 AI 对话侧栏

右侧 Logo 栏 + 可展开对话窗口，提供独立于任务流程的 LLM 直接对话能力。

```
┌─ AI 对话 ──────────────────────┬──────┐
│                                │      │
│  模型: Qwen-Max                │ [CC] │
│  Token: 1,234 / 131,072       │      │
│  [Thinking: 关闭 ▾]            │[GPT]←│
│                                │      │
│  ┌─ 参考文档 ───────────────┐  │[Qwen]│
│  │ ✕ PRD_Not_Guilty.md     │  │      │
│  │ ✕ T003_output.log       │  │[GLM] │
│  │ [+ 添加文件]             │  │      │
│  └──────────────────────────┘  │ [DS] │
│                                │      │
│  ┌─ User ───────────────────┐  │ ··· │
│  │ 分析 T003 的 QA 报告，    │  │      │
│  │ 为什么图像尺寸不对？      │  │      │
│  └──────────────────────────┘  │      │
│                                │      │
│  ┌─ Assistant ──────────────┐  │      │
│  │ 根据 QA 报告和参考文档    │  │      │
│  │ 分析，T003 的 workflow    │  │      │
│  │ 中 KSampler 配置的       │  │      │
│  │ latent_image 为 512...   │  │      │
│  │ █                        │  │      │
│  └──────────────────────────┘  │      │
│                                │      │
│  ┌──────────────────┐ [发送]  │      │
│  │ 输入消息...       │        │      │
│  └──────────────────┘ [⏹]    │      │
└────────────────────────┴──────┘
```

**交互行为**：

- **Logo 栏**：点击 AI 图标展开对话窗口（紧贴 Logo 栏向左展开），再次点击或点击关闭按钮折叠。已选中 Logo 高亮。每个 AI 模型维护独立对话上下文
- **多文件索引**：`[+ 添加文件]` 支持选择本地文件作为参考文档注入对话上下文（文件内容作为 system prompt 的一部分发送）。已添加文件以标签展示，点 ✕ 移除
- **Thinking 开关**：默认关闭以减少 token 消耗，可手动开启查看模型推理过程
- **Token 计数器**：实时显示已用 token / 模型上下文上限，接近阈值时触发上下文压缩（见 5.9）
- **流式输出**：逐 token 渲染，`[⏹]` 按钮可中断生成
- **不经过 CrewAI**：直接调用 `llm_factory.make_llm(model)` 获取 LLM 实例，使用底层 OpenAI-compatible client，绕过 CrewAI 的 Agent/Task 封装
- **对话持久化**：SQLite 存储历史对话，支持搜索和回顾

### 5.7 系统设置

整合 MCP 连接管理、LLM 配置、路径配置和应用参数。

```
┌────────────────────────────────────────────────────────────────┐
│  设置        [MCP 连接] [LLM] [路径] [应用]                     │
├──────────────┬─────────────────────────────────────────────────┤
│              │                                                 │
│  ─ MCP ──   │  ┌─ Filesystem ────┐ ┌─ ComfyUI ──────┐        │
│  Filesystem  │  │  ● 已连接       │ │  ● 已连接       │        │
│  ComfyUI     │  │  延迟: 12ms     │ │  延迟: 45ms     │        │
│  Blender     │  │  工具: 11       │ │  工具: 38       │        │
│  Tavily      │  │  保活: ON       │ │  保活: OFF      │        │
│  Figma       │  │  [断开] [详情]  │ │  [断开] [详情]  │        │
│  Notion      │  └─────────────────┘ └─────────────────┘        │
│              │                                                 │
│  ─ LLM ──   │  ┌─ Blender ───────┐ ┌─ Tavily ───────┐        │
│  dashscope   │  │  ○ 未连接       │ │  ● 已连接       │        │
│  zhipuai     │  │  [连接]         │ │  延迟: 210ms    │        │
│              │  └─────────────────┘ └─────────────────┘        │
│  ─ 路径 ──   │                                                 │
│  project_    │  [全部重连]                                      │
│  paths       │                                                 │
│              │  ┌─ 连接日志 ────────────────────────────┐       │
│  ─ 应用 ──   │  │  05:12:03 Filesystem 心跳正常 12ms   │       │
│  app_config  │  │  05:10:22 Blender   连接失败         │       │
│              │  └──────────────────────────────────────┘       │
├──────────────┴─────────────────────────────────────────────────┤
│  当前编辑: mcp_config.yaml                                     │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  编辑器 (Monaco / YAML 语法高亮 + Schema 验证)           │   │
│  │  ...                                                    │   │
│  │  [保存] [重置] [验证]        验证: ✓ 格式正确            │   │
│  └─────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────┘
```

**交互行为**：

- **标签页导航**：MCP 连接 / LLM / 路径 / 应用，各标签页独立
- **MCP 连接管理**：
  - 卡片式展示每个 MCP Server 状态：● 绿色已连接 / ◐ 黄色重连中 / ○ 灰色未连接 / - 灰色未配置
  - 手动连接/断开，断开前检查是否有任务正在使用
  - 延迟数值取最近心跳 RTT：>500ms 变黄，>2000ms 变红
  - `[详情]`：展开可用工具列表、连接参数、心跳历史、重连配置编辑
  - `[全部重连]`：批量重连所有已配置的 MCP
  - 底部连接日志（仅 MCP 相关事件，最多 200 条）
- **编辑器区域**：
  - YAML 语法高亮 + 行号（Monaco Editor）
  - 枚举字段行尾显示内联下拉、路径字段显示文件夹选择器、敏感字段显示 `***`
  - 实时 Schema 验证，错误行标红 + 行内提示
  - 保存前展示 diff 预览，确认后写入
  - 热重载：保存后 `ConfigService` 自动重载，需重启的配置弹出提示
  - Agent 配置支持可视化表单编辑模式（字段：name / model / tools preset / mcps / constraints）

### 5.8 底部日志条

底部日志条是全局日志入口，默认以单行摘要常驻，可向上拉起为完整日志面板。

**收起状态（默认）**：
```
┌───────────────────────────────────────────────────────────────────┐
│ ▸ [14:23:05] harness | comfyui_agent 开始执行任务 T003   ▲ 展开  │
└───────────────────────────────────────────────────────────────────┘
```
- 单行显示最新日志：时间戳 + 模块 + 消息摘要
- `▸` 图标颜色跟随日志级别：INFO 白色 / WARN 黄色 / ERROR 红色
- 点击 `▲ 展开` 或 `Ctrl+`` 拉起

**展开状态**：
```
┌───────────────────────────────────────────────────────────────────┐
│  日志  [实时 ●]  过滤: [全部 ▾] [INFO+ ▾] [🔍 搜索]     ▼ 收起  │
├───────────────────────────────────────────────────────────────────┤
│                                                                   │
│  14:23:05.123  INFO   harness    Not_Guilty  T003                 │
│    Agent comfyui_agent 开始执行任务 T003                           │
│                                                                   │
│  14:23:08.789  INFO   factory    Not_Guilty  T003                 │
│    Crew 构建完成: 1 agent, 1 task                                  │
│                                                                   │
│  14:23:15.012  WARN   comfyui    Not_Guilty  T003                 │
│    工具调用 create_workflow 超时，重试 (1/2)                         │
│                                                                   │
│  14:23:18.345  ERROR  comfyui    Not_Guilty  T003                 │
│    工具调用失败: ConnectionError  ▸ 展开堆栈                        │
│                                                                   │
├───────────────────────────────────────────────────────────────────┤
│  共 1,234 条  |  INFO: 890  WARN: 23  ERROR: 5                   │
└───────────────────────────────────────────────────────────────────┘
```

**交互行为**：

- 可拖拽顶部边缘调整高度（最小 120px，最大屏幕 60%）
- 实时模式自动滚动到最新；暂停模式冻结当前视图，底部提示"N 条新日志"
- 过滤器：模块过滤（harness / factory / mcp / planner / qa）/ 级别过滤（DEBUG+ ~ ERROR）/ 项目过滤 / 关键词搜索
- 日志行交互：单击展开完整消息，ERROR 行可展开堆栈，双击时间戳复制，右键复制/导出/跳转任务详情
- 虚拟滚动：仅渲染可见区域，支持快速跳转顶部/底部
- 颜色编码：`DEBUG` 灰 / `INFO` 白 / `WARN` 黄 / `ERROR` 红

### 5.9 上下文压缩与技能积累

对所有员工（Agents）以及右侧 AI 对话侧栏，当上下文接近安全阈值时自动触发压缩，压缩产物形成可检索的技能积累池。

**压缩策略**：

| 参数 | 值 | 说明 |
|---|---|---|
| 安全阈值 | 模型最大上下文 × 70%~80% | 触发压缩的 token 数 |
| 压缩方式 | LLM 自总结 | 调用同模型对当前上下文进行经验总结 |
| 压缩侧重 | 任务完成经验 | 不保留对话细节，侧重方法论、踩坑点、最佳实践 |
| 压缩后保留 | 最近 N 轮对话 + 压缩摘要 | 保持即时上下文可用性 |

**标签系统**：

压缩产物自动打标签，用于后期针对性检索：

```yaml
compression_record:
  agent: comfyui_agent
  task: T003_generate_character
  timestamp: 2026-05-01T14:30:00
  tags:
    - comfyui/workflow_config
    - image_generation/resolution
    - troubleshooting/size_mismatch
  summary: |
    ComfyUI 图像生成任务中，empty_latent_image 节点的
    width/height 参数必须与最终输出尺寸匹配。
    KSampler 不会自动缩放 latent 尺寸。
    最佳实践：在 workflow 构建时显式检查所有尺寸参数。
  token_before: 95000
  token_after: 12000
```

**技能积累池**：
- 所有 Agent 的压缩记录统一存储在 SQLite `skill_pool` 表
- 按 agent / tag / 时间范围 检索
- 新任务启动时，自动检索相关技能注入 Agent 的 system prompt，辅助经验复用
- 员工详情页（5.4）可查看该 Agent 累积的所有技能标签和压缩摘要

**前端展示**：
- Token 计数器接近阈值时变黄 → 触发压缩时短暂显示"正在压缩上下文..."
- 压缩完成后 Token 计数器重置，用户无感知中断
- 历史压缩记录可在文档中心（5.5）查看

### 5.10 全局交互模式

**通知系统**（三级）：

| 级别 | 触发场景 | UI 形式 | 持续时间 |
|---|---|---|---|
| Toast | 任务完成、配置保存成功 | 右下角浮动卡片 | 3 秒自动消失 |
| 模态对话框 | PAUSED 需要用户决策、破坏性操作确认 | 居中遮罩层 | 用户操作后关闭 |
| 系统通知 | 应用在后台时项目完成/失败 | OS 原生通知（Tauri notification API） | 系统控制 |

**全局快捷键**：

| 快捷键 | 功能 |
|---|---|
| `Ctrl+1~7` | 切换到左侧导航对应页面 |
| `Ctrl+`` ` | 切换底部日志面板展开/收起 |
| `Ctrl+Shift+P` | 命令面板（类似 VSCode，快速搜索命令） |
| `Ctrl+K` | 全局搜索（跨日志、对话、文档搜索） |
| `Ctrl+\` | 切换右侧 AI 对话侧栏展开/折叠 |
| `Escape` | 关闭当前模态/面板 |

**命令面板**（`Ctrl+Shift+P`）：
- `新建任务` / `恢复检查点` / `打开设置`
- `连接 ComfyUI` / `重连所有 MCP`
- `切换主题` / `打开日志目录`
- `打开 AI 对话` / `清空日志`

**加载与空状态**：
- **首次启动**：仪表盘显示引导卡片——"创建你的第一个任务"，附步骤图示
- **后端连接中**：全局顶部蓝色进度条 + "正在连接后端服务..."
- **后端断开**：全局顶部红色横幅 "后端服务已断开，正在重连..."，操作按钮禁用

### 5.11 前端状态管理

```
Zustand Stores 设计:

useProjectStore          — 项目列表、活跃项目、状态
  ├── projects[]         — 所有项目概要
  ├── activeProjectId    — 当前查看的项目
  └── actions            — startProject / confirmReview / pauseTask

useTaskStore             — 任务队列、进度、Agent 输出
  ├── tasks{}            — taskId → TaskDetail (状态/输出/交付物)
  ├── liveOutput{}       — taskId → string (Agent 实时输出流缓冲)
  ├── dagLayout{}        — 并发组映射 + 依赖关系图
  └── progress           — {completed: N, total: M} 分数进度

useMCPStore              — MCP 连接状态
  ├── connections{}      — mcpName → {status, latency, lastHeartbeat}
  └── actions            — connect / disconnect / reconnectAll

useAIStore               — 右侧 AI 对话侧栏状态
  ├── activeModel        — 当前选中的 AI 模型
  ├── sessions{}         — modelName → {messages[], referenceFiles[]}
  ├── streamingToken     — 当前流式输出缓冲
  ├── thinkingEnabled    — Thinking 是否开启 (默认 false)
  └── compressionStatus  — 压缩状态 {tokenUsed, threshold, lastCompression}

useAgentStore            — 员工管理状态
  ├── agents[]           — Agent 配置列表 (从 YAML 加载)
  ├── crews[]            — Crew 配置列表
  └── skillPool{}        — agentName → SkillRecord[] (压缩技能标签)

useDocStore              — 文档中心状态
  ├── files[]            — 文件树结构
  ├── activeFile         — 当前预览的文件
  └── filters            — 分类过滤条件

useConfigStore           — 配置状态
  ├── config{}           — 当前配置快照
  └── dirty              — 是否有未保存变更

useLogStore              — 日志缓冲
  ├── entries[]          — 环形缓冲区 (最多 5000 条)
  ├── filters            — 当前过滤条件
  ├── paused             — 是否暂停实时滚动
  └── latestEntry        — 底部日志条显示的最新一条

useUIStore               — 全局 UI 状态
  ├── sidebarExpanded    — 左侧导航栏展开/收起
  ├── bottomPanelHeight  — 底部日志面板高度 (32 = 收起)
  ├── aiPanelOpen        — 右侧 AI 对话面板开/关
  ├── aiPanelWidth       — AI 面板宽度 (默认 360px)
  └── theme              — light / dark / system

useHardwareStore         — 硬件监控状态
  ├── cpu                — CPU 使用率
  ├── ram                — {used, total}
  ├── gpu                — GPU 使用率 + 型号
  ├── vram               — {used, total}
  └── diskIO             — 磁盘 IO 状态
```

**WebSocket 事件分发**：

前端维护一个全局 WebSocket 连接，`useWebSocket` hook 接收后端事件并分发到对应 Store：

```
WebSocket 消息 → useWebSocket hook
  ├── project.*        → useProjectStore
  ├── task.*           → useTaskStore
  ├── mcp.*            → useMCPStore
  ├── ai.token         → useAIStore
  ├── ai.compression   → useAIStore
  ├── agent.skill      → useAgentStore
  ├── log.entry        → useLogStore
  └── hardware.*       → useHardwareStore
```

断线重连策略：WebSocket 断开后 2 秒自动重连，重连成功后请求全量状态同步（`GET /api/state/snapshot`），覆盖 Store 中的过期数据。

---

## 6. 数据流设计

### 6.1 任务执行数据流

```mermaid
sequenceDiagram
    participant UI as React UI
    participant GW as FastAPI Gateway
    participant HS as HarnessService
    participant H as Harness (现有)
    participant F as CrewFactory
    participant MCP as MCP Servers
    participant LLM as LLM API

    UI->>GW: POST /api/project/start {instruction_yaml}
    GW->>HS: start_project()
    HS->>H: Harness(instruction_path)
    H->>H: INIT → PLANNING
    H->>LLM: Planner 生成 PRD
    LLM-->>H: PRD YAML
    H->>H: PLANNING → REVIEW
    HS-->>GW: WebSocket: state=REVIEW, prd_preview
    GW-->>UI: 展示 PRD 预览

    UI->>GW: POST /api/project/confirm
    GW->>HS: confirm_review()
    HS->>H: REVIEW → EXECUTING
    H->>F: build_crew_from_prd_task()
    F->>MCP: Agent 调用工具
    F->>LLM: Agent 推理
    LLM-->>F: 任务结果
    F-->>H: Crew output
    H->>H: QA 检查
    HS-->>GW: WebSocket: task_complete / qa_result
    GW-->>UI: 实时更新任务进度
```

### 6.2 事件总线设计

后端所有模块通过统一的事件总线（`EventBus`）发布事件，WebSocket Hub 订阅并转发到前端。

| 事件类型 | 来源 | 数据 | 前端响应 |
|---|---|---|---|
| `project.state_changed` | HarnessService | `{project_id, old_state, new_state}` | 更新仪表盘状态 |
| `task.progress` | HarnessService | `{task_id, status, output_preview, completed, total}` | 更新任务进度（分数形式） |
| `task.stalled` | HarnessService | `{task_id, duration_s, reason}` | 任务节点变黄闪烁，高亮"与 Agent 对话"按钮 |
| `task.user_input_required` | HarnessService | `{task_id, prompt}` | 弹出交互对话框 |
| `mcp.status_changed` | MCPService | `{mcp_name, status, latency_ms}` | 更新设置页 MCP 面板 + 仪表盘状态监控 |
| `log.entry` | LogService | `{level, module, message}` | 追加底部日志条 + 日志面板 |
| `ai.token` | AIService | `{model, session_id, token}` | AI 对话侧栏逐字渲染 |
| `ai.compression` | AIService | `{model, token_before, token_after, tags}` | 更新 Token 计数器，技能池刷新 |
| `agent.skill` | SkillService | `{agent_name, skill_record}` | 员工详情页技能标签更新 |
| `hardware.stats` | HardwareService | `{cpu, ram, gpu, vram, disk_io}` | 仪表盘硬件参数实时刷新 |

关键改造点：现有 `harness.py` 中的 `input()` 调用（REVIEW 确认、PAUSED 选项）改为发布 `user_input_required` 事件，挂起等待 `asyncio.Event`，前端用户操作后通过 REST 回传选择，解除挂起。

---

## 7. 数据与配置管理

### 7.1 目录结构

```
CrewAI-Desktop/
├── src-tauri/              # Tauri 壳层 (Rust)
│   ├── src/main.rs         # 窗口管理 + sidecar 启动
│   ├── tauri.conf.json     # Tauri 配置
│   └── Cargo.toml
├── src/                    # React 前端
│   ├── components/         # UI 组件
│   ├── pages/              # 页面路由
│   ├── stores/             # Zustand 状态
│   ├── hooks/              # WebSocket/REST hooks
│   └── main.tsx
├── backend/                # Python 后端
│   ├── api/                # FastAPI 路由
│   │   ├── project.py      # 项目管理 API
│   │   ├── chat.py         # 对话 API
│   │   ├── mcp.py          # MCP 管理 API
│   │   └── config.py       # 配置 API
│   ├── services/           # 服务层
│   │   ├── harness_svc.py
│   │   ├── mcp_svc.py
│   │   ├── task_svc.py
│   │   ├── chat_svc.py
│   │   └── log_svc.py
│   ├── core/               # ← 现有 crewai_workflow 包 (软链接或 pip install -e)
│   ├── event_bus.py        # 进程内事件总线
│   ├── main.py             # FastAPI app + Uvicorn
│   └── db.py               # SQLite 管理
├── data/                   # 运行时数据 (用户目录)
│   ├── config/
│   │   ├── app_config.yaml # 应用配置
│   │   └── llm_profiles.yaml
│   ├── db/
│   │   └── crewai_desktop.db
│   ├── logs/
│   │   ├── app.log
│   │   └── archive/
│   └── cache/
│       └── mcp_health/
└── package.json
```

### 7.2 配置文件 Schema

```yaml
# app_config.yaml
app:
  port: 18321                    # FastAPI 端口
  log_level: INFO
  log_retention_days: 7
  theme: system                  # light / dark / system

llm:
  providers:
    dashscope:
      api_key_env: OPENAI_API_KEY
      base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
    zhipuai:
      api_key_env: ZHIPUAI_API_KEY
      base_url: https://open.bigmodel.cn/api/paas/v4/
  default_model: qwen-plus
  default_chat_model: qwen-max   # 独立对话窗口默认模型

mcp:
  keep_alive:                    # 保活列表
    - filesystem
  heartbeat_interval_s: 30
  reconnect_max_retries: 5
  reconnect_base_delay_s: 2

tasks:
  max_concurrent: 2              # 最大并发项目数
  worker_timeout_s: 1800         # 单任务超时 30 分钟

paths:
  instructions_dir: ./config/instructions
  output_dir: ./output
  tool_output_dirs:
    comfyui: D:\ComfyUI\resources\ComfyUI\output
    blender: D:\Steam\steamapps\common\Blender
```

配置加载优先级：环境变量 > `app_config.yaml` > 代码内默认值。所有路径支持绝对路径和 `~` 展开。

---

## 8. 可行性分析

### 8.1 CrewAI 桌面环境限制与应对

| 限制 | 影响 | 应对方案 |
|---|---|---|
| **事件循环冲突** — CrewAI 内部使用同步调用，FastAPI 使用 asyncio | Agent 执行阻塞事件循环，UI 无响应 | `asyncio.to_thread()` 将 Crew.kickoff() 放入线程池执行，主事件循环不阻塞 |
| **MCP stdio 进程管理** — MCP Server 通过 subprocess 启动，桌面环境需管理子进程生命周期 | 应用关闭时子进程泄漏 | Tauri sidecar 退出时发 SIGTERM 给 Python 进程，Python 进程注册 atexit 清理所有 MCP 子进程 |
| **打包体积** — Python 运行时 + 依赖 (~200MB) | 安装包过大 | PyInstaller `--onedir` 模式 + UPX 压缩，预计 120-150 MB。或提供 "已有 Python 环境" 的轻量模式 |
| **CrewAI 内存占用** — 多 Agent 并发时内存增长 | 长时间运行 OOM | 单项目执行完毕后主动释放 Crew/Agent 对象，`gc.collect()`；设置单项目内存上限警告 |
| **input() 阻塞** — 现有代码多处使用 `input()` 获取用户输入 | 桌面环境无 stdin | 引入 `InteractionProvider` 接口：CLI 模式用 `input()`，桌面模式用事件等待。改动量约 8 处 |

### 8.2 性能瓶颈分析

| 瓶颈点 | 场景 | 预估影响 | 缓解策略 |
|---|---|---|---|
| **LLM API 延迟** | 单次 Agent 调用 3-30 秒 | 任务吞吐瓶颈 | 流式输出让用户感知进度；并发项目分散等待 |
| **MCP 工具调用** | ComfyUI 图像生成 30-120 秒 | 长时间占用 worker | 超时监控 + 进度回调，不占用调度器线程 |
| **WebSocket 广播风暴** | 大量并发日志 + token stream | 前端渲染卡顿 | 日志节流（100ms 批量推送）；token stream 按会话隔离通道 |
| **SQLite 写入竞争** | 多 worker 同时写日志/状态 | WAL 模式下影响较小 | 启用 WAL 模式；日志批量写入（500ms buffer） |

### 8.3 风险评估

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| Tauri WebView2 在部分 Win10 版本缺失 | 低 | 应用无法启动 | 安装包内嵌 WebView2 Bootstrapper，首次运行自动安装 |
| CrewAI 版本升级破坏 API | 中 | 服务层需适配 | 服务层通过适配器模式封装 CrewAI 调用，版本升级只改适配器 |
| Python sidecar 启动慢（冷启动 3-5 秒） | 确定 | 用户感知延迟 | Tauri 启动时立即启动 sidecar；前端显示加载动画；后续切换为 "后台常驻" 模式 |

### 8.4 打包方案

```
构建流程:
  1. pnpm build           → React 前端编译为静态文件
  2. pyinstaller backend/ → Python 后端打包为单目录可执行文件
  3. tauri build          → 将前端 + Python sidecar 打包为 .msi 安装包

产物:
  CrewAI-Desktop-Setup-x.y.z.msi
    ├── CrewAI Desktop.exe    (Tauri 壳层, ~5 MB)
    ├── resources/
    │   ├── frontend/         (React 静态文件, ~3 MB)
    │   └── backend/          (PyInstaller 产物, ~120 MB)
    └── WebView2Loader.dll

总安装体积预估: ~130-150 MB
```

---

## 9. 改造工作量估算

### 9.1 现有代码改动

| 文件 | 改动类型 | 工作量 |
|---|---|---|
| `harness.py` | `input()` → `InteractionProvider` 接口 (~8 处) | 小 |
| `main.py` | 拆分为 CLI 入口 + 可复用的 `run()` 函数 | 小 |
| `mcp_config.py` | 新增连接池包装层（不改原有代码） | 无（新增） |
| 其余核心文件 | 不改动 | 无 |

### 9.2 新增代码量

| 模块 | 预估行数 | 优先级 |
|---|---|---|
| FastAPI 网关层 (路由 + WebSocket) | ~600 | P0 |
| 服务层 (7 个 Service: Harness/MCP/Task/AI/Agent/Config/Log) | ~1000 | P0 |
| 事件总线 + InteractionProvider | ~200 | P0 |
| React 前端 (7 个页面 + AI 侧栏 + 底部日志条) | ~3000 | P0 |
| MCP 连接池 + 心跳 | ~300 | P1 |
| 任务调度器 + 资源锁 + 并发组管理 | ~500 | P0 |
| AI 对话侧栏后端 + 多文件索引 | ~300 | P1 |
| 上下文压缩 + 技能积累池 | ~400 | P1 |
| 硬件监控服务 | ~150 | P2 |
| Tauri 壳层配置 | ~100 | P0 |
| **合计** | **~6550** | |

---

## 10. Token 消耗预估

本次架构设计文档的 Token 消耗：

| 项目 | Token 数 |
|---|---|
| 输入 Token（用户 prompt + 项目上下文 + 文件读取） | ~6,000 |
| 输出 Token（本文档） | ~4,500 |
| **合计** | **~10,500** |

若后续进入实施阶段，预估各模块代码生成的 Token 消耗：

| 实施阶段 | 预估 Token（输入+输出） |
|---|---|
| FastAPI 网关 + 服务层骨架 | ~15,000 |
| React 前端 6 个页面 | ~25,000 |
| MCP 连接池 + 心跳 | ~8,000 |
| 任务调度器 | ~10,000 |
| Tauri 配置 + 打包脚本 | ~5,000 |
| **实施合计** | **~63,000** |
