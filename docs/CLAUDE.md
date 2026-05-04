# MyCrew Desktop - Agent 实施规范

## 项目定位

这是 MyCrew CrewAI 工作流的桌面应用打包项目。架构为 Tauri 2.0 + React + FastAPI。

## 关键引用文档

- `../docs/desktop_architecture.md` — 完整架构设计 (必读 Section 5 前端设计)
- `IMPLEMENTATION_GUIDE.md` — 实施蓝图、文件清单、接口约定
- `BUILD.md` — 构建和打包指南

## 核心代码在 `../src/crewai_workflow/`

**不要复制源码到 `backend/core/`**。通过 `sys.path` 引用现有代码：
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
```

## 编码规范

### Python (后端)
- 使用 async/await，所有 API handler 都是 async
- Harness.run() 等同步操作用 `asyncio.to_thread()` 包装
- 类型注解必须完整
- 日志统一用 `structlog` 或 Python `logging` + JSON formatter
- 不要使用 `input()` — 全部通过 `InteractionProvider` 接口

### TypeScript (前端)
- 严格模式 (`strict: true`)
- 组件用函数式 + hooks
- 状态管理用 Zustand，每个 store 一个文件
- WebSocket 事件类型定义在 `types/events.ts`
- 样式用 Tailwind CSS，不写自定义 CSS（除 globals.css）
- 组件文件名 PascalCase，hooks 文件名 camelCase

### Rust (Tauri 壳层)
- 只写脚手架代码（约 50 行），不写业务逻辑
- sidecar 管理用 Tauri 2.0 原生 API

## WebSocket 事件约定

所有消息格式: `{ "type": "domain.action", "data": {...} }`

事件类型枚举见 `frontend/src/types/events.ts`。

## API 约定

- 基础路径: `/api/`
- 响应格式: `{ "ok": true, "data": ... }` 或 `{ "ok": false, "error": "..." }`
- 后端端口: 18321

## 踩坑经验 (Lessons Learned)

### Zustand selector 返回新引用 → 无限循环
- **症状**: `Maximum update depth exceeded`，`getSnapshot should be cached`
- **根因**: Zustand 默认用 `===` 比较 selector 返回值。如果 selector 返回新对象 `(s) => ({a: s.x, b: s.y})` 或新数组 `?? []`，每次渲染都是新引用 → 判定状态变了 → 重渲染 → 死循环
- **修复方案**:
  - 返回对象: 用 `useShallow` 包裹 selector → `useStore(useShallow((s) => ({...})))`
  - fallback 空数组: 提取为模块级常量 `const EMPTY: readonly never[] = []`，用 `?? EMPTY` 代替 `?? []`
  - 或者拆成多个原子 selector，每个只返回原始值

### WebSocket + React Strict Mode
- **症状**: `WebSocket is closed before the connection is established`
- **根因**: 开发模式 StrictMode 会 mount → unmount → remount，第一次 mount 创建的 WS 在 unmount 时被 cleanup 关掉
- **修复方案**: useEffect 内用 `let disposed = false` 标志位，cleanup 时设 true，connect/onopen/onclose 内检查 disposed 再决定是否继续
- **注意**: 这个错误在 StrictMode 下仍会出现一次（第一次 mount 的 WS 被关），属于正常行为，不影响功能

### 后端 EventBus 事件名 vs 前端监听名不匹配
- **症状**: 后端状态变更后前端无反应（如 Planner 完成后前端卡在 planning 状态）
- **根因**: 后端 `harness_svc.py` 发布 `project.state` 事件，但前端 `useWebSocket.ts` 只监听 `project.state_changed`。事件名不一致导致前端永远收不到状态更新
- **修复方案**: 前端 `handleProjectEvent` 同时处理 `project.state` 和 `project.state_changed`
- **教训**: 新增事件时，必须确保后端 `EventBus.publish()` 的事件名与前端 `types/events.ts` 的 EventType 枚举和 `useWebSocket.ts` 的 dispatch 逻辑三方一致

### Harness REVIEW 状态需要主动推送 PRD 数据
- **症状**: 前端进入 review 步骤但 DAG 视图不渲染（`dagLayout` 为 null）
- **根因**: `patched_transition` 只发布状态名，不携带 PRD 数据。前端 `TaskPage` 的 review 视图依赖 `dagLayout`，但没有任何机制将 PRD 转换为 DAGLayout 并推送
- **修复方案**: 在 `patched_transition` 中，当状态变为 REVIEW 时，额外发布 `project.prd_ready` 事件，包含 `_prd_to_dag_layout()` 转换后的 DAGLayout。同时提供 `GET /api/project/{id}/prd` 端点用于重连恢复
- **教训**: 状态转移事件只传状态名不够，关键状态（如 REVIEW）需要附带业务数据

### input() 桥接的多步交互
- **症状**: Harness `_handle_review` 中有两次串行 `input()` 调用（选择 → 反馈），前端需要按序回复
- **方案**: `planner_chat()` 方法先发送 'r' 触发第一个 input，等待 0.5s 后发送实际反馈触发第二个 input
- **注意**: 这是临时方案，理想做法是重构 Harness 的 REVIEW 交互为单次结构化输入

### 前端 fetch 跨端口
- **症状**: 前端 5173 → `fetch("/api/...")` 请求到 Vite dev server 而非后端 18321
- **修复**: 用绝对 URL `http://${hostname}:18321/api/...`，或配置 Vite proxy

## 关键文件索引

### Planner → Review 流程相关
- `src/crewai_workflow/harness.py` — 状态机，`_handle_review()` 包含 input() 交互
- `desktop/backend/services/harness_svc.py` — input() 猴子补丁 + `patched_transition` 推送 PRD
- `desktop/backend/api/project.py` — `/confirm`, `/cancel`, `/planner-chat`, `/prd` 端点
- `desktop/frontend/src/hooks/useWebSocket.ts` — 事件分发，处理 `project.state` 和 `project.prd_ready`
- `desktop/frontend/src/pages/TaskPage.tsx` — 任务流程步骤控制
- `desktop/frontend/src/components/task/PlannerDAG.tsx` — DAG 编排视图（批准/调整/取消）
- `desktop/frontend/src/components/task/PlannerChatPanel.tsx` — 与 Planner 对话窗口

## 不要做的事

- 不要修改 `../src/crewai_workflow/` 下的任何文件
- 不要在后端使用 `input()`，全部走 `InteractionProvider`
- 不要引入 Electron 相关依赖
- 不要编写单元测试（后续单独处理）
- 不要创建 README.md 或其他文档文件（已有）
