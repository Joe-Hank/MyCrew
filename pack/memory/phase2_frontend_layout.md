# Phase 2 记忆压缩 — 前端布局 + 核心页面

## 完成清单

### Layout 组件
- `AppShell.tsx` — 三栏布局: Sidebar(可折叠 w-56/w-16) + 主内容区 + AI侧栏(可折叠 w-80)
  - 底部 LogBar 可展开/折叠 (h-48)
  - 调用 `useWebSocket()` 建立全局 WS 连接
- `Sidebar.tsx` — 导航菜单 7 项 (首页/任务/员工/文档/设置/版本/用户)
  - 使用 react-router-dom `useLocation` 高亮当前路由
  - lucide-react 图标
- `TopBar.tsx` — 顶栏: 面包屑 + 搜索框 + 通知铃铛 + 用户头像
  - Tauri 窗口拖拽区域 `data-tauri-drag-region`

### Common 组件
- `StatusDot.tsx` — 状态圆点, 支持 size="sm"|"md", 颜色映射 EXECUTING→blue, COMPLETE→green 等
- `ProgressFraction.tsx` — "3/10" 分数显示 + 进度条
- `Modal.tsx` — 通用模态框, 支持 title/onClose/children
- `Toast.tsx` — zustand toast store + ToastContainer 组件, 支持 success/error/info/warning

### LogBar 日志面板
- `LogBar.tsx` — 底部日志面板, 从 useLogStore 读取, 支持级别过滤 (ALL/DEBUG/INFO/WARN/ERROR)
- `LogEntry.tsx` — 单条日志渲染: 时间 + 级别(彩色) + 模块 + 消息

### AI Sidebar
- `AISidebar.tsx` — AI 对话面板
  - 从 useAIStore 读取 activeModel/sessions/streamingToken
  - 调用 `api.sendAIMessage()` 发送消息
  - 流式输出显示 + 闪烁光标

### 页面
- `HomePage.tsx` — 仪表盘: 任务概览(执行中/暂停/完成统计卡片) + 活跃项目列表 + MCP连接状态 + 硬件监控(CPU/RAM/GPU/VRAM 进度条)
- `TaskPage.tsx` — 任务管理: 左栏任务DAG列表(带状态点+进度) + 右栏任务详情(MCP/交付物标签 + 实时输出终端)

### 路由 (App.tsx)
- BrowserRouter + AppShell 包裹
- 路由: / → HomePage, /tasks → TaskPage, /employees, /documents, /settings, /version, /user
- 已添加 ToastContainer

### WebSocket 事件分发 (useWebSocket.ts)
- 连接 `ws://hostname:18321/ws`, 自动重连 2s
- 连接后 fetch `/api/state/snapshot` 全量同步到各 store
- 增量事件分发:
  - project.state_changed / project.progress → useProjectStore
  - task.progress / task.output / task.stalled / task.completed / task.failed → useTaskStore
  - mcp.connected / mcp.disconnected / mcp.tool_call → useMCPStore
  - ai.token / ai.message_done / ai.compression → useAIStore
  - agent.skill_added / agent.status_changed → useAgentStore
  - log.entry → useLogStore
  - hardware.stats → useHardwareStore

### EventType 扩展
- 新增: project.progress, task.output, task.completed, task.failed, mcp.connected, mcp.disconnected, mcp.tool_call, ai.message_done, agent.skill_added, agent.status_changed

## 已知 TS 错误 (npm install 后自动解决)
- `Cannot find module 'react'` 等 — 因为 node_modules 未安装
- `JSX.IntrinsicElements` 缺失 — 需要 @types/react

## 下一步 Phase 3
- DAG 可视化 (react-flow 或 canvas)
- 员工页 (Agent 管理 + 技能标签)
- 文档页 (交付物浏览)
- 设置页 (MCP 配置 + 模型配置)
- npm install 验证编译
